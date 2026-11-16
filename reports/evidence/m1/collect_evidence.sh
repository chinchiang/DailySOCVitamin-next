#!/usr/bin/env bash
# M1 驗收取證(只讀)。輸出 Markdown 到 stdout;用法: bash reports/evidence/m1/collect_evidence.sh > reports/evidence/m1/platform-state.md
set -u
R=chinchiang/DailySOCVitamin-next; API=repos/$R; SITE=https://chinchiang.github.io/DailySOCVitamin-next
# 指令都寫死在本檔(沒有外部輸入),所以用 eval;結束碼不是 0 時另印一行,不讓失敗被輸出蓋過
run() { echo "\`\`\`console"; echo "\$ $*"; out=$(eval "$@" 2>&1); rc=$?; printf "%s\n" "$out"; [ $rc -eq 0 ] || echo "(結束碼 $rc)"; echo "\`\`\`"; echo; }
# 下載線上檔案再比對:下載失敗、本機缺檔、內容不同分開回報(cmp 結束碼 0 相同、1 不同、2 錯誤)
same_as_local() {
  local rel=$1 tmp; tmp=$(mktemp)
  if ! curl -sf "$SITE/$rel" -o "$tmp"; then echo "$rel 下載失敗"
  else cmp -s "$tmp" "docs/$rel"; case $? in 0) echo "$rel 線上=main";; 1) echo "$rel 與本機 main 不同";; *) echo "$rel 比對失敗(本機缺檔?)";; esac
  fi; rm -f "$tmp"
}

echo "# M1 驗收取證:平台與線上狀態"
echo
echo "| 項目 | 內容 |"
echo "|---|---|"
echo "| 取證時間 | $(TZ=Asia/Taipei date '+%F %T')(臺北時間,UTC+8) |"
echo "| 本機 \`main\` | \`$(git rev-parse main)\` |"
echo "| 遠端 \`main\` | \`$(gh api $API/git/ref/heads/main --jq .object.sha)\` |"
echo
echo "全部是唯讀查詢。會隨時間變動的狀態請用同一組指令重查。"
echo
echo "## 1. 儲存庫與 Pages(INV-43)"
echo
run "gh api $API --jq '{private,visibility,delete_branch_on_merge}'"
run "gh api $API/pages --jq '{build_type,public,html_url}'"
run "curl -s -o /dev/null -w '%{http_code}\n' $SITE/"
echo "## 2. 規則集(INV-45、AC-P08、AC-P12、AC-G11 的現況)"
echo
run "gh api $API/rulesets --jq '[.[]|{id,name,enforcement}]'"
run "gh api $API/rulesets/26299446 --jq '{enforcement,bypass_actors,current_user_can_bypass,conditions}'"
run "gh api $API/rules/branches/main --jq '[.[]|\"\\(.type) \\(.ruleset_id)\"]|unique'"
run "python3 - <<'EOF'
import json,subprocess
live=json.loads(subprocess.run(['gh','api','$API/rulesets/26299446'],capture_output=True,text=True).stdout)
f=json.load(open('.github/rulesets/main-require-pr-and-ci.json'))
keys=['name','target','enforcement','conditions','bypass_actors','rules']
diff=[k for k in keys if live.get(k)!=f.get(k)]
print('線上規則集與定義檔逐欄位相同' if not diff else '不同的欄位: '+', '.join(diff))
EOF"
echo "## 3. Actions 與安全性設定(L-05、INV-47、INV-49、INV-53)"
echo
run "gh api $API/actions/permissions"
run "gh api $API/actions/permissions/workflow"
run "gh api -i $API/vulnerability-alerts | head -1"
run "gh api $API/actions/secrets --jq '[.secrets[].name]'"
# grep -c 沒有任何符合時印 0 並回 1;0 筆正是預期,所以補 || true
run "grep -h 'uses:' .github/workflows/*.yml | grep -cvE '@[0-9a-f]{40}( |\$)' || true"
echo "## 4. 排程收集與部署(INV-54、AC-G06 資料面)"
echo
run "gh run list -R $R --workflow collect.yml --limit 200 --created '>=2026-11-11' --json event,conclusion --jq 'group_by(.event+\" \"+(.conclusion//\"-\"))|map({k:.[0].event+\" \"+(.[0].conclusion//\"-\"),n:length})'"
run "gh run list -R $R --workflow collect.yml --limit 4"
run "gh run list -R $R --workflow deploy-pages.yml --limit 6"
run "gh pr list -R $R --state merged --search 'head:intel/collect-' --limit 3 --json number,mergedAt,title --jq '.[]|\"#\\(.number) \\(.mergedAt) \\(.title)\"'"
echo "## 5. 線上檔案(部署後核對)"
echo
run "for f in index.html app.js style.css; do same_as_local \$f; done"
run "curl -sf $SITE/data/latest.json | python3 -c '
import json,sys
d=json.load(sys.stdin); it=d[\"items\"]
c=[i.get(\"corroboration\") for i in it]
print(\"generatedAt\", d[\"generatedAt\"], \"rulesVersion\", d.get(\"rulesVersion\"), \"items\", len(it))
print(\"corroboration 缺:\", sum(1 for v in c if v is None), \"非 ≥1 整數:\", sum(1 for v in c if not (type(v) is int and v>=1)))
print(\"分布:\", {v:c.count(v) for v in sorted(set(x for x in c if type(x) is int))})
'"
run "same_as_local data/latest.json"
echo "## 6. 全套測試"
echo
run "python3 -B -m unittest discover -s tests 2>&1 | tail -3"
run "node --test tests/frontend/*.test.js 2>&1 | grep -E '^# (tests|pass|fail)'"
run "python3 tools/secret_scan.py; echo exit=\$?"
run "python3 -B collector/public_gate.py; echo exit=\$?"
run "python3 -B -m collector.rule_discipline golden --base-ref origin/main"
run "python3 -B -m collector.replay --base-ref origin/main | head -1"
