# Phase 0 Research：台股官方資料層

## 1. 官方歷史日線來源

**Decision**: 上市使用 TWSE
`https://www.twse.com.tw/exchangeReport/STOCK_DAY`，上櫃使用 TPEx
`https://www.tpex.org.tw/www/zh-tw/afterTrading/tradingStock`。兩者皆按月份及
證券代碼查詢；依要求的日期範圍抓取必要月份、合併、去重並裁切。

**Rationale**: 兩個官方端點都能提供既有技術指標所需的歷史窗，不必在官方成功時
混入 Yahoo。2026-06-25 驗證時，TWSE `2330` 與 TPEx `6488` 均回傳 2026 年 6 月
完整月度資料。

**Alternatives considered**:

- 每日全市場 OpenAPI：適合最新日批次，但只提供單日，無法獨立支援 30 日技術窗。
- 官方最新一日 + Yahoo 歷史合併：來源語意複雜，且違反「官方成功不做不必要備援」。
- Yahoo 全量：僅保留為受控 fallback，不作第一來源。

## 2. 官方最新日與日期判定

**Decision**: 以 `get_effective_trading_date("tw")` 的 `XTAI` session 與
`Asia/Taipei` 收盤時間決定 expected date；官方資料的最大日期為 actual date。
盤中、休市日與國定假日都不得把自然日當成完整收盤日。

**Rationale**: 專案已有跨市場交易日曆抽象，擴充現有方法比另建假日表更一致；
官方回應日期仍作第二層驗證，避免日曆或來源延遲被靜默接受。

**Alternatives considered**:

- 僅比較系統日期：會在盤中與假日錯判。
- 另下載 TWSE 假日表：可作網路煙霧交叉檢查，但不需要成為第一版第二套日曆真源。

## 3. 欄位與單位標準化

**Decision**: 標準輸出維持 `date/open/high/low/close/volume/amount/pct_chg`；
價格及金額使用新台幣，成交量使用股。

- TWSE `STOCK_DAY` 的成交股數與成交金額可直接使用。
- TPEx `tradingStock` 回傳成交張數與成交仟元，兩者均乘 `1,000`。
- 民國日期轉 Gregorian；逗號、空白與 `+/-/X` 註記先正規化。
- `pct_chg` 由相鄰有效收盤價計算；官方漲跌價差只作交叉驗證，不把除權息
  `X` 語意錯當百分比。

**Rationale**: 與 `StockDaily` 既有註解和跨市場標準欄位一致，且消除兩交易所
最危險的 1,000 倍單位差。

**Alternatives considered**:

- 保留張／仟元：會讓既有分析與跨市場比較失真。
- 把缺失或暫停交易欄位轉成 0：違反憲章與 DR-003。

## 4. 證券主檔來源與分類

**Decision**: 以 TWSE 官方 ISIN 分類頁建立完整快照：

- 上市：`https://isin.twse.com.tw/isin/C_public.jsp?strMode=2`
- 上櫃：`https://isin.twse.com.tw/isin/C_public.jsp?strMode=4`

只納入分類為股票或 ETF 的項目；明確排除權證、ETN、興櫃及其他第一版未支援商品。
以分類段落決定 `asset_type`，以 mode 決定 `.TW` 或 `.TWO`。TWSE/TPEX 公司基本
資料 OpenAPI 可作名稱與狀態補充，但不取代 ISIN 商品分類。

**Rationale**: ISIN 頁同時涵蓋上市、上櫃與 ETF，包含代碼、名稱、上市日、市場、
CFI 與資料更新日；TPEx OpenAPI 沒有同等完整的 ETF 主檔。

**Alternatives considered**:

- Yahoo symbol search：不是市場分類權威來源，且可能漏標或誤判。
- 只合併兩個公司基本資料 OpenAPI：ETF 覆蓋不足。
- 直接改寫既有遠端 `stocks.index.json`：會耦合上游快取更新；改採獨立快照後合併。

## 5. 主檔快照安全

**Decision**: 使用 `data/cache/tw_security_master.json`，結構包含 metadata 與
entries。下載後先驗證 schema、唯一 canonical code、上市／上櫃／股票／ETF
代表樣本與合理最低筆數，再以同目錄暫存檔 + `os.replace` 原子置換。失敗時保留
最後有效快照並回報 stale/error。

**Rationale**: 主檔是可重建、讀多寫少的索引，JSON 與現有 stock index 架構一致；
原子置換可避免半檔案，保留舊快照滿足 FR-012。

**Alternatives considered**:

- 每次查詢即時解析 HTML：延遲高且來源暫時失敗會使所有解析不可用。
- SQLite 主檔表：第一版不需要關聯查詢或交易，增加不必要 migration 與 repository。

## 6. 品質狀態與 fallback

**Decision**: 新增 `DailyDataResult`，品質判定順序如下：

1. `complete`：官方資料包含 expected date，且核心 OHLCV/amount 全部有效。
2. `fallback`：官方失敗或無效，Yahoo 提供 expected date 且核心欄位完整。
3. `stale`：有可用資料，但最大 actual date 早於 expected date。
4. `partial`：actual date 符合 expected date，但至少一個非最低可用欄位缺失；
   `date`、`close` 缺失或價格關係不合理時不接受為 partial。
5. `unavailable`：沒有通過最低驗證的資料。

`fallback` 與 `stale/partial` 的資訊分層保存：品質狀態為最需要使用者注意的狀態，
`used_fallback` 另行保留，避免「備援且過期」只能選一種資訊。

**Rationale**: 下游可以用單一 severity state 阻擋不安全分析，同時仍能看見來源鏈。

**Alternatives considered**:

- 僅以 provider 名稱表示品質：無法區分過期與欄位缺漏。
- 把多種狀態組成自由文字：不利 API、測試與 LLM guardrail 判斷。

## 7. 相容 API 與 typed result

**Decision**: 新增 `DataFetcherManager.get_daily_data_result()` 作為完整 typed API；
既有 `get_daily_data()` 委派後仍回傳 `(df, primary_source)`。歷史 API 保留既有欄位，
新增 optional `quality` 與 `provenance`。另提供主檔 status/refresh/resolve 與台股
daily refresh 端點。

**Rationale**: 新需求需要結構化 metadata，但直接修改 tuple 會破壞大量既有呼叫者。
新增方法及 optional response fields 可逐步遷移。

**Alternatives considered**:

- 把 metadata 放 `DataFrame.attrs`：容易在 concat/copy/序列化時遺失，不適合作為契約。
- 一次改掉所有呼叫點：變更面過大，增加非台股回歸風險。

## 8. 追溯資料持久化

**Decision**: 新增 `daily_data_provenance`，以 `(code, date)` 唯一，保存 market、
asset type、primary source、quality、expected/actual date、fetched_at、fallback
旗標、missing fields、warnings 與 provider attempts JSON。`stock_daily.data_source`
保留作相容摘要。

**Rationale**: provenance 是既有日線的一對一附加語意；獨立表不改變舊查詢與
序列化欄位，仍能滿足 DR-001/DR-002。

**Alternatives considered**:

- 在 `stock_daily` 增加多個 JSON/狀態欄：所有舊資料與查詢都承擔新欄位。
- 只記日誌：無法讓後續報告、API 或回測重現當時品質。

## 9. 網路可靠性與驗證

**Decision**: 使用既有 requests/tenacity 能力，設定明確 connect/read timeout、
有限指數退避與 provider circuit breaker；HTML/JSON 均先完整解析及 schema 驗證。
離線測試使用版本化、去識別且最小化的官方 fixtures；真實端點測試標記 `network`。

**Rationale**: 外部來源是信任邊界，也可能短暫 reset/限流；可重試但不得無限等待，
外部服務波動也不得阻斷 deterministic CI。

**Alternatives considered**:

- 每次 CI 直接連官方：測試不穩定且難以重現 schema drift。
- 捕捉所有錯誤後回傳空 DataFrame：會掩蓋 unavailable 與 fallback 原因。
