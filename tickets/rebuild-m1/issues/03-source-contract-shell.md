# 03: 來源契約外殼

**What to build:** 每個來源共同遵守的外殼:`collect_<key>` 回傳項目並恰好回報一次健康列;任何例外只讓該來源記為 `error`,不中止整輪;四種狀態(`ok`/`error`/`unconfigured`/`derived`)。靜默漏收防線:HTML 而非 feed、缺合法根元素、結構化來源有資料列卻沒有任何可解析日期、含 DTD、回應超過 10 MB,都視為該網址失敗並改用備援,備援使用原因寫進備註。另含:先過濾後截斷與 `raw`/`truncated`、過期(stale)門檻、關鍵來源、整輪 540 秒與逐來源時間預算。規格依據:§4.1 `S-1`~`S-5`、`S-10`、`S-11`。

**Blocked by:** 01(HTTP 抓取元件)

**Status:** done

- [x] 主網址回 HTML、備援正常時改用備援並註明原因;主網址與備援都失敗才記 `error`(`AC-S01`、`AC-S02`)(新庫 #29;`tests/test_source_contract.py` `FallbackTest.test_every_s4_failure_triggers_backup_with_reason_in_note`(8 種失敗)、`test_error_only_when_primary_and_backup_both_fail_ac_s02`、`EndToEndTest.test_both_urls_dead_is_error_ac_s02`)
- [x] 結構化來源回資料列但沒有任何可解析日期時,視為失敗而非靜默收進(`AC-S04`)(`ParseableDatesTest.test_rows_without_any_parseable_date_fail_ac_s04`、`test_in_a_fallback_chain_primary_with_undated_rows_switches_to_backup`;`cisa_kev`、`ransomware_live`、`ransomlook` 都呼叫 `require_parseable_dates`)
- [x] 來源狀態正常、原始筆數大於 0、保留 0 筆且連續超過 stale 門檻時,記為『已 N 天無新資料』(`AC-S05`)(`StaleTest.test_ok_with_zero_kept_for_longer_than_threshold_is_stale_ac_s05`、`test_threshold_is_strictly_greater_than`;用語已過時:現行設計只看保留筆數,「原始筆數大於 0」不是判定條件)
- [x] 超過整輪 540 秒預算時截止並標示降級,不中止已收集的來源(`AC-S08`)(`RunBudgetTest.test_run_stops_at_540_and_marks_degraded_ac_s08`、`BudgetTest.test_constants`)
- [x] 一個來源丟出任何例外,其他來源照常完成(`FailureIsolationTest.test_exception_only_affects_its_own_source`、`test_any_subset_of_failing_sources_leaves_the_rest_intact`、`test_many_exception_types`)
- [x] stale 門檻依規格 `S-10` 的類別表;關鍵來源的 `error` 與逾期會進入彙總結果,供後續寫入 `run-status.json`(`StaleTest.test_threshold_table_matches_s10`、`SummaryTest.test_critical_errors_and_stale_flow_into_summary`;線上 `run-status.json` 的 `criticalErrors` 為 `["ransomware_live"]`)
