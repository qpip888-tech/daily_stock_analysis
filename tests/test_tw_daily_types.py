from datetime import date, datetime, timezone

import pandas as pd

from data_provider.daily_types import DailyDataResult, DataQualityStatus, ProviderAttempt


def test_daily_result_projects_json_safe_quality_and_provenance():
    attempt = ProviderAttempt("TwseFetcher", "official", datetime.now(timezone.utc), 12, True, 2)
    result = DailyDataResult(
        data=pd.DataFrame([{"date": "2026-06-24", "close": 600}]),
        code="2330.TW",
        market="tw",
        primary_source="TwseFetcher",
        quality_status=DataQualityStatus.COMPLETE,
        expected_date=date(2026, 6, 24),
        actual_date=date(2026, 6, 24),
        attempts=(attempt,),
    )
    assert result.quality_dict()["status"] == "complete"
    assert result.quality_dict()["expected_date"] == "2026-06-24"
    assert result.provenance_dict()["attempts"][0]["provider"] == "TwseFetcher"
