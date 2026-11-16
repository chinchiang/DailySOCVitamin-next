#!/usr/bin/env bash
# CI 執行的失敗摘要(只讀):從 gh run view --log-failed 只抽出看得出「哪個測試、為什麼、總數」的行。
#
# 用法: tools/ci_failures.sh <執行編號> [owner/repo]   (省略 repo 時用 gh 的預設,即目前所在的庫)
#   repo 只交給 gh -R(不推算本機目錄),格式不對時由 gh 失敗、本腳本回 2。tools/probe_stage.sh 也用它。
#
# 結束碼: 0 有抽到摘要行;1 日誌裡沒有可辨識的摘要行(例如失敗在安裝步驟,stderr 提示看全文);2 用法錯誤或 gh 查詢失敗
set -u

usage() { echo "用法: $0 <執行編號> [owner/repo]" >&2; exit 2; }
id="${1:-}"
case "$id" in ''|*[!0-9]*) usage ;; esac
[ $# -le 2 ] || usage
repo_arg=()
[ -n "${2:-}" ] && repo_arg=(-R "$2")

log="$(gh run view "$id" "${repo_arg[@]}" --log-failed)" || { echo "!! 讀不到執行 $id 的失敗日誌(gh 查詢失敗)" >&2; exit 2; }

# 每行是「工作<TAB>步驟<TAB>時間戳 內容」:去掉前三段,再挑 FAIL:/ERROR:(哪個測試)、AssertionError(為什麼)、
# Ran/FAILED(總數)
printf '%s\n' "$log" | cut -f3- | sed -E 's/^[0-9T:.-]+Z //' \
  | grep -E '^(FAIL|ERROR): |^AssertionError|^Ran [0-9]+ tests?|^FAILED \(' && exit 0
echo "(日誌裡沒有可辨識的失敗摘要行;用 gh run view $id ${repo_arg[*]} --log-failed 看全文)" >&2
exit 1
