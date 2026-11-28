# 07: 前端新鮮度燈號、輪詢與 `run-status`

**What to build:** 站台多日沒更新時沒有醒目警示(L2-14)。燈號依 `generatedAt` 與門檻顯示 `LIVE`／`STALE`／`OFFLINE`(F-2,不得寫死 LIVE);每 5 分鐘輪詢,拿到相同資料時不重繪、不重置分頁、篩選與捲動位置;`run-status.json` 的 `generatedAt` 與 `latest.json` 不同時不採用;本輪降級(來源失敗、警示)在來源健康分頁顯示。門檻由資料檔帶出或與 `rules_table.PARAMS` 同源,不在前端另寫一份。本票會動 `docs/**`。規格依據:§9.2 F-2、§12.2、AC-F05、AC-F06、AC-F08、INV-30。

**Blocked by:** 06

**Status:** ready-for-agent

- [ ] 盤點:F-2 與 §12.2 的門檻定義;`run-status.json` 現有欄位;前端目前怎麼顯示時間
- [ ] `generatedAt` 在門檻內 → `LIVE`;超過 → `STALE`;瀏覽器離線或連續載入失敗 → `OFFLINE`(以假時鐘測試,含邊界)(AC-F05)
- [ ] 輪詢拿到相同資料 → 不重繪,分頁、篩選、捲動位置不變(AC-F06)
- [ ] `run-status.json` 的 `generatedAt` 與 `latest.json` 不同 → 不採用,不顯示它的內容(AC-F08)
- [ ] 降級與警示的顯示不含任何不該公開的內容(公開守門照常通過)
- [ ] 部署後以真實站台核對(截圖留證)
- [ ] 變異驗證
