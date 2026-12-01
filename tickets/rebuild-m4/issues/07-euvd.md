# 07: 來源 `euvd`

**What to build:** ENISA 歐盟漏洞資料庫的 search 端點:21 天、每頁 100、最多 3 頁、預算 120 秒;「已遭利用」標籤 → `exploited`。與 NVD、KEV 同一個 CVE 時由去重合併並補欄位。規格依據:§4.2 T1、§6.10。

**Blocked by:** 05

**Status:** done

- [x] 盤點:對照 SPEC §4.2 該來源的列與舊庫 `collector/collect.py` 的對應實作;取得真實回應樣本(存未追蹤的 `.scratch/m4-samples/`),據以建立固定資料 —— `.scratch/m4-07/inventory.md`;固定資料 `tests/fixtures/euvd/`(#185)
- [x] 來源規格(鍵、層級、可靠度、預算)與 `pipeline` 的收集順序;無資料天數表(`rules_table.PARAMS`)有該來源的列,動到 `PARAMS` 時升 `RULES_VERSION`、同步黃金檔與附錄 E —— `euvdWindowDays`;裁示「視窗看遭利用日期」。無資料天數用預設 30 天(#185)
- [x] 主網址失敗改用備援並註明(AC-S01);都失敗記 `error`、整輪不中止(AC-S02);無日期或無法解析視為失敗(AC-S04) —— `tests/test_euvd.py` 的 `FailureTest`(#185)
- [x] 線上:合併後的下一輪收集該來源狀態 `ok`、有項目,核對真實資料 —— 2026-11-30 08:49 那一輪:`ok`、35 筆、3.3 秒;33 筆併進 KEV 卡,淨增 2 張 P1/`R-EXPLOITED-AUTH`
- [x] 「已遭利用」→ `exploited` 標籤 —— `test_an_euvd_item_is_p1_by_authoritative_exploitation`(#185)
- [x] 與 NVD/KEV 同 CVE 的項目合併成一張卡,欄位互補(`dedupe.FILL_FIELDS`) —— `test_the_same_cve_from_kev_absorbs_the_euvd_item`、`test_an_nvd_card_of_the_same_cve_is_absorbed_and_the_result_is_p1`;線上 33 張 KEV 卡補上了 CVSS 與 `exploited`(#185)
- [x] `JUDGMENT_FILES`:新模組若被回放載入,加進清單或寫明豁免理由;改到清單內的檔案時說明內文附三節與兩行計數 —— `euvd.py` 不被回放載入;#185 附三節與兩行計數
- [x] 變異驗證 —— 48 個全殺(#185)
