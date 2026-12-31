# 40:經相關性過濾的新聞來源,過期告警的誤報(`news_hackernews`)

**What to build:** S-10 的時鐘只看「保留下來的內容有沒有變」(`sourceLastKept`),SPEC §4.3 明訂「過濾後零筆不推進時鐘」。對 `filtered_news` 類(門檻 5 天)這會把「來源正常、只是這幾天沒有臺灣相關的新聞」判成過期:`news_hackernews` 自 2026-12-22 起每輪抓到 50 筆、過濾後 0 筆,12-28 起每輪發 `source-stale:`,看門狗的 `data-quality` 單(#325)因此關不掉,真正的來源問題(同一張單裡的 `twcert_news`)恢復後也看不出來。要分得出「來源停了」與「來源活著但沒有相關內容」,同時不失去「濾網壞掉、整批被濾光」的偵測。規格依據:§4.3 S-10、§11 `data-quality`、附錄 E `params.sourceStaleDaysByCategory`;設計原則 3(失敗不靜默)。

**Blocked by:** 無(#303 已合併;擁有者 2026-12-31 裁示做 (A))

**Status:** ready-for-agent

- [x] 盤點:以 `tools/health_history.py` 列出每個 `filtered_news` 來源近 60 天「ok 但保留 0 筆」的最長連續輪數與目前的 `staleDays`(在 `origin/main` 的 worktree 跑);確認受影響的只有 `news_hackernews`,還是整類都會。已知:12-19～12-29 的 22 輪裡 `news_hackernews` 有 12 輪保留 0 筆、其餘各 1 筆(2026-11-11～12-31 六個來源逐輪列出:`news_hackernews` 逾期 7 輪、最長 9 天,`news_therecord` 差一輪逾期,整類都會受影響;沒查舊庫同名檔與 `news_hackernews` 這 9 天的原始標題;#345)
- [x] 做法給擁有者裁示(寫進 `.scratch/m4-40/decisions.md`)。候選:(A) `filtered_news` 另記「原始 feed 有沒有變」的時鐘,原始內容在變就不算過期,保留 0 筆改用較長的門檻(例如預設的 30 天)守住「濾網壞掉」;(B) 只把 `filtered_news` 的門檻從 5 天調高;(C) 門檻不動,保留 0 筆的過期只留警示、不進 `data-quality` 的告警條件。建議 (A)(擁有者 2026-12-31 裁示做 (A),D1～D11 全照建議;#345)
- [x] 規格:§4.3 S-10 的條文與附錄 E 同步;門檻只在 `rules_table.PARAMS` 定義,黃金檔內容有變就依 AC-C08 遞增 `RULES_VERSION` 並把黃金檔貼回附錄 E(§4.3 S-10、§5.1、附錄 B、附錄 E、AC-S16～AC-S18;`RULES_VERSION` `2026-12-31b`;`SpecAppendixETest`;#345)
- [x] 來源停擺仍然告警:原始 feed 連續超過門檻沒有變化(或原始 0 筆)→ `source-stale:` 照舊(測試)(`QuietNewsTest.test_a_frozen_feed_is_stale_after_the_category_threshold`、`test_an_empty_feed_never_advances_the_raw_clock`、`QuietNewsRoundTest.test_the_raw_clock_survives_between_rounds_so_a_frozen_feed_warns`;#345)
- [x] 來源活著、保留 0 筆、未超過較長的門檻 → 不設 `staleDays`、不發 `source-stale:`,`sourcesOk` 照算(測試)(`QuietNewsTest.test_a_live_feed_with_nothing_kept_is_not_stale`、`QuietNewsRoundTest.test_a_live_feed_with_nothing_relevant_for_nine_days_does_not_warn`;#345)
- [x] 濾網壞掉仍看得見:保留 0 筆超過較長的門檻 → 告警,訊息寫明「原始 N 筆、保留 0 筆」(測試)(`QuietNewsTest.test_a_live_feed_with_nothing_new_kept_is_stale_after_the_quiet_threshold`、`QuietNewsWarningTest.test_live_feed_with_nothing_new_kept_past_the_quiet_threshold_warns`;#345)
- [x] 既有狀態的銜接:`history.json` 沒有新時鐘的來源,第一輪不得因此誤判過期或誤清時鐘(測試)(`QuietNewsTest.test_the_first_round_without_a_raw_clock_starts_one_and_keeps_last_kept`、`test_a_damaged_raw_clock_is_rebuilt`、`QuietNewsRoundTest.test_a_missing_or_damaged_diagnostics_file_starts_the_clock_again`;#345)
- [x] `JUDGMENT_FILES`:改到清單內的檔案(`rules_table.py`、黃金檔)時說明內文附三節與兩行計數(說明內文有三節與兩行計數,`rule_discipline body` 通過:回放差異筆數 0、KPI 差異 0;#345)
- [x] 變異驗證(44 個全部殺死:`source_contract.py` 33、`pipeline.py` 5、`news_rss.py` 6;#345)
- [ ] 線上:合併後連續 3 輪,`news_hackernews` 保留 0 筆時 `run-status.json` 沒有它的 `source-stale:`;#325 在其餘原因消失後自動關閉(待補:合併後尚無收集輪,要連續 3 輪的線上資料,見新庫 #345)
