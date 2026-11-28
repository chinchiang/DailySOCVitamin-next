# 24: 舊封存回放讀入後先經個資清理

**What to build:** M2 第 15 張的說明要求「讀入舊封存時(含第 17 張回放)要先經同一套清理」。主流程的部分已完成(新庫 #136);回放工具 `tools/legacy_replay.py` 沒有改,仍以舊封存的原名(舊庫 `docs/data/archive/` 7670 筆中暗網 4171 筆,`victimName` 全是原名、4024 筆留著 leak site 原文簡介)在記憶體內重判。它不寫封存,報告只輸出 id、`sourceKey` 與判定欄位的前後值,所以目前不會把名稱寫出去;風險在日後有人讓報告多輸出標題或名稱。本票讓回放讀入紀錄後先過 `pii.mask_item`,並確認回放結果不因此改變。規格依據:§10.3、AC-P02、§13.11。來源:M2 第 15 張(新庫 #136 合併風險第 1 點)。

**Blocked by:** 15(封存與歷史的個資自動清理)、17(舊封存回放)

**Status:** ready-for-human

- [ ] `tools/legacy_replay.py` 讀入每筆紀錄後先經 `pii.mask_item`,再補 `sourceTags`、重判;規則不另寫一份
- [ ] 以擁有者本機的舊輸入(新庫 `.scratch/m2-17/legacy-archive/`、`legacy-latest.json`、`legacy-watchlist.json`)重跑,`回放差異筆數` 與 `KPI 差異` 和 `reports/m2-17-legacy-replay.md` 相同;不同時逐筆說明原因並更新報告
- [ ] 測試:輸入含原名與個資樣式的舊格式紀錄時,報告全文找不到原字串
- [ ] 變異驗證:拿掉清理時新測試變紅
