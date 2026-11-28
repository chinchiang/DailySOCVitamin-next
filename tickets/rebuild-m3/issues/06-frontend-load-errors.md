# 06: 前端載入失敗、重試與儲存例外

**What to build:** 前端對載入失敗的處理(AC-F03、F04、F07)沒有測試標代號。`latest.json` 載入失敗時頁首顯示錯誤並可重試,依賴主資料的區塊隱藏;某月封存 404 時顯示錯誤、可重試、不快取失敗;`localStorage` 拋例外時頁面仍正常(`docs/app.js` 已有部分防護,盤點時確認缺口)。本票會動 `docs/**`,合併即觸發部署。規格依據:§9、AC-F03、AC-F04、AC-F07。

**Blocked by:** 無

**Status:** done

- [x] 盤點:`docs/app.js` 現有的錯誤處理與測試(`tests/` 的前端測試怎麼跑),逐項標明已具備或缺(新庫 #153 說明內文(`.scratch/m3-06/inventory.md`))
- [x] `latest.json` 回 404、逾時、非 JSON → 頁首錯誤訊息與重試鈕;依賴主資料的區塊隱藏;重試成功後恢復(AC-F03)(`tests/frontend/tabs.test.js`「start:載入失敗保留外框…(AC-F03)」「start:latest.json 掛住不回應…(AC-F03)」)
- [x] 某月封存 404 → 該分頁顯示錯誤與重試;失敗不進快取,重試會再發請求(AC-F04)(「start:月份或索引讀取失敗時…(F-3、AC-F04)」「start:封存索引或月份掛住不回應…(AC-F04)」)
- [x] `localStorage` 的讀、寫、取屬性拋例外 → 頁面照常運作(AC-F07)(「rotateDuty:…(AC-F07)」「start:…localStorage 存取拋例外仍正常(AC-F07)」「readLang/saveLang:…(AC-F07)」)
- [x] 中英兩種語系的錯誤文字都有;不引入外部資源(「start:錯誤畫面也能切換語言,重試鍵仍有效」、`tests/test_frontend.py` 的匯入檢查。註:線上截圖只拍了中文介面)
- [x] 部署後以真實站台核對(截圖留證)(2026-11-26 以瀏覽器攔截請求核對七個情境(截圖在 `.scratch/m3-06/shots/`,已傳給擁有者);讀本文的 60 秒時限沒有在線上核對)
- [x] 變異驗證(新庫 #153 說明內文(19 個全殺))
