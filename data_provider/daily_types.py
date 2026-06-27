"""Typed daily-data quality and provenance contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from enum import Enum
from typing import Any, Optional, Tuple

import pandas as pd


class DataQualityStatus(str, Enum):
    COMPLETE = "complete"
    FALLBACK = "fallback"
    PARTIAL = "partial"
    STALE = "stale"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class ProviderAttempt:
    provider: str
    role: str
    started_at: datetime
    latency_ms: int
    success: bool
    record_count: int = 0
    error_type: Optional[str] = None
    error_summary: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "role": self.role,
            "started_at": self.started_at.isoformat(),
            "latency_ms": max(int(self.latency_ms), 0),
            "success": self.success,
            "record_count": max(int(self.record_count), 0),
            "error_type": self.error_type,
            "error_summary": self.error_summary,
        }


@dataclass(frozen=True)
class DailyDataResult:
    data: pd.DataFrame
    code: str
    market: str
    asset_type: str = "stock"
    primary_source: Optional[str] = None
    quality_status: DataQualityStatus = DataQualityStatus.UNAVAILABLE
    expected_date: Optional[date] = None
    actual_date: Optional[date] = None
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    used_fallback: bool = False
    missing_fields: Tuple[str, ...] = ()
    warnings: Tuple[str, ...] = ()
    attempts: Tuple[ProviderAttempt, ...] = ()

    def quality_dict(self) -> dict[str, Any]:
        labels = {
            DataQualityStatus.COMPLETE: "完整",
            DataQualityStatus.FALLBACK: "備援",
            DataQualityStatus.PARTIAL: "部分資料",
            DataQualityStatus.STALE: "資料過期",
            DataQualityStatus.UNAVAILABLE: "不可用",
        }
        return {
            "status": self.quality_status.value,
            "label": labels[self.quality_status],
            "expected_date": self.expected_date.isoformat() if self.expected_date else None,
            "actual_date": self.actual_date.isoformat() if self.actual_date else None,
            "fetched_at": self.fetched_at.isoformat(),
            "used_fallback": self.used_fallback,
            "missing_fields": list(self.missing_fields),
            "warnings": list(self.warnings),
        }

    def provenance_dict(self) -> dict[str, Any]:
        return {
            "primary_source": self.primary_source,
            "attempts": [attempt.to_dict() for attempt in self.attempts],
        }
