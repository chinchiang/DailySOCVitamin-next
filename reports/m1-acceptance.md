# M1 驗收彙整與完成報告

| 項目 | 內容 |
|---|---|
| 對應票 | 舊庫 `.scratch/rebuild-m1/issues/28-m1-acceptance.md`(依賴第 01～27、29、30 張) |
| 規格依據 | `SPEC.md` 0.7.12:§15.1 M1 列的完成標準、§15.3「動工時須驗證的前提」、§13.11 第 3 點(人工項目簽核) |
| 盤點決議 | 2026-11-16 與擁有者逐題確認(Q1～Q20、Q-A、Q-B),本文標「決議 Qn」 |
| 取證時間 | 2026-11-18 08:35:52(臺北時間,UTC+8) |
| 取證時的 `main` | `d4ef2cb7677b38f7956e943381ee4edac4bea91b` |
| 儲存庫 | `chinchiang/DailySOCVitamin-next`(私有) |
| 公開站台 | `https://chinchiang.github.io/DailySOCVitamin-next/` |

本報告放在 `reports/`,**不在** `docs/`,不會進入部署包。格式沿用 `reports/m0-acceptance.md`。
會隨時間變動的狀態(規則集、設定、執行紀錄、線上檔案)以 `reports/evidence/m1/platform-state.md` 的指令重查,不要只信本文。

## 1. 結論

**M1 的完成標準達成。** §15.1 M1 列的 138 個不變式與驗收項:

| 結果 | 項數 | 說明 |
|---|---|---|
| 通過 | 121 | 有對應測試(全部明寫代號)或線上證據 |
| 通過(含延後部分) | 14 | M1 範圍內的部分已測;同一代號裡屬 M2/M3 的部分(KPI、歷史、看門狗開單與告警、來源帳自動欄位)依 §15.1 延後,逐項寫明歸期 |
| 延後 | 3 | AC-P02、AC-P06、AC-G11:M1 範圍內沒有可驗的部分(見 §7 L1-03) |
| 未達成 | 0 | — |

票的五個驗收框(§2)全部達成。遺留問題 14 項(§8),非「無」。

判定規則(決議 Q14):一個代號同時含 M1 與後期的內容時,M1 部分有測試就判「通過(含延後部分)」,延後部分寫明依 §15.1 哪一期;不判「部分通過」,因為那是分期的設計,不是缺漏。

## 2. 票的驗收清單

| # | 驗收項 | 結果 | 證據 |
|---|---|---|---|
| 1 | 每一項不變式與驗收項都有對應的測試或線上證據 | 通過 | 附錄 A(138 列);全套測試 §4.1 |
| 2 | M0 遺留問題 L-03、L-05 給出明確結論 | 通過 | §7:L-03 恢復部分已解決、通知驗證延後 M3;L-05 三小項全部已解決 |
| 3 | M1 完成報告,列出遺留問題 | 通過 | 本文件;§8 共 14 項 |
| 4 | 假金鑰、`docs/` 內含 `TLP:AMBER` 的檔案進入拉取請求後 `test` 變紅且合併被擋 | 通過 | §4.3、`evidence/m1/probe.md` |
| 5 | M2 前置清單與依賴已確認 | 通過 | §9 |

## 3. 範圍

- **代號範圍**(§15.1 M1 列):INV-01～13、40～44、49～54、70、71;AC-R01～R35、AC-A01～A17、AC-N01～N08、AC-G01～G13、AC-P01～P14、AC-Z01～Z04、AC-C01、AC-C03～C09;核心來源 AC-S01～S05、S07～S14(S06 OTX、S15 ThreatFox 屬 M4)。共 138 項。
- **第 29、30 張併入 M1**(決議 Q1、Q12):盤點時發現 §5.2 的 `corroboration` 契約(第 29 張,#79)與 AC-R05 的卡片證據顯示(第 30 張,#82)尚未完成,兩張都列為本票前置並已合併。
- **跨期衝突已修正**(決議 Q13、Q20):§15.1 M3 列原寫 `AC-A09～A12`,與 M1 列的 `AC-A` 重疊。SPEC 0.7.12(#81,舊庫 #162 同步)把 AC-A09、AC-A11(判定層)歸回 M1;AC-A10、AC-A12 牽涉來源帳自動欄位與同時寫入,M1 列加註「自動欄位與同時寫入部分見 M3」。
- **代號補標**(決議 Q15,#83):盤點時 9 項只有語意對應、測試上沒寫代號。8 項在 #83 補標,AC-G08 在 #82 的測試名稱明寫。現在 138 項都能以代號 `grep` 到測試或證據。
- **範圍外但已涵蓋**:見 §6。

## 4. 證據摘要

### 4.1 全套測試(取證時)

| 指令 | 結果 |
|---|---|
| `python3 -B -m unittest discover -s tests` | `Ran 1394 tests in 25.245s`、`OK` |
| `node --test tests/frontend/*.test.js` | `# tests 154、# pass 154、# fail 0` |
| `python3 tools/secret_scan.py` | `機密樣式掃描: ok` |
| `python3 -B collector/public_gate.py` | 通過(結束碼 0) |
| `python3 -B -m collector.rule_discipline golden --base-ref origin/main` | `黃金檔版本紀律檢查通過` |
| `python3 -B -m collector.replay --base-ref origin/main` | `回放差異筆數:0` |

前端測試由 `tests/test_frontend.py` 呼叫,在 1 項 Python 測試裡;第 30 張的時區測試另在 `TZ=UTC`、`America/New_York`、`Asia/Taipei` 下各跑一次,`# fail 0`。

### 4.2 線上與平台(`evidence/m1/platform-state.md`)

- 儲存庫與 Pages:`{"delete_branch_on_merge":true,"private":true,"visibility":"private"}`;`{"build_type":"workflow","html_url":"https://chinchiang.github.io/DailySOCVitamin-next/","public":true}`;站台首頁 HTTP `200`。
- 規則集:只有 `26299446`;`main` 的規則全部來自它;旁路 `pull_requests_only`;線上規則集與定義檔逐欄位相同。
- Actions:`{"enabled":true,"allowed_actions":"all","sha_pinning_required":true}`;工作流程預設權限 `{"default_workflow_permissions":"read","can_approve_pull_request_reviews":true}`;Dependabot 安全性警示 `HTTP/2.0 204 No Content`;儲存庫機密只有 `["HEALTHCHECK_PING_URL"]`;未固定 SHA 的 `uses:` 行數 `0`。
- 排程收集(2026-11-11 起,依事件與結論分組):`[{"k":"schedule success","n":13},{"k":"workflow_dispatch failure","n":1},{"k":"workflow_dispatch success","n":2}]`。唯一的失敗是 L1-10。
- 線上檔案:index.html 線上=main、app.js 線上=main、style.css 線上=main。
- 線上 `latest.json`:

```
generatedAt 2026-11-17T19:27:49+08:00 rulesVersion 2026-11-10a items 133
corroboration 缺: 0 非 ≥1 整數: 0
分布: {1: 109, 2: 24}
```

### 4.3 線上探針(`evidence/m1/probe.md`)

沿用 M0 §4 的做法(決議 Q5):擁有者建立只套用在拋棄式分支 `probe/base` 的無旁路臨時規則集 `probe-no-bypass-m1`(`27348895`,規則與正式規則集逐項相同),拉取請求 #84 分五階段推送。

| 階段 | 推送 | `test` | 合併狀態 | 嘗試合併 |
|---|---|---|---|---|
| A 對照 | 無害文字檔 | `success` | `clean` | 未嘗試 |
| B 實驗 | 假的 `ghp_` 權杖 | **`failure`**(恰 1 項:`test_current_tree_has_no_secrets`) | **`blocked`** | **`405`** |
| C 復原 | 移除 | `success` | `clean` | 未嘗試 |
| D 實驗 | `docs/index.html` 加含 `TLP:AMBER` 的註解 | **`failure`**(3 項,全是 `G3 標記掃描 失敗:index.html`) | **`blocked`** | **`405`** |
| E 復原 | 還原 | `success` | `clean` | 未嘗試 |

`main` 全程 `1e31b12`;結束後擁有者刪除臨時規則集,`probe/*` 分支已刪,#84 關閉不刪(比照 M0 L-10)。這也是 M0 L-04 (1)「`TLP:AMBER` 擋下部署未在線上驗證」的線上實證。

### 4.4 第 29、30 張的線上證據

- **第 29 張**(每個項目都有 `corroboration`):線上 `latest.json`(generatedAt `2026-11-17T19:27:49+08:00`,資料 PR #93,收集執行 `44074139242`,部署 `44074478111` success):items 133、corroboration 缺 0、非 ≥1 整數 0,分布 {1: 109, 2: 24}。#79 合併後的三輪排程(#91、#92、#93)皆成功。
- **第 30 張**(卡片顯示確認證據):#82 合併後部署 `43798524674` 成功,線上 `index.html`、`app.js`、`style.css` 與 `main` 逐位元組相同(`evidence/m1/t30-live-sha256.txt`)。線上 `latest.json` 目前沒有帶確認的項目,所以下載線上檔案到暫時副本、在一筆 P1 注入兩筆確認與一筆撤回後截圖:`evidence/m1/t30-live-zh-p1.png`、`t30-live-en-p1.png`。畫面顯示類型標籤、「證據 1、證據 2」連結、臺北日期(沒帶時區的 `23:30` 顯示為當天,未被推到隔天)、登錄者有才顯示,以及「另有 1 筆確認已撤回」(決議 Q-B)。

## 5. 人工項目簽核(§13.11 第 3 點)

| 代號 | 內容 | 證據 | 簽核 |
|---|---|---|---|
| AC-G04 | 分支 PR 的驗證拿不到機密與部署權,固定資料全數通過 | 靜態測試(附錄 A);探針 #84 的 5 次 `pull_request` 驗證都在 `permissions: {}`、不取用機密的 `test` job 執行 | 擁有者:2026-11-18 簽核通過 |
| AC-P08 | `main` 不得直推、合併前驗證必須通過 | M0 探針 `reports/evidence/inv45-direct-push-probe.md`;現況重取 §4.2(`main` 只受 `26299446`,與定義檔逐欄位相同) | 擁有者:2026-11-18 簽核通過 |
| AC-P12 | 管理員旁路只能經拉取請求 | M0 探針 `reports/evidence/l02-pull-request-bypass-probe.md`;現況 `current_user_can_bypass: pull_requests_only` | 擁有者:2026-11-18 簽核通過 |
| AC-F11 | 列印預覽內容可讀(範圍外,見 §6) | 第 27 張以 headless Chromium 產生的列印 PDF(存於本機 `.scratch/evidence/27/`,未提交;舊庫票 27 勾選註記);第 30 張的確認證據列印為深綠字(本機 `.scratch/evidence/30/zh-p1-print.pdf`);列印樣式有測試 `frontend/tabs.test.js:CSS:列印改淺色、隱藏導覽與裝飾、卡片不在中間斷頁(AC-F11)` | 擁有者:2026-11-18 簽核通過 |
| AC-F12 | 手機寬度底部導覽可用、按鈕有完整可及名稱(範圍外,見 §6) | 擁有者 2026-11-15 以手機實際檢視部署版面 | 擁有者:2026-11-15 確認 OK |

AC-G11、AC-P06 也是人工項目,但屬 M3 看門狗,本期延後,不簽核。

## 6. 範圍外但已涵蓋(不計入通過與否)

§15.1 M1 列沒有列 AC-F,但「前端:總覽、P0／P1、臺灣、暗網、來源健康」在 M1 範圍,第 25～27、30 張已實作並測試:AC-F01、F02、F11、F12、F13 有明寫代號的測試(`tests/frontend/*.test.js`、`tests/test_deploy_workflow.py`);AC-F11(列印)、AC-F12(手機)是人工項目,簽核見 §5。§15.1 M3 列劃給 M3 的 AC-F03～F08 中,F03(載入失敗可重試)與 F07(`localStorage` 拋例外仍正常)已先有測試;F04～F06、F08(封存 404、新鮮度燈號、輪詢、`run-status` 一致性)仍屬 M3。

## 7. M0 遺留問題的結論

| 編號 | M0 時的問題 | M1 結論 | 證據 |
|---|---|---|---|
| L-01 | `INV-45`「直推被拒」缺原始紀錄 | 已解決(M0 取證後) | `reports/evidence/inv45-direct-push-probe.md` |
| L-02 | 規則集對管理員是 `always` 旁路 | 已解決(M0 取證後改 `pull_request`);現況未變 | §4.2:`current_user_can_bypass: pull_requests_only`,線上與定義檔逐欄位相同 |
| L-03 | `healthchecks.io`:暫停脆弱、「停止回報後確實通知」未驗證 | **恢復部分已解決;通知驗證延後到 M3**(決議 Q7) | 2026-11-15 擁有者確認 check 為 up、「暫停時忽略 ping」已關閉;`HEALTHCHECK_PING_URL` 自 2026-11-11 設定,部署的 `heartbeat` ping 成功(舊庫票 24 勾選註記)。通知驗證需擁有者在儀表板操作,且 §15.1 把「外部存活回報」劃在 M3,延後有規格依據 |
| L-04 | (1) `TLP:AMBER` 擋下部署未在線上驗證;(2) 真正的 `deploy-pages` 失敗行為未製造 | **已解決** | (1) §4.3 探針階段 D;(2) 2026-11-14 08:42 那輪部署 `43536035729` 因 GitHub 產物 API 暫時找不到 `github-pages` 產物而失敗,資料 PR 照常合併,下一輪部署完整樹蓋過(INV-54 的資料面) |
| L-05 | 平台設定三小項 | **全部已解決** | (a) `delete_branch_on_merge: true`(M0);(b) `sha_pinning_required` `false` → `true`、(c) Dependabot 安全性警示 `404` → `204`(2026-11-16,擁有者設定,`evidence/m1/l05-settings.md`) |
| L-06 | `generatedAt` 核對只在值改變時有意義 | 已解決 | 排程每輪更新 `generatedAt`(§4.2 的排程紀錄) |
| L-07 | 部署 job 執行儲存庫內的 Python | 知悉(設計取捨,未變) | 緩解不變:只允許 `main` 的定義、`main` 受規則集保護、該 job 沒有機密 |
| L-08 | `write_gate` 與 `publisher` 尚無呼叫端 | 已解決 | 第 20、21、23 張接上收集流程;AC-P11 通過(附錄 A) |
| L-09 | 決議 N-7 的代價 | 知悉;M1 實作已遵守 §10.3 | 第 21 張;AC-P10、AC-P11 |
| L-10 | 探針殘留(#15) | 已接受(M0);M1 新增同類殘留 #84,見 L1-12 | — |
| L-11 | 舊庫排程與漂移檢查只觀察一天 | 漂移檢查持續成功;舊庫排程收集 2026-11-07～16 曾失敗,已修復,見 L1-11 | `gh run list -R chinchiang/DailySOCVitamin --workflow ruleset-drift.yml`、`intel-collect.yml` |
| L-12 | 舊庫票的狀態未隨新庫更新 | 已解決 | 舊庫 #159、#160、#161:M1 第 01～27 張逐項勾選、`Status: done` |

## 8. 遺留問題

沒有「無」。共 14 項。

| 編號 | 嚴重度 | 問題 | 建議處理 | 誰 |
|---|---|---|---|---|
| L1-01 | 中 | §15.3 的 M1 前提「以現行系統 2026-05～10 封存回放,差異只限 §13.11」沒有做:M1 只有核心來源,逐筆一致做不到;預期差異 (a) 牽涉 M4 的 ThreatFox/OTX;回放工具完整版與 AC-C02 屬 M2 | 明確延後(決議 Q4):M2 回放工具完成後做核心來源的回放,最終一致性在 M4 依 §13.11 驗收;列入 §9 M2 前置 | M2、M4 |
| L1-02 | 資訊 | 14 個代號的延後部分(附錄 A 標「通過(含延後部分)」):KPI、歷史、封存屬 M2(INV-04、INV-12、AC-R03、R04、R10、R13、R24);看門狗開單與告警屬 M3(INV-43、INV-54、AC-G01、G06、G07);來源帳自動欄位與同時寫入屬 M3(AC-A10、A12) | 各期驗收時以代號回查本報告附錄 A | M2、M3 |
| L1-03 | 低 | AC-P02、AC-P06、AC-G11 延後。其中 AC-P02 的「上一輪 `latest.json` 含未遮蔽個資,下次收集自動清理」嚴格說 M1 已有上一輪檔案,但沒有測試直接斷言;`latest.json` 每輪由來源重建並經 `write_gate` 遮蔽;上一輪只被讀來回填無日期項目的日期(`pipeline.read_previous`、`prepare_items`,S-6),文字內容不沿用 | M2 實作封存與歷史時一併補 AC-P02 的整合測試(含上一輪 `latest.json`) | M2 |
| L1-04 | 低 | L-03 的「停止回報後外部服務確實通知」仍未驗證 | M3 外部存活回報時,用縮短週期的測試 check 演練 | M3、擁有者 |
| L1-05 | 低 | 規格文字的小缺漏:AC-N01、N03、N04、N07、N08 與 AC-R27 用到 M4 來源(ThreatFox/OTX/EUVD)的資料,§15.1 M4 的註只提 EPSS、CVSS、OT 規則在 M1 以固定資料測試;M3 列「來源帳拆檔」的讀取端其實 M1 已完成;「文件版本」那一格持續累積修訂摘要、已經很長 | 下次修 SPEC 時一併處理(可另立修訂紀錄節) | 擁有者決定 |
| L1-06 | 低 | 第 30 張審查留下的判斷題:外部連結的 HTML 在 `docs/app.js` 有 4 處可抽成共用函式;`docs/style.css` 幾個 13px 樣式可合併選擇器;前端不檢查 `status === 'confirmed'`(收集端只寫 `confirmed`,白名單測試已涵蓋) | 下次動前端時順手處理 | 我(下次) |
| L1-07 | 資訊 | 第 27 張留在拉取請求說明的取捨:列印也隱藏「看全部 N 筆」;KEV 修補期限是純日期、不換算時區;`VIEWS` 的 `icon`/`iconKey`、`short`/`shortKey` 並存(變異驗證認定等價) | 知悉;M3 降級顯示時再檢視 | 知悉 |
| L1-08 | 資訊 | Dependabot 安全性更新(自動開修補拉取請求)未開啟;決議 Q6 只要求警示 | 專案零相依,動作版本已由 `.github/dependabot.yml` 每週更新;維持不開 | 知悉 |
| L1-09 | 資訊 | 部署失敗一次(2026-11-14 08:42,GitHub 產物 API 暫時找不到 `github-pages` 產物,上傳步驟其實成功);那輪 `heartbeat` 因此略過一次 | 屬平台暫時性錯誤;M3 看門狗以站台 `generatedAt` 判斷落後,能涵蓋這類情況 | M3 |
| L1-10 | 資訊 | 2026-11-11 15:15 的手動收集 `42978127288` 失敗(資料 PR #60 的驗證結論未知);是第 24 張上線前的實測,已由 #61 修正,之後的排程全部成功(次數見 §4.2) | 無須處理 | — |
| L1-11 | 已解決 | **舊庫**(`chinchiang/DailySOCVitamin`)排程收集自 2026-11-07 起連續失敗,舊站資料停在 2026-11-06;告警單 #146。原因是 `test_ci_batch6.EvaluationStatusTests.test_main_summary_never_shows_non_independent_month` 把「現在」固定在 2026-10-20 卻複製工作樹現有的 `evaluation/`,收集器 11/07 建立的 `2026-11.json` 被當成最新樣本;程式行為正確 | 舊庫 #163 只改測試(複製後刪除晚於 `now` 的樣本),2026-11-16 合併;手動觸發的收集 `43812059172` 的 `collect`、`deploy` 皆成功,提交 `9088198` 補上 11/07 以來的資料與 `2026-11.json`,舊站 `generatedAt` 更新為 2026-11-16 13:43,#146 自動關閉。剩 #156(11 月樣本待人工標註),不擋收集 | 已完成 |
| L1-12 | 資訊 | 探針殘留:已關閉的拉取請求 #84、`refs/pull/84/head` 上含假權杖的提交 `a6c09f0` | 比照 M0 L-10;權杖是假的 | 擁有者接受 |
| L1-13 | 已解決 | 對照方法的限制:附錄 A 的代號對應原由子代理一次性掃描、再由人判讀;沒有工具保證「每個代號都有測試」 | 新庫 #87(2026-11-16)加入 `tests/test_acceptance_coverage.py`:解析 §15.1 M1 列,M1 每個代號須在 `tests/` 找得到或列入豁免表(6 項,即附錄 A 的延後與人工項目),豁免表過期也會變紅。代號對應的**內容**是否真的驗證該代號,仍靠審查 | 已完成 |
| L1-14 | 資訊 | §15.1 M3 的「Actions 用量實測」尚未做;M1 每天兩輪排程,每輪收集約 2.5 分鐘 | M3 實測 | M3 |

## 9. 進入 M2 的建議

M2 的範圍(§15.1):封存、歷史、KPI、升降級與 `NEW`、可設定的監控名單與 KPI 群組、群組分頁(預設電子業)、KEV 勒索旗標翻轉、回放工具。完成標準:AC-T(升降級,6)、AC-K(KPI,9)、AC-W(可設定監控名單與群組,3)、AC-V(KEV 勒索旗標翻轉,6)、AC-D(去重,3)、AC-C02;INV-20～32。

### 9.1 依賴與建議順序

1. **封存與歷史的資料結構**(`history.json`、月封存):其他項目都依賴它。INV-29(歷史檔損毀即中止)、INV-27(無日期項目不重複入月)、INV-31(每日歸檔保留 120 天)在這裡定。
2. **來源新鮮度併入歷史**:M1 暫存於 `state/source-freshness.json`(SPEC 0.7.11),M2 起併入 `history.json` 的來源新鮮度(§5 檔案表)。INV-22「已 N 天無新資料」依賴它。
3. **升降級與 `NEW`**(AC-T、INV-25):依賴封存與上一輪。
4. **KPI**(AC-K):依賴歷史。M1 延後的 KPI 部分(INV-04、AC-R03、R04、R10、R13、R24)在這裡補。
5. **回放工具完整版與 AC-C02**:M1 已有最小版 `collector/replay.py`(第 15 張);完整版以封存為輸入、輸出逐筆差異報告。完成後做 L1-01 的核心來源回放。
6. **可設定群組與群組分頁**(AC-W):依賴監控名單的設定化;前端加一筆 `VIEWS` 即可納入整頁安全測試。
7. **KEV 勒索旗標翻轉**(AC-V):依賴上一輪快照的 `kevRansom`。
8. **去重**(AC-D,§13.6):同一 CVE 跨來源只留一張、`corroboration` 不增;§6.10 的去重步驟尚未實作;目前唯一的合併路徑是暗網交叉比對,它不增加佐證數(第 18 張 `NoInflationTest`、`test_circular_reporting_adds_no_corroboration`)。M2 實作去重時須守住「被併入者不增加佐證數」,並核對 AC-D01～D03 還缺哪些。
9. **INV-26、INV-32**(宣稱 id 正規化與遷移):依賴封存與確認清單別名;M1 第 08 張已有以舊 id 命中的提醒(`IdAliasTest`),M2 要補遷移。

### 9.2 從 M1 轉過去的項目

- L1-01:舊封存回放(§15.3)。
- AC-C02:回放差異報告的完整版(M1 只有最小版 `collector/replay.py`,以 `--base-ref` 比對固定資料)。
- L1-03:AC-P02 的整合測試。
- L1-02 列出的 14 個代號的延後部分(KPI、歷史、封存屬 M2 的那幾項)。
- INV-20、21、23、24、30 的現況要先盤點:M1 的來源契約外殼(第 03 張)與主流程(第 20 張)可能已涵蓋一部分(INV-30 已有測試),M2 開工時逐項核對,避免重做。

### 9.3 M1 留下的接縫

| 接縫 | M1 的現況 | M2 要接上的事 |
|---|---|---|
| `state/source-freshness.json` | 各來源上次保留項目與首次出現時間,M1 暫存(SPEC 0.7.11) | 併入 `history.json` 的來源新鮮度;舊檔遷移後刪除 |
| `collector/replay.py` | 最小版:以 `--base-ref` 比對固定資料的判定差異,`transitionStatus` 與 KPI 鍵列為 M2(檔頭) | 以封存為輸入、輸出逐筆差異報告(AC-C02) |
| `collector/pipeline.py` 主流程 | 讀上一輪 `latest.json`(`read_previous`),但只用來回填無日期項目的日期(S-6);屬 M2 的頂層欄位輸出有效但為空的結構(檔頭) | 用上一輪與封存判定升降級、`NEW`、KEV 勒索旗標翻轉,並填入那些頂層欄位 |
| `collector/write_gate.py` | 所有寫檔的唯一出口(遮蔽先於寫入) | 封存、歷史也必須經它寫出 |
| `collector/confirmations.py` 的 id 別名 | 以舊 id 命中時提醒改用現行 id(`IdAliasTest`) | 宣稱 id 正規化變更時同步遷移(INV-26、INV-32) |
| `docs/app.js` 的 `VIEWS` | 加一筆分頁即自動納入整頁安全測試 | 群組分頁(AC-W) |
| 監控名單 `collector/watchlist.json` | 固定一份 | 可設定的名單與 KPI 群組(AC-W) |

### 9.4 開工前要擁有者決定的事

- 舊庫要持續運作到何時(影響 L1-01 回放的輸入是否還會增加;舊庫排程已於 2026-11-16 恢復,L1-11)。
- 可設定群組的設定檔放哪裡、誰能改(私有 `state/` 或儲存庫內的設定檔,經拉取請求)。

## 附錄 A:逐項結果

「類型」取自 SPEC §13(U 單元、I 整合、E 端到端、M 人工);不變式沒有類型,記「—」。測試路徑都在 `tests/` 下。

### A.1 不變式(§12.1 判定與稽核)

| 代號 | 內容 | 類型 | 結果 | 證據 |
|---|---|---|---|---|
| INV-01 | 優先序依固定順序、首個命中即定案;每個項目有屬於規則表的 `priorityRule` | — | 通過 | `test_priority.py:InvariantTest.test_inv_01_every_item_gets_exactly_one_rule_from_the_table`;`test_rules_golden.py:Inv01PropertyTest.test_every_item_gets_one_priority_rule_from_table`、`test_odd_inputs_still_get_a_rule` |
| INV-02 | 升 P0 只有 `R-KEV-RANSOM`、`R-WATCH-RANSOM-CONFIRMED` 兩條路 | — | 通過 | `test_priority.py:InvariantTest.test_inv_02_p0_has_only_two_entrances` |
| INV-03 | `independentConfirmation` 只能由確認清單設定 | — | 通過 | `test_confirmations.py:SingleSourceOfConfirmationTest`(`test_no_other_module_writes_the_confirmation_fields`、`test_the_judgment_layer_never_sets_confirmation_fields` 等 5 項);`test_priority.py:InvariantTest.test_priority_module_never_sets_the_confirmation_fields` |
| INV-04 | leak-site／媒體轉述宣稱獨立確認前 ≤ P1、不計遭駭 KPI、只計 `unverified` | — | 通過(含延後部分) | `test_priority.py:InvariantTest.test_inv_04_and_06_unconfirmed_claims_and_incidents_are_never_p0`、`test_unverified_leak_claims_are_at_most_p1_through_the_whole_pipeline`;`test_pipeline.py:RoundTest.test_community_row_counts_the_unverified_claims`(KPI 屬 M2);**延後部分 → M2:KPI 只計 `unverified`(KPI 屬 M2)** |
| INV-05 | 雙聚合器交叉可信度上限 3,不得評 1 | — | 通過 | `test_admiralty.py:InvariantTest.test_inv_05_corroboration_alone_never_reaches_one`;`test_ransom_aggregators.py:CrossRoundTest.test_same_claim_from_both_is_rated_credibility_three_not_one` |
| INV-06 | 官方通告或媒體報導本身不構成獨立確認;無確認條目時 ≤ P1 | — | 通過 | `test_priority.py:InvariantTest.test_inv_04_and_06_unconfirmed_claims_and_incidents_are_never_p0`、`MediaAndOfficialTest.test_ac_r12_an_official_advisory_alone_is_never_a_confirmation` |
| INV-07 | 確認條目須有 `evidence_type`＋`evidence_urls`;`company` 須有效 `confirmed_at`;撤回保留、缺欄標 `auditIncomplete` | — | 通過 | `test_confirmations.py:RowValidationTest`(12 項,如 `test_company_without_a_valid_confirmed_at_is_rejected_even_with_a_group`);`test_missing_audit_fields_mark_audit_incomplete_and_warn`、`test_retractions_are_kept_but_never_confirm` |
| INV-08 | 確認狀態每輪重新導出,撤回後不殘留 | — | 通過 | `test_confirmations.py:RederiveEveryRoundTest`(`test_retracting_a_confirmation_removes_it_next_round`、`test_stale_confirmation_fields_are_cleared_before_deriving` 等 5 項) |
| INV-09 | `vuln` 不觸發 `R-WATCH-HIT`、不升 P0、不計遭駭 KPI | — | 通過 | `test_priority.py:InvariantTest.test_inv_09_vulnerability_advisories_never_take_the_incident_paths`、`MediaAndOfficialTest.test_a_vulnerability_advisory_never_triggers_watch_hit` |
| INV-10 | 可信度看本則主張、可靠度看來源類型,兩軸各有書面理由 | — | 通過 | `test_admiralty.py:CredibilityOrderTest.test_credibility_is_independent_of_the_source_grade`、`test_the_two_axes_take_separate_inputs`;`SourceReliabilityTest.test_reliability_is_independent_of_the_content` |
| INV-11 | `confidence` 恆由可信度導出(≤2/3/≥4) | — | 通過 | `test_admiralty.py:InvariantTest.test_inv_11_confidence_always_follows_the_credibility`、`test_confidence_function_boundaries` |
| INV-12 | 受害歸屬只認標題點名;順帶提及不入 KPI／確認;leak-site 簡介不比對 | — | 通過(含延後部分) | `test_explain.py:ExplainTest.test_a_company_only_mentioned_in_the_summary_is_not_the_victim`;`test_judgment.py:AttributionTest`(檔頭,`test_summary_mention_is_not_the_victim_ac_r13`、`test_leak_site_description_never_matches_ac_r14`);`test_watchlist.py`(檔頭);**延後部分 → M2:歷史受害公司的重判** |
| INV-13 | 去重合併不增佐證;循環轉載不計;多方收錄不是獨立佐證 | — | 通過 | `test_darkweb_cross.py:NoInflationTest`(6 項);`test_pipeline.py:RoundTest.test_circular_reporting_adds_no_corroboration` |

### A.2 不變式(§12.3 發布與機密)

| 代號 | 內容 | 類型 | 結果 | 證據 |
|---|---|---|---|---|
| INV-40 | `docs/` 不得有非 `TLP:CLEAR` 標記,也不得與私有內容正規化後重疊 | — | 通過 | `test_public_gate.py:G3MarkingTest`、`G3EvasionTest`、`G4PrivateOverlapTest`、`G4ShortSecretTest` |
| INV-41 | 公開守門在提交前、發布前各跑一次;部署後再核對 | — | 通過 | 提交前:`test_collect_job.py:ExitCodeTest.test_a_clean_round_runs_the_gate_on_docs_with_both_private_dirs_and_passes`、`test_collect_workflow.py:CheckerCatchesViolationsTest.test_commit_before_gate_is_caught`;發布前:`test_deploy_workflow.py:CheckerCatchesViolationsTest.test_gate_step_cannot_be_removed`、`test_step_order_gate_then_verify_then_upload_then_deploy`、`test_publisher.py:GateBlocksPublishTest`;部署後:`test_verify_job_must_run_live_check`。(`test_public_gate.py` 檔頭有寫 INV-41,但只測守門本身)(代號於 #83 補標) |
| INV-42 | 公開 JSON 鍵名受白名單約束(`run-status.json`) | — | 通過 | `test_public_gate.py:G2KeyTest`(4 項);`test_pipeline.py:BuildRunStatusTest.test_keys_are_exactly_what_the_public_gate_allows` |
| INV-43 | 儲存庫須 Private,非 Private 即告警;Pages 來源須為 Actions | — | 通過(含延後部分) | `reports/m0-acceptance.md` §3.1(`gh api` 輸出 `private:true`、`build_type:workflow`);`test_m0_report.py` 只檢查報告列有此項。告警部分未實作(M3);**延後部分 → M3:非 Private 即告警(`repo-visibility` 看門狗)**;現況重取:`evidence/m1/platform-state.md` §1(`private: true`、Pages `build_type: workflow`、`public: true`) |
| INV-44 | 暗網個資與受害者名稱在寫入任何檔案前已遮蔽;遮罩可交叉比對 | — | 通過 | `test_write_gate.py:WriteGateBehaviourTest`、`SingleExitTest.test_project_has_no_other_write_path`;`test_pii_masking.py`(全檔);`test_pipeline.py:MaskingRoundTest`(區段註解) |
| INV-49 | 發布 job 權限只三項;收集、提交、PR 驗證拿不到部署權 | — | 通過 | `test_deploy_workflow.py:CheckerCatchesViolationsTest.test_extra_permission`、`test_missing_permission`、`test_wider_contents_permission`、`test_verify_job_must_be_read_only`;`test_collect_workflow.py:CheckerCatchesViolationsTest.test_permissions`;`test_pr_validation_workflow.py:CheckerCatchesViolationsTest.test_deploy_permission` |
| INV-50 | 確認清單或來源帳缺失／損毀時整輪中止 | — | 通過 | `test_confirmations.py:FailClosedTest`(`test_missing_file`、`test_not_json` 等);`test_source_ledger.py:…test_missing_files`;`test_pipeline.py:RoundTest.test_missing_or_corrupt_private_input_aborts_before_any_write`;`test_collect_job.py:ExitCodeTest.test_an_aborted_round_is_an_error_and_the_gate_is_skipped`(共 24 項) |
| INV-51 | 部署 artifact 恰為守門通過的 `docs/` 發布樹 | — | 通過 | `test_deploy_workflow.py:ArtifactScopeTest`、`SiteTreeTest.test_no_dotfiles_in_site_tree`;`test_publisher.py`(檔頭)`VerifyStagedArtifactTest` |
| INV-52 | 確認清單進入公開輸出的欄位僅限白名單 | — | 通過 | `test_confirmations.py:PublicWhitelistTest`(3 項)、`test_retraction_reason_never_reaches_the_item` |
| INV-53 | PR 驗證工作流程不得使用機密;測試只用固定資料 | — | 通過 | `test_pr_validation_workflow.py:CheckerCatchesViolationsTest.test_secret_usage`、`test_pull_request_target`、`test_workflow_run`;`test_workflow_hygiene.py`;`reports/m0-acceptance.md` §3.7 |
| INV-54 | 部署失敗不使資料提交失敗;下一輪重新部署完整樹;落後 18 小時告警 | — | 通過(含延後部分) | `test_commit_data.py:DeployTriggerTest.test_a_failed_deploy_trigger_is_only_a_warning`;`test_publisher.py:DeliveryFailureTest`、`PublishHappyPathTest.test_publish_is_idempotent_full_tree_each_time`。18 小時告警未實作(M3);**延後部分 → M3:站台超過 18 小時未更新的告警** |

### A.3 不變式(§12.5 工程)

| 代號 | 內容 | 類型 | 結果 | 證據 |
|---|---|---|---|---|
| INV-70 | 後端與測試只用標準函式庫;無相依宣告檔;前端測試只用 Node 內建模組 | — | 通過 | `test_http_fetch.py:StdlibOnlyTest`;`test_write_gate.py:StdlibOnlyTest`;`test_frontend.py:ZeroDependencyTest`;`test_publisher.py:LayeringTest.test_publisher_is_stdlib_only` |
| INV-71 | 規則表變更須遞增 `rulesVersion` 並附回放差異、還原方式、連帶影響;黃金檔涵蓋全部規則表且每列有探針 | — | 通過 | `test_rule_discipline.py`(全檔);`test_rules_golden.py`(全檔);`test_pr_body_check.py` |

### A.4 AC-R(§13.1 判定規則)

| 代號 | 內容 | 類型 | 結果 | 證據 |
|---|---|---|---|---|
| AC-R01 | KEV＋`kevRansom` → P0／`R-KEV-RANSOM` | U | 通過 | `test_priority.py:KevTest.test_ac_r01_kev_with_ransom_flag_is_p0`;`test_cisa_kev.py:RansomFlagTest.test_known_goes_to_p0_ransom_rule_ac_r01` |
| AC-R02 | KEV 無勒索旗標 → P1／`R-KEV` | U | 通過 | `test_priority.py:KevTest.test_ac_r02_kev_without_ransom_flag_is_p1`;`test_cisa_kev.py`;`frontend/app.test.js:Unknown 不被當成「未被勒索使用」(AC-R02)` |
| AC-R03 | 監控名單公司單聚合器宣稱無確認 → P1／`R-COMPANY-VERIFY`、D4 | U | 通過(含延後部分) | `test_priority.py:LeakSiteClaimTest.test_ac_r03_watchlist_company_single_tracker_is_company_verify`(KPI 部分屬 M2);**延後部分 → M2:KPI 計數** |
| AC-R04 | 同上兩聚合器 → 仍 P1、D3、不升 P0 | U | 通過(含延後部分) | `test_priority.py:LeakSiteClaimTest.test_ac_r04_two_trackers_still_p1_never_p0`;**延後部分 → M2:KPI 計數** |
| AC-R05 | 有效確認條目 → P0／`R-WATCH-RANSOM-CONFIRMED`、可信度 1;卡片顯示證據 | U/I | 通過 | `test_priority.py:LeakSiteClaimTest.test_ac_r05_a_valid_confirmation_lifts_it_to_p0`;前端(#82):`frontend/tabs.test.js:renderCard:確認證據每筆一行,含類型標籤、證據連結、台北日期與登錄者(AC-R05)`、`…缺值與異常資料`、S2 英文標籤;部署後截圖見 §4.4 |
| AC-R06 | 缺 `evidence_urls` → 拒絕套用並警示 | U | 通過 | `test_priority.py:LeakSiteClaimTest.test_ac_r06_r07_invalid_rows_are_not_applied`;`test_pipeline.py:MainTest.test_confirmation_warnings_go_to_stderr_but_not_to_run_status` |
| AC-R07 | `company` 條目缺 `confirmed_at` → 拒絕(加 `group` 也一樣) | U | 通過 | `test_priority.py:LeakSiteClaimTest.test_ac_r06_r07_invalid_rows_are_not_applied`;`test_confirmations.py:RowValidationTest.test_company_without_a_valid_confirmed_at_is_rejected_even_with_a_group` |
| AC-R08 | 確認時間窗外不命中;`group` 後窗 45 天 | U | 通過 | `test_priority.py:LeakSiteClaimTest.test_ac_r08_time_window` |
| AC-R09 | 產品／市場新聞不掛確認 | U | 通過 | `test_priority.py:MediaAndOfficialTest.test_ac_r09_product_news_never_takes_the_confirmation_path` |
| AC-R10 | 撤回 → 回 `R-COMPANY-VERIFY`;卡片顯示撤回;缺欄標 `auditIncomplete` | U | 通過(含延後部分) | `test_priority.py:LeakSiteClaimTest.test_ac_r10_retraction_returns_to_company_verify`;`test_confirmations.py:…test_missing_audit_fields_mark_audit_incomplete_and_warn`;`frontend/tabs.test.js:renderCard:撤回紀錄顯示一行「確認已撤回」與台北日期,不顯示原因`(歷史 KPI 屬 M2);**延後部分 → M2:歷史 KPI 不再留在 P0** |
| AC-R11 | 媒體轉述宣稱 → P1／`R-COMPANY-VERIFY`、`unverified` | U | 通過 | `test_priority.py:MediaAndOfficialTest.test_ac_r11_a_media_claim_without_confirmation_is_company_verify`;`test_judgment.py:ClaimJudgmentTest.test_media_claim_is_recognised_ac_r11`;`test_claims.py:NewsClaimTest.test_attacker_claim_naming_a_watchlist_company_ac_r11` |
| AC-R12 | 官方通告描述監控名單公司遭勒索、無確認 → P1／`R-WATCH-HIT` | U | 通過 | `test_priority.py:MediaAndOfficialTest.test_ac_r12_an_official_advisory_alone_is_never_a_confirmation` |
| AC-R13 | 摘要順帶提及者不算受害公司 | U | 通過(含延後部分) | `test_priority.py:MediaAndOfficialTest.test_ac_r13_only_the_named_victim_counts`;`test_judgment.py:AttributionTest.test_summary_mention_is_not_the_victim_ac_r13`;`test_explain.py`;**延後部分 → M2:重判封存副本** |
| AC-R14 | leak-site 簡介列出的客戶不命中監控名單 | U | 通過 | `test_priority.py:LeakSiteClaimTest.test_ac_r14_a_victim_profile_listing_customers_is_not_a_watchlist_hit`;`test_judgment.py:AttributionTest.test_leak_site_description_never_matches_ac_r14` |
| AC-R15 | 非 KEV、非 unverified、`epss=0.6` → P2／`R-EPSS-HIGH` | U | 通過 | `test_priority.py:VulnerabilityAndResearchTest.test_ac_r15_and_r31_epss_boundary` |
| AC-R16 | unverified＋`epss=0.9` → P3／`R-UNVERIFIED` | U | 通過 | `test_priority.py:VulnerabilityAndResearchTest.test_ac_r16_unverified_comes_before_epss` |
| AC-R17 | `cvss=9.5`＋邊界片語 → P2／`R-CVSS-EDGE` | U | 通過 | `test_priority.py:VulnerabilityAndResearchTest.test_ac_r17_and_r32_cvss_edge_boundary` |
| AC-R18 | twcert 漏洞 `cvss=9.1` → `R-TVN-CRITICAL` | U | 通過 | `test_priority.py:…test_ac_r18_r19_and_r33_tvn_critical`;`test_twcert.py:JudgedTest.test_critical_tvn_from_the_page_lands_on_r_tvn_critical` |
| AC-R19 | twcert `cvss=7.0` 不得 `R-TVN-CRITICAL` | U | 通過 | `test_priority.py:…test_ac_r18_r19_and_r33_tvn_critical`;`test_twcert.py:JudgedTest.test_tvn_below_nine_is_not_r_tvn_critical` |
| AC-R20 | `cisa_ics` → `R-OT-ADVISORY`;`research_*` 維持 `R-RESEARCH` | U | 通過 | `test_priority.py:VulnerabilityAndResearchTest.test_ac_r20_and_r34_ot_advisory` |
| AC-R21 | `twcert_news` 轉載 CISA 指引 → 非臺灣內容、`twLevel=低` | U | 通過 | `test_priority.py:…test_ac_r21_reprinted_guidance_is_not_taiwan_content`;`test_twcert.py:JudgedTest.test_syndicated_cisa_ransomware_guidance_is_not_escalated`;`test_sop_assessment.py:TwLevelTest.test_ac_r21_reprinted_guidance_is_low` |
| AC-R22 | 監控名單路由器廠商產品漏洞 → `R-WATCH-VULN` | U | 通過 | `test_priority.py:…test_ac_r22_and_r23_watchlist_vendor_product_vulnerabilities` |
| AC-R23 | 「Thousands of ASUS routers hacked」→ 產品層級 `vuln` | U | 通過 | 同上;另 `test_judgment.py:VulnTagTest.test_product_level_compromise_is_treated_like_a_vulnerability`(語意) |
| AC-R24 | 「仁寶遭駭客利用 VPN 漏洞入侵」不標 `vuln`、計入 KPI、重判後仍成立 | U | 通過(含延後部分) | `test_priority.py:…test_ac_r24_a_named_victim_is_not_downgraded_to_a_vulnerability`;`test_judgment.py:VulnTagTest.test_breach_report_naming_the_exploited_flaw_stays_an_incident`、`StripDerivedTagsTest.test_rejudging_does_not_keep_a_stale_vuln_tag`(KPI／封存屬 M2);**延後部分 → M2:歷史與 KPI 部分** |
| AC-R25 | 其餘研究文章 → P3／`R-RESEARCH` | U | 通過 | `test_priority.py:VulnerabilityAndResearchTest.test_ac_r25_other_research_articles` |
| AC-R26 | 遍歷全部規則:恆有且僅有一個屬於規則表的 `priorityRule`(屬性測試) | U | 通過 | `test_priority.py:InvariantTest.test_inv_01_every_item_gets_exactly_one_rule_from_the_table`;`test_rules_golden.py:Inv01PropertyTest.test_every_item_gets_one_priority_rule_from_table`、`test_odd_inputs_still_get_a_rule`(代號於 #83 補標) |
| AC-R27 | 非 KEV 的 EUVD `exploited` → P1／`R-EXPLOITED-AUTH`、A1 | U | 通過 | `test_priority.py:KevTest.test_exploited_is_p1_and_kev_wins_over_it`;`test_admiralty.py:SpecCasesTest.test_exploited_euvd`(`VulnerabilityAndResearchTest` 類別 docstring 雖列 R27,但該類別內沒有 R27 的測試)(代號於 #83 補標) |
| AC-R28 | 臺灣勒索新聞未命中名單 → P2／`R-TW-RANSOM-CONTEXT` | U | 通過 | `test_priority.py:VulnerabilityAndResearchTest.test_ac_r28_taiwan_ransomware_news_without_a_watchlist_hit` |
| AC-R29 | 官方通告＋有效確認 → P0／`R-WATCH-RANSOM-CONFIRMED` | U | 通過 | `test_priority.py:MediaAndOfficialTest.test_ac_r29_an_official_advisory_with_a_confirmation_is_p0` |
| AC-R30 | 媒體轉述宣稱＋有效確認 → P0 | U | 通過 | `test_priority.py:MediaAndOfficialTest.test_ac_r30_a_media_claim_with_a_confirmation_is_p0` |
| AC-R31 | `epss` 0.5／0.49 邊界 | U | 通過 | `test_priority.py:VulnerabilityAndResearchTest.test_ac_r15_and_r31_epss_boundary` |
| AC-R32 | `cvss` 9.0／8.9＋邊界關鍵字 | U | 通過 | `test_priority.py:VulnerabilityAndResearchTest.test_ac_r17_and_r32_cvss_edge_boundary` |
| AC-R33 | twcert `cvss` 9.0／8.9 | U | 通過 | `test_priority.py:VulnerabilityAndResearchTest.test_ac_r18_r19_and_r33_tvn_critical` |
| AC-R34 | OT 標籤 tier 2／3／4 與 credible OT 研究 | U | 通過 | `test_priority.py:VulnerabilityAndResearchTest.test_ac_r20_and_r34_ot_advisory` |
| AC-R35 | 確認時間窗兩端含端點,多 1 秒不命中 | U | 通過 | `test_confirmations.py:MatchingTest.test_window_edges_to_the_second_ac_r35` |

### A.5 AC-N(§13.1 處置對映)

| 代號 | 內容 | 類型 | 結果 | 證據 |
|---|---|---|---|---|
| AC-N01 | ThreatFox `c2HighConfidence=3` → T-06、SOC L2、24h | U | 通過 | `test_sop_assessment.py:SopCasesTest.test_ac_n01_threatfox_with_high_confidence_c2_is_t06` |
| AC-N02 | ThreatFox `c2HighConfidence=0` → T-04 | U | 通過 | `test_sop_assessment.py:SopCasesTest.test_ac_n02_threatfox_without_high_confidence_c2_is_t04` |
| AC-N03 | OTX 彙總卡未命中名單 → T-04 | U | 通過 | `test_sop_assessment.py:SopCasesTest.test_ac_n03_otx_summary_card_is_t04` |
| AC-N04 | OTX Pulse 命中名單 → T-05 不是 T-04 | U | 通過 | `test_sop_assessment.py:SopCasesTest.test_ac_n04_an_otx_pulse_naming_a_watchlist_company_is_t05_not_t04` |
| AC-N05 | `credential` 標籤 → T-03、SOC／IAM、4h | U | 通過 | `test_sop_assessment.py:SopCasesTest.test_ac_n05_credential_tag_is_t03` |
| AC-N06 | T-07、T-08 永不指派;恰一個處置代號(屬性測試) | U | 通過 | `test_sop_assessment.py:SopPropertyTest.test_ac_n06_every_input_gets_exactly_one_code_from_appendix_f_and_never_a_reserved_one` |
| AC-N07 | 無 `iocStats` 的舊 ThreatFox 卡 → T-04、不崩潰 | U | 通過 | `test_sop_assessment.py:SopCasesTest.test_ac_n07_old_threatfox_cards_without_ioc_stats_do_not_crash` |
| AC-N08 | T-04／T-06 項目 `assessment.action`＝「建議納入日報」 | U | 通過 | `test_sop_assessment.py:AssessmentFieldsTest.test_ac_n08_ioc_cards_are_suggested_for_the_daily_report` |

### A.6 AC-A(§13.2 Admiralty)

| 代號 | 內容 | 類型 | 結果 | 證據 |
|---|---|---|---|---|
| AC-A01 | 無網址且摘要 < 10 字 → F6 | U | 通過 | `test_admiralty.py:ShortCircuitTest.test_ac_a01_no_url_and_short_summary_is_f6` |
| AC-A02 | KEV → A1、confirmed | U | 通過 | `test_admiralty.py:SpecCasesTest.test_ac_a02_kev` |
| AC-A03 | twcert 漏洞公告 → A2 | U | 通過 | `test_admiralty.py:SpecCasesTest.test_ac_a03_twcert_advisory`;`test_twcert.py:JudgedTest.test_critical_tvn_from_the_page_lands_on_r_tvn_critical` |
| AC-A04 | `twcert_news` 可靠度 C | U | 通過 | `test_admiralty.py:SpecCasesTest.test_ac_a04_twcert_news_is_graded_apart`、`SourceReliabilityTest.test_the_row_order_decides_overlaps` |
| AC-A05 | 專業媒體單一來源 → B3 | U | 通過 | `test_admiralty.py:SpecCasesTest.test_ac_a05_trade_media_single_source` |
| AC-A06 | 二手轉載(`news_reuters`)→ 可靠度 C | U | 通過 | `test_admiralty.py:SpecCasesTest.test_ac_a06_second_hand_reprint` |
| AC-A07 | 兩家媒體同事件 → 仍評 3 | U | 通過 | `test_admiralty.py:SpecCasesTest.test_ac_a07_two_outlets_still_three` |
| AC-A08 | threatfox／otx → B、3 | U | 通過 | `test_admiralty.py:SpecCasesTest.test_ac_a08_machine_feeds` |
| AC-A09 | 來源帳人工 B＋理由 → 採 B | U | 通過 | `test_admiralty.py:LedgerTest.test_ac_a09_manual_override_with_basis` |
| AC-A10 | 只有高可用率 → 不調整 | U | 通過(含延後部分) | `test_admiralty.py:LedgerTest.test_ac_a10_high_availability_never_changes_the_grade`;**延後部分 → M3:自動欄位 `runs_observed` 的計算(§15.1 M3「來源帳自動欄位」)** |
| AC-A11 | 每項 `admiraltyBasis` 含兩軸中英文理由 | U | 通過 | `test_admiralty.py:InvariantTest.test_every_item_carries_written_reasons_for_both_axes_in_both_languages` |
| AC-A12 | 來源帳人工檔與自動檔互不覆蓋;有效確認數＝自動＋調整 | I | 通過(含延後部分) | `test_admiralty.py:LedgerTest.test_ac_a12_effective_confirmations_combine_both_files`;**延後部分 → M3:自動檔寫入端與兩檔同時寫入的整合驗證** |
| AC-A13 | 國別矛盾 → 可信度 5、P3／`R-UNVERIFIED`、不貼 taiwan | U | 通過 | `test_admiralty.py:CountryConflictTest.test_ac_a13_country_conflict_is_five`;`test_sop_assessment.py:AssessmentFieldsTest.test_ac_a13_country_conflict_lands_on_p3_unverified` |
| AC-A14 | 國別矛盾但命中名單 → 不適用,走 `R-COMPANY-VERIFY` | U | 通過 | `test_admiralty.py:CountryConflictTest.test_ac_a14_watchlist_hit_is_not_a_conflict`;`test_sop_assessment.py:…test_ac_a14_watchlist_hit_follows_the_company_verify_rule` |
| AC-A15 | 國別矛盾但已獨立確認 → 可信度 1 | U | 通過 | `test_admiralty.py:CountryConflictTest.test_ac_a15_independent_confirmation_wins` |
| AC-A16 | 國別矛盾＋雙聚合器 → 仍評 5 | U | 通過 | `test_admiralty.py:CountryConflictTest.test_ac_a16_two_trackers_do_not_rescue_it` |
| AC-A17 | 國別矛盾的 assessment(twLevel 無、未核實、需交叉驗證) | U | 通過 | `test_sop_assessment.py:AssessmentFieldsTest.test_ac_a17_country_conflict_assessment` |

### A.7 AC-P(§13.7 隱私與發布)

| 代號 | 內容 | 類型 | 結果 | 證據 |
|---|---|---|---|---|
| AC-P01 | 暗網 email／電話／`.corp`／私有 IP 全遮蔽含短雜湊;可交叉比對 | U | 通過 | `test_pii_masking.py:CrossMatchTest`(4 項)、`MaskKindsTest`;`test_pipeline.py:MaskingRoundTest.test_a_watchlisted_claim_on_both_aggregators_lands_masked_and_still_a_hit` |
| AC-P02 | 既有封存／上一輪／歷史含未遮蔽個資,下次收集自動清理 | I | **延後** | 沒有測試斷言「上一輪 `latest.json` 的未遮蔽內容被清理」;封存、歷史屬 M2;**延後到 M2:封存與歷史的自動清理(M1 只有上一輪 `latest.json`)** |
| AC-P03 | `docs/` 放 `TLP:AMBER` 各種跳脫／同形字寫法 → 守門失敗 | U | 通過 | `test_public_gate.py:G3EvasionTest`、`G3MarkingTest`、`HomoglyphTableTest`(11 項) |
| AC-P04 | `docs/` 與私有內容位元組相同或正規化後重疊 → 失敗 | U | 通過 | `test_public_gate.py:G4PrivateOverlapTest`(13 項) |
| AC-P05 | `run-status.json` 白名單外鍵名 → 失敗 | U | 通過 | `test_public_gate.py:G2KeyTest.test_unknown_key_fails` 等 4 項 |
| AC-P06 | 私有庫改 Public → 看門狗開 `repo-visibility` 單 | M | **延後** | 看門狗未實作(M3);`reports/m0-acceptance.md` §3.1 只證明目前為 Private;**延後到 M3:`repo-visibility` 看門狗** |
| AC-P07 | 公開守門失敗 → 不得提交、不得部署 | I | 通過 | `test_collect_job.py:ExitCodeTest.test_each_gate_finding_is_an_error_line_and_the_job_fails`;`test_collect_workflow.py:CheckerCatchesViolationsTest.test_commit_before_gate_is_caught`;`test_publisher.py:GateBlocksPublishTest`(6 項);舊庫票 22 勾選註記;線上探針階段 D(`evidence/m1/probe.md`):`docs/` 內含 `TLP:AMBER` → `test` 紅、合併 `405`(代號於 #83 補標) |
| AC-P08 | 直推、強制推送、刪除 `main` 被規則集拒絕(`GH013`) | M | 通過(人工簽核,見 §5) | `reports/evidence/inv45-direct-push-probe.md`(直推、刪除、強制推送三實驗);`reports/m0-acceptance.md` §3.4;`test_m0_report.py:…test_inv45_evidence_file_exists_and_covers_the_three_attempts` 只檢查證據檔;現況重取:`evidence/m1/platform-state.md` §2(`main` 只受 `26299446`,`current_user_can_bypass: pull_requests_only`,與定義檔逐欄位相同) |
| AC-P09 | 驗證期間分支被改動 → `--match-head-commit` 拒絕合併 | I | 通過 | `test_commit_data.py:RetryTest.test_a_rejected_merge_is_retried_after_realigning_and_revalidating` |
| AC-P10 | 受害者名稱不同寫法換成同一遮罩;標題摘要同換;冪等;網址不含名稱 | U | 通過 | `test_pipeline.py:MaskingRoundTest.test_a_watchlisted_claim_on_both_aggregators_lands_masked_and_still_a_hit`(註解);語意補充 `test_pii_masking.py:VictimNameMaskTest`、`VictimNameInOtherFieldsTest.test_name_removed_from_every_field` |
| AC-P11 | 遮蔽後仍判定命中;落地檔案找不到原名;未命中者簡介不落地 | I | 通過 | 同上;`test_pipeline.py:MaskingRoundTest.test_an_unwatched_victim_profile_never_lands` |
| AC-P12 | 管理員旁路合併紅燈 PR、留 `result: bypass` 紀錄、分支自動刪除 | M | 通過(人工簽核,見 §5) | `reports/evidence/l02-pull-request-bypass-probe.md`;`reports/emergency-runbook.md`;`test_m0_report.py:…test_l02_bypass_probe_evidence_covers_each_claim` 只檢查證據檔;現況重取:`evidence/m1/platform-state.md` §2(旁路模式 `pull_request`) |
| AC-P13 | 未命中暗網簡介寫出為空字串;命中者保留但遮蔽 | U | 通過 | `test_pii_masking.py:UnmatchedSummaryTest`(5 項) |
| AC-P14 | 確認清單登錄並命中 → `docs/` 通過守門;`match` 未知鍵值出現則失敗 | I | 通過 | `test_pipeline.py:PublicGateRoundTest.test_confirmations_that_hit_still_pass_the_gate`;`test_public_gate.py:G4ConfirmationMatchTest`(3 項) |

### A.8 AC-G(§13.7 發布與機密)

| 代號 | 內容 | 類型 | 結果 | 證據 |
|---|---|---|---|---|
| AC-G01 | 確認清單缺失／損毀 → 中止、不寫、不提交、不發布;開 `collector-failure` 單 | I | 通過(含延後部分) | `test_confirmations.py:FailClosedTest.test_missing_file`、`test_not_json`;`test_pipeline.py:RoundTest.test_missing_or_corrupt_private_input_aborts_before_any_write`、`MainTest.test_abort_exits_2_without_writing`;`test_collect_job.py:ExitCodeTest.test_an_aborted_round_is_an_error_and_the_gate_is_skipped`;舊庫票 08 勾選。**開單未實作(M3)**;**延後部分 → M3:開 `collector-failure` 單**(代號於 #83 補標) |
| AC-G02 | 部署 artifact 只有 `docs/` 發布樹 | I | 通過 | `test_publisher.py:PublishHappyPathTest.test_empty_content_passes_and_is_staged_exactly`;`test_deploy_workflow.py:CheckerCatchesViolationsTest.test_artifact_path_must_be_the_staged_dir`、`ArtifactScopeTest`、`SiteTreeTest.test_site_tree_has_the_expected_shape`;線上:`reports/m0-acceptance.md` §3.1(`/SPEC.md` 等皆 404) |
| AC-G03 | 公開輸出出現確認清單 `note` → 守門失敗 | U | 通過 | `test_public_gate.py:G4PrivateOverlapTest.test_note_text_anywhere_fails`、`test_note_text_with_unicode_escapes_fails`、`test_url_encoded_note_in_a_link_fails`;`test_confirmations.py:PublicWhitelistTest.test_the_public_gate_catches_a_leaked_note_in_docs` |
| AC-G04 | 分支 PR 的驗證拿不到機密與部署權,固定資料全數通過 | M | 通過(人工簽核,見 §5) | 靜態:`test_pr_validation_workflow.py:CheckerCatchesViolationsTest.test_secret_usage`、`test_deploy_permission`、`test_job_permissions_must_be_exactly_contents_read`、`test_environment`;`reports/m0-acceptance.md` §3.7。仍需人工簽核(實際 PR 執行紀錄);線上探針 PR #84 的 5 次 `pull_request` 驗證(`evidence/m1/probe.md`)都在無機密的 job 執行(代號於 #83 補標) |
| AC-G05 | 發布 job 權限僅三項、無跨庫憑證;其他 job 無部署權 | I | 通過 | `test_deploy_workflow.py:CheckerCatchesViolationsTest.test_extra_permission`、`test_missing_permission`、`test_default_permissions_must_be_empty`、`test_secret_usage`;`HeartbeatMutationTest.test_deploy_job_must_not_use_secrets`;`test_collect_workflow.py:…test_permissions`;`test_pr_validation_workflow.py:…test_deploy_permission`(代號於 #83 補標) |
| AC-G06 | 發布連續失敗:資料提交不受影響;18 小時告警;恢復後部署完整樹 | I | 通過(含延後部分) | `test_commit_data.py:DeployTriggerTest.test_a_failed_deploy_trigger_is_only_a_warning`;`test_publisher.py:PublishHappyPathTest.test_publish_is_idempotent_full_tree_each_time`;舊庫票 24 勾選(「AC-G06 的資料面」)。**18 小時告警未實作(M3)**;**延後部分 → M3:18 小時未更新告警**;線上:2026-11-14 08:42 那輪部署失敗、資料 PR 照常合併,下一輪部署完整樹蓋過(§4.2)(代號於 #83 補標) |
| AC-G07 | 未命中的確認條目寫入診斷檔、開 `confirmation-review` 單;`docs/` 不含 | I | 通過(含延後部分) | `test_pipeline.py:PublicGateRoundTest.test_an_unmatched_confirmation_stays_in_private_diagnostics`;`test_confirmations.py:DiagnosticsTest.test_refuses_to_write_inside_docs`。**開單未實作(M3)**;**延後部分 → M3:開 `confirmation-review` 單** |
| AC-G08 | 卡片的確認資訊只顯示白名單欄位 | U | 通過 | `test_confirmations.py:PublicWhitelistTest.test_derived_fields_have_exactly_the_whitelisted_keys`、`test_private_values_never_reach_the_item`;`frontend/tabs.test.js:renderCard:撤回紀錄顯示一行「確認已撤回」與台北日期,不顯示原因`;舊庫票 08 勾選;前端(#82):`frontend/tabs.test.js:renderCard:確認證據只畫 §10.4 白名單欄位,混入的私有欄位不出現(AC-G08,第 30 張 S3)` |
| AC-G09 | 首次資料提交前已遮蔽;遮蔽拋例外者丟棄並警示 | I | 通過 | `test_pipeline.py:MaskingRoundTest.test_an_unwatched_victim_profile_never_lands`、`test_an_item_that_cannot_be_masked_is_not_counted_anywhere`;`test_write_gate.py:WriteGateBehaviourTest.test_mask_failure_drops_item_and_reports` |
| AC-G10 | artifact 上傳前與守門通過的樹逐檔相同,否則不上傳 | I | 通過 | `test_publisher.py:VerifyStagedArtifactTest`(7 項)、`CliTest.test_verify_fails_when_artifact_differs`;`test_deploy_workflow.py:…test_pre_upload_verification_cannot_be_removed` |
| AC-G11 | Pages 來源改非 Actions 或庫改 Public → `ruleset-drift`／`repo-visibility` 告警 | M | **延後** | 看門狗未實作(M3 明列);**延後到 M3:`ruleset-drift`/`repo-visibility` 告警** |
| AC-G12 | 發布後公開站台 `generatedAt` 一致;逾 10 分鐘只警示 | I | 通過 | `test_publisher.py:AwaitLiveTest`(8 項,如 `test_cli_timeout_is_warning_only_and_exit_zero`);線上:`reports/m1-06-tracer-live.md`、`reports/evidence/m1-06-live-vs-repo-hashes.md` |
| AC-G13 | 撤回原因不進 `docs/`,短原因整值也擋 | U | 通過 | `test_pipeline.py:PublicGateRoundTest.test_a_retraction_with_a_short_reason_passes_and_the_reason_stays_private`;`test_public_gate.py:G4ShortSecretTest.test_a_short_retracted_reason_as_a_whole_value_fails`、`G4PrivateOverlapTest.test_retracted_reason_fails` |

### A.9 AC-Z(§13.12 零相依)

| 代號 | 內容 | 類型 | 結果 | 證據 |
|---|---|---|---|---|
| AC-Z01 | 後端與測試只 import 標準函式庫;無相依宣告檔 | U | 通過 | `test_http_fetch.py:StdlibOnlyTest.test_imports_are_stdlib_or_local`、`test_no_dependency_manifests` |
| AC-Z02 | 前端測試只用 Node 內建模組,無 `package.json` | U | 通過 | `test_frontend.py:ZeroDependencyTest`(4 項) |
| AC-Z03 | feed 解析器遇畸形 XML、非法字元、超大回應、DTD 不崩潰不外洩 | U | 通過 | `test_feed_parser.py:HostileInputTest`(`test_dtd_and_entities_rejected_without_leaking`、`test_oversize`、`test_illegal_characters_repaired`、`test_random_garbage_never_raises_anything_but_feed_error` 等 12 項) |
| AC-Z04 | 日期解析各式格式皆帶時區;未來日期不採信 | U | 通過 | `test_dates.py:FormatsTest.test_every_format_gives_aware_utc`、`NoDateTest.test_future_not_trusted`、`NaiveTimezoneTest` |

### A.10 AC-C(§13.13 規則變更紀律)

| 代號 | 內容 | 類型 | 結果 | 證據 |
|---|---|---|---|---|
| AC-C01 | 判定層 PR 缺「還原方式」或「連帶影響的項目」→ 檢查失敗 | I | 通過 | `test_pr_body_check.py:SectionsTest.test_each_missing_section_is_named`、`BodyCliTest.test_a_missing_section_fails`;`test_pr_validation_workflow.py:RealWorkflowTest.test_the_rule_discipline_checks_run_inside_the_required_job_only_for_pull_requests` |
| AC-C03 | 規則表序列化與黃金檔不同或版本不等 → 失敗 | U | 通過 | `test_rules_golden.py`(檔頭)`ConfirmationProbeTest.test_swapped_cases_are_caught_by_content_comparison` 等 |
| AC-C04 | `latest.json` 頂層含 `rulesVersion` 且等於常數 | U | 通過 | `test_rules_golden.py:LatestJsonVersionTest.test_with_rules_version`;`test_committed_data.py` |
| AC-C05 | 黃金檔每列 `probe` 輸出等於 `result`,落在其他列也失敗 | U | 通過 | `test_rules_golden.py:AdmiraltyProbeTest.test_every_admiralty_probe_lands_on_its_own_row` 等 17 項 |
| AC-C06 | 黃金檔每列有探針;反例符合 `expect` | U | 通過 | `test_rules_golden.py:AdmiraltyProbeTest.test_every_admiralty_row_is_probed_and_members_cover_the_code_sets` 等 7 項 |
| AC-C07 | 黃金檔頂層七節齊全 | U | 通過 | `test_rules_golden.py:GoldenFileTest.test_golden_has_all_seven_sections_and_top_level_keys` |
| AC-C08 | 黃金檔內容改但版本未遞增,或空遞增 → CI 失敗 | I | 通過 | `test_rule_discipline.py:VersionProblemsTest.test_content_change_without_a_bump_fails`、`test_a_bump_without_any_content_change_is_an_empty_bump`、`GoldenCliTest`(9 項);CI:`validate-methodology.yml` 步驟「Golden file version discipline (AC-C08)」 |
| AC-C09 | PR 附的回放差異筆數不等於工具輸出 → 失敗 | I | 通過 | `test_pr_body_check.py:CountLineTest.test_mismatch_names_both_numbers`、`test_missing_line_is_a_problem`、`BodyCliTest.test_a_wrong_count_fails_and_says_what_the_tool_found`;CI 步驟「Rule-change PR body (AC-C01, AC-C09)」 |

### A.11 AC-S(§13.4 核心來源)

| 代號 | 內容 | 類型 | 結果 | 證據 |
|---|---|---|---|---|
| AC-S01 | 主網址回 HTML、備援正常 → 用備援並註明、`ok` | I | 通過 | `test_cisa_kev.py:FallbackTest.test_every_official_failure_switches_to_mirror_with_a_note_ac_s01`;`test_source_contract.py`;`test_http_fetch.py:HtmlDetectionTest` |
| AC-S02 | 主備都失敗 → `error`、其他來源不受影響 | I | 通過 | `test_cisa_kev.py:FallbackTest.test_error_only_when_both_fail_ac_s02`;`test_ransomlook.py:FailureTest.test_a_fetch_exception_is_an_error_and_other_sources_are_unaffected`;`test_source_contract.py` |
| AC-S03 | feed 含 DOCTYPE／ENTITY → 拒絕 | U | 通過 | `test_feed_parser.py:HostileInputTest.test_dtd_and_entities_rejected_without_leaking`、`test_doctype_text_inside_content_is_not_a_dtd` |
| AC-S04 | 200 列但無可解析日期 → 視為失敗 | U | 通過 | `test_cisa_kev.py:FallbackTest.test_no_parseable_dates_is_a_failure_not_a_silent_empty_ac_s04`;`test_ransomlook.py:FailureTest`;`test_source_contract.py` |
| AC-S05 | 原始 > 0、保留 0,連續超過門檻 → 「已 N 天無新資料」、`criticalStale` | U | 通過 | `test_source_contract.py:StaleTest.test_ok_with_zero_kept_for_longer_than_threshold_is_stale_ac_s05`;`test_pipeline.py:AcrossRoundsTest.test_freshness_is_remembered_so_a_quiet_kev_becomes_critical_stale` |
| AC-S07 | 帶認證請求遇跨來源重新導向 → 不轉送認證標頭 | U | 通過 | `test_http_fetch.py:AuthRedirectTest.test_auth_dropped_on_cross_origin_redirect`、`test_cookie_also_dropped_cross_origin` |
| AC-S08 | 超過 9 分鐘預算 → 截止、標降級、保留已完成資料 | I | 通過 | `test_source_contract.py:RunBudgetTest.test_run_stops_at_540_and_marks_degraded_ac_s08` |
| AC-S09 | 回應 > 10 MB → 拒收並記錄 | U | 通過 | `test_http_fetch.py:SizeLimitTest`(5 項)、`BasicsTest.test_limit_constant_is_10mb` |
| AC-S10 | 無日期項目連續多輪出現 → 日期穩定 | I | 通過 | `test_pipeline.py:AcrossRoundsTest.test_undated_item_keeps_its_first_seen_date_across_rounds`、`PrepareItemsTest.test_undated_item_takes_the_earliest_known_date_from_last_round` |
| AC-S11 | 兩聚合器同一宣稱寫法不同 → 一張卡、`corroboration=2` | U | 通過 | `test_darkweb_cross.py:SameClaimTest.test_same_claim_spelled_differently_becomes_one_card_with_corroboration_two` |
| AC-S12 | 一方聚合器失敗 → 另一方宣稱仍保留 | I | 通過 | `test_ransom_aggregators.py:CrossRoundTest.test_claim_survives_when_the_other_aggregator_fails` |
| AC-S13 | 宣稱早於聚合器涵蓋期 → 缺席視為未知,佐證延續歷史最大值 | U | 通過 | `test_darkweb_cross.py:ListRotationTest`(17 項,如 `test_absence_from_a_list_that_no_longer_reaches_the_claim_keeps_corroboration`);`test_pipeline.py:AcrossRoundsTest.test_dual_aggregator_corroboration_carries_into_the_next_round` |
| AC-S14 | 行銷文、徵才、靜態頁濾除;「career-themed phishing」不誤殺 | U | 通過 | `test_news_rss.py:MarketingTest`(4 項,含 `test_soft_marketing_words_do_not_hide_a_threat_headline`) |


## 附錄 B:重現指令

```bash
bash reports/evidence/m1/collect_evidence.sh > .scratch/state.md   # 本報告 §4.2 的完整取證(唯讀),輸出格式同 evidence/m1/platform-state.md
python3 -B -m unittest discover -s tests
node --test tests/frontend/*.test.js
python3 tools/secret_scan.py && python3 -B collector/public_gate.py
python3 -B -m collector.rule_discipline golden --base-ref origin/main
python3 -B -m collector.replay --base-ref origin/main      # 第一行:回放差異筆數
grep -rn 'AC-R05' tests                                     # 任一代號回查測試
gh api repos/chinchiang/DailySOCVitamin-next/actions/permissions --jq .sha_pinning_required   # L-05 (b) → true
gh api -i repos/chinchiang/DailySOCVitamin-next/vulnerability-alerts | head -1              # L-05 (c) → 204
```
