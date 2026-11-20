# AGENTS.md

臺灣資安威脅情資儀表板(DailySOCVitamin 重製版)。規格是 `SPEC.md`(依標題找,例如「附錄 E」「§6.13」);分期見「§15.1」。

## 找東西

- 票:`~/Documents/Github_local/DailySOCVitamin/.scratch/rebuild-mN/issues/NN-*.md`(在舊庫;`N` 是里程碑序號;依賴寫在每張票的 `Blocked by`)。
- 交接檔:`~/Documents/Github_local/DailySOCVitamin/.scratch/handoffs/`(在舊庫、未追蹤);新對話先讀最新的一份(檔名 `YYYY-MM-DD-mN-NN.md`,先比日期、同日再比票號 `NN`)。
- 盤點時對照 SPEC 附錄 D 的對應列(既有實作與要沿用的檔案),並查舊庫同名檔(含 `state/`)是否該帶過來。
- 改動 id 或合併規則前:`collector/ids.py` 檔頭列出以項目 id 比對的模組。
- 需要留存的草稿與報告放 `.scratch/`(未追蹤、關機不會消失);`$improve-codebase-architecture` 的架構報告放 `.scratch/architecture/`。不要放 `/tmp`,關機就清掉了。
- 變異驗證:`tools/mutrun.py`(用法與使用坑見檔頭說明)。
- 合併:使用者在提示列打 `! tools/merge.sh <拉取請求編號> [owner/repo]`(合併 → 等 `merged: true` → 在該庫的本機目錄核對;不刪分支)。
- 合併後核對:`tools/verify_merge.sh <拉取請求編號> [owner/repo]`(只讀取;部署是否觸發以合併提交與該庫 `deploy-pages.yml` 的觸發路徑判斷)。
- 寫測試預期值前:`python3 -m collector.explain "<標題>" [--summary …] [--date …]` 印出關鍵字命中、監控名單公司、受害公司、`news_relevant`、日期換算。

## 規則表

- `RULES_VERSION` 只隨黃金檔內容遞增(AC-C08),以 `python3 -B -m collector.rule_discipline golden --base-ref origin/main` 為準。
- 改動判定層檔案(清單是 `collector/rule_discipline.py` 的 `JUDGMENT_FILES`)的拉取請求（PR）:說明內文在原三段之外,另有
  「變更內容」「還原方式」「連帶影響的項目」三節,以及一行 `回放差異筆數:N`
  (取自 `python3 -B -m collector.replay --base-ref origin/main` 的第一行)。持續整合（CI）會檢查,失敗訊息會說明缺什麼;
  開 PR 前先在本機跑同一套檢查:`python3 -B -m collector.rule_discipline body --body-file <說明內文檔> --base-ref origin/main`。
- 門檻與天數只在 `rules_table.PARAMS` 定義,其他模組從這裡取值,黃金檔的 `params` 才保護得到。
- 寫檔只經 `collector/write_gate.py`。
- `docs/**` 的變動會觸發部署;與部署無關的票不要動它。

## 工作方式

- 先盤點缺漏並列出,使用者確認後才動手。
- 測試先行:先提案並確認測試縫,再一次一個紅綠循環。
- 改動的邏輯做變異驗證;存活的非等價變異補測試,再整批重跑。
- 開 PR 前跑 `mattpocock-skills:code-review`(審查依據 `CODING_STANDARDS.md` 與票),處理發現的問題後,把結果摘要寫進說明內文的證據段。
- 提交訊息與拉取請求（PR）說明內文（body）用正體中文、臺灣慣用語;說明內文固定三段:摘要／證據／合併風險。
- 合併（merge）與儲存庫設定由使用者做:不自行合併 PR、不改 GitHub Actions 權限與儲存庫設定。
  合併後用 `tools/verify_merge.sh` 核對,列出待清理的本機分支,等使用者說「確認刪除」才刪。
  核對時,說明內文寫明某個票項沒做完(不含依 SPEC 分期延後者),就在舊庫另開 PR,
  在該項行尾加「(待補:<原因>,見新庫 #N)」並保持 `- [ ]`;補完時刪掉這段附註,改附證據再勾。
