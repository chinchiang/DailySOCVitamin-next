# 22: 雙聚合器交叉與別名的遺留問題

**What to build:** 第 21 張第 2 項(PR #248)審查時順帶發現的行為,都是舊版就有、不是 #248 造成的;擁有者 2026-12-10 裁示另開這張票。
每一項先盤點(重現、對照 SPEC、查線上資料有沒有發生過),做法由擁有者決定後再動手。改到 `collector/darkweb_cross.py`、`collector/events.py` 等判定層檔案時,說明內文附三節與兩行計數。
規格依據:INV-13、§6.3、§7.3、§6.10。

**Blocked by:** 無

**Status:** done

- [x] 只有部分相符時結果取決於順序:兩筆 Ransomware.live(如「Acme Corporation Inc」「Acme Corporation Ltd」)與同一則 RansomLook(「Acme Corporation」)都只是部分相符時,排在前面的拿到佐證 2 與 `mergedIds`。一則貼文仍只佐證一張卡,不違反 INV-13;要不要改成與順序無關(例如名稱最接近者優先),由擁有者決定(擁有者 2026-12-10 裁示 A:不改程式,依兩邊的清單順序先到先得——先依 Ransomware.live 逐筆、每筆取 RansomLook 第一則尚未用過的;SPEC §6.3 寫明;`test_darkweb_cross.NoInflationTest.test_partial_matches_competing_for_one_post_go_to_the_first_listed`、`test_one_card_partially_matching_several_posts_takes_the_first_listed_post`;PR #250)
- [x] 宣稱 id 相同但日期差超過容差:RansomLook 那筆不成卡(§6.3 判定不是同一宣稱,§7.3「只出現在任一聚合器者以單源未核實保留」看來應該保留);#248 之後它也不能再被其他日期相近的部分相符卡使用(經查不是 bug:§6.3「同一宣稱身分只看集團與受害者」,日期相近只是能否互相佐證的條件,所以是同一宣稱、一張卡、兩筆不互相佐證;「不能被其他部分相符卡使用」也是正確行為。SPEC §7.3 補寫;既有測試 `SameClaimTest.test_posts_more_than_two_days_apart_do_not_corroborate_and_keep_one_card`、#248 的 `test_an_exact_match_that_cannot_corroborate_is_not_lent_to_a_partial_match_either`;PR #250)
- [x] Ransomware.live 自己重複列出同一宣稱:兩張卡都與同一筆 RansomLook 完全相符、各得佐證 2(一則貼文佐證兩張卡,違反 INV-13)(正式流程不會發生:收集端已把同一宣稱的重複列出併成一筆,`test_ransomware_live` 的 `test_an_old_listing_does_not_hide_a_fresh_relisting`、`test_duplicates_inside_the_supplement_list_collapse_to_one_item`、`test_a_recent_duplicate_of_a_taiwan_claim_is_one_item_with_tw`;`pipeline._unique_by_id` 在交叉比對之後,另保證寫出的 id 不重複;擁有者 2026-12-10 裁示以此結案)
- [x] 跨輪的別名與卡並存:2026-12-10 的封存有 20 筆「`mergedIds` 指向的 id 本身也是一張卡」(11 月 17 筆、12 月 3 筆;18 筆是暗網跨輪,2 筆是 `cert_enisa` 同來源)。查 `events.update` 對別名的處理會不會因此少算事件或 KPI,以及這是否為 §6.3「部分相符只在同一輪記憶體內做」已接受的結果(20 對都沒有事件,線上 KPI 影響 0;18 對暗網是 §6.3「隔輪只能完全相符」的已知結果,2 對 `cert_enisa` 是 §4.2 鏡像來源已接受的「不同輪多一張卡」;擁有者 2026-12-10 裁示 A,SPEC §6.3 補寫;PR #250)
- [x] 變異驗證(有改程式的項目)(四件都沒有改程式;兩個鎖定測試以三個順序變異驗證有效——後到者得、拿掉「已用」檢查、RansomLook 倒序走訪,都被殺死;PR #250)
