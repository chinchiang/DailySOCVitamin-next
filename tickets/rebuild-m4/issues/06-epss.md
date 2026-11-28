# 06: `epss` 富化

**What to build:** 關鍵來源。對**所有帶 CVE 的項目**(不只 KEV)查 FIRST EPSS API,必須在判定之前完成(規則 `epssHigh` 等要用)。項目帶 `epssMeta{scoreDate, modelVersion, source}`;FIRST 回應不含模型版本,取不到時照實標示「未取得」;覆蓋率低於 `EPSS_MIN_COVERAGE`(0.5)視為降級。規格依據:§4.2 T3、§5、§6、§7.1。

**Blocked by:** 05

**Status:** ready-for-agent

- [ ] 盤點:對照 SPEC §4.2 該來源的列與舊庫 `collector/collect.py` 的對應實作;取得真實回應樣本(存未追蹤的 `.scratch/m4-samples/`),據以建立固定資料
- [ ] 來源規格(鍵、層級、可靠度、預算)與 `pipeline` 的收集順序;無資料天數表(`rules_table.PARAMS`)有該來源的列,動到 `PARAMS` 時升 `RULES_VERSION`、同步黃金檔與附錄 E
- [ ] 富化在判定之前;取不到時項目照常判定,`epss` 留空而不是 0
- [ ] `epssMeta` 三個欄位;模型版本取不到時標示「未取得」
- [ ] 覆蓋率低於門檻 → 來源降級並進 `run-status`;門檻在 `PARAMS`
- [ ] 線上:合併後的下一輪收集該來源狀態 `ok`、有項目,核對真實資料
- [ ] `JUDGMENT_FILES`:新模組若被回放載入,加進清單或寫明豁免理由;改到清單內的檔案時說明內文附三節與兩行計數
- [ ] 變異驗證
