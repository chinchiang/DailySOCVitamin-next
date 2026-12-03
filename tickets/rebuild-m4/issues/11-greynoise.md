# 11: 來源 `greynoise`:正確回報「未設定」

**What to build:** 擁有者 2026-11-29 裁示不訂 GreyNoise 的付費方案。社群方案用不了 CVE 端點,SPEC 規定此時視為 `unconfigured`。本票只做「正確回報」:沒有金鑰 → `unconfigured` 並說明原因;若日後設了金鑰但方案不支援或回 401 → 記 `error` 並提示更新金鑰。富化本身(查 KEV 與監控名單 CVE 的掃描活動)不實作,留到有付費方案時另開票。規格依據:§4.2 T3、§4.3。

**Blocked by:** 03

**Status:** done

- [x] 盤點:舊庫 `enrich_greynoise` 的判斷與訊息;決定保留哪些(保留無金鑰、金絲雀 `CVE-2024-3400`、401 → `error`、402/403/404 → `unconfigured`;金絲雀 200 也記 `unconfigured`;富化本體不保留。見 PR #219 摘要)
- [x] 沒有金鑰 → `unconfigured`;401 → `error` 並有可行動的說明;兩者都不影響其他來源(`test_greynoise.NoKeyTest.test_missing_or_blank_key_is_unconfigured_with_the_reason_and_no_request`、`test_greynoise.CanaryTest.test_401_is_an_error_asking_to_renew_the_key`、`test_pipeline.RoundTest.test_greynoise_reads_the_round_environ_with_a_budget_and_masks_the_key`、`test_pipeline.RoundTest.test_health_table_has_the_m1_sources_and_the_fixed_rows_only`;PR #219)
- [x] SPEC §4.2 註明富化未實作與原因(PR #219;§7.1 第 6～8 步一併改寫)
- [x] 變異驗證(`greynoise.py` 18／18、`pipeline.py` 3／3;PR #219 證據段)
