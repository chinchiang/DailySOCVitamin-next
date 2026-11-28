# 11: 全球優先序:P0 與 P1 路徑

**What to build:** 實作 §6.5 優先序規則表中通往 P0 與 P1 的規則,依固定順序評估、首個命中即定案:`R-KEV-RANSOM`、`R-WATCH-RANSOM-CONFIRMED`、`R-COMPANY-VERIFY`、`R-KEV`、`R-EXPLOITED-AUTH`、`R-WATCH-HIT`。P0 的入口只有兩條(KEV 且勒索旗標;監控名單公司且有確認清單的獨立確認);leak-site 與媒體轉述宣稱在獨立確認前優先序最高 P1。規格依據:§6.5 #1~#6、`INV-01`~`04`、`INV-06`、`INV-09`。

**Blocked by:** 07(監控名單載入、公司比對、標籤、受害歸屬與宣稱判定)、08(確認清單)、10(Admiralty 評鑑兩軸)

**Status:** done

- [x] `AC-R01`~`AC-R14` 全部有對應測試(新庫 #37;`tests/test_priority.py` `KevTest`、`LeakSiteClaimTest`、`MediaAndOfficialTest` 的 `test_ac_r01`~`test_ac_r14`(R06、R07 合併在 `test_ac_r06_r07_invalid_rows_are_not_applied`);票上列的 6 條規則順序已過時,現行規則表 15 列)
- [x] 監控名單公司的 leak-site 宣稱:單聚合器、確認清單無條目時為 P1 `R-COMPANY-VERIFY`;有有效確認條目時才升 P0(`AC-R03`~`AC-R05`)(`LeakSiteClaimTest.test_ac_r03_watchlist_company_single_tracker_is_company_verify`、`test_ac_r04_two_trackers_still_p1_never_p0`、`test_ac_r05_a_valid_confirmation_lifts_it_to_p0`)
- [x] 官方通告或媒體報導本身不構成獨立確認;監控名單公司的勒索事件無確認清單條目時優先序最高 P1(`INV-06`、`AC-R12`)(`MediaAndOfficialTest.test_ac_r12_an_official_advisory_alone_is_never_a_confirmation`、`test_ac_r11_*`;`InvariantTest.test_inv_04_and_06_unconfirmed_claims_and_incidents_are_never_p0`(4000 筆隨機))
- [x] 漏洞公告不觸發 `R-WATCH-HIT`,也不走 P0 確認路徑(`INV-09`)(`MediaAndOfficialTest.test_a_vulnerability_advisory_never_triggers_watch_hit`、`InvariantTest.test_inv_09_vulnerability_advisories_never_take_the_incident_paths`)
- [x] 媒體轉述宣稱有有效確認條目時的行為正確(`AC-R29`、`AC-R30`)(`MediaAndOfficialTest.test_ac_r30_a_media_claim_with_a_confirmation_is_p0`;官方通告見 `test_ac_r29_an_official_advisory_with_a_confirmation_is_p0`)
- [x] 規則表與黃金檔同步更新,`rulesVersion` 遞增(`rulesVersion` 由 2026-11-02a 遞增為 2026-11-02b;`tests/test_rules_golden.py` `GoldenFileTest.test_code_table_matches_golden_file`)
