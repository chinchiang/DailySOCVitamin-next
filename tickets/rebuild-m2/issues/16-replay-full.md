# 16: 回放工具完整版

**What to build:** 回放工具以月封存為輸入,分別跑新舊兩版判定,逐項列出 §6.13 規定欄位的差異(含 `transitionStatus`)與 KPI 差異;監控名單可以注入,讓回放能指定名單版本。同一組輸入跑兩次,產出(排除 `generatedAt`)位元組相同。拉取請求說明內文的 `回放差異筆數:N` 沿用第一行格式。規格依據:§6.13(差異欄位,第 711 行)、AC-C02、§13.11 第 2 點、M1 遺留 L1-01 的前置。

**Blocked by:** 05(升降級與 `NEW`)、07(事件分類與 KPI 計數)

**Status:** done

- [x] 以月封存(`{id: 項目}` 字典)為輸入,逐項列出 `priority`、`priorityRule`、`admiralty`、`confidence`、`action`、`owner`、`sla`、`assessment.*`、`transitionStatus` 的差異(新庫 #113(`561a175`):`collector/replay.py` 新增 `--archive`,兩版在隔離子程序以各自的 `rejudge.record` 重判月封存的每一筆(`{id: 項目}` 字典,讀取時損毀、`items` 不是字典、鍵與 id 不符都明確報錯);`REPLAY_FIELDS` 加 `transitionStatus`(封存原判定 → 重判結果);`tests/test_replay.py` `ReplayArchiveTest` 改規則後逐筆列出 `priority`、`priorityRule`、`assessment.action`、`transitionStatus` 的差異、`ReadArchiveTest`;變異 29 殺 0 存活;正式資料 `--archive docs/data/archive --base-ref origin/main` 為 `回放差異筆數:0`(兩版判定層相同),361 筆皆經重判)
- [x] 另列 KPI 鍵與數值的差異(AC-C02)(新庫 #113:各版以自己的 `events` 建事件、計數,報告另列「KPI 差異:M」(封存模式 0 也印,不計入第一行);30 天窗口結束在封存裡最新的項目日期,可用 `--now` 指定(第 16 張決議 P1);`ReplayArchiveKpiAndWatchlistTest` ransomLeak 3 → 0、`now` 決定窗口、`DiffKpisTest`)
- [x] 可指定監控名單;未指定時用各版自己的名單(現行行為)(新庫 #113:`--watchlist` 兩版共用名單、沒給時各版用自己的;`test_each_version_uses_its_own_watchlist_unless_one_is_given`、命令列 `test_archive_mode_hands_the_watchlist_file_to_both_versions`)
- [x] 同一組輸入跑兩次,產出排除 `generatedAt` 後位元組相同(§13.11 第 2 點)(新庫 #113:報告不含 `generatedAt`,項目與 KPI 依鍵排序;命令列 `test_archive_mode_lists_rewritten_records_and_is_byte_identical_across_runs` 連跑兩次位元組相同;正式資料連跑兩次 `cmp` 相同)
- [x] 第一行仍是 `回放差異筆數:N`,持續整合的說明內文檢查不必改(新庫 #113:固定輸入模式與第一行 `回放差異筆數:N` 不變,`rule_discipline body` 不必改;封存模式另列 KPI 段落,不計入 N)
