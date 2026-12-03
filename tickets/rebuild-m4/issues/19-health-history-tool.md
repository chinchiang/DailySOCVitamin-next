# 19: `tools/health_history.py`:逐輪列出來源的健康列

**What to build:** 第 16 張盤點時臨時寫了 `.scratch/m4-16/scan.py`,逐一讀資料提交裡的 `docs/data/latest.json`(途中兩次猜錯鍵名)。同樣的需求還會出現在第 16 張第 4 項(線上連續四輪)、第 09 張(一週失敗輪數)、第 04 張(Patch Tuesday 之後)與第 15 張(7 天 14 輪的觀察)。做成可重跑的唯讀工具,並在 AGENTS.md「找東西」加指標。擁有者 2026-12-03 指示開票(第 16 張回顧)。

**Blocked by:** 無(建議在第 16 張第 4 項的四輪觀察之前做完)

**Status:** done

- [x] 用法:`python3 -B tools/health_history.py <來源鍵>… [--since 日期] [--until 日期]`;只讀 git 歷史,不動工作樹、不連網(#208;另有擁有者裁示的 `--all-fields`、`--json`,與第 5 項的 `--fingerprints`;`--since`/`--until` 以 `--since=<值>` 原樣交給 `git log`(提交時間);只呼叫 `git log` 與 `git show`;`RangeTest.test_since_and_until_are_handed_to_git_log`、`ReadOnlyTest.test_the_working_tree_is_left_untouched`;結束碼 0/2/3 見 `ExitCodeTest`)
- [x] 每輪一列:提交、`generatedAt`(臺北時間)、`status`、`http`、`ms`、`items`、`degraded`、`error`;另附「狀態不是 ok 的輪數/總輪數」的彙總(#208:每輪每個來源一行、tab 分隔,預設 7 欄比票面多了 `raw`(擁有者裁示 1);`DefaultOutputTest`、`SeveralSourcesTest`、`TimezoneTest.test_a_utc_timestamp_is_shown_in_taipei_time`、`JsonOutputTest`。**彙總與票面的調和**:票面寫「狀態不是 ok 的輪數」,擁有者裁示 3 改為 `ok` 與 `derived` 以外才算不正常——`derived` 是衍生的列(例如 `community`),不是抓取失敗,算進去會讓這類列永遠顯示不正常;另依裁示 3 加列「ok 但 0 筆」的輪數(第 16、04 張都在意)。總輪數只算有這個來源那一列的輪。`SummaryTest.test_derived_rows_count_as_normal`、`test_statuses_other_than_ok_and_derived_are_abnormal`(unconfigured、error、skipped 算不正常)、`test_abnormal_rounds_and_ok_with_nothing_are_counted_over_rounds_that_have_the_row`)
- [x] 鍵名與欄位從 `collector/source_contract.py` 的 `Health.to_dict` 取得(單一來源),不另寫一份(#208:欄名由 `Health(…).to_dict()` 的鍵取得,`--all-fields` 印全部;預設 7 欄是擁有者裁示的子集,以測試鎖住都是 `to_dict` 的鍵(改名會紅,不會默默少一欄);`ColumnsTest.test_all_fields_follow_the_health_rows_to_dict`(以 mock 讓 `to_dict` 多一鍵,輸出跟著多一欄)、`RobustnessTest.test_every_default_column_is_a_key_of_the_health_row`)
- [x] 讀不懂的提交(舊格式、JSON 損毀)標明並跳過,不讓整份失敗;來源鍵在某輪不存在時標「無此列」(#208:「沒有健康表」「讀不懂這一版的 latest.json」「這一版沒有 latest.json」(刪掉該檔的提交)「無此列」各自標明,其他輪照常列出、結束碼仍是 0;`SpecialRoundsTest`、`RobustnessTest.test_a_commit_that_deletes_latest_is_marked_and_the_rest_still_listed`、`ExitCodeTest.test_a_finished_run_is_0_even_with_unreadable_rounds`)
- [x] 若第 17 張已合併:`--fingerprints` 一併列出同一輪 `state/source-diagnostics.json` 裡該來源的指紋(#208(第 17 張 #206 已先合併):該來源那一行之後每筆指紋一行(`via`、`status`、`title`、`cfMitigated`、`ms`);沒有或讀不懂指紋檔時各自標明,缺 `source` 的那一筆只略過那筆;`FingerprintsTest`、`RobustnessTest.test_a_fingerprint_without_a_source_is_skipped_not_the_whole_file`)
- [x] 測試:以暫存儲存庫建三個資料提交(正常、失敗、無此列)驗證輸出與彙總(#208:`tests/test_health_history.py` 24 條;共用的固定歷史是六版——沒有健康表、正常、回 HTML 失敗、ok 但 0 筆、JSON 損毀、無此列——比票面的三種多;規格審查另以本庫真實歷史核對:`twcert_news ot_securityweek --since 2026-11-25` 的逐輪狀態與彙總「不正常 8/16 輪」和第 16 張盤點吻合)
- [x] AGENTS.md「找東西」加一行:寫線上證據(連續幾輪、失敗輪數)前先跑它(#208)
- [x] 變異驗證(#208:`tools/mutrun.py` 對 `tools/health_history.py` 最終 39 個全部殺死;存活過的 3 個各自處理:`--help` 沒有測試(測試缺口)、「沒加旗標也印指紋」(等價變異,改寫規格)、「不導 stderr」(收緊測試後自己造成的缺口,改以參數名斷言))
