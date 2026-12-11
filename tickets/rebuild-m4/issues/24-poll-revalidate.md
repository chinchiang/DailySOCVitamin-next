# 24: 前端輪詢改用條件式請求,資料沒變不重傳

**What to build:** 前端每 5 分鐘輪詢 `data/latest.json`(F-1),`getJson` 一律 `fetch(url, { cache: 'no-store' })`,每次都重抓整份。資料一天只換兩輪,開著一整天的分頁 288 次裡有 286 次重抓一樣的內容;2026-12-11 實測公開站台,`latest.json` 實際傳輸約 70 KB(gzip;原始 769 KB),約 20 MB/天。
GitHub Pages 回 `cache-control: max-age=600` 與 `etag`,帶 `If-None-Match` 的條件式請求回 `304`、本文 0 位元組。`no-store` 自 M1 第 06 張(#30)就這樣寫,SPEC 沒有任何條文要求它。
擁有者 2026-12-11 裁示:**`getJson` 改用 `cache: 'no-cache'`**(每次仍向伺服器確認,新鮮度與 `no-store` 相同;資料沒變回 `304` 不傳本文,約 0.4～0.5 MB/天),套用到所有經 `getJson` 的請求(`latest`、`run-status`、封存索引與月份);F-1 的語意不變,補一句說明。盤點見未追蹤的 `.scratch/m4-24/inventory.md`。
規格依據:F-1、F-3、AC-F06。

**Blocked by:** 無

**Status:** ready-for-agent

- [ ] 盤點:現況、實測的傳輸量與回應標頭、可行做法與取捨;做法由擁有者裁示
- [ ] `docs/app.js` 的 `getJson` 改用 `cache: 'no-cache'`,所有經 `getJson` 的請求都帶它;前端測試鎖住(輪詢、首次載入、`run-status`、封存索引與月份)
- [ ] SPEC:F-1 補一句說明重抓方式(語意不變)
- [ ] 線上:部署後輪詢資料沒變時回 `304`(以 `curl` 帶 `If-None-Match` 模擬,並確認站台的 `app.js` 已是新版)
- [ ] 變異驗證
