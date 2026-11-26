# 19: 核心新聞 RSS(五個 B 級媒體)

**What to build:** 只接五個專業資安媒體(可靠度 B):`news_bleeping`、`news_therecord`、`news_hackernews`、`news_securityweek`、`news_databreaches`。**不含**可靠度 C 的 `news_csn`、`news_reuters`(Google News 鏡像的降噪成本高,規格 §15.2),其餘新聞與研究來源屬 M4。新聞來源須先做相關性過濾,濾除行銷文、徵才、網站靜態頁,再依日期排序、套視窗,最後才套數量上限;過期門檻 5 天。規格依據:§4.2、附錄 C、`S-5`、`S-10`。

**Blocked by:** 01(HTTP 抓取元件)、02(資訊來源檔解析、網頁轉文字與日期時區解析)、03(來源契約外殼)、07(監控名單載入、公司比對、標籤、受害歸屬與宣稱判定)

**Status:** done

- [x] 行銷文、徵才與網站靜態頁被濾除(`AC-S14`)(新庫 #48;`tests/test_news_rss.py` `MarketingTest` 三個測試與 `CollectTest.test_window_relevance_and_marketing_filters_apply_and_raw_counts_everything`)
- [x] 先過濾、後截斷,健康列的 `raw` 記截斷前筆數(`S-5`)(`test_cap_applies_after_filtering_to_the_newest_entries`:斷言 `(raw, items, truncated) == (45, 30, 5)`;線上 `news_hackernews` raw 50、items 2)
- [x] 只有標題點名的公司才歸屬受害者;標題未點名者的處理符合 §6.2(`AttributionTest.test_news_item_is_attributed_only_to_the_company_named_in_the_title`;標題未點名時見 `tests/test_judgment.py` `test_victim_falls_back_to_all_hits_when_the_title_names_nobody`、`test_title_with_victim_semantics_but_no_named_company_needs_a_sector_description`)
- [x] 五個來源各自獨立失敗、各自有健康列與過期門檻(`RoundTest.test_one_failing_source_leaves_the_other_four_untouched`、`test_five_day_threshold_comes_from_the_filtered_news_category`、第 6 天過期的測試;線上健康表五個來源各一列)
- [x] 專案內沒有 `news_csn`、`news_reuters` 的收集程式,它們不出現在健康表(範圍外或 M4 的來源以 `unconfigured` 表示)(`SourceTableTest.test_out_of_scope_news_sources_have_no_collector`;`test_pipeline.py` `test_health_table_has_the_m1_sources_and_the_fixed_rows_only` 斷言健康表剛好 14 列。用語已過時:現行規格 §7.1 第 7 步與 INV-62 規定範圍外來源不得出現在健康表,只有 threatfox/otx/greynoise 三列以 `unconfigured` 表示)
