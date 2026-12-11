#!/usr/bin/env bash
# 資料提交(第 24 張;驗證被取消的處理是 M4 第 26 張;SPEC §3.4、§7.4 提交 job、INV-45、INV-54)。由收集工作流程的 commit job 執行,
# 工作目錄是已蓋上本輪產物的 main 簽出。測試:tests/test_commit_data.py(假 gh + 真的 git 裸庫)。
#
# 流程:只提交 docs/data/ 與 state/ → 推到 intel/collect-<run>-<attempt> → 開 PR → 等該 PR 的 pull_request 驗證
#   (停在 action_required 時以 API 核准,每個執行只核准一次;核准後等到它真的結束才下判斷,見 await_run)→ 以 --match-head-commit 綁定已驗證的提交壓縮合併 → 刪分支 → 觸發部署。
# 每次嘗試先重新對齊最新 main;rebase 衝突不自動解決(列出衝突檔案後放棄該次嘗試)。最多 COMMIT_ATTEMPTS 次。
# 驗證被取消(例如有人改了 PR 說明,edited 觸發新一輪而取消正在跑的這輪;validate-methodology.yml 是 cancel-in-progress)
#   不算失敗:改盯同一個提交 id 較大的 pull_request 驗證執行(照樣核准、等待、兩道檢查),每次嘗試最多跟 follow_limit(2)輪
#   (重試的下一次嘗試是新的提交,重新計數);找不到較新的那輪、或跟滿仍被取消,就以 validation-cancelled 結束
#   (PR 留著,看它最新的驗證,通過後手動合併)。只有 cancelled 會跟。
#   時間:每盯一個執行最壞約 17 分鐘(找執行 VALIDATION_POLLS×VALIDATION_POLL_SECONDS 約 5 分鐘、驗證 job 逾時 10 分鐘、
#   定案約 2 分鐘),一次嘗試跟滿 2 輪最壞約 51 分鐘,會超過提交 job 的 45 分鐘時限(被砍時不會寫出 reason)。
#   實務上較新那輪在舊的被取消時已經排入,跟的時候第一次查就找到;不另加總時間上限(第 26 張擁有者裁示)。
# 驗證失敗即停、PR 留著不關,資料不丟。觸發部署失敗只警示(INV-54)。
#
# 環境變數(必填):GH_REPO、RUN_ID、RUN_ATTEMPT、GH_TOKEN(給 gh)、GIT_TOKEN(給 git,經 credential helper)
# 環境變數(可選;線上用預設值,測試才設):COMMIT_ATTEMPTS(3)、VALIDATION_POLLS(30)、VALIDATION_POLL_SECONDS(10)、RETRY_BACKOFF_SECONDS(5)、
#   VALIDATION_SETTLE_POLLS(12;watch 返回而執行還沒真的結束時最多多看幾次,每次隔 VALIDATION_POLL_SECONDS 秒,預設共 2 分鐘)
# 結束碼:0 已合併或沒有資料變更;1 驗證失敗、驗證被取消而跟不到較新的那輪、找不到驗證執行、無法核准驗證(approve-failed)、
#   驗證核准後停在等待核准(awaiting-approval)、驗證沒有在時限內結束(validation-unfinished)或重試用盡(PR 留著);2 設定錯誤
#
# job 輸出(有 GITHUB_OUTPUT 時;M3 第 01 張,給 alert job 開 collector-failure 單):失敗時 reason=<原因代碼>
#   (清單與說明在 collector/alert_state.py 的 COMMIT_REASONS);分支推上去後 branch=、PR 開成後 pr=。
# 成功合併後清掉先前失敗留下的 intel/collect-* 資料 PR 與分支(本輪已含完整的樹);清理失敗只警示。
set -u

output() { [ -z "${GITHUB_OUTPUT:-}" ] || printf '%s=%s\n' "$1" "$2" >> "$GITHUB_OUTPUT"; }
# fail <結束碼> <原因代碼>
fail() { output reason "$2"; exit "$1"; }

for name in GH_REPO RUN_ID RUN_ATTEMPT GH_TOKEN GIT_TOKEN; do
  if [ -z "${!name:-}" ]; then
    echo "::error title=提交設定錯誤::缺少環境變數 $name"
    fail 2 config
  fi
done
attempts="${COMMIT_ATTEMPTS:-3}"
polls="${VALIDATION_POLLS:-30}"
poll_seconds="${VALIDATION_POLL_SECONDS:-10}"
settle="${VALIDATION_SETTLE_POLLS:-12}"
if ! [[ "$settle" =~ ^[0-9]+$ ]]; then
  echo "::error title=提交設定錯誤::VALIDATION_SETTLE_POLLS 必須是非負整數(實際是 $settle)"
  fail 2 config
fi
backoff="${RETRY_BACKOFF_SECONDS:-5}"
follow_limit=2   # 驗證被取消時每次嘗試最多改盯幾輪較新的執行(第 26 張擁有者裁示;不開放環境變數設定)

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
# 憑證只由環境變數即時提供:不寫進 .git/config、不出現在指令列或遠端網址。先清空 helper 清單(空值),
# 執行環境若另有 helper(例如 gh 的 git 憑證),git 會先問它而用錯憑證
git config --local credential.helper ''
git config --local --add credential.helper '!f() { echo username=x-access-token; echo "password=$GIT_TOKEN"; }; f'

# 來源帳的人工檔只由分析師經 PR 改(SPEC §5.9):資料提交永不帶它。工作目錄裡的版本(可能是舊產物蓋回來的)
# 一律換回 HEAD 的;HEAD 沒有這個檔就移除,不由這裡新增
manual_ledger="state/source-ledger-manual.json"
if git cat-file -e "HEAD:$manual_ledger" 2>/dev/null; then
  git checkout -q HEAD -- "$manual_ledger" || { echo "::error title=提交失敗::無法還原來源帳的人工檔"; fail 2 config; }
else
  rm -f "$manual_ledger"
fi
git add -A docs/data/ state/ || { echo "::error title=提交失敗::git add 失敗"; fail 2 config; }
if git diff --cached --quiet; then
  echo "沒有資料變更,本輪不提交、不部署"
  exit 0
fi
msg="chore(intel): 排程收集 $(TZ=Asia/Taipei date '+%Y-%m-%d %H:%M') CST(UTC+8)"   # 臺北時間;註明 UTC+8,免得誤讀成美國中部時間
branch="intel/collect-${RUN_ID}-${RUN_ATTEMPT}"
git commit -q -m "$msg" || { echo "::error title=提交失敗::git commit 失敗,本輪不推送"; fail 2 config; }
# 先把本輪資料原樣推到專屬分支保存:之後就算每次對齊 main 都衝突,資料也留在分支上,不只剩產物
if git push -q --force origin "HEAD:refs/heads/$branch"; then
  output branch "$branch"                 # 推上去了才宣稱資料保留在分支上
else
  echo "::warning title=保存分支失敗::本輪資料暫時只在產物裡;稍後的嘗試會再推送"
fi

# 成功合併後:關掉其他開啟中的資料 PR、刪掉其他資料分支。只認 intel/collect-<數字>-<數字>,其他 ref 一律不碰
cleanup_stale() {
  local rows refs n ref head
  local data_branch='^intel/collect-[0-9]+-[0-9]+$'
  # 每列「編號 頭端分支」;篩選在這裡做(不靠 --jq),人開的 intel/collect-xxx 分支不會被誤關
  if rows="$(gh pr list --state open --base main --json number,headRefName --jq '.[] | "\(.number) \(.headRefName)"')"; then
    while read -r n head; do
      [[ "$head" =~ $data_branch ]] || continue
      gh pr close "$n" --comment "較新的一輪排程收集(run ${RUN_ID})已合併,內含完整的資料;這張保留資料的 PR 不再需要。" > /dev/null \
        || echo "::warning title=清理失敗::關不掉舊的資料 PR #$n"
    done <<< "$rows"
  else
    echo "::warning title=清理失敗::查不到開啟中的資料 PR"
  fi
  if refs="$(gh api "repos/$GH_REPO/git/matching-refs/heads/intel/collect-" --jq '.[].ref')"; then
    for ref in $refs; do
      [[ "${ref#refs/heads/}" =~ $data_branch ]] && [ "$ref" != "${ref#refs/heads/}" ] || continue
      [ "$ref" = "refs/heads/$branch" ] && continue
      gh api -X DELETE "repos/$GH_REPO/git/$ref" > /dev/null || echo "::warning title=清理失敗::刪不掉舊的資料分支 ${ref#refs/heads/}"
    done
  else
    echo "::warning title=清理失敗::查不到舊的資料分支"
  fi
}

# 核准目前這個驗證執行($run);失敗即結束。機器開的 PR,驗證會停在 action_required,要以 API 核准才會執行(舊庫實測)
approve_run() {
  gh api -X POST "repos/$GH_REPO/actions/runs/$run/approve" > /dev/null || {
    echo "::error title=無法核准驗證::run $run;請核准後手動合併 PR $pr"
    fail 1 approve-failed
  }
  approved=1
}
# 等目前這個驗證執行結束(有上限);結果放在 watch_code(最後一次 watch 的結束碼)與 final(最後一次讀到的結論)。
# watch 返回不等於執行結束:核准之後的頭幾秒,執行在 API 上還是核准前「已結束、action_required」的樣子,或剛重新排入、還沒有結論,
# watch 會立刻返回(2026-11-24、11-25 第 36、37 次執行的事故:那時驗證其實才剛開始,約一分鐘後通過)。
# 所以沒有結論、或已核准卻還讀到 action_required 時,隔一個輪詢間隔再看,最多多看 VALIDATION_SETTLE_POLLS 次;
# watch 回非 0 而結論是 success(watch 自己出錯)也再看:已結束的 success 會讓 watch 立刻回 0。
# 有了別的結論(failure、cancelled…),或 watch 回 0 且結論是 success,就立刻返回。還沒核准的 action_required 也立刻返回,由呼叫端補核准。
# 看滿上限時原樣返回,由呼叫端依 final 分辨:action_required(核准後沒有開始)、空的(沒等到結束)、success 而 watch 非 0。
await_run() {
  local look
  for look in $(seq 0 "$settle"); do
    [ "$look" -gt 0 ] && sleep "$poll_seconds"
    watch_code=0
    gh run watch "$run" --exit-status --interval "$poll_seconds" > /dev/null || watch_code=$?
    final="$(gh api "repos/$GH_REPO/actions/runs/$run" --jq .conclusion 2>/dev/null)" || final=""
    [ -z "$final" ] && continue
    [ "$final" = "action_required" ] && [ "$approved" -eq 1 ] && continue
    [ "$final" = "success" ] && [ "$watch_code" -ne 0 ] && continue
    return 0
  done
}

# 找本次嘗試的提交($sha)的 pull_request 驗證執行(最新的一筆),只收 id 比 $1 大的(重查時不得回到同一輪或更舊的),
# 最多查 VALIDATION_POLLS 次;結果放在 run(找不到是空的)
find_run() {
  local after="$1" _
  run=""
  for _ in $(seq 1 "$polls"); do
    sleep "$poll_seconds"
    if ! run="$(gh run list --workflow validate-methodology.yml --branch "$branch" --event pull_request \
      --json databaseId,headSha --jq "map(select(.headSha == \"$sha\")) | .[0].databaseId // empty")"; then
      echo "::warning title=查詢驗證執行失敗::稍後再查"
      run=""
    fi
    [[ "$run" =~ ^[0-9]+$ ]] && [ "$run" -gt "$after" ] && break
    run=""
  done
}
# 盯住 $run 到它結束(必要時核准);結果同 await_run
watch_run() {
  # 機器開的 PR,驗證會停在 action_required,要以 API 核准才會執行(舊庫實測)
  if ! status="$(gh api "repos/$GH_REPO/actions/runs/$run" --jq .conclusion)"; then
    echo "::warning title=查不到驗證狀態::run $run;照樣等待它結束"
    status=""
  fi
  approved=0
  if [ "$status" = "action_required" ]; then
    approve_run
  fi
  await_run
  # 上面只在找到執行的那一刻查過一次:那時執行若還沒進入等待核准(結論是空的)就不會核准。
  # 等待後發現停在 action_required 而還沒核准過,就補核准、再等一次;每個執行只核准一次。
  # (預防性的:線上沒有觀察到這個順序;第 36、37 次執行的事故是 await_run 檔頭寫的那一種)
  if [ "$final" = "action_required" ] && [ "$approved" -eq 0 ]; then
    approve_run
    await_run
  fi
}

pr=""
for attempt in $(seq 1 "$attempts"); do
  [ "$attempt" -gt 1 ] && sleep $(( (attempt - 1) * backoff ))
  # --autostash:工作目錄裡與資料無關的未暫存變更不會擋住 rebase(也不會被提交)
  if ! git pull -q --rebase --autostash origin main; then
    conflicts="$(git diff --name-only --diff-filter=U | tr '\n' ' ')"
    git rebase --abort 2>/dev/null || true
    echo "::warning title=對齊 main 失敗::第 $attempt 次嘗試;衝突檔案:${conflicts:-(無;可能是網路或工作目錄狀態)}(不自動解決)"
    last=rebase
    continue
  fi
  # 規則集只保護 main;本輪專屬分支可以強推(rebase 後重推)
  if ! git push -q --force origin "HEAD:refs/heads/$branch"; then
    echo "::warning title=推送分支失敗::第 $attempt 次嘗試"
    last=push
    continue
  fi
  output branch "$branch"
  sha="$(git rev-parse HEAD)"
  if [ -z "$pr" ]; then
    pr="$(gh pr create --base main --head "$branch" --title "$msg" \
      --body "排程收集(run ${RUN_ID})自動開立;方法論驗證通過後由同一執行自動合併。")" || {
      pr=""
      echo "::warning title=開立 PR 失敗::第 $attempt 次嘗試"
      last=pr-create
      continue
    }
    output pr "$pr"
  fi
  find_run 0
  if [ -z "$run" ]; then
    echo "::error title=找不到驗證執行::$sha 的 pull_request 驗證沒有出現;PR $pr 留著待人工處理"
    fail 1 no-validation-run
  fi
  watch_run
  # 被較新的事件取消(例如有人改了 PR 說明,edited 觸發新一輪、取消正在跑的這輪):改盯同一個 sha 較新的那輪,
  # 每次嘗試最多跟 follow_limit 輪(第 26 張,擁有者裁示;再多多半是有人在反覆改,交給人處理)
  follows=0
  while [ "$final" = "cancelled" ]; do
    cancelled_run="$run"
    if [ "$follows" -ge "$follow_limit" ]; then
      echo "::error title=驗證被取消::run $cancelled_run 也被取消;已改盯 $follow_limit 輪較新的驗證,不再跟(可能有人在反覆改 PR);請看 PR $pr 最新的驗證,通過後手動合併"
      fail 1 validation-cancelled
    fi
    find_run "$cancelled_run"
    if [ -z "$run" ]; then
      echo "::error title=驗證被取消::run $cancelled_run 被較新的事件取消(例如有人改了 PR 說明),找不到同一個提交較新的驗證;請看 PR $pr 最新的驗證,通過後手動合併"
      fail 1 validation-cancelled
    fi
    follows=$((follows + 1))
    watch_run
  done
  if [ "$final" = "action_required" ]; then
    echo "::error title=驗證停在等待核准::run $run 核准後一直沒有開始執行;請到 PR $pr 核准驗證後手動合併"
    fail 1 awaiting-approval
  fi
  if [ -z "$final" ]; then
    echo "::error title=驗證沒有在時限內結束::run $run 還沒有結論(可能仍在執行,或查不到);請看它的結果,通過後手動合併 PR $pr"
    fail 1 validation-unfinished
  fi
  # 兩道都要過(最後一次 watch 與結論):watch 回 0 也只認 success(neutral、skipped、cancelled 不得當成通過);
  # 結論是 success 而 watch 一直回非 0 時不合併
  if [ "$final" != "success" ]; then
    echo "::error title=方法論驗證失敗::$branch 的驗證結論是 $final,不是 success;PR $pr 留著待人工審查"
    fail 1 validation-failed
  fi
  if [ "$watch_code" -ne 0 ]; then
    echo "::error title=方法論驗證失敗::$branch 的驗證結論是 success,但 gh run watch 回報失敗(結束碼 $watch_code),不合併;PR $pr 留著待人工審查"
    fail 1 validation-failed
  fi
  # --match-head-commit:被合併的就是驗證過的;分支在驗證期間被改動時合併會被拒
  if gh pr merge "$pr" --squash --match-head-commit "$sha" --subject "$msg" --body ""; then
    gh api -X DELETE "repos/$GH_REPO/git/refs/heads/$branch" > /dev/null || true
    # GITHUB_TOKEN 的推送不會觸發其他工作流程;它觸發的 workflow_dispatch 一律會建立執行(SPEC §7.4)
    if ! gh workflow run deploy-pages.yml --ref main; then
      echo "::warning title=觸發部署失敗::資料已合併;站台維持上一份,下一輪會部署完整的樹(INV-54)"
    fi
    echo "已合併 $pr"
    cleanup_stale
    exit 0
  fi
  echo "::warning title=合併被拒::第 $attempt 次嘗試;重新對齊 main 後重驗"
  last=merge-rejected
done
echo "::error title=提交失敗::$attempts 次嘗試都沒有合併;PR ${pr:-(未開立)} 留著,資料在分支 $branch"
fail 1 "exhausted:$last"
