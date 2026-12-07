# 08: RSS 第一批:有官方 feed 的八個來源

**What to build:** `cert_jpcert`、`cert_certeu`、`cert_nukib`、`research_unit42`、`research_mandiant`、`news_csn`、`ot_securityweek`、`ot_industrialcyber`。沿用 `collector/news_rss.py`;各自的上限、視窗、可靠度照 §4.2(`ot_industrialcyber`、`news_csn` 為 C);`news_csn` 原站對 runner 回 CAPTCHA,以 FeedBurner 鏡像為主;`research_mandiant` 官方 feed 在 `cloudblog.withgoogle.com`。規格依據:§4.2 T1/T4/T6、AC-S01、AC-S03、AC-S14。

**Blocked by:** 03

**Status:** done

- [x] 盤點:對照 SPEC §4.2 該來源的列與舊庫 `collector/collect.py` 的對應實作;取得真實回應樣本(存未追蹤的 `.scratch/m4-samples/`),據以建立固定資料 —— 固定資料 `tests/fixtures/rss_batch1/`(2026-11-30 的真實回應裁剪);新庫 #186
- [x] 八個來源的規格、上限(`newsSourceCaps`)、無資料天數類別都在 `PARAMS`;`RULES_VERSION`、黃金檔、附錄 E 同步 —— `test_the_eight_sources_follow_the_spec_table`、`test_caps_and_windows_come_from_the_rules_table`、`test_only_the_relevance_filtered_news_source_has_the_five_day_stale_threshold`;`RULES_VERSION` `2026-11-30b`;新庫 #186
- [x] 主網址回 HTML(CAPTCHA)時用備援並註明(AC-S01);feed 含 DOCTYPE/ENTITY 拒絕解析(AC-S03) —— `test_csn_falls_back_from_the_mirror_to_the_site_when_it_gets_html`、`test_securityweek_ot_falls_back_to_the_mirror`、`test_a_feed_with_a_doctype_is_refused`;新庫 #186
- [x] 行銷、課程、活動、徵才、站名頁濾除,但標題具威脅語意的不誤殺(AC-S14) —— `test_marketing_pages_are_dropped_only_for_research_sources`、`test_threat_wording_keeps_a_title`、`test_a_short_product_page_is_at_most_four_words_after_the_site_name_is_removed`;新庫 #186
- [x] 線上:合併後的下一輪收集該來源狀態 `ok`、有項目,核對真實資料 —— 2026-12-01 09:03(臺北)那一輪:八個來源全部 `ok`,共 27 張卡(全部 P3):news_csn 1、research_unit42 6、research_mandiant 2、ot_securityweek 2、ot_industrialcyber 8、cert_jpcert 1(濾掉 22 則 Weekly Report)、cert_certeu 2、cert_nukib 5;沒有來源被略過
- [x] `JUDGMENT_FILES`:新模組若被回放載入,加進清單或寫明豁免理由;改到清單內的檔案時說明內文附三節與兩行計數 —— 沒有新模組;`rules_table.py` 在清單內,說明內文已附三節與兩行計數(回放差異 0、KPI 差異 0);新庫 #186
- [x] 變異驗證 —— `collector/news_rss.py` 28 個,全部殺死;新庫 #186

附註:擁有者 2026-11-30 裁示——JPCERT 的 Weekly Report 不收;已 404 的兩個備援(JPCERT 英文版 feed、CERT-EU 的 `rss.xml`)拿掉;`ot_securityweek` 先做、上線後核對(已核對:`ok`、2 則)。
