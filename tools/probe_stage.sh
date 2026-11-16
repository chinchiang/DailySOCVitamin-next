#!/usr/bin/env bash
# 線上探針的單一階段記錄(只讀,try-merge 時嘗試合併):等 PR 頭端對上本機 HEAD、等驗證跑完,印出結果。
#
# 用法: tools/probe_stage.sh <拉取請求編號> <階段代號> [try-merge]   (在推送探針分支的那個庫的本機目錄執行)
#   輸出到 stdout,等待逾時與錯誤訊息到 stderr;要留完整紀錄就由呼叫端 `2>&1 | tee -a <紀錄檔>`。
#   環境變數 PROBE_POLL_SECONDS(預設 5)、PROBE_POLL_TRIES(預設 60)調整兩段等待。
#
# 做的事:
#   0. try-merge 時先確認 PR 基底是 probe/*,否則結束碼 2、不合併
#   1. 等 API 的 PR 頭端等於本機 HEAD(推送後 API 不會立刻反映)
#   2. 等該頭端由 pull_request 事件觸發的 validate-methodology 跑完;印出執行編號、結論,
#      以及 mergeable_state(剛跑完時常是 unknown,等到有值)
#   3. 結論 failure 時,從 --log-failed 只抽 FAIL:/ERROR:/AssertionError/Ran/FAILED 行
#   4. try-merge 時以 squash 並綁定頭端嘗試合併,印出 HTTP 狀態與訊息、合併後狀態、基底分支 SHA
#
# 探針流程(做法與結果範例見 reports/m0-acceptance.md §4):
#   a. 擁有者建立無旁路的臨時規則集,只套用在拋棄式基底 probe/base(規則照抄正式規則集;儲存庫設定由擁有者做)
#   b. 推送 probe/base(= main)、開 probe/head → probe/base 的拉取請求
#   c. 每個階段推送一個提交後執行本腳本:對照組(無害改動)不帶 try-merge,實驗組(該被擋的改動)帶 try-merge
#   d. 關閉拉取請求(不刪)、擁有者刪除臨時規則集,再刪 probe/* 分支(規則集禁止刪除分支,所以順序不能反)
#
# 結束碼: 0 已記錄(不論驗證紅綠、合併是否被擋);1 等不到頭端或執行、合併請求沒有回應;
#         2 用法錯誤、try-merge 的基底不是 probe/*,或查不到儲存庫、本機 HEAD、基底分支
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

# 0. 安全閘:try-merge 預期被擋;用在基底不是拋棄式 probe/* 的拉取請求上,綠燈時會真的合併(例如合進 main)
if [ "$mode" = try-merge ]; then
  base="$(gh api "repos/$repo/pulls/$n" --jq .base.ref)" || { echo "!! 查不到 #$n 的基底分支" >&2; exit 2; }
  case "$base" in
    probe/?*) ;;
    *) echo "!! try-merge 只用在基底為 probe/* 的拉取請求;#$n 的基底是 ${base:-?},不合併" >&2; exit 2 ;;
  esac
fi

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
# 執行剛跑完時 mergeable_state 常是 unknown(GitHub 還在重算);等到有值,最多 $tries 次
state=""
for _ in $(seq 1 "$tries"); do
  state="$(gh api "repos/$repo/pulls/$n" --jq .mergeable_state)"
  [ "$state" != unknown ] && break
  sleep "$interval"
done
echo "mergeable_state ${state:-?}"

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
  echo "-- 嘗試合併(squash,sha=$head)"
  if ! gh api -X PUT "repos/$repo/pulls/$n/merge" -f merge_method=squash -f sha="$head" -i 2>&1 \
      | grep -E '^HTTP|"message"'; then
    echo "!! 合併請求沒有回應(沒有 HTTP 狀態行;多半是網路或 gh 錯誤),合併結果未知"
    exit 1
  fi
  echo "-- 合併後狀態"
  gh api "repos/$repo/pulls/$n" --jq '{state,merged}'
  echo "$base $(gh api "repos/$repo/git/ref/heads/$base" --jq .object.sha)"
fi
