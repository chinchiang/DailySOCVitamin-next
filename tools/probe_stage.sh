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
