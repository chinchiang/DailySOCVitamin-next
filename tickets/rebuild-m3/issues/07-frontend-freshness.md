# 07: 前端新鮮度燈號、輪詢與 `run-status`

**What to build:** 站台多日沒更新時沒有醒目警示(L2-14)。燈號依 `generatedAt` 與門檻顯示 `LIVE`／`STALE`／`OFFLINE`(F-2,不得寫死 LIVE);每 5 分鐘輪詢,拿到相同資料時不重繪、不重置分頁、篩選與捲動位置;`run-status.json` 的 `generatedAt` 與 `latest.json` 不同時不採用;本輪降級(來源失敗、警示)在來源健康分頁顯示。門檻由資料檔帶出或與 `rules_table.PARAMS` 同源,不在前端另寫一份。本票會動 `docs/**`。規格依據:§9.2 F-2、§12.2、AC-F05、AC-F06、AC-F08、INV-30。

**Blocked by:** 06

**Status:** done

- [x] 盤點:F-2 與 §12.2 的門檻定義;`run-status.json` 現有欄位;前端目前怎麼顯示時間(新庫 #156 說明內文(`.scratch/m3-07/inventory.md`))
- [x] `generatedAt` 在門檻內 → `LIVE`;超過 → `STALE`;瀏覽器離線或連續載入失敗 → `OFFLINE`(以假時鐘測試,含邊界)(AC-F05)(`tests/frontend/tabs.test.js`「freshness:門檻內 LIVE、超過 STALE…」「start:資料沒變但放到超過門檻…(AC-F05)」「start:輪詢失敗時…連續 2 次才 OFFLINE…(AC-F05)」「start:瀏覽器離線立刻 OFFLINE…(AC-F05)」)
- [x] 輪詢拿到相同資料 → 不重繪,分頁、篩選、捲動位置不變(AC-F06)(「start:輪詢拿到相同資料 → 不重繪,分頁、封存篩選、捲動位置都不動(AC-F06)」)
- [x] `run-status.json` 的 `generatedAt` 與 `latest.json` 不同 → 不採用,不顯示它的內容(AC-F08)(「start:run-status 與本輪相同才顯示在來源健康分頁;不同、抓不到、形狀不對都不顯示…」)
- [x] 降級與警示的顯示不含任何不該公開的內容(公開守門照常通過)(公開守門照常通過(新庫 #156 說明內文);顯示的只有 `run-status.json` 已公開的三個清單)
- [x] 部署後以真實站台核對(截圖留證)(2026-11-26 以瀏覽器攔截請求核對(截圖在 `.scratch/m3-07/shots/`,已傳給擁有者)。註:當時線上資料還沒有 `staleAfterHours`(要等合併後的下一輪收集),真實資料下的燈號見行尾的線上補核對;線上補核對:2026-11-26 19:28 那一輪起公開站台的資料帶 `staleAfterHours: 18`,2026-11-28 真實站台頁首顯示「LIVE · 資料正常更新」)
- [x] 變異驗證(新庫 #156 說明內文)
