# 35：情資漏報與誤報稽核

**What to build:** 對照 SPEC §4.2、§6.2～6.8 與 INV-12，從新聞初篩追蹤至優先序及 KPI，在本機獨立分支驗證。

**Blocked by:** 無

**Status:** 本機驗收，未部署

- [x] 檢查中英標題、HTML 摘要、臺灣監控公司、海外據點與 OT 詞彙（IntelQualityTest）。
- [x] 區分宣稱、否認、未證實、預防及受害者證實，驗證 P0～P3、KEV、EPSS、CVSS 與雙來源（test_intel_quality、test_priority、test_darkweb_cross）。
- [x] 以名單反例修復封存發現的技嘉誤報，逐筆比較 3,221 筆重判結果及 KPI（[回歸紀錄](../../../reports/m4-35-regression.md)）。

本票限離線稽核。Team82 上游原始零筆由既有資料品質議題 #293 追蹤。
