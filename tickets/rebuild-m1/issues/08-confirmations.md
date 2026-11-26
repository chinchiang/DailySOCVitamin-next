# 08: 確認清單

**What to build:** 私有的確認清單:缺檔或 JSON 損毀時整輪中止(fail closed),不得以空輸入發布。每筆必須同時有 `evidence_type` 與 `evidence_urls`;以 `company` 指認者必須有有效 `confirmed_at`;撤回以狀態保留、不得刪列,撤回缺稽核欄位時標 `auditIncomplete`;確認狀態每輪自確認清單重新導出,撤回後不得殘留。進入公開輸出的欄位僅限白名單,`note`、`retracted_reason` 等不得出現在 `docs/` 任何檔案(撤回原因不公開,決議 N-3)。某筆一輪下來未命中任何項目時,寫入私有的診斷檔,不寫入任何 `docs/` 檔案。規格依據:§5.6、§10.4、`INV-03`/`07`/`08`/`50`/`52`。

**Blocked by:** 04(宣告式規則表骨架、rulesVersion 與黃金檔驅動測試框架)、07(監控名單載入、公司比對、標籤、受害歸屬與宣稱判定)

**Status:** done

- [x] 確認清單缺檔或 JSON 損毀時,整輪中止、不寫 `latest.json`、不提交、不發布(`AC-G01`、`INV-50`)(新庫 #35;`tests/test_confirmations.py` `FailClosedTest.test_missing_file`/`test_not_json`;`tests/test_pipeline.py` `test_missing_or_corrupt_private_input_aborts_before_any_write`;`tests/test_collect_job.py` `test_an_aborted_round_is_an_error_and_the_gate_is_skipped`)
- [x] 缺 `evidence_urls` 或缺 `confirmed_at` 的條目無效,不產生確認(`AC-R06`、`AC-R07`)(`RowValidationTest.test_evidence_urls_are_required_http_urls`、`test_company_without_a_valid_confirmed_at_is_rejected_even_with_a_group`;用語已過時:只有以 `company` 指認者必填 `confirmed_at`,見 `test_id_or_cve_matches_do_not_need_confirmed_at`)
- [x] 有效條目讓宣稱成為已確認;項目日期須落在確認時間 `T-30d` 到 `T+14d` 內,邊界值 `±1 秒` 有測試(`AC-R05`、`AC-R08`、`AC-R35`)(`tests/test_priority.py` `test_ac_r05_a_valid_confirmation_lifts_it_to_p0`;AC-R35 的 ±1 秒邊界見新庫 #77 `MatchingTest.test_window_edges_to_the_second_ac_r35`)
- [x] 撤回後只公開『已撤回』與撤回時間,原因文字不出現在任何公開輸出(`AC-R10`、`AC-G13` 的資料面)(`RetractionTest.test_retraction_reason_never_reaches_the_item`、`PublicWhitelistTest.test_derived_fields_have_exactly_the_whitelisted_keys`;`tests/test_pipeline.py` `test_a_retraction_with_a_short_reason_passes_and_the_reason_stays_private`)
- [x] 『產品或市場新聞』不因命中確認條目而被當成遭駭(`AC-R09`)(`MatchingTest.test_product_news_about_the_company_is_not_an_incident`;`tests/test_priority.py` `test_ac_r09_product_news_never_takes_the_confirmation_path`)
- [x] 診斷檔只寫私有目錄,`docs/` 任何檔案都不含其內容(`AC-G07`);只有白名單欄位進入卡片(`AC-G08`)(`DiagnosticsTest.test_refuses_to_write_inside_docs`、`test_relative_paths_and_symlinks_into_docs_are_refused_too`、`test_payload_has_no_private_fields`;`tests/test_pipeline.py` `test_an_unmatched_confirmation_stays_in_private_diagnostics`)
- [x] `independentConfirmation` 只能由確認清單設定,其他模組無法設定(`INV-03`)(`SingleSourceOfConfirmationTest.test_no_other_module_writes_the_confirmation_fields`(AST 掃 `collector/*.py`)與掃描器自檢 `test_the_scanner_catches_each_way_of_writing_the_field`)
