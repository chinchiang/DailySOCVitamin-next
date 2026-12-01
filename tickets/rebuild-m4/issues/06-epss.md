# 06: `epss` 富化

**What to build:** 關鍵來源。對**所有帶 CVE 的項目**(不只 KEV)查 FIRST EPSS API,必須在判定之前完成(規則 `epssHigh` 等要用)。項目帶 `epssMeta{scoreDate, modelVersion, source}`;FIRST 回應不含模型版本,取不到時照實標示「未取得」;覆蓋率低於 `EPSS_MIN_COVERAGE`(0.5)視為降級。規格依據:§4.2 T3、§5、§6、§7.1。

**承第 01 張(審查發現):** `epss` 是關鍵來源,卻依 §7.1 在所有來源之後才抓——整輪預算不夠時被略過的會是它,與「關鍵來源先抓」的原則相撞;`tests/test_pipeline.py` 的 `test_critical_sources_are_collected_before_the_others` 在 EPSS 接上後也會變紅。本票要決定:為 EPSS 保留預算(例如收集階段的期限提早結束,留 90 秒給富化),或調整那個測試的範圍並寫明理由;並把 `run.slow_warning()` 的呼叫點移到最後一次抓取之後。

**Blocked by:** 05

**Status:** done

- [x] 盤點:對照 SPEC §4.2 該來源的列與舊庫 `collector/collect.py` 的對應實作;取得真實回應樣本(存未追蹤的 `.scratch/m4-samples/`),據以建立固定資料 —— `.scratch/m4-06/inventory.md`;固定資料 `tests/fixtures/epss/`(#184)
- [x] 來源規格(鍵、層級、可靠度、預算)與 `pipeline` 的收集順序;無資料天數表(`rules_table.PARAMS`)有該來源的列,動到 `PARAMS` 時升 `RULES_VERSION`、同步黃金檔與附錄 E —— `epssMinCoverage`;裁示「替 EPSS 保留 90 秒」(`Run(reserve_sec=…)`)(#184)
- [x] 富化在判定之前;取不到時項目照常判定,`epss` 留空而不是 0 —— `test_epss_is_filled_in_before_judging`;FIRST 有回應但沒有該 CVE 時留空。**與票面不同**:本輪沒查成的 CVE 沿用上一輪的分數(#184 說明內文已寫明,擁有者合併時知悉)
- [x] `epssMeta` 三個欄位;模型版本取不到時標示「未取得」 —— `modelVersion` 一律「未取得」(#184)
- [x] 覆蓋率低於門檻 → 來源降級並進 `run-status`;門檻在 `PARAMS` —— `tests/test_epss.py` 的 `CoverageTest`(#184)
- [x] 線上:合併後的下一輪收集該來源狀態 `ok`、有項目,核對真實資料 —— 2026-11-30 08:49 那一輪:`ok`、查 88 個 CVE、取得 86 個、0.2 秒;86 個項目帶 `epss` 與 `epssMeta`
- [x] `JUDGMENT_FILES`:新模組若被回放載入,加進清單或寫明豁免理由;改到清單內的檔案時說明內文附三節與兩行計數 —— `epss.py` 已列入(#184)
- [x] 變異驗證 —— 54 個全殺(#184)
