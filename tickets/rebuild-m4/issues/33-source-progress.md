# 33：監控成功回應中的資料異常及長期零筆

**What to build:** 依 SPEC S-4、S-10、S-11 及 §11，區分成功回應、有效內容更新與資料逾期。沿用各來源門檻及既有資料品質告警。

**Blocked by:** 無

**Status:** done

- [x] 合法空回應與過濾後零筆採既有門檻。無可識別項目的非空 feed 切換備援，EPSS 僅接受本批有效資料（test_source_progress、test_epss）。
- [x] 內容重播、重新排序、每日彙總 id、推定日期不會刷新時鐘。跨輪指紋只進私有診斷（test_source_progress、test_pipeline）。
- [x] 逾期排除於正常計數，非關鍵來源也能觸發告警。異常持續時不重複開單，恢復後解除（test_source_progress、test_alert_issue）。
- [x] 更新雙語總覽、來源頁、OT 連結和歷史統計（tests/frontend/tabs.test.js、test_health_history）。
- [x] 全庫 2,759 項、前端 288 項、120 組邊界與恢復驗證通過。詳見[回歸紀錄](../../../reports/m4-33-regression.md)。
