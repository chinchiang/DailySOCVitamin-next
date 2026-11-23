# M2 驗收彙整與完成報告

| 項目 | 內容 |
|---|---|
| 對應票 | 舊庫 `.scratch/rebuild-m2/issues/18-m2-acceptance.md` |
| 規格依據 | `SPEC.md` 0.8.0:§15.1 M2 列的完成標準 |
| 取證時間 | 2026-11-23 20:31–20:45(臺北時間,UTC+8) |
| 取證時的 `main` | `26ce204`(排程收集 2026-11-23 19:28 CST) |
| 儲存庫 | `chinchiang/DailySOCVitamin-next`(私有) |
| 公開站台 | `https://chinchiang.github.io/DailySOCVitamin-next/` |

本報告放在 `reports/`,不在 `docs/`,不會進入部署包。會隨時間變動的狀態(線上資料、排程紀錄)請用附錄 B 的指令重查。
取證是在雲端執行環境做的:讀得到儲存庫內容與公開站台,**讀不到** GitHub Actions 的執行紀錄與儲存庫設定(沒有 `gh`),
所以本報告的線上證據以「`main` 上的資料提交」與「公開站台實際內容」為準,不引用執行編號。

## 1. 結論

**M2 的完成標準達成。** §15.1 M2 列的 41 個不變式與驗收項:

| 結果 | 項數 | 說明 |
|---|---|---|
| 通過 | 39 | 測試裡明寫代號(附錄 A) |
| 通過(有限制) | 1 | AC-W02:回放的 KPI 差異為 0,但窗口內三個群組鍵新舊都是 0,群組命中後的計數沒有在回放驗到(L2-02) |
| 延後 | 1 | INV-31:先制簡報的每日歸檔,實體屬 M5 |
| 未達成 | 0 | — |

M1 延後到 M2 的 8 個代號(INV-04、INV-12、AC-R03、R04、R10、R13、R24、AC-P02)的 M2 部分全部補上(附錄 A.7)。
票的五個驗收框(§2)全部達成。遺留問題 17 項(§7),非「無」。

## 2. 票的驗收清單

| # | 驗收項 | 結果 | 證據 |
|---|---|---|---|
| 1 | 每一項不變式與驗收項都有對應的測試或線上證據;代號覆蓋檢查換成 M2 列、全綠 | 通過 | 附錄 A;`tests/test_acceptance_coverage.py` 的 `M2ScopeTest`、`M2CoverageTest`(#138);全套測試 §4.1 |
| 2 | M1 遺留問題中屬 M2 的(L1-01、L1-02 的延後部分、L1-03)給出明確結論 | 通過 | §6 |
| 3 | M2 完成報告,列出遺留問題 | 通過 | 本文件;§7 共 17 項 |
| 4 | 線上證據:站台顯示 KPI、走勢、升降級、群組分頁與封存分頁,截圖留證 | 通過 | §4.3;`reports/evidence/m2/`(6 張截圖與 `platform-state.md`) |
| 5 | M3 的前置清單與依賴已確認 | 通過 | §8 |

## 3. 範圍

- **代號範圍**(§15.1 M2 列):AC-T01～T06、AC-K01～K09、AC-W01～W03、AC-V01～V06、AC-D01～D03、AC-C02;INV-20～32。共 41 項。
- **其中三項其實在 M1 就完成**:INV-20、INV-21、INV-23 屬來源契約外殼(M1 第 03 張),當時有測試但沒標代號;#138 補標。SPEC 0.8.0 在 §15.1 M2 列加註。
- **M2 的票**:第 01～17、19、20、22 張(共 20 張)與本票。第 19、20、22 張是 M2 期間新開的:
  公開守門 G1 只收半形數字(#128)、說明內文檢查核對 KPI 差異(#127)、暗網項目網址改白名單(#137)。
- **不在驗收範圍、列為遺留**:第 21 張(封存分頁的搜尋)、第 23 張(判定層檔案清單補齊)、第 24 張(舊封存回放先經個資清理)。

| 票 | 內容 | 新庫 PR |
|---|---|---|
| 01 | 主流程前置重構 | #99 |
| 02 | 寫檔出口支援封存與歷史 | #100 |
| 03 | 月封存 | #101 |
| 04 | 歷史檔與來源新鮮度遷移 | #104 |
| 05 | 升降級與 `NEW` | #105 |
| 06 | 封存重判與監控名單廠商漏洞的延續 | #109、#111 |
| 07 | KPI 事件分類與計數 | #106、#107 |
| 08 | KPI 走勢 | #112 |
| 09 | 可設定的監控名單與 KPI 群組 | #115 |
| 10 | 群組分頁 | #118 |
| 11 | KEV 勒索旗標翻轉 | #120 |
| 12 | 跨來源去重 | #122 |
| 13 | 宣稱 id 正規化與遷移 | #129 |
| 14 | 封存分頁 | #132 |
| 15 | 封存與歷史的個資自動清理 | #136 |
| 16 | 回放工具完整版 | #113 |
| 17 | 舊封存回放 | #126 |
| 19 | 公開守門 G1 只收半形數字 | #128 |
| 20 | 說明內文檢查也核對 KPI 差異 | #127 |
| 22 | 暗網項目網址改白名單 | #137 |
| 18 | M2 驗收彙整(本票) | #138 與本 PR |

PR 編號取自新庫 `main` 的提交訊息(`git log` 中標「M2 第 NN 張」者)。

## 4. 證據摘要

### 4.1 全套測試(取證時)

```
python3 -B -m unittest discover -s tests
→ Ran 1776 tests ... OK
python3 -B -m collector.rule_discipline golden --base-ref origin/main
→ 黃金檔版本紀律檢查通過
python3 -B -m collector.public_gate
→ 公開守門:通過
```

- 測試數含本 PR 新增的 2 個(`SpecAppendixETest`)。M1 驗收時為 1394 個(M1 報告 §4.1)。
- `tests/test_acceptance_coverage.py`:M1 列 138 個、M2 列 41 個代號都展開並逐一檢查;豁免表 M1 5 項、M2 1 項(INV-31)。
- 變異驗證:M2 各票在各自的 PR 說明內文記錄;本票的覆蓋檢查 10 個全殺(#138)。

### 4.2 線上與平台(`evidence/m2/platform-state.md`)

取證對象是 M2 最後兩張程式票(第 15、22 張)合併後的**第一輪**排程收集:

| 項目 | 結果 |
|---|---|
| `main` 的資料提交 | `26ce204`「排程收集 2026-11-23 19:28 CST」 |
| 公開站台 `data/latest.json` 的 `generatedAt` | `2026-11-23T19:28:24+08:00`,與 `main` 相同(已部署) |
| `rulesVersion` | `2026-11-20a`,等於程式常數與黃金檔 |
| 項目 | 137 筆:P0 0、P1 68、P2 5、P3 64 |
| 升降級 | `NEW` 52、`ONGOING` 84、`ESCALATED` 1、`DE-ESCALATED` 0 |
| KPI(近 30 天) | `ransomLeak` 0、`unverified` 1、`big5` 0、`semi` 0、`ems` 0 |
| 來源 | 14 個:正常 11、未設定 3(ThreatFox/OTX/GreyNoise,屬 M4)、失敗 0 |
| `run-status.json` | `criticalErrors`、`criticalStale`、`warnings` 皆為空 |
| 暗網項目的網址(第 22 張) | 60 筆,`url` 只有 `https://www.ransomware.live`(45)與 `https://www.ransomlook.io/recent`(15);白名單外 0 筆 |
| 月封存 | 2026-09(14)、2026-10(36)、2026-11(542) |

- 這一輪是公開守門檢查 6(G6)與封存個資清理上線後的第一輪:收集、提交、部署都照常完成,沒有被新檢查擋下,也沒有 `privacy:` 警示。
- 沒有讀到的:排程執行的編號與耗時、`heartbeat` 是否送出、規則集現況(需要 `gh`)。

### 4.3 線上截圖(`evidence/m2/`)

2026-11-23 20:42(臺北)以無頭瀏覽器開公開站台截取,視窗 1280×1150:

| 檔案 | 畫面 | 對應 |
|---|---|---|
| `01-overview-kpi-trend-zh.png` | 總覽:營運概況、近 30 天事件的五個 KPI 磚與走勢線、「本輪新增 52」 | KPI、走勢(AC-K、AC-W01) |
| `02-p1-zh.png` | P0/P1 分頁 | — |
| `03-darkweb-escalated-and-new-zh.png` | 暗網(全部):多張 `NEW 新增` 卡,以及一張「▲ 升級 未核實→可能」 | 升降級與 `NEW`(AC-T02、INV-25) |
| `04-sector-groups-zh.png` | 監控群組分頁:電子五哥、半導體,各自的 KPI 磚、監控範圍與相關情資 | 群組分頁(AC-W) |
| `05-archive-zh.png` | 封存分頁:三個月份與筆數、優先序與信心篩選、「顯示 50 筆,共 542 筆」 | 封存分頁(第 14 張) |
| `06-overview-en.png` | 英文版總覽 | 雙語 |

- 這一輪沒有 `DE-ESCALATED` 的項目,所以沒有降級標記的截圖;降級由 `tests/test_transition.py` 與黃金檔探針涵蓋。
- 本輪 P0 為 0,P0/P1 分頁沒有 P0 卡。
- 截圖由自動化工具產生,**請擁有者審閱時目視確認**畫面如實(M1 的人工簽核段比照辦理,見 §5)。

## 5. 人工項目

M2 列的 41 個代號都是自動化測試(附錄 A),沒有 M1 那種必須人工操作的項目(列印、手機)。
需要擁有者確認的只有一項:§4.3 的截圖是否如實反映站台。簽核方式:在本 PR 審閱時確認。

## 6. M1 遺留問題屬 M2 者的結論

| 編號 | M1 時的問題 | M2 結論 | 證據 |
|---|---|---|---|
| L1-01 | §15.3 的 M1 前提「以現行系統 2026-05～10 封存回放,差異只限 §13.11」沒有做 | **核心來源部分已完成;最終一致性延後到 M4** | `reports/m2-17-legacy-replay.md`(#126):5694 筆中不同的 264 筆 = 預期差異 (a) 258 筆(ThreatFox/OTX,待 M4)+ (b) 1 筆 + 5 筆逐筆說明(舊封存自身前後不一致);屬 M3/M4 來源的差異 0 筆;AC-W02 的 KPI 差異 0 |
| L1-02 | 14 個代號的延後部分;其中 KPI、歷史、封存屬 M2 的 7 個 | **M2 部分全部補上** | 附錄 A.7:INV-04、INV-12、AC-R03、R04、R10、R13、R24 都有 M2 的測試(`tests/test_events.py`、`tests/test_pipeline.py` `KpiRoundTest` 等)。屬 M3 的 7 個(INV-43、INV-54、AC-G01、G06、G07、AC-A10、A12)仍延後 |
| L1-03 | AC-P02、AC-P06、AC-G11 延後 | **AC-P02 已完成**;AC-P06、AC-G11 仍延後到 M3 | 第 15 張(#136):`tests/test_pipeline.py` `PiiCleanupRoundTest`(6 個)、`UncleanMonthsTest`、`ScrubEventsTest`;覆蓋表的 AC-P02 豁免已移除 |
| §9.2 | INV-20、21、23、24、30 的現況要先盤點 | 已盤點 | INV-24、INV-30 原本就有標代號的測試;INV-20、21、23 的測試在 M1 就有,#138 補標代號 |

## 7. 遺留問題

沒有「無」。共 17 項。L2-01～L2-06 是 M2 自己留下的;L2-07～L2-17 是 2026-11-23 全庫審視找到、尚未處理的。

| 編號 | 嚴重度 | 問題 | 建議處理 | 誰 |
|---|---|---|---|---|
| L2-01 | 中 | §13.11 預期差異 (a) 的 258 筆(ThreatFox/OTX 彙總卡)沒有驗:核心來源不含這兩個來源 | M4 接上後依 §13.11 再回放 | M4 |
| L2-02 | 低 | AC-W02 的限制:回放窗口內三個群組鍵新舊都是 0,只驗到「都沒有命中」,群組命中後的計數沒有在回放驗到 | 群組計數由 `tests/test_events.py` 的單元測試涵蓋;日後有命中群組的真實月份時再回放一次 | M4 或之後 |
| L2-03 | 低 | 第 21 張(封存分頁的搜尋,§9.1)未做;是否算 M2 的範圍未決 | 擁有者決定排在 M3 之前或之後 | 擁有者 |
| L2-04 | 中 | 第 23 張:`JUDGMENT_FILES` 漏列 `pii.py`、`darkweb_cross.py`、`rejudge.py`、`id_migration.py` 等會改變判定結果的模組,改它們的 PR 不必附回放差異(第 15、22 張都是這樣過的) | 做第 23 張 | 我(下次) |
| L2-05 | 低 | 第 24 張:舊封存回放工具仍以原名在記憶體內重判;它不寫封存、報告不含名稱,現況沒有外洩 | 做第 24 張,或改為只在檔頭加警語;驗證需要擁有者本機的舊輸入 | 擁有者決定 |
| L2-06 | 資訊 | 「檢查 1–4」的註解在 `publisher/__init__.py` 與 `.github/workflows/deploy-pages.yml` 沒有同步成「1–4、6」(改它們會觸發部署) | 下次因別的原因動到這兩個檔時順手改 | 我(下次) |
| L2-07 | 高 | 收集停擺時沒有告警:來源失敗時結束碼仍是 0;資料 PR 卡住只讓 job 變紅。唯一的外部訊號是 healthchecks(已啟用),且它綁在「部署成功」而不是「收集成功」 | M3 的 `collector-failure` 告警排最前;存活回報的掛鉤點一併檢討 | M3 |
| L2-08 | 高 | 抓取的時間預算沒有傳進底層:只有 `twcert.py` 傳 `ctx.budget.timeout()`,其他來源用預設 30 秒乘上重試,單一來源可耗掉數分鐘並拖垮排在後面的關鍵來源 | `source_contract` 的抓取包裝統一帶入剩餘預算,並加總時長上限 | M3 |
| L2-09 | 中 | 讀檔例外不完整:`pipeline.read_previous`、`history.read_history`、`kev_flags.read` 只攔 `FileNotFoundError`,檔案含非 UTF-8 位元組時整輪崩潰而不是照設計降級 | 補攔 `UnicodeDecodeError`、`OSError`,各加測試 | M3 前 |
| L2-10 | 中 | 門檻與天數散落在 `rules_table.PARAMS` 之外(`cisa_kev.KEV_WINDOW_DAYS`、`claims.RANSOM_WINDOW_DAYS`、`news_rss.NEWS_WINDOW_DAYS`、`twcert.WINDOW_DAYS` 等),黃金檔的 `params` 保護不到 | 逐一判定哪些該進 `PARAMS`;與第 23 張一起做 | 我(下次) |
| L2-11 | 中 | 提交 job 先 `rm -rf docs/data/archive` 再下載產物,沒有下限保護:收集端若少產出封存,整個封存會被刪掉並自動合併 | 契約測試加「月份數不得少於上一輪減去到期數」 | M3 |
| L2-12 | 中 | 同一宣稱在 Ransomware.live 最新清單出現兩次時產生兩筆同 id 的項目;兩筆網址不同時去重不會合併,資料 PR 的驗證會失敗而卡住收集 | 收集時以 id 去重 | M3 前 |
| L2-13 | 中 | 失敗的資料 PR 與分支沒有清理機制(`tools/commit_data.sh`) | M3 告警一併處理 | M3 |
| L2-14 | 中 | 前端沒有新鮮度燈號、自動重抓與 `run-status` 顯示:站台多日沒更新時沒有醒目警示 | 屬 M3 範圍(AC-F03～F08) | M3 |
| L2-15 | 中 | 新舊兩庫同時排程收集,SPEC 沒有舊庫退場與切換計畫(排程何時停、站台如何轉址、healthchecks 如何移交) | 在 SPEC 補一節;最晚 M4 上線前 | 擁有者與我 |
| L2-16 | 低 | 新庫 `.gitignore` 沒有忽略 `.scratch/`、`.env*`;AGENTS.md 把 `.scratch/` 稱為「未追蹤」 | 一行小修 | 擁有者決定 |
| L2-17 | 低 | 部署流程沒有照 §7.4 重驗前端,workflow 也沒有固定 Node 版本(SPEC 寫 Node 22);去重對帶 `?utm_source=` 的網址會漏合併;前端沒有 CSP | 列入 M3 的盤點 | M3 |

## 8. 進入 M3 的建議

M3 的範圍(§15.1):看門狗與告警(含 `repo-visibility`、`ruleset-drift`、`confirmation-review`);來源帳自動欄位的計算與同時寫入;
外部存活回報的通知驗證;`run-status` 與前端新鮮度、降級顯示;Actions 用量實測。
完成標準:AC-O(含 AC-O09)、AC-F03～F08、AC-A10、AC-A12。另有從前期轉來的 AC-P06、AC-G11、INV-43、INV-54、AC-G01、G06、G07 的延後部分。

### 8.1 前置清單

| 前置 | 現況 |
|---|---|
| `run-status.json` 每輪寫出、最後寫、`generatedAt` 與同輪一致(INV-30) | 已具備 |
| 歷史檔的輪次摘要(`runs`,最多 180 輪)與來源新鮮度 | 已具備(M2 第 04 張) |
| healthchecks 的 check 與 `HEALTHCHECK_PING_URL` | 已具備並啟用(擁有者 2026-11-23 確認);「停止回報後確實通知」未驗證 |
| 規則集定義檔(供漂移檢查比對) | 已具備(`.github/rulesets/main-require-pr-and-ci.json`) |
| 來源帳拆檔與讀取端 | 已具備(M1 第 09 張);`state/source-ledger-auto.json` 目前是空的 |
| 舊庫的告警實作(`collector/alert_state.py`、`ruleset-drift.yml`、`collect-failure-alert.yml` 等) | 在舊庫,尚未帶過來;附錄 D 註明「既有流程大致沿用」 |
| Actions 用量的基準 | 沒有量測過(M1 L1-14);新舊兩庫並行 |
| M3 的票 | 還沒開 |

### 8.2 建議順序

1. **收集失敗告警與看門狗**(L2-07、L2-13):現在停擺只能靠人發現,風險最高。先帶舊庫的 `alert_state.py` 與告警工作流程過來。
2. **抓取時間預算**(L2-08)與**封存下限保護**(L2-11):兩者都會造成整輪降級或資料遺失,且改動小。
3. **前端新鮮度與降級顯示**(AC-F03～F08、L2-14)。
4. **看門狗的其餘項目**:`repo-visibility`(AC-P06)、`ruleset-drift`(AC-G11)、`confirmation-review`。
5. **來源帳自動欄位**(AC-A10、AC-A12)。
6. **healthchecks 通知驗證**(M0 第 07 張第 7 項)與 **Actions 用量實測**。

### 8.3 開工前要擁有者決定的事

- 第 21、23、24 張要排在 M3 之前、之間還是之後。
- 告警的管道:沿用舊庫的「開 issue」做法,或另接通知。
- 舊庫的退場時程(L2-15):影響 Actions 用量與 healthchecks 的移交。
- 是否要在這個階段把 `.scratch/` 加進 `.gitignore`(L2-16)。

## 附錄 A:逐項結果

「證據」欄是測試檔裡明寫該代號的位置(`檔名:類別.測試`;「檔頭」表示寫在模組說明);由 `tests/test_acceptance_coverage.py` 的
`codes_mentioned` 逐行掃出,再人工核對。代號出現在測試裡不代表測試內容必然完整驗證了它,這仍靠審查。

### A.1 不變式 INV-20～32

| 代號 | 內容(節錄) | 結果 | 證據 |
|---|---|---|---|
| INV-20 | 任一來源失敗不得中止整輪；單一來源的 `error` 不得造成其他來源結果遺失 | 通過 | `test_source_contract.py(檔頭)`;`test_source_contract.py:FailureIsolationTest` |
| INV-21 | 不得以綠燈掩蓋靜默漏收：HTML 取代 feed、結構不符、日期全不可解析，皆視為該網址失敗 | 通過 | `test_source_contract.py(檔頭)`;`test_source_contract.py:FallbackTest`;`test_source_contract.py:ParseableDatesTest` |
| INV-22 | 「正常＋0 筆」只代表視窗內確實沒有新項目；長期只回舊文或無關項目者必須標「已 N 天無新資料」 | 通過 | `test_history.py(檔頭)`;實質測試:`test_source_contract.py:StaleTest`(標 AC-S05)、`test_pipeline.py:AcrossRoundsTest.test_freshness_is_remembered_so_a_quiet_kev_becomes_critical_stale` |
| INV-23 | 先過濾、後截斷；`raw` 為截斷前筆數 | 通過 | `test_source_contract.py(檔頭)`;`test_source_contract.py:FinalizeTest` |
| INV-24 | 暗網顯示上限只作用於 `latest.json` 的顯示清單；封存、歷史、先制簡報用完整清單 | 通過 | `test_archive.py(檔頭)`;`test_pipeline.py:RankItemsTest`;`test_pipeline.py:BuildLatestCountsTest.test_counts_follow_the_shown_list_not_the_full_one` 等 7 處 |
| INV-25 | `NEW` 只標封存與上一輪都未出現過的項目；來源失敗一輪或顯示上限截掉後回來者不得整批判 `NEW` | 通過 | `test_pipeline.py:TransitionRoundTest`;`test_pipeline.py:TransitionRoundTest.test_kev_items_back_after_a_failed_round_are_compared_with_the_archive_not_flagged_new`;`test_pipeline.py:TransitionRoundTest.test_with_the_archive_month_unreadable_last_round_is_still_the_baseline` 等 8 處 |
| INV-26 | 同一宣稱不得因集團名寫法不同而成為兩張卡；id 遷移時歷史、封存、確認清單別名同步遷移 | 通過 | `test_id_migration.py(檔頭)`;`test_id_migration.py:MigrateRecordsTest.test_old_and_new_records_of_the_same_claim_become_one`;`test_id_migration.py:MigrateArchiveTest.test_old_and_new_records_of_the_same_claim_in_one_month_become_one` 等 5 處 |
| INV-27 | 無日期項目不得因每輪被蓋上當下時間而重複進入多個月份或無限期留在 KPI 時間窗 | 通過 | `test_archive.py(檔頭)`;`test_archive.py:MergeTest.test_an_archived_dateless_item_seen_again_next_month_stays_in_its_original_month`;`test_archive.py:LastJudgementsTest` 等 6 處 |
| INV-28 | 事件資格以 `event_kinds` 為單一判準；重判後不再構成事件者自歷史移除 | 通過 | `test_events.py(檔頭)`;`test_events.py:UpdateTest`;`test_events.py:UpdateTest.test_an_item_that_is_no_longer_an_event_is_removed_and_others_are_kept` 等 4 處 |
| INV-29 | 歷史檔損毀時整輪中止，不得靜默重置；磁碟讀回的型別錯誤欄位不得中止整輪 | 通過 | `test_history.py(檔頭)`;`test_history.py:ReadHistoryTest.test_a_damaged_history_raises_and_the_round_must_abort`;`test_history.py:ReadHistoryTest.test_run_entries_that_are_not_objects_are_dropped_with_a_warning` 等 9 處 |
| INV-30 | `run-status.json` 最後寫出，且其 `generatedAt` 必須等於同輪 `latest.json` | 通過 | `test_committed_data.py(檔頭)`;`test_committed_data.py:ContractCatchesViolationsTest`;`test_committed_data.py:HistoryContractCatchesViolationsTest.test_latest_must_carry_the_last_twelve_runs_of_the_same_round` 等 6 處 |
| INV-31 | 每日歸檔（`preempt/`）依檔名日期保留 120 天，與索引一致 | 延後 M5 | 先制簡報的每日歸檔實體屬 M5(§15.1 M5 列);`tests/test_acceptance_coverage.py` 的 `M2_EXEMPT` |
| INV-32 | 宣稱 id 的正規化規則變更時，用舊 id 登錄的確認仍須命中 | 通過 | `test_id_migration.py(檔頭)`;`test_pipeline.py:ClaimIdMigrationRoundTest`;`test_pipeline.py:ClaimIdMigrationRoundTest.test_a_confirmation_registered_with_the_old_id_still_hits` |

### A.2 AC-T(§13 升降級與 `NEW`)

| 代號 | 內容(節錄) | 結果 | 證據 |
|---|---|---|---|
| AC-T01 | 上一輪 P2 → 本輪 P1 | 通過 | `test_rules_golden.py:TransitionSectionTest`;`test_transition.py(檔頭)`;`test_transition.py:ApplyTest.test_a_higher_priority_than_last_round_is_escalated` |
| AC-T02 | 優先序相同，信心 `credible` → `confirmed` | 通過 | `test_rules_golden.py:TransitionSectionTest`;`test_transition.py(檔頭)`;`tabs.test.js「renderCard:優先序沒變時顯示信心的前後值;降級用 ▼(AC-T02 與降級對稱)」` |
| AC-T03 | 優先序相同、信心相同 | 通過 | `test_rules_golden.py:TransitionSectionTest`;`test_transition.py(檔頭)`;`test_transition.py:ApplyTest.test_unchanged_priority_and_confidence_is_ongoing_and_keeps_the_earlier_change_time` |
| AC-T04 | 項目不在上一輪但在封存 | 通過 | `test_transition.py(檔頭)`;`test_transition.py:ApplyTest.test_an_item_missing_from_last_round_is_compared_with_its_archived_judgement_not_new` |
| AC-T05 | KEV 來源失敗一輪，下一輪回來 | 通過 | `test_pipeline.py:TransitionRoundTest`;`test_pipeline.py:TransitionRoundTest.test_kev_items_back_after_a_failed_round_are_compared_with_the_archive_not_flagged_new` |
| AC-T06 | 暗網顯示上限截掉的宣稱，下一輪回來 | 通過 | `test_pipeline.py:TransitionRoundTest`;`test_pipeline.py:TransitionRoundTest.test_darkweb_claims_cut_by_the_display_cap_are_not_new_when_they_come_back` |

### A.3 AC-K(KPI)

| 代號 | 內容(節錄) | 結果 | 證據 |
|---|---|---|---|
| AC-K01 | 同一公司、同一類別，7 天內 3 則不同媒體報導 | 通過 | `test_events.py(檔頭)`;`test_events.py:CountTest.test_three_reports_of_one_incident_within_seven_days_count_once`;`test_events.py:TrendTest` |
| AC-K02 | 同一公司、同一類別，間隔 > 7 天的兩則報導 | 通過 | `test_events.py(檔頭)`;`test_events.py:CountTest.test_merging_is_measured_from_the_first_report_seven_days_merge_eight_do_not` |
| AC-K03 | 同一宣稱的 leak-site 卡與新聞卡 | 通過 | `test_events.py(檔頭)`;`test_events.py:CountTest.test_the_leak_card_and_news_card_of_one_claim_count_once` |
| AC-K04 | 同一公司被兩個不同集團宣稱 | 通過 | `test_events.py(檔頭)`;`test_events.py:CountTest.test_one_company_claimed_by_two_groups_counts_twice`;`test_pipeline.py:KpiRoundTest` |
| AC-K05 | 電子五哥事件，受害公司中無電子製造公司 | 通過 | `test_events.py(檔頭)`;`test_events.py:EventKindsTest.test_a_big5_incident_with_only_an_electronics_keyword_is_not_counted_as_ems` |
| AC-K06 | 視窗外舊報導 | 通過 | `test_events.py(檔頭)`;`test_events.py:CountTest.test_the_window_is_thirty_taipei_days_old_reports_do_not_absorb_new_ones_and_future_is_excluded`;`test_events.py:TrendTest.test_each_series_sums_to_its_kpi_and_days_outside_the_window_are_left_out` |
| AC-K07 | KPI 與走勢圖 | 通過 | `test_committed_data.py(檔頭)`;`test_committed_data.py:ContractCatchesViolationsTest.test_a_trend_when_present_must_be_thirty_days_matching_the_kpis`;`test_committed_data.py:ContractCatchesViolationsTest` 等 7 處 |
| AC-K08 | 重判後不再構成事件的項目 | 通過 | `test_events.py(檔頭)`;`test_events.py:UpdateTest`;`test_events.py:UpdateTest.test_an_item_that_is_no_longer_an_event_is_removed_and_others_are_kept` |
| AC-K09 | 同一公司、同一類別，與該件首則報導相隔 7 個曆日與 8 個曆日的報導 | 通過 | `test_events.py(檔頭)`;`test_events.py:CountTest.test_merging_is_measured_from_the_first_report_seven_days_merge_eight_do_not` |

### A.4 AC-W(可設定的監控名單與 KPI 群組)

| 代號 | 內容(節錄) | 結果 | 證據 |
|---|---|---|---|
| AC-W01 | 自訂監控名單只有一個群組 `bank`（`kpiKey = bank`） | 通過 | `test_events.py:ClassifyTest`;`test_events.py:CustomGroupsTest.test_a_single_group_list_counts_its_own_kpi_key`;`test_frontend.py:ZeroDependencyTest` 等 7 處 |
| AC-W02 | 預設資料集（三群組）回放 2026-10 封存 | 通過(有限制) | `test_legacy_replay.py(檔頭)`;`reports/m2-17-legacy-replay.md`:KPI 差異 0。限制:窗口內三個群組鍵新舊都是 0,群組命中後的計數沒有在回放驗到(見 §7 L2-02) |
| AC-W03 | 群組 A 宣告 `suppressKeywordOnly: [B]`；事件受害公司只屬 A，且僅 B 的產業關鍵字命中 | 通過 | `test_events.py:CustomGroupsTest` |

### A.5 AC-V(KEV 勒索旗標翻轉)

| 代號 | 內容(節錄) | 結果 | 證據 |
|---|---|---|---|
| AC-V01 | 前一輪快照 `Unknown`、本輪 `Known` | 通過 | `test_cisa_kev.py:RealShapeTest`;`test_cisa_kev.py:RansomFlipTest.test_an_old_entry_flipped_to_known_is_rebuilt_from_the_catalog_with_its_own_id`;`test_kev_flags.py:FlipTest.test_unknown_to_known_is_a_flip_and_becomes_the_new_basis` 等 5 處 |
| AC-V02 | 本輪 KEV 取得失敗 | 通過 | `test_cisa_kev.py:RansomFlipTest.test_a_failed_catalog_leaves_no_new_snapshot`;`test_pipeline.py:KevFlipRoundTest`;`test_pipeline.py:KevFlipRoundTest.test_ac_v02_a_failed_catalog_leaves_the_snapshot_untouched` |
| AC-V03 | 單輪翻轉 21 筆（> 20） | 通過 | `test_cisa_kev.py:RansomFlipTest.test_too_many_flips_add_nothing_and_are_noted`;`test_cisa_kev.py:RansomFlipTest.test_too_many_flips_do_not_raise_window_entries_either`;`test_kev_flags.py(檔頭)` 等 5 處 |
| AC-V04 | 無基準檔（首次執行）且目錄有大量 `Known` | 通過 | `test_kev_flags.py(檔頭)`;`test_kev_flags.py:FlipTest.test_first_run_only_builds_the_basis` |
| AC-V05 | 本輪目錄超過半數缺 `knownRansomwareCampaignUse` 欄位 | 通過 | `test_cisa_kev.py:RealShapeTest`;`test_kev_flags.py(檔頭)`;`test_kev_flags.py:FlipTest.test_more_than_half_missing_the_field_is_a_structural_anomaly` |
| AC-V06 | 上一輪基準有 `Known`，本輪全目錄 `Known` 為 0 | 通過 | `test_cisa_kev.py:RealShapeTest`;`test_cisa_kev.py:RansomFlipTest.test_a_structural_anomaly_keeps_last_round_s_known_flags_for_window_entries`;`test_kev_flags.py(檔頭)` 等 4 處 |

### A.6 AC-D(去重)與 AC-C02(回放工具)

| 代號 | 內容(節錄) | 結果 | 證據 |
|---|---|---|---|
| AC-D01 | 同一 CVE 出現在 KEV 與 EUVD | 通過 | `test_dedupe.py(檔頭)`;`test_dedupe.py:CveTest.test_ac_d01_kev_and_euvd_on_one_cve_keep_only_the_kev_card`;`test_dedupe.py:RejudgeTest.test_ac_d01_kev_and_euvd_on_one_cve_count_as_one_p1` |
| AC-D02 | RansomLook 99 筆單源（網址皆為 `/recent`） | 通過 | `test_claims.py:GenericUrlTest`;`test_dedupe.py(檔頭)`;`test_dedupe.py:UrlTest.test_ac_d02_ninety_nine_cards_on_the_generic_recent_url_stay_ninety_nine` |
| AC-D03 | 併入造成標籤改變（`exploited`） | 通過 | `test_dedupe.py(檔頭)`;`test_dedupe.py:RejudgeTest`;`test_dedupe.py:RejudgeTest.test_ac_d03_a_merged_exploited_tag_updates_the_priority_as_if_judged_merged` |
| AC-C02 | 執行回放工具 | 通過 | `test_replay.py(檔頭)`;`test_replay.py:DiffKpisTest`;`test_replay.py:ReplayArchiveTest` 等 5 處 |

### A.7 M1 延後到 M2 的代號(M1 報告 L1-02、L1-03)

M1 判為「通過(含延後部分)」或「延後」者;下表是 M2 補上的部分。

| 代號 | 內容(節錄) | 結果 | 證據 |
|---|---|---|---|
| INV-04 | leak-site 宣稱與媒體轉述宣稱，在獨立確認前：優先序 ≤ P1（`R-COMPANY-VERIFY`）、不計入遭駭事件 KPI、只計… | 通過 | `test_events.py(檔頭)`;`test_events.py:EventKindsTest.test_a_single_aggregator_claim_on_a_watchlist_company_counts_only_as_unverified`;`test_pipeline.py:KpiRoundTest.test_a_retracted_confirmation_takes_the_claim_out_of_p0_and_the_breach_kpis` 等 5 處 |
| INV-12 | 受害歸屬只認標題點名（或標題以產業別描述受害者時的摘要點名）；順帶提及者不得進入 KPI、歷史受害公司或確認比對；leak-site 項目的… | 通過 | `test_events.py:EventKindsTest.test_a_company_mentioned_only_in_the_summary_is_not_a_victim`;`test_events.py:UpdateTest.test_only_victim_companies_are_recorded_not_those_mentioned_in_passing`;`test_explain.py:ExplainTest.test_a_company_only_mentioned_in_the_summary_is_not_the_victim` 等 8 處 |
| AC-R03 | 監控名單公司的 leak-site 宣稱（單聚合器），確認清單無條目 | 通過 | `test_events.py(檔頭)`;`test_events.py:EventKindsTest.test_a_single_aggregator_claim_on_a_watchlist_company_counts_only_as_unverified`;`test_priority.py(檔頭)` 等 4 處 |
| AC-R04 | 同上，但兩聚合器皆有 | 通過 | `test_events.py(檔頭)`;`test_events.py:EventKindsTest.test_a_dual_aggregator_claim_still_counts_only_as_unverified`;`test_priority.py(檔頭)` 等 4 處 |
| AC-R10 | 確認條目改為 `retracted` 並填撤回原因與時間 | 通過 | `test_pipeline.py:KpiRoundTest.test_a_retracted_confirmation_takes_the_claim_out_of_p0_and_the_breach_kpis`;`test_priority.py(檔頭)`;`test_priority.py:LeakSiteClaimTest.test_ac_r10_retraction_returns_to_company_verify` |
| AC-R13 | 標題「Foxconn hit by ransomware」，摘要順帶提及 Quanta | 通過 | `test_explain.py:ExplainTest.test_a_company_only_mentioned_in_the_summary_is_not_the_victim`;`test_judgment.py(檔頭)`;`test_judgment.py:AttributionTest.test_summary_mention_is_not_the_victim_ac_r13` 等 6 處 |
| AC-R24 | 標題「仁寶遭駭客利用 VPN 漏洞入侵，客戶資料外洩」 | 通過 | `test_events.py(檔頭)`;`test_events.py:EventKindsTest.test_a_vpn_breach_of_a_watchlist_company_is_an_incident_not_a_vulnerability`;`test_priority.py:VulnerabilityAndResearchTest` 等 4 處 |
| AC-P02 | 既有封存／上一輪／歷史含未遮蔽個資 | 通過 | `test_archive.py:UncleanMonthsTest`;`test_history.py:ScrubEventsTest`;`test_pipeline.py:PiiCleanupRoundTest` 等 5 處 |

## 附錄 B:重現指令

```bash
python3 -B -m unittest discover -s tests                                   # §4.1
python3 -B -m unittest discover -s tests -p "test_acceptance_coverage.py"  # M1、M2 代號覆蓋
python3 -B -m collector.rule_discipline golden --base-ref origin/main
python3 -B -m collector.public_gate
git log --format='%h %ad %s' --date=iso -3 origin/main                     # §4.2 資料提交
curl -s https://chinchiang.github.io/DailySOCVitamin-next/data/latest.json | python3 -c "import json,sys; print(json.load(sys.stdin)['generatedAt'])"
python3 -B - <<'PY'                                                        # §4.2 的數字
import json, collections
from collector import pii
d = json.load(open('docs/data/latest.json'))
print(len(d['items']), d['prioCounts'], d['kpis'], collections.Counter(i.get('transitionStatus') for i in d['items']))
dark = [i for i in d['items'] if pii.is_darkweb_item(i)]
print(len(dark), collections.Counter(i['url'] for i in dark), sum(pii.has_unlisted_darkweb_url(i) for i in d['items']))
PY
```

截圖的做法記在 `reports/evidence/m2/platform-state.md`。
