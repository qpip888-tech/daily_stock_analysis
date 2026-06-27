# GitHub Spec Kit 中文使用說明

本專案使用 GitHub Spec Kit `0.11.6` 與 Codex skills，先整理需求、技術方案與
工作項目，再開始實作。這些設定只適用於目前 repository。

## 專案位置

- 專案憲章：`.specify/memory/constitution.md`
- 工作流程與模板：`.specify/`
- Codex skills：`.agents/skills/`
- 功能規格與計畫：`specs/`

## 建議流程

```text
$speckit-constitution
        ↓
$speckit-specify
        ↓
$speckit-clarify（選用）
        ↓
$speckit-plan
        ↓
$speckit-tasks
        ↓
$speckit-analyze（選用）
        ↓
$speckit-implement
        ↓
$speckit-converge
```

## 指令用途

- `$speckit-constitution`：建立或修改專案原則。
- `$speckit-specify <功能描述>`：建立使用者導向的功能規格。
- `$speckit-clarify`：釐清規格中的模糊或高風險事項。
- `$speckit-plan`：決定技術方案、資料模型、介面與驗證方法。
- `$speckit-tasks`：將規格及計畫拆成可執行工作。
- `$speckit-analyze`：檢查憲章、規格、計畫與工作是否一致。
- `$speckit-implement`：依工作清單逐項實作及驗證。
- `$speckit-converge`：檢查剩餘工作並補回工作清單。
- `$speckit-checklist`：產生需求品質檢查表。
- `$speckit-taskstoissues`：將工作轉成 GitHub Issues；執行前必須確認權限
  與正確的 GitHub `origin`。

## 本專案的品質門檻

- 每項功能先建立可追溯的規格、驗收條件、邊界案例與成功指標。
- 台股資料需記錄來源、資料日期、擷取時間及品質狀態。
- `.TW`、`.TWO`、交易日曆、幣別與交易規則不得與其他市場混用。
- 缺漏、過期或備援資料必須明確標示，LLM 不得自行補寫。
- 行為變更需有自動化測試；無法自動化時需留下可重複人工驗證步驟。
- API Key、Token、密碼及憑證不得提交 Git 或出現在日誌。

## 開始台股官方資料功能

```text
$speckit-specify 新增 TWSE 與 TPEx 官方資料提供者，支援台股證券主檔、
收盤日行情、資料品質狀態及 Yahoo Finance 備援
```

建立規格後，先閱讀 `spec.md`，確認第一個 P1 使用者故事可獨立交付，再執行
`$speckit-plan`。實作前應確認 `spec.md`、`plan.md` 與 `tasks.md` 的每項需求
都有驗證方式。

## 查看版本

```bash
specify --version
uv --version
```
