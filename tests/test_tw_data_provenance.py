from datetime import date, datetime, timezone

import pandas as pd

from data_provider.daily_types import DailyDataResult, DataQualityStatus, ProviderAttempt
from src.storage import DatabaseManager


def make_result(status=DataQualityStatus.COMPLETE, day=date(2026, 6, 24)):
    return DailyDataResult(
        data=pd.DataFrame([{
            "date": day, "open": 10, "high": 11, "low": 9, "close": 10,
            "volume": 1000, "amount": 10000, "pct_chg": 0,
        }]),
        code="2330.TW",
        market="tw",
        primary_source="TwseFetcher",
        quality_status=status,
        expected_date=date(2026, 6, 24),
        actual_date=day,
        fetched_at=datetime.now(timezone.utc),
        attempts=(ProviderAttempt("TwseFetcher", "official", datetime.now(timezone.utc), 10, True, 1),),
    )


def test_provenance_upsert_is_idempotent_and_rejects_worse_overwrite():
    DatabaseManager.reset_instance()
    db = DatabaseManager(db_url="sqlite:///:memory:")
    try:
        complete = make_result()
        assert db.save_daily_data_provenance(complete) == 1
        assert db.save_daily_data_provenance(complete) == 1
        stale = make_result(DataQualityStatus.STALE, date(2026, 6, 24))
        assert db.save_daily_data_provenance(stale) == 0
        stored = db.get_daily_data_provenance("2330.TW")
        assert stored["quality_status"] == "complete"
        assert stored["attempts"][0]["provider"] == "TwseFetcher"
    finally:
        DatabaseManager.reset_instance()


def test_force_overwrite_records_warning():
    DatabaseManager.reset_instance()
    db = DatabaseManager(db_url="sqlite:///:memory:")
    try:
        db.save_daily_data_provenance(make_result())
        db.save_daily_data_provenance(
            make_result(DataQualityStatus.FALLBACK),
            force=True,
        )
        stored = db.get_daily_data_provenance("2330.TW")
        assert stored["quality_status"] == "fallback"
        assert any("強制覆寫" in warning for warning in stored["warnings"])
    finally:
        DatabaseManager.reset_instance()
