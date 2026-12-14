# 34：KPI、情資卡片與歷史統計交叉驗證

**What to build:** 依 SPEC §5.3、§5.7、§6.8、§7.1、INV-24，分別驗證本輪顯示清單、完整清單及歷史併件結果。

**Blocked by:** 無

**Status:** done

- [x] 整批排除已合併 id，固定同日宣稱順序，公司與類別依集合比對（StatisticsOrderTest）。
- [x] 核對卡片與事件、逐日走勢、摘要及來源統計，失配時零寫入（StatisticsCheckTest、KpiRoundTest、UniqueIdRoundTest）。
- [x] 資料 PR 核對三份輸出，總覽提供雙語計數說明（CommittedDataTest、tabs.test.js）。
- [x] 逐輪核對 55 筆歷史，完成全庫、變異、封存回放及畫面測試，見[回歸紀錄](../../../reports/m4-34-regression.md)。
