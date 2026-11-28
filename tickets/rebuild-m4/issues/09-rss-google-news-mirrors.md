# 09: RSS 第二批:靠 Google News 鏡像的七個來源

**What to build:** `cert_enisa`、`news_reuters`、`research_dragos`、`research_nozomi`、`research_team82`、`research_sansics`、`ot_darkreading`。官方沒有可用的 feed,只能經 Google News 鏡像(`site:` 查詢)。鏡像的網址會轉址、內容是聚合頁、偶爾回同意頁;`cert_enisa` 要濾 FAQ 與條款等靜態頁;`research_team82` 有兩種查詢。規格依據:§4.2 T1/T4/T6、AC-S14。

**Blocked by:** 08

**Status:** ready-for-agent

- [ ] 盤點:對照 SPEC §4.2 該來源的列與舊庫 `collector/collect.py` 的對應實作;取得真實回應樣本(存未追蹤的 `.scratch/m4-samples/`),據以建立固定資料
- [ ] 鏡像網址還原成原始網址(或決定不還原,並寫明去重如何不受影響)
- [ ] 站名頁、靜態頁、行銷與活動濾除(AC-S14);同意頁或 HTML 回應視為該網址失敗(AC-S01、AC-S02)
- [ ] 七個來源的規格與上限、無資料天數類別(`mirror_research`)在 `PARAMS`
- [ ] 線上:合併後的下一輪收集該來源狀態 `ok`、有項目,核對真實資料
- [ ] 鏡像不穩定的觀察:上線後一週內各來源的失敗輪數寫進 M4 報告
- [ ] `JUDGMENT_FILES`:新模組若被回放載入,加進清單或寫明豁免理由;改到清單內的檔案時說明內文附三節與兩行計數
- [ ] 變異驗證
