# 16: TWCERT 與 twcert_news

**What to build:** 兩個必須分列的來源。`twcert`:TWCERT/CC 漏洞公告(`TVN`)`RSS` 加逐頁解析,取出 `TVN ID`、`CVE ID`、`CVSS`(含向量)、影響產品、解決方法、公開日期;依定義涉臺;可靠度 A;預算 120 秒。`twcert_news`:轉載他人報導的資安新聞,可靠度 C,**不因平台身分取得已證實地位**。規格依據:§4.2、§4.1 `S-11`(`twcert` 為關鍵來源)。

**Blocked by:** 01(HTTP 抓取元件)、02(資訊來源檔解析、網頁轉文字與日期時區解析)、03(來源契約外殼)

**Status:** done

- [x] 逐頁解析的欄位齊全,缺欄位時該項目降級而不使整個來源失敗;有固定資料(含畸形頁面)測試(新庫 #49;`tests/test_twcert.py` `ParseRealPageTest.test_all_fields_are_extracted_from_the_real_page`、`ParseMalformedTest`、`CollectTvnTest.test_a_failing_page_keeps_the_feed_fields_and_leaves_a_note`)
- [x] `twcert` 與 `twcert_news` 是兩個獨立的來源與健康列,可靠度分別為 A 與 C(`RoundTest.test_two_separate_health_rows_and_independent_failure`;`JudgedTest.test_critical_tvn_from_the_page_lands_on_r_tvn_critical`(A)、`test_syndicated_cisa_ransomware_guidance_is_not_escalated`(C))
- [x] `twcert` 超過 120 秒預算時截止並標示降級(`CollectTvnTest.test_pages_past_the_120_second_budget_are_skipped_and_flagged`;「降級」現行做法是健康列的 `degraded` 備註,status 仍為 ok)
- [x] `twcert` 的 `error` 與逾期會進入關鍵來源彙總(`S-11`)(`RoundTest.test_two_separate_health_rows_and_independent_failure`(`criticalErrors == ["twcert"]`)、`test_twcert_going_quiet_beyond_thirty_days_is_critical_stale`)
- [x] `twcert_news` 轉載的『CISA 更新勒索軟體防護指引』類報導不會被升為高優先序(`AC-R21`)(`JudgedTest.test_syndicated_cisa_ransomware_guidance_is_not_escalated`:跑完整判定,非 `R-TW-RANSOM-CONTEXT`、P2/P3、twLevel 低)
