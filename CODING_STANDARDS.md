# CODING_STANDARDS.md

審查（review）時逐條對照的判斷類規則。機械規則(唯一寫檔出口、只用標準函式庫、黃金檔版本、判定層 PR 說明內文)由測試與持續整合（CI）鎖住,不列在這裡。

## 前提先成立

整合測試先斷言前提真的發生(確認有命中、項目有寫出、遮蔽有套用),再斷言結果。前提沒發生時,「守門通過」「檔案裡找不到原名」這類結果也會成立,測試就驗不到東西。

- 例:`tests/test_pipeline.py` 的 `PublicGateRoundTest` 先斷言 `independentConfirmation` 確實落在預期的項目上,再斷言守門通過。

## 獨立來源

預期值取自被測程式以外的來源:固定資料檔的字面內容、手算(時區、雜湊長度)、`SPEC.md` 的條文或驗收表。由被測函式算出預期值的測試,結果必然一致,驗不到東西。

- 查詢實際命中與日期換算的工具見 `AGENTS.md`「找東西」。
- 例:`tests/test_explain.py` 的預期值取自 `collector/watchlist.json` 的關鍵字清單與手算的臺北時間。

固定了時間點(`now`)的測試,輸入也要固定:用固定資料,或從工作樹複製後先刪掉晚於 `now` 的部分。排程每輪都會讓已提交的資料變多或改變(`docs/data/`、`state/`),而資料拉取請求的驗證會在新資料上重跑全套測試,依賴當下內容的測試會在某一輪突然變紅、擋下收集。讀已提交資料的測試(例如 `tests/frontend/app.test.js` 的 `LIVE`)只斷言任何合法的一輪都成立的性質。

- 例:舊庫 #163。`test_ci_batch6.py` 的 `test_main_summary_never_shows_non_independent_month` 把 `now` 固定在 2026-10-20,卻複製整個 `evaluation/`;11/07 排程建立 `2026-11.json` 後測試取到「未來」樣本,排程收集連續失敗 9 天。修法是複製後刪掉晚於 `now` 的樣本。
- 例:`tests/frontend/app.test.js` 第一個測試讀 `LIVE`,只斷言「P0/P1 頁含每筆 P0/P1」「每個來源都列在來源頁」「`generatedAt` 是臺北時間」,不寫死筆數或標題。

## 公開邊界

新增的輸出(警示、診斷、欄位)要明確選定去向:

| 去向 | 公開程度 | 可放的內容 |
|---|---|---|
| `docs/**`(含 `run-status.json`) | 公開站台 | 經公開化處理的內容 |
| `state/**` | 私有庫 | 診斷、狀態 |
| stderr 日誌 | 私有庫的 Actions 日誌 | 確認清單的列號、鍵名等明細 |

- 分析師輸入的內容(確認清單的 `note`、`retracted_reason`、`match` 的值)只出現在 `state/**` 與 stderr 日誌。
- 暗網受害者的原始資料只存在於同一輪的記憶體:落地的檔案(`docs/**` 與 `state/**`)一律經 `write_gate` 遮蔽,stderr 日誌也只見遮罩(§10.3)。
- 例:確認清單警示只印到 stderr,不進 `run-status.json`(#54);未命中監控名單的暗網簡介不落地(§10.3、#52)。
