# Tasks: 台股官方資料層

**Input**: Design documents from `specs/001-tw-official-data/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`,
`contracts/tw-market-api.yaml`, `quickstart.md`

**Tests**: 規格明確要求單元、契約、整合、回歸與端對端測試。每個故事先建立會失敗的
測試，再完成實作；真實官方網路測試必須標記 `network` 且不阻斷離線 CI。

**Organization**: 工作依 P1、P2、P3 使用者故事分組，讓每個故事可獨立實作與驗證。

## Format: `[ID] [P?] [Story] Description`

- **[P]**: 可與相鄰工作平行執行，因為修改不同檔案且不依賴尚未完成的工作
- **[Story]**: 對應 `spec.md` 的 US1、US2、US3
- 所有工作都包含精確檔案路徑

---

## Phase 1: Setup（共享測試資產）

**Purpose**: 建立 deterministic 官方樣本與測試入口，不新增第三方依賴。

- [x] T001 建立最小化 TWSE `STOCK_DAY`、TPEx `tradingStock`、Yahoo fallback 回應 fixtures，涵蓋正常、暫停交易、空值與 schema drift 案例於 `tests/fixtures/tw/`
- [x] T002 [P] 建立上市與上櫃 ISIN HTML fixtures，涵蓋股票、ETF、排除商品與歧義裸代碼案例於 `tests/fixtures/tw/`
- [x] T003 [P] 在 `tests/conftest.py` 補充台股 fixture loader 與 frozen `Asia/Taipei` 時間 helper，並確保 fixture 不依賴真實網路

---

## Phase 2: Foundational（阻斷所有故事）

**Purpose**: 建立所有故事共用的 typed quality/provenance 契約與台股日期驗證基礎。

**⚠️ CRITICAL**: 本階段完成前不得開始使用者故事實作。

- [x] T004 [P] 先在 `tests/test_tw_daily_types.py` 撰寫 `DataQualityStatus`、`ProviderAttempt`、`DailyDataResult` 序列化與 severity 規則的失敗測試
- [x] T005 [P] 先在 `tests/test_tw_market_support.py` 補充 XTAI 盤中、收盤後、假日及時區邊界的 expected trading date 回歸測試
- [x] T006 實作 immutable `DataQualityStatus`、`ProviderAttempt`、`DailyDataResult` 與 JSON-safe 投影於 `data_provider/daily_types.py`
- [x] T007 在 `src/core/trading_calendar.py` 抽出可注入時間的台股最新完整交易日 helper，維持其他市場既有 fail-open 行為
- [x] T008 在 `data_provider/base.py` 增加共用日線核心欄位驗證、actual/expected date 比較與缺失欄位蒐集 helper，不改變現有公開回傳型別

**Checkpoint**: 共用品質型別、台股 expected date 與輸入驗證可供三個故事使用。

---

## Phase 3: User Story 1 - 取得可信的台股收盤資料（Priority: P1）🎯 MVP

**Goal**: 上市、上櫃與 ETF 皆由正確官方來源取得歷史收盤資料，使用統一單位與
標準欄位，保存來源、日期與 `complete` 品質，並供既有歷史／技術分析流程使用。

**Independent Test**: 只啟用官方 providers，以 `2330.TW`、`6488.TWO`、上市 ETF
與上櫃 ETF fixtures 更新 30 日資料；確認路由、民國日期、OHLC、成交股數／金額、
expected date、來源、品質與歷史 API 均正確，且不需要 Yahoo。

### Tests for User Story 1

- [x] T009 [P] [US1] 先在 `tests/test_tw_official_fetchers.py` 撰寫 TWSE 月份分頁、民國日期、逗號數值、除權息註記、暫停交易與欄位驗證的失敗測試
- [x] T010 [US1] 先在 `tests/test_tw_official_fetchers.py` 撰寫 TPEx 月份分頁、張數×1000、仟元×1000、ETF 與錯誤 schema 的失敗測試
- [x] T011 [P] [US1] 先在 `tests/test_tw_daily_data_routing.py` 撰寫 `.TW` 只走 TWSE、`.TWO` 只走 TPEx、官方成功不呼叫 Yahoo、月份合併去重及 30 日裁切的失敗測試
- [x] T012 [P] [US1] 先在 `tests/test_tw_data_provenance.py` 撰寫 complete 官方結果與 `(code,date)` idempotent upsert 的失敗測試
- [x] T013 [P] [US1] 先在 `tests/test_tw_market_api.py` 撰寫歷史 API additive quality/provenance、nullable 數值及台股代碼驗證的失敗契約測試
- [x] T014 [P] [US1] 實作 TWSE `STOCK_DAY` 月度下載、有限 retry/timeout、嚴格 schema 驗證及標準化於 `data_provider/twse_fetcher.py`
- [x] T015 [P] [US1] 實作 TPEx `tradingStock` 月度下載、有限 retry/timeout、嚴格 schema 驗證及單位轉換於 `data_provider/tpex_fetcher.py`
- [x] T016 [US1] 在 `data_provider/base.py` 註冊 `TwseFetcher`/`TpexFetcher`，依 suffix 建立官方優先路由與 `get_daily_data_result()`，並讓既有 `get_daily_data()` 維持 `(DataFrame, source)` 相容契約
- [x] T017 [US1] 在 `src/storage.py` 新增 `DailyDataProvenance` ORM、唯一索引與 quality-aware upsert/read 方法，保留 `StockDaily.data_source` 相容欄位
- [x] T018 [US1] 在 `src/services/stock_service.py` 使用 typed result，移除台股缺值補零，保存日線與 provenance，並回傳 optional quality/provenance metadata
- [x] T019 [US1] 在 `api/v1/schemas/stocks.py` 新增 `DataQuality`、`DataProvenance`、`ProviderAttempt` schemas，將 K 線數值調整為 nullable additive 契約
- [x] T020 [US1] 在 `api/v1/endpoints/stocks.py` 擴充台股 `.TW`/`.TWO` 格式驗證與既有 history endpoint 的 additive metadata 回應
- [x] T021 [US1] 在 `tests/test_tw_daily_data_routing.py` 增加上市股票、上櫃股票、上市 ETF、上櫃 ETF 的官方-only 端對端測試並確認既有技術指標欄位可計算

**Checkpoint**: US1 可獨立展示官方台股歷史日線、完整品質與既有歷史 API 相容性。

---

## Phase 4: User Story 2 - 用證券主檔安全解析標的（Priority: P2）

**Goal**: 以官方 ISIN 主檔解析 `.TW`／`.TWO`、中文名稱、交易所與商品類型；裸代碼
只在唯一時解析，更新失敗保留最後有效快照。

**Independent Test**: 從固定上市／上櫃 HTML fixtures 建立快照，分別查詢 `2330`、
`6488.TWO`、ETF、未知、歧義與 inactive 標的；確認結果狀態、suffix、商品類型及
原子更新失敗後的舊快照保留行為。

### Tests for User Story 2

- [x] T022 [P] [US2] 先在 `tests/test_tw_security_master.py` 撰寫 ISIN encoding、分類段落、股票／ETF 納入、權證／ETN 排除、source date 與 schema 驗證的失敗測試
- [x] T023 [US2] 先在 `tests/test_tw_security_master.py` 撰寫原子置換、合理最低筆數、代表標的驗證、更新失敗保留最後快照及 stale status 的失敗測試
- [x] T024 [P] [US2] 先在 `tests/test_stock_index_loader.py` 撰寫台股完整代碼、唯一裸代碼、中文名稱、歧義、未知與 inactive 解析的失敗回歸測試
- [x] T025 [P] [US2] 先在 `tests/test_tw_market_api.py` 撰寫 security-master status/refresh/resolve 三個 endpoint 的契約與既有認證保護測試
- [x] T026 [US2] 實作 ISIN 上市／上櫃下載、encoding 偵測、分類解析、snapshot validation、原子置換及最後有效快照讀取於 `src/services/tw_security_master_service.py`
- [x] T027 [US2] 在 `src/data/stock_index_loader.py` 合併台股主檔與既有 index name/code lookup，僅對唯一 active 裸代碼建立映射並清除相關 cache
- [x] T028 [US2] 在 `src/services/stock_index_remote_service.py` 允許合併後的 `TW` 市場項目通過 index payload 驗證，但不改變既有遠端 index 的下載來源與 fallback
- [x] T029 [US2] 在 `src/services/stock_code_utils.py` 與 `api/v1/endpoints/stocks.py` 將台股輸入邊界改為先查主檔，不對未知或歧義裸代碼套用其他市場規則
- [x] T030 [US2] 在 `api/v1/schemas/stocks.py` 實作 `SecurityMasterEntry`、`SecurityMasterStatus`、`SecurityResolveResponse` schemas
- [x] T031 [US2] 在 `api/v1/endpoints/stocks.py` 實作 `/tw/security-master/status`、`/refresh` 與 `/tw/resolve`，使用繁中錯誤與狀態訊息
- [x] T032 [US2] 在 `tests/test_tw_security_master.py` 增加上市／上櫃股票及 ETF 的完整快照整合測試，驗證重複處理產生相同分類與快照內容

**Checkpoint**: US2 可獨立更新主檔並安全解析完整、裸代碼與中文名稱。

---

## Phase 5: User Story 3 - 官方來源失敗時安全降級（Priority: P3）

**Goal**: 官方成功時不呼叫備援；官方錯誤或無效時才依序嘗試 Yahoo，產生
`fallback`、`partial`、`stale`、`unavailable`，保存每次嘗試與安全錯誤摘要，
批次單檔失敗不影響其他標的。

**Independent Test**: 模擬官方成功、官方失敗/Yahoo 同日成功、Yahoo 過期、
欄位不完整與全部失敗；驗證來源呼叫次數、品質 severity、attempt chain、
provenance 持久化、分析 guardrail 與批次統計。

### Tests for User Story 3

- [x] T033 [P] [US3] 先在 `tests/test_tw_daily_data_routing.py` 撰寫官方成功零 fallback、官方 exception/empty/schema-invalid 才呼叫 Yahoo 的失敗測試
- [x] T034 [US3] 先在 `tests/test_tw_daily_data_routing.py` 撰寫 fallback、fallback+stale、partial、stale、unavailable severity 與缺值不補零的失敗測試
- [x] T035 [P] [US3] 先在 `tests/test_tw_data_provenance.py` 撰寫 attempts latency/error summary 去敏、較差資料不得覆蓋完整官方資料及 force override warning 的失敗測試
- [x] T036 [P] [US3] 先在 `tests/test_tw_market_api.py` 撰寫批次 refresh 單檔隔離、updated/degraded/failed 統計與 200 筆輸入上限的失敗契約測試
- [x] T037 [P] [US3] 先在 `tests/test_analysis_context_builder.py` 撰寫 fallback 警告保留、stale/unavailable 阻擋最新結論及 LLM 不取得虛構零值的失敗測試
- [x] T038 [US3] 在 `data_provider/base.py` 完成台股官方→Yahoo 受控 fallback、quality severity、provider attempts、既有 run diagnostics 與 circuit breaker 整合
- [x] T039 [US3] 在 `src/storage.py` 完成 provenance quality-aware overwrite 規則、attempt JSON 去敏與 explicit force 行為
- [x] T040 [US3] 在 `src/services/analysis_context_builder.py` 將台股品質、來源、actual/expected date 與 warnings 傳入分析上下文，對 stale/unavailable 套用阻擋規則
- [x] T041 [US3] 在 `api/v1/schemas/stocks.py` 實作 `TwDailyRefreshRequest`、`TwDailyRefreshItem`、`TwDailyRefreshResponse` schemas 與輸入限制
- [x] T042 [US3] 在 `api/v1/endpoints/stocks.py` 實作 `/tw/daily/refresh` 批次操作、逐檔隔離、耗時計數與繁中診斷，不讓單一失敗中止批次
- [x] T043 [US3] 在 `tests/test_tw_daily_data_routing.py` 增加同交易日官方/Yahoo 價格不一致時保留官方、不平均且記錄差異的回歸測試

**Checkpoint**: US3 可獨立證明受控 fallback、品質分級、分析保護與批次韌性。

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: 完成跨故事文件、效能、安全、相容性與完整驗收。

- [x] T044 [P] 新增台股官方資料來源、標準單位、主檔操作、品質狀態、fallback 與排障文件於 `docs/tw-market-data.md`
- [x] T045 [P] 以扁平 `[Unreleased]` 條目記錄新功能、API additive fields、測試與文件變更於 `docs/CHANGELOG.md`
- [x] T046 [P] 新增標記為 `network` 的 TWSE、TPEx 與 ISIN schema 煙霧測試於 `tests/test_tw_official_network_smoke.py`
- [x] T047 [P] 在 `tests/test_fetcher_source_optimization.py` 與 `tests/test_tw_market_support.py` 增加 A 股、港股、美股、日股、韓股路由不變的非台股回歸覆蓋
- [x] T048 在 `tests/test_tw_daily_data_routing.py` 加入 20 檔混合標的批次共用月份快取與 5 分鐘門檻的 deterministic 效能測試
- [x] T049 依 `specs/001-tw-official-data/quickstart.md` 執行台股離線測試、API 契約驗證、`./scripts/ci_gate.sh`、`python -m pytest -m "not network"` 與 `python scripts/check_ai_assets.py`，將任何失敗修正於對應來源檔
- [x] T050 執行 `python -m pytest -m network -k 'twse or tpex or tw_security_master'` 並在 `specs/001-tw-official-data/quickstart.md` 記錄驗證日期、結果與非阻斷外部風險
- [x] T051 檢查 API schema 文件是否需同步並更新 `docs/architecture/api_spec.json`，確認新增欄位均為 additive 且回滾不需刪除 `stock_daily`

---

## Phase 7: Analysis Remediation

**Purpose**: 修正跨文件一致性分析指出的歷史身分、報告呈現與驗收覆蓋缺口。

- [x] T052 在 `src/services/tw_security_master_service.py` 合併最後有效快照，將新快照消失的標的保留為 inactive，並在 `tests/test_tw_security_master.py` 驗證歷史解析
- [x] T053 在 `specs/001-tw-official-data/spec.md` 釐清官方與既有備援價格差異比較不得觸發額外 Yahoo 請求
- [x] T054 在 `tests/test_portfolio_service.py` 與 `tests/test_backtest_service.py` 驗證 `.TW`／`.TWO` 於持倉與回測保持交易所身分
- [x] T055 在 `src/services/report_renderer.py`、`templates/report_brief.j2`、`templates/report_markdown.j2` 顯示資料品質限制與警告，並於 `tests/test_report_renderer.py` 驗證
- [x] T056 在 `data_provider/daily_types.py`、`api/v1/schemas/stocks.py` 與主檔狀態回應加入繁體中文品質標籤
- [x] T057 在 `tests/test_tw_security_master.py` 建立 20 檔上市／上櫃股票與 ETF 分類驗證
- [x] T058 在 `tests/test_tw_official_network_smoke.py` 新增非阻斷 20 檔官方批次五分鐘與完成／失敗統計驗證

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 Setup**: 可立即開始。
- **Phase 2 Foundational**: 依賴 Phase 1；阻斷所有使用者故事。
- **US1 (Phase 3)**: 依賴 Foundational；為建議 MVP。
- **US2 (Phase 4)**: 依賴 Foundational，可與 US1 的 provider 實作平行；US1 使用完整
  suffix 測試時不必等待主檔。
- **US3 (Phase 5)**: 依賴 Foundational 與 US1 的 typed official result；批次 endpoint
  的裸代碼能力整合 US2，但完整 suffix fallback 測試可先進行。
- **Polish (Phase 6)**: 依賴要交付的所有故事完成。

### User Story Dependency Graph

```text
Setup → Foundational → US1 (MVP) ──────────────→ US3
                   └→ US2 ────────────────────→ US3 batch bare-code integration
                                      US1 + US2 + US3 → Polish
```

### Within Each User Story

- 先寫測試並確認會失敗，再實作。
- Provider/model 先於 manager/service，service 先於 endpoint。
- 每個故事 checkpoint 必須獨立通過，才進入下一優先級。
- 同一檔案的工作不得平行修改；標示 `[P]` 的工作皆位於不同檔案或同為先寫測試的
  可分配區塊，整合前需重新同步。

### Parallel Opportunities

- T001、T002、T003 可平行準備 fixtures/helper。
- T004 與 T005 可平行定義型別和交易日期測試。
- US1 的 T009–T013 可平行寫測試；T014 與 T015 可平行實作兩交易所 provider。
- US2 的 T022–T025 可平行寫主檔、loader 與 API 測試。
- US3 的 T033–T037 可平行寫 routing、storage、API 與 analysis guardrail 測試。
- T044–T047 可在核心故事完成後平行處理文件、網路煙霧與非台股回歸。

---

## Parallel Example: User Story 1

```text
Task T009: TWSE parser tests in tests/test_tw_official_fetchers.py
Task T011: Official routing tests in tests/test_tw_daily_data_routing.py
Task T012: Provenance tests in tests/test_tw_data_provenance.py
Task T013: API contract tests in tests/test_tw_market_api.py

After tests are defined:
Task T014: TWSE provider in data_provider/twse_fetcher.py
Task T015: TPEx provider in data_provider/tpex_fetcher.py
```

## Parallel Example: User Story 2

```text
Task T022: ISIN parser tests in tests/test_tw_security_master.py
Task T024: Code resolution tests in tests/test_stock_index_loader.py
Task T025: Security-master API tests in tests/test_tw_market_api.py
```

## Parallel Example: User Story 3

```text
Task T033: Fallback call-order tests in tests/test_tw_daily_data_routing.py
Task T035: Provenance overwrite/security tests in tests/test_tw_data_provenance.py
Task T036: Batch API tests in tests/test_tw_market_api.py
Task T037: Analysis guardrail tests in tests/test_analysis_context_builder.py
```

---

## Implementation Strategy

### MVP First（US1）

1. 完成 Phase 1 fixtures。
2. 完成 Phase 2 typed quality 與台股 expected date。
3. 完成 Phase 3 官方 TWSE/TPEx 日線、provenance 與 history API。
4. 停止並依 US1 Independent Test 驗證上市、上櫃、ETF。
5. MVP 成功後再加入主檔與 fallback，避免同時擴大來源與解析風險。

### Incremental Delivery

1. **Foundation**: quality contract + XTAI expected date。
2. **US1**: 官方收盤日線與追溯，成為可展示 MVP。
3. **US2**: 官方證券主檔與安全解析，不破壞 US1 完整 suffix 路徑。
4. **US3**: Yahoo fallback、批次韌性與分析 guardrail。
5. **Polish**: 文件、非台股回歸、效能、網路 smoke、完整 CI。

### Commit Boundaries

除非使用者另行授權，不自動 commit。建議邏輯分組為：

1. fixtures + daily typed foundation
2. TWSE/TPEx official daily MVP
3. Taiwan security master
4. fallback + provenance guardrails
5. docs + regression verification

## Notes

- `[P]` 只表示可分配平行處理，不表示可以略過依賴或整合測試。
- 官方 HTML/JSON 是不可信輸入，任何 schema drift 都要 fail closed 並進入明確降級。
- 禁止把 null、暫停交易、stale 或 unavailable 轉成正常零值。
- 禁止在日誌、attempt JSON 或 API error 中記錄憑證或完整敏感 payload。
- `tasks.md` 完成後的下一步是 `$speckit-implement`，不是直接 commit 或 push。
