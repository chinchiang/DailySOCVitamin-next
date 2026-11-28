# 15: 規則變更紀律檢查與最小回放差異工具

**What to build:** 規則變更一律經拉取請求,說明內文(body)必須有『變更內容』『還原方式』『連帶影響的項目』三節,並附**由工具產生**的回放差異報告。本張同時做**最小版回放差異工具**:同一批固定輸入分別跑舊(基準分支)、新兩版判定層,逐項列出判定欄位的差異(`priority`、`priorityRule`、`admiralty`、`confidence`、`action`、`owner`、`sla`、`assessment.*`)。持續整合（CI）核對說明內文所附的差異筆數等於工具實際輸出。以封存為輸入的完整回放屬 M2(`AC-C02`)。規格依據:§6.13、決議 V-2、決議 6。

**Blocked by:** 14(規則表黃金檔完整化)

**Status:** done

- [x] 拉取請求改動判定層相關檔案但說明內文缺『還原方式』或『連帶影響的項目』時,檢查失敗(`AC-C01`)(新庫 #45;`tests/test_pr_body_check.py` `SectionsTest.test_each_missing_section_is_named`、`BodyCliTest.test_a_missing_section_fails`;實際 PR #46 改 `claims.py` 附齊各節後 CI 通過;現行比原文嚴:「變更內容」也必須有、各節不得空白)
- [x] 黃金檔相對 `main` 內容有改動但 `rulesVersion` 未遞增,或版本遞增但內容無改動(空遞增),檢查失敗(`AC-C08`)(新庫 #44;`tests/test_rule_discipline.py` `VersionProblemsTest.test_content_change_without_a_bump_fails`、`test_a_bump_without_any_content_change_is_an_empty_bump`、`GoldenCliTest.test_empty_bump_fails_with_exit_1`)
- [x] 說明內文所附的回放差異筆數與工具實際輸出不同時,檢查失敗(`AC-C09`)(`tests/test_pr_body_check.py` `CountLineTest.test_mismatch_names_both_numbers`、`BodyCliTest.test_a_wrong_count_fails_and_says_what_the_tool_found`)
- [x] 回放工具對固定輸入列出的欄位涵蓋判定層全部輸出欄位,並有『兩版相同時差異為 0』與『刻意改一條規則時差異恰為預期』的測試(`tests/test_replay.py` `ReplayTwoVersionsTest.test_two_identical_versions_have_zero_differences`、`test_deliberately_changing_one_rule_gives_exactly_the_expected_difference`、`FieldCoverageTest.test_every_touched_field_is_replayed_or_explicitly_excluded`;中間量依 `replay.NOT_REPLAYED` 列明理由後不比對)
- [x] 不使用任何機密(`INV-53`)(`tests/test_pr_validation_workflow.py` `RealWorkflowTest.test_real_workflow_has_no_violations`、`CheckerCatchesViolationsTest.test_secret_usage`/`test_pull_request_target`)
