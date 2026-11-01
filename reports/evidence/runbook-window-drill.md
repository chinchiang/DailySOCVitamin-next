# 緊急作業手冊演練:停用視窗腳本與規則集 PUT(臨時規則集)

取證時間:2026-11-01 18:49–18:52(臺北時間,UTC+8)。以下為指令的原始輸出,**未經編輯**。
**對象**:臨時規則集 `drill-window`(兩個 id:`26307895`,演練 6 重建後 `26307943`;皆已刪除),規則與 `main-require-pr-and-ci` 逐項相同,範圍 `refs/heads/probe/*`,管理員旁路 `pull_request`(決議後的目標狀態)。
**正式規則集 `26299446` 全程沒有被觸碰**:演練前後的完整 JSON(含 `updated_at`)逐欄位相同;演練用的 `gh` 是包裝過的,參數出現 `26299446` 就拒絕(結束碼 99,事先實測過),護欄記錄 13 次呼叫中 0 次含該 id。

## 結果摘要

| # | 演練 | 結果 |
|---|---|---|
| 對照 | 規則集 `active` 時強制推送 `probe/drill` | **被拒**(`GH013`:`Cannot force-push to this branch`) |
| 1 | 手冊的停用視窗腳本(只把 `RID` 換成臨時規則集;與原文只差一行)執行強制推送 | **成功**:`+ 08e3e22...64dfb7d (forced update)`;腳本印出「規則集已恢復為 active」,結束碼 0。**這證實了手冊原本只是推論的一項:停用後強制推送確實放行** |
| 1 | 恢復前後的可寫欄位(`name`、`target`、`enforcement`、`conditions`、`rules`、`bypass_actors`) | **逐欄位相同**(唯讀欄位只有 `updated_at` 變) |
| 對照 | 恢復後再強制推送 | **再度被拒**,`probe/drill` 維持 `64dfb7d` |
| 2 | 腳本的命令失敗(`sh -c 'exit 3'`) | 腳本結束碼 **3**(保留),規則集已恢復 `active` |
| 3 | 規則集已是 `disabled` 時執行腳本 | **拒絕**(結束碼 1,「規則集目前不是 active」),命令未執行,規則集維持 `disabled` |
| 4 | 手冊 §5.1 區塊 0(從備份恢復) | 有效;恢復後逐欄位相同 |
| 5 | 手冊 §5.1 區塊 1(用定義檔整份取代) | 有效;恢復後逐欄位相同。**但檔案換成 `probe/*` 版,原因見發現 3** |
| 6 | 手冊 §5.2(刪除後 `POST` 重建) | 有效;**新 id 不同**:`26307895` → `26307943`;重建後 `probe/drill` 的規則來源是新 id |

## 發現(其中 1、2、3、4 已回寫到手冊)

1. **停用視窗內成功的強制推送,不會出現在 `rulesets/rule-suites`**。演練後 `probe/drill` 的評估紀錄只有兩筆被擋的嘗試(`fail`:對照組與恢復後的對照組),視窗內那一次成功的操作**沒有任何紀錄**。這和旁路合併(會有 `result: bypass`)不同。所以停用視窗的**唯一紀錄是事故紀錄**(手冊 §7),不能只靠平台的稽核。
2. 手冊 §5.1 區塊 1 沒有加 `>/dev/null`,會把整份規則集 JSON 印到終端機。無害但很吵,已補上。
3. **安全陷阱**:手冊 §5.1 區塊 1 與 §5.2 寫的是 `--input .github/rulesets/main-require-pr-and-ci.json`。那個檔案的範圍是預設分支(`~DEFAULT_BRANCH`)。**如果把它 `PUT` 到任何其他規則集的 id,那條規則集就會被改成管 `main`**——等於繞路把旁路模式變更套到 `main`。演練時改用範圍是 `probe/*` 的同形狀檔案,並事先檢查範圍。手冊已加警語:只能 `PUT` 給 `26299446`。
4. 腳本的真實失敗路徑(命令失敗保留結束碼、非 `active` 拒絕)原本只用假的 `gh` 測過,現在對真實 GitHub 也驗證了。
5. 我的清理腳本有個瑕疵:對已經被刪掉的規則集 `26307895`(演練 6 已刪)收到 `404`,卻仍印「已刪除」(它不看結果就印)。結果不受影響,下方原始輸出可見。

## 仍未實測(誠實清單)

- **對正式規則集 `26299446` 本身送出 `PUT`**:本演練證明了 `PUT` 的機制與腳本,但對象是臨時規則集。
- 備份失敗路徑(`GET` 失敗時不停用):只用假的 `gh` 測過,真實 GitHub 沒辦法安全地製造它。
- `SIGTERM`、`SIGINT` 在真實環境中途斷開:只用假的 `gh` 測過 `SIGTERM`。
- 合併頁面上的旁路選項字樣(命令列看不到)。

## 護欄記錄(經過包裝 `gh` 的呼叫)

```
[2026-11-01T10:49:55Z] gh api repos/chinchiang/DailySOCVitamin-next/rulesets/26307895
[2026-11-01T10:49:55Z] gh api -X PUT repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 --input -
[2026-11-01T10:50:00Z] gh api -X PUT repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 --input -
[2026-11-01T10:50:52Z] gh api repos/chinchiang/DailySOCVitamin-next/rulesets/26307895
[2026-11-01T10:50:52Z] gh api -X PUT repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 --input -
[2026-11-01T10:50:53Z] gh api -X PUT repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 --input -
[2026-11-01T10:50:55Z] gh api -X PUT repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 --input /tmp/drill/body.disabled.json --jq {enforcement}
[2026-11-01T10:50:56Z] gh api repos/chinchiang/DailySOCVitamin-next/rulesets/26307895
[2026-11-01T10:51:13Z] gh api -X PUT repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 --input -
[2026-11-01T10:51:35Z] gh api -X PUT repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 --input /tmp/drill/body.disabled.json --jq {enforcement}
[2026-11-01T10:51:36Z] gh api -X PUT repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 --input /tmp/drill/temp-ruleset.json
[2026-11-01T10:51:54Z] gh api -X DELETE repos/chinchiang/DailySOCVitamin-next/rulesets/26307895
[2026-11-01T10:51:56Z] gh api -X POST repos/chinchiang/DailySOCVitamin-next/rulesets --input /tmp/drill/temp-ruleset.json --jq .id
```

## 護欄的事前實測

演練開始前,我在準備階段跑過一次護欄測試(印在終端機,當時沒有存進原始輸出)。**存檔時重跑一次**,護欄在轉交給真的 `gh` 之前就拒絕,不會碰到 GitHub:

```
$ PATH=/tmp/drill/bin:$PATH bash -c 'gh api repos/x/rulesets/26299446'
GUARD: 拒絕觸碰正式規則集 26299446(演練只能動臨時規則集)
[結束碼 99]
```

## 原始輸出

## 演練設備:臨時規則集 drill-window(id 26307895),規則與 main-require-pr-and-ci 逐項相同,範圍 refs/heads/probe/*,管理員旁路 pull_request(決議後的目標狀態)

### 臨時規則集的範圍、旁路與目前使用者的旁路能力
時間: 2026-11-01T10:49:31Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 --jq {name,enforcement,include:.conditions.ref_name.include,bypass_actors,current_user_can_bypass,rules:[.rules[].type]}
{"bypass_actors":[{"actor_id":5,"actor_type":"RepositoryRole","bypass_mode":"pull_request"}],"current_user_can_bypass":"pull_requests_only","enforcement":"active","include":["refs/heads/probe/*"],"name":"drill-window","rules":["deletion","non_fast_forward","pull_request","required_status_checks"]}
[結束碼 0]

## 對照組:停用視窗之前,強制推送受保護的 probe/drill 應被擋

### 前提:本機分岔提交與遠端 probe/drill 無共同祖先
時間: 2026-11-01T10:49:48Z
$ bash -c git merge-base HEAD origin/probe/drill || echo "(無共同祖先)"
(無共同祖先)
[結束碼 0]

### 對照組:規則集 active 時強制推送(應被拒)
時間: 2026-11-01T10:49:48Z
$ git push --force origin HEAD:refs/heads/probe/drill
remote: error: GH013: Repository rule violations found for refs/heads/probe/drill.        
remote: Review all repository rules at https://github.com/chinchiang/DailySOCVitamin-next/rules?ref=refs%2Fheads%2Fprobe%2Fdrill        
remote: 
remote: - Cannot force-push to this branch        
remote: 
remote: - Changes must be made through a pull request.        
remote: 
remote: - Required status check "test" is expected.        
remote: 
To https://github.com/chinchiang/DailySOCVitamin-next.git
 ! [remote rejected] HEAD -> probe/drill (push declined due to repository rule violations)
error: failed to push some refs to 'https://github.com/chinchiang/DailySOCVitamin-next.git'
[結束碼 1]

### 對照組之後:probe/drill 仍是 08e3e22
時間: 2026-11-01T10:49:52Z
$ git ls-remote --heads origin probe/drill
08e3e2208e4e9a991543d2a89062b612407b74da	refs/heads/probe/drill
[結束碼 0]

## 演練 1:手冊的停用視窗腳本(只把 RID 換成臨時規則集)。命令 = 強制推送分岔提交到 probe/drill
(用包裝過的 gh,正式規則集 id 出現在參數就拒絕)

### 執行停用視窗腳本
時間: 2026-11-01T10:49:54Z
$ bash window.sh git push --force origin HEAD:refs/heads/probe/drill
規則集已停用(備份 /tmp/ruleset-26307895.m7oydX.json);執行: git push --force origin HEAD:refs/heads/probe/drill
To https://github.com/chinchiang/DailySOCVitamin-next.git
 + 08e3e22...64dfb7d HEAD -> probe/drill (forced update)
規則集已恢復為 active
[結束碼 0]

### 視窗之後:probe/drill 的提交(若強制推送成功,應等於分岔提交 64dfb7d)
時間: 2026-11-01T10:50:01Z
$ git ls-remote --heads origin probe/drill
64dfb7dae29a686ab7d7cad04fc2942b30a2771e	refs/heads/probe/drill
[結束碼 0]

### 視窗之後:臨時規則集 enforcement(應已恢復為 active)
時間: 2026-11-01T10:50:04Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 --jq {enforcement,bypass_actors,current_user_can_bypass}
{"bypass_actors":[{"actor_id":5,"actor_type":"RepositoryRole","bypass_mode":"pull_request"}],"current_user_can_bypass":"pull_requests_only","enforcement":"active"}
[結束碼 0]

## 恢復後的比對:演練前後,臨時規則集的可寫欄位是否逐欄位相同(排除 updated_at 等唯讀欄位)
可寫欄位逐一比對:
  name           相同
  target         相同
  enforcement    相同
  conditions     相同
  rules          相同
  bypass_actors  相同
全部相同
唯讀欄位的變化(預期只有 updated_at): ['updated_at']

## 恢復後的對照組:保護回來了嗎?再做一次強制推送,應被擋

### 恢復後強制推送(應被拒)
時間: 2026-11-01T10:50:22Z
$ git push --force origin HEAD:refs/heads/probe/drill
remote: error: GH013: Repository rule violations found for refs/heads/probe/drill.        
remote: Review all repository rules at https://github.com/chinchiang/DailySOCVitamin-next/rules?ref=refs%2Fheads%2Fprobe%2Fdrill        
remote: 
remote: - Cannot force-push to this branch        
remote: 
remote: - Changes must be made through a pull request.        
remote: 
remote: - Required status check "test" is expected.        
remote: 
To https://github.com/chinchiang/DailySOCVitamin-next.git
 ! [remote rejected] HEAD -> probe/drill (push declined due to repository rule violations)
error: failed to push some refs to 'https://github.com/chinchiang/DailySOCVitamin-next.git'
[結束碼 1]

### 之後 probe/drill 仍是演練 1 留下的 64dfb7d
時間: 2026-11-01T10:50:25Z
$ git ls-remote --heads origin probe/drill
64dfb7dae29a686ab7d7cad04fc2942b30a2771e	refs/heads/probe/drill
[結束碼 0]

## 稽核紀錄:停用視窗內的強制推送,在 rule-suites 看得到什麼?

### probe/drill 的規則評估紀錄
時間: 2026-11-01T10:50:27Z
$ bash -c gh api 'repos/chinchiang/DailySOCVitamin-next/rulesets/rule-suites?time_period=day&per_page=20&ref=refs/heads/probe/drill' --jq '.[]|[.pushed_at,.result,.actor_name]|@tsv'
2026-11-01T18:50:25+08:00	fail	chinchiang
2026-11-01T18:49:52+08:00	fail	chinchiang
[結束碼 0]

## 演練 2:命令失敗(結束碼 3)時,腳本是否仍恢復並保留結束碼——對真實 GitHub 實測

### 執行停用視窗腳本,命令 = sh -c 'exit 3'
時間: 2026-11-01T10:50:52Z
規則集已停用(備份 /tmp/ruleset-26307895.flsABk.json);執行: sh -c exit 3
規則集已恢復為 active
[腳本結束碼 3]

### 命令失敗後:臨時規則集 enforcement(應已恢復為 active)
時間: 2026-11-01T10:50:55Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 --jq {enforcement}
{"enforcement":"active"}
[結束碼 0]

## 演練 3:規則集本來就不是 active 時,腳本應拒絕(不停用、不『恢復』、不執行命令)。先用手動 PUT 停用臨時規則集

### 手動 PUT 停用臨時規則集(直接送請求本體)
時間: 2026-11-01T10:50:55Z
$ bash -c PATH=/tmp/drill/bin:$PATH gh api -X PUT repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 --input /tmp/drill/body.disabled.json --jq '{enforcement}'
{"enforcement":"disabled"}
[結束碼 0]

### 在『已停用』狀態下執行停用視窗腳本,命令 = echo SHOULD-NOT-RUN
時間: 2026-11-01T10:50:56Z
規則集目前不是 active(是 disabled),請先查明原因再處理;不停用也不恢復
[腳本結束碼 1]
命令有沒有被執行(輸出含 SHOULD-NOT-RUN 的行數,應為 0 的『執行』;訊息本身會出現在『執行:』字樣)→ 0

### 拒絕之後:臨時規則集仍是 disabled(腳本沒有『恢復』成別的值)
時間: 2026-11-01T10:50:57Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 --jq {enforcement}
{"enforcement":"disabled"}
[結束碼 0]

## 演練 4:§5.1 第一個指令區塊——『從備份恢復』(手冊原文,只換備份檔路徑與 id)。起點:臨時規則集是 disabled
R=chinchiang/DailySOCVitamin-next; RID=26307895
python3 - /tmp/drill/temp.before.full.json active <<'PY' | gh api -X PUT repos/$R/rulesets/$RID --input - >/dev/null
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
out = {k: d[k] for k in ("name", "target", "conditions", "rules", "bypass_actors")}
out["enforcement"] = sys.argv[2]
print(json.dumps(out, ensure_ascii=False))
PY

### 恢復前:enforcement
時間: 2026-11-01T10:51:13Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 --jq {enforcement}
{"enforcement":"disabled"}
[結束碼 0]

### 執行 §5.1 區塊 0
時間: 2026-11-01T10:51:13Z
[結束碼 0]

### 恢復後:enforcement(應為 active)
時間: 2026-11-01T10:51:14Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 --jq {enforcement}
{"enforcement":"active"}
[結束碼 0]
手動恢復後,可寫欄位與演練前逐欄位比對: 全部相同

## 演練 5:§5.1 第二個指令區塊——『用定義檔整份取代』(手冊原文;檔案換成同形狀、範圍為 probe/* 的 temp-ruleset.json,原因見安全檢查)。起點:先手動停用

### 先手動停用
時間: 2026-11-01T10:51:35Z
$ bash -c PATH=/tmp/drill/bin:$PATH gh api -X PUT repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 --input /tmp/drill/body.disabled.json --jq '{enforcement}'
{"enforcement":"disabled"}
[結束碼 0]
R=chinchiang/DailySOCVitamin-next; RID=26307895
gh api -X PUT repos/$R/rulesets/$RID --input /tmp/drill/temp-ruleset.json

### 執行 §5.1 區塊 1
時間: 2026-11-01T10:51:36Z
{"id":26307895,"name":"drill-window","target":"branch","source_type":"Repository","source":"chinchiang/DailySOCVitamin-next","enforcement":"active","conditions":{"ref_name":{"exclude":[],"include":["refs/heads/probe/*"]}},"rules":[{"type":"deletion"},{"type":"non_fast_forward"},{"type":"pull_request","parameters":{"required_approving_review_count":0,"dismiss_stale_reviews_on_push":false,"required_reviewers":[],"require_code_owner_review":false,"require_last_push_approval":false,"required_review_thread_resolution":false,"require_extra_approval_for_unattributed_changes":false,"allowed_merge_methods":["merge","squash","rebase"]}},{"type":"required_status_checks","parameters":{"strict_required_status_checks_policy":false,"do_not_enforce_on_create":false,"required_status_checks":[{"context":"test","integration_id":15368}]}}],"node_id":"RRS_lACqUmVwb3NpdG9yec5V6r4WzgGRbTc","created_at":"2026-11-01T18:49:31.396+08:00","updated_at":"2026-11-01T18:51:37.815+08:00","bypass_actors":[{"actor_id":5,"actor_type":"RepositoryRole","bypass_mode":"pull_request"}],"current_user_can_bypass":"pull_requests_only","_links":{"self":{"href":"https://api.github.com/repos/chinchiang/DailySOCVitamin-next/rulesets/26307895"},"html":{"href":"https://github.com/chinchiang/DailySOCVitamin-next/rules/26307895"}}}[結束碼 0]
定義檔整份取代後,enforcement = active | 可寫欄位與演練前逐欄位比對: 全部相同

## 演練 6:§5.2 規則集被刪時重建。先刪除臨時規則集(模擬被誤刪),再用手冊的 POST 指令(檔案換成 probe/* 版)重建;驗證新 id 不同

### 模擬誤刪:刪除臨時規則集 26307895
時間: 2026-11-01T10:51:54Z
$ bash -c PATH=/tmp/drill/bin:$PATH gh api -X DELETE repos/chinchiang/DailySOCVitamin-next/rulesets/26307895 && echo 已刪除
已刪除
[結束碼 0]

### 刪除後:probe/drill 沒有規則集保護(套用規則來源應為空)
時間: 2026-11-01T10:51:55Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rules/branches/probe/drill --jq [.[]|.ruleset_id]|unique
[]
[結束碼 0]
R=chinchiang/DailySOCVitamin-next
gh api -X POST repos/$R/rulesets --input /tmp/drill/temp-ruleset.json --jq .id

### 執行 §5.2 重建
時間: 2026-11-01T10:51:56Z
26307943
新 id = 26307943;舊 id = 26307895;是否不同: 是

### 重建後:probe/drill 的規則來源(應為新 id 26307943)
時間: 2026-11-01T10:51:57Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rules/branches/probe/drill --jq [.[]|.ruleset_id]|unique
[26307943]
[結束碼 0]

### 重建後:新規則集內容
時間: 2026-11-01T10:51:57Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets/26307943 --jq {name,enforcement,include:.conditions.ref_name.include,bypass_actors,rules:[.rules[].type]}
{"bypass_actors":[{"actor_id":5,"actor_type":"RepositoryRole","bypass_mode":"pull_request"}],"enforcement":"active","include":["refs/heads/probe/*"],"name":"drill-window","rules":["deletion","non_fast_forward","pull_request","required_status_checks"]}
[結束碼 0]

## 清理:先刪所有臨時規則集,再刪探針分支

### 執行清理腳本
時間: 2026-11-01T10:52:15Z
{"message":"Not Found","documentation_url":"https://docs.github.com/rest/repos/rules#delete-a-repository-ruleset","status":"404"}gh: Not Found (HTTP 404)
臨時規則集 26307895 已刪除
臨時規則集 26307943 已刪除
已刪除分支 probe/drill
--- 清理後
  refs/heads/main 08e3e22
  規則集 26299446 main-require-pr-and-ci

## 收尾驗證

### git ls-remote --heads origin(應只剩 main)
時間: 2026-11-01T10:52:26Z
$ git ls-remote --heads https://github.com/chinchiang/DailySOCVitamin-next.git
08e3e2208e4e9a991543d2a89062b612407b74da	refs/heads/main
[結束碼 0]

### gh api:main 的提交(演練開始前為 08e3e2208e4e9a991543d2a89062b612407b74da)
時間: 2026-11-01T10:52:28Z
$ gh api repos/chinchiang/DailySOCVitamin-next/git/ref/heads/main --jq .object.sha
08e3e2208e4e9a991543d2a89062b612407b74da
[結束碼 0]

### 規則集(應只剩正式的 26299446)
時間: 2026-11-01T10:52:29Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets --jq .[]|"\(.id) \(.name) \(.enforcement)"
26299446 main-require-pr-and-ci active
[結束碼 0]

### 套用到 main 的規則來源(仍只有正式規則集)
時間: 2026-11-01T10:52:29Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rules/branches/main --jq [.[]|.ruleset_id]|unique
[26299446]
[結束碼 0]

## 正式規則集 26299446 演練前後的逐欄位比對(含 updated_at:若有人 PUT 過它,updated_at 會變)
兩份完整 JSON(含 updated_at)是否逐欄位相同: 是
旁路: always | enforcement: active | updated_at: 2026-11-01T11:37:26.866+08:00

### 演練期間的部署執行(最新一筆應仍是 41278307334)
時間: 2026-11-01T10:52:30Z
$ gh run list -R chinchiang/DailySOCVitamin-next --workflow deploy-pages.yml --limit 1 --json databaseId,createdAt --jq .[]|"\(.databaseId) \(.createdAt)"
41278307334 2026-11-01T05:47:58Z
[結束碼 0]

### 演練期間的拉取請求(應沒有新開的;開啟中 0 個)
時間: 2026-11-01T10:52:31Z
$ gh pr list -R chinchiang/DailySOCVitamin-next --state open --json number --jq length
0
[結束碼 0]

## 護欄紀錄:演練期間經過包裝 gh 的呼叫,是否有任何一次碰到正式規則集 26299446
經過包裝 gh 的呼叫總數: 13
參數含正式規則集 id 的呼叫: 0(被護欄拒絕的不會寫進記錄)
=> main 與演練開始前完全相同(08e3e22)
