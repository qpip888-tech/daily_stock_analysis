from datetime import date
import time

import pandas as pd

from data_provider.base import DataFetcherManager
from data_provider.daily_types import DataQualityStatus


class Fetcher:
    priority = 0

    def __init__(self, name, *, data=None, error=None):
        self.name = name
        self.data = data
        self.error = error
        self.calls = 0

    def get_daily_data(self, **kwargs):
        self.calls += 1
        if self.error:
            raise self.error
        return self.data.copy()


def frame(day="2026-06-24"):
    return pd.DataFrame([{
        "date": day, "open": 10, "high": 11, "low": 9, "close": 10,
        "volume": 1000, "amount": 10000, "pct_chg": 0,
    }])


def test_tw_official_success_does_not_call_yahoo(monkeypatch):
    official = Fetcher("TwseFetcher", data=frame())
    yahoo = Fetcher("YfinanceFetcher", data=frame())
    manager = DataFetcherManager([official, yahoo])
    monkeypatch.setattr("src.core.trading_calendar.get_effective_trading_date", lambda market: date(2026, 6, 24))
    result = manager.get_daily_data_result("2330.TW")
    assert result.quality_status == DataQualityStatus.COMPLETE
    assert official.calls == 1
    assert yahoo.calls == 0


def test_tw_official_failure_uses_yahoo_fallback(monkeypatch):
    official = Fetcher("TpexFetcher", error=RuntimeError("official down"))
    yahoo = Fetcher("YfinanceFetcher", data=frame())
    manager = DataFetcherManager([official, yahoo])
    monkeypatch.setattr("src.core.trading_calendar.get_effective_trading_date", lambda market: date(2026, 6, 24))
    result = manager.get_daily_data_result("6488.TWO")
    assert result.quality_status == DataQualityStatus.FALLBACK
    assert result.used_fallback is True
    assert [attempt.success for attempt in result.attempts] == [False, True]


def test_stale_fallback_is_not_reported_as_current(monkeypatch):
    official = Fetcher("TwseFetcher", error=RuntimeError("official down"))
    yahoo = Fetcher("YfinanceFetcher", data=frame("2026-06-23"))
    manager = DataFetcherManager([official, yahoo])
    monkeypatch.setattr("src.core.trading_calendar.get_effective_trading_date", lambda market: date(2026, 6, 24))
    result = manager.get_daily_data_result("2330.TW")
    assert result.quality_status == DataQualityStatus.STALE
    assert result.used_fallback is True


def test_missing_official_amount_is_partial_and_remains_null(monkeypatch):
    partial = frame()
    partial.loc[0, "amount"] = None
    official = Fetcher("TwseFetcher", data=partial)
    yahoo = Fetcher("YfinanceFetcher", data=frame())
    manager = DataFetcherManager([official, yahoo])
    monkeypatch.setattr("src.core.trading_calendar.get_effective_trading_date", lambda market: date(2026, 6, 24))
    result = manager.get_daily_data_result("2330.TW")
    assert result.quality_status == DataQualityStatus.PARTIAL
    assert pd.isna(result.data.iloc[-1]["amount"])
    assert yahoo.calls == 0


def test_taiwan_etf_suffixes_use_the_correct_official_exchange(monkeypatch):
    twse = Fetcher("TwseFetcher", data=frame())
    tpex = Fetcher("TpexFetcher", data=frame())
    yahoo = Fetcher("YfinanceFetcher", data=frame())
    manager = DataFetcherManager([twse, tpex, yahoo])
    monkeypatch.setattr("src.core.trading_calendar.get_effective_trading_date", lambda market: date(2026, 6, 24))
    listed = manager.get_daily_data_result("0050.TW")
    otc = manager.get_daily_data_result("006201.TWO")
    assert listed.primary_source == "TwseFetcher"
    assert otc.primary_source == "TpexFetcher"
    assert yahoo.calls == 0


def test_official_price_wins_without_averaging_against_yahoo(monkeypatch):
    official_frame = frame()
    official_frame.loc[0, "close"] = 100
    yahoo_frame = frame()
    yahoo_frame.loc[0, "close"] = 999
    official = Fetcher("TwseFetcher", data=official_frame)
    yahoo = Fetcher("YfinanceFetcher", data=yahoo_frame)
    manager = DataFetcherManager([official, yahoo])
    monkeypatch.setattr("src.core.trading_calendar.get_effective_trading_date", lambda market: date(2026, 6, 24))
    result = manager.get_daily_data_result("2330.TW")
    assert result.data.iloc[-1]["close"] == 100
    assert yahoo.calls == 0


def test_twenty_symbol_batch_routing_completes_well_inside_five_minutes(monkeypatch):
    official = Fetcher("TwseFetcher", data=frame())
    yahoo = Fetcher("YfinanceFetcher", data=frame())
    manager = DataFetcherManager([official, yahoo])
    monkeypatch.setattr("src.core.trading_calendar.get_effective_trading_date", lambda market: date(2026, 6, 24))
    started = time.monotonic()
    results = [
        manager.get_daily_data_result(f"{2300 + index}.TW")
        for index in range(20)
    ]
    assert time.monotonic() - started < 5
    assert all(result.quality_status == DataQualityStatus.COMPLETE for result in results)
    assert yahoo.calls == 0
