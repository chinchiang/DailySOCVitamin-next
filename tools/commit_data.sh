#!/usr/bin/env bash
# 資料提交(第 24 張;SPEC §3.4、§7.4 提交 job、INV-45、INV-54)。由收集工作流程的 commit job 執行,
# 工作目錄是已蓋上本輪產物的 main 簽出。測試:tests/test_commit_data.py(假 gh + 真的 git 裸庫)。
#
# 流程:只提交 docs/data/ 與 state/ → 推到 intel/collect-<run>-<attempt> → 開 PR → 等該 PR 的 pull_request 驗證
#   (停在 action_required 時以 API 核准)→ 以 --match-head-commit 綁定已驗證的提交壓縮合併 → 刪分支 → 觸發部署。
# 每次嘗試先重新對齊最新 main;rebase 衝突不自動解決(列出衝突檔案後放棄該次嘗試)。最多 COMMIT_ATTEMPTS 次。
# 驗證失敗即停、PR 留著不關,資料不丟。觸發部署失敗只警示(INV-54)。
#
# 環境變數(必填):GH_REPO、RUN_ID、RUN_ATTEMPT、GH_TOKEN(給 gh)、GIT_TOKEN(給 git,經 credential helper)
# 環境變數(可選,測試用):COMMIT_ATTEMPTS(3)、VALIDATION_POLLS(30)、VALIDATION_POLL_SECONDS(10)、RETRY_BACKOFF_SECONDS(5)
# 結束碼:0 已合併或沒有資料變更;1 驗證失敗、找不到驗證執行或重試用盡(PR 留著);2 設定錯誤
set -u

for name in GH_REPO RUN_ID RUN_ATTEMPT GH_TOKEN GIT_TOKEN; do
  if [ -z "${!name:-}" ]; then
    echo "::error title=提交設定錯誤::缺少環境變數 $name"
    exit 2
  fi
done
attempts="${COMMIT_ATTEMPTS:-3}"
polls="${VALIDATION_POLLS:-30}"
poll_seconds="${VALIDATION_POLL_SECONDS:-10}"
backoff="${RETRY_BACKOFF_SECONDS:-5}"

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
# 憑證只由環境變數即時提供:不寫進 .git/config、不出現在指令列或遠端網址。先清空 helper 清單(空值),
# 執行環境若另有 helper(例如 gh 的 git 憑證),git 會先問它而用錯憑證
git config --local credential.helper ''
git config --local --add credential.helper '!f() { echo username=x-access-token; echo "password=$GIT_TOKEN"; }; f'

git add -A docs/data/ state/ || { echo "::error title=提交失敗::git add 失敗"; exit 2; }
if git diff --cached --quiet; then
  echo "沒有資料變更,本輪不提交、不部署"
  exit 0
fi
msg="chore(intel): 排程收集 $(TZ=Asia/Taipei date '+%Y-%m-%d %H:%M') CST(UTC+8)"   # 臺北時間;註明 UTC+8,免得誤讀成美國中部時間
branch="intel/collect-${RUN_ID}-${RUN_ATTEMPT}"
git commit -q -m "$msg" || { echo "::error title=提交失敗::git commit 失敗,本輪不推送"; exit 2; }
# 先把本輪資料原樣推到專屬分支保存:之後就算每次對齊 main 都衝突,資料也留在分支上,不只剩產物
git push -q --force origin "HEAD:refs/heads/$branch" \
  || echo "::warning title=保存分支失敗::本輪資料暫時只在產物裡;稍後的嘗試會再推送"

pr=""
for attempt in $(seq 1 "$attempts"); do
  [ "$attempt" -gt 1 ] && sleep $(( (attempt - 1) * backoff ))
  # --autostash:工作目錄裡與資料無關的未暫存變更不會擋住 rebase(也不會被提交)
  if ! git pull -q --rebase --autostash origin main; then
    conflicts="$(git diff --name-only --diff-filter=U | tr '\n' ' ')"
    git rebase --abort 2>/dev/null || true
    echo "::warning title=對齊 main 失敗::第 $attempt 次嘗試;衝突檔案:${conflicts:-(無;可能是網路或工作目錄狀態)}(不自動解決)"
    continue
  fi
  # 規則集只保護 main;本輪專屬分支可以強推(rebase 後重推)
  if ! git push -q --force origin "HEAD:refs/heads/$branch"; then
    echo "::warning title=推送分支失敗::第 $attempt 次嘗試"
    continue
  fi
  sha="$(git rev-parse HEAD)"
  if [ -z "$pr" ]; then
    pr="$(gh pr create --base main --head "$branch" --title "$msg" \
      --body "排程收集(run ${RUN_ID})自動開立;方法論驗證通過後由同一執行自動合併。")" || {
      pr=""
      echo "::warning title=開立 PR 失敗::第 $attempt 次嘗試"
      continue
    }
  fi
  run=""
  for _ in $(seq 1 "$polls"); do
    sleep "$poll_seconds"
    if ! run="$(gh run list --workflow validate-methodology.yml --branch "$branch" --event pull_request \
      --json databaseId,headSha --jq "map(select(.headSha == \"$sha\")) | .[0].databaseId // empty")"; then
      echo "::warning title=查詢驗證執行失敗::稍後再查"
      run=""
    fi
    [ -n "$run" ] && break
  done
  if [ -z "$run" ]; then
    echo "::error title=找不到驗證執行::$sha 的 pull_request 驗證沒有出現;PR $pr 留著待人工處理"
    exit 1
  fi
  # 機器開的 PR,驗證會停在 action_required,要以 API 核准才會執行(舊庫實測)
  if ! status="$(gh api "repos/$GH_REPO/actions/runs/$run" --jq .conclusion)"; then
    echo "::warning title=查不到驗證狀態::run $run;照樣等待它結束"
    status=""
  fi
  if [ "$status" = "action_required" ]; then
    gh api -X POST "repos/$GH_REPO/actions/runs/$run/approve" > /dev/null || {
      echo "::error title=無法核准驗證::run $run;請核准後手動合併 PR $pr"
      exit 1
    }
  fi
  # 兩道都要過:watch 回非 0 即失敗;watch 回 0 也只認 success(neutral、skipped、cancelled 不得當成通過)
  # 結論不論 watch 結果都查一次,失敗訊息才寫得出實際結論(failure、cancelled…)而不是「未知」
  watch_code=0
  gh run watch "$run" --exit-status --interval "$poll_seconds" > /dev/null || watch_code=$?
  final="$(gh api "repos/$GH_REPO/actions/runs/$run" --jq .conclusion 2>/dev/null)" || final=""
  if [ "$watch_code" -ne 0 ] || [ "$final" != "success" ]; then
    echo "::error title=方法論驗證失敗::$branch 的驗證結論是 ${final:-未知},不是 success;PR $pr 留著待人工審查"
    exit 1
  fi
  # --match-head-commit:被合併的就是驗證過的;分支在驗證期間被改動時合併會被拒
  if gh pr merge "$pr" --squash --match-head-commit "$sha" --subject "$msg" --body ""; then
    gh api -X DELETE "repos/$GH_REPO/git/refs/heads/$branch" > /dev/null || true
    # GITHUB_TOKEN 的推送不會觸發其他工作流程;它觸發的 workflow_dispatch 一律會建立執行(SPEC §7.4)
    if ! gh workflow run deploy-pages.yml --ref main; then
      echo "::warning title=觸發部署失敗::資料已合併;站台維持上一份,下一輪會部署完整的樹(INV-54)"
    fi
    echo "已合併 $pr"
    exit 0
  fi
  echo "::warning title=合併被拒::第 $attempt 次嘗試;重新對齊 main 後重驗"
done
echo "::error title=提交失敗::$attempts 次嘗試都沒有合併;PR ${pr:-(未開立)} 留著,資料在分支 $branch"
exit 1
