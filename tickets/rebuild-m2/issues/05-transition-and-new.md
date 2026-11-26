# 05: 升降級與 `NEW`

**What to build:** 每個項目帶 `transition`、`transitionStatus` 與 `isNew`,卡片顯示升級、降級與 `NEW`,總覽的 `NEW` 磚有數字。比較基準先看上一輪、上一輪沒有再看封存;優先序與信心以元組比較;封存和上一輪都沒有的才算 `NEW`,所以來源失敗一輪後回來、暗網上限截掉後回來都不會整批變 `NEW`。`newCounts` 只計顯示清單。規格依據:§6.9、§5.2、§5.3、F-7、INV-25、AC-T01～T06。

**Blocked by:** 03(月封存)

**Status:** done

- [x] AC-T01 P2→P1 為 `ESCALATED`;AC-T02 優先序相同、信心 credible→confirmed 為 `ESCALATED`;降級對稱(測試)(新庫 #105(`f91bb53`):附錄 E `transition` 節進規則表與黃金檔(`RULES_VERSION` 2026-11-19a);`tests/test_rules_golden.py` `TransitionSectionTest` 6 個 cases 逐例經 `transition.status`;`tests/test_transition.py` `ApplyTest` AC-T01、優先序先於信心;`collector/transition.py` 變異 21 殺 0 存活)
- [x] AC-T03 兩者都相同為 `ONGOING`,`changedAt` 沿用先前值(新庫 #105:`ApplyTest` AC-T03 沿用 `changedAt`、基準缺值或型別錯誤時以本輪立基;變化時即使基準有 `changedAt` 也用本輪)
- [x] AC-T04 不在上一輪但在封存:與封存比較,不判 `NEW`(INV-25)(新庫 #105:`ApplyTest` 上一輪沒有就比合併前封存的最後判定、上一輪優先;`archive.last_judgements` 同 id 多月份取最早月份(與 `merge` 共用 `_home_months`,`LastJudgementsTest`))
- [x] AC-T05 KEV 失敗一輪後回來、AC-T06 暗網上限截掉後回來:都不整批判 `NEW`(整輪測試)(新庫 #105:`tests/test_pipeline.py` `TransitionRoundTest` AC-T05(KEV 失敗一輪後回來為 ONGOING、優先序沿用、`newCounts` 全 0)、AC-T06(暗網上限截掉的 5 筆回來不是 NEW)、封存月份讀不了時仍以上一輪為基準;正式環境:#108 的 135 筆中 ONGOING 100、ESCALATED 28、NEW 7,沒有整批 NEW;28 筆 ESCALATED 都是 Ransomware.live 宣稱經 RansomLook 交叉比對(佐證 1→2、D4→D3、unverified→credible),屬規則內升級)
- [x] `newCounts{P0,P1,total}` 只計顯示清單;總覽 `NEW` 磚顯示 `total`(新庫 #105:`BuildLatestCountsTest` 只計顯示清單、只認 `isNew is True`;提交資料契約檢查 `newCounts` 與 `isNew` 一致;總覽 `NEW` 磚讀 `newCounts.total`(既有);正式環境:#108 `newCounts` `{P0:0,P1:0,total:7}`,與 7 筆 `isNew` 一致)
- [x] 卡片顯示升降級與 `NEW` 標示(F-7),中英字串齊全,整頁安全測試涵蓋(新庫 #105:卡片「▲ 升級 P2→P1」「▼ 降級 已證實→可能」與 `NEW 新增` 徽章(決議 T3);`tests/frontend/tabs.test.js` 前後值、異常資料、英文版;`app.test.js` 整頁安全涵蓋三個欄位;前端變異 13 殺 0 存活)
