# 09: 看門狗:`confirmation-review`

**What to build:** 確認清單的診斷已寫入 `state/confirmation-diagnostics.json`(某筆一輪下來未命中任何項目、撤回缺稽核欄位 `auditIncomplete`、宣稱 id 遷移後仍以舊 id 登錄),但沒有人會看到。告警流程讀這個檔,有診斷時開或更新 `confirmation-review` 單,明細只寫在單裡;診斷清空後關單。明細不得出現在任何 `docs/` 檔案與工作流程的公開輸出。規格依據:§7.1 第 22 步、§11、AC-G07。

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] 盤點:診斷檔現有的結構與三種診斷各自的欄位
- [ ] 三種診斷各一個案例 → `failing`,單的內文列出明細
- [ ] 診斷檔是空的或不存在 → `healthy`;檔案損毀 → 開單並寫明原因,不拋例外
- [ ] 同一份診斷連續多輪 → 更新同一張單,不重複開
- [ ] `docs/` 與 `run-status.json` 不含診斷明細(沿用既有測試,核對仍成立)
- [ ] 變異驗證
