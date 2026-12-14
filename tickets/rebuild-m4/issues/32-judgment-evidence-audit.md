# 32：情資判定理由與實際證據一致性全面稽核

**What to build:** 依 SPEC §6.4～6.7、§7.2、F-7b 及附錄 F，核對優先序、可信度、SOP 及封存重判後的顯示。

**Blocked by:** 無

**Status:** done

- [x] 15 列優先序規則的 14 種代號均有雙語依據，等級與代號不合時不補猜測（tests/frontend/tabs.test.js）。
- [x] 來源與主張理由分開，F6 及人工覆核保留證據限制（test_admiralty）。同分換佐證後更新理由，重判第二次穩定（test_rejudge.RecordTest）。
- [x] 共用 SOP 說明與實際條件一致，處置代號、Owner 與 SLA 不變（test_sop_assessment、tests/frontend/tabs.test.js）。
- [x] 最新與封存逐欄比對、回歸、變異及雙語桌機與手機檢查通過，詳見[回歸紀錄](../../../reports/m4-32-regression.md)。

本票完成本機稽核與修正。正式資料刷新與線上驗收另行追蹤。
