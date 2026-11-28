# 02: 資訊來源檔解析、網頁轉文字與日期時區解析

**What to build:** 三個零相依的解析元件。(1) feed 解析器:`RSS`、`Atom`、`RDF`,非法字元修復,拒絕含 DTD 或實體宣告的 XML,解析失敗時以正規式備援。(2) 網頁轉文字。(3) 日期解析:`RFC 2822`、`ISO 8601`、時區縮寫、AM/PM,無時區的來源依來源實況指定時區(`RansomLook` 以盧森堡時間並處理歐洲夏令時間),結果一律帶時區,未來日期不被採信。規格依據:§3.3、§4.1 `S-4`/`S-9`、`AC-Z03`、`AC-Z04`。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 畸形 XML、非法字元、超大回應、DTD 都不崩潰、不外洩實體內容(`AC-S03`、`AC-Z03`)(新庫 #26;`tests/test_feed_parser.py` `HostileInputTest.test_dtd_and_entities_rejected_without_leaking`、`test_illegal_characters_repaired`、`test_oversize`、`test_random_garbage_never_raises_anything_but_feed_error`)
- [x] feed 缺少合法根元素(`rss`/`rdf`/`feed`)時,解析器明確回報失敗而不是回空清單(`RootAndEmptyTest.test_missing_root_is_reported_not_empty_list`、`test_wrong_root_after_wellformed_parse`;合法的空 feed 回空清單見 `test_valid_empty_feed_is_not_a_failure`)
- [x] 各式日期格式都得到帶時區的時間;無時區來源依指定時區解讀;歐洲夏令時間切換日有測試(`AC-Z04`)(`tests/test_dates.py` `FormatsTest.test_every_format_gives_aware_utc`(29 種格式)、`NaiveTimezoneTest.test_naive_with_given_zone`、`LuxembourgDstTest` 春秋切換日與重複的一小時)
- [x] 未來日期不被採信,無法解析的日期回傳明確的『無日期』而不是當下時間(`NoDateTest.test_future_not_trusted`、`test_unparseable_is_none_with_reason_never_now`、`test_future_tolerance_boundary`)
- [x] 網頁轉文字會移除腳本、樣式與標籤,輸出可安全當作純文字(`tests/test_feed_parser.py` `HtmlTextTest.test_strips_tags_scripts_styles_comments`、`test_output_has_no_tags_for_hostile_markup`)
- [x] 只用標準函式庫(`AC-Z01`)(由 `tests/test_http_fetch.py` `StdlibOnlyTest.test_imports_are_stdlib_or_local` 統一驗證,涵蓋 `feed_parser.py`、`html_text.py`、`dates.py`)
