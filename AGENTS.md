# AGENTS.md

臺灣資安威脅情資儀表板(DailySOCVitamin 重製版)。規格以 `SPEC.md` 為準(目前 0.7.2);工作分期見其 §15.1。

## 語言

- 回覆、提交訊息、拉取請求（PR）說明內文、程式註解:一律正體中文、臺灣慣用語(程式、檔案、預設、資料、網址、介面、字串);不得出現簡體字或中國大陸用語。
- 專有名詞用中/英雙語,例如 來源帳（source ledger）;只有一定要英文的地方才用英文(識別字、路徑、指令、引用的輸出)。

## 測試與規則表

- 完整測試:`python3 -B -m unittest discover -s tests`(CI 同此指令)。
- 規則表是宣告式資料(`collector/rules_table.py`),黃金檔 `tests/golden/rules-table.json` 由它序列化:
  `python3 -B -m collector.rules_table > tests/golden/rules-table.json`。
- **規則變更紀律**:改動規則表的拉取請求,必須同時重產黃金檔並遞增 `RULES_VERSION`(`YYYY-MM-DD` 加可選字母)。
- 門檻與天數的唯一來源是 `rules_table.PARAMS`,其他模組從這裡取值,不另寫一份。
- 規則表探針資料寫成 `{**基底, "鍵": 值}`,不要用 `dict(基底, 鍵=值)`(確認欄位寫入掃描會攔下)。
- 寫檔只經 `collector/write_gate.py`;`docs/**` 的變動會觸發部署,不相關的票不要動它。

## 工作方式

- 先盤點缺漏並列出,**經使用者確認後才動手**;測試先行(先提案測試縫並確認,再一次一個紅綠循環)。
- 變異驗證:改動的邏輯要做變異驗證,存活變異若不是等價變異就補測試,再整批重跑。
- 拉取請求說明內文固定三段:摘要／證據／合併風險。
- **合併與設定由使用者做**:不自行合併拉取請求、不改 GitHub Actions 權限與儲存庫設定。合併後用 API 核對,列出待清理分支,等使用者說「確認刪除」才刪。
- 沒有寫入的那一輪要明說「沒有寫入」,不要宣稱有修改。

## 暫存與報告

- 架構報告(`improve-codebase-architecture` 產生的)與其他需要留存的草稿放 `.scratch/`(例如 `.scratch/architecture/`),**不要放 `/tmp`**:關機後會清除。
