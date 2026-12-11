# 加一個來源要動的地方

M4 第 03 張(`cisa_ics`)走過一遍後整理的清單。照順序做;每一項後面是「漏了會怎樣」。範例看 `collector/cisa_ics.py` 與 `tests/test_cisa_ics.py`。

## 動手之前

1. **盤點**:SPEC §4.2 該來源的列;舊庫 `collector/collect.py` 的對應函式(只當參考,不照抄它的備援與寫死的值)。
2. **取真實回應**:存在未追蹤的 `.scratch/m4-samples/`;固定資料由它裁剪,放 `tests/fixtures/<來源>/`。
   真實資料常與規格或舊系統的假設不同(例:CISA 的撤銷通告狀態仍是 `final`;通告發布一週 2～50 則)。
3. **待決事項交擁有者裁示**:視窗與上限、取哪些欄位、要不要備援。

## 來源模組 `collector/<來源>.py`

4. `SPEC = sc.SourceSpec(鍵, 層級, 中文名, 英文名[, category=…])`。層級與可靠度照 SPEC §4.2。
5. `collect(ctx, fetch, now)` 回傳項目(dict)的清單;不寫檔、不直接讀 `os.environ`(要金鑰的見第 9 步)。每次抓取用 `ctx.budget.timeout(…)`。
   表驅動、一個模組多個來源的(`twcert`、`psirt`、`news_rss`)第一個參數是來源列 `source`;要比對監控名單的另帶 `watchlist`
   (`psirt`、`news_rss`、`nvd`),NVD 還帶 `environ`、`sleep`;`cisa_kev` 另帶 `flags`;只回報組態狀態的 `greynoise` 是
   `collect(ctx, fetch, *, environ=None)`(沒有 `now`、不產生項目)。照 `pipeline.run_round` 裡同類來源的呼叫方式接。
   抓 RSS／Atom feed 一律經 `sc.fetch_feed(網址們, fetch, ctx[, parse=…, timeout=…])`:它帶 `expect="feed"`(回 HTML 才會換瀏覽器標頭重試)、
   記 `ctx.http`、把抓取層的備援寫進備註、拒絕備援回空的 feed(M4 第 23 張;自訂 `parse` 必須回傳有 `.items` 的 feed);不要自己包 `fetch_with_fallback`(`tests/test_feed_expect.py` 會擋)。
   抓 JSON 一律經 `get = sc.tracked(fetch, ctx, expect="json")` 再呼叫 `get(網址, timeout=…)`(補充性的查詢給 `record_http=False`);
   不要自己寫 `ctx.http =`(`tests/test_json_expect.py` 會擋)。CSV 等其他格式用 `expect=None`。
6. **失敗的界線**(INV-20、AC-S04):清單或主要回應抓不到、看不懂、或有資料卻一筆都認不出來 → 拋例外(來源記為 `error`);
   個別項目失敗 → 略過那一筆並 `ctx.note(…)`;全部失敗 → 來源失敗。「0 筆、ok」只留給真的沒有新資料的情形。
7. 視窗與上限經 `sc.finalize_items`(先過濾、後截斷,S-5),結果交給 `ctx.apply`——健康表的原始筆數與截斷數由此而來。
   原始筆數要是「視窗內的筆數」,不是整份歷史清單。
8. 項目欄位:`id`(`ids.make_id`;沿用舊系統的算法,封存才接得上)、`date`(`dates.to_iso`)、`dateInferred`、`title`、`summary`、`url`、
   `tier`、`sourceKey`、`sources`、`tags`(來源的固定標籤)。有才放:`cve`、`cvss`、`assets`。**不放** `confidence`、`admiralty`、`priority`——判定層給。
9. 需要金鑰:缺少時拋 `sc.Unconfigured`(記為 `unconfigured`,AC-S06);金鑰列進 `Run.collect(…, secrets=…)`,錯誤訊息才會被遮掉。
   寫法照 `nvd`、`greynoise`:模組定義 `KEY_ENV`,`collect(…, environ=None)` 從注入的 `environ`(預設 `os.environ`)讀,
   另給 `secrets(environ)` 供 `Run.collect` 遮蔽。還要一起改:`http_fetch.SOURCE_KEY_ENVS` 加金鑰名(子程序備援會把它從環境拿掉)、
   `.github/workflows/collect.yml` 收集步驟的 `env` 綁上 Secret、SPEC §4.3 加一列——這三處不一致時 `tests/test_collect_workflow.py` 會擋;
   **另要手動**把模組加進同檔 `SourceKeysMatchSpecTest` 核對 `KEY_ENV` 的清單(寫死 `nvd`、`greynoise`,漏加就沒有測試核對新模組的 `KEY_ENV`)。

## 連動(每一項都有測試擋著)

10. **門檻進規則表**:視窗、上限放 `collector/rules_table.py` 的 `PARAMS`,模組從那裡取值。
    → `RULES_VERSION` 遞增;`python3 -B -m collector.rules_table > tests/golden/rules-table.json`;整份貼回 SPEC 附錄 E 並改它上方的版本字樣;
    `tests/test_rules_golden.py` 的 `SPEC_PARAMS` 與「取自 PARAMS」的清單各加一列。
11. **無資料天數**:預設 30 天。來源正常的發布間隔若接近或超過它,在 `PARAMS` 的 `sourceStaleDaysByKey`(或類別表)加列。
12. **時間預算**:關鍵來源 120 秒、其餘 30 秒(實際是主網址 15 秒、備援 7.5 秒)。逐筆抓內文的來源要在 `source_contract.SOURCE_BUDGET_SEC` 明列。
13. **收集位置** `collector/pipeline.py`:關鍵來源(`source_contract.CRITICAL_SOURCES`)在前,其餘在兩個聚合器之後。健康表照這個順序列出。
    例外是**富化**(`epss`):要先知道本輪有哪些 CVE,只能排在所有來源之後、判定之前;它靠 `Run(reserve_sec=…)` 保留的時間保住
    (剩餘時間只夠富化時,排在後面的非關鍵來源會被略過)。新增非關鍵來源會把最壞情形往這條線推,合併風險要寫。
    `tests/test_pipeline.py`:`world()` 補上這個來源的網址(否則每個整輪測試都多一個失敗的來源);健康表順序的預期加一列。
14. **去重** `collector/dedupe.py`:
    - `SOURCE_PRECEDENCE`:官方來源要在表裡,同一事件才會留官方那一張。
    - `CVE_SOURCES`:只有列在這裡的來源會以 CVE 編號互併;漏洞資料庫類的來源要加,通告類(一則多個 CVE)不加。
    - 「同來源、同標題、7 天內」會併成一張:來源若會發出標題相同的不同項目,標題要帶上能區分的編號(例:`cisa_ics` 附通告編號)。
15. **判定層清單** `collector/rule_discipline.py`:新模組若被回放載入,加進 `JUDGMENT_FILES` 或 `REPLAY_LOADED_EXEMPT` 並寫理由
    (`tests/test_pr_body_check.py` 的 `ReplayLoadedModulesTest` 會告訴你)。改到 `rules_table.py` 的 PR 要附三節與兩行計數。
15a. **來源可靠度** `rules_table.ADMIRALTY["sourceReliability"]`(SPEC §6.4.1 的表):來源鍵要列在對應的等級,否則落到預設等級。
15b. **舊封存回放** `tools/legacy_replay.py` 的 `_LEGACY_DEFAULT_TAGS`:來源有固定標籤時加一列,舊紀錄回放才會帶同樣的標籤。
16. **佔位的健康列**:來源原本列在 `pipeline.FIXED_UNCONFIGURED` 的話(目前是 threatfox、otx),接上後要從那裡拿掉。
17. **SPEC §4.2** 該來源的列改成實際的做法;§7.1 的收集順序若有變也要改。
17a. **OT 資源區塊**(OT/ICS 類來源):`docs/app.js` 的 `OT_REFS` 對應那一筆要帶 `source: '<來源鍵>'`,本輪健康表裡它是 `ok`
    才會標「自動收集」。改 `docs/**` 會觸發部署:放在該來源的 PR 裡一起改,合併風險要寫。

## 只靠 Google News 鏡像的 RSS 來源(M4 第 09 張)

官方沒有 feed 的來源在 `collector/news_rss.py` 的 `SOURCES` 加一列,網址用 `_gnews(查詢)`;網址全是鏡像時 `NewsSource.mirror` 為真。

- **排在表的最後**(`tests/test_rss_batch2.py` 鎖住):整輪時間不夠時先被略過的是鏡像。
- 一律 `relevance=False, research=True`:`site:` 查詢回的多半是產品頁、活動頁、資料庫頁,靠研究類的行銷頁過濾擋。
  加之前先用真實回應算一次留下幾則——留下 0 則的(例:`news_reuters`)不要加。
- 項目的標題去站名、摘要清空、連結不還原(Google News 的不透明網址);無資料天數的分類是 `mirror_research`(14 天)。
- 查詢語法會悄悄失效(回 0 則仍是 `ok`):備援查詢只在主查詢**失敗**時用,空結果不會觸發。

## 以 Google News 鏡像當備援網址(M4 第 16 張)

有官方 feed、鏡像只在主網址失敗時才用的來源(例:`twcert_news`):鏡像排在網址清單的後面。
用到的網址是不是鏡像以 `sc.is_mirror(網址)` 判斷(不要看序號,備援不一定是鏡像);是鏡像時,標題用 `sc.mirror_title`
去掉結尾的站名、摘要留空。連結不還原,所以項目 id 與原站同一則不同——加之前先確認跨輪重複可以接受,並寫進 SPEC §4.2 該來源的列。

## 驗證

18. 測試:解析真實回應、視窗與上限、各種失敗、欄位、id、判定結果(用 `judge_chain.judge_item` 走整串)、整輪。寫預期值前先跑
    `python3 -m collector.explain`。
19. 變異驗證(`tools/mutrun.py`)、全套測試、`rule_discipline golden` 與 `body`、固定輸入回放。
20. **對真實端點唯讀試跑一次**來源函式(不寫檔),看筆數、耗時、判定分布——固定資料看不到的問題常在這一步出現
    (例:原始筆數算成整份歷史、廠商與產品同名)。
21. 合併後下一輪收集:該來源狀態 `ok`、有項目;唯讀核對真實資料。
