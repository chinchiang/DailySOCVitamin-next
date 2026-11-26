# 06: 追蹤彈:KEV 從收集到線上站台

**What to build:** 最薄但完整的一條線:真實的 `cisa_kev` 資料(官方 JSON、GitHub 鏡像備援、近 60 天收錄)經來源外殼收集 → 以規則表判定(`R-KEV-RANSOM` 與 `R-KEV` 兩條規則)→ 經唯一寫檔出口寫出帶 `schemaVersion`、`generatedAt`、`rulesVersion`、`items`、`health` 的 `latest.json` → 最小頁面顯示項目與健康狀態 → 經現有的守門與發布流程上線,部署後核對通過。資料由命令手動產生,再走一般拉取請求進 `main`;排程與自動提交在第 23、24 張。判定欄位只含目前規則表已實作者,其餘由後續票補齊。規格依據:§4.2 `cisa_kev`、§5.2、§5.3、§6.5 #1 #4。

**Blocked by:** 01(HTTP 抓取元件)、02(資訊來源檔解析、網頁轉文字與日期時區解析)、03(來源契約外殼)、04(宣告式規則表骨架、rulesVersion 與黃金檔驅動測試框架)、05(前端測試基礎)

**Status:** done

- [x] 官方來源失敗時改用鏡像,兩者都失敗才記 `error`,且有固定資料測試(新庫 #30;`tests/test_cisa_kev.py` `FallbackTest.test_every_official_failure_switches_to_mirror_with_a_note_ac_s01`(13 種官方失敗)、`test_error_only_when_both_fail_ac_s02`)
- [x] `knownRansomwareCampaignUse` 為 `Known` 的項目走 `R-KEV-RANSOM`,其餘走 `R-KEV`;`Unknown` 不被當成『未被勒索使用』(`AC-R01`、`AC-R02`)(`RansomFlagTest.test_known_goes_to_p0_ransom_rule_ac_r01`、`test_unknown_is_not_treated_as_not_used_ac_r02`、`test_other_values_never_count_as_known`;畫面另見 `tests/frontend/app.test.js`「Unknown 不被當成「未被勒索使用」(AC-R02)」)
- [x] `latest.json` 經唯一寫檔出口寫出,頂層有 `schemaVersion`、`generatedAt`、`rulesVersion`(`AC-C04`)(原 `tests/test_tracer.py` 已在 #50 刪除,改由 `tests/test_pipeline.py` `RoundTest.test_a_round_writes_latest_then_private_state_and_run_status_last`、`BuildLatestContractTest.test_top_level_fields_and_empty_m2_structures`、`tests/test_write_gate.py` `SingleExitTest.test_project_has_no_other_write_path` 承接)
- [x] 線上站台的 `latest.json` 與倉庫內的值一致,部署與部署後核對皆成功(新庫 #31 `reports/m1-06-tracer-live.md` 第 2、3 節與 `reports/evidence/m1-06-deploy-run-41353451511.json`、`m1-06-live-vs-repo-hashes.md`:部署 41353451511 四階段成功、三個檔案 SHA-256 一致;此後每次前端部署也比對過線上與 `main` 逐位元組相同)
- [x] 頁面顯示的所有資料字串都已跳脫(現行 `tests/frontend/app.test.js`「跳脫:每個惡意字串放進每個資料欄位,每個分頁的輸出都安全」、「未跳脫的版本會讓同一組斷言失敗(AC-F01)」;新庫 #32 補記擁有者目視正常)
- [x] 票內明列尚未實作的欄位(`admiralty`、`assessment`、`matchedCompanies` 等),由第 7~13、20 張補齊,不假裝完整(`collector/cisa_kev.py` `PENDING_FIELDS`;`tests/test_cisa_kev.py` `ItemShapeTest.test_unimplemented_fields_are_absent_not_faked`、`test_pending_fields_are_exactly_the_spec_fields_not_yet_implemented`;清單現在的意思是「收集器階段不產生、由 judge_chain 補上」)
