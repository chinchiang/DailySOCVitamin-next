# 09: 看門狗:`confirmation-review`

**What to build:** 確認清單的診斷已寫入 `state/confirmation-diagnostics.json`(某筆一輪下來未命中任何項目、撤回缺稽核欄位 `auditIncomplete`、宣稱 id 遷移後仍以舊 id 登錄),但沒有人會看到。告警流程讀這個檔,有診斷時開或更新 `confirmation-review` 單,明細只寫在單裡;診斷清空後關單。明細不得出現在任何 `docs/` 檔案與工作流程的公開輸出。規格依據:§7.1 第 22 步、§11、AC-G07。

**Blocked by:** 01

**Status:** done

- [x] 盤點:診斷檔現有的結構與三種診斷各自的欄位(新庫 #158 說明內文(`.scratch/m3-09/inventory.md`;票面說三種診斷都已寫入,實際只有一種,依裁示一併補上))
- [x] 三種診斷各一個案例 → `failing`,單的內文列出明細(`test_confirmation_review.FailingTest`)
- [x] 診斷檔是空的或不存在 → `healthy`;檔案損毀 → 開單並寫明原因,不拋例外(`test_confirmation_review.HealthyTest`、`DamagedFileTest`;線上:看門狗第 10 次排程執行(2026-11-26 12:45 UTC)判定與開單兩步成功,確認清單是空的、沒有開單)
- [x] 同一份診斷連續多輪 → 更新同一張單,不重複開(`test_alert_issue.ConfirmationReviewKindTest`(明細有變才留言))
- [x] `docs/` 與 `run-status.json` 不含診斷明細(沿用既有測試,核對仍成立)(既有整輪測試與公開守門(核對仍成立))
- [x] 變異驗證(新庫 #158 說明內文(47 個全殺))
