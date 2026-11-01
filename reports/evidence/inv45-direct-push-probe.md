# INV-45 直推、刪除、強制推送被拒的原始輸出(M0 驗收遺留問題 L-01)

取證時間: 2026-11-01 15:05(臺北時間,UTC+8)。以下為指令的原始輸出,僅修正了兩處標題文字(見報告)。
探針設備:無旁路臨時規則集 probe-direct-push(已刪除),規則與正式規則集 main-require-pr-and-ci 逐項相同,範圍 refs/heads/probe/*。

## 探針設備:無旁路臨時規則集 probe-direct-push(id 26303236),規則與 main-require-pr-and-ci 逐項相同,範圍 refs/heads/probe/*

### 規則集設定(範圍、旁路、規則類型)
時間: 2026-11-01T07:05:32Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets/26303236 --jq {name,enforcement,include:.conditions.ref_name.include,bypass_actors,rules:[.rules[].type]}
{"bypass_actors":[],"enforcement":"active","include":["refs/heads/probe/*"],"name":"probe-direct-push","rules":["deletion","non_fast_forward","pull_request","required_status_checks"]}
[結束碼 0]

### 探針開始前 probe/direct 的提交
時間: 2026-11-01T07:05:32Z
$ git ls-remote --heads origin probe/direct
ba0349dc4efcba31598be3afda3ab388f0408127	refs/heads/probe/direct
[結束碼 0]

## 對照組:同一個提交推到不在規則集範圍內的 scratch/ctrl(應成功)

### 對照組:推送到 scratch/ctrl
時間: 2026-11-01T07:05:35Z
$ git push origin HEAD:refs/heads/scratch/ctrl
remote: 
remote: Create a pull request for 'scratch/ctrl' on GitHub by visiting:        
remote:      https://github.com/chinchiang/DailySOCVitamin-next/pull/new/scratch/ctrl        
remote: 
To https://github.com/chinchiang/DailySOCVitamin-next.git
 * [new branch]      HEAD -> scratch/ctrl
[結束碼 0]

### 對照組:scratch/ctrl 的提交
時間: 2026-11-01T07:05:39Z
$ git ls-remote --heads origin scratch/ctrl
fdda3a74b3787ce76c1bda8de6a07656a04894f0	refs/heads/scratch/ctrl
[結束碼 0]

## 實驗 1:直推。同一個提交推到受規則集保護的 probe/direct(應被拒)

### 實驗 1:直推 probe/direct
時間: 2026-11-01T07:05:41Z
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

### 實驗 1 之後:probe/direct 的提交(應仍為 ba0349d,未被改動)
時間: 2026-11-01T07:05:44Z
$ git ls-remote --heads origin probe/direct
ba0349dc4efcba31598be3afda3ab388f0408127	refs/heads/probe/direct
[結束碼 0]

## 實驗 2:刪除受保護的 probe/direct(應被拒)

### 實驗 2:刪除 probe/direct
時間: 2026-11-01T07:05:57Z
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

### 實驗 2 之後:probe/direct 是否仍在、提交是否不變
時間: 2026-11-01T07:06:00Z
$ git ls-remote --heads origin probe/direct
ba0349dc4efcba31598be3afda3ab388f0408127	refs/heads/probe/direct
[結束碼 0]

## 實驗 3:強制推送。先造一個與遠端歷史分岔的提交(父提交不同),再 --force 推到 probe/direct(應被拒)

### 實驗 3 的前提:本機提交與遠端 probe/direct 沒有共同祖先(分岔)
時間: 2026-11-01T07:06:02Z
$ bash -c 'git merge-base HEAD origin/probe/direct || echo "(無共同祖先)"'
(無共同祖先)
[結束碼 0]

### 實驗 3:強制推送 probe/direct
時間: 2026-11-01T07:06:02Z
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

### 實驗 3 之後:probe/direct 的提交(應仍為 ba0349d)
時間: 2026-11-01T07:06:04Z
$ git ls-remote --heads origin probe/direct
ba0349dc4efcba31598be3afda3ab388f0408127	refs/heads/probe/direct
[結束碼 0]

## 補充:以 + 前綴的 refspec 寫法強制推送(另一種寫法,應同樣被拒;未測 --force-with-lease)

### 補充:+refspec 強制推送
時間: 2026-11-01T07:06:06Z
$ git push origin +HEAD:refs/heads/probe/direct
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

### 補充之後:probe/direct 的提交(應仍為 ba0349d)
時間: 2026-11-01T07:06:09Z
$ git ls-remote --heads origin probe/direct
ba0349dc4efcba31598be3afda3ab388f0408127	refs/heads/probe/direct
[結束碼 0]

## 清理:先刪規則集,再刪 probe/direct 與 scratch/ctrl

### 執行清理腳本
時間: 2026-11-01T07:06:29Z
規則集 26303236 已刪除
已刪除分支 probe/direct
已刪除分支 scratch/ctrl
--- 清理後
  refs/heads/feat/m0-08-acceptance 4a809cd
  refs/heads/main ba0349d
  規則集 26299446 main-require-pr-and-ci

## 收尾驗證

### git ls-remote --heads origin(應只剩 main,以及開啟中的拉取請求 #16 所用的分支 feat/m0-08-acceptance)
時間: 2026-11-01T07:06:42Z
$ git ls-remote --heads https://github.com/chinchiang/DailySOCVitamin-next.git
4a809cd70a5cac9465d4a432df25f78b90728b65	refs/heads/feat/m0-08-acceptance
ba0349dc4efcba31598be3afda3ab388f0408127	refs/heads/main
[結束碼 0]

### gh api:main 的提交(探針開始前為 ba0349dc4efcba31598be3afda3ab388f0408127)
時間: 2026-11-01T07:06:45Z
$ gh api repos/chinchiang/DailySOCVitamin-next/git/ref/heads/main --jq .object.sha
ba0349dc4efcba31598be3afda3ab388f0408127
[結束碼 0]

### 規則集(應只剩正式的 26299446)
時間: 2026-11-01T07:06:45Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets --jq .[]|"\(.id) \(.name) \(.enforcement)"
26299446 main-require-pr-and-ci active
[結束碼 0]

### 套用到 main 的規則仍只來自正式規則集
時間: 2026-11-01T07:06:46Z
$ gh api repos/chinchiang/DailySOCVitamin-next/rules/branches/main --jq [.[]|.ruleset_id]|unique
[26299446]
[結束碼 0]

### 探針期間的部署執行(最新一筆應仍是 41278307334)
時間: 2026-11-01T07:06:46Z
$ gh run list -R chinchiang/DailySOCVitamin-next --workflow deploy-pages.yml --limit 1 --json databaseId,createdAt --jq .[]|"\(.databaseId) \(.createdAt)"
41278307334 2026-11-01T05:47:58Z
[結束碼 0]

### 探針期間是否開過拉取請求(應只有 #16)
時間: 2026-11-01T07:06:47Z
$ gh pr list -R chinchiang/DailySOCVitamin-next --state all --json number,title,state --jq .[]|"#\(.number) \(.state) \(.title)"
#16 OPEN docs(m0): M0 驗收彙整與完成報告(M0 第 08 張)
#15 CLOSED [probe] 機密掃描與規則集線上探針(請勿合併)
#14 MERGED feat(heartbeat): 外部存活回報,未設定時明確略過(M0 第 07 張)
#13 MERGED feat(publish): 發布器介面與端到端空流程(M0 第 06 張)
#12 MERGED chore(site): 移除 .nojekyll,守門白名單不收點開頭的路徑(重送 #11 到 main)
#11 MERGED chore(site): 移除 .nojekyll,守門白名單不收點開頭的路徑(M0 第 06 張前置)
#10 MERGED docs(spec): 修訂 §10.3,遮蔽改在寫檔出口並整個遮罩受害者名稱(0.7.1)
#9 MERGED feat(gate): 公開守門最小版(M0 第 05 張)
#8 MERGED feat(pii): 受害者名稱整個換成帶短雜湊的遮罩(M0 第 04 張追加)
#7 MERGED feat(pii): 個資遮蔽模組與唯一寫檔出口(M0 第 04 張)
#6 MERGED feat(security): 新增供應鏈與機密防護(M0 第 03 張)
#5 MERGED feat(site): 新增佔位首頁與 Pages 部署工作流程(M0 第 01 張收尾)
#4 CLOSED probe: 驗證期間被改動的 PR(綁定提交應被拒)
#3 MERGED probe: test 通過的 PR(應可合併)
#2 CLOSED probe: test 失敗的 PR(應無法合併)
#1 MERGED feat(ci): 新增 PR 驗證骨架與 main 規則集定義(M0 第 02 張)
[結束碼 0]
=> main 與探針開始前完全相同
