# 03: 來源 `cisa_ics`(CISA ICS 通告,CSAF)

**What to build:** 第一個新來源:官方、不需金鑰、判定規則 `R-OT-ADVISORY` 已在等資料(AC-R20)。用它走通「加一個來源」的整條路徑。取 `cisagov/CSAF` 的 `csaf_files/OT/white/`,上限 40(`CSAF_CAP`)、預算 120 秒;403 時改瀏覽器標頭重試;以 `ICSA-yy-ddd-nn`/`ICSMA-…` 為正規網址;要處理通告整份撤銷與 CVE 駁回的修訂(2026-09 有實例)。規格依據:§4.2 T4、§6(OT 規則)、AC-R20。

**Blocked by:** 01

**Status:** done

- [x] 盤點:對照 SPEC §4.2 該來源的列與舊庫 `collector/collect.py` 的對應實作;取得真實回應樣本(存未追蹤的 `.scratch/m4-samples/`),據以建立固定資料 —— `.scratch/m4-03/inventory.md`;固定資料 `tests/fixtures/cisa_ics/`(#180)
- [x] 來源規格(鍵、層級、可靠度、預算)與 `pipeline` 的收集順序;無資料天數表(`rules_table.PARAMS`)有該來源的列,動到 `PARAMS` 時升 `RULES_VERSION`、同步黃金檔與附錄 E —— `cisaIcsWindowDays`、`cisaIcsCap`;`RULES_VERSION` 2026-11-29(#180)。無資料天數用預設 30 天
- [x] 主網址失敗改用備援並註明(AC-S01);都失敗記 `error`、整輪不中止(AC-S02);無日期或無法解析視為失敗(AC-S04) —— 裁示「不做備援」,AC-S01 對這個來源不適用;AC-S02、AC-S04:`tests/test_cisa_ics.py`(#180)
- [x] 線上:合併後的下一輪收集該來源狀態 `ok`、有項目,核對真實資料 —— 2026-11-29 19:28 那一輪:`ok`、3 則,都是 P2/`R-OT-ADVISORY`、帶 `ot`
- [x] 通告撤銷或 CVE 駁回的修訂:項目不再列出或標示修訂(固定資料含這個案例) —— 被撤銷的通告不列出、備註編號;固定資料含真實的 ICSA-26-209-02(#180)
- [x] 把「加一個來源要改哪些地方」整理成清單,寫進 `AGENTS.md` 或來源模組的檔頭,後面的票照著做 —— `collector/SOURCES.md`,`AGENTS.md` 指向它(#180)
- [x] `JUDGMENT_FILES`:新模組若被回放載入,加進清單或寫明豁免理由;改到清單內的檔案時說明內文附三節與兩行計數 —— `cisa_ics.py` 不被回放載入;改了 `rules_table.py`,#180 附三節與兩行計數
- [x] 變異驗證 —— 62 個全殺(#180)
