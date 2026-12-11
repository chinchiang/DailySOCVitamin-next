#!/usr/bin/env bash
# 合併後核對(只讀取):用 GitHub API 確認拉取請求（PR）真的合併,再列出部署執行數與待清理的本機分支。
#
# 用法: tools/verify_merge.sh <拉取請求編號> [owner/repo]
#   省略 repo 時核對目前所在的庫;指定時,到「與本庫同一層、名稱等於 repo 名」的本機目錄核對(同 merge.sh;
#   例:在新庫執行 `tools/verify_merge.sh 163 chinchiang/DailySOCVitamin` → 到 ../DailySOCVitamin 核對)。
#   repo 須符合 GitHub 命名(見 valid_repo),否則呼叫 gh 前就以結束碼 2 停下。
#
# 做的事(都不改專案檔案、不改分支):
#   1. API 取得 merged、merged_at、合併提交、PR 頭端
#   2. git fetch origin --prune(只更新 .git 內的遠端追蹤參照),確認合併提交在 origin/main 祖先鏈上
#   3. 比對「origin/main 的樹」與「PR 頭端合併後的樹」是否相同(暫存參照 refs/tmp/pN 用完即刪)
#   4. 部署:合併提交實際觸發的 deploy-pages.yml 執行數(actions/runs?head_sha=),與「PR 改動的檔案
#      是否落在該庫 origin/main 上 deploy-pages.yml 的 push.paths」比對;觸發路徑從工作流程讀,不寫死
#      (兩庫不同)。沒有 paths 過濾時,任何合併都應觸發。另列最近 4 筆工作流程執行
#   5. 本機分支、本機 main 落後幾個提交、遠端分支
#
# 刪除分支不在這裡做:本工具只列清單。照 AGENTS.md,核對通過(merged: true 且兩棵樹相同)就由執行者刪掉該 PR 的本機分支
#   git checkout main && git merge --ff-only origin/main && git branch -D <分支>   (squash 合併要用 -D)
# 沒有 jq,輸出整形一律用 gh 的 --jq。
#
# 結束碼: 0 核對通過;1 尚未合併或核對失敗;2 用法錯誤(含 repo 格式不對、找不到該庫的本機目錄)或 API 查詢失敗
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

if [ -n "${2:-}" ]; then
  repo="$2"
  if ! valid_repo "$repo"; then
    echo "repo 須為 owner/repo:$repo" >&2; exit 2
  fi
  here="$(cd "$(dirname "$0")/.." && pwd)"
  dir="$(dirname "$here")/${repo#*/}"
  [ -d "$dir" ] || { echo "找不到 $repo 的本機目錄:$dir" >&2; exit 2; }
  cd "$dir" || exit 2
else
  repo="$(gh repo view --json nameWithOwner --jq .nameWithOwner)" || { echo "查不到儲存庫(gh 未登入?)" >&2; exit 2; }
fi
fail=0

# deploy-pages.yml 的 push.paths(每行一個樣式);檔案不存在回傳 NONE,沒有 paths 過濾回傳 ALL
deploy_paths() {
  local wf
  wf="$(git show origin/main:.github/workflows/deploy-pages.yml 2>/dev/null)" || { echo NONE; return; }
  printf '%s\n' "$wf" | awk '
    /^  push:/ { inpush = 1; next }
    inpush && /^  [^ ]/ { inpush = 0 }
    inpush && /^    paths:/ { inpaths = 1; found = 1; next }
    inpaths && /^      - / { sub(/^      - /, ""); gsub(/["\047]/, ""); print; next }
    inpaths { inpaths = 0 }
    END { if (!found) print "ALL" }'
}

# 檔案是否符合 GitHub 的 paths 樣式。bash 的 case 樣式裡 * 本來就跨目錄,所以 dir/** 直接可用
# (本專案只用到 dir/** 與完整檔名;GitHub 的單一 * 不跨目錄,這裡較寬鬆)
matches_any() {
  local f="$1" pat
  while IFS= read -r pat; do
    [ -z "$pat" ] && continue
    # shellcheck disable=SC2254
    case "$f" in $pat) return 0 ;; esac
  done <<< "$2"
  return 1
}

echo "=== 儲存庫 $repo  PR #$n"
gh api "repos/$repo/pulls/$n" --jq '{merged,merged_at,merge_commit_sha,head:.head.sha}' || exit 2
merged="$(gh api "repos/$repo/pulls/$n" --jq .merged)"
sha="$(gh api "repos/$repo/pulls/$n" --jq '.merge_commit_sha // ""')"
if [ "$merged" != "true" ] || [ -z "$sha" ]; then
  echo "!! 尚未合併(merged=$merged),不往下核對"; exit 1
fi

echo "=== 同步遠端追蹤參照(只動 .git)"
git fetch origin --prune 2>&1 | tail -5

if git merge-base --is-ancestor "$sha" origin/main; then
  echo "合併提交 $sha 在 origin/main 祖先鏈上"
else
  echo "!! 合併提交 $sha 不在 origin/main 祖先鏈上"; fail=1
fi

tmp="refs/tmp/p$n"
trap 'git update-ref -d "$tmp" 2>/dev/null' EXIT
if git fetch origin "refs/pull/$n/head:$tmp" >/dev/null 2>&1; then
  main_tree="$(git rev-parse 'origin/main^{tree}')"
  merged_tree="$(git merge-tree --write-tree origin/main "$tmp" 2>/dev/null || echo conflict)"
  echo "origin/main 樹: $main_tree"
  echo "合併後樹:      $merged_tree"
  [ "$main_tree" = "$merged_tree" ] && echo "兩棵樹相同" || { echo "!! 兩棵樹不同(合併後 main 有額外內容或有衝突)"; fail=1; }
else
  echo "!! 取不到 refs/pull/$n/head"; fail=1
fi

echo "=== 部署"
paths="$(deploy_paths)"
if [ "$paths" = "NONE" ]; then
  echo "origin/main 沒有 .github/workflows/deploy-pages.yml,略過部署核對"
else
  expect=0
  if [ "$paths" = "ALL" ]; then
    expect=1; echo "部署工作流程沒有 paths 過濾:任何合併都應觸發部署"
  else
    while IFS= read -r f; do
      [ -n "$f" ] && matches_any "$f" "$paths" && { expect=1; echo "動到部署觸發路徑:$f"; }
    done <<< "$(gh api "repos/$repo/pulls/$n/files" --paginate --jq '.[].filename')"
  fi
  runs="$(gh api "repos/$repo/actions/workflows/deploy-pages.yml/runs?head_sha=$sha" --jq .total_count)"
  echo "合併提交觸發的部署執行:${runs:-?} 筆(預期$([ "$expect" = 1 ] && echo "至少 1 筆" || echo " 0 筆"))"
  if { [ "$expect" = 1 ] && [ "${runs:-0}" -ge 1 ] 2>/dev/null; } || { [ "$expect" = 0 ] && [ "${runs:-x}" = 0 ]; }; then
    echo "部署符合預期"
  else
    echo "!! 部署不符預期"; fail=1
  fi
fi
gh api "repos/$repo/actions/runs?per_page=4" \
  --jq '.workflow_runs[] | [.name,.event,.head_branch,(.conclusion // "進行中"),.created_at] | @tsv'

echo "=== 本機分支(待清理清單,尚未刪除)"
git branch -vv
echo "本機 main 落後 origin/main: $(git rev-list --count main..origin/main) 個提交"
echo "=== 遠端分支"
git ls-remote --heads origin

exit "$fail"
