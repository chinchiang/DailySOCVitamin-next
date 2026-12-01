# 05: 來源 `nvd`

**What to build:** 關鍵來源。NVD REST API,依 `totalResults` 分頁:單頁 2000,首頁外最多再 4 頁;無金鑰間隔 6 秒、有 `NVD_API_KEY` 時 0.6 秒;缺漏分頁視為覆蓋率偏低並在健康表註明。金鑰只是提速,缺少時照常收集。規格依據:§4.2 T1、§4.3、§6。

**Blocked by:** 01

**Status:** done

- [x] 盤點:對照 SPEC §4.2 該來源的列與舊庫 `collector/collect.py` 的對應實作;取得真實回應樣本(存未追蹤的 `.scratch/m4-samples/`),據以建立固定資料 —— `.scratch/m4-05/inventory.md`;固定資料 `tests/fixtures/nvd/`(#183)
- [x] 來源規格(鍵、層級、可靠度、預算)與 `pipeline` 的收集順序;無資料天數表(`rules_table.PARAMS`)有該來源的列,動到 `PARAMS` 時升 `RULES_VERSION`、同步黃金檔與附錄 E —— `nvdWindowDays`、`nvdCap`;無資料 2 天(M1 已有)(#183)
- [x] 主網址失敗改用備援並註明(AC-S01);都失敗記 `error`、整輪不中止(AC-S02);無日期或無法解析視為失敗(AC-S04) —— NVD 沒有第二個端點,AC-S01 不適用;AC-S02、AC-S04:`tests/test_nvd.py`(#183)
- [x] 線上:合併後的下一輪收集該來源狀態 `ok`、有項目,核對真實資料 —— 2026-11-30 08:49 那一輪:`ok`、原始 548 筆、0.4 秒;項目 1(每日彙總卡「近 3 日新增 50 筆」;這 3 天沒有命中邊界/OT/監控名單的重大漏洞)
- [x] 分頁:依 `totalResults` 取完或到上限;缺頁時標示覆蓋率偏低,不記全綠 —— `tests/test_nvd.py` 的 `PagingTest`(#183)
- [x] 有無金鑰兩種間隔(假時鐘測試);金鑰不進日誌、不進任何輸出;帶認證請求遇跨來源重新導向不轉送標頭(AC-S07) —— 假時鐘測試與「金鑰不落在任何檔案」的整輪測試(#183);跨來源轉址不轉送由 `http_fetch` 負責(既有測試)。**線上以無金鑰執行**:收集步驟不得取用機密(INV-53),留到第 10 張決定
- [x] 回應超過 10 MB 拒收並記錄(AC-S09) —— `http_fetch` 既有行為;`tests/test_nvd.py` 的 `FailureTest`(#183)
- [x] `JUDGMENT_FILES`:新模組若被回放載入,加進清單或寫明豁免理由;改到清單內的檔案時說明內文附三節與兩行計數 —— `nvd.py` 不被回放載入;#183 附三節與兩行計數
- [x] 變異驗證 —— 66 個全殺(#183)
