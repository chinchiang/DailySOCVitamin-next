# 07: 外部存活監控接上

**What to build:** 在平台之外建一個存活監控:`healthchecks.io` 的 check(週期 12 小時、寬限 4 小時),部署完成後才回報;超過 16 小時沒收到回報時,由外部服務通知你。看門狗與收集器同在 GitHub 平台,帳務封鎖這類平台層故障時兩者都跑不起來,外部服務是唯一獨立於平台的訊號。

特別要求:**未設定回報網址時,流程必須明確顯示「略過」,不得顯示成看起來成功。** 現行系統在未設定時會把該步驟顯示為成功,這是 2026-10 停擺約 8 天卻沒人發現的原因之一。規格依據:§4.3、§11、§0 決議 D-5。

**Blocked by:** 06(發布器介面與端到端空流程)

**Status:** ready-for-human

- [x] `healthchecks.io` 帳號與 check 已建立,週期 12 小時、寬限 4 小時(需人工操作)(擁有者自述,新庫 `reports/m0-acceptance.md` §3.8;2026-11-15 擁有者確認 check 為 up(新庫 `reports/m1-acceptance.md` §7 L-03);2026-11-23 擁有者再次確認已設定且已啟用。週期與寬限值未經獨立驗證(儀表板只有擁有者看得到))
- [x] 回報網址已存為儲存庫機密,名稱與規格書 §4.3 一致(新庫 `reports/m0-acceptance.md` §3.6:儲存庫機密清單為 `["HEALTHCHECK_PING_URL"]`)
- [x] 部署完成後才回報;部署未完成不回報(`AC-O10`)(`tests/test_deploy_workflow.py` `HeartbeatMutationTest.test_heartbeat_requires_deploy_success`;新庫 #14)
- [x] 回報網址不出現在日誌、命令列或提交內容(以標準輸入傳遞,`INV-47`)(`tests/test_heartbeat_behavior.py` `test_ping_is_sent_via_stdin_only_and_url_never_printed`;新庫 `reports/m0-acceptance.md` §3.5 日誌抽查 1)
- [x] 未設定網址時,日誌與工作流程摘要明確標示「略過外部存活回報」,該步驟不顯示成功(`tests/test_heartbeat_behavior.py` `WhenNotConfiguredTest`;`tests/test_deploy_workflow.py` `test_skip_must_be_announced`)
- [x] 回報失敗只警示,不使部署失敗(`tests/test_deploy_workflow.py` `test_ping_failure_must_not_fail_the_job`)
- [ ] 驗證:用縮短週期的測試 check,確認停止回報後外部服務確實通知(延後到 M3:決議 Q7;新庫 `reports/m1-acceptance.md` §7 L-03、§8 L1-04)
