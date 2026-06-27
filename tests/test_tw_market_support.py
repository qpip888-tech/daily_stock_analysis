# -*- coding: utf-8 -*-
"""Taiwan market code, routing, calendar, and prompt-context coverage."""

from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pandas as pd

from data_provider.base import BaseFetcher, DataFetchError, DataFetcherManager, normalize_stock_code
from data_provider.yfinance_fetcher import YfinanceFetcher
from src.core.trading_calendar import (
    MARKET_EXCHANGE,
    MARKET_TIMEZONE,
    MarketPhase,
    get_market_for_stock,
    infer_market_phase,
)
from src.market_context import detect_market, get_market_guidelines
from src.services.stock_code_utils import is_code_like, normalize_code


class _FakeFetcher(BaseFetcher):
    def __init__(self, name: str, should_fail: bool = False):
        self.name = name
        self.priority = 0 if name != "YfinanceFetcher" else 4
        self.calls = []
        self.should_fail = should_fail

    def _fetch_raw_data(self, stock_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        raise NotImplementedError

    def _normalize_data(self, df: pd.DataFrame, stock_code: str) -> pd.DataFrame:
        raise NotImplementedError

    def get_daily_data(self, stock_code, start_date=None, end_date=None, days=30):
        self.calls.append(stock_code)
        if self.should_fail:
            raise DataFetchError(f"{self.name} should not be called for {stock_code}")
        return pd.DataFrame(
            {
                "date": [pd.Timestamp("2026-06-24")],
                "open": [1.0],
                "high": [1.0],
                "low": [1.0],
                "close": [1.0],
                "volume": [100],
                "amount": [100.0],
                "pct_chg": [0.0],
            }
        )


def test_normalize_and_detect_tw_suffix_codes() -> None:
    assert normalize_stock_code("2330.tw") == "2330.TW"
    assert normalize_stock_code("6488.two") == "6488.TWO"
    assert normalize_stock_code("00632r.tw") == "00632R.TW"

    assert detect_market("2330.TW") == "tw"
    assert detect_market("6488.TWO") == "tw"
    assert get_market_for_stock("006208.TW") == "tw"
    assert get_market_for_stock("00632R.TW") == "tw"

    assert is_code_like("2330.TW") is True
    assert is_code_like("6488.TWO") is True
    assert normalize_code("00632r.tw") == "00632R.TW"


def test_bare_four_digit_tw_code_is_not_guessed() -> None:
    assert is_code_like("2330") is False
    assert normalize_code("2330") is None
    assert get_market_for_stock("2330") is None


def test_tw_market_guidelines_use_taiwan_context() -> None:
    guidelines = get_market_guidelines("2330.TW")

    assert "台股" in guidelines
    assert "新台币" in guidelines
    assert "三大法人" in guidelines
    assert "不要套用 A 股" in guidelines


def test_yfinance_keeps_tw_suffix_codes() -> None:
    fetcher = YfinanceFetcher()

    assert fetcher._convert_stock_code("2330.TW") == "2330.TW"
    assert fetcher._convert_stock_code("6488.TWO") == "6488.TWO"
    assert fetcher._convert_stock_code("00632R.TW") == "00632R.TW"


def test_yfinance_tw_fallback_uses_unadjusted_prices() -> None:
    fetcher = YfinanceFetcher()
    raw = pd.DataFrame(
        {"Open": [10], "High": [11], "Low": [9], "Close": [10], "Volume": [1000]},
        index=pd.to_datetime(["2026-06-24"]),
    )
    with patch("yfinance.download", return_value=raw) as download:
        fetcher._fetch_raw_data("2330.TW", "2026-06-01", "2026-06-25")
    assert download.call_args.kwargs["auto_adjust"] is False


def test_data_fetcher_manager_routes_tw_daily_only_to_yfinance() -> None:
    efinance = _FakeFetcher("EfinanceFetcher", should_fail=True)
    akshare = _FakeFetcher("AkshareFetcher", should_fail=True)
    yfinance = _FakeFetcher("YfinanceFetcher")
    manager = DataFetcherManager(fetchers=[efinance, akshare, yfinance])

    with patch("data_provider.base.record_provider_run_started"), patch("data_provider.base.record_provider_run"):
        listed_df, listed_source = manager.get_daily_data("2330.TW")
        otc_df, otc_source = manager.get_daily_data("6488.TWO")

    assert listed_source == "YfinanceFetcher"
    assert otc_source == "YfinanceFetcher"
    assert not listed_df.empty and not otc_df.empty
    assert efinance.calls == []
    assert akshare.calls == []
    assert yfinance.calls == ["2330.TW", "6488.TWO"]


def test_trading_calendar_registers_tw_exchange_and_timezone() -> None:
    assert MARKET_EXCHANGE["tw"] == "XTAI"
    assert MARKET_TIMEZONE["tw"] == "Asia/Taipei"


def test_tw_market_phase_uses_xtai_regular_session() -> None:
    timezone = ZoneInfo("Asia/Taipei")

    assert infer_market_phase("tw", datetime(2026, 6, 24, 8, 30, tzinfo=timezone)) == MarketPhase.PREMARKET
    assert infer_market_phase("tw", datetime(2026, 6, 24, 9, 0, tzinfo=timezone)) == MarketPhase.INTRADAY
    assert infer_market_phase("tw", datetime(2026, 6, 24, 13, 26, tzinfo=timezone)) == MarketPhase.CLOSING_AUCTION
    assert infer_market_phase("tw", datetime(2026, 6, 24, 13, 30, tzinfo=timezone)) == MarketPhase.POSTMARKET
