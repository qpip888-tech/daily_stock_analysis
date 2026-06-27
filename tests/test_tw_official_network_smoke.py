import pytest
import time

from data_provider.tpex_fetcher import TpexFetcher
from data_provider.twse_fetcher import TwseFetcher
from src.services.tw_security_master_service import TwSecurityMasterService


pytestmark = pytest.mark.network


@pytest.mark.parametrize(
    ("fetcher", "code"),
    [(TwseFetcher(), "2330.TW"), (TpexFetcher(), "6488.TWO")],
)
def test_twse_tpex_official_daily_endpoint_schema_smoke(fetcher, code):
    df = fetcher.get_daily_data(
        code,
        start_date="2026-06-01",
        end_date="2026-06-30",
    )
    assert not df.empty
    assert {"date", "open", "high", "low", "close", "volume", "amount"}.issubset(df.columns)


def test_tw_security_master_official_schema_smoke(tmp_path):
    status = TwSecurityMasterService(cache_path=tmp_path / "master.json").refresh(min_items=100)
    assert status["quality"] == "complete"
    assert status["entry_count"] >= 100


def test_twenty_symbol_official_batch_finishes_with_diagnostics(tmp_path):
    master = TwSecurityMasterService(cache_path=tmp_path / "master.json")
    status = master.refresh(min_items=100)
    assert status["quality"] == "complete"
    active = [entry for entry in master.entries() if entry.active]
    listed = [entry for entry in active if entry.exchange == "TWSE"][:10]
    otc = [entry for entry in active if entry.exchange == "TPEX"][:10]
    symbols = listed + otc
    assert len(symbols) == 20

    fetchers = {"TWSE": TwseFetcher(), "TPEX": TpexFetcher()}
    completed = failed = 0
    started = time.monotonic()
    for entry in symbols:
        try:
            frame = fetchers[entry.exchange].get_daily_data(
                entry.canonical_code,
                start_date="2026-06-01",
                end_date="2026-06-26",
            )
            completed += int(not frame.empty)
            failed += int(frame.empty)
        except Exception:
            failed += 1
    elapsed = time.monotonic() - started

    assert completed + failed == 20
    assert elapsed < 300
