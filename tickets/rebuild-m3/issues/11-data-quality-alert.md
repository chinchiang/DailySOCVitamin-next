# 11: `data-quality` 告警

**What to build:** 收集「成功」不代表資料可用。依公開站台的 `latest.json` 與 `run-status.json` 另開 `data-quality` 單(與 `collector-failure` 分開,互不開關):關鍵來源錯誤;關鍵來源正常但逾 stale 門檻;可用來源比例 < 0.7;封存個資清理失敗;`run-status` 未隨本輪更新;部署失敗;部署後站台 `generatedAt` 與剛部署者不一致(§7.4 部署後核對,逾時只警示並開單)。沿用舊庫 `alert_state.quality_problems`、`decide_quality` 的結構,條件依新庫 §11 的表重寫。門檻取自 `rules_table.PARAMS`。規格依據:§11、§7.4 第 3 步、S-10、INV-30。

**Blocked by:** 01、02

**Status:** done

- [x] 盤點:§11 表列的每個條件在 `run-status.json`／`latest.json` 有沒有對應欄位;沒有的列為缺口(新庫 #152 說明內文(`.scratch/m3-11/inventory.md`))
- [x] 每個條件各一個 `failing` 案例與一個邊界案例(例如可用比例剛好 0.7)(`test_data_quality.ProblemsTest`)
- [x] 全部正常 → `healthy` 並關單;收集成功不得關 `data-quality` 單,它也不開關 `collector-failure` 單(`test_data_quality.HealthyTest`、`test_alert_issue.DataQualityKindsTest`)
- [x] `run-status.json` 的 `generatedAt` 與 `latest.json` 不同 → 判為未更新(`test_data_quality.ProblemsTest`、`CannotJudgeTest`)
- [x] 部署後核對不一致或逾時 → 開單,不使部署 job 失敗(`test_data_quality.DeployTest`、`test_deploy_workflow.DeployAlertJobTest`;線上:第 52、53 次部署的 `alert` job 執行成功(判為健康、沒有開單))
- [x] 變異驗證(新庫 #152 說明內文(39 個全殺))
