# 27: 雙聚合器佐證的跨輪沿用改吃上一輪與封存,被擠出顯示清單的卡不再掉回單源

**What to build:** SPEC §7.3 第 3 點寫「宣稱日期早於某聚合器本輪清單涵蓋期時,其缺席視為未知:佐證數沿用**上一輪與封存**的歷史最大值、來源合併,不會因清單輪替掉回 D4」(AC-S13)。程式卻只吃上一輪:`collector/pipeline.py` 的 `darkweb_cross.prior_corroboration(previous.items)`。

上一輪的 `latest.json` 只存顯示清單(暗網上限 `darkwebDisplayLimit` = 60)。卡被擠出顯示清單的那幾輪,佐證 2 只寫進封存;回到顯示清單時查不到,就掉回 1。結果是資訊可信度 3 → 4、`credible` → `unverified`,`latest.json` 與封存的佐證數也不一致。

舊系統(舊庫 `collector/collect.py:4187`)吃的是「上一輪 + 近 21 天封存」;重製時漏帶,沒有相關決議。

線上(2026-12-12 查):
- 最新一輪 `5d27d38` 有 5 張暗網卡在 `latest.json` 是佐證 1、封存同 id 是 2。
- 近 31 輪共 13 卡次(上限值:本輪涵蓋期沒落地,「缺席屬未知」無法逐筆確認)。

擁有者 2026-12-12 裁示(Q1):
- **改程式**:沿用來源改為 `[*previous.items, *archived.values()]`。`archived` 是 `archive.last_judgements(stored)`,已做 id 遷移,在交叉比對之前就已算好。
- 封存範圍用讀回的全部 120 天:不新增 `PARAMS` 鍵,`RULES_VERSION` 不動。
- SPEC §7.3 原文不改。

盤點與決議見未追蹤的 `.scratch/q1/inventory.md`、`decisions.md`(源自文件盤點 S4,`.scratch/docs-audit/`)。規格依據:§7.3 第 3 點、§7.2(封存佐證取歷史最大值)、§6.4.1(資訊可信度第 7、8 列)、AC-S13。

**Blocked by:** 無

**Status:** ready-for-agent

- [x] 盤點:規格與程式的差異、舊系統做法、線上影響、兩種做法;做法由擁有者裁示(`.scratch/q1/inventory.md`:`pipeline.py:391` 只吃 `previous.items`、它是上限 60 的顯示清單、舊庫 `collect.py:4187` 吃上一輪 + 近 21 天封存、`5d27d38` 有 5 張卡 `latest.json` 佐證 1 而封存 2、近 31 輪 13 卡次;擁有者 2026-12-12 裁示 A、封存用讀回的全部 120 天)
- [ ] 跨輪沿用改吃上一輪與封存(`collector/pipeline.py` 交叉比對那一行;`darkweb_cross.prior_corroboration` 與 `collector/ids.py` 檔頭的說明同步改成「上一輪與封存」)
- [ ] 測試(先紅後綠;`tests/test_darkweb_cross.py`、`tests/test_pipeline.py`):
  - 上一輪沒有、封存有 2,另一方缺席屬未知 → 2。
  - 封存有 2,但另一方本輪清單仍涵蓋該宣稱、卻沒列它 → 仍是 1。
  - 上一輪 1、封存 2 → 取最大 2。
  - 整輪:暗網卡超過上限、被擠出顯示清單的一輪之後,下一輪仍是 2。
  - 既有的 `ListRotationTest`、`test_dual_aggregator_corroboration_carries_into_the_next_round` 不變。
- [ ] 判定層:PR 說明內文附三節與 `回放差異筆數`、`KPI 差異` 兩行(`darkweb_cross.py` 在 `JUDGMENT_FILES`;數值以本機 `rule_discipline body` 為準)
- [ ] 變異驗證(`tools/mutrun.py collector/pipeline.py tests.test_darkweb_cross,tests.test_pipeline <規格.json>`;`darkweb_cross.py` 有改到邏輯時另跑一次)
- [ ] 線上:合併後第一輪,`latest.json` 裡暗網卡佐證 1、而封存同 id 為 2 的筆數,比合併前(`5d27d38` 為 5)少;剩下的逐筆說明(例如另一方本輪清單仍涵蓋該宣稱)
