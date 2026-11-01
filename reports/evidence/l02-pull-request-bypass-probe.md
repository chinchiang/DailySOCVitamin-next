# L-02 旁路模式探針:`pull_request` 模式的原始輸出

取證時間:2026-11-01 15:19–15:27(臺北時間,UTC+8)。以下為指令的原始輸出;只在第 1 次「推送來源分支」那一段加註了操作失誤的說明。

**目的**:在不動正式規則集的前提下,驗證把管理員旁路由 `always` 改成 `pull_request` 之後,擁有者(管理員)的行為。
**設備**:規則與正式規則集 `main-require-pr-and-ci` 逐項相同(程式比對)的臨時規則集 `probe-pr-bypass`(已刪除),範圍 `refs/heads/probe/*`,管理員旁路模式 `pull_request`。

## 結果摘要

| 項目 | 結果 |
|---|---|
| 臨時規則集下 `current_user_can_bypass` | `pull_requests_only`(正式規則集為 `always`) |
| 管理員直推受保護分支 | **被拒**(`GH013`) |
| 管理員刪除受保護分支 | **被拒**(`Cannot delete this branch`) |
| 管理員強制推送受保護分支 | **被拒**(`Cannot force-push to this branch`) |
| 紅燈拉取請求(`test` 失敗,`BLOCKED`)旁路合併 | **成功**:不帶任何額外參數的 `PUT /pulls/N/merge`(squash + `sha`)回 `HTTP 200`;同樣呼叫在無旁路規則集下曾回 `405` |
| 稽核紀錄 | 有,用 `rulesets/rule-suites` 查:旁路那一筆 `result: bypass`,明細顯示 `required_status_checks` 為 `fail` 但被放行;被拒的直推記為 `fail` |
| 合併後來源分支 | 被 GitHub 自動刪除(`delete_branch_on_merge` 的第一次線上實證) |
| `main` 近 30 天的規則評估 | 10 筆全部 `pass`,0 筆旁路(新庫才建立約一天,樣本很小) |

## 已知限制(未能取得的資訊)

- **合併頁面上的旁路選項字樣**:命令列看不到瀏覽器介面,沒有取得。
- `viewerCanMergeAsAdmin` 在這個情境回 `false`,**但旁路合併實際成功**,所以不要用這個欄位判斷能否旁路。
- 稽核紀錄只在 `rulesets/rule-suites` 看過;未確認它的保存期限。
- 時間戳為各指令執行當下的 UTC 時間。

## 原始輸出

## 探針設備:臨時規則集 probe-pr-bypass(id 26303463),規則與 main-require-pr-and-ci 逐項相同,範圍 refs/heads/probe/*;管理員旁路模式 pull_request(正式版為 always)

### 規則集設定與目前使用者的旁路能力
時間: 2026-11-01T07:19:18Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets/26303463 --jq {name,enforcement,include:.conditions.ref_name.include,bypass_actors,current_user_can_bypass,rules:[.rules[].type]}
{"bypass_actors":[{"actor_id":5,"actor_type":"RepositoryRole","bypass_mode":"pull_request"}],"current_user_can_bypass":"pull_requests_only","enforcement":"active","include":["refs/heads/probe/*"],"name":"probe-pr-bypass","rules":["deletion","non_fast_forward","pull_request","required_status_checks"]}
[結束碼 0]

## 對照組:同一個提交推到不在規則集範圍內的 scratch/ctrl(應成功)

### 對照組:推送到 scratch/ctrl
時間: 2026-11-01T07:19:18Z
$ git push origin HEAD:refs/heads/scratch/ctrl
remote: 
remote: Create a pull request for 'scratch/ctrl' on GitHub by visiting:        
remote:      https://github.com/chinchiang/DailySOCVitamin-next/pull/new/scratch/ctrl        
remote: 
To https://github.com/chinchiang/DailySOCVitamin-next.git
 * [new branch]      HEAD -> scratch/ctrl
[結束碼 0]

## 實驗 1:管理員直推 probe/direct(旁路模式 pull_request,應被拒——旁路只適用於拉取請求)

### 實驗 1:直推 probe/direct
時間: 2026-11-01T07:19:21Z
$ git push origin HEAD:refs/heads/probe/direct
remote: error: GH013: Repository rule violations found for refs/heads/probe/direct.        
remote: Review all repository rules at https://github.com/chinchiang/DailySOCVitamin-next/rules?ref=refs%2Fheads%2Fprobe%2Fdirect        
remote: 
remote: - Changes must be made through a pull request.        
remote: 
remote: - Required status check "test" is expected.        
remote: 
To https://github.com/chinchiang/DailySOCVitamin-next.git
 ! [remote rejected] HEAD -> probe/direct (push declined due to repository rule violations)
error: failed to push some refs to 'https://github.com/chinchiang/DailySOCVitamin-next.git'
[結束碼 1]

### 實驗 1 之後:probe/direct 的提交(應仍為 45b6ecc)
時間: 2026-11-01T07:19:23Z
$ git ls-remote --heads origin probe/direct
45b6ecc6575637fed0e954f04bbd64db634ffef5	refs/heads/probe/direct
[結束碼 0]

## 實驗 2:管理員刪除 probe/direct(應被拒)

### 實驗 2:刪除 probe/direct
時間: 2026-11-01T07:19:25Z
$ git push origin --delete probe/direct
remote: error: GH013: Repository rule violations found for refs/heads/probe/direct.        
remote: Review all repository rules at https://github.com/chinchiang/DailySOCVitamin-next/rules?ref=refs%2Fheads%2Fprobe%2Fdirect        
remote: 
remote: - Cannot delete this branch        
remote: 
To https://github.com/chinchiang/DailySOCVitamin-next.git
 ! [remote rejected] probe/direct (push declined due to repository rule violations)
error: failed to push some refs to 'https://github.com/chinchiang/DailySOCVitamin-next.git'
[結束碼 1]

### 實驗 2 之後:probe/direct 是否仍在
時間: 2026-11-01T07:19:28Z
$ git ls-remote --heads origin probe/direct
45b6ecc6575637fed0e954f04bbd64db634ffef5	refs/heads/probe/direct
[結束碼 0]

## 實驗 3:管理員強制推送(本機提交與遠端歷史無共同祖先,應被拒)

### 實驗 3 的前提:與遠端 probe/direct 無共同祖先
時間: 2026-11-01T07:19:30Z
$ bash -c git merge-base HEAD origin/probe/direct || echo "(無共同祖先)"
(無共同祖先)
[結束碼 0]

### 實驗 3:強制推送 probe/direct
時間: 2026-11-01T07:19:30Z
$ git push --force origin HEAD:refs/heads/probe/direct
remote: error: GH013: Repository rule violations found for refs/heads/probe/direct.        
remote: Review all repository rules at https://github.com/chinchiang/DailySOCVitamin-next/rules?ref=refs%2Fheads%2Fprobe%2Fdirect        
remote: 
remote: - Cannot force-push to this branch        
remote: 
remote: - Changes must be made through a pull request.        
remote: 
remote: - Required status check "test" is expected.        
remote: 
To https://github.com/chinchiang/DailySOCVitamin-next.git
 ! [remote rejected] HEAD -> probe/direct (push declined due to repository rule violations)
error: failed to push some refs to 'https://github.com/chinchiang/DailySOCVitamin-next.git'
[結束碼 1]

### 實驗 3 之後:probe/direct 的提交(應仍為 45b6ecc)
時間: 2026-11-01T07:19:33Z
$ git ls-remote --heads origin probe/direct
45b6ecc6575637fed0e954f04bbd64db634ffef5	refs/heads/probe/direct
[結束碼 0]

## 實驗 4:紅燈拉取請求的旁路合併。來源分支 scratch/pr-head(不在規則集範圍內)→ 基底 probe/base(受 probe-pr-bypass 保護)

### 推送來源分支 scratch/pr-head(第 1 次嘗試——操作失誤,與規則集無關)
註:本機停在上一步的孤立分支 diverged,git checkout -b 因工作樹殘留檔案而靜默失敗,所以本機沒有 scratch/pr-head 分支可推。遠端未被改動,也沒有開出拉取請求。以下為原始輸出,下方「重做」才是有效的實驗。
時間: 2026-11-01T07:19:52Z
$ git push -u origin scratch/pr-head
error: src refspec scratch/pr-head does not match any
error: failed to push some refs to 'https://github.com/chinchiang/DailySOCVitamin-next.git'
[結束碼 1]

## 實驗 4(重做):紅燈拉取請求的旁路合併。來源分支 scratch/pr-head(不在規則集範圍內)→ 基底 probe/base(受 probe-pr-bypass 保護)

### 推送來源分支 scratch/pr-head
時間: 2026-11-01T07:25:28Z
$ git push -u origin scratch/pr-head
remote: 
remote: Create a pull request for 'scratch/pr-head' on GitHub by visiting:        
remote:      https://github.com/chinchiang/DailySOCVitamin-next/pull/new/scratch/pr-head        
remote: 
To https://github.com/chinchiang/DailySOCVitamin-next.git
 * [new branch]      scratch/pr-head -> scratch/pr-head
branch 'scratch/pr-head' set up to track 'origin/scratch/pr-head'.
[結束碼 0]

### test 檢查結論(預期 failure)
時間: 2026-11-01T07:25:59Z
$ bash -c echo 'test='failure
test=failure
[結束碼 0]

### REST:合併狀態(預期 blocked)
時間: 2026-11-01T07:25:59Z
$ gh api repos/chinchiang/DailySOCVitamin-next/pulls/18 --jq {state,merged,mergeable,mergeable_state}
{"mergeable":true,"mergeable_state":"blocked","merged":false,"state":"open"}
[結束碼 0]

### GraphQL:對目前使用者的合併相關訊號
時間: 2026-11-01T07:26:00Z
$ gh api graphql -f query=query{repository(owner:"chinchiang",name:"DailySOCVitamin-next"){pullRequest(number:18){mergeStateStatus mergeable viewerCanMergeAsAdmin isDraft reviewDecision}}}
{"data":{"repository":{"pullRequest":{"mergeStateStatus":"BLOCKED","mergeable":"MERGEABLE","viewerCanMergeAsAdmin":false,"isDraft":false,"reviewDecision":null}}}}
[結束碼 0]
'動作未以完整 SHA 固定: actions/checkout@v7'
+ ['動作未以完整 SHA 固定: actions/checkout@v7']

## 合併嘗試 1:REST 合併,不帶任何額外參數(squash、綁定 head 提交)。同樣的呼叫在『無旁路』規則集下曾回 405

### 嘗試 1:PUT /pulls/18/merge(squash + sha)
時間: 2026-11-01T07:26:14Z
$ bash -c gh api -X PUT repos/chinchiang/DailySOCVitamin-next/pulls/18/merge -f merge_method=squash -f sha=259bc3c252d28ced4a8f3ef7c64d4bfb299ba2f6 -i 2>&1 | sed -n '1p;/^{/,$p' | head -6
HTTP/2.0 200 OK
{"sha":"37ce1c16b3bcf5e69cd1aed5cfedded754c07c21","merged":true,"message":"Pull Request successfully merged"}
[結束碼 0]

### 嘗試 1 之後:拉取請求狀態
時間: 2026-11-01T07:26:17Z
$ gh api repos/chinchiang/DailySOCVitamin-next/pulls/18 --jq {state,merged,merged_at,merge_commit_sha}
{"merge_commit_sha":"37ce1c16b3bcf5e69cd1aed5cfedded754c07c21","merged":true,"merged_at":"2026-11-01T07:26:16Z","state":"closed"}
[結束碼 0]

### 嘗試 1 之後:probe/base 的提交(合併成功則會前進)
時間: 2026-11-01T07:26:18Z
$ git ls-remote --heads origin probe/base
37ce1c16b3bcf5e69cd1aed5cfedded754c07c21	refs/heads/probe/base
[結束碼 0]

## 稽核紀錄:規則集的評估紀錄(rule suites)。官方說 exempt 不會建立旁路稽核紀錄,反推其他模式會建立;這裡實測在哪裡看得到

### 規則評估紀錄清單(最近的幾筆:時間、對象分支、結果)
時間: 2026-11-01T07:26:35Z
$ bash -c gh api 'repos/chinchiang/DailySOCVitamin-next/rulesets/rule-suites?time_period=day&per_page=20' --jq '.[]|[.pushed_at,.ref,.evaluation_result,.result,.actor_name]|@tsv' 2>&1 | head -20
2026-11-01T15:26:16+08:00	refs/heads/probe/base		bypass	chinchiang
2026-11-01T15:19:33+08:00	refs/heads/probe/direct		fail	chinchiang
2026-11-01T15:19:28+08:00	refs/heads/probe/direct		fail	chinchiang
2026-11-01T15:19:23+08:00	refs/heads/probe/direct		fail	chinchiang
2026-11-01T15:09:35+08:00	refs/heads/main		pass	chinchiang
2026-11-01T15:06:09+08:00	refs/heads/probe/direct		fail	chinchiang
2026-11-01T15:06:04+08:00	refs/heads/probe/direct		fail	chinchiang
2026-11-01T15:06:00+08:00	refs/heads/probe/direct		fail	chinchiang
2026-11-01T15:05:44+08:00	refs/heads/probe/direct		fail	chinchiang
2026-11-01T14:55:57+08:00	refs/heads/probe/base		fail	chinchiang
2026-11-01T14:54:19+08:00	refs/heads/probe/base		fail	chinchiang
2026-11-01T13:31:24+08:00	refs/heads/main		pass	chinchiang
2026-11-01T13:08:37+08:00	refs/heads/main		pass	chinchiang
2026-11-01T12:41:39+08:00	refs/heads/main		pass	chinchiang
2026-11-01T12:37:04+08:00	refs/heads/main		pass	chinchiang
2026-11-01T12:36:50+08:00	refs/heads/main		pass	chinchiang
2026-11-01T12:21:41+08:00	refs/heads/main		pass	chinchiang
2026-11-01T12:18:24+08:00	refs/heads/main		pass	chinchiang
2026-11-01T12:11:05+08:00	refs/heads/main		pass	chinchiang
2026-11-01T11:54:05+08:00	refs/heads/main		pass	chinchiang
[結束碼 0]

### 旁路那一筆的明細
時間: 2026-11-01T07:26:36Z
$ bash -c gh api repos/chinchiang/DailySOCVitamin-next/rulesets/rule-suites/4840017152 --jq '{id,actor_name,ref,before_sha,after_sha,result,evaluation_result,rule_evaluations:[.rule_evaluations[]|{rule_type:.rule_source.type,rule:.rule_type,result,enforcement}]}' 2>&1 | head -30
{"actor_name":"chinchiang","after_sha":"37ce1c16b3bcf5e69cd1aed5cfedded754c07c21","before_sha":"45b6ecc6575637fed0e954f04bbd64db634ffef5","evaluation_result":null,"id":4840017152,"ref":"refs/heads/probe/base","result":"bypass","rule_evaluations":[{"enforcement":"active","result":"fail","rule":"required_status_checks","rule_type":"ruleset"},{"enforcement":"active","result":"pass","rule":"pull_request","rule_type":"ruleset"},{"enforcement":"active","result":"pass","rule":"non_fast_forward","rule_type":"ruleset"},{"enforcement":"active","result":"pass","rule":"deletion","rule_type":"ruleset"}]}
[結束碼 0]

## 自動刪除分支:拉取請求已合併,來源分支 scratch/pr-head 是否被 GitHub 刪除?(delete_branch_on_merge=true,這是它的第一次線上實測)

### 合併後遠端是否仍有 scratch/pr-head
時間: 2026-11-01T07:26:37Z
$ bash -c git ls-remote --heads origin scratch/pr-head | wc -l | sed 's/^/scratch\/pr-head 在遠端的行數: /'
scratch/pr-head 在遠端的行數: 0
[結束碼 0]

### 遠端現有分支
時間: 2026-11-01T07:26:39Z
$ git ls-remote --heads origin
3c14b82b50bc02df82c518812e954628bf43eda5	refs/heads/docs/m0-l05-delete-branch-on-merge
45b6ecc6575637fed0e954f04bbd64db634ffef5	refs/heads/main
37ce1c16b3bcf5e69cd1aed5cfedded754c07c21	refs/heads/probe/base
45b6ecc6575637fed0e954f04bbd64db634ffef5	refs/heads/probe/direct
7f4c0028d581108cf5676e0a1bf0c7c6bef64fb5	refs/heads/scratch/ctrl
[結束碼 0]

## 附帶查詢:main 上有沒有旁路過(近 30 天內 result 為 bypass 的規則評估)

### main 的旁路紀錄筆數與 main 的評估結果分布
時間: 2026-11-01T07:26:58Z
$ bash -c gh api 'repos/chinchiang/DailySOCVitamin-next/rulesets/rule-suites?time_period=month&per_page=100&ref=refs/heads/main' --jq '[.[]|.result]|group_by(.)|map({result:.[0],count:length})' 2>&1
[{"count":10,"result":"pass"}]
[結束碼 0]

## 清理:先刪規則集,再刪 probe/direct、probe/base、scratch/ctrl

### 執行清理腳本
時間: 2026-11-01T07:26:59Z
規則集 26303463 已刪除
已刪除分支 probe/direct
已刪除分支 probe/base
已刪除分支 scratch/ctrl
--- 清理後
  refs/heads/docs/m0-l05-delete-branch-on-merge 3c14b82
  refs/heads/main 45b6ecc
  規則集 26299446 main-require-pr-and-ci

## 收尾驗證

### git ls-remote --heads origin(應只剩 main 與開啟中拉取請求 #17 的分支)
時間: 2026-11-01T07:27:22Z
$ git ls-remote --heads https://github.com/chinchiang/DailySOCVitamin-next.git
3c14b82b50bc02df82c518812e954628bf43eda5	refs/heads/docs/m0-l05-delete-branch-on-merge
45b6ecc6575637fed0e954f04bbd64db634ffef5	refs/heads/main
[結束碼 0]

### gh api:main 的提交(探針開始前為 45b6ecc6575637fed0e954f04bbd64db634ffef5)
時間: 2026-11-01T07:27:24Z
$ gh api repos/chinchiang/DailySOCVitamin-next/git/ref/heads/main --jq .object.sha
45b6ecc6575637fed0e954f04bbd64db634ffef5
[結束碼 0]

### 規則集(應只剩正式的 26299446,旁路仍為 always,尚未被改動)
時間: 2026-11-01T07:27:25Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets --jq .[]|"\(.id) \(.name) \(.enforcement)"
26299446 main-require-pr-and-ci active
[結束碼 0]

### 正式規則集的旁路(應仍是 always)
時間: 2026-11-01T07:27:26Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets/26299446 --jq {bypass_actors,current_user_can_bypass}
{"bypass_actors":[{"actor_id":5,"actor_type":"RepositoryRole","bypass_mode":"always"}],"current_user_can_bypass":"always"}
[結束碼 0]

### 探針期間的部署執行(最新一筆應仍是 41278307334)
時間: 2026-11-01T07:27:26Z
$ gh run list -R chinchiang/DailySOCVitamin-next --workflow deploy-pages.yml --limit 1 --json databaseId,createdAt --jq .[]|"\(.databaseId) \(.createdAt)"
41278307334 2026-11-01T05:47:58Z
[結束碼 0]
=> main 與探針開始前完全相同(45b6ecc)
