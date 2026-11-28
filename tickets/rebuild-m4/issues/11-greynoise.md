# 11: 來源 `greynoise`:正確回報「未設定」

**What to build:** 擁有者 2026-11-29 裁示不訂 GreyNoise 的付費方案。社群方案用不了 CVE 端點,SPEC 規定此時視為 `unconfigured`。本票只做「正確回報」:沒有金鑰 → `unconfigured` 並說明原因;若日後設了金鑰但方案不支援或回 401 → 記 `error` 並提示更新金鑰。富化本身(查 KEV 與監控名單 CVE 的掃描活動)不實作,留到有付費方案時另開票。規格依據:§4.2 T3、§4.3。

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] 盤點:舊庫 `enrich_greynoise` 的判斷與訊息;決定保留哪些
- [ ] 沒有金鑰 → `unconfigured`;401 → `error` 並有可行動的說明;兩者都不影響其他來源
- [ ] SPEC §4.2 註明富化未實作與原因
- [ ] 變異驗證
