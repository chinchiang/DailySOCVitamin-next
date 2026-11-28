# 01: 收集失敗告警(`collector-failure`)

**What to build:** 收集停擺時現在沒有任何告警:來源失敗時結束碼仍是 0,資料 PR 卡住只讓 job 變紅,唯一的外部訊號 healthchecks 綁在「部署成功」(M2 報告 L2-07)。把舊庫的告警判定(`collector/alert_state.py` 的 `decide`、`classify_cancelled`、`job_started`、`failure_cause`,以及 `tests/test_alert_state.py` 的對應測試)帶進新庫,依新庫「收集／提交／觸發部署」三段 job 改寫;新增告警工作流程:收集工作流程在 `main` 結束且非成功時開或更新同一張 `collector-failure` 單,註明失敗步驟、資料是否已採到、原因(規則集拒絕、合併被拒…)、保留資料的 PR 或分支與合併指令;排隊中被較新排程取代者不開單(以 job 是否真的在 runner 上開始執行區分,逾時仍算失敗);下一輪成功時留言並關單。單一律指派給 `ALERT_ASSIGNEE`(預設儲存庫擁有者),指派失敗仍開單。失敗的資料 PR 與分支(`tools/commit_data.sh` 留下的)在下一輪成功後清理(L2-13)。只帶本票用到的判定函式,`decide_quality`、`decide_visibility`、`decide_ruleset` 留給後面的票;舊庫的 `decide_evaluation`、`decide_methodology`、EXPII 相關不帶。規格依據:§11、§7.4、AC-O04、AC-O06、AC-O07、AC-G01 與 AC-G06 的告警部分、附錄 D「§7.4、§11」列。

**Blocked by:** 無

**Status:** ready-for-agent

- [x] 盤點:舊庫 `alert_state.py` 與 `collect-failure-alert.yml` 逐段標明沿用、改寫或不帶;新庫三段 job 的失敗型態(收集失敗、契約驗證失敗、資料 PR 開不成、合併被拒、部署觸發失敗)各對應到哪個判定(新庫 #143 說明內文(盤點檔 `.scratch/m3-01/inventory.md`))
- [x] 判定是純函式(輸入:事件、結論、jobs、記錄檔文字;輸出:`failing`／`healthy`／`noop` 與單行說明),測試不連網(`tests/test_alert_state.py`(`HealthyTest`、`CollectFailureTest`、`CommitFailureTest`、`UnexpectedResultTest`);新庫 #143)
- [x] 收集 job 或提交 job 失敗 → 開 `collector-failure` 單,內含失敗步驟與保留資料的 PR 或分支(AC-O04)(`test_alert_state.CommitFailureTest`、`test_alert_issue.FailingTest`、`test_commit_data.ReasonOutputTest`;線上:新庫 #148(第 36、37 次執行失敗時如實開單、留言,內文帶出步驟、原因、PR、分支))
- [ ] 排程被較新的排程取代(job 從未在 runner 上開始)→ 不開單;逾時被取消 → 開單(AC-O06)(待補:判定有測試 `test_alert_state.CollectFailureTest`,但「排隊中被取代的執行根本不會跑 alert job」這一半沒有線上證據,見新庫 #143 合併風險)
- [x] 恢復正常 → 留言並關閉該標籤全部開啟中的單(AC-O07)(`test_alert_issue.HealthyTest`、`TwoKindsOneLabelTest`;新庫 #143、#144)
- [x] 失敗的資料 PR 與分支在恢復後清理;清理失敗只警示(L2-13)(`test_commit_data.StaleCleanupTest`;新庫 #143)
- [x] 工作流程的權限最小化(`contents: read`、`issues: write`、`actions: read`),動作釘在提交雜湊;不動 `docs/**`(`tests/test_collect_workflow.py`(alert job 的結構檢查);新庫 #143。註:依裁示做成同一工作流程的 `alert` job,不是獨立的工作流程)
- [x] 線上驗證(人工項目,先經擁有者同意):在測試分支或以 `workflow_dispatch` 模擬一次失敗與一次恢復,附單的連結(失敗:collect.yml 第 36、37 次執行,新庫 #148 如實開單與留言;恢復:第 38 次執行(2026-11-25 19:23)成功後 #148 自動關閉、留下的資料 PR #150 被清理(11:31 UTC)。註:票面寫的是在測試分支模擬,實際是線上真的失敗與恢復)
- [x] 變異驗證:判定函式的每個分支(新庫 #143 說明內文)
