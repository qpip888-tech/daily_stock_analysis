"""TPEx official monthly daily-bar provider."""

from __future__ import annotations

from datetime import date
from typing import Any, Iterable

import pandas as pd
import requests
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from .base import BaseFetcher, DataFetchError, STANDARD_COLUMNS


class TpexFetcher(BaseFetcher):
    name = "TpexFetcher"
    priority = -20
    endpoint = "https://www.tpex.org.tw/www/zh-tw/afterTrading/tradingStock"

    def __init__(self, session: requests.Session | None = None, timeout: int = 15):
        self.session = session or requests.Session()
        self.timeout = timeout
        self._month_cache: dict[tuple[str, str], dict[str, Any]] = {}

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=4),
        retry=retry_if_exception_type((requests.RequestException, TimeoutError)),
        reraise=True,
    )
    def _request_month(self, code: str, month: date) -> dict[str, Any]:
        cache_key = (code, month.strftime("%Y%m"))
        cached = self._month_cache.get(cache_key)
        if cached is not None:
            return cached
        response = self.session.get(
            self.endpoint,
            params={"code": code, "date": month.strftime("%Y/%m/01"), "id": "", "response": "json"},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or payload.get("stat") != "ok":
            raise DataFetchError("TPEx 官方回應狀態無效")
        tables = payload.get("tables")
        if not isinstance(tables, list) or not tables or not isinstance(tables[0], dict):
            raise DataFetchError("TPEx 官方回應欄位格式已變更")
        if len(tables[0].get("fields", [])) < 9 or not isinstance(tables[0].get("data"), list):
            raise DataFetchError("TPEx 官方回應資料格式已變更")
        self._month_cache[cache_key] = payload
        return payload

    @staticmethod
    def _months(start: date, end: date) -> Iterable[date]:
        current = start.replace(day=1)
        last = end.replace(day=1)
        while current <= last:
            yield current
            current = date(current.year + (current.month == 12), current.month % 12 + 1, 1)

    def _fetch_raw_data(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        code = stock_code.upper().removesuffix(".TWO")
        if not code or not code[0].isdigit() or not code.isalnum():
            raise DataFetchError("TPEx 證券代碼格式無效")
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
        rows: list[list[Any]] = []
        for month in self._months(start, end):
            rows.extend(self._request_month(code, month)["tables"][0]["data"])
        return pd.DataFrame(
            row for row in rows if row and start <= self._roc_date(row[0]) <= end
        )

    @staticmethod
    def _roc_date(value: Any) -> date:
        parts = str(value).strip().split("/")
        if len(parts) != 3:
            raise ValueError("無效民國日期")
        return date(int(parts[0]) + 1911, int(parts[1]), int(parts[2]))

    @staticmethod
    def _number(value: Any) -> float | None:
        text = str(value or "").strip().replace(",", "")
        if not text or text in {"--", "---"}:
            return None
        return float(text)

    def _normalize_data(self, df: pd.DataFrame, stock_code: str) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(columns=STANDARD_COLUMNS)
        if df.shape[1] < 9:
            raise DataFetchError("TPEx 官方回應資料列欄位不足")
        normalized = pd.DataFrame(
            {
                "date": [self._roc_date(v) for v in df.iloc[:, 0]],
                "volume": [(self._number(v) * 1000) if self._number(v) is not None else None for v in df.iloc[:, 1]],
                "amount": [(self._number(v) * 1000) if self._number(v) is not None else None for v in df.iloc[:, 2]],
                "open": [self._number(v) for v in df.iloc[:, 3]],
                "high": [self._number(v) for v in df.iloc[:, 4]],
                "low": [self._number(v) for v in df.iloc[:, 5]],
                "close": [self._number(v) for v in df.iloc[:, 6]],
            }
        )
        normalized["pct_chg"] = normalized["close"].pct_change(fill_method=None) * 100
        invalid = normalized.dropna(subset=["open", "high", "low", "close"])
        if ((invalid["low"] > invalid[["open", "close"]].min(axis=1)) |
                (invalid["high"] < invalid[["open", "close"]].max(axis=1))).any():
            raise DataFetchError("TPEx 官方價格高低關係不合理")
        return normalized[STANDARD_COLUMNS].drop_duplicates("date", keep="last").sort_values("date")
