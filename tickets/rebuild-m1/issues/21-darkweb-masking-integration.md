# 21: 暗網遮蔽與寫檔出口整合

**What to build:** 把 M0 完成的個資遮蔽模組與唯一寫檔出口真正接進收集流程:判定一律在記憶體用原始受害者名稱完成,遮蔽只發生在寫檔出口(決議 N-7);監控名單命中的暗網項目遮蔽後仍判為命中,公司身分由 `matchedCompanies` 呈現。遮蔽拋例外的項目被丟棄並計入警示,不得出現在任何檔案。規格依據:§10.3、決議 N-7、`INV-44`。

**Blocked by:** 20(收集主流程組裝與 latest.json 完整契約)

**Status:** done

- [x] 含 email、電話、`.corp` 主機名與受害者名稱的暗網項目,在第一個資料提交中已遮蔽(`AC-G09`)(新庫 #52;`tests/test_pipeline.py` `test_a_watchlisted_claim_on_both_aggregators_lands_masked_and_still_a_hit` 掃過所有落地檔案;第一筆含暗網項目的資料提交 `2938207` 的 60 筆 `victimName` 全為遮罩、無 email 或 `.corp`)
- [x] 兩個聚合器的同一宣稱遮蔽後仍可交叉比對(`AC-P01`、`AC-P10`)(同上測試,寫法不同仍合併為一張卡、`corroboration==2`;`tests/test_pii_masking.py` `CrossMatchTest`)
- [x] 監控名單命中的暗網項目遮蔽後,`matchedCompanies`、優先序與規則代號不變;任何落地檔案與 `docs/` 都找不到原始受害者名稱(`AC-P11`)(同上測試斷言 `matchedCompanies`、`P1`/`R-COMPANY-VERIFY` 不變、原名不在任何落地檔案;線上目前 0 筆命中,只有測試佐證)
- [x] 遮蔽失敗的項目被丟棄並計入警示,不退回未遮蔽版本(`tests/test_write_gate.py` `test_mask_failure_drops_item_and_reports`、`test_all_items_failing_writes_empty_not_raw`;`test_pipeline.py` `test_an_item_that_cannot_be_masked_is_not_counted_anywhere`)
- [x] 未命中監控名單的暗網項目,落地時 `summary` 為空字串;命中者保留遮蔽後的簡介(`AC-P13`)(`tests/test_pii_masking.py` `UnmatchedSummaryTest`;`test_pipeline.py` `test_an_unwatched_victim_profile_never_lands`;線上 60 筆未命中的暗網項目 `summary` 都是空字串)
- [x] 整個專案除唯一寫檔出口外沒有其他公開資料的寫檔路徑(測試掃描)(`tests/test_write_gate.py` `SingleExitTest`:AST 掃描 `tests/` 以外所有 `.py`,並證明偵測器抓得到;白名單另有 `publisher/pages_artifact.py`、`tools/mutrun.py`,均附理由)
