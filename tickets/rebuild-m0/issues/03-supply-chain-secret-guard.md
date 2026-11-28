# 03: 供應鏈與機密防護

**What to build:** 讓「不小心提交機密」與「第三方 `Actions` 被竄改」在**合併前**就被擋下:以自寫的機密樣式掃描(在持續整合的 `test` 檢查中執行,規則集要求它通過才能合併)把關,取代平台的機密掃描(secret scanning)與推送保護(push protection)——私有庫需要付費授權,無法啟用;`Dependabot` 只管 `Actions` 版本、所有第三方 `Actions` 以完整 `SHA` 固定並有檢查把關、工作流程預設權限為空。規格依據:§10.2、§12.3 `INV-47`、§4.3。

**限制(必須知道):** 掃描是「合併前」的把關,不是「推送前」的把關——含機密的提交仍會先出現在遠端的拉取請求分支上。若機密真的被推上去,必須視為已外洩並立即作廢重發,不能只靠刪提交或關閉拉取請求。

**Blocked by:** 01(空站台上線)

**Status:** done

- [x] 機密樣式掃描測試擋下含假金鑰的檔案;推送保護因授權限制不適用(`tests/test_secret_patterns.py` `PatternBehaviourTest`、`RepoIsCleanTest`;`tools/secret_scan.py`;新庫 #6)
- [x] `Dependabot` 已設定,僅針對 `Actions` 版本更新,不處理其他生態系(`tests/test_dependabot_config.py` `test_extra_ecosystem`、`test_actions_ecosystem_missing`;新庫 #6)
- [x] 現有與日後新增的第三方 `Actions` 一律以 40 位的完整 `SHA` 固定;新增未固定者時,持續整合檢查失敗(`tests/test_workflow_hygiene.py` `RealWorkflowsTest.test_every_real_workflow_passes`、`CaughtTest.test_action_pinned_by_tag`、`test_action_pinned_by_short_sha`;新庫 #6)
- [x] 每個工作流程預設權限為空,各 job 明確宣告所需權限;缺宣告者使檢查失敗(同檔 `test_missing_top_level_permissions`、`test_job_without_permissions`)
- [x] 檢查規則禁止把金鑰放進命令列、日誌或網址(以標準輸入傳遞,`INV-47`)(同檔 `test_secret_in_command_line_argument`、`test_secret_echoed`、`test_secret_only_allowed_before_the_pipe`、`test_shell_trace_enabled`)
- [x] 驗證:含測試用假金鑰(執行期組出,不使用真實金鑰)的檔案進入拉取請求後,`test` 檢查失敗,且規則集擋住合併(新庫 `reports/m0-acceptance.md` §4 探針階段 B:run `41282637832`,`test` 失敗、合併回 405)
- [x] 驗證:故意加入一個以版本標籤(而非 `SHA`)引用的 `Actions`,檢查失敗(新庫 `reports/m0-acceptance.md` §4 探針階段 D:run `41282739067`,`test` 失敗、合併回 405)
