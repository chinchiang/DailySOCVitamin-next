# 09: 來源帳讀取與人工覆蓋

**What to build:** 讀取來源帳的人工欄位(`manual_reliability`、`manual_basis`、`contradicted_claims`、`confirmed_claims_adjustment`)與自動欄位(只讀;自動欄位的計算屬 M3),供 `Admiralty` 來源可靠度使用。缺檔或 JSON 損毀整輪中止;欄位型別錯誤(非數字、非物件)一律視為 0 或空帳,不得使整輪中止。判定時使用『上一輪結束時』的帳。倉庫內提供兩個空的、結構有效的帳檔。營運可用率(`runs_observed`)永遠不得單獨調高可靠度等級。規格依據:§5.9、`INV-50`、`INV-61`。

**Blocked by:** 04(宣告式規則表骨架、rulesVersion 與黃金檔驅動測試框架)

**Status:** done

- [x] 來源帳缺檔或 JSON 損毀時整輪中止,不得以空帳發布(`INV-50`)(新庫 #34;`tests/test_source_ledger.py` `FailClosedTest.test_missing_files`、`test_one_corrupt_file_aborts_even_if_the_other_is_fine`、`test_there_is_no_way_to_get_an_empty_ledger_from_missing_files`;`tests/test_pipeline.py` `MainTest.test_abort_exits_2_without_writing`)
- [x] 欄位型別錯誤時視為 0 或空帳並繼續,同一個輸入不會讓整輪中止(`TypeToleranceTest.test_a_source_entry_that_is_not_an_object_is_an_empty_ledger`、`test_counts_that_are_not_numbers_are_zero`、`test_json_nan_and_infinity_are_zero`)
- [x] 只有同時有 `manual_reliability`(A–F)與非空 `manual_basis` 時,人工值才覆蓋可靠度(`ReliabilityOverrideTest.test_both_manual_fields_override_the_grade`、`test_manual_grade_alone_or_basis_alone_does_not_override`;現行設計另規定官方 A 級來源永不被覆蓋,見 `test_an_official_source_is_never_overridden`)
- [x] 有效的人工確認數 = 自動累計值 + `confirmed_claims_adjustment`(`FieldOwnershipTest.test_effective_confirmed_is_automatic_plus_adjustment`:5+2=7、5-2=3,下修不低於 0)
- [x] `runs_observed` 單獨存在時,可靠度等級不變(`INV-61`)(`ReliabilityOverrideTest.test_uptime_alone_never_changes_the_grade_inv_61`)
- [x] 倉庫提供兩個空帳檔,分別由人工與收集器寫入,互不覆蓋(`CommittedFilesTest.test_both_empty_ledger_files_ship_with_the_repo`;`FieldOwnershipTest.test_automatic_fields_in_the_manual_file_are_ignored`/`test_manual_fields_in_the_automatic_file_are_ignored`;收集器寫自動檔屬 M3)
