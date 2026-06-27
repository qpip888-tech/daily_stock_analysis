# 台股官方資料

系統以台灣證券交易所（TWSE）及證券櫃檯買賣中心（TPEx）的官方月度個股日成交
資料作為台股收盤行情第一來源。上市代碼使用 `.TW`，上櫃代碼使用 `.TWO`；
裸代碼只在官方證券主檔能唯一識別時解析。

## 標準欄位與單位

- 日期：Gregorian `YYYY-MM-DD`
- 價格與成交金額：新台幣
- 成交量：股
- TPEx 原始成交張數與成交仟元會各乘以 1,000
- 暫停交易、缺失或無法解析的數值保留為空值，不補成 0

最新完整資料日由 `XTAI` 交易日曆及 `Asia/Taipei` 收盤時間判定。盤中、假日或
休市日會使用最近完成的交易日。

## 品質狀態

- `complete`：官方資料包含預期交易日且核心欄位完整
- `fallback`：官方失敗，Yahoo Finance 提供同日完整資料
- `partial`：資料日正確但部分欄位缺失
- `stale`：實際資料日早於預期交易日
- `unavailable`：沒有最低可用的日期與收盤價

備援、過期與部分資料會保留來源嘗試及警告。`stale` 與 `unavailable` 不得被描述
為最新完整行情。

## API 操作

```bash
curl -X POST http://127.0.0.1:8000/api/v1/stocks/tw/security-master/refresh
curl http://127.0.0.1:8000/api/v1/stocks/tw/security-master/status
curl 'http://127.0.0.1:8000/api/v1/stocks/tw/resolve?query=2330'
curl -X POST http://127.0.0.1:8000/api/v1/stocks/tw/daily/refresh \
  -H 'Content-Type: application/json' \
  -d '{"symbols":["2330.TW","6488.TWO"],"days":30}'
```

啟用管理員認證時，上述 `/api/v1/*` 操作沿用既有 session cookie 保護。

## 快照與故障處理

證券主檔快照位於 `data/cache/tw_security_master.json`。新資料通過格式、唯一代碼、
商品分類與最低筆數驗證後才會原子置換；更新失敗時保留最後有效快照並標示 stale。
官方行情失敗後才會呼叫 Yahoo Finance，不會在官方成功時額外混入備援資料。
