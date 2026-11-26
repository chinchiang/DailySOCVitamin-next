# 14: 規則表黃金檔完整化

**What to build:** 把規格附錄 E 的完整黃金檔(`rulesVersion = 2026-11-01`)入庫為 `tests/golden/rules-table.json`,涵蓋 §5.6、§6.4~6.7 全部規則表(M1 範圍;§6.8、§6.9 屬 M2),每一列有可執行的 `probe`(`admiralty.sourceReliability` 另對每個 `members` 逐一),並讓程式內宣告式規則表與它逐列相等。前面各票的暫時黃金檔在此收斂。規格依據:§6.13、附錄 E、`INV-71`、決議 V-3。

**Blocked by:** 13(處置對映與評估欄位)

**Status:** done

- [x] 程式內規則表序列化後與黃金檔完全相同,`rulesVersion` 一致(`AC-C03`)(新庫 #40;`tests/test_rules_golden.py` `GoldenFileTest.test_code_table_matches_golden_file`、`test_golden_file_text_is_canonical`、`test_rules_version_matches_and_is_valid`;票上的版本號已過時,現為 2026-11-10a)
- [x] 黃金檔每一列的 `probe` 逐列執行,輸出必須等於該列預期;輸出落在其他列也算失敗(`AC-C05`)(`ProbeDrivenTest.test_every_row_probe_lands_on_its_own_row`、`CheckersCatchDriftTest.test_probe_output_on_another_row_fails`、`AdmiraltyProbeTest`、`SopAndAssessmentProbeTest`、`ConfirmationProbeTest` 各節探針)
- [x] 黃金檔完整性檢查:涵蓋全部規則表且每列都有 `probe`(`AC-C06`)(`ProbeDrivenTest.test_every_row_has_probe_and_negative_probes_cover_masking`、`SopAndAssessmentProbeTest.test_shape_and_coverage`、`CheckersCatchDriftTest.test_missing_probe_fails`;`kpiClassification`、`transition` 兩節為空清單,屬 M2)
- [x] 黃金檔頂層結構正確(`AC-C07`)(`GoldenFileTest.test_golden_has_all_seven_sections_and_top_level_keys`、`CheckersCatchDriftTest.test_missing_top_level_section_detected`;頂層比附錄 E 多一個 `reservedSopCodes`)
- [x] 任一條規則被改動或排序被調換,測試會指出是哪一列(順序調換:`test_reordered_table_is_caught_by_probes` 斷言點名兩列;內容改動:新庫 #77 讓 `golden_problems()` 逐節逐列點名,`test_content_drift_names_where_it_is` 檢查 7 種竄改的位置,例如「priorityRules 第 1 列(P0-KEV-RANSOM)」)
