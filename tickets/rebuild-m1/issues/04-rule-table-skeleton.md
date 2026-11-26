# 04: 宣告式規則表骨架、rulesVersion 與黃金檔驅動測試框架

**What to build:** 判定規則以宣告式資料表定義(順序、代號、優先序、條件說明、參數;條件函式另掛),可序列化為黃金檔 `tests/golden/rules-table.json`;`rulesVersion`(`YYYY-MM-DD` 加可選字母)寫入 `latest.json` 頂層,程式內版本必須等於黃金檔版本;黃金檔驅動測試框架逐列執行 `probe`。本張只放目前已實作的規則,讓框架先能跑。**之後每張改動規則表的票,必須在同一個拉取請求更新黃金檔並遞增 `rulesVersion`**;完整黃金檔在第 14 張收斂成規格附錄 E。規格依據:§6.13、附錄 E、`INV-71`。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 程式內的規則表序列化後與黃金檔內容不同,或 `rulesVersion` 與黃金檔不一致時,測試失敗(`AC-C03`)(新庫 #27;`tests/test_rules_golden.py` `GoldenFileTest.test_code_table_matches_golden_file`、`test_rules_version_matches_and_is_valid`;`CheckersCatchDriftTest.test_content_drift_detected` 14 種竄改、`test_version_mismatch_detected_even_if_content_same`)
- [x] 黃金檔每一列都必須有可執行的 `probe`;缺 `probe` 的列使測試失敗(`AC-C06`)(`ProbeDrivenTest.test_every_row_has_probe_and_negative_probes_cover_masking`、`CheckersCatchDriftTest.test_missing_probe_fails`)
- [x] 測試逐列執行 `probe`,輸出必須等於該列的預期;輸出落在其他列也算失敗(`AC-C05` 的框架)(`ProbeDrivenTest.test_every_row_probe_lands_on_its_own_row`、`CheckersCatchDriftTest.test_probe_output_on_another_row_fails`、`test_too_broad_earlier_condition_masks_later_rows`、`test_reordered_table_is_caught_by_probes`)
- [x] 黃金檔頂層結構有檢查(`AC-C07`)(`GoldenFileTest.test_golden_has_all_seven_sections_and_top_level_keys`、`CheckersCatchDriftTest.test_missing_top_level_section_detected`、`test_non_dict_golden`)
- [x] 規則的評估順序由資料表決定,首個命中即定案,且每個項目都帶 `priorityRule`(`INV-01`)(`EvaluationOrderTest.test_order_comes_from_data_not_list_position`、`test_first_hit_wins_with_multiple_matches`、`Inv01PropertyTest.test_every_item_gets_one_priority_rule_from_table`)
