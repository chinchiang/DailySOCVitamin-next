# 10: Admiralty 評鑑兩軸

**What to build:** 實作 §6.4 的兩軸評鑑:來源可靠度只看來源類型,資訊可信度只看本則主張的特徵;兩軸各自留下書面理由(`admiraltyBasis`)。`confidence` 恆由資訊可信度導出(≤2 已證實、3 可能、≥4 未核實)。含國別矛盾自動評 5(決議 D-3)、雙聚合器交叉上限 3、來源帳人工覆蓋。規格依據:§6.4、§13.2、`INV-05`/`10`/`11`。

**Blocked by:** 07(監控名單載入、公司比對、標籤、受害歸屬與宣稱判定)、08(確認清單)、09(來源帳讀取與人工覆蓋)

**Status:** done

- [x] `AC-A` 共 17 項驗收全部有對應測試(新庫 #36;`tests/test_admiralty.py` `test_ac_a01`~`test_ac_a16`,A17 見 `tests/test_sop_assessment.py` `test_ac_a17_country_conflict_assessment`;A13 的 P3 與 A14 的 `R-COMPANY-VERIFY` 見新庫 #77 `test_ac_a13_country_conflict_lands_on_p3_unverified`、`test_ac_a14_watchlist_hit_follows_the_company_verify_rule`)
- [x] 資訊可信度不由來源等級推導,來源可靠度不看本則內容(`INV-10`),兩軸理由都留在 `admiraltyBasis`(`CredibilityOrderTest.test_credibility_is_independent_of_the_source_grade`、`test_the_two_axes_take_separate_inputs`;`SourceReliabilityTest.test_reliability_is_independent_of_the_content`)
- [x] `confidence` 與資訊可信度永遠一致(`INV-11`),有屬性測試遍歷(`InvariantTest.test_inv_11_confidence_always_follows_the_credibility`:3000 筆隨機項目)
- [x] 雙聚合器交叉的資訊可信度上限為 3,不得評 1(`INV-05`)(`InvariantTest.test_inv_05_corroboration_alone_never_reaches_one`、`SpecCasesTest.test_ac_a07_two_outlets_still_three`)
- [x] 國別矛盾(來源標受害者在臺灣、內文明寫中國企業、無臺灣關鍵字、未命中監控名單、無獨立確認)評 5;`6` 只保留給規格指定的情況(決議 D-3)(`CountryConflictTest.test_ac_a13_country_conflict_is_five`、`test_each_missing_condition_removes_the_conflict`、`test_ac_a16_two_trackers_do_not_rescue_it`)
- [x] 規則表與黃金檔同步更新,`rulesVersion` 遞增(git 紀錄 ef53b42:`RULES_VERSION` 與黃金檔 `rulesVersion` 一起由 2026-11-02 遞增為 2026-11-02a,並加入 `admiralty` 一節)
