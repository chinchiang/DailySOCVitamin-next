# 19: `tools/health_history.py`:逐輪列出來源的健康列

**What to build:** 第 16 張盤點時臨時寫了 `.scratch/m4-16/scan.py`,逐一讀資料提交裡的 `docs/data/latest.json`(途中兩次猜錯鍵名)。同樣的需求還會出現在第 16 張第 4 項(線上連續四輪)、第 09 張(一週失敗輪數)、第 04 張(Patch Tuesday 之後)與第 15 張(7 天 14 輪的觀察)。做成可重跑的唯讀工具,並在 AGENTS.md「找東西」加指標。擁有者 2026-12-03 指示開票(第 16 張回顧)。

**Blocked by:** 無(建議在第 16 張第 4 項的四輪觀察之前做完)

**Status:** ready-for-agent

- [ ] 用法:`python3 -B tools/health_history.py <來源鍵>… [--since 日期] [--until 日期]`;只讀 git 歷史,不動工作樹、不連網
- [ ] 每輪一列:提交、`generatedAt`(臺北時間)、`status`、`http`、`ms`、`items`、`degraded`、`error`;另附「狀態不是 ok 的輪數/總輪數」的彙總
- [ ] 鍵名與欄位從 `collector/source_contract.py` 的 `Health.to_dict` 取得(單一來源),不另寫一份
- [ ] 讀不懂的提交(舊格式、JSON 損毀)標明並跳過,不讓整份失敗;來源鍵在某輪不存在時標「無此列」
- [ ] 若第 17 張已合併:`--fingerprints` 一併列出同一輪 `state/source-diagnostics.json` 裡該來源的指紋
- [ ] 測試:以暫存儲存庫建三個資料提交(正常、失敗、無此列)驗證輸出與彙總
- [ ] AGENTS.md「找東西」加一行:寫線上證據(連續幾輪、失敗輪數)前先跑它
- [ ] 變異驗證
