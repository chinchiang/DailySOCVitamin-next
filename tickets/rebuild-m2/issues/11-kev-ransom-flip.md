# 11: KEV 勒索旗標翻轉

**What to build:** KEV 的 `knownRansomwareCampaignUse` 由 Unknown 翻成 Known 時,即使該漏洞早已在清單裡,也要重新補進並判 P0。私有快照記錄各 CVE 的旗標,與當輪資料同一次提交;首次執行只建基準。兩種異常要擋:結構異常(超過半數缺欄位、或上一輪有 Known 本輪為 0)時沿用上一輪快照;數量異常(單輪翻轉超過門檻)時不補 P0、保留基準、降級並警示。補進的項目沿用原 id、記 `kevRansomFlip`,翻轉紀錄保留 60 天;補進時自封存取回原項目。門檻在規則表參數定義。規格依據:§6.5.1、§5.1、AC-V01～V06。

**Blocked by:** 03(月封存)

**Status:** done

- [x] AC-V01 快照中 Unknown→Known 時補進並判 P0,沿用原 id、帶 `kevRansomFlip`(`tests/test_pipeline.py` 的 `KevFlipRoundTest.test_ac_v01_…`:8 月收錄的 CVE 於 11 月翻轉 → P0／R-KEV-RANSOM／ESCALATED,封存就地升級;`tests/test_cisa_kev.py` 的 `RansomFlipTest` 涵蓋目錄重建與封存原項目兩條路徑;新庫 #120)
- [x] AC-V02 KEV 取得失敗時快照不動(`test_ac_v02_a_failed_catalog_leaves_the_snapshot_untouched`、`test_a_failed_catalog_keeps_a_known_flip_on_the_board`;新庫 #120)
- [x] AC-V03 翻轉 21 筆時不補 P0、保留基準、降級並警示;20 筆照常(門檻取自規則表參數)(`tests/test_kev_flags.py` 的 `test_twenty_flips_are_normal_and_twenty_one_are_suspect`、`test_too_many_flips_do_not_raise_window_entries_either`;門檻取自 `PARAMS.kevFlipSuspect`,`tests/test_rules_golden.py`;新庫 #120)
- [x] AC-V04 首次執行只建基準,不補任何項目(`test_first_run_only_builds_the_basis`;新庫 #120)
- [x] AC-V05 超過半數缺欄位、AC-V06 上一輪有 Known 本輪為 0:視為結構異常,沿用上一輪快照(`test_more_than_half_missing_the_field_is_a_structural_anomaly`、`test_no_known_this_round_after_a_known_basis_is_a_structural_anomaly`、`RansomFlagOfWindowEntriesTest` 雙向沿用;新庫 #120)
- [x] 快照經寫檔出口寫出,與當輪資料同一次提交;翻轉紀錄超過 60 天移除(`test_the_snapshot_goes_through_the_write_gate_and_holds_the_whole_catalog`、`test_flip_records_are_kept_sixty_days_and_only_while_the_basis_is_known`;資料 PR #121 的提交同時含快照與 `latest.json`;新庫 #120)
