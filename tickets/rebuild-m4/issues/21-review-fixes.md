# 21: 審查發現的四個 bug(網址跳脫、雙聚合器重複佐證、重判防護、警示公開化遮太多)

**What to build:** 2026-12-10 對整個 repo 的審查找到四個 bug,四項都已在本機重現。擁有者同日裁示:開這張票、分三個 PR(前端／`darkweb_cross`／`rejudge` 加 `public_warning`),各項做法見下。
規格依據:AC-F01、F-9(前端跳脫)、INV-13、§6.3、§7.3(雙聚合器)、INV-16、§7.2、§6.11(重判)、§5.5、§10.1 G3(警示公開化)。

**Blocked by:** 無

**Status:** done

- [x] 前端網址屬性跳脫:`docs/app.js` 的 `createRenderer` 對網址先過濾協定、再跳脫,四個 `href` 呼叫點一次修好;惡意字串語料補「合法 http(s) 網址但含引號」的案例,整頁安全測試涵蓋每個網址欄位;正常網址的 `&` 變成 `&amp;`(`tests/frontend/app.test.js`「網址欄位:通過協定過濾的網址仍要跳脫,標題、來源、確認證據三種連結都是(M4 第 21 張)」、`tests/frontend/fixtures/hostile.js` 新增兩個「合法 https 網址但含引號」的字串;PR #247)
- [x] 雙聚合器:Ransomware.live 某筆與 RansomLook 完全相符時,該 RansomLook 貼文不得先被前面的部分相符借走;兩種清單順序結果相同,同一輪沒有卡的 `mergedIds` 指向另一張卡(INV-13);改到判定層檔案,說明內文附三節與兩行計數(「兩種清單順序結果相同」只限有完全相符的情況,只有部分相符時仍取決於順序,擁有者 2026-12-10 裁示另開第 22 張;`test_darkweb_cross.NoInflationTest.test_a_ransomlook_post_that_matches_exactly_is_not_lent_to_a_partial_match`、`test_an_exact_match_that_cannot_corroborate_is_not_lent_to_a_partial_match_either`、`test_no_card_lists_another_card_of_the_same_round_as_merged`;說明內文三節與「回放差異筆數:0」「KPI 差異:0」;PR #248)
- [x] 重判防護(INV-16):`rejudge.archive` 重判失敗的紀錄保留原樣、不交給歷史事件重驗;`rejudge.carried` 重判失敗的候選不延續;兩者回報失敗清單,`pipeline` 寫一條公開警示(筆數、例外型別、第一筆 id),整輪照常完成(`test_rejudge.FailureTest` 五項、`test_pipeline.ArchiveRoundTest.test_an_archived_record_that_cannot_be_rejudged_is_kept_and_the_round_goes_on`、`test_a_carry_candidate_that_cannot_be_rejudged_is_not_carried_and_the_round_goes_on`;SPEC INV-16、§6.11 補寫延續失敗不延續;PR #249)
- [x] 警示公開化:`public_warning` 只移除 TLP 語境的字樣(對齊 §5.5「移除 TLP 字樣」與 G3),單獨的 `RED`、`AMBER`(如 `Red Hat`)保留;既有測試改為預期保留(分隔字元比照 `public_gate.TLP_TEXT`、比對前做 NFKC;`TLP:AMBER+STRICT` 整個移除,擁有者 2026-12-10 確認;`test_pipeline.BuildRunStatusTest.test_only_tlp_markings_are_removed_and_plain_colour_words_stay`、`test_warnings_drop_tlp_markings_and_are_capped`;PR #249)
- [x] 變異驗證(三個 PR 各自)(#247:3 個殺死 2 個,存活的 `kit.u` 判為等價,它只用於常數 `OT_REFS`;#248:刪除兩處多餘程式後 6/6;#249:`rejudge.py` 8/8、`pipeline.py` 14/14)

> 順帶發現、不在本票範圍:封存裡有 20 筆「`mergedIds` 指向的 id 本身也是一張卡」,多數是跨輪造成,不是第 2 項的同輪問題;`events.update` 是否因此少算事件,見第 22 張。
