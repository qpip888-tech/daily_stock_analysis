import json
from pathlib import Path

import pytest

from data_provider.tpex_fetcher import TpexFetcher
from data_provider.twse_fetcher import TwseFetcher


FIXTURES = Path(__file__).parent / "fixtures" / "tw"


class Response:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class Session:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return Response(self.payload)


@pytest.mark.parametrize(
    ("fetcher_cls", "fixture", "code", "expected_volume", "expected_amount"),
    [
        (TwseFetcher, "twse_stock_day.json", "2330.TW", 2000, 1200000),
        (TpexFetcher, "tpex_trading_stock.json", "6488.TWO", 2000000, 100000000),
    ],
)
def test_official_fetchers_normalize_dates_and_units(
    fetcher_cls, fixture, code, expected_volume, expected_amount
):
    payload = json.loads((FIXTURES / fixture).read_text(encoding="utf-8"))
    fetcher = fetcher_cls(session=Session(payload))
    df = fetcher.get_daily_data(code, start_date="2026-06-01", end_date="2026-06-24")
    latest = df.iloc[-1]
    assert latest["date"].date().isoformat() == "2026-06-24"
    assert latest["volume"] == expected_volume
    assert latest["amount"] == expected_amount
    assert latest["close"] == (600 if code.endswith(".TW") else 49)


def test_twse_rejects_schema_drift():
    fetcher = TwseFetcher(session=Session({"stat": "OK", "fields": ["日期"], "data": []}))
    with pytest.raises(Exception, match="欄位"):
        fetcher.get_daily_data("2330.TW", start_date="2026-06-01", end_date="2026-06-24")


def test_official_provider_reuses_valid_month_payload():
    payload = json.loads((FIXTURES / "twse_stock_day.json").read_text(encoding="utf-8"))
    session = Session(payload)
    fetcher = TwseFetcher(session=session)
    fetcher.get_daily_data("2330.TW", start_date="2026-06-01", end_date="2026-06-24")
    fetcher.get_daily_data("2330.TW", start_date="2026-06-01", end_date="2026-06-24")
    assert len(session.calls) == 1
