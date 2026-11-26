# 15: 封存與歷史的個資自動清理

**What to build:** 個資樣式的清理不只作用於當輪輸出:封存與歷史中既有的內容,以及讀回的上一輪 `latest.json`,也要在寫出前清理。M1 只做了當輪輸出;本票補上封存、歷史與上一輪的整合測試。另外,舊系統的月封存(舊庫 `docs/data/archive/`)暗網紀錄**未遮蔽**:`victimName` 是受害者原名、`summary` 是 leak site 原文(新庫 #101 讀回時發現);讀入舊封存時(含第 17 張回放)要先經同一套清理。規格依據:AC-P02、§7.1 第 2～3 步(SPEC 第 725～726 行)、M1 遺留 L1-03。

**Blocked by:** 03(月封存)、04(歷史檔與來源新鮮度遷移)

**Status:** done

- [x] 封存或歷史中已存在含個資樣式的內容時,下一輪寫出前被清理(整合測試)(`tests/test_pipeline.py` `PiiCleanupRoundTest`:`test_an_unmasked_record_in_a_month_nothing_else_touches_is_cleaned`、`test_an_event_title_already_in_the_history_is_cleaned_even_when_its_item_is_gone`、`test_a_legacy_format_month_with_raw_victims_is_cleaned`、`test_a_record_that_cannot_be_cleaned_is_dropped_with_a_privacy_warning_and_the_round_goes_on`;歷史事件只清得掉個資樣式,清不掉標題裡未遮蔽的原名,已寫進 SPEC §10.3;回放工具 `tools/legacy_replay.py` 未套用清理:它不寫封存、報告不含名稱,見新庫 #136 合併風險第 1 點,要不要套用另開票決定;新庫 #136)
- [x] 讀回的上一輪 `latest.json` 含個資樣式時,不會經由回填或比較帶進本輪輸出(L1-03)(`tests/test_pipeline.py` `test_an_unmasked_claim_in_the_previous_round_does_not_reach_any_file`,先斷言上一輪確實讀到原名;新庫 #136)
- [x] 清理規則與當輪輸出共用同一套(不另寫一份)(封存以寫檔出口的 `pii.mask_item` 判斷要重寫的月份,遮蔽仍只在寫檔出口;事件標題用 `pii.mask_title`,規則取自 `mask_item` 對 `title` 的同一份設定;`tests/test_archive.py` `UncleanMonthsTest`、`tests/test_history.py` `ScrubEventsTest`、`tests/test_pii_masking.py` `MaskTitleTest`;變異驗證 19 個全殺;新庫 #136)
