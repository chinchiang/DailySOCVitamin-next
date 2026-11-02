#!/usr/bin/env bash
# 合併後核對(只讀取):用 GitHub API 確認拉取請求（PR）真的合併,再列出部署執行數與待清理的本機分支。
#
# 用法: tools/verify_merge.sh <拉取請求編號>
# 環境變數(可選):
#   EXPECT_DEPLOY_COUNT  部署工作流程的預期執行總數(預設 6)
#   EXPECT_DEPLOY_LATEST 最新一筆部署執行的 id(預設 41353451511)
#   動到 docs/**、publisher/** 或部署工作流程的票,部署數本來就會變;其餘票應與基準相同。
#
# 做的事(都不改專案檔案、不改分支):
#   1. API 取得 merged、merged_at、合併提交、PR 頭端
#   2. git fetch origin --prune(只更新 .git 內的遠端追蹤參照),確認合併提交在 origin/main 祖先鏈上
#   3. 比對「origin/main 的樹」與「PR 頭端合併後的樹」是否相同(暫存參照 refs/tmp/pN 用完即刪)
#   4. 部署工作流程的執行總數與最新 id、最近 4 筆工作流程執行
#   5. 本機分支、本機 main 落後幾個提交、遠端分支
#
# 刪除分支不在這裡做:列出清單後,等使用者說「確認刪除」,再手動
#   git checkout main && git merge --ff-only origin/main && git branch -D <分支>
# 沒有 jq,輸出整形一律用 gh 的 --jq。
set -u

n="${1:-}"
case "$n" in
  ''|*[!0-9]*) echo "用法: $0 <拉取請求編號>" >&2; exit 2 ;;
esac

repo="$(gh repo view --json nameWithOwner --jq .nameWithOwner)" || { echo "查不到儲存庫(gh 未登入?)" >&2; exit 2; }
expect_count="${EXPECT_DEPLOY_COUNT:-6}"
expect_latest="${EXPECT_DEPLOY_LATEST:-41353451511}"
fail=0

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

echo "=== 部署執行"
count="$(gh api "repos/$repo/actions/workflows/deploy-pages.yml/runs" --jq .total_count)"
latest="$(gh api "repos/$repo/actions/workflows/deploy-pages.yml/runs" --jq '.workflow_runs[0].id')"
echo "執行總數 $count(基準 $expect_count)、最新 id $latest(基準 $expect_latest)"
if [ "$count" = "$expect_count" ] && [ "$latest" = "$expect_latest" ]; then
  echo "與基準相同:沒有觸發部署"
else
  echo "!! 與基準不同:確認這張票是否本來就動了 docs/**、publisher/** 或部署工作流程"; fail=1
fi
gh api "repos/$repo/actions/runs?per_page=4" \
  --jq '.workflow_runs[] | [.name,.event,.head_branch,(.conclusion // "進行中"),.created_at] | @tsv'

echo "=== 本機分支(待清理清單,尚未刪除)"
git branch -vv
echo "本機 main 落後 origin/main: $(git rev-list --count main..origin/main) 個提交"
echo "=== 遠端分支"
git ls-remote --heads origin

exit "$fail"
