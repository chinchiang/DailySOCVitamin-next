# 緊急作業手冊:規則集旁路、暫時停用與還原

| 項目 | 內容 |
|---|---|
| 適用儲存庫 | `chinchiang/DailySOCVitamin-next`(2026-12 起公開;SPEC §3.5) |
| 規則集 | `main-require-pr-and-ci`,id `26299446` |
| 依據 | `SPEC.md` 決議 N-8、§10.2、`INV-45`、`AC-P08`/`AC-P12` |
| 實測證據 | `reports/evidence/l02-pull-request-bypass-probe.md`、`reports/evidence/inv45-direct-push-probe.md` |
| 線上狀態 | 旁路模式 **`pull_request`**:2026-11-01 19:01:54(臺北)已套用到線上(證據:`reports/evidence/l02-main-ruleset-put.md`、前後 JSON 備份在同目錄)。撰寫手冊時原為 `always`;第 1 節的指令能判斷你現在是哪一種 |
| 位置 | `reports/`,**不在** `docs/`,不會被部署到公開站台 |

## 0. 先看這裡:三步決策

1. **能用一般的拉取請求（PR）解決嗎?** 能就走一般流程(開 PR、等 `test` 綠燈、合併)。不要為了方便而旁路。
2. **一般流程走不通**(例如 Actions 無法回報 `test`、或 `test` 假紅燈)→ 用 **§3 旁路單一拉取請求**。這是首選的緊急手段:只放行那一個 PR,規則集對其他人與其他動作仍完整生效,且留稽核紀錄。
3. **只有需要直推、強制推送或刪除 `main`**(例如改寫歷史)→ 才用 **§4 暫時停用規則集**。這會讓整份規則集暫時失效,影響範圍最大,窗口要最短,結束必須恢復並驗證。

**絕對不要旁路的紅燈**(它們是在保護你,不是故障):

- 機密掃描失敗(`test_current_tree_has_no_secrets`):代表有機密進了提交。要當作**已外洩**處理——先作廢重發,見 S4。
- 公開守門失敗(私有內容重疊、標記掃描、路徑白名單):代表 `docs/` 內有不該公開的東西。旁路合併 = 把它部署到公開站台。

## 1. 前置:變數與現況判斷

```bash
R=chinchiang/DailySOCVitamin-next
RID=26299446

# 現在的旁路模式:應為 pull_requests_only(已於 2026-11-01 套用);若看到 always,代表被改回舊狀態,管理員可直推 main
gh api repos/$R/rulesets/$RID --jq '{enforcement,bypass_actors,current_user_can_bypass}'

# 線上規則集 vs 定義檔(唯讀)。線上與定義檔一致時沒有任何輸出
diff <(gh api repos/$R/rulesets/$RID --jq '{name,target,enforcement,conditions,rules,bypass_actors}' | python3 -m json.tool --sort-keys) \
     <(python3 -m json.tool --sort-keys .github/rulesets/main-require-pr-and-ci.json)

# main 目前套用的規則來源(應只有 26299446)與 main 的提交
gh api repos/$R/rules/branches/main --jq '[.[].ruleset_id]|unique'
gh api repos/$R/git/ref/heads/main --jq .object.sha
```

## 2. 指令的驗證狀態(請先讀,緊急時才不會被誤導)

| 指令或動作 | 狀態 | 依據 |
|---|---|---|
| 讀規則集、`current_user_can_bypass`、線上與定義檔比對 | 已實測(唯讀) | 撰寫本手冊時對線上資料執行;差異恰為旁路模式 |
| 旁路合併單一拉取請求(§3) | 已實測,**但是在 `pull_request` 模式的臨時規則集上**,不是正式的 `main` 規則集 | `l02-pull-request-bypass-probe.md`:紅燈拉取請求,`PUT /pulls/N/merge` 回 `200`,不需額外參數 |
| 查旁路的稽核紀錄(`rule-suites`) | 已實測 | 同上;旁路那一筆 `result: bypass` |
| 直推、強制推送、刪除被擋 | 已實測(臨時規則集) | 同上、`inv45-direct-push-probe.md` |
| 停用視窗腳本的控制流程(先備份、停用、恢復、命令失敗也恢復、收到 `SIGTERM` 也恢復、備份失敗不停用、規則集不是 `active` 時拒絕、恢復失敗會大聲說) | 已用**假的 `gh`** 實測;其中停用→強制推送→恢復、命令失敗保留結束碼、非 `active` 拒絕,**也已對真實 GitHub 的臨時規則集實測** | `tests/test_runbook.py`;`reports/evidence/runbook-window-drill.md` 演練 1、2、3 |
| 請求本體的轉換(只留可寫欄位) | 已對真實線上資料實測(只轉換、不送出) | 撰寫本手冊時 |
| 對正式規則集送出 `PUT`(整份取代,§5.1 區塊 1 的形式) | 已實測 | 2026-11-01 19:01:54(臺北)對 `26299446` 送出,旁路 `always` → `pull_request`;讀回逐欄位與定義檔相同,`current_user_can_bypass` 變 `pull_requests_only`;證據 `reports/evidence/l02-main-ruleset-put.md` |
| **對正式規則集做停用與恢復(§4 腳本、§5.1 區塊 0)** | **未實測** | 這些已在**臨時規則集**上演練成功;`26299446` 本身從未被停用過(上一列的 `PUT` 是整份取代,`enforcement` 維持 `active`) |
| 規則集停用後,強制推送確實成功 | 已實測(臨時規則集) | 演練 1:`+ 08e3e22...64dfb7d (forced update)`;恢復後再推送又被擋 |
| §5.1 的兩個恢復指令(從備份恢復、用定義檔整份取代) | 已實測(臨時規則集) | 演練 4、5;恢復後可寫欄位逐欄位相同 |
| 停用視窗內的操作會不會出現在 `rule-suites` | **實測:不會** | 演練 1 之後,`rule-suites` 只有被擋的嘗試,視窗內成功的強制推送沒有任何紀錄。**事故紀錄(§7)是唯一的紀錄** |
| 重建被刪除的規則集(`POST`),新 id 會改變 | 已實測(臨時規則集) | 演練 6:`26307895` → `26307943` |
| 合併頁面上的旁路選項字樣 | **未取得** | 命令列看不到瀏覽器介面;以下一律用 API |
| Actions 被封鎖時,建立拉取請求與 `PUT /pulls/N/merge` 是否仍可用 | **未實測**(推論:它們不依賴 Actions) | — |
| 改寫歷史用的工具 | 不在本手冊範圍,未驗證 | S4 |

**2026-11-01 已在臨時規則集上演練過**(證據:`reports/evidence/runbook-window-drill.md`),對正式規則集本身,已實測的是**整份取代**(2026-11-01 套用 `pull_request` 旁路);上表剩下的「未實測」主要是**對它做停用與恢復**。第一次真的停用 `main` 的規則集時,仍要特別小心。

## 3. 旁路合併單一拉取請求

前提:旁路模式為 `pull_request`(或舊的 `always`),你是管理員,該拉取請求沒有合併衝突(旁路不會解衝突)。

```bash
R=chinchiang/DailySOCVitamin-next
N=<拉取請求編號>

# 1. 確認你要合併的就是你看過的那一版
SHA=$(gh api repos/$R/pulls/$N --jq .head.sha); echo "要合併的頭提交: $SHA"
gh api repos/$R/pulls/$N --jq '{state,mergeable,mergeable_state}'    # 紅燈或未回報時 mergeable_state 為 blocked

# 2. 旁路合併(squash,綁定頭提交;不需要額外參數)
gh api -X PUT repos/$R/pulls/$N/merge -f merge_method=squash -f sha="$SHA"

# 3. 查稽核紀錄:應看到 result 為 bypass 的一筆
gh api "repos/$R/rulesets/rule-suites?time_period=day&per_page=10&ref=refs/heads/main" \
  --jq '.[]|[.pushed_at,.result,.actor_name]|@tsv'
```

- `sha` 參數讓合併綁定頭提交:若你看完後又有人推了新提交,合併會被拒,不會合併到沒看過的內容。
- 合併後來源分支會被 GitHub 自動刪除(`delete_branch_on_merge`);本機分支仍要自己清。
- **旁路合併不會跑 `test`**。如果是 Actions 故障,合併前請在本機跑 `python3 -m unittest discover -s tests`、`python3 tools/secret_scan.py`、`python3 collector/public_gate.py`,三個都過才合併。必要檢查 `test` 對拉取請求另跑規則變更紀律的兩項(AC-C08、AC-C01、AC-C09),旁路合併會默默跳過它們:先 `git fetch`,再跑 `python3 -B -m collector.rule_discipline golden --base-ref origin/main` 與 `python3 -B -m collector.rule_discipline body --body-file <說明內文檔> --base-ref origin/main`,也都要過。

## 4. 暫時停用規則集(含自動恢復)

只在**一定要直推、強制推送或刪除 `main`** 時使用。這個腳本做四件事:先備份線上規則集 → 停用 → 執行你給的命令 → **不論命令成功或失敗都恢復**。備份失敗就不會停用;規則集本來就不是 `active` 時也拒絕執行(避免「恢復」成停用)。

存成 `/tmp/ruleset-window.sh`,用 `bash /tmp/ruleset-window.sh <你的命令...>` 執行:

<!-- window-script:start -->
```bash
#!/bin/bash
# 用法: bash ruleset-window.sh <要在停用視窗內執行的命令...>
R=chinchiang/DailySOCVitamin-next
RID=26299446

if [ $# -eq 0 ]; then echo "用法: $0 <要在停用視窗內執行的命令...>" >&2; exit 2; fi
BACKUP=$(mktemp "${TMPDIR:-/tmp}/ruleset-$RID.XXXXXX.json") || exit 1

# 產生 PUT 的請求本體:只留可寫欄位,並設定 enforcement
ruleset_body() {   # ruleset_body <備份檔> <active|disabled>
  python3 - "$1" "$2" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
out = {k: d[k] for k in ("name", "target", "conditions", "rules", "bypass_actors")}
out["enforcement"] = sys.argv[2]
print(json.dumps(out, ensure_ascii=False))
PY
}

# 1) 先備份;備份失敗就不停用
gh api "repos/$R/rulesets/$RID" > "$BACKUP" || { echo "備份失敗,不停用規則集" >&2; exit 1; }
ORIG=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["enforcement"])' "$BACKUP") || exit 1
if [ "$ORIG" != "active" ]; then
  echo "規則集目前不是 active(是 $ORIG),請先查明原因再處理;不停用也不恢復" >&2
  exit 1
fi

# 2) 離開時一定恢復(命令成功、失敗、腳本收到 SIGTERM 都會執行;SIGKILL 不會)
restore() {
  if ruleset_body "$BACKUP" "$ORIG" | gh api -X PUT "repos/$R/rulesets/$RID" --input - >/dev/null; then
    echo "規則集已恢復為 $ORIG"
  else
    echo "!! 規則集恢復失敗。請立刻照手冊 §5 手動恢復;備份在 $BACKUP" >&2
  fi
}
trap restore EXIT

# 3) 停用
ruleset_body "$BACKUP" disabled | gh api -X PUT "repos/$R/rulesets/$RID" --input - >/dev/null \
  || { echo "停用失敗" >&2; exit 1; }
echo "規則集已停用(備份 $BACKUP);執行: $*"

# 4) 執行緊急命令,保留它的結束碼
"$@"
rc=$?
exit $rc
```
<!-- window-script:end -->

例:強制推送(只示範形式,實際用前先照 S4 的前置步驟):

```bash
bash /tmp/ruleset-window.sh git push --force-with-lease origin main
```

**這個腳本的限制**:命令成功、失敗、或腳本收到 `SIGTERM`(已實測;`SIGINT` 未實測)時,恢復都會執行。但若程序被強制殺掉(`SIGKILL`、`kill -9`)或斷電,恢復不會執行,規則集會停在停用狀態。

**停用視窗內的操作不會出現在 `rule-suites` 稽核紀錄**(2026-11-01 演練實測:只有被擋的嘗試有紀錄,視窗內成功的強制推送沒有)。這和旁路合併不同。所以每次使用停用視窗都**必須**寫事故紀錄(§7),那是唯一的紀錄。

看門狗(`watchdog.yml`,每 6 小時)的漂移檢查(`repo_guard ruleset`)會比對線上規則集與定義檔,含生效狀態:停用視窗若跨過一次看門狗,就會開 `ruleset-drift` 單(恢復後下一次看門狗關單)。但它最多晚 6 小時才看到;沒設 `RULESET_READ_TOKEN` 時旁路名單不比對(說明會註明「本輪未比對旁路名單」)。所以用完仍務必做 §5 的驗證;也建議設鬧鐘提醒自己。

## 5. 還原與驗證

### 5.1 手動恢復(腳本失敗、或你是手動停用的)

從腳本留下的備份恢復(把 `<備份檔>` 換成腳本印出的路徑):

```bash
R=chinchiang/DailySOCVitamin-next; RID=26299446
python3 - <備份檔> active <<'PY' | gh api -X PUT repos/$R/rulesets/$RID --input - >/dev/null
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
out = {k: d[k] for k in ("name", "target", "conditions", "rules", "bypass_actors")}
out["enforcement"] = sys.argv[2]
print(json.dumps(out, ensure_ascii=False))
PY
```

沒有備份時,從倉庫的定義檔恢復(`PUT` 是**整份取代**,所以送完整定義檔):

```bash
gh api -X PUT repos/$R/rulesets/$RID --input .github/rulesets/main-require-pr-and-ci.json >/dev/null
```

> **警告:這個定義檔的範圍是預設分支(`~DEFAULT_BRANCH`)。`RID` 只能是 `26299446`。** 把它 `PUT` 到任何其他規則集的 id,那條規則集就會被改成管 `main`——等於繞路把規則(含旁路模式)套到 `main`。演練時對臨時規則集一律改用範圍是 `probe/*` 的同形狀檔案。

如果瀏覽器可用,也可以到儲存庫的 Settings → Rules → Rulesets 把 `Enforcement status` 改回 `Active`。

### 5.2 規則集被刪除時重建

```bash
gh api -X POST repos/$R/rulesets --input .github/rulesets/main-require-pr-and-ci.json --jq .id
```

**新 id 會不同**(演練實測:`26307895` → `26307943`)。手冊、報告與日後的漂移檢查若寫死了 `26299446`,要同步更新。這個定義檔的範圍是預設分支,只用來重建 `main` 的規則集。

### 5.3 驗證清單(每次緊急操作結束都要做)

```bash
# 規則集:enforcement 為 active、旁路模式符合預期、規則四種都在
gh api repos/$R/rulesets/$RID --jq '{enforcement,current_user_can_bypass,rules:[.rules[].type]}'
# 與定義檔逐欄位一致(沒有輸出 = 一致)
diff <(gh api repos/$R/rulesets/$RID --jq '{name,target,enforcement,conditions,rules,bypass_actors}' | python3 -m json.tool --sort-keys) \
     <(python3 -m json.tool --sort-keys .github/rulesets/main-require-pr-and-ci.json)
# main 套用的規則來源仍只有這一條
gh api repos/$R/rules/branches/main --jq '[.[].ruleset_id]|unique'
# 稽核紀錄:這次操作留下了什麼(旁路合併會有 result 為 bypass;停用視窗內的操作不會有任何紀錄)
gh api "repos/$R/rulesets/rule-suites?time_period=day&per_page=20&ref=refs/heads/main" --jq '.[]|[.pushed_at,.result,.actor_name]|@tsv'
# main 的提交與預期相同、沒有多出不明的部署執行
gh api repos/$R/git/ref/heads/main --jq .object.sha
gh run list -R $R --workflow deploy-pages.yml --limit 3
```

## 6. 情境

### S1:Actions 被帳務封鎖(`test` 永遠回報不了)

**前例**:2026-10-24 起舊庫收集停擺約 8 天,原因是 Actions 帳務被封鎖,另有 3 個工作流程被手動停用。

**症狀**:拉取請求的 `test` 一直停在「Expected — Waiting for status to be reported」;`gh run list` 的執行不啟動或立刻失敗;`deploy-pages` 與 `heartbeat` 也跑不了(外部存活監控會在寬限期後通知你,這是**預期**的)。

1. 確認是平台問題:`gh run list -R $R --limit 5`,並看某個拉取請求的檢查:
   ```bash
   gh api repos/$R/commits/$(gh api repos/$R/pulls/$N --jq .head.sha)/check-runs --jq '[.check_runs[]|{name,status,conclusion}]'
   ```
2. **先處理根因**:到 GitHub 帳號的帳務設定恢復(這步只有你能做;`gh` 的權杖沒有帳務權限,需要時用 `! gh auth refresh -h github.com -s user`)。
3. 若有**必須現在合併**的修復:本機跑三項檢查(§3 最後一點),再用 **§3 旁路合併**。不要為此停用規則集。
4. 帳務恢復後:
   ```bash
   gh workflow list -R $R --all                       # 有無 disabled_manually;有的話 gh workflow enable <名稱> -R $R
   gh workflow run deploy-pages.yml -R $R --ref main  # 補一次部署(冪等)
   gh run list -R $R --workflow deploy-pages.yml --limit 3
   curl -s "https://chinchiang.github.io/DailySOCVitamin-next/data/latest.json"
   ```
5. 確認 `heartbeat` 回報步驟恢復為 `success`,`healthchecks.io` 轉回正常。
6. 做 §5.3 驗證,並寫事故紀錄(§7)。

### S2:`test` 假紅燈

**症狀**:`test` 失敗,但你確認程式沒問題(測試本身有錯、環境暫時性問題)。

1. 看失敗內容:`gh run view <run-id> -R $R --log-failed`。
2. **先判斷是不是真紅燈**:本機 `python3 -m unittest discover -s tests`。本機也紅 = 真紅燈,去修,不要旁路。
3. 若是暫時性問題:`gh run rerun <run-id> -R $R --failed`。
4. 若測試本身有錯、而修復拉取請求自己也被擋:這是旁路的正當情境——本機三項檢查全過後,用 **§3 旁路合併**修好測試的那個拉取請求(不是旁路任意其他拉取請求)。
5. **紅燈若是機密掃描或公開守門 → 不要旁路**(見 §0)。
6. 事後補一個修好根因的拉取請求,並寫事故紀錄。

### S3:想直接推一個小修正到 `main`

決議 N-8 之後這是**被擋的**(管理員也一樣,錯字也一樣)。

1. 開分支、推送、開拉取請求:
   ```bash
   git switch -c fix/<描述> origin/main
   # ...修改、提交...
   git push -u origin HEAD
   gh pr create -R $R --base main --head fix/<描述> --fill
   ```
2. 等 `test` 綠燈(通常一分鐘內),合併。來源分支會自動刪除。
3. 若 CI 在等不到(平台故障)→ 改走 S1。**不要為了省一分鐘而停用規則集。**

> 注意:旁路已於 2026-11-01 改為 `pull_request`,直推 `main` 現在會被擋。若 §1 的指令顯示 `always`,代表規則集被改回舊狀態,直推會成功,請先查明原因。

### S4:需要改寫 `main` 歷史(例如機密進了提交)

**先釐清:改寫歷史不能讓已外洩的機密失效。**

1. **先作廢重發機密**,再談歷史。含機密的提交曾出現在遠端的拉取請求分支上,視為已外洩(`SPEC.md` R-5)。
2. 判斷是否真的需要改寫。多數情況下「作廢重發 + 往後提交修正」就夠了;只有在內容本身不能留在歷史(例如個資)才改寫。
3. **備份**:`git clone --mirror https://github.com/$R.git /tmp/backup-$(date +%Y%m%d).git`。
4. 在本機改寫歷史(工具與步驟不在本手冊範圍,也未驗證;請在鏡像複製上先練習)。
5. 用 **§4 停用視窗**執行強制推送,窗口越短越好:
   ```bash
   bash /tmp/ruleset-window.sh git push --force-with-lease origin main
   ```
6. 做 **§5.3 驗證**,確認規則集已恢復。
7. 清除其他位置的舊物件:`refs/pull/*/head` 仍保存舊提交,拉取請求頁面與快取也可能留有;需聯絡 GitHub 支援(我沒有查他們的流程,以官方文件為準)。已部署到 `Pages` 的內容視為已公開。
8. 若 `docs/` 受影響,重新部署並確認站台。寫事故紀錄。

### S5:規則集本身設錯,要立刻修

1. 先看差異:§1 的比對指令。
2. **一般情況**:改定義檔 → 開拉取請求(`tests/test_ruleset_definition.py` 會把關)→ 合併 → `PUT` 套用(§5.1)→ §5.3 驗證。
3. **緊急情況**(規則集擋住了所有合併、又不是 S1):直接 `PUT` 定義檔或備份(§5.1),**事後補拉取請求**讓定義檔與線上一致。
4. 規則集被誤刪或被停用:§5.1 / §5.2。
5. 管理員永遠能在儲存庫設定頁面編輯規則集,不會被自己鎖在外面。

## 7. 事後

1. §5.3 全部驗證通過。
2. 寫一份簡短事故紀錄放進 `reports/incidents/<日期>-<主題>.md`:發生什麼、為什麼要旁路或停用、跑了哪些指令、窗口多長、如何驗證已恢復、後續行動。
3. 旁路合併與被拒的推送都在 `rulesets/rule-suites`;**停用視窗內成功的操作不在其中**(演練實測),所以停用視窗的事故紀錄不可省略。保存期限未確認,重要的就把輸出存進事故紀錄。
4. 若是 S1/S2 的暫時繞過,補拉取請求把根因修掉。

## 8. 已知限制

- **漂移檢查有空窗**:看門狗每 6 小時才比對一次規則集,中間的改動要到下一次才會開 `ruleset-drift` 單;沒設 `RULESET_READ_TOKEN` 時,旁路對象與模式的改動不會被發現。需要時用 §1 的比對指令確認。
- 本手冊假設 `gh` 已登入且權杖有 `repo` 權限(你的管理員權杖)。權杖若外洩,對方可以直接改規則集——旁路的嚴格程度防的是手滑,不是權杖被盜。
- §2 表中標「未實測」的項目,在第一次真的用之前都只是推論。
- 本手冊不涵蓋 `Pages` 站台被入侵、儲存庫被改為公開(`INV-43`)等事件。儲存庫被改為公開時,看門狗的可見度檢查(每 6 小時)會開 `repo-visibility` 單;處置不在本手冊。
