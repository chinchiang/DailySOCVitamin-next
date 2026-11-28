# 20: 收集主流程組裝與 latest.json 完整契約

**What to build:** 把 M1 的來源與判定層組成一輪收集,順序依規格 §7.1(M1 子集):載入私有輸入(確認清單與來源帳,缺檔或損毀整輪中止)→ 設定整輪期限 → 依序收集 `KEV`、`twcert`、`twcert_news`、兩個聚合器、雙聚合器交叉、核心新聞 → 其餘固定健康列(依 §7.1 第 7 步:`threatfox`、`otx`、`greynoise` 記 `unconfigured`,`community` 記 `derived`;M4 的來源與範圍外的來源不列入健康表)→ 記錄 `sourceTags`、無日期項目以上一輪的 `latest.json` 回填(`dateInferred`)→ 判定脈絡在所有來源完成後、第一次判定前建立 → 判定 → 排序 → 寫 `latest.json` → 寫診斷檔 → **最後**寫 `run-status.json`。`latest.json` 輸出完整頂層契約;屬 M2 的欄位(`kpis`、`trend`、`newCounts`、`runsSummary` 等)輸出**有效但為空**的結構。規格依據:§5.3~5.5、§7.1、`INV-30`/`50`。

**Blocked by:** 06(追蹤彈:KEV 從收集到線上站台)、08(確認清單)、09(來源帳讀取與人工覆蓋)、13(處置對映與評估欄位)、16(TWCERT 與 twcert_news)、18(雙聚合器交叉)、19(核心新聞 RSS(五個 B 級媒體))

**Status:** done

- [x] 任何私有輸入缺失或損毀:整輪中止、不寫 `latest.json`、不提交(`INV-50`)(新庫 #50;`tests/test_pipeline.py` `test_missing_or_corrupt_private_input_aborts_before_any_write`:三個私有檔各測缺檔與損毀;不提交由 `test_collect_job.py` `test_an_aborted_round_is_an_error_and_the_gate_is_skipped` 與 commit job 的 `needs: collect` 串起)
- [x] 判定脈絡只建立一次,收集器預先過濾與判定共用同一份監控名單(新庫 #76 `test_judgment_context_is_built_exactly_once_per_round`:跑一輪後 `JudgmentContext` 剛好建構 1 次;共用名單見 `test_collector_prefilter_and_judgment_share_one_watchlist`)
- [x] `run-status.json` 最後寫出,其 `generatedAt` 必須等於同輪 `latest.json`(`INV-30`)(`test_a_round_writes_latest_then_private_state_and_run_status_last` 斷言寫檔順序與兩檔 `generatedAt` 相等;線上兩檔都是 `2026-11-15T08:46:37+08:00`)
- [x] 屬 M2 的頂層欄位存在且型別正確,但內容為空,前端不會因缺欄位崩潰(`test_top_level_fields_and_empty_m2_structures`;前端以已提交的 `latest.json` 繪製每個分頁都不丟例外,見新庫 `tests/frontend/`)
- [x] 無日期項目不會因每輪被蓋上當下時間而無限停留在時間窗內(`AC-S10` 的最小版)(`AcrossRoundsTest.test_undated_item_keeps_its_first_seen_date_across_rounds` 跑三輪日期不變)
- [x] 一個來源失敗時,其餘來源與判定照常完成,健康表如實反映(`test_kev_failing_still_writes_and_the_rest_is_judged`;線上 `ransomware_live` 為 error 時其餘來源照常、138 筆寫出)
- [x] 所有公開 JSON 頂層都有 `schemaVersion`(`test_a_round_writes_latest_then_private_state_and_run_status_last` 斷言兩個公開檔 `schemaVersion == 1`;目前 `docs/data/` 只有這兩個 JSON)
