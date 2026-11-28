# 04: 來源 `psirt_msrc`、`psirt_fortinet`

**What to build:** 廠商通告兩個來源。MSRC:Patch Tuesday 量大時個別列出重點 15 筆(`PSIRT_CAP`)加 1 張彙總卡,重點依影響類型排序(RCE > 權限提升 > 安全功能繞過 > 資訊洩漏/偽冒/竄改 > 阻斷服務)。Fortinet:上限 15 筆,濾掉「僅資訊性修訂」的更新;無資料 40 天才算異常(已在天數表)。規格依據:§4.2 T2、§6。

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] 盤點:對照 SPEC §4.2 該來源的列與舊庫 `collector/collect.py` 的對應實作;取得真實回應樣本(存未追蹤的 `.scratch/m4-samples/`),據以建立固定資料
- [ ] 來源規格(鍵、層級、可靠度、預算)與 `pipeline` 的收集順序;無資料天數表(`rules_table.PARAMS`)有該來源的列,動到 `PARAMS` 時升 `RULES_VERSION`、同步黃金檔與附錄 E
- [ ] 主網址失敗改用備援並註明(AC-S01);都失敗記 `error`、整輪不中止(AC-S02);無日期或無法解析視為失敗(AC-S04)
- [ ] 線上:合併後的下一輪收集該來源狀態 `ok`、有項目,核對真實資料
- [ ] MSRC 大量發布:重點 15 筆的排序與彙總卡的內容(固定資料含一次 Patch Tuesday)
- [ ] Fortinet「僅資訊性修訂」被濾除
- [ ] `PSIRT_CAP` 等上限進 `PARAMS`
- [ ] `JUDGMENT_FILES`:新模組若被回放載入,加進清單或寫明豁免理由;改到清單內的檔案時說明內文附三節與兩行計數
- [ ] 變異驗證
