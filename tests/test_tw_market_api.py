from datetime import date
from unittest.mock import MagicMock, patch

import pandas as pd
from fastapi.testclient import TestClient

from api.app import create_app
from data_provider.daily_types import DailyDataResult, DataQualityStatus


def test_tw_market_paths_and_additive_history_metadata_exist():
    spec = create_app().openapi()
    for path in (
        "/api/v1/stocks/tw/security-master/status",
        "/api/v1/stocks/tw/security-master/refresh",
        "/api/v1/stocks/tw/resolve",
        "/api/v1/stocks/tw/daily/refresh",
    ):
        assert path in spec["paths"]
    history = spec["components"]["schemas"]["StockHistoryResponse"]["properties"]
    assert "quality" in history
    assert "provenance" in history


def test_security_master_status_and_resolve_endpoints():
    fake_service = MagicMock()
    fake_service.status.return_value = {
        "quality": "complete",
        "quality_label": "完整",
        "source_date": "2026-06-24",
        "fetched_at": "2026-06-25T00:00:00+00:00",
        "entry_count": 1,
        "counts": {"twse": 1},
        "cache_path": "/tmp/master.json",
        "warnings": [],
    }
    fake_service.resolve.return_value = {
        "query": "2330",
        "status": "resolved",
        "resolved": {
            "canonical_code": "2330.TW",
            "display_code": "2330",
            "name_zh": "台積電",
            "exchange": "TWSE",
            "market": "TW",
            "asset_type": "stock",
            "active": True,
            "source_date": "2026-06-24",
        },
        "candidates": [],
        "message": None,
    }
    with patch(
        "src.services.tw_security_master_service.TwSecurityMasterService",
        return_value=fake_service,
    ):
        client = TestClient(create_app())
        status = client.get("/api/v1/stocks/tw/security-master/status")
        resolved = client.get("/api/v1/stocks/tw/resolve", params={"query": "2330"})
    assert status.status_code == 200
    assert status.json()["quality"] == "complete"
    assert resolved.status_code == 200
    assert resolved.json()["resolved"]["canonical_code"] == "2330.TW"


def test_daily_refresh_isolates_one_symbol_failure():
    complete = DailyDataResult(
        data=pd.DataFrame([{
            "date": "2026-06-24", "open": 10, "high": 11, "low": 9,
            "close": 10, "volume": 1000, "amount": 10000, "pct_chg": 0,
        }]),
        code="2330.TW",
        market="tw",
        primary_source="TwseFetcher",
        quality_status=DataQualityStatus.COMPLETE,
        expected_date=date(2026, 6, 24),
        actual_date=date(2026, 6, 24),
    )
    manager = MagicMock()
    manager.get_daily_data_result.return_value = complete
    db = MagicMock()
    db.save_daily_data.return_value = 1
    master = MagicMock()
    master.resolve.side_effect = [
        {
            "status": "resolved",
            "resolved": {"canonical_code": "2330.TW"},
        },
        {"status": "unknown", "resolved": None, "message": "查無標的"},
    ]
    with patch("data_provider.base.DataFetcherManager", return_value=manager), patch(
        "src.storage.DatabaseManager.get_instance", return_value=db
    ), patch(
        "src.services.tw_security_master_service.TwSecurityMasterService",
        return_value=master,
    ):
        response = TestClient(create_app()).post(
            "/api/v1/stocks/tw/daily/refresh",
            json={"symbols": ["2330", "9999"], "days": 30},
        )
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 2
    assert payload["updated"] == 1
    assert payload["failed"] == 1
    assert [item["status"] for item in payload["items"]] == ["updated", "failed"]
