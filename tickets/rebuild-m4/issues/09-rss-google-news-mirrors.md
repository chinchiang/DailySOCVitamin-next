# 09: RSS 第二批:靠 Google News 鏡像的七個來源

**What to build:** `cert_enisa`、`news_reuters`、`research_dragos`、`research_nozomi`、`research_team82`、`research_sansics`、`ot_darkreading`。官方沒有可用的 feed,只能經 Google News 鏡像(`site:` 查詢)。鏡像的網址會轉址、內容是聚合頁、偶爾回同意頁;`cert_enisa` 要濾 FAQ 與條款等靜態頁;`research_team82` 有兩種查詢。規格依據:§4.2 T1/T4/T6、AC-S14。

**Blocked by:** 08

**Status:** done

- [x] 盤點:對照 SPEC §4.2 該來源的列與舊庫 `collector/collect.py` 的對應實作;取得真實回應樣本(存未追蹤的 `.scratch/m4-samples/`),據以建立固定資料 —— 固定資料 `tests/fixtures/rss_batch2/`(2026-12-01 六個鏡像查詢的真實回應);新庫 #192
- [x] 鏡像網址還原成原始網址(或決定不還原,並寫明去重如何不受影響) —— **決定不還原**(還原要逐則多一次請求):項目網址與 id 用 Google News 的網址;不同文章不會誤併、同來源同標題 7 天內併成一張(`test_the_google_news_link_is_kept_as_the_address_and_the_id`、`test_mirror_items_only_merge_within_a_source_by_title`);已知限制寫在 SPEC §4.2 T6「Google News 鏡像來源」列;新庫 #192
- [x] 站名頁、靜態頁、行銷與活動濾除(AC-S14);同意頁或 HTML 回應視為該網址失敗(AC-S01、AC-S02) —— `test_enisa_keeps_the_reports_and_drops_the_database_and_static_pages`、`test_sans_drops_events_courses_and_newsletters`、`test_a_consent_page_or_an_unreachable_mirror_is_an_error`、`test_both_queries_failing_is_an_error`;新庫 #192
- [x] 七個來源的規格與上限、無資料天數類別(`mirror_research`)在 `PARAMS` —— **六個來源**(`news_reuters` 依擁有者 2026-12-01 裁示不收,SPEC §4.2 註明);`test_the_six_mirror_sources_follow_the_spec_table`、`test_caps_windows_and_the_stale_threshold_come_from_the_rules_table`、`test_reuters_is_not_collected`;`RULES_VERSION` `2026-12-01`;新庫 #192
- [x] 線上:合併後的下一輪收集該來源狀態 `ok`、有項目,核對真實資料 —— 2026-12-01 19:35(臺北)那一輪:六個來源全部 `ok`,共 17 張卡(全部 P3):cert_enisa 5、research_dragos 3、research_nozomi 4、research_sansics 4、ot_darkreading 1;**`research_team82` 是 `ok` 但 0 則**(第一種查詢回 0 則,依裁示不走備援);沒有來源被略過
- [x] 鏡像不穩定的觀察:上線後一週內各來源的失敗輪數寫進 M4 報告(一週窗口 2026-12-01 19:35～12-08 19:28 共 15 輪,六個來源的失敗輪數都是 0、全部 `ok`;`research_team82` 每輪 0 筆、`research_dragos` 11 輪 0 筆,屬查詢本身沒結果、不是失敗;延長到 12-10 08:54 共 18 輪仍無失敗;M4 報告「來源觀察」的表與重現指令,#240)
- [x] `JUDGMENT_FILES`:新模組若被回放載入,加進清單或寫明豁免理由;改到清單內的檔案時說明內文附三節與兩行計數 —— 沒有新模組;`rules_table.py` 在清單內,說明內文已附三節與兩行計數(回放差異 0、KPI 差異 0);新庫 #192
- [x] 變異驗證 —— `collector/news_rss.py` 22 個、`collector/feed_parser.py` 2 個,全部殺死;新庫 #192

附註:擁有者 2026-12-01 裁示——鏡像排最後、最壞時略過;不收 Reuters;Team82 第一種查詢失敗才用第二種。標題與「What to build」寫七個來源,實際做六個。
