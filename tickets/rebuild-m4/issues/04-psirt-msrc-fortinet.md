# 04: 來源 `psirt_msrc`、`psirt_fortinet`

**What to build:** 廠商通告兩個來源。MSRC:Patch Tuesday 量大時個別列出重點 15 筆(`PSIRT_CAP`)加 1 張彙總卡,重點依影響類型排序(RCE > 權限提升 > 安全功能繞過 > 資訊洩漏/偽冒/竄改 > 阻斷服務)。Fortinet:上限 15 筆,濾掉「僅資訊性修訂」的更新;無資料 40 天才算異常(已在天數表)。規格依據:§4.2 T2、§6。

**Blocked by:** 03

**Status:** done

- [x] 盤點:對照 SPEC §4.2 該來源的列與舊庫 `collector/collect.py` 的對應實作;取得真實回應樣本(存未追蹤的 `.scratch/m4-samples/`),據以建立固定資料 —— `.scratch/m4-04/inventory.md`;固定資料 `tests/fixtures/psirt/`(#181)
- [x] 來源規格(鍵、層級、可靠度、預算)與 `pipeline` 的收集順序;無資料天數表(`rules_table.PARAMS`)有該來源的列,動到 `PARAMS` 時升 `RULES_VERSION`、同步黃金檔與附錄 E —— `psirtWindowDays`、`psirtCap`;`psirt_fortinet` 無資料 40 天(M1 已有)(#181)
- [x] 主網址失敗改用備援並註明(AC-S01);都失敗記 `error`、整輪不中止(AC-S02);無日期或無法解析視為失敗(AC-S04) —— Fortinet 有備援(`tests/test_psirt.py`);MSRC 沒有第二個網址,失敗即記失敗(#181)
- [x] 線上:合併後的下一輪收集該來源狀態 `ok`、有項目,核對真實資料(自 2026-11-29 19:28 起 22 輪,兩個來源全部 `ok`。MSRC:12-08 Patch Tuesday 之後第一輪 2026-12-09 08:46(資料提交 fb0d40d,資料 PR #244)起,個別列出 15 筆加彙總卡「Microsoft MSRC:近 7 日 1330 筆產品安全通告(個別列出 15 筆)」;1330 筆於 2026-12-10 直接讀 MSRC RSS 核對:7 日內 1,557 個不重複連結,其中 1,531 則在 12-08 發布,扣除非微軟產品約 230 則與資訊性修訂後量級一致。Fortinet:前 21 輪 0 筆,2026-12-10 08:54(2a8710d,#246)第一次有項目,個別列出 15 筆加彙總卡「Fortinet PSIRT:近 7 日 16 筆產品安全通告(個別列出 15 筆)」;M4 報告「來源觀察」,#240)
- [x] MSRC 大量發布:重點 15 筆的排序與彙總卡的內容(固定資料含一次 Patch Tuesday) —— `tests/test_psirt.py` 的 `MsrcTest`(固定資料含 2026-11-10 Patch Tuesday)(#181)
- [x] Fortinet「僅資訊性修訂」被濾除 —— `test_informational_revisions_are_dropped`(#181)
- [x] `PSIRT_CAP` 等上限進 `PARAMS` —— `psirtCap = 15`(#181)
- [x] `JUDGMENT_FILES`:新模組若被回放載入,加進清單或寫明豁免理由;改到清單內的檔案時說明內文附三節與兩行計數 —— `psirt.py` 不被回放載入;#181 附三節與兩行計數
- [x] 變異驗證 —— 74 個全殺(#181)
