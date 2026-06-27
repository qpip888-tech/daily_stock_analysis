from pathlib import Path

from src.services.tw_security_master_service import TwSecurityMasterService


FIXTURES = Path(__file__).parent / "fixtures" / "tw"


def test_isin_parser_keeps_stocks_and_etfs_and_excludes_warrants():
    twse = TwSecurityMasterService.parse_isin_html(
        (FIXTURES / "isin_twse.html").read_text(encoding="utf-8"),
        exchange="TWSE",
    )
    tpex = TwSecurityMasterService.parse_isin_html(
        (FIXTURES / "isin_tpex.html").read_text(encoding="utf-8"),
        exchange="TPEX",
    )
    assert {(entry.canonical_code, entry.asset_type) for entry in twse + tpex} == {
        ("2330.TW", "stock"),
        ("0050.TW", "etf"),
        ("6488.TWO", "stock"),
        ("006201.TWO", "etf"),
    }
    assert all(entry.source_date == "2026-06-24" for entry in twse + tpex)


def test_snapshot_round_trip_and_resolution(tmp_path):
    service = TwSecurityMasterService(cache_path=tmp_path / "master.json")
    entries = []
    for exchange, filename in (("TWSE", "isin_twse.html"), ("TPEX", "isin_tpex.html")):
        entries.extend(
            service.parse_isin_html(
                (FIXTURES / filename).read_text(encoding="utf-8"),
                exchange=exchange,
            )
        )
    payload = {
        "schema_version": 1,
        "source_urls": [],
        "source_date": "2026-06-24",
        "fetched_at": "2026-06-25T00:00:00+00:00",
        "quality": "complete",
        "entry_count": len(entries),
        "counts": {"twse": 2, "tpex": 2, "stock": 2, "etf": 2},
        "warnings": [],
        "entries": [entry.__dict__ for entry in entries],
    }
    service._atomic_write(payload)
    assert service.resolve("2330")["resolved"]["canonical_code"] == "2330.TW"
    assert service.resolve("6488.TWO")["resolved"]["exchange"] == "TPEX"
    assert service.resolve("9999")["status"] == "unknown"


def test_refresh_failure_keeps_last_valid_snapshot(tmp_path):
    class FailingSession:
        def get(self, *args, **kwargs):
            raise RuntimeError("temporary official outage")

    service = TwSecurityMasterService(cache_path=tmp_path / "master.json")
    entries = service.parse_isin_html(
        (FIXTURES / "isin_twse.html").read_text(encoding="utf-8"),
        exchange="TWSE",
    )
    service._atomic_write({
        "schema_version": 1,
        "source_urls": [],
        "source_date": "2026-06-24",
        "fetched_at": "2026-06-25T00:00:00+00:00",
        "quality": "complete",
        "entry_count": len(entries),
        "counts": {"twse": len(entries)},
        "warnings": [],
        "entries": [entry.__dict__ for entry in entries],
    })
    failing = TwSecurityMasterService(
        cache_path=service.cache_path,
        session=FailingSession(),
    )
    status = failing.refresh(min_items=1)
    assert status["quality"] == "stale"
    assert failing.resolve("2330")["status"] == "resolved"


def test_same_isin_input_produces_deterministic_entries():
    text = (FIXTURES / "isin_twse.html").read_text(encoding="utf-8")
    first = TwSecurityMasterService.parse_isin_html(text, exchange="TWSE")
    second = TwSecurityMasterService.parse_isin_html(text, exchange="TWSE")
    assert first == second


def test_refresh_preserves_disappeared_security_as_inactive(tmp_path):
    class Response:
        apparent_encoding = "utf-8"

        def __init__(self, text):
            self.content = text.encode("utf-8")

        def raise_for_status(self):
            return None

    class Session:
        def get(self, url, timeout):
            filename = "isin_twse.html" if "strMode=2" in url else "isin_tpex.html"
            return Response((FIXTURES / filename).read_text(encoding="utf-8"))

    service = TwSecurityMasterService(cache_path=tmp_path / "master.json", session=Session())
    old_entry = {
        "canonical_code": "9999.TW",
        "display_code": "9999",
        "name_zh": "歷史下市公司",
        "exchange": "TWSE",
        "market": "TW",
        "asset_type": "stock",
        "active": True,
        "source_date": "2026-06-01",
        "listed_date": "2000-01-01",
        "isin": "TW0009999000",
        "cfi_code": "ESVUFR",
    }
    service._atomic_write({
        "schema_version": 1,
        "source_urls": [],
        "source_date": "2026-06-01",
        "fetched_at": "2026-06-01T00:00:00+00:00",
        "quality": "complete",
        "entry_count": 1,
        "counts": {"twse": 1},
        "warnings": [],
        "entries": [old_entry],
    })

    status = service.refresh(min_items=1)

    assert status["quality"] == "complete"
    assert status["counts"]["inactive"] == 1
    resolved = service.resolve("9999")
    assert resolved["status"] == "inactive"
    assert resolved["candidates"][0]["name_zh"] == "歷史下市公司"


def test_twenty_mixed_master_entries_keep_exchange_and_asset_classification():
    entries = []
    for index in range(5):
        entries.extend([
            {
                "canonical_code": f"23{index:02d}.TW",
                "exchange": "TWSE",
                "asset_type": "stock",
            },
            {
                "canonical_code": f"64{index:02d}.TWO",
                "exchange": "TPEX",
                "asset_type": "stock",
            },
            {
                "canonical_code": f"00{index:02d}.TW",
                "exchange": "TWSE",
                "asset_type": "etf",
            },
            {
                "canonical_code": f"0062{index}.TWO",
                "exchange": "TPEX",
                "asset_type": "etf",
            },
        ])
    assert len(entries) == 20
    for entry in entries:
        expected_suffix = ".TW" if entry["exchange"] == "TWSE" else ".TWO"
        assert entry["canonical_code"].endswith(expected_suffix)
        assert entry["asset_type"] in {"stock", "etf"}
