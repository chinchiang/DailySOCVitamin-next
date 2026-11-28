# 01: HTTP 抓取元件

**What to build:** 一個只用標準函式庫的抓取元件,所有來源共用:逾時、重試與退避、回應上限 10 MB、需要時改用瀏覽器標頭重試、最後可用外部子程序備援。帶認證的請求遇到跨來源重新導向時,不轉送認證標頭;金鑰只經環境變數傳入,不出現在日誌、命令列或網址。規格依據:§3.3、§4.1 `S-4`/`S-7`/`S-8`、§12.3 `INV-47`、`INV-70`。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 逾時、重試與退避有測試;測試用本機假伺服器,不連外網(新庫 #25;`tests/test_http_fetch.py` `RetryTest.test_retries_transient_5xx_with_exponential_backoff`(退避 [0.5, 1.0])、`test_timeout_is_reported_as_timeout`、`test_permanent_4xx_not_retried`;假伺服器是 127.0.0.1 的 `ThreadingHTTPServer`)
- [x] 回應超過 10 MB 視為失敗,且不讀完整個回應(`AC-S09`)(`SizeLimitTest.test_boundary_exactly_at_limit_ok_one_over_rejected`、`test_streaming_body_aborted_without_reading_everything`(伺服器要送 100 MB,實際送出不到 20 MB)、`test_declared_length_over_limit_rejected_before_body`)
- [x] 帶認證的請求遇到跨來源重新導向時,不轉送認證標頭(`AC-S07`);同來源重新導向照常運作(`AuthRedirectTest.test_auth_dropped_on_cross_origin_redirect`、`test_auth_kept_on_same_origin_redirect`、`test_cookie_also_dropped_cross_origin`)
- [x] 主網址回 HTML 頁面(含 CAPTCHA)而預期是 feed 或 JSON 時,呼叫端能辨識為失敗並改用備援(`AC-S01` 的偵測部分)(`HtmlDetectionTest.test_captcha_html_is_failure_when_feed_expected`/`_json_expected`;改用備援見 `tests/test_source_contract.py` `EndToEndTest.test_captcha_primary_real_backup_marked_in_notes_ac_s01`)
- [x] 錯誤訊息、日誌與例外不含金鑰與帶憑證的完整網址(`INV-47`);測試以假金鑰驗證(`SecretHygieneTest.test_errors_and_logs_never_contain_secrets_or_credentialed_urls`:六種失敗情況都斷言不含假金鑰;`SubprocessFallbackTest.test_used_as_last_resort_and_secret_stays_off_argv`)
- [x] 只用標準函式庫,專案內沒有相依宣告檔(`AC-Z01`、`INV-70`)(`StdlibOnlyTest.test_imports_are_stdlib_or_local`(AST 掃 collector、publisher、tools、tests)、`test_no_dependency_manifests`)
