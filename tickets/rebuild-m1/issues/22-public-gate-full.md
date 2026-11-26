# 22: 公開守門完整版

**What to build:** 把 M0 的最小版守門補到完整強度:標記掃描加入同形字母折疊與 URL、CSS 跳脫解碼;私有比對納入確認清單非白名單欄位的值(含 `retracted_reason`)、位元組、正規化 JSON 與子物件重疊;路徑白名單的 `data/` 檔名模式涵蓋 M1 實際產出的全部檔案;`run-status.json` 鍵名白名單與規格一致。守門在提交前與發布前各通過一次。規格依據:§10.1 檢查 1~4、`INV-40`~`42`。

**Blocked by:** 08(確認清單)、20(收集主流程組裝與 latest.json 完整契約)

**Status:** done

- [x] `AC-P` 共 13 項中屬本張者(`AC-P03`、`P04`、`P05`、`P14`)有對應測試(M0 已做的最小版項目補強到完整強度);其餘歸屬:`P01`、`P10`、`P11`、`P13` 第 21 張;`P07` 部署端 M0、提交端與 `P09` 第 24 張;`P02` M2 封存;`P06`、`P08`、`P12` 人工驗證(M0 驗收報告)(新庫 #53;`tests/test_public_gate.py`:P03 `G3MarkingTest`、`G3EvasionTest`,P04 `G4PrivateOverlapTest`,P05 `G2KeyTest.test_unknown_key_fails`,P14 `G4ConfirmationMatchTest`)
- [x] 確認清單以正式名稱、`id` 或 `cve` 登錄並命中時,主流程寫出的 `docs/` 通過守門(`AC-P14`)(`tests/test_pipeline.py` `PublicGateRoundTest.test_confirmations_that_hit_still_pass_the_gate`,三種 match 都先斷言確實命中)
- [x] `TLP:AMBER` 字樣以全形、HTML 實體、`\u` 跳脫、同形字母、URL 跳脫、CSS 跳脫等寫法放入 `docs/` 都使守門失敗(六種寫法都有失敗測試:`test_tlp_text_in_page_fails`、`test_tlp_text_in_script_fails`、`test_json_escape_in_raw_text_fails`、`G3EvasionTest.test_each_evasion_in_a_page_fails`)
- [x] 確認清單 `note`、`retracted_reason` 的文字出現在 `docs/` 任何檔案都使守門失敗(`AC-G03`、`AC-G13`)(`G4PrivateOverlapTest` 的 `test_note_text_anywhere_fails`、`test_retracted_reason_fails` 等;2~7 字的短值依 §10.1 只比對整個相等的 JSON 值或鍵,見 `G4ShortSecretTest`)
- [x] `AC-G02`~`AC-G08` 中屬守門與發布面向的項目有對應驗證(M0 已完成的最小版只補整合驗證;`AC-G07`、`AC-G08` 的資料面在第 8 張);守門失敗時不提交、不部署、站台維持上一份(`AC-P07`)(收集端 `test_collect_job.py`、提交端 `test_collect_workflow.py` `test_commit_before_gate_is_caught`、部署端 `test_deploy_workflow.py`、發布層 `test_publisher.py` `test_previous_stage_is_untouched_when_gate_fails`;現況守門跑三次:收集後、提交前、部署前)
- [x] 失敗訊息只列檢查編號與路徑,不印出被比對的私有內容(`OutputDisciplineTest.test_cli_exit_codes_and_no_private_content`、`G4ShortSecretTest.test_the_failure_message_does_not_show_the_secret`;訊息另附一句固定說明,不含私有內容)
