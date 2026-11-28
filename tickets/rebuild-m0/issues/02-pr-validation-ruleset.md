# 02: 拉取請求(PR)驗證骨架與 main 規則集

**What to build:** 任何人開拉取請求時,自動跑一個名為 `test` 的持續整合(CI)檢查(只用固定資料、不使用機密);`main` 受規則集(ruleset)保護,只能經 PR 合併、`test` 必須通過才能合併。這是之後所有票的把關機制,所以排在所有程式票之前。規格依據:§10.2、§3.4 的 PR 流程、§12.3 `INV-45`、`INV-53`。

**Blocked by:** 01(空站台上線)

**Status:** done

- [x] 開 PR 時自動執行名為 `test` 的檢查,內容至少含一項對固定資料的測試與一項語法檢查(`tests/test_pr_validation_workflow.py` `RealWorkflowTest`:`test_real_workflow_has_no_violations`、`test_required_check_job_is_named_test`;新庫 #1)
- [x] `test` 的工作流程拿不到任何機密,也沒有部署權限(`INV-53`)(同檔 `CheckerCatchesViolationsTest`:`test_secret_usage`、`test_deploy_permission`、`test_job_permissions_must_be_exactly_contents_read`;新庫 `reports/m0-acceptance.md` §3.7)
- [x] `main` 的規則集:禁止刪除、禁止 force-push、必須經 PR 合併、`test` 必須通過;旁路只留管理員(新庫 `reports/m0-acceptance.md` §3.4;`tests/test_ruleset_definition.py`;旁路模式後來由 `always` 改為 `pull_request`(決議 N-8,新庫 #20,線上套用見該報告 L-02))
- [x] 規則集的定義檔放進儲存庫,格式可供日後每日漂移檢查直接比對(漂移檢查本身屬 M3)(`.github/rulesets/main-require-pr-and-ci.json`;`tests/test_ruleset_definition.py` `RealRulesetTest`;新庫 #1)
- [x] 驗證:直接推送(push)到 `main` 被拒(新庫 `reports/evidence/inv45-direct-push-probe.md`(#16):直推、刪除、強制推送皆被拒。限制:實測在「規則與 `main` 逐項相同、但無旁路」的臨時規則集上,不是 `main` 本身;`main` 的依據是平台回報的 `current_user_can_bypass: pull_requests_only`)
- [x] 驗證:`test` 失敗的 PR 無法合併(新庫 `reports/m0-acceptance.md` §4 探針階段 B、D:兩次 `405 Required status check "test" is failing`)
- [x] 驗證:以綁定已驗證提交的方式合併成功;驗證期間分支被改動時,合併被拒(`AC-P09`、`INV-45`)(新庫 `tools/commit_data.sh` 的 `--match-head-commit`;`tests/test_commit_data.py` `test_a_rejected_merge_is_retried_after_realigning_and_revalidating`;M1 第 24 張才完成)
