# 12: 全球優先序:漏洞與研究路徑

**What to build:** 實作 §6.5 其餘規則:監控名單廠商的產品漏洞、`EPSS` 高分、`CVSS` 邊界、`TVN` 嚴重、`OT` 相關,以及未核實宣稱與預設的順序(決議 D-1 保留現行順序)。`EPSS`、`CVSS`、`OT` 相關規則在 M1 就以固定資料實作並測試,資料來源 M4 才接。規格依據:§6.5 #7 以後、決議 D-1。

**Blocked by:** 10(Admiralty 評鑑兩軸)、11(全球優先序:P0 與 P1 路徑)

**Status:** done

- [x] `AC-R15`~`AC-R28`、`AC-R31`~`AC-R34` 全部有對應測試,含 `epss = 0.5/0.49`、`cvss = 9.0/8.9` 的邊界(新庫 #38;`tests/test_priority.py` `VulnerabilityAndResearchTest` 的 `test_ac_r15_and_r31_epss_boundary`、`test_ac_r17_and_r32_cvss_edge_boundary` 等;R26 見 `InvariantTest.test_inv_01_*`,R27 見 `KevTest.test_exploited_is_p1_and_kev_wins_over_it`)
- [x] `AC-R26`:對每個項目遍歷全部規則,每個項目恰有一個命中規則且代號屬於規則表(`InvariantTest.test_inv_01_every_item_gets_exactly_one_rule_from_the_table`(2 萬筆隨機,每列都走到);`tests/test_rules_golden.py` `Inv01PropertyTest.test_every_item_gets_one_priority_rule_from_table`)
- [x] 規則 8(未核實→P3)先於規則 9(`EPSS`≥0.5→P2),維持現行順序(決議 D-1)(`test_ac_r16_unverified_comes_before_epss`、`NewRuleOrderTest.test_each_new_rule_and_what_beats_it`;規則編號已過時,現為第 9 列 `R-UNVERIFIED` 先於第 10 列 `R-EPSS-HIGH`)
- [x] 非 KEV 的 `EUVD` 項目標 `exploited` 時的行為正確(`AC-R27`)(`KevTest.test_exploited_is_p1_and_kev_wins_over_it`:P1/`R-EXPLOITED-AUTH`/A1;confidence 由 A1 經 `AdmiraltyProbeTest.test_confidence_map_matches_the_function` 保證)
- [x] 規則表與黃金檔同步更新,`rulesVersion` 遞增(`rulesVersion` 由 2026-11-02b 遞增為 2026-11-02c)
