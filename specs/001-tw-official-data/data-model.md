# Data Model：台股官方資料層

## 1. SecurityMasterEntry

台股掛牌商品的可解析身分；儲存在主檔 JSON 快照。

| Field | Type | Rules |
|---|---|---|
| `canonical_code` | string | 唯一；`<raw>.TW` 或 `<raw>.TWO` |
| `display_code` | string | 官方裸代碼，4–6 位英數且首字為數字 |
| `name_zh` | string | 非空白繁體中文官方名稱 |
| `exchange` | enum | `TWSE` / `TPEX` |
| `market` | string | 固定 `TW` |
| `asset_type` | enum | `stock` / `etf` |
| `active` | boolean | 目前有效掛牌為 true；歷史項目可保留 false |
| `listed_date` | date/null | 官方上市櫃日期 |
| `isin` | string/null | 有值時需符合 ISIN 基本格式 |
| `cfi_code` | string/null | 官方 CFI |
| `source_date` | date | 主檔頁標示的資料日期 |

Validation:

- suffix 必須與 exchange 一致。
- canonical code 在單一快照中不得重複。
- 裸代碼只有映射到一個 active canonical code 時才可自動解析。
- 同裸代碼多筆、未知或 inactive-only 結果回傳結構化狀態，不猜測。

## 2. SecurityMasterSnapshot

| Field | Type | Rules |
|---|---|---|
| `schema_version` | integer | 第一版為 `1` |
| `source_urls` | list[string] | 至少包含上市及上櫃 ISIN URL |
| `source_date` | date | 本次官方資料日期 |
| `fetched_at` | datetime | UTC ISO-8601 |
| `quality` | enum | `complete` / `stale` / `unavailable` |
| `entry_count` | integer | 必須等於 entries 長度 |
| `counts` | object | 按 exchange/asset_type 的計數 |
| `warnings` | list[string] | 安全、可顯示的繁中警告 |
| `entries` | list[SecurityMasterEntry] | 通過完整驗證後才可置換 |

State transitions:

```text
missing --successful refresh--> complete
complete --successful refresh--> complete(new snapshot)
complete --refresh failure-----> stale(last valid snapshot retained)
missing --refresh failure------> unavailable(no file written)
complete --security disappears-> complete(historical entry retained as inactive)
```

## 3. DailyMarketBar

沿用 `StockDaily`，標準單位為價格 TWD、`volume` 股、`amount` TWD 元。

| Field | Type | Minimum validation |
|---|---|---|
| `code` | string | 已由主檔確認的 canonical code |
| `date` | date | Gregorian，不能晚於 expected date |
| `open/high/low/close` | decimal-like float/null | 正值；`low <= open,close <= high` |
| `volume` | float/null | `>= 0`；TPEx 原始張數 × 1,000 |
| `amount` | float/null | `>= 0`；TPEx 原始仟元 × 1,000 |
| `pct_chg` | float/null | 由相鄰有效 close 計算，不以缺值補零 |
| `data_source` | string | primary provider 相容欄位 |

最低可用資料必須有 `date` 與 `close`；缺少或價格關係不合理時該列不可進入正常分析。

## 4. DailyDataProvenance

SQLAlchemy table `daily_data_provenance`，與 `stock_daily` 以 `(code, date)` 邏輯一對一。

| Field | Type | Rules |
|---|---|---|
| `id` | integer | PK |
| `code` | string(16) | 與 StockDaily canonical code 一致 |
| `date` | date | 實際 bar 日期 |
| `market` | string(8) | 本功能固定 `tw` |
| `asset_type` | string(16) | `stock` / `etf` |
| `primary_source` | string(50) | 成功回傳的 provider，無資料時可 null |
| `quality_status` | string(16) | 見 DataQualityStatus |
| `expected_date` | date | XTAI 最新完整交易日 |
| `actual_date` | date/null | 實際最新資料日 |
| `fetched_at` | datetime | UTC |
| `used_fallback` | boolean | 是否使用 Yahoo |
| `missing_fields_json` | text | JSON string list |
| `warnings_json` | text | JSON string list，使用繁中安全訊息 |
| `attempts_json` | text | ProviderAttempt list；不得含密鑰/完整敏感 payload |

Unique constraint: `(code, date)`.

Upsert semantics:

- 同一來源重跑同日資料覆寫 provenance，結果應 deterministic。
- official 後續成功可把先前 fallback/stale 品質升級。
- 較差或較舊的結果不得覆蓋已存在的較新完整官方結果，除非 explicit force 並留下 warning。

## 5. ProviderAttempt

| Field | Type | Rules |
|---|---|---|
| `provider` | string | `TwseFetcher` / `TpexFetcher` / `YfinanceFetcher` |
| `role` | enum | `official` / `fallback` |
| `started_at` | datetime | UTC |
| `latency_ms` | integer | `>= 0` |
| `success` | boolean | 通過 provider 基本驗證才為 true |
| `record_count` | integer | `>= 0` |
| `error_type` | string/null | 穩定分類名稱 |
| `error_summary` | string/null | 截斷、去敏、繁中可顯示摘要 |

## 6. DailyDataResult

不直接持久化；作為 manager/service 間 typed contract。

| Field | Type |
|---|---|
| `data` | pandas DataFrame |
| `code` | canonical string |
| `market` | string |
| `asset_type` | enum |
| `primary_source` | string/null |
| `quality_status` | DataQualityStatus |
| `expected_date` | date |
| `actual_date` | date/null |
| `fetched_at` | datetime |
| `used_fallback` | boolean |
| `missing_fields` | tuple[string, ...] |
| `warnings` | tuple[string, ...] |
| `attempts` | tuple[ProviderAttempt, ...] |

## 7. DataQualityStatus

Severity order used for gating: `complete < fallback < partial < stale < unavailable`.

| Status | Meaning | Downstream behavior |
|---|---|---|
| `complete` | 官方資料含 expected date 且核心欄位完整 | 可分析 |
| `fallback` | Yahoo 含 expected date 且欄位完整 | 可分析，必須顯示備援警告 |
| `partial` | expected date 存在但非最低欄位缺失 | 僅允許不依賴缺失欄位的流程；顯示警告 |
| `stale` | actual date 早於 expected date | 不得宣稱最新；預設阻擋每日結論 |
| `unavailable` | 無最低可用資料 | 阻擋分析，回傳診斷 |

若 fallback 同時 stale/partial，`quality_status` 使用較嚴重狀態，
`used_fallback=true` 保留來源事實。

## 8. API Projection

- `StockHistoryResponse` 只新增 optional `quality` 與 `provenance`，舊欄位不移除。
- K line 數值欄位不得以 `0` 代替 null；既有 required OHLC schema 在實作時改為
  nullable，並由 quality 決定是否允許分析。
- Security resolve 回傳 `resolved`、`unknown`、`ambiguous` 或 `inactive`，
  其中只有 `resolved` 帶單一 entry。
