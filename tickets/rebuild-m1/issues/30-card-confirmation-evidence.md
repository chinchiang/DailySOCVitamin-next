# 30: 卡片顯示確認清單的證據

**What to build:** AC-R05 要求命中有效確認的卡片顯示「證據類型、連結、登錄者、時間」。收集端已輸出 `confirmationSources`(每筆 `{type, urls, confirmedAt, confirmedBy, status}`,`collector/confirmations.py`),但 `docs/app.js` 沒有繪製它，只繪製撤回紀錄;因此 AC-G08(卡片只顯示 §10.4 白名單欄位)目前是空真。第 28 張驗收盤點時發現，列為 M1 驗收的前置。顯示方式(2026-11-16 使用者確認):證據類型的四個值(`VICTIM_STATEMENT`／`REGULATOR`／`LAW_ENFORCEMENT`／`INDEPENDENT_REPORTING`,§5.3)在 `STR.zh`/`STR.en` 各給標籤，未知值跳脫後原樣顯示並標 `// i18n:資料值`;連結顯示為「證據 1」「證據 2」…,一律經 `safeUrl`,`target="_blank" rel="noopener noreferrer"`;確認時間用卡片現有的臺北時間格式;登錄者有值才顯示(收集端已丟棄像個人聯絡方式的值);位置在撤回紀錄那一行之前。規格依據:AC-R05、AC-G08、§5.3、§10.4。

**Blocked by:** 無(收集端已輸出 `confirmationSources`)

**Status:** done

- [x] 有 `confirmationSources` 的卡片顯示每筆的證據類型標籤、證據連結、確認時間(臺北)與登錄者(有才顯示);沒有的卡片不多出任何元素(AC-R05)(新庫 #82(`01f4700`);`tests/frontend/tabs.test.js` `renderCard:確認證據每筆一行,含類型標籤、證據連結、台北日期與登錄者(AC-R05)`(四種類型標籤)、`renderCard:確認證據的缺值與異常資料`(登錄者 null/空字串/非字串不顯示;`undefined`、`[]`、`'x'`、`{}` 不畫確認行))
- [x] 卡片的確認資訊只含 §10.4 白名單欄位：資料裡混入 `note`、`retracted_reason`、`match` 等欄位也不出現在畫面(AC-G08)(`renderCard:確認證據只畫 §10.4 白名單欄位,混入的私有欄位不出現(AC-G08,第 30 張 S3)`;跨層契約 `tests/test_confirmations.py` `FrontendContractTest`)
- [x] 惡意資料(`javascript:` 網址、含 HTML 的類型與登錄者)不產生可執行內容；整頁安全測試涵蓋(`renderCard:每個惡意字串放進每個欄位,輸出都安全(AC-F01)`(含確認的 type、confirmedAt、confirmedBy、urls);非 http(s) 網址經 `safeUrl` 變 `#`(AC-R05 測試);整頁 `tests/frontend/app.test.js` `跳脫:每個惡意字串放進每個資料欄位,每個分頁的輸出都安全`、`前提:確認證據確實畫在總覽與 P0/P1 分頁的卡片上`)
- [x] 中英兩種語言的標籤都有，字串表測試通過(`renderShell(en):確認證據的類型與欄位標籤是英文(第 30 張 S2)`、`STR:中英字串表的鍵完全相同、值都是非空字串`、`STR.en:沒有任何中文字元;STR.zh 每個值都有中文`)
- [x] 部署後以注入固定資料的暫時副本截圖留證(線上 `latest.json` 目前沒有帶確認的項目)(#82 合併後部署 `43798524674` 成功,線上 `index.html`、`app.js`、`style.css` 與 `main` 逐位元組相同(新庫 `reports/evidence/m1/t30-live-sha256.txt`);截圖 `reports/evidence/m1/t30-live-zh-p1.png`、`t30-live-en-p1.png`,見新庫報告 §4.4)
