#!/usr/bin/env bash
# 合併拉取請求（PR）並核對(給人用 `!` 在提示列執行;合併由使用者做,見 AGENTS.md)。
#
# 用法: tools/merge.sh <拉取請求編號> [owner/repo]
#   省略 repo 時用目前所在的庫;指定時,核對在「與本庫同一層、名稱等於 repo 名」的本機目錄進行
#   (例:在新庫執行 `tools/merge.sh 152 chinchiang/DailySOCVitamin` → 到 ../DailySOCVitamin 核對)。
#   repo 須符合 GitHub 命名(見 valid_repo),否則合併前就以結束碼 2 停下。
#
# 做的事:
#   1. 等必要檢查(M4 第 18 張):
#      a. gh pr view:不是 OPEN(已合併、已關閉)就停,不查檢查
#      b. timeout MERGE_CHECKS_TIMEOUT(預設 900 秒) gh pr checks --required --watch --fail-fast,
#         每 MERGE_CHECKS_INTERVAL 秒(預設 10)看一次;結束碼只當提示
#      c. 以 gh pr checks --required --json name,bucket,link 判斷:全部 pass/skipping 才合併,
#         fail/cancel 或仍 pending 就停並印出那些檢查的名稱與連結
#      gh 以結束碼 1、stdout 空回報「沒有必要檢查」(與失敗同碼,所以不看結束碼):剛推上去、檢查還沒排進去也是這樣,
#      寬限期 MERGE_NO_CHECKS_GRACE(預設 60 秒)內重查;過了仍沒有就停——兩個庫都要求必要檢查,沒有表示規則集可能被改了
#   2. gh pr merge <N> -R <repo> --squash
#   3. 每 MERGE_POLL_SECONDS 秒(預設 3)查一次 API,直到 merged=true;最多 MERGE_POLL_TRIES 次(預設 20)
#   4. 在該庫的本機目錄執行 tools/verify_merge.sh <N>,結束碼原樣傳回
# 不刪任何分支:verify_merge.sh 會列出待清理的本機分支,等使用者說「確認刪除」才刪。
# 不加 `gh pr merge --auto`、`--admin`:前者把合併的時機交給 GitHub(人不在場時才合併),後者以管理員權限繞過分支保護;
# 合併與儲存庫設定由擁有者做(AGENTS.md),這裡只在必要檢查全綠時,照擁有者下的指令合併。
#
# 結束碼:
#   0 合併且核對通過
#   1 未在時限內看到合併,或核對失敗(verify_merge.sh 的結束碼)
#   2 用法錯誤、找不到本機目錄,或 PR 不是開著的
#   3 必要檢查失敗或取消,或讀不懂檢查結果(沒有合併)
#   4 等到上限,必要檢查仍在跑(沒有合併;稍後再執行一次)
#   5 寬限期過了仍沒有必要檢查(沒有合併)
#   其他 合併指令(gh pr merge)失敗,原樣傳回 gh 的結束碼——它也可能是 1～5,與上面重疊;看輸出的「合併指令失敗」分辨
set -u

# owner/repo 是否符合 GitHub 命名:owner 以英數字開頭、只含英數字與 -;庫名只含英數字與 . _ -,且不是 . 或 ..
# (否則同一層目錄 `$(dirname 本庫)/庫名` 會跑出同一層)。字元範圍在 C locale 下比對:UTF-8 locale 的 [A-Za-z]
# 也會比對到 ö、é。merge.sh 與 verify_merge.sh 各有一份,兩邊的壞例子測試相同(tests/test_merge_tools.py)
valid_repo() {
  local LC_ALL=C name="${1#*/}"
  [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+$ ]] && [ "$name" != . ] && [ "$name" != .. ]
}

n="${1:-}"
case "$n" in
  ''|*[!0-9]*) echo "用法: $0 <拉取請求編號> [owner/repo]" >&2; exit 2 ;;
esac

here="$(cd "$(dirname "$0")/.." && pwd)"
verify="$here/tools/verify_merge.sh"
if [ -n "${2:-}" ]; then
  repo="$2"
  if ! valid_repo "$repo"; then
    echo "repo 須為 owner/repo:$repo" >&2; exit 2
  fi
  dir="$(dirname "$here")/${repo#*/}"
else
  repo="$(cd "$here" && gh repo view --json nameWithOwner --jq .nameWithOwner)" || { echo "查不到儲存庫(gh 未登入?)" >&2; exit 2; }
  dir="$here"
fi
[ -d "$dir" ] || { echo "找不到 $repo 的本機目錄:$dir(合併前就停下,沒有合併)" >&2; exit 2; }

echo "=== 等 $repo PR #$n 的必要檢查"
state="$(gh pr view "$n" -R "$repo" --json state --jq .state)"
if [ "$state" != OPEN ]; then
  echo "!! PR #$n 不是開著的(state=${state:-?}),不合併" >&2
  exit 2
fi
# 等檢查跑完,有上限;結束碼只當提示(失敗、沒有必要檢查、逾時都可能非 0),判斷看下面的 --json
timeout "${MERGE_CHECKS_TIMEOUT:-900}" \
  gh pr checks "$n" -R "$repo" --required --watch --fail-fast --interval "${MERGE_CHECKS_INTERVAL:-10}" >/dev/null 2>&1
# 沒有必要檢查時 gh 以結束碼 1、stdout 空回報(與失敗同碼):剛推上去、檢查還沒排進去也是這樣,寬限期內重查。
# 有必要檢查時 stdout 一定是 JSON(實測);所以只看 stdout 有沒有內容,不看結束碼
grace_until=$((SECONDS + ${MERGE_NO_CHECKS_GRACE:-60}))
reason="$(mktemp)"; trap 'rm -f "$reason"' EXIT
while :; do
  checks="$(gh pr checks "$n" -R "$repo" --required --json name,bucket,link 2>"$reason")"
  [ -n "$checks" ] && break
  if [ "$SECONDS" -ge "$grace_until" ]; then
    echo "!! 這個 PR 沒有必要檢查,不合併:兩個庫都要求必要檢查,沒有就表示這個庫的規則集可能被改了。" >&2
    echo "   gh 的回報:$(cat "$reason")" >&2
    exit 5
  fi
  sleep "${MERGE_CHECKS_INTERVAL:-10}"
done
# 判斷只看 --json 的 bucket(pass/fail/pending/skipping/cancel):--watch 的結束碼分不出失敗與沒有必要檢查。
# 第一行是結論(fail/pending/pass,失敗優先),其後是相關的檢查;讀不懂就不合併
verdict="$(CHECKS_JSON="$checks" python3 -I - <<'PY'
import json, os
rows = json.loads(os.environ["CHECKS_JSON"])
bad = [r for r in rows if r.get("bucket") in ("fail", "cancel")]
waiting = [r for r in rows if r.get("bucket") == "pending"]
print("fail" if bad else "pending" if waiting else "pass")
for r in bad or waiting:
    print(f"  {r.get('name', '?')}({r.get('bucket')}):{r.get('link', '')}")
PY
)" || { echo "!! 讀不懂必要檢查的結果,不合併:$checks" >&2; exit 3; }
if [ "${verdict%%$'\n'*}" = fail ]; then
  echo "!! 必要檢查沒過,不合併:" >&2
  printf '%s\n' "${verdict#*$'\n'}" >&2
  exit 3
fi
if [ "${verdict%%$'\n'*}" = pending ]; then
  echo "!! 等到上限,必要檢查仍在跑,不合併(稍後再執行一次):" >&2
  printf '%s\n' "${verdict#*$'\n'}" >&2
  exit 4
fi

echo "=== 合併 $repo PR #$n(squash)"
gh pr merge "$n" -R "$repo" --squash || { code=$?; echo "!! 合併指令失敗(結束碼 $code),不核對" >&2; exit "$code"; }

tries="${MERGE_POLL_TRIES:-20}"
interval="${MERGE_POLL_SECONDS:-3}"
merged=""
for _ in $(seq 1 "$tries"); do
  merged="$(gh api "repos/$repo/pulls/$n" --jq .merged 2>/dev/null)"
  [ "$merged" = "true" ] && break
  sleep "$interval"
done
if [ "$merged" != "true" ]; then
  echo "!! 等了 $tries 次仍尚未合併(merged=${merged:-?}),不核對;請到網頁確認" >&2
  exit 1
fi

echo "=== 已合併;在 $dir 核對"
cd "$dir" && bash "$verify" "$n"
