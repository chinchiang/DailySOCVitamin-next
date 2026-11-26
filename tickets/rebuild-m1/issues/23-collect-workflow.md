# 23: 收集工作流程

**What to build:** 排程的收集工作流程:臺北 08:23、19:23 各一次(`cron` 為 `23 0,11 * * *` UTC),收集 job 40 分鐘逾時、併發群組只保留一個等待中的執行;先跑測試與編譯檢查(不得使用任何機密)、再收集、再過公開守門、再產生資料。權限最小化:收集步驟拿不到 `GITHUB_TOKEN`,token 只在提交步驟以環境變數提供。**本張只做到「守門通過 → 上傳產物」,不提交、不部署**(2026-11-11 決定);合併後觸發部署與 healthchecks 的人工步驟移到第 24 張。規格依據:§3.4、§7.4、§10.2、`INV-49`/`53`。

**Blocked by:** 20(收集主流程組裝與 latest.json 完整契約)、22(公開守門完整版)

**Status:** done

- [x] 排程與併發設定符合 §3.4;被取代的執行不開失敗單的行為在 M3 實作,本張不處理(`collect.yml`:cron `23 0 * * *`、`23 11 * * *`,`timeout-minutes: 40`,`cancel-in-progress: false`;`tests/test_collect_workflow.py` 的 `test_triggers`、`test_concurrency_and_timeout`)
- [x] 收集 job 的權限只有規格列出的三項,解析外部 feed 的步驟拿不到 `GITHUB_TOKEN`;檢查器能抓到違反(`INV-49`)(現況比票面更嚴:第 24 張把提交拆成獨立的 commit job 後,收集 job 只有 `contents: read`、`persist-credentials: false`;`test_permissions`、`test_secrets_and_tokens_in_code_running_steps` 以 `workflow_lint` 掃真實工作流程,並證明能抓到違反)
- [x] 測試與編譯檢查不使用任何機密(`INV-53`)(收集 job 沒有任何 `secrets.*`;`test_secrets_and_tokens_in_code_running_steps`)
- [x] 守門失敗時不提交,且流程明確標示失敗原因(`test_step_order_and_presence`、`test_commit_before_gate_is_caught`、`test_stderr_is_kept`;commit job 提交前再跑一次 `collector.public_gate`)
- [x] 守門通過才上傳產物(`docs/data/`、`state/`,保留 7 天),不提交、不部署;至少一次排程觸發的執行成功並產出產物(附執行連結)(第一次 `schedule` 執行 [`43012168338`](https://github.com/chinchiang/DailySOCVitamin-next/actions/runs/43012168338)(2026-11-11 19:28 臺北)collect 成功,產物 `collected-data-43012168338` 到期 2026-11-18;`test_upload_before_collection_is_caught`、`test_upload_conditions_content_and_retention`。「不提交、不部署」是本張當時的範圍,提交與部署由第 24 張在獨立 job 加上)
