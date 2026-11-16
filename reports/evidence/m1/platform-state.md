# M1 驗收取證:平台與線上狀態

| 項目 | 內容 |
|---|---|
| 取證時間 | 2026-11-16 12:30:11 +0800 |
| 本機 `main` | `1e31b12bc0a527577d713839a50c17df2cf05094` |
| 遠端 `main` | `1e31b12bc0a527577d713839a50c17df2cf05094` |

全部是唯讀查詢。會隨時間變動的狀態請用同一組指令重查。

## 1. 儲存庫與 Pages(INV-43)

```console
$ gh api repos/chinchiang/DailySOCVitamin-next --jq '{private,visibility,delete_branch_on_merge}'
{"delete_branch_on_merge":true,"private":true,"visibility":"private"}
```

```console
$ gh api repos/chinchiang/DailySOCVitamin-next/pages --jq '{build_type,public,html_url}'
{"build_type":"workflow","html_url":"https://chinchiang.github.io/DailySOCVitamin-next/","public":true}
```

```console
$ curl -s -o /dev/null -w '%{http_code}\n' https://chinchiang.github.io/DailySOCVitamin-next/
200
```

## 2. 規則集(INV-45、AC-P08、AC-P12、AC-G11 的現況)

```console
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets --jq '[.[]|{id,name,enforcement}]'
[{"enforcement":"active","id":26299446,"name":"main-require-pr-and-ci"}]
```

```console
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets/26299446 --jq '{enforcement,bypass_actors,current_user_can_bypass,conditions}'
{"bypass_actors":[{"actor_id":5,"actor_type":"RepositoryRole","bypass_mode":"pull_request"}],"conditions":{"ref_name":{"exclude":[],"include":["~DEFAULT_BRANCH"]}},"current_user_can_bypass":"pull_requests_only","enforcement":"active"}
```

```console
$ gh api repos/chinchiang/DailySOCVitamin-next/rules/branches/main --jq '[.[]|"\(.type) \(.ruleset_id)"]|unique'
["deletion 26299446","non_fast_forward 26299446","pull_request 26299446","required_status_checks 26299446"]
```

```console
$ python3 - <<'EOF'
import json,subprocess
live=json.loads(subprocess.run(['gh','api','repos/chinchiang/DailySOCVitamin-next/rulesets/26299446'],capture_output=True,text=True).stdout)
f=json.load(open('.github/rulesets/main-require-pr-and-ci.json'))
keys=['name','target','enforcement','conditions','bypass_actors','rules']
diff=[k for k in keys if live.get(k)!=f.get(k)]
print('線上規則集與定義檔逐欄位相同' if not diff else '不同的欄位: '+', '.join(diff))
EOF
線上規則集與定義檔逐欄位相同
```

## 3. Actions 與安全性設定(L-05、INV-47、INV-49、INV-53)

```console
$ gh api repos/chinchiang/DailySOCVitamin-next/actions/permissions
{"enabled":true,"allowed_actions":"all","sha_pinning_required":true}
```

```console
$ gh api repos/chinchiang/DailySOCVitamin-next/actions/permissions/workflow
{"default_workflow_permissions":"read","can_approve_pull_request_reviews":true}
```

```console
$ gh api -i repos/chinchiang/DailySOCVitamin-next/vulnerability-alerts | head -1
HTTP/2.0 204 No Content
```

```console
$ gh api repos/chinchiang/DailySOCVitamin-next/actions/secrets --jq '[.secrets[].name]'
["HEALTHCHECK_PING_URL"]
```

```console
$ grep -h 'uses:' .github/workflows/*.yml | grep -cvE '@[0-9a-f]{40}( |$)'
0
```

## 4. 排程收集與部署(INV-54、AC-G06 資料面)

```console
$ gh run list -R chinchiang/DailySOCVitamin-next --workflow collect.yml --limit 200 --created '>=2026-11-11' --json event,conclusion --jq 'group_by(.event+" "+(.conclusion//"-"))|map({k:.[0].event+" "+(.[0].conclusion//"-"),n:length})'
[{"k":"schedule success","n":10},{"k":"workflow_dispatch failure","n":1},{"k":"workflow_dispatch success","n":2}]
```

```console
$ gh run list -R chinchiang/DailySOCVitamin-next --workflow collect.yml --limit 4
completed	success	Collect intel	Collect intel	main	schedule	43782624051	2m23s	2026-11-16T00:49:18Z
completed	success	Collect intel	Collect intel	main	schedule	43708985305	2m35s	2026-11-15T11:27:10Z
completed	success	Collect intel	Collect intel	main	schedule	43659808259	2m28s	2026-11-15T00:45:59Z
completed	success	Collect intel	Collect intel	main	schedule	43590123008	2m17s	2026-11-14T11:27:42Z
```

```console
$ gh run list -R chinchiang/DailySOCVitamin-next --workflow deploy-pages.yml --limit 6
completed	success	feat(frontend): 卡片顯示確認清單的證據(M1 第 30 張) (#82)	Deploy site to GitHub Pages	main	push	43798524674	29s	2026-11-16T03:29:53Z
completed	success	feat(pipeline): 每個項目都輸出 corroboration(M1 第 29 張) (#79)	Deploy site to GitHub Pages	main	push	43787897031	34s	2026-11-16T01:43:20Z
completed	success	Deploy site to GitHub Pages	Deploy site to GitHub Pages	main	workflow_dispatch	43782849285	37s	2026-11-16T00:51:38Z
completed	success	Deploy site to GitHub Pages	Deploy site to GitHub Pages	main	workflow_dispatch	43709177171	33s	2026-11-15T11:29:42Z
completed	success	feat(frontend): 中英雙語、手機底部導覽、列印與無障礙(M1 第 27 張) (#75)	Deploy site to GitHub Pages	main	push	43695326914	36s	2026-11-15T08:36:46Z
completed	success	feat(frontend): 臺灣專區與暗網分頁、總覽分區磚(M1 第 26 張) (#74)	Deploy site to GitHub Pages	main	push	43681851221	35s	2026-11-15T05:37:05Z
```

```console
$ gh pr list -R chinchiang/DailySOCVitamin-next --state merged --search 'head:intel/collect-' --limit 3 --json number,mergedAt,title --jq '.[]|"#\(.number) \(.mergedAt) \(.title)"'
#80 2026-11-16T00:51:35Z chore(intel): 排程收集 2026-11-16 08:50 CST(UTC+8)
#78 2026-11-15T11:29:39Z chore(intel): 排程收集 2026-11-15 19:28 CST(UTC+8)
#70 2026-11-15T00:48:19Z chore(intel): 排程收集 2026-11-15 08:47 CST(UTC+8)
```

## 5. 線上檔案(部署後核對)

```console
$ for f in index.html app.js style.css; do curl -s https://chinchiang.github.io/DailySOCVitamin-next/$f | cmp -s - docs/$f && echo "$f 線上=main" || echo "$f 不同"; done
index.html 線上=main
app.js 線上=main
style.css 線上=main
```

```console
$ curl -s https://chinchiang.github.io/DailySOCVitamin-next/data/latest.json | python3 -c '
import json,sys
d=json.load(sys.stdin); it=d["items"]
c=[i.get("corroboration") for i in it]
print("generatedAt", d["generatedAt"], "rulesVersion", d.get("rulesVersion"), "items", len(it))
print("corroboration 缺:", sum(1 for v in c if v is None), "非 ≥1 整數:", sum(1 for v in c if not (type(v) is int and v>=1)))
print("分布:", {v:c.count(v) for v in sorted(set(x for x in c if type(x) is int))})
'
generatedAt 2026-11-16T08:50:01+08:00 rulesVersion 2026-11-10a items 138
corroboration 缺: 78 非 ≥1 整數: 78
分布: {1: 31, 2: 29}
```

```console
$ curl -s https://chinchiang.github.io/DailySOCVitamin-next/data/latest.json | cmp -s - docs/data/latest.json && echo 'latest.json 線上=main' || echo 'latest.json 線上與本機 main 不同(本機 main 可能落後資料 PR)'
latest.json 線上=main
```

## 6. 全套測試

```console
$ python3 -B -m unittest discover -s tests 2>&1 | tail -3
Ran 1360 tests in 23.175s

OK
```

```console
$ node --test tests/frontend/*.test.js 2>&1 | grep -E '^# (tests|pass|fail)'
# tests 154
# pass 154
# fail 0
```

```console
$ python3 tools/secret_scan.py; echo exit=$?
機密樣式掃描: ok
exit=0
```

```console
$ python3 -B collector/public_gate.py; echo exit=$?
公開守門:通過
exit=0
```

```console
$ python3 -B -m collector.rule_discipline golden --base-ref origin/main
黃金檔版本紀律檢查通過
```

