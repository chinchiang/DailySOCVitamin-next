#!/usr/bin/env bash
# 線上探針的單一階段記錄(只讀,try-merge 時嘗試合併):等 PR 頭端對上本機 HEAD、等驗證跑完,印出結果。
#
# 用法: tools/probe_stage.sh <拉取請求編號> <階段代號> [try-merge]   (在推送探針分支的那個庫的本機目錄執行)
#   輸出只到 stdout;要留紀錄就由呼叫端 `| tee -a <紀錄檔>`。
set -u

usage() { echo "用法: $0 <拉取請求編號> <階段代號> [try-merge]" >&2; exit 2; }
n="${1:-}"; stage="${2:-}"; mode="${3:-}"
case "$n" in ''|*[!0-9]*) usage ;; esac
[ -n "$stage" ] || usage
[ -z "$mode" ] || [ "$mode" = try-merge ] || usage
[ $# -le 3 ] || usage

repo="$(gh repo view --json nameWithOwner --jq .nameWithOwner)" || { echo "查不到儲存庫(gh 未登入?)" >&2; exit 2; }
local_head="$(git rev-parse HEAD)" || exit 2
tries="${PROBE_POLL_TRIES:-60}"
interval="${PROBE_POLL_SECONDS:-5}"

# 1. 推送後 API 不會立刻反映:等 PR 頭端等於本機 HEAD(M1 探針曾讀到上一階段的頭端,那筆紀錄作廢)
head=""
for _ in $(seq 1 "$tries"); do
  head="$(gh api "repos/$repo/pulls/$n" --jq .head.sha)"
  [ "$head" = "$local_head" ] && break
  sleep "$interval"
done
if [ "$head" != "$local_head" ]; then
  echo "!! API 尚未反映推送:PR 頭端 ${head:-?},本機 HEAD $local_head" >&2
  exit 1
fi

echo "== 階段 $stage  $(TZ=Asia/Taipei date '+%F %T')(臺北)"
echo "head $head"

# 2. 等該頭端由 pull_request 事件觸發的驗證跑完(規則集只認 pull_request 事件產生的 test)
run=""
for _ in $(seq 1 "$tries"); do
  run="$(gh run list -R "$repo" --workflow validate-methodology.yml --commit "$head" --event pull_request --limit 1 \
    --json databaseId,status,conclusion --jq '.[0] | "\(.databaseId) \(.status) \(.conclusion)"')"
  case "$run" in *" completed "*) break ;; esac
  sleep "$interval"
done
case "$run" in
  *" completed "*) ;;
  *) echo "!! 驗證尚未跑完:${run:-找不到執行}" >&2; exit 1 ;;
esac
run_id="${run%% *}"
conclusion="${run##* }"
echo "run $run"
echo "mergeable_state $(gh api "repos/$repo/pulls/$n" --jq .mergeable_state)"

# 3. 失敗時只抽摘要行:每行是「工作<TAB>步驟<TAB>時間戳 內容」,去掉前三段再挑
#    FAIL:/ERROR:(哪個測試)、AssertionError(為什麼)、Ran/FAILED(總數)。手刻 grep 曾把通過的行抓進紀錄
if [ "$conclusion" = failure ]; then
  echo "-- 失敗摘要"
  gh run view "$run_id" -R "$repo" --log-failed | cut -f3- | sed -E 's/^[0-9T:.-]+Z //' \
    | grep -E '^(FAIL|ERROR): |^AssertionError|^Ran [0-9]+ tests|^FAILED \(' \
    || echo "(日誌裡沒有可辨識的失敗摘要行;用 gh run view $run_id --log-failed 看全文)"
fi

# 4. try-merge:以 squash 並綁定頭端(sha=)嘗試合併;預期被規則集擋下(405)。只印狀態行與訊息,不印其他標頭
if [ "$mode" = try-merge ]; then
  base="$(gh api "repos/$repo/pulls/$n" --jq .base.ref)"
  echo "-- 嘗試合併(squash,sha=$head)"
  gh api -X PUT "repos/$repo/pulls/$n/merge" -f merge_method=squash -f sha="$head" -i 2>&1 | grep -E '^HTTP|"message"'
  echo "-- 合併後狀態"
  gh api "repos/$repo/pulls/$n" --jq '{state,merged}'
  echo "$base $(gh api "repos/$repo/git/ref/heads/$base" --jq .object.sha)"
fi
