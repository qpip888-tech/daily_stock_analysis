# Quickstart Validation：台股官方資料層

本指南用於實作完成後的可重複驗收；完整 API 欄位見
[contracts/tw-market-api.yaml](contracts/tw-market-api.yaml)，品質規則見
[data-model.md](data-model.md)。

## Prerequisites

- Python 3.11
- 已安裝 `requirements.txt` 與 pytest/flake8
- 測試預設不需要網路或 Yahoo 憑證
- 若啟用管理員認證，API 操作需先取得有效 session

```bash
python -m pip install -r requirements.txt
python -m pip install pytest flake8
```

## 1. 離線 deterministic 驗證

```bash
python -m pytest \
  tests/test_tw_official_fetchers.py \
  tests/test_tw_security_master.py \
  tests/test_tw_daily_data_routing.py \
  tests/test_tw_data_provenance.py \
  tests/test_tw_market_api.py
```

Expected:

- TWSE `2330.TW` 與 TPEx `6488.TWO` fixtures 正確轉成 Gregorian 日期。
- TPEx 成交張數與成交仟元轉換後各為原值 1,000 倍。
- 上市與上櫃 ETF 保留 `asset_type=etf` 與正確 suffix。
- 官方成功時 Yahoo mock 呼叫次數為 0。
- 官方失敗時依序得到 `fallback`、`stale`、`unavailable`。
- 暫停交易或缺失欄位保持 null，不出現補零。

## 2. 主檔操作

啟動 API：

```bash
uvicorn server:app --reload --host 127.0.0.1 --port 8000
```

更新與檢查：

```bash
curl -X POST http://127.0.0.1:8000/api/v1/stocks/tw/security-master/refresh
curl http://127.0.0.1:8000/api/v1/stocks/tw/security-master/status
curl 'http://127.0.0.1:8000/api/v1/stocks/tw/resolve?query=2330'
curl 'http://127.0.0.1:8000/api/v1/stocks/tw/resolve?query=6488.TWO'
```

Expected:

- status 顯示上市、上櫃、股票與 ETF 計數及 fetched/source date。
- `2330` 唯一解析為 `2330.TW`。
- `6488.TWO` 保留完整代碼並顯示 `exchange=TPEX`。
- 不存在或歧義代碼不猜測，回傳 `unknown` 或 `ambiguous`。
- 模擬更新失敗時，最後有效快照仍存在且 status 顯示 stale/warning。

## 3. 官方日線與 fallback

```bash
curl -X POST http://127.0.0.1:8000/api/v1/stocks/tw/daily/refresh \
  -H 'Content-Type: application/json' \
  -d '{"symbols":["2330.TW","6488.TWO","0050.TW"],"days":30}'

curl 'http://127.0.0.1:8000/api/v1/stocks/2330.TW/history?period=daily&days=30'
```

Expected:

- 每檔獨立回傳成功／降級／失敗，不因單檔失敗中止批次。
- 官方正常時 `quality.status=complete`、`used_fallback=false`。
- history 回應保留原欄位並附 optional quality/provenance。
- expected date 是 `XTAI` 最近完成 session，盤中不使用當日未完整 bar。

## 4. 全倉回歸

```bash
./scripts/ci_gate.sh
python -m pytest -m "not network"
python scripts/check_ai_assets.py
```

Expected:

- 台股新增測試與既有非台股測試全部通過。
- A 股、港股、美股、日股、韓股資料路由沒有新增失敗。
- AI 協作資產與 AGENTS context 標記有效。

## 5. 非阻斷官方煙霧測試

```bash
python -m pytest -m network -k 'twse or tpex or tw_security_master'
```

Expected:

- 能解析官方目前 schema，或以明確 timeout/schema error 失敗。
- 網路波動不得改變離線 CI 結果；若 schema drift，先更新 fixture 與 contract test，
  不得放寬成無驗證接受。

## Rollback

- 移除台股官方 fetcher 註冊即可恢復原路由；保留 typed adapter 不影響非台股。
- API 新欄位均為 optional，舊客戶端可繼續使用。
- `daily_data_provenance` 是附加表；回滾時不需刪除既有 `stock_daily`。
- 主檔快照是可重建 cache，可停用刷新但應保留最後有效檔供診斷。

## Validation Record

- 2026-06-26：修正後完整離線 CI 通過（3,807 passed、1 skipped、
  6 deselected、342 subtests passed），台股與受影響模組增量回歸 128 項通過。
- 2026-06-26：TWSE、TPEx 日線、官方 ISIN 主檔及 20 檔混合批次網路煙霧測試
  4 項通過；20 檔批次約 18 秒完成，低於 300 秒驗收上限。
- 網路煙霧測試仍屬非阻斷檢查；官方服務暫時不可用時，以固定 fixtures 的離線
  契約測試作為 CI 判定依據。
