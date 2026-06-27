# -*- coding: utf-8 -*-
"""
===================================
股票数据相关模型
===================================

职责：
1. 定义股票实时行情模型
2. 定义历史 K 线数据模型
"""

from typing import Any, Dict, Literal, Optional, List

from pydantic import BaseModel, ConfigDict, Field


class StockQuote(BaseModel):
    """股票实时行情"""
    
    stock_code: str = Field(..., description="股票代码")
    stock_name: Optional[str] = Field(None, description="股票名称")
    current_price: float = Field(..., description="当前价格")
    change: Optional[float] = Field(None, description="涨跌额")
    change_percent: Optional[float] = Field(None, description="涨跌幅 (%)")
    open: Optional[float] = Field(None, description="开盘价")
    high: Optional[float] = Field(None, description="最高价")
    low: Optional[float] = Field(None, description="最低价")
    prev_close: Optional[float] = Field(None, description="昨收价")
    volume: Optional[float] = Field(None, description="成交量（股）")
    amount: Optional[float] = Field(None, description="成交额（元）")
    update_time: Optional[str] = Field(None, description="更新时间")
    
    model_config = ConfigDict(json_schema_extra={
        "example": {
            "stock_code": "600519",
            "stock_name": "贵州茅台",
            "current_price": 1800.00,
            "change": 15.00,
            "change_percent": 0.84,
            "open": 1785.00,
            "high": 1810.00,
            "low": 1780.00,
            "prev_close": 1785.00,
            "volume": 10000000,
            "amount": 18000000000,
            "update_time": "2024-01-01T15:00:00"
        }
    })


class KLineData(BaseModel):
    """K 线数据点"""
    
    date: str = Field(..., description="日期")
    open: Optional[float] = Field(None, description="开盘价")
    high: Optional[float] = Field(None, description="最高价")
    low: Optional[float] = Field(None, description="最低价")
    close: Optional[float] = Field(None, description="收盘价")
    volume: Optional[float] = Field(None, description="成交量")
    amount: Optional[float] = Field(None, description="成交额")
    change_percent: Optional[float] = Field(None, description="涨跌幅 (%)")
    
    model_config = ConfigDict(json_schema_extra={
        "example": {
            "date": "2024-01-01",
            "open": 1785.00,
            "high": 1810.00,
            "low": 1780.00,
            "close": 1800.00,
            "volume": 10000000,
            "amount": 18000000000,
            "change_percent": 0.84
        }
    })


class ExtractItem(BaseModel):
    """单条提取结果（代码、名称、置信度）"""

    code: Optional[str] = Field(None, description="股票代码，None 表示解析失败")
    name: Optional[str] = Field(None, description="股票名称（如有）")
    confidence: str = Field("medium", description="置信度：high/medium/low")


class ExtractFromImageResponse(BaseModel):
    """图片股票代码提取响应"""

    codes: List[str] = Field(..., description="提取的股票代码（已去重，向后兼容）")
    items: List[ExtractItem] = Field(default_factory=list, description="提取结果明细（代码+名称+置信度）")
    raw_text: Optional[str] = Field(None, description="原始 LLM 响应（调试用）")


class StockHistoryResponse(BaseModel):
    """股票历史行情响应"""
    
    stock_code: str = Field(..., description="股票代码")
    stock_name: Optional[str] = Field(None, description="股票名称")
    period: str = Field(..., description="K 线周期")
    data: List[KLineData] = Field(default_factory=list, description="K 线数据列表")
    quality: Optional["DataQuality"] = Field(None, description="資料品質")
    provenance: Optional["DataProvenance"] = Field(None, description="資料來源追溯")
    
    model_config = ConfigDict(json_schema_extra={
        "example": {
            "stock_code": "600519",
            "stock_name": "贵州茅台",
            "period": "daily",
            "data": []
        }
    })


class ProviderAttemptSchema(BaseModel):
    provider: str
    role: Literal["official", "fallback"]
    started_at: str
    latency_ms: int
    success: bool
    record_count: int = 0
    error_type: Optional[str] = None
    error_summary: Optional[str] = None


class DataQuality(BaseModel):
    status: Literal["complete", "fallback", "partial", "stale", "unavailable"]
    label: str = Field(..., description="繁體中文品質標籤")
    expected_date: Optional[str] = None
    actual_date: Optional[str] = None
    fetched_at: str
    used_fallback: bool = False
    missing_fields: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class DataProvenance(BaseModel):
    primary_source: Optional[str] = None
    attempts: List[ProviderAttemptSchema] = Field(default_factory=list)


class SecurityMasterEntrySchema(BaseModel):
    canonical_code: str
    display_code: str
    name_zh: str
    exchange: Literal["TWSE", "TPEX"]
    market: Literal["TW"] = "TW"
    asset_type: Literal["stock", "etf"]
    active: bool
    source_date: str
    listed_date: Optional[str] = None
    isin: Optional[str] = None
    cfi_code: Optional[str] = None


class SecurityMasterStatus(BaseModel):
    quality: Literal["complete", "stale", "unavailable"]
    quality_label: str = Field(..., description="繁體中文品質標籤")
    source_date: Optional[str] = None
    fetched_at: Optional[str] = None
    entry_count: int = 0
    counts: Dict[str, int] = Field(default_factory=dict)
    cache_path: Optional[str] = None
    warnings: List[str] = Field(default_factory=list)


class SecurityResolveResponse(BaseModel):
    query: str
    status: Literal["resolved", "unknown", "ambiguous", "inactive"]
    resolved: Optional[SecurityMasterEntrySchema] = None
    candidates: List[SecurityMasterEntrySchema] = Field(default_factory=list)
    message: Optional[str] = None


class TwDailyRefreshRequest(BaseModel):
    symbols: List[str] = Field(..., min_length=1, max_length=200)
    days: int = Field(30, ge=1, le=3650)
    force: bool = False


class TwDailyRefreshItem(BaseModel):
    input_symbol: str
    canonical_code: Optional[str] = None
    status: Literal["updated", "skipped", "failed"]
    rows_saved: int = 0
    quality: DataQuality
    provenance: DataProvenance
    message: Optional[str] = None


class TwDailyRefreshResponse(BaseModel):
    total: int
    updated: int
    degraded: int
    failed: int
    elapsed_ms: int
    items: List[TwDailyRefreshItem] = Field(default_factory=list)
