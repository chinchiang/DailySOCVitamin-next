# 08: 看門狗:`repo-visibility` 與 `ruleset-drift`

**What to build:** 儲存庫必須維持 Private(含程式、確認清單與來源帳);改為 Public 等同公開全部內容與 git 歷史。每日檢查:非 Private 即開 `repo-visibility` 單,查詢失敗屬「無法判定」只留警示。另每日比對線上規則集與定義檔(`.github/rulesets/main-require-pr-and-ci.json`):規則、參數(含預設值)、旁路對象與模式、生效狀態、`main` 上另有其他規則集;Pages 來源必須是 GitHub Actions。旁路名單需 `RULESET_READ_TOKEN`,查詢失敗屬無法判定。沿用舊庫 `alert_state.decide_visibility`、`ruleset_drift`、`decide_ruleset` 與 `ruleset-drift.yml`,依新庫的規則集定義調整。機密的設定由擁有者做。**開工前待決**:新庫是否已設 `RULESET_READ_TOKEN`(沒設時旁路名單的比對只能回報無法判定)。規格依據:§10.2、§11、AC-P06、AC-G11。

**Blocked by:** 01

**Status:** ready-for-agent

- [x] 盤點:舊庫兩個判定與工作流程;新庫規則集定義檔的欄位;`RULESET_READ_TOKEN` 是否已設(問擁有者)(新庫 #157 說明內文(`.scratch/m3-08/inventory.md`);`RULESET_READ_TOKEN`:擁有者 2026-11-26 答「還沒設,之後會設」)
- [x] `private` 為 `false` → `failing`;為 `true` → `healthy`;空值或查詢失敗 → `noop` 加警示(AC-P06)(`test_repo_guard.VisibilityTest`)
- [ ] 規則、參數、旁路對象、旁路模式、生效狀態任一不同,或 `main` 上另有規則集 → `failing`,說明列出差異(AC-G11)(待補:線上尚未比對旁路名單,因為 `RULESET_READ_TOKEN` 還沒設;見新庫 #157)
- [x] Pages 來源不是 GitHub Actions → `failing`(AC-G11)(`test_repo_guard.PagesTest`)
- [x] 恢復後關單(`tests/test_alert_issue.py`(三個新種類的開、關單))
- [x] 線上驗證(人工項目,由擁有者決定做不做):不實際把庫改為 Public;以手動觸發核對現況判為 `healthy`,並以測試資料驗證 `failing` 的路徑(裁示改為「以合併後的排程執行為證」:看門狗第 9 次排程執行(2026-11-26 06:48 UTC,新庫 Actions 執行 45770802550)`repo` job 成功;可見性 `healthy`(Private)、規則集 `healthy`(與定義檔一致,本輪未比對旁路名單,有預期的警示)、Pages 來源 `healthy`(GitHub Actions);`failing` 的路徑以測試為證)
- [x] 變異驗證(新庫 #157 說明內文)
