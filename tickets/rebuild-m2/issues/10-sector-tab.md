# 10: 群組分頁(預設電子業)

**What to build:** 新增群組分頁:依名單群組列出相關項目,分頁標題、KPI 名稱、子產業標籤都讀 `watchlistMeta`;群組數量不同時版面仍正常。分頁加入 `VIEWS` 後自動納入整頁安全測試。規格依據:§9.1 `sector` 分頁、F-15、§5.8。

**Blocked by:** 09(可設定的監控名單與 KPI 群組)

**Status:** done

- [x] 預設資料集下分頁顯示三個群組與各自的子產業(`tests/frontend/tabs.test.js` 的「sector:三個群組各一段…」;截圖 `sector-1280`;資料 PR #119 後線上 `watchlistMeta.members` 為 5/18/18;新庫 #118)
- [x] 名單只有一個群組、或有五個群組時,版面正常、沒有寫死字樣(F-15)(`tabs.test.js` 的「sector:名單只有一個群組或有五個群組時…」「watchlistMeta 形狀錯誤時不壞」;`tests/test_frontend.py` 的 `NoHardcodedGroupNamesTest`;新庫 #118)
- [x] 惡意的群組名稱與子產業標籤不產生可執行內容;整頁安全測試涵蓋新分頁(`tests/frontend/app.test.js`:群組、子產業、members、`matchedCompanies.sector/sub` 放入惡意字串,`VIEWS` 前提測試含 `sector`;新庫 #118)
- [x] 中英字串齊全;手機寬度與列印樣式沿用既有規則(`STR.en`/`STR.zh` 檢查與英文版 ASCII 整頁測試;390 寬截圖底部 6 個分頁並排、列印 PDF;新庫 #118)
