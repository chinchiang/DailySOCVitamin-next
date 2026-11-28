# 17: Ransomware.live 與 RansomLook

**What to build:** 兩個勒索 leak-site 聚合器的收集。`ransomware_live`:最新清單只涵蓋約 4–5 天,另以 `countryvictims/TW` 補收臺灣受害者;`ransomlook`:無時區的時間戳以盧森堡時間解讀。兩者窗口 14 天(`RANSOM_WINDOW_DAYS`),可靠度 D,關鍵來源,過期門檻 1 天。項目帶 `darkweb` 標籤與逐筆網址;通用網址(`ransomlook.io/recent`、`ransomware.live` 首頁)不得作為合併鍵。規格依據:§4.2、§4.1 `S-9`/`S-10`/`S-11`。

**Blocked by:** 01(HTTP 抓取元件)、02(資訊來源檔解析、網頁轉文字與日期時區解析)、03(來源契約外殼)

**Status:** done

- [x] 兩個來源各自失敗時互不影響,健康列分別記錄(新庫 #46;`tests/test_ransom_aggregators.py` `IndependenceTest.test_ransomware_live_failing_leaves_ransomlook_untouched`、`test_ransomlook_failing_leaves_ransomware_live_untouched`)
- [x] 盧森堡時間含歐洲夏令時間切換日的解讀正確(`AC-Z04`、`S-9`)(`tests/test_ransomlook.py` `ParseDiscoveredTest.test_naive_timestamps_are_luxembourg_time`(2026 春秋切換日,預期值手算)、`CollectTest.test_window_is_fourteen_days_inclusive_and_dst_aware`)
- [x] 臺灣受害者的補收不重複計入、不遺漏(`tests/test_ransomware_live.py` `TaiwanSupplementTest` 的不遺漏、同一宣稱只算一筆、補收清單內重複合併、`raw` 只算窗口內的臺灣貼文四個測試)
- [x] 通用網址被標記為不可作為合併鍵,有測試(`tests/test_claims.py` `GenericUrlTest` 三個測試;註:`claims.is_generic_url` 目前沒有產品程式呼叫,合併以 `claim_id_of`(受害者加集團)為鍵,通用網址本來就不會成為合併鍵)
- [x] 兩個來源的 `error` 與逾期進入關鍵來源彙總(`IndependenceTest.test_both_failing_are_both_critical_errors_and_the_round_still_completes`、`CriticalStaleTest.test_more_than_one_day_without_kept_items_makes_both_critical_stale`、`test_one_day_without_kept_items_is_not_yet_stale`)
