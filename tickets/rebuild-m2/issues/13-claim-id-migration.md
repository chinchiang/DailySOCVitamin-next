# 13: 宣稱 id 正規化與遷移

**What to build:** 勒索集團的寫法不同不得變成兩張卡;宣稱 id 的正規化規則改變時,歷史、封存與確認清單別名要同步遷移,舊 id 登錄的確認仍然命中。M1 已有以舊 id 命中時的提醒,但正式流程沒有傳入別名表,歷史與封存也沒有遷移。規格依據:INV-26、INV-32、§5.7(`idAliases`)。

**Blocked by:** 03(月封存)、04(歷史檔與來源新鮮度遷移)

**Status:** done

- [x] 正式流程把別名表傳給確認清單,以舊 id 登錄的確認在整輪中仍命中(INV-32)(`tests/test_pipeline.py` `ClaimIdMigrationRoundTest.test_a_confirmation_registered_with_the_old_id_still_hits`,#129)
- [x] 改變正規化規則後跑一輪:封存與歷史中的舊 id 遷到新 id,別名表記下對應,同一宣稱只有一張卡(INV-26)(`test_archive_history_and_previous_move_to_the_new_id_and_the_claim_is_not_new`;`tests/test_id_migration.py`;遷移提前到讀回之後,偏離 §7.1 字面,理由見 #129)
- [x] 遷移冪等:再跑一輪不再改動(`test_migration_is_idempotent`、`MigrateTest.test_state_already_on_current_ids_is_unchanged`,#129)
- [x] 別名表經寫檔出口寫出(`test_the_referenced_old_id_is_written_through_the_write_gate_as_an_alias`;只留確認引用的舊 id,§5.7,#129)
