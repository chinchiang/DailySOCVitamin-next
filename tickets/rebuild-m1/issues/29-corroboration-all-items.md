# 29: 每個項目都輸出 `corroboration`

**What to build:** SPEC §5.2 規定每個項目都有 `corroboration`(int ≥ 1,非循環佐證數,§7.3)。目前只有暗網項目(`darkweb_cross.cross_round` 的產物)帶這個欄位;KEV、TWCERT、新聞等項目沒有,`cisa_kev.PENDING_FIELDS` 也還把它列為待補。判定層的 `admiralty._corroboration()` 在欄位缺漏時視為 1,所以判定結果不受影響,缺的只是公開輸出:前端卡片的「佐證 N」目前只在暗網卡出現。本票讓所有來源的項目在寫出前都帶 `corroboration`,單一來源預設 1;合併規則照 §6.10(被併入者不增加佐證數)。規格依據:§5.2、§6.10、§7.3。

**Blocked by:** 無(第 25 張前端已做成「有才顯示」,本票合併後不需改前端)

**Status:** done

- [x] 收集一輪後,`docs/data/latest.json` 的每個項目都有 `corroboration`,且為 ≥ 1 的整數(契約測試)(新庫 #96(`8cc1698`):`tests/test_committed_data.py` 的 `contract_violations()` 逐項檢查 `corroboration` 為 ≥1 的 int(擋 bool、浮點、字串、None),每個資料 PR 都對新資料跑;`ContractCatchesViolationsTest.test_corroboration_must_be_an_integer_of_at_least_one`,變異殺死 3 存活 0。線上證據:資料 PR #93 的 `latest.json` items 133、缺 0、分布 {1: 109, 2: 24},見新庫報告 §4.4;主流程 `RoundTest.test_every_written_item_carries_an_integer_corroboration_of_at_least_one`(#79))
- [x] 單一來源的項目為 1;暗網雙聚合器同一宣稱仍為 2(既有行為不變)(新庫 #79;`tests/test_pipeline.py` `PrepareItemsTest.test_items_without_corroboration_default_to_one_and_existing_counts_are_kept`、`RoundTest.test_every_written_item_carries_an_integer_corroboration_of_at_least_one`(KEV、TWCERT、新聞、暗網四類,暗網兩筆分別為 1、2);`tests/test_darkweb_cross.py` `test_same_claim_spelled_differently_becomes_one_card_with_corroboration_two`)
- [x] 合併時被併入者不增加 `corroboration`(§6.10)(§6.10 的去重步驟屬 M2、新庫尚未實作;目前唯一的合併路徑是暗網交叉比對,由 `tests/test_darkweb_cross.py` `NoInflationTest`(重複收錄仍為 2、沿用取最大值不相加)擔保;M2 實作去重時須守住,見新庫報告 §9.1 第 8 點)
- [x] `cisa_kev.PENDING_FIELDS` 移除 `corroboration`(**不適用**,擁有者 2026-11-18 決定:KEV 收集程式本身仍不產生這個欄位,由主流程 `pipeline.prepare_items()` 補上,處理方式與 `sourceTags` 相同;`test_cisa_kev` 檢查的是收集程式的輸出。見新庫 #79 說明)
- [x] 回放(`python3 -B -m collector.replay --base-ref origin/main`)差異只有新增的欄位,判定結果不變(新庫 #79:`回放差異筆數:0`、`rule_discipline golden` 通過,未動判定層檔案)
