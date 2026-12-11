# AGENTS.md

臺灣資安威脅情資儀表板(DailySOCVitamin 重製版)。規格是 `SPEC.md`(依標題找,例如「附錄 E」「§6.13」);分期見「§15.1」。

## 找東西

- 票:`tickets/rebuild-mN/issues/NN-*.md`(`N` 是里程碑序號;依賴寫在每張票的 `Blocked by`;舊庫 `.scratch/` 裡的是舊版,不再更新)。
- 交接檔:`handoffs/`;新對話先讀最新的一份(檔名 `YYYY-MM-DD-mN-NN.md`,先比日期、同日再比票號 `NN`)。
- 改動 id 或合併規則前:`collector/ids.py` 檔頭列出以項目 id 比對的模組。
- 加一個來源:`collector/SOURCES.md` 列出要動的每個地方(模組、規則表、收集位置、測試、SPEC)。
- 需要留存的草稿與報告放 `.scratch/`(未追蹤、關機不會消失);技能要求放暫存目錄的檔案也放這裡(交接檔放 `handoffs/`,要提交);`$improve-codebase-architecture` 的架構報告放 `.scratch/architecture/`。
- 變異驗證:`tools/mutrun.py`(用法與使用坑見檔頭說明)。
- 合併:使用者在提示列打 `! tools/merge.sh <拉取請求編號> [owner/repo]`(先等必要檢查全綠 → 合併 → 等 `merged: true` → 在該庫的本機目錄核對;不刪分支;沒合併的原因看檔頭的結束碼)。
- 合併後核對:`tools/verify_merge.sh <拉取請求編號> [owner/repo]`(不改工作樹與分支;只動 `.git`:`git fetch --prune` 更新遠端追蹤參照、暫存參照 `refs/tmp/pN` 用完即刪;部署是否觸發以合併提交與該庫 `deploy-pages.yml` 的觸發路徑判斷)。
- 線上探針(實測規則集擋不擋得住):`tools/probe_stage.sh <拉取請求編號> <階段代號> [try-merge]` 記錄一個階段的頭端、驗證結論與 `mergeable_state`;`try-merge` 只對基底是 `probe/*` 的拉取請求嘗試合併(用法、流程與結束碼見檔頭,做法與結果範例見 `reports/m0-acceptance.md` §4)。
- CI 失敗摘要:`tools/ci_failures.sh <執行編號> [owner/repo]` 從失敗日誌只抽出單元測試的哪個測試、為什麼、總數(只讀);失敗在說明內文或黃金檔的紀律檢查時抽不到,以結束碼 1 提示看全文的指令。
- 寫測試預期值前:`python3 -m collector.explain "<標題>" [--summary …] [--date …]` 印出關鍵字命中、監控名單公司、受害公司、`news_relevant`、日期換算。
- 寫線上證據(連續幾輪、失敗輪數、換標頭有沒有用)前:`python3 -B tools/health_history.py <來源鍵>… [--since 日期] [--fingerprints]` 從資料提交逐輪列出健康列與彙總。只讀目前分支的歷史:要看線上資料,在 `origin/main` 的 worktree 跑。

## 規則表

- `RULES_VERSION` 只隨黃金檔內容遞增(AC-C08),以 `python3 -B -m collector.rule_discipline golden --base-ref origin/main` 為準。
- 改動判定層檔案(清單是 `collector/rule_discipline.py` 的 `JUDGMENT_FILES`)的拉取請求（PR）:說明內文在原三段之外,另有
  「變更內容」「還原方式」「連帶影響的項目」三節,以及 `回放差異筆數:N`(固定輸入回放)、`KPI 差異:N`(基準參照的封存回放)各一行。
  兩個 N 以本機檢查回報的實際值為準:先 `git fetch`,再跑 `python3 -B -m collector.rule_discipline body --body-file <說明內文檔> --base-ref origin/main`
  (與持續整合（CI）同一段程式、同一份封存),照失敗訊息裡的「工具實際輸出」填。要附封存回放報告時,只貼它的 `KPI 差異:` 那一行與逐鍵列表,
  不要貼它的第一行(封存的項目筆數,不是 `回放差異筆數` 要的數)。
- 判定層新增模組、或既有模組開始匯入新的 `collector` 模組時:把它加進 `JUDGMENT_FILES`,或加進 `REPLAY_LOADED_EXEMPT` 並寫理由
  (`tests/test_pr_body_check.py` 的 `ReplayLoadedModulesTest` 會實際執行回放的匯入來核對)。
- 門檻與天數只在 `rules_table.PARAMS` 定義,其他模組從這裡取值,黃金檔的 `params` 才保護得到。
- 黃金檔內容改動時,把 `tests/golden/rules-table.json` 整份貼回 `SPEC.md` 附錄 E 的 json 區塊(`tests/test_rules_golden.py` 的 `SpecAppendixETest` 鎖住兩者相同)。
- 寫檔只經 `collector/write_gate.py`。
- `docs/**` 的變動會觸發部署;與部署無關的票不要動它。

## 工作方式

- 先盤點缺漏並列出(寫進 `.scratch/mN-NN/inventory.md`,決議記同目錄的 `decisions.md`),使用者確認後才動手。
  盤點時對照 SPEC 附錄 D 的對應列(既有實作與要沿用的檔案),並查舊庫同名檔(含 `state/`)是否該帶過來。
- 測試先行:先提案並確認測試縫,再一次一個紅綠循環。
- 改動的邏輯做變異驗證;存活的照 `tools/mutrun.py` 檔頭的分類處理,再整批重跑。
- 開 PR 前跑 `mattpocock-skills:code-review`(審查依據 `CODING_STANDARDS.md` 與票),處理發現的問題後,把結果摘要寫進說明內文的證據段。
- 提交訊息與拉取請求（PR）說明內文（body）用正體中文、臺灣慣用語;說明內文固定三段:摘要／證據／合併風險。
- 合併（merge）與儲存庫設定由使用者做:不自行合併 PR、不改 GitHub Actions 權限與儲存庫設定。
  合併後用 `tools/verify_merge.sh` 核對;`merged: true` 且兩棵樹相同,就刪掉該 PR 的本機分支(squash 合併要用 `-D`)。
- 手動觸發收集(`gh workflow run collect.yml --ref main`,會自動開並合併資料 PR)先經使用者同意;資料 PR 合併後核對真實資料。
- 勾票:內容先給使用者確認,再從 `origin/main` 開分支改 `tickets/` 下的票(可與該票的 PR 分開);勾項行尾附證據(測試名稱、PR 編號),全勾時 `Status` 改為 done。
  說明內文寫明某個票項沒做完(不含依 SPEC 分期延後者)時,該項行尾加「(待補:<原因>,見新庫 #N)」並保持 `- [ ]`;
  補完時刪掉附註、附上證據再勾。
