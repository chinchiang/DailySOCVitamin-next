# 08: RSS 第一批:有官方 feed 的八個來源

**What to build:** `cert_jpcert`、`cert_certeu`、`cert_nukib`、`research_unit42`、`research_mandiant`、`news_csn`、`ot_securityweek`、`ot_industrialcyber`。沿用 `collector/news_rss.py`;各自的上限、視窗、可靠度照 §4.2(`ot_industrialcyber`、`news_csn` 為 C);`news_csn` 原站對 runner 回 CAPTCHA,以 FeedBurner 鏡像為主;`research_mandiant` 官方 feed 在 `cloudblog.withgoogle.com`。規格依據:§4.2 T1/T4/T6、AC-S01、AC-S03、AC-S14。

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] 盤點:對照 SPEC §4.2 該來源的列與舊庫 `collector/collect.py` 的對應實作;取得真實回應樣本(存未追蹤的 `.scratch/m4-samples/`),據以建立固定資料
- [ ] 八個來源的規格、上限(`newsSourceCaps`)、無資料天數類別都在 `PARAMS`;`RULES_VERSION`、黃金檔、附錄 E 同步
- [ ] 主網址回 HTML(CAPTCHA)時用備援並註明(AC-S01);feed 含 DOCTYPE/ENTITY 拒絕解析(AC-S03)
- [ ] 行銷、課程、活動、徵才、站名頁濾除,但標題具威脅語意的不誤殺(AC-S14)
- [ ] 線上:合併後的下一輪收集該來源狀態 `ok`、有項目,核對真實資料
- [ ] `JUDGMENT_FILES`:新模組若被回放載入,加進清單或寫明豁免理由;改到清單內的檔案時說明內文附三節與兩行計數
- [ ] 變異驗證
