# Implementation Plan: 台股官方資料層

**Branch**: `tw-market` | **Date**: 2026-06-25 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-tw-official-data/spec.md`

## Summary

為上市、上櫃與 ETF 建立官方優先的台股資料路由：由 TWSE／TPEx 官方歷史日成交
端點提供日線，Yahoo Finance 僅在官方失敗或回應無效時備援；以證交所 ISIN
分類頁建立可原子更新、可保留最後有效版本的台股證券主檔。新增結構化品質狀態、
來源嘗試紀錄與每日日線追溯資料，並以相容層保留既有 `get_daily_data()` 與歷史
API 的使用方式。

## Technical Context

**Language/Version**: Python 3.11（CI 基準；程式碼維持既有 3.10–3.12 相容範圍）

**Primary Dependencies**: pandas、requests、tenacity、SQLAlchemy 2、FastAPI/Pydantic、
exchange-calendars（既有依賴，不新增第三方套件）

**Storage**: SQLite/SQLAlchemy 的既有 `stock_daily`；新增一對一
`daily_data_provenance` 表；證券主檔使用 `data/cache/tw_security_master.json`
原子快照

**Testing**: pytest、固定官方回應 fixtures、FastAPI contract/integration tests、
既有 `scripts/ci_gate.sh`；真實來源只做 `network` 非阻斷煙霧測試

**Target Platform**: Linux/macOS/Windows 的 Python 服務與每日批次；外部官方來源
使用 HTTPS

**Project Type**: 單一 Python 應用，包含資料提供者、服務層、SQLite 儲存與 FastAPI

**Performance Goals**: 20 檔混合上市／上櫃／ETF 批次於一般網路下 5 分鐘內完成；
同一 `(provider, symbol, year-month)` 請求在單次批次中共用快取，避免重複下載

**Constraints**: 收盤後 EOD only；`Asia/Taipei` + `XTAI`；官方優先且不得成功後再
呼叫備援；TPEx 單位需由張／仟元轉成股／新台幣元；缺值不得補零；非台股路由
行為不變；主檔更新失敗保留最後有效快照

**Scale/Scope**: 第一版涵蓋 TWSE/TPEX 掛牌股票與 ETF、月度日線歷史窗、主檔解析、
單筆與批次更新、API 診斷；不含興櫃、權證、ETN、盤中行情或法人／基本面資料

## Constitution Check

*GATE: 研究前與設計後均已檢查，全部通過。*

- [x] 規格包含優先使用者情境、驗收條件、邊界案例、成功指標與明確假設。
- [x] P1 官方日線、P2 主檔解析、P3 受控備援可分別展示及驗證。
- [x] 每項需求對應固定樣本單元／契約／整合測試；真實網路另列非阻斷煙霧測試。
- [x] 新增兩個官方 provider、一個主檔服務、一個追溯表與 typed result 均由
  FR-001、FR-004、FR-007、FR-009～FR-012 直接要求；未新增第三方依賴或部署單元。
- [x] 官方與 Yahoo 回應均視為不可信輸入；更新 API 受既有管理員認證保護，
  不新增憑證，快照採驗證後原子置換。
- [x] 每次結果包含標準代碼、來源、交易日期、擷取時間、來源嘗試與品質狀態；
  降級規則定義於 [data-model.md](data-model.md)。
- [x] 台股使用 `.TW`／`.TWO`、`XTAI`、`Asia/Taipei`、TWD 與交易所專屬單位轉換，
  不套用中國或其他市場規則。
- [x] 下游只接收結構化缺失與品質警告；`partial`／`stale`／`unavailable` 不補零，
  LLM 上下文必須保留警告。

## Project Structure

### Documentation (this feature)

```text
specs/001-tw-official-data/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── tw-market-api.yaml
└── tasks.md
```

### Source Code (repository root)

```text
data_provider/
├── base.py                         # 台股官方優先路由與相容 adapter
├── daily_types.py                  # 品質、來源嘗試、DailyDataResult
├── twse_fetcher.py                 # TWSE 月度官方日線
└── tpex_fetcher.py                 # TPEx 月度官方日線與單位換算

src/
├── core/trading_calendar.py        # 最新完整 XTAI 交易日
├── data/stock_index_loader.py      # 合併台股主檔與既有索引
├── services/
│   ├── stock_service.py            # API 歷史回應與缺值語意
│   └── tw_security_master_service.py
└── storage.py                      # daily_data_provenance ORM 與原子 upsert

api/v1/
├── endpoints/stocks.py             # 主檔狀態、更新、解析與日線批次
└── schemas/stocks.py               # 向後相容新增品質／追溯 schema

tests/
├── fixtures/tw/
├── test_tw_official_fetchers.py
├── test_tw_security_master.py
├── test_tw_daily_data_routing.py
├── test_tw_data_provenance.py
└── test_tw_market_api.py
```

**Structure Decision**: 沿用現有單一 Python 應用與 `data_provider`／`src/services`／
`api` 邊界。主檔是可重建的外部資料快照，因此留在 `data/cache`；已進入分析與
歷史查詢的行情品質屬持久業務紀錄，因此以獨立 provenance 表保存。

## Design Sequence

1. 建立共用型別與官方回應解析器，以固定 fixtures 驗證民國日期、暫停交易符號、
   數值範圍及 TWSE/TPEx 單位差異。
2. 實作證券主檔快照下載、分類、驗證及原子置換，再把唯一代碼解析合併進既有
   stock index loader；新快照中消失的舊標的保留歷史身分並標為 inactive。
3. 註冊 TWSE/TPEx fetcher，新增 `get_daily_data_result()`；既有
   `get_daily_data()` 委派給新方法並維持 `(DataFrame, source)` 契約。
4. 以 `XTAI` 推導 expected date，依結果計算品質狀態；官方成功即停止，
   官方失敗才嘗試 Yahoo，所有來源嘗試均寫入既有 run diagnostics。
5. 將每個交易日的來源、品質、expected/actual date、缺失欄位與安全錯誤摘要
   upsert 至 provenance 表，並讓報告／API 讀取結構化警告。
6. 追加 API schema 與台股操作端點，保留既有歷史回應欄位並只新增 optional metadata。
7. 完成離線回歸、API 契約、非台股路由回歸與非阻斷官方網路煙霧測試。

## Complexity Tracking

無憲章例外。獨立 provenance 表是為避免破壞既有 `stock_daily` 欄位契約，並保存
FR-009/FR-010 所需的一對一結構化追溯；主檔使用 JSON 快照而非新資料庫表，以維持
可重建外部索引的最簡設計。
