# 26: 臺灣與暗網分頁

**What to build:** 臺灣分頁:臺灣相關的項目(監控名單命中、`twcert`、國別未與內文矛盾的受害者在臺灣、內容涉臺)。暗網分頁:預設只顯示『臺灣或監控名單相關』,可切換為全部;受害者名稱已遮蔽,公司身分由 `matchedCompanies` 呈現。顯示筆數上限與降噪(§6.12)屬 M2。規格依據:§5.2、§6.7 `twLevel`、§6.12、決議 N-7。

**Blocked by:** 25(卡片元件、總覽、P0/P1 與來源健康分頁)

**Status:** done

- [x] 暗網分頁預設過濾與切換全部皆有固定資料測試(新庫 #74;`tests/frontend/tabs.test.js`「renderView dark:預設只列相關,#dark-all 列全部…(第 26 張 T7)」、「start:#dark ↔ #dark-all 切換只重繪、不重抓資料、不換值班(第 26 張 T10)」)
- [x] 暗網卡片只顯示遮罩後的受害者名稱,不嘗試還原;監控名單命中者顯示 `matchedCompanies` 的公司(`tabs.test.js`「renderCard:命中監控名單時顯示一行公司名(zh,缺則 en、id);暗網受害者名稱照遮罩原樣(第 26 張決議 6)」;`docs/app.js` 完全不讀 `victimName`)
- [x] 臺灣分頁的納入條件與 `twLevel` 一致,被判國別矛盾的項目不在其中(`tabs.test.js`「isTaiwan:assessment.twLevel 為「高」或「中」才算臺灣相關…」、「renderView tw:…國別矛盾與「低」不在其中;空狀態(第 26 張 T6)」)
- [x] 所有資料字串已跳脫(`AC-F01`)(`tests/frontend/app.test.js`「跳脫:每個惡意字串放進每個資料欄位,每個分頁的輸出都安全」;`tabs.test.js`「未跳脫的版本:臺灣、暗網、暗網全部三頁的惡意字串都會被抓到…」)
