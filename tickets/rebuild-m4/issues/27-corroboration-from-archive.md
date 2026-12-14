# 27: 雙聚合器佐證的跨輪沿用改吃上一輪與封存,被擠出顯示清單的卡不再掉回單源

**What to build:** SPEC §7.3 第 3 點寫「宣稱日期早於某聚合器本輪清單涵蓋期時,其缺席視為未知:佐證數沿用**上一輪與封存**的歷史最大值、來源合併,不會因清單輪替掉回 D4」(AC-S13)。程式卻只吃上一輪:`collector/pipeline.py` 的 `darkweb_cross.prior_corroboration(previous.items)`。

上一輪的 `latest.json` 只存顯示清單(暗網上限 `darkwebDisplayLimit` = 60)。卡被擠出顯示清單的那幾輪,佐證 2 只寫進封存;回到顯示清單時查不到,就掉回 1。結果是資訊可信度 3 → 4、`credible` → `unverified`,`latest.json` 與封存的佐證數也不一致。

舊系統(舊庫 `collector/collect.py:4187`)吃的是「上一輪 + 近 21 天封存」;重製時漏帶,沒有相關決議。

線上(2026-12-12 查):
- 最新一輪 `5d27d38` 有 5 張暗網卡在 `latest.json` 是佐證 1、封存同 id 是 2。
- 近 31 輪共 13 卡次(上限值:本輪涵蓋期沒落地,「缺席屬未知」無法逐筆確認)。

擁有者 2026-12-12 裁示(Q1):
- **改程式**:沿用來源改為 `[*previous.items, *archived.values()]`。`archived` 是 `archive.last_judgements(stored)`,已做 id 遷移,在交叉比對之前就已算好。
- 封存範圍用讀回的全部 120 天:不新增 `PARAMS` 鍵,`RULES_VERSION` 不動。
- SPEC §7.3 原文不改。

盤點與決議見未追蹤的 `.scratch/q1/inventory.md`、`decisions.md`(源自文件盤點 S4,`.scratch/docs-audit/`)。規格依據:§7.3 第 3 點、§7.2(封存佐證取歷史最大值)、§6.4.1(資訊可信度第 7、8 列)、AC-S13。

**Blocked by:** 無

**Status:** done

- [x] 盤點:規格與程式的差異、舊系統做法、線上影響、兩種做法;做法由擁有者裁示(`.scratch/q1/inventory.md`:`pipeline.py:391` 只吃 `previous.items`、它是上限 60 的顯示清單、舊庫 `collect.py:4187` 吃上一輪 + 近 21 天封存、`5d27d38` 有 5 張卡 `latest.json` 佐證 1 而封存 2、近 31 輪 13 卡次;擁有者 2026-12-12 裁示 A、封存用讀回的全部 120 天)
- [x] 跨輪沿用改吃上一輪與封存(`collector/pipeline.py` 交叉比對那一行;`darkweb_cross.prior_corroboration` 與 `collector/ids.py` 檔頭的說明同步改成「上一輪與封存」)(`prior_corroboration(previous, archived=())`,`pipeline` 改傳 `(previous.items, archived.values())`;`_carry_prior` 說明一併改;PR #278)
- [x] 測試(先紅後綠;`tests/test_darkweb_cross.py`、`tests/test_pipeline.py`):(`ArchiveCarryTest` 5 個:`test_a_claim_missing_from_the_last_round_keeps_the_corroboration_held_in_the_archive`(紅:`TypeError`)、`test_the_archive_does_not_prop_up_a_claim_the_other_list_still_covers_but_no_longer_lists`、`test_a_single_source_last_round_does_not_hide_the_archived_maximum`,另依變異驗證補 `test_the_last_round_still_counts_when_the_archive_holds_other_claims_but_not_this_one`、`test_a_lower_archived_value_does_not_overwrite_the_last_rounds_maximum`;`AcrossRoundsTest.test_corroboration_survives_a_round_where_the_display_cap_cut_the_claim`(紅:`1 != 2`)、`test_the_last_round_still_carries_corroboration_when_the_archive_month_is_unreadable`;既有兩組不變;PR #278)
  - 上一輪沒有、封存有 2,另一方缺席屬未知 → 2。
  - 封存有 2,但另一方本輪清單仍涵蓋該宣稱、卻沒列它 → 仍是 1。
  - 上一輪 1、封存 2 → 取最大 2。
  - 整輪:暗網卡超過上限、被擠出顯示清單的一輪之後,下一輪仍是 2。
  - 既有的 `ListRotationTest`、`test_dual_aggregator_corroboration_carries_into_the_next_round` 不變。
- [x] 判定層:PR 說明內文附三節與 `回放差異筆數`、`KPI 差異` 兩行(`darkweb_cross.py` 在 `JUDGMENT_FILES`;數值以本機 `rule_discipline body` 為準)(`回放差異筆數:0`、`KPI 差異:0`,本機與 CI 的說明內文檢查都通過;兩種回放都不跑交叉比對,內文寫明 0 不代表線上判定不變;PR #278)
- [x] 變異驗證(`tools/mutrun.py collector/pipeline.py tests.test_darkweb_cross,tests.test_pipeline <規格.json>`;`darkweb_cross.py` 有改到邏輯時另跑一次)(`darkweb_cross.py` 12 個殺死 12、`pipeline.py` 3 個殺死 3,存活 0;第一批存活的兩個缺口已補測試、一個等價變異記在 `.scratch/m4-27/decisions.md`;PR #278)
- [x] 線上:合併後連續 3 輪,`latest.json` 裡暗網卡佐證 1、而封存同 id 為 2 的,逐筆說明屬「另一方清單仍涵蓋」;合併前各輪的數字附上對照(`5d27d38` 5、`83097f6` 0)

2026-12-14 核對 #278 前後連續資料提交。逐輪取 latest 的兩個聚合器中佐證 1 的卡，依 id 對照同一提交及其父提交的 11、12 月封存，計算佐證 2 的筆數。

| 提交 | 佐證 1 | 同輪差異 | 前版差異 |
|---|---:|---:|---:|
| 5d27d38（修正前） | 36 | 5 | 5 |
| 83097f6（修正前） | 22 | 0 | 0 |
| be7e520 | 21 | 0 | 0 |
| 19280f3 | 17 | 0 | 0 |
| 6192cd0 | 17 | 0 | 0 |
| 8eff088 | 23 | 0 | 0 |

修正後連續四輪無須逐筆解釋的差異。回歸 `PYTHONPATH=tests python3 -B -m unittest test_darkweb_cross test_pipeline` 共 208 項通過。
