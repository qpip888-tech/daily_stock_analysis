"""Official Taiwan security-master snapshot service."""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any, Optional

import requests
from lxml import html

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CACHE_PATH = REPO_ROOT / "data" / "cache" / "tw_security_master.json"
ISIN_URLS = {
    "TWSE": "https://isin.twse.com.tw/isin/C_public.jsp?strMode=2",
    "TPEX": "https://isin.twse.com.tw/isin/C_public.jsp?strMode=4",
}
_CODE_NAME_RE = re.compile(r"^\s*([0-9][0-9A-Z]{3,5})\s+(.+?)\s*$")
_REFRESH_LOCK = Lock()


@dataclass(frozen=True)
class SecurityMasterEntry:
    canonical_code: str
    display_code: str
    name_zh: str
    exchange: str
    market: str
    asset_type: str
    active: bool
    source_date: str
    listed_date: Optional[str] = None
    isin: Optional[str] = None
    cfi_code: Optional[str] = None


class TwSecurityMasterService:
    def __init__(
        self,
        *,
        cache_path: Path = DEFAULT_CACHE_PATH,
        session: Optional[requests.Session] = None,
        timeout: int = 20,
    ):
        self.cache_path = Path(cache_path)
        self.session = session or requests.Session()
        self.timeout = timeout

    @staticmethod
    def _decode(content: bytes, apparent_encoding: Optional[str] = None) -> str:
        for encoding in (apparent_encoding, "utf-8", "big5", "cp950"):
            if not encoding:
                continue
            try:
                return content.decode(encoding)
            except (LookupError, UnicodeDecodeError):
                continue
        return content.decode("utf-8", errors="replace")

    @classmethod
    def parse_isin_html(
        cls,
        text: str,
        *,
        exchange: str,
        source_date: Optional[date] = None,
    ) -> list[SecurityMasterEntry]:
        suffix = "TW" if exchange == "TWSE" else "TWO"
        document = html.fromstring(text)
        category = ""
        entries: list[SecurityMasterEntry] = []
        effective_source_date = (source_date or date.today()).isoformat()
        page_text = " ".join(document.xpath("//text()"))
        date_match = re.search(r"(?:資料日期|最近更新日期)[:：]?\s*(\d{4})/(\d{1,2})/(\d{1,2})", page_text)
        if date_match:
            effective_source_date = date(
                int(date_match.group(1)), int(date_match.group(2)), int(date_match.group(3))
            ).isoformat()

        for row in document.xpath("//tr"):
            cells = [" ".join(cell.text_content().split()) for cell in row.xpath("./td")]
            if not cells:
                continue
            first = cells[0]
            matched = _CODE_NAME_RE.match(first)
            if not matched:
                heading = first.replace("\u3000", " ").strip()
                if heading:
                    category = heading
                continue
            code, name = matched.groups()
            category_text = category.upper()
            if "ETF" in category_text or "指數股票型" in category:
                asset_type = "etf"
            elif category in {"股票", "普通股"} or "股票" in category:
                asset_type = "stock"
            else:
                continue
            listed_date = cells[3].replace("/", "-") if len(cells) > 3 and cells[3] else None
            entries.append(
                SecurityMasterEntry(
                    canonical_code=f"{code}.{suffix}",
                    display_code=code,
                    name_zh=name,
                    exchange=exchange,
                    market="TW",
                    asset_type=asset_type,
                    active=True,
                    source_date=effective_source_date,
                    listed_date=listed_date,
                    isin=cells[1] if len(cells) > 1 and cells[1] else None,
                    cfi_code=cells[-1] if len(cells) > 1 and cells[-1] else None,
                )
            )
        return entries

    def _download(self, exchange: str) -> str:
        response = self.session.get(ISIN_URLS[exchange], timeout=self.timeout)
        response.raise_for_status()
        return self._decode(response.content, response.apparent_encoding)

    @staticmethod
    def _validate_entries(entries: list[SecurityMasterEntry], *, min_items: int = 1) -> None:
        if len(entries) < min_items:
            raise ValueError(f"台股證券主檔筆數異常：{len(entries)}")
        codes = [entry.canonical_code for entry in entries]
        if len(codes) != len(set(codes)):
            raise ValueError("台股證券主檔含重複 canonical code")
        for entry in entries:
            expected_suffix = ".TW" if entry.exchange == "TWSE" else ".TWO"
            if not entry.canonical_code.endswith(expected_suffix):
                raise ValueError(f"台股證券主檔交易所後綴不一致：{entry.canonical_code}")
            if entry.asset_type not in {"stock", "etf"}:
                raise ValueError(f"不支援商品類型：{entry.asset_type}")

    def _atomic_write(self, payload: dict[str, Any]) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.cache_path.with_name(f".{self.cache_path.name}.{os.getpid()}.tmp")
        try:
            temporary.write_text(
                json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                encoding="utf-8",
            )
            os.replace(temporary, self.cache_path)
        finally:
            temporary.unlink(missing_ok=True)

    def refresh(self, *, min_items: int = 100) -> dict[str, Any]:
        with _REFRESH_LOCK:
            try:
                current_snapshot = self.load_snapshot()
                previous_entries = {
                    entry.canonical_code: entry
                    for entry in (
                        SecurityMasterEntry(**item)
                        for item in (current_snapshot or {}).get("entries", [])
                    )
                }
                active_entries: list[SecurityMasterEntry] = []
                for exchange in ("TWSE", "TPEX"):
                    active_entries.extend(self.parse_isin_html(self._download(exchange), exchange=exchange))
                self._validate_entries(active_entries, min_items=min_items)
                current_codes = {entry.canonical_code for entry in active_entries}
                inactive_entries = [
                    replace(entry, active=False)
                    for code, entry in previous_entries.items()
                    if code not in current_codes
                ]
                entries = active_entries + inactive_entries
                self._validate_entries(entries, min_items=min_items)
                counts = {
                    "twse": sum(entry.exchange == "TWSE" and entry.active for entry in entries),
                    "tpex": sum(entry.exchange == "TPEX" and entry.active for entry in entries),
                    "stock": sum(entry.asset_type == "stock" and entry.active for entry in entries),
                    "etf": sum(entry.asset_type == "etf" and entry.active for entry in entries),
                    "inactive": len(inactive_entries),
                }
                payload = {
                    "schema_version": 1,
                    "source_urls": list(ISIN_URLS.values()),
                    "source_date": max(entry.source_date for entry in entries),
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "quality": "complete",
                    "entry_count": len(entries),
                    "counts": counts,
                    "warnings": [],
                    "entries": [asdict(entry) for entry in entries],
                }
                self._atomic_write(payload)
                from src.data.stock_index_loader import clear_stock_index_cache

                clear_stock_index_cache()
                return self.status()
            except Exception as exc:
                logger.warning("[tw-security-master] refresh failed: %s", exc)
                current = self.load_snapshot()
                if current:
                    current = dict(current)
                    current["quality"] = "stale"
                    current["warnings"] = [f"證券主檔更新失敗，沿用最後有效快照：{str(exc)[:200]}"]
                    return self._status_projection(current)
                return {
                    "quality": "unavailable",
                    "quality_label": "不可用",
                    "source_date": None,
                    "fetched_at": None,
                    "entry_count": 0,
                    "counts": {},
                    "cache_path": None,
                    "warnings": [f"證券主檔不可用：{str(exc)[:200]}"],
                }

    def load_snapshot(self) -> Optional[dict[str, Any]]:
        try:
            payload = json.loads(self.cache_path.read_text(encoding="utf-8"))
            raw_entries = payload.get("entries", [])
            entries = [SecurityMasterEntry(**item) for item in raw_entries]
            self._validate_entries(entries)
            if payload.get("entry_count") != len(entries):
                raise ValueError("台股證券主檔計數不一致")
            return payload
        except FileNotFoundError:
            return None
        except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
            logger.warning("[tw-security-master] invalid cache: %s", exc)
            return None

    def entries(self) -> list[SecurityMasterEntry]:
        payload = self.load_snapshot() or {}
        return [SecurityMasterEntry(**item) for item in payload.get("entries", [])]

    def _status_projection(self, payload: dict[str, Any]) -> dict[str, Any]:
        quality = payload.get("quality", "unavailable")
        quality_labels = {
            "complete": "完整",
            "stale": "沿用舊快照",
            "unavailable": "不可用",
        }
        return {
            "quality": quality,
            "quality_label": quality_labels.get(quality, "未知"),
            "source_date": payload.get("source_date"),
            "fetched_at": payload.get("fetched_at"),
            "entry_count": int(payload.get("entry_count", 0)),
            "counts": payload.get("counts", {}),
            "cache_path": str(self.cache_path) if self.cache_path.is_file() else None,
            "warnings": payload.get("warnings", []),
        }

    def status(self) -> dict[str, Any]:
        payload = self.load_snapshot()
        if not payload:
            return {
                "quality": "unavailable",
                "quality_label": "不可用",
                "source_date": None,
                "fetched_at": None,
                "entry_count": 0,
                "counts": {},
                "cache_path": None,
                "warnings": ["尚無有效台股證券主檔快照"],
            }
        return self._status_projection(payload)

    def resolve(self, query: str) -> dict[str, Any]:
        normalized = str(query or "").strip()
        upper = normalized.upper()
        entries = self.entries()
        candidates = [
            entry
            for entry in entries
            if upper in {entry.canonical_code.upper(), entry.display_code.upper()}
            or normalized == entry.name_zh
        ]
        active = [entry for entry in candidates if entry.active]
        if len(active) == 1:
            return {
                "query": normalized,
                "status": "resolved",
                "resolved": asdict(active[0]),
                "candidates": [asdict(active[0])],
                "message": None,
            }
        if len(active) > 1:
            status = "ambiguous"
            message = "輸入對應多個台股標的，請使用完整交易所後綴"
        elif candidates:
            status = "inactive"
            message = "標的已非目前有效掛牌證券"
        else:
            status = "unknown"
            message = "台股證券主檔查無此標的"
        return {
            "query": normalized,
            "status": status,
            "resolved": None,
            "candidates": [asdict(entry) for entry in candidates],
            "message": message,
        }
