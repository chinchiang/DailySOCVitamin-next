# Issue #293　Team82 長期零筆稽核與回歸

基準為 `origin/main` 的 `02b6bb9`，正式資料時間為 2026-12-19 08:40:51（臺北）。所有收集實驗都在暫存目錄進行。

## 查證結果

`python3 -B tools/health_history.py research_team82` 查得有健康列的 37 輪均為 HTTP 200、原始與保留均 0 筆。最近 5 輪逾期，基準輪已達 17 天。主查詢限定 `site:claroty.com/team82`，原設計把有效空清單視為成功，只有請求或解析失敗才查關鍵字。即使 S-10 已發出告警，下一輪仍然只查主查詢。

雲端代理兩次拒絕對 Google News 的連線（CONNECT 403），沒有收到上游 HTTP 回應。現有證據可確認收集器漏查備援，無法判定 Google 索引為何回空，也無法保證目前備援有新文章。

## 修正與取捨

- 保留 M4-09 的短期空窗行為。輪初依上次有效進度或首次觀測時間計算整天數，沿用 S-10 鏡像來源門檻，滿 14 天仍不補查，第 15 天起主查詢回空才補查。主查詢失敗仍立即嘗試備援，失敗後的空備援依 M4-23 記為錯誤。
- 逾期後使用備援的狀態由私有診斷檔保存。每輪先查主查詢，主查詢收回有效資料時解除。原始有項目但全部超齡或被過濾時不另查，仍依 S-10 觀察進度。公用格式、門檻與規則集維持原樣。
- 備援為既有的 `"team82" claroty` 查詢，可能回傳第三方報導。沿用 30 天視窗、最多 10 筆、行銷頁過濾與來源鍵可靠度，保留媒體名稱，缺名稱時標示 Google News。健康列記錄備援，供分析師區分。此來源恢復進度僅代表收回符合條件的資料，無法證明 Claroty 已發布新研究。

## 回歸證據

修正前，同一組真實 RSS 樣本在逾期後只收回 0 筆。修正後，以樣本日期 2026-12-01 執行收回 5 筆。第二次測試揭露逾期時主查詢先失敗、隔輪回空會中斷收集，修正後隔輪同樣收回 5 筆。

以正式歷史和私有診斷檔副本為起點，其他來源使用固定測試回應。每組模擬 3 輪，間隔 12 小時，檢查 Team82 健康列及 `data_quality.problems`。

| 主查詢皆空時的備援 | 三輪結果 | Team82 告警 |
|---|---|---|
| 12 月 1 日保存的 RSS | 每輪原始 5 筆，視窗內 1 筆（ET Datacenters），進度時間固定在首輪 | 解除逾期，保留備援說明 |
| 有效空清單 | 每輪保留 0 筆，無進度時間 | 保留逾期 |
| HTML 攔截頁 | 每輪 error，無進度時間 | 保留逾期並指出收集失敗 |

另驗證同一篇連續 15 天仍會逾期，主查詢恢復即停止持續備援，其他鏡像來源照舊。變異驗證首輪 13/14，補上相鄰來源的狀態與備註斷言後整批重跑 14/14。

全庫 2,780 項通過（115.258 秒）。補強斷言後重跑來源與管線相關測試 388 項通過。獨立執行前端 289 項全數通過。黃金檔紀律通過，規則與歷史封存回放差異均為 0，KPI 差異 0。各測試範圍有重疊，筆數不加總。

## 重現指令

```sh
PYTHONPATH=tests python3 -B -m unittest -v test_team82 test_rss_batch2 test_news_rss test_source_progress test_source_contract test_pipeline test_data_quality
python3 -B -m unittest discover -s tests -v
node --test tests/frontend/*.test.js
python3 -B -m collector.rule_discipline golden --base-ref 02b6bb9
python3 -B -m collector.replay --base-ref 02b6bb9
python3 -B -m collector.replay --base-ref 02b6bb9 --archive docs/data/archive
```

## 上線驗收界線

本次未推送、合併、觸發排程或關閉 Issue。部署後需另查連續三輪健康列、實際發布者與資料品質告警。若兩條查詢都無資料，須保留逾期提示並另評估來源涵蓋率。
