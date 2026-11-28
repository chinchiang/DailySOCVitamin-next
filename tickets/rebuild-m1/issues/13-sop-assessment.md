# 13: 處置對映與評估欄位

**What to build:** 實作 §6.6 處置對映(`T-01`~`T-08`,`T-03` 休眠、`T-07`/`T-08` 保留且任何輸入下都不得指派)與 §6.7 評估欄位(`assessment`,皆由評鑑與既有欄位決定性導出、不推論),含 `twLevel`(用『未與內文矛盾的國別』)與決議 V-1 的例外列(`T-04`/`T-06` 的建議行動為『建議納入日報』)。本系統只給處置建議與責任歸屬,**不執行阻擋**。規格依據:§6.6、§6.7、附錄 F、決議 D-2、D-6、V-1。

**Blocked by:** 12(全球優先序:漏洞與研究路徑)

**Status:** done

- [x] `AC-N01`~`AC-N08` 全部有對應測試(新庫 #39;`tests/test_sop_assessment.py` `SopCasesTest.test_ac_n01`~`test_ac_n05`、`test_ac_n07`,`SopPropertyTest.test_ac_n06_*`,`AssessmentFieldsTest.test_ac_n08_*`)
- [x] `T-07`、`T-08` 對任何輸入都不被指派;每個項目恰有一個處置代號且屬於附錄 F(屬性測試,`AC-N06`)(`SopPropertyTest.test_ac_n06_every_input_gets_exactly_one_code_from_appendix_f_and_never_a_reserved_one`(8000 筆隨機)、`test_reserved_codes_are_nowhere_in_the_table`)
- [x] 沒有 `iocStats` 的舊彙總卡視為 `c2HighConfidence = 0` → `T-04`,不得崩潰(`AC-N07`)(`SopCasesTest.test_ac_n07_old_threatfox_cards_without_ioc_stats_do_not_crash`:13 種缺值都為 T-04)
- [x] 被判國別矛盾的項目,臺灣相關性不再顯示『高』(`TwLevelTest.test_country_conflict_no_longer_shows_high`、`AssessmentFieldsTest.test_ac_a17_country_conflict_assessment`)
- [x] 規則表與黃金檔同步更新,`rulesVersion` 遞增(`rulesVersion` 由 2026-11-02c 遞增為 2026-11-02d,並新增 `reservedSopCodes`)
