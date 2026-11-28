# 16: M3 驗收彙整

**What to build:** 比照 M1、M2:整理 M3 完成報告(`reports/m3-acceptance.md`),逐項列出 SPEC §15.1 M3 列每個代號(AC-O02～O10、AC-F03～F08、AC-A10、AC-A12;AC-O01 依擁有者 2026-11-28 裁示隨先制簡報移到 M5)與前期轉來的 AC-P06、AC-G11、AC-G01、G06、G07、INV-43、INV-54 延後部分的結果與證據;代號覆蓋檢查加 M3 列(沿用 `tests/test_acceptance_coverage.py` 的 `phase_codes`、`uncovered`);M2 遺留問題標為 M3 的(L2-06～L2-17)給出結論;人工項目(標 M 的代號)附線上證據;整理 M4 的前置清單。規格依據:§15.1。

**Blocked by:** 01～15

**Status:** ready-for-agent

- [ ] M3 列每個代號都有測試或線上證據;代號覆蓋檢查(M3 列)全綠
- [ ] M2 遺留問題中屬 M3 的給出明確結論
- [ ] M3 完成報告,列出遺留問題;沒有時明寫「無」
- [ ] 線上證據:各告警單的開與關、看門狗的執行紀錄、前端燈號與錯誤畫面的截圖、Actions 用量基準
- [ ] SPEC 版本號與 §15.1 同步;M4 的前置清單與依賴已確認
