# 18: 雙聚合器交叉

**What to build:** 同一宣稱同時出現在兩個聚合器時,`corroboration = 2`、來源合併;只出現在一方者以單源未核實保留。其中一方當輪失敗時不得遺漏;宣稱日期早於某聚合器本輪清單涵蓋期時,其缺席視為『未知』,佐證數沿用上一輪的歷史最大值。交叉整體失敗時保留 `Ransomware.live` 單源結果並記警示。這是 `INV-13`(去重不增加佐證)在 M1 的保證點;完整去重(§6.10)屬 M2。規格依據:§7.3、`INV-05`、`INV-13`。

**Blocked by:** 07(監控名單載入、公司比對、標籤、受害歸屬與宣稱判定)、17(Ransomware.live 與 RansomLook)

**Status:** done

- [x] 兩聚合器皆有同一宣稱且寫法不同(`Storm`/`storm`)時合併為一張卡、`corroboration = 2`(`AC-S11`)(新庫 #47;`tests/test_darkweb_cross.py` `SameClaimTest.test_same_claim_spelled_differently_becomes_one_card_with_corroboration_two`:斷言一張卡、`corroboration==2`。現行設計在部分名稱相符時主卡另記 `mergedIds`,主卡一律取 Ransomware.live)
- [x] 一方聚合器當輪失敗時,另一方的宣稱照常保留,不被遺漏(`AC-S12`)(`tests/test_ransom_aggregators.py` `CrossRoundTest.test_claim_survives_when_the_other_aggregator_fails`,兩個方向各測一次;線上 2026-11-15 `ransomware_live` 失敗時 `latest.json` 仍有 60 筆 RansomLook 卡)
- [x] 宣稱日期早於某聚合器清單涵蓋期時,缺席視為未知,不掉回單源(`AC-S13`)(`ListRotationTest` 11 個測試;`tests/test_pipeline.py` `test_dual_aggregator_corroboration_carries_into_the_next_round` 跑兩輪仍為 2;線上 Ransomware.live 失敗的那輪仍有 14 張卡 `corroboration=2`)
- [x] 任一路徑都不會讓 `corroboration` 因合併而增加(`INV-13`);循環轉載不計佐證(`NoInflationTest` 5 個測試,`prior_corroboration` 取最大值不相加;循環轉載:新庫 #76 `test_pipeline.py` `test_circular_reporting_adds_no_corroboration`,同一則報導被兩家新聞轉載,兩張卡 `corroboration` 都不大於 1。完整去重屬 M2(§6.10))
- [x] 雙聚合器交叉的資訊可信度上限為 3(`INV-05`)(`CrossRoundTest.test_same_claim_from_both_is_rated_credibility_three_not_one`;線上 14 張雙源卡全部評為 3)
- [x] 單一聚合器的任一敗筆只影響單筆,不使整批失敗(`BadRowTest.test_broken_rows_are_skipped_and_counted_while_the_rest_cross_normally`,混入 6 種壞列仍正常交叉並計數)
