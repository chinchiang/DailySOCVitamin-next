# M3 驗收彙整與完成報告

| 項目 | 內容 |
|---|---|
| 對應票 | `tickets/rebuild-m3/issues/16-m3-acceptance.md` |
| 規格依據 | `SPEC.md` 0.8.2:§15.1 M3 列的完成標準 |
| 取證時間 | 2026-11-25～11-28(各項的時間寫在該項);彙整於 2026-11-29 凌晨(臺北時間,UTC+8) |
| 取證時的 `main` | `c221354`(#173;其前一個提交是排程收集 2026-11-28 19:30 CST) |
| 儲存庫 | `chinchiang/DailySOCVitamin-next`(私有) |
| 公開站台 | `https://chinchiang.github.io/DailySOCVitamin-next/` |

本報告放在 `reports/`,不在 `docs/`,不會進入部署包。會隨時間變動的狀態(線上資料、執行紀錄、告警單)請用附錄 B 的方式重查。
線上證據是在雲端執行環境以**唯讀**方式取得的:讀 GitHub Actions 的執行紀錄與日誌、告警單、公開站台;沒有重跑或觸發任何工作流程。

## 1. 結論

**M3 有條件通過。** 程式與自動化測試的部分都已完成並合併;條件是 §5 的三個人工項目(healthchecks 通知驗證、規則集旁路名單的比對、舊庫的用量數字)還沒有做完,三個都要擁有者動手。

§15.1 M3 列的 17 個驗收項(AC-O02～O10、AC-F03～F08、AC-A10、AC-A12):

| 結果 | 項數 | 代號 |
|---|---|---|
| 通過(自動化測試,且有線上實例) | 5 | AC-O04、O05、O07、O09、AC-F05 |
| 通過(自動化測試;另以真實站台的程式加攔截請求實測,不是自然發生的線上事件) | 3 | AC-F03、F04、F08 |
| 通過(自動化測試;線上只看到一半) | 1 | AC-A12:線上看到「自動檔有寫、人工檔沒被動」;「兩檔同時被修改」沒有發生過 |
| 通過(只有自動化測試) | 5 | AC-O02、O03、AC-A10、AC-F06、F07 |
| 通過(有限制) | 1 | AC-O06:只有結構檢查與判定的測試;「被較新排程取代的執行不會開始」是 GitHub 平台的行為,沒有線上實例 |
| 以設計與紀錄佐證(人工項目,沒有實例) | 1 | AC-O08:兩個部署競爭時站台資料不倒退——沒有發生過重疊的部署 |
| 未完成(等擁有者) | 1 | AC-O10:「停止回報後確實通知」還沒驗;「部署完成才回報、ping 失敗不使 job 失敗」已有測試與線上紀錄 |

**AC-O01 不在 M3**:它的對象是先制簡報,擁有者 2026-11-28 裁示隨先制簡報移到 M5(#170)。盤點時我曾誤記它「已有測試」並據此勾了第 05 張的一項,已於 #169 更正。

前期轉來的 7 個代號(AC-P06、AC-G11、AC-G01、G06、G07、INV-43、INV-54)的 M3 部分都有測試;其中 AC-G11 的「旁路名單」線上還沒比對過(§5)。
M2 遺留問題屬 M3 的 12 項(L2-06～L2-17)都有結論(§6)。遺留問題 14 項(§7),不是「無」。

## 2. 票的驗收清單

| # | 驗收項 | 結果 | 證據 |
|---|---|---|---|
| 1 | M3 列每個代號都有測試或線上證據;代號覆蓋檢查(M3 列)全綠 | 通過(有限制) | 附錄 A;`tests/test_acceptance_coverage.py` 的 `M3ScopeTest`、`M3CoverageTest`(#170)。限制:AC-O08 列為豁免(人工項目);AC-O10 的 M3 那一半沒有自動測試,覆蓋檢查是靠 M0 就有的測試提到代號而通過 |
| 2 | M2 遺留問題中屬 M3 的給出明確結論 | 通過 | §6 |
| 3 | M3 完成報告,列出遺留問題 | 通過 | 本文件;§7 共 14 項 |
| 4 | 線上證據:各告警單的開與關、看門狗的執行紀錄、前端燈號與錯誤畫面的截圖、Actions 用量基準 | 通過(有限制) | §4.2～§4.4;`reports/evidence/m3/`(8 張)。限制:線上看過開與關的只有收集失敗與站台過期兩種單(標籤同為 `collector-failure`);其餘幾種只看過「正常、不開單」 |
| 5 | SPEC 版本號與 §15.1 同步;M4 的前置清單與依賴已確認 | 通過 | SPEC 0.8.2;§8 |

## 3. 範圍

- **M3 的票**(`tickets/rebuild-m3/issues/`,16 張):

| 票 | 內容 | PR | 狀態 |
|---|---|---|---|
| 01 | 收集失敗告警、失敗的資料 PR 清理 | #143 | 留一項:被取代的執行沒有線上實例 |
| 02 | 站台過期看門狗 | #144 | 完成 |
| 03 | 抓取時間預算 | #145 | 完成 |
| 04 | 封存下限保護、同輪同 id | #146 | 完成 |
| 05 | 讀檔例外與降級 | #151 | 完成(AC-O01 那一項依分期移到 M5) |
| 06 | 前端載入失敗 | #153 | 完成 |
| 07 | 前端新鮮度與 `run-status` | #156 | 完成 |
| 08 | 儲存庫可見度、規則集漂移、Pages 來源 | #157 | 留一項:旁路名單線上未比對 |
| 09 | 確認清單覆核單 | #158 | 完成 |
| 10 | 來源帳自動欄位 | #159 | 完成 |
| 11 | 資料品質與部署品質告警 | #152 | 完成 |
| 12 | healthchecks 通知驗證、部署競爭 | — | 等擁有者(人工項目) |
| 13 | 舊庫退場計畫 | #160 | 計畫已定;切換延後到 M5 完成後(SPEC §15.4) |
| 14 | Actions 用量實測與提醒 | #165 | 程式完成、基準已取得;票尚未勾 |
| 15 | 門檻收進規則表、Node 版本、部署重驗、CSP 等 | #166、#167 | 程式完成、線上核對過;票尚未勾 |
| 16 | 本報告 | #170、本 PR | — |

- **不屬 M3、同期處理的 M2 遺留**:第 21 張(封存分頁的搜尋,#171,已合併並在真實站台實測)、第 24 張(舊封存回放的個資清理,#173,已合併)。
- **不在範圍**:M4 的來源擴充、M5 的先制簡報與舊庫切換。

## 4. 證據摘要

### 4.1 全套測試(取證時)

- `python3 -B -m unittest discover -s tests`:**2238 個全數通過**(`main` = `c221354` 加本 PR;以結束碼為準)。前端 `node --test tests/frontend/*.test.js`:244 個通過(已含在上面,由 `tests/test_frontend.py` 執行)。
- 代號覆蓋檢查:M1、M2、M3 三列全綠。
- 各張票改動的邏輯都做過變異驗證(`tools/mutrun.py`),存活的補測試或刪多餘程式後整批重跑至全殺;數字記在各 PR 的說明內文。
- 各張 PR 開出前都經獨立審查(另一個代理人只讀差異;AGENTS.md 指定的 `mattpocock-skills:code-review` 在取證環境沒有)。

### 4.2 告警與看門狗(線上)

| 項目 | 線上看到的 | 時間 |
|---|---|---|
| `collector-failure` 單的開與關(AC-O04、O07) | 收集失敗時開出告警單 #148,註明失敗步驟與保留資料的分支;下一輪成功後自動關閉。失敗的資料 PR #150 被清掉(L2-13) | 第 36～38 次收集 |
| 站台過期單(種類 `site-stale`)的開與關(AC-O05、O07) | 站台超過門檻沒有新資料時開出 #149;恢復後自動關閉。它的**標籤與收集失敗單同為 `collector-failure`**,靠標題分辨 | 看門狗第 3 次開、第 6 次關 |
| 儲存庫守門(AC-P06、AC-G11、INV-43) | `repo-visibility`、`ruleset-drift`、`pages-source` 三項都判為正常、不開單;`ruleset-drift` 註明「本輪未比對旁路名單」並有 `RULESET_READ_TOKEN` 未設定的警示 | 看門狗第 9、19 次執行 |
| 確認清單覆核(AC-G07) | 判為正常(沒有待覆核的項目)、不開單 | 看門狗第 10、19 次執行 |
| 目前開啟中的告警單 | 無 | 2026-11-28 |

**沒有線上實例的**:`repo-visibility`、`ruleset-drift`、`pages-source`、`confirmation-review`、`data-quality`、`deploy-quality`、`actions-usage` 這幾種單的「開單」路徑——線上只看過正常時不開單;開單由測試涵蓋(`tests/test_alert_issue.py`)。要製造這些情境得把儲存庫改公開、改規則集或弄壞部署,不值得為了取證去做。

### 4.3 收集、部署與資料(線上)

| 項目 | 線上看到的 |
|---|---|
| 來源帳自動欄位(AC-A12) | 第 40 次收集的資料 PR 帶上 `state/source-ledger-auto.json`(11 個來源、`runs_observed` 為 1);人工檔沒有被動到。「兩檔同時被修改」線上沒有發生過;「公開輸出不含帳的內容」由公開守門與測試保證,沒有另做線上查證 |
| 門檻收進規則表(L2-10) | 第 44 次收集(2026-11-28 19:27 CST 起)後,`main` 上 `latest.json` 的 `rulesVersion` 為 `2026-11-27` |
| 固定 Node 22(L2-17) | PR 驗證、收集(第 44 次)、部署(第 61、62 次)的 `setup-node` 步驟都成功 |
| 部署前重驗前端(L2-17) | 部署第 61、62 次的「Re-verify the frontend」步驟成功,之後才守門與部署 |
| 部署後核對(AC-G12) | 部署第 61、62 次的 `verify` job(站台的 `generatedAt` 等於剛部署者)成功。第 44 次收集的資料是由緊接著的第 63 次部署(收集後觸發)送上線的 |
| 存活回報(AC-O10 的已完成部分) | 部署第 55、56、61、62 次的 `heartbeat` job「Send external heartbeat」成功,「略過」與「失敗警示」兩步未執行——有設定網址並送出回報 |

### 4.4 Actions 用量基準(AC-O09)

第一次線上量測:看門狗第 19 次執行(2026-11-28 18:45 UTC,排程)。判定 `healthy`,沒有開單。

| 工作流程 | 近 30 天執行次數 | 分鐘 |
|---|---|---|
| Validate methodology rules(PR 驗證) | 322 | 419 |
| Deploy site to GitHub Pages | 63 | 194 |
| Collect intel | 44 | 174 |
| Watchdog | 18 | 28 |
| Dependabot 更新(6 筆) | 6 | 6 |
| **合計** | 453 | **821** |

- 821 分鐘是預算 3,000 的 27%、提醒門檻 2,400 的 34%。算法:各 job 的執行時間進位到整分鐘後加總,**只算新庫**(SPEC §11)。
- 這不是穩態數字:新庫 11 月上旬才開始跑,30 天視窗還沒滿;PR 驗證占一半,反映的是開發期的 PR 數量。
- **舊庫的用量不在裡面**。舊庫並行到 M5 完成(§15.4),它耗用同一個帳號的額度,要由擁有者從帳務頁人工記錄——**這個數字還沒有**(§5)。
- 量測本身的成本:本輪發了 487 個 API 請求、耗時約 60 秒;程式的時限是 90 秒。見遺留問題 L3-03。
- 同一天不量的那一輪(第 18 次,12:44 UTC)如設計回「這一輪不量」、沒有警示。

### 4.5 前端(線上與本機實測)

截圖在 `reports/evidence/m3/`(由原圖縮小一半):

| 檔案 | 內容 | 取得方式 |
|---|---|---|
| `01-latest-load-error.png` | `latest.json` 載入失敗:頁首顯示錯誤與重試鍵,依賴主資料的區塊不畫(AC-F03) | 真實站台,瀏覽器攔截請求,2026-11-26 |
| `02-archive-404-error.png` | 某月封存 404:顯示錯誤與重試鈕(AC-F04) | 同上 |
| `03-live-as-deployed.png` | 第 07 張剛部署時的真實站台:燈號是「無法判斷資料新鮮度」——當時線上資料還沒有 `staleAfterHours`(要等下一輪收集)。留作「缺欄位時不亂判」的實例 | 真實站台,不攔截,2026-11-26 |
| `04-stale.png` | 資料超過門檻:燈號 `STALE` 與頁首橫幅(AC-F05) | 真實站台,瀏覽器攔截請求,2026-11-26 |
| `05-offline.png` | 離線:燈號 `OFFLINE`,已顯示的資料留著(AC-F05) | 同上 |
| `06-run-status-mismatch.png` | `run-status.json` 的 `generatedAt` 與 `latest.json` 不同:不採用、不顯示(AC-F08) | 同上 |
| `07-csp-live-p1-expanded.png` | 真實站台在 CSP 下展開 Admiralty 依據(L2-17);頁首燈號為「LIVE · 資料正常更新」(AC-F05 的線上實例) | 真實站台,不攔截,2026-11-28 |
| `08-csp-live-print.png` | 真實站台的列印樣式:依據全部展開(AC-F11) | 真實站台,不攔截,2026-11-28 |

- 真實站台的資料自 2026-11-26 19:28(臺北)那一輪起帶 `staleAfterHours: 18`(與 SLO 一致),之後頁首燈號為 LIVE(截圖 07、08)。
- 截圖 01、02、04～06 的情境是「真實站台上線的程式,加上瀏覽器攔截或改寫請求」製造的,不是自然發生的線上事件;「主控台 0 則違規」是實測時的紀錄,圖上看不出來。
- CSP(#167)上線後,以瀏覽器走過七個分頁、切換語言、展開依據、進封存分頁與篩選、列印:0 則 CSP 違規、0 個失敗的請求;注入的行內指令碼被擋下。
- AC-F06(輪詢拿到相同資料不重繪)與 AC-F07(`localStorage` 拋例外)只有自動化測試,沒有截圖——它們的「通過」就是畫面沒有變化。

## 5. 人工項目

| 項目 | 現況 | 誰 |
|---|---|---|
| **AC-O10:停止回報後確實通知** | **未做**。做法已給(另建一個測試用 check,period 與 grace 各 1 分鐘,ping 一次後等它轉 down,確認收到通知;不動正式 check)。回報通知的時間與管道即可,**不要**把 ping 網址寫進任何地方 | 擁有者 |
| **AC-G11:規則集旁路名單的線上比對** | **未做**。工作流程自己的權杖讀不到旁路名單;要設定 secret `RULESET_READ_TOKEN`(fine-grained PAT,只限本庫,Administration: Read-only)。設定前每一輪都會留一則警示,其餘欄位照常比對 | 擁有者 |
| **AC-O09:舊庫近 30 天的 Actions 用量** | **未提供**。自動量測只算新庫 | 擁有者 |
| AC-O08:兩個部署競爭 | 以設計與紀錄佐證(擁有者 2026-11-26 裁示)。設計:部署的併發群組依序執行、不取消進行中的;每次部署都重新簽出當下的 `main`;部署後核對 `generatedAt`。紀錄:第 44～63 次部署全部成功、**沒有任何兩次重疊**(更早的沒查)。最接近的一次是 2026-11-28:第 62 次(人工合併 #171 觸發,11:29:41～11:30:42 UTC)與第 63 次(收集後觸發,11:32:40～11:33:48 UTC),正是 AC-O08 說的兩種來源相鄰,前一次結束到後一次開始約 2 分鐘,兩次都成功。沒有驗到的:兩個部署真的同時排隊時 GitHub 併發群組的實際行為 | — |
| AC-O06:被取代的排程不開單 | 沒有線上實例(收集約 5 分鐘跑完,不會與下一輪排程重疊)。以「併發設定被測試鎖住」與「沒有真的跑的一輪判為不動作」的測試佐證 | — |
| 封存搜尋的中文輸入法(第 21 張) | 無頭瀏覽器只能模擬組字事件;真正的注音、倉頡組字待擁有者在真實站台實際輸入確認 | 擁有者 |
| 截圖是否如實 | 在本 PR 審閱時確認 | 擁有者 |

## 6. M2 遺留問題屬 M3 者的結論

| 編號 | M2 時的問題 | M3 結論 | 證據 |
|---|---|---|---|
| L2-06 | 「檢查 1–4」的註解沒有同步 | 已修 | #167 |
| L2-07 | 收集停擺時沒有告警 | 已修;開單與關單線上都看過 | #143、#144、#152;告警單 #148、#149 |
| L2-08 | 抓取的時間預算沒有傳進底層 | 已修 | #145 |
| L2-09 | 讀檔例外不完整 | 已修 | #151 |
| L2-10 | 門檻散落在 `PARAMS` 之外 | 已修(含審查補的兩組表);線上 `rulesVersion` 已是 `2026-11-27` | #166 |
| L2-11 | 封存沒有下限保護 | 已修 | #146 |
| L2-12 | 同一輪兩筆同 id | 已修 | #146 |
| L2-13 | 失敗的資料 PR 沒有清理 | 已修;線上清過 #150 | #143 |
| L2-14 | 前端沒有新鮮度燈號、自動重抓、`run-status` | 已修;真實站台燈號顯示 LIVE(截圖 07) | #153、#156 |
| L2-15 | 沒有舊庫退場與切換計畫 | **計畫已定,切換延後到 M5 完成後** | SPEC §15.4(#160) |
| L2-16 | `.gitignore` 沒有忽略 `.scratch/`、`.env*` | 已修 | #166 |
| L2-17 | 沒有重驗前端、沒有固定 Node、去重漏追蹤參數、沒有 CSP | 已修;部署與真實站台都核對過 | #166、#167 |

「L2-06～L2-17 屬 M3」是第 16 張票的分法(M2 報告把 L2-06 算在 M2 自己留下的那一組)。其餘五項:L2-03(封存搜尋)已做(#171);L2-04(判定層檔案清單)已做(M2 第 23 張);L2-05(回放工具的個資清理)已做(#173);L2-01、L2-02 仍留待 M4(見 §7)。

## 7. 遺留問題

沒有「無」。共 14 項。

| 編號 | 嚴重度 | 問題 | 建議處理 | 誰 |
|---|---|---|---|---|
| L3-01 | 中 | AC-O10「停止回報後確實通知」未驗(M0 第 07 張第 7 項一路帶到現在);SPEC §15.4 把它列為舊庫切換的前提 | 照 §5 的做法做一次 | 擁有者 |
| L3-02 | 中 | 規則集的旁路名單線上沒有比對:有人把自己加進旁路名單,看門狗目前看不到 | 設定 `RULESET_READ_TOKEN` | 擁有者 |
| L3-03 | 中 | 用量量測每次要發約「視窗內執行次數」那麼多個 API 請求(本次 487 個、約 60 秒),程式時限 90 秒。執行次數再多五成左右就會逾時 → 量測回「不動作」加警示、拿不到數字(不會誤開單) | 改成先以執行層級的時間估算、只對需要的執行查 job;或放寬時限。先觀察幾天的耗時再決定 | M4 前 |
| L3-04 | 中 | 舊庫並行到 M5:同一個帳號的 Actions 額度被兩個庫耗用,自動提醒只算新庫;舊庫的數字還沒有 | 擁有者每月從帳務頁記錄一次,寫進里程碑報告 | 擁有者 |
| L3-05 | 低 | AC-O01(衍生元件拋例外時主資料照寫)沒有標代號的測試,已移到 M5。SPEC §5 把「封存個資清理」也列為同類元件,它的失敗路徑有測試(`tests/test_pipeline.py` 斷言 `privacy:` 警示)但沒標代號;來源帳自動檔則刻意做成「算不出來整輪不寫」 | M5 驗收時定義「衍生元件」的範圍並補標 | M5 |
| L3-06 | 低 | AC-O06、AC-O08 沒有線上實例(§5) | 日後若真的發生重疊的排程或部署,回頭核對一次紀錄 | 之後 |
| L3-07 | 低 | 幾種告警單的「開單」路徑只有測試、沒有線上實例(§4.2) | 第一次真的開單時核對內容與指派 | 之後 |
| L3-08 | 低 | 第 06 張:回應開始後讀完本文的 60 秒時限是我定的,沒有經過裁示,也沒有在慢速網路下實測 | 擁有者確認或調整 | 擁有者 |
| L3-09 | 低 | `dedupe.url_key` 對格式錯誤的 IPv6 網址會丟例外(既有問題,第 15 張審查時發現) | 補一個攔截與測試 | M4 |
| L3-10 | 低 | 公開守門不掃來源帳人工檔的 `manual_basis`(它不隨收集產物提交,也不進公開輸出);確認從清單直接刪除時來源帳的自動確認數不會扣回 | 知悉;人工檔若日後改成隨產物提交再處理 | 之後 |
| L3-11 | 低 | 舊交接檔還沒複製進新庫的 `handoffs/` | 擁有者複製 | 擁有者 |
| L3-12 | 低 | 封存搜尋(第 21 張):輪詢剛好在輸入法組字到一半時拿到新資料,那一次組字會被打斷;Safari、Firefox 沒有實測 | 知悉;有人回報再處理 | 之後 |
| L3-13 | 中 | (承 L2-01)§13.11 預期差異 (a) 的 258 筆(ThreatFox/OTX)沒有驗 | M4 接上這兩個來源後依 §13.11 再回放;口徑維持用原文重判(第 24 張,#173) | M4 |
| L3-14 | 低 | (承 L2-02)AC-W02 只驗到「三個群組鍵都是 0」 | 日後有命中群組的真實月份時再回放一次 | M4 或之後 |

## 8. 進入 M4 的建議

M4 的範圍(§15.1):NVD、EUVD、EPSS 富化、MSRC、Fortinet、CISA ICS、OT 與微軟專區、其餘 RSS 與各國 CERT、ThreatFox/OTX/GreyNoise(可選金鑰)。完成標準:其餘 AC-S、§13.11 回放驗收。

### 8.1 前置清單

| 前置 | 現況 |
|---|---|
| 來源契約與抓取時間預算(新來源照同一套接) | 已具備(M1、M3 第 03 張) |
| 來源帳自動欄位(新來源的可用率會自動累積) | 已具備(M3 第 10 張) |
| 來源異常的告警(`data-quality`)與站台過期看門狗 | 已具備 |
| 無資料天數表、新聞來源上限表(新增來源時要同步加列) | 已具備,在 `rules_table.PARAMS`;有測試擋著漏列 |
| OT、微軟、EPSS、CVSS 相關的**判定規則** | 已在 M1 以固定資料實作並測試;M4 只接資料來源 |
| 舊封存回放工具(§13.11 驗收要用) | 已具備;輸入可從舊庫提交 `30874a0` 取得 |
| 各來源的金鑰(NVD、OTX、GreyNoise、abuse.ch) | **新庫尚未設定**;哪些要申請、放在哪個 secret 還沒決定 |
| ThreatFox 的固定資料 | **沒有**;§15.3 要求「以 ThreatFox 實際回應建立固定資料」 |
| 前端的 `ot`、`msft` 分頁 | 沒有(SPEC §9.1 列了,M1 未做) |
| Actions 用量的餘裕 | 新庫 821/3,000 分鐘;來源變多會拉長收集時間,且舊庫仍在並行(L3-04) |
| M4 的票 | 還沒開 |

### 8.2 建議順序

1. 先補兩個不依賴金鑰的官方來源(CISA ICS、MSRC 或 Fortinet),驗證「加一個來源」的整條路徑與各張表的同步。
2. NVD 與 EPSS 富化(影響最多既有規則;要決定金鑰)。
3. ThreatFox/OTX,接著依 §13.11 做回放驗收(L3-13)。
4. 其餘 RSS 與各國 CERT、GreyNoise;前端的 OT 與微軟分頁。

### 8.3 開工前要擁有者決定的事

- 哪些來源要用金鑰、金鑰放哪裡;沒有金鑰時該來源要「停用」還是「降級使用無金鑰的額度」。
- M4 要不要等 §5 的三個人工項目做完才開工(我的建議:不必等,但 L3-01 是舊庫切換的前提,最晚 M5 前要做)。
- L3-03(用量量測的耗時)要不要在 M4 之前先處理。

## 附錄 A:逐項結果

「證據」欄是測試檔裡明寫該代號的位置(最多列三處);由 `tests/test_acceptance_coverage.py` 的 `codes_mentioned` 逐行掃出,再人工核對。
代號出現在測試裡不代表測試內容必然完整驗證了它——AC-O10 就是例子(見該列)。

### A.1 AC-O(營運)

| 代號 | 條件 → 預期 | 結果 | 證據 |
|---|---|---|---|
| AC-O02 | 歷史檔損毀 → 整輪中止,不寫 `latest.json` | 通過 | `test_history.py:ReadHistoryTest`;`test_pipeline.py:HistoryRoundTest.test_a_damaged_history_aborts_the_round_before_any_write` |
| AC-O03 | 來源帳欄位是非數字或非物件 → 當 0/空帳,不中止 | 通過 | `test_source_ledger.py:TypeToleranceTest` |
| AC-O04 | 收集或提交 job 失敗 → 開 `collector-failure` 單 | 通過;線上 #148 | `test_alert_state.py`;`test_alert_issue.py:FailingTest`;`test_collect_workflow.py`;`test_commit_data.py` |
| AC-O05 | 站台超過 18 小時沒有新資料 → 看門狗開單 | 通過;線上 #149 | `test_site_watchdog.py:ThresholdTest`;`test_watchdog_workflow.py` |
| AC-O06 | 排程被較新的取代 → 不開失敗單 | 通過(有限制) | `test_collect_workflow.py`(併發設定);`test_alert_state.py:UnexpectedResultTest`、`CollectFailureTest.test_a_timed_out_job_is_a_failure_not_a_superseded_run`。沒有線上實例 |
| AC-O07 | 恢復正常 → 告警單自動關閉 | 通過;線上 #148、#149 的關閉 | `test_alert_issue.py:HealthyTest`;`test_alert_state.py`;`test_site_watchdog.py` |
| AC-O08 | 兩個部署競爭 → 站台資料不倒退 | 設計與紀錄佐證 | 無自動化測試(`M3_EXEMPT`);§5 |
| AC-O09 | 30 天用量 ≤ 3,000;超過 2,400 提醒(剛好 2,400 不提醒);取不到只警示 | 通過;線上基準 821 分鐘 | `test_actions_usage.py`(含 `DecideTest`);`test_alert_issue.py:ActionsUsageKindTest`;`test_rules_golden.py` |
| AC-O10 | 部署完成才回報;未完成不回報,逾時由外部服務通知;ping 失敗不使 job 失敗 | **部分**:回報的行為通過;「外部服務通知」未驗 | `test_deploy_workflow.py:HeartbeatMutationTest`;`test_heartbeat_behavior.py`。這些測試驗的是 M0 就有的部分;M3 要補的那一半只能人工驗(§5) |

### A.2 AC-F03～F08(前端的降級與新鮮度)

證據都在 `tests/frontend/tabs.test.js`(測試名稱節錄)。

| 代號 | 條件 → 預期 | 結果 | 證據 |
|---|---|---|---|
| AC-F03 | `latest.json` 載入失敗 → 頁首錯誤、可重試、依賴主資料的區塊隱藏 | 通過 | 「start:載入失敗保留外框,頁首顯示錯誤與重試鍵…」「start:latest.json 掛住不回應,15 秒後算載入失敗…」;截圖 01 |
| AC-F04 | 某月封存 404 → 顯示錯誤、可重試、不快取失敗 | 通過 | 「start:月份或索引讀取失敗時顯示錯誤與重試鈕;重試重新請求,失敗不快取…」「…月份檔 items 不是物件…算讀取失敗」;截圖 02 |
| AC-F05 | 超過 SLO → `STALE`;離線 → `OFFLINE` | 通過 | 「freshness:門檻內 LIVE、超過 STALE…」「start:資料沒變但放到超過門檻 → 輪詢時燈號改成 STALE…」;截圖 04、05、07 |
| AC-F06 | 輪詢拿到相同資料 → 不重繪 | 通過 | 「start:輪詢拿到相同資料 → 不重繪,分頁、封存篩選、捲動位置都不動」 |
| AC-F07 | `localStorage` 拋例外 → 頁面仍正常 | 通過 | 「rotateDuty:沒有儲存空間或存取拋例外時仍正常」「readLang/saveLang:…存取拋例外時不中斷」 |
| AC-F08 | `run-status.json` 的 `generatedAt` 不同 → 不採用 | 通過 | 「renderShell:run-status 與本輪相同時…」「start:run-status 與本輪相同才顯示在來源健康分頁;不同、抓不到…」;截圖 06 |

### A.3 AC-A10、AC-A12(來源帳)

| 代號 | 條件 → 預期 | 結果 | 證據 |
|---|---|---|---|
| AC-A10 | 只有高可用率、無人工值 → 等級與理由都不變 | 通過 | `test_admiralty.py:LedgerTest.test_ac_a10_high_availability_never_changes_the_grade`;`test_source_ledger.py`;`test_pipeline.py:RoundTest` |
| AC-A12 | 人工檔與自動檔互不覆蓋;有效確認數 = 自動值 + 調整值 | 通過;線上第 40 次收集 | `test_admiralty.py:LedgerTest.test_ac_a12_effective_confirmations_combine_both_files`;`test_source_ledger.py`;`test_pipeline.py:RoundTest` |

### A.4 前期轉來的代號(M3 部分)

| 代號 | M3 補上的部分 | 結果 | 證據 |
|---|---|---|---|
| AC-P06 | 私有庫改為 Public → 開 `repo-visibility` 單 | 通過;線上只看過「Private、不開單」 | `test_repo_guard.py:VisibilityTest`;`test_watchdog_workflow.py` |
| AC-G11 | Pages 來源或規則集被改 → 告警 | 通過(有限制:旁路名單線上未比對) | `test_repo_guard.py:RulesetDriftTest`、`PagesTest`;`test_alert_issue.py:RepoGuardKindsTest` |
| INV-43 | 非 Private 即告警;Pages 來源須為 Actions | 通過;已移出 M1 的豁免表(#170) | `test_repo_guard.py:VisibilityTest`、`PagesTest` |
| INV-54 | 站台落後超過 18 小時須告警 | 通過;線上 #149 | `test_site_watchdog.py`;`test_commit_data.py:DeployTriggerTest`;`test_deploy_workflow.py` |
| AC-G01 | 確認清單缺失或損毀 → 開 `collector-failure` 單 | 通過(間接;沒有線上實例) | 標代號的 `test_collect_job.py:ExitCodeTest.test_an_aborted_round_is_an_error_and_the_gate_is_skipped`、`test_confirmations.py:FailClosedTest` 是 M1 就有的,驗的是「中止、結束碼非 0、不跑守門」;「開單」這一段靠 `test_alert_state.py:CollectFailureTest`(收集 job 失敗即開單)接上,它沒有標 AC-G01 |
| AC-G06 | 發布連續失敗 → 資料提交不受影響;站台過期時告警 | 通過 | `test_commit_data.py:DeployTriggerTest.test_a_failed_deploy_trigger_is_only_a_warning`;`test_site_watchdog.py`;`test_publisher.py` |
| AC-G07 | 確認清單某筆未命中 → 寫診斷檔並開 `confirmation-review` 單 | 通過;線上只看過「沒有待覆核、不開單」 | `test_confirmation_review.py`;`test_pipeline.py:PublicGateRoundTest.test_an_unmatched_confirmation_stays_in_private_diagnostics` |

## 附錄 B:重現指令

```bash
python3 -B -m unittest discover -s tests                                   # §4.1
python3 -B -m unittest discover -s tests -p "test_acceptance_coverage.py"  # M1、M2、M3 代號覆蓋
python3 -B -m collector.rule_discipline golden --base-ref origin/main
python3 -B -m collector.public_gate
git log --format='%h %ad %s' --date=iso -3 origin/main                     # 最近的資料提交
git show origin/main:docs/data/latest.json | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['rulesVersion'], d['generatedAt'], len(d['items']))"   # §4.3
curl -s https://chinchiang.github.io/DailySOCVitamin-next/data/latest.json | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['generatedAt'], d.get('staleAfterHours'))"
```

線上紀錄(需要能讀本庫 Actions 的身分):

- 用量基準:工作流程 Watchdog 的第 19 次執行(run `46177541348`),`repo` job 的「Decide Actions usage」步驟日誌,以及下一步的 `STATE`、`DETAIL`。
- 部署:工作流程 Deploy site to GitHub Pages 的第 61 次(run `46133502548`)、第 62 次(run `46140130863`)。
- 收集:工作流程 Collect intel 的第 44 次(run `46139981656`)。
- 告警單:#148(收集失敗)、#149(站台過期),標籤都是 `collector-failure`,都已關閉。

截圖的取得方式寫在 §4.5 的表格:用 Playwright 開真實站台,需要時攔截或改寫請求、調整時間來製造情境。
