# 10: 來源帳自動欄位的計算與同時寫入

**What to build:** `state/source-ledger-auto.json` 目前是空的:拆檔與讀取端 M1 已完成,自動欄位的計算沒做。每輪判定**之後**更新:`runs_observed`(觀測輪數)、`confirmed_claims`(依確認清單自動累計,撤回時扣除;leak-site 宣稱以正規化「集團｜受害者」去重計數),與當輪資料同一次提交;判定用的是上一輪結束時的帳。可用率永遠不得單獨調高可靠度等級(INV-61),只在理由後附註歷史(AC-A10);人工檔與自動檔互不覆蓋,有效確認數 = 自動值 + 調整值(AC-A12)。SPEC §5.9 註明自動欄位的計算細節(舊庫 `pcs._update_source_ledger`)動工前要另行盤點。寫檔經 `collector/write_gate.py`。本票改判定層(`source_ledger.py` 在 `JUDGMENT_FILES`),說明內文附三節與兩行計數。規格依據:§5.9、§6.4.1、AC-A10、AC-A12、INV-29、INV-61。

**Blocked by:** 05

**Status:** done

- [x] 盤點:舊庫 `pcs._update_source_ledger` 的計算規則逐條列出,與 §5.9 對照;差異列為待決(`.scratch/m3-10/inventory.md`;差異經擁有者 2026-11-26 七項裁示(`decisions.md`))
- [x] 每輪每個有觀測到的來源 `runs_observed` 加一;來源失敗的那一輪怎麼算依盤點決議(`test_source_ledger.NextAutoTest`、`test_pipeline.RoundTest.test_each_round_adds_one_run_for_sources_that_answered_and_none_for_those_that_failed`)
- [x] 確認清單新增一筆 → 對應來源的 `confirmed_claims` 加一;撤回 → 扣除;同一「集團｜受害者」不重複計(`test_source_ledger.NextAutoTest`(含主要來源換人、卡換 id 出現、`mergedIds`、id 遷移)、`test_pipeline.ClaimIdMigrationRoundTest`)
- [x] 本輪的累計不影響本輪的判定(判定用上一輪的帳)(`test_pipeline.RoundTest.test_the_tally_never_changes_a_card_and_never_reaches_the_published_files`)
- [x] 只有高 `runs_observed`、沒有人工值 → 等級不變,理由後附註歷史(AC-A10)(`test_admiralty.LedgerTest`。**票面的「理由後附註歷史」依裁示 Q5 改為「理由也不變」**(來源帳不公開,SPEC R-6;SPEC §6.4.1 與 AC-A10 已同步))
- [x] 人工檔與自動檔同一輪都被改 → 互不覆蓋;有效確認數 = 自動值 + 調整值(AC-A12)(`test_admiralty.LedgerTest.test_ac_a12…`、`test_pipeline.RoundTest.test_the_manual_file_is_never_written_and_an_override_shows_no_private_text`、`test_commit_data.ManualLedgerTest`)
- [x] 自動檔與當輪資料同一次提交(提交 job 的檔案清單含它);固定輸入回放的結果記入說明內文(寫檔順序斷言(`test_pipeline`)、新庫 #159 說明內文(回放差異 0、KPI 差異 0)。註:線上的第一張含自動檔的資料 PR 見行尾的線上補核對;線上:collect.yml 第 40 次執行(2026-11-26 19:27)的資料 PR 帶上自動檔(11 個來源 `runs_observed` 皆為 1)並自動合併,人工檔未被改動)
- [x] 變異驗證(新庫 #159 說明內文(62 個全殺))
