#!/usr/bin/env bash
# 告警單的開、更新與關閉(M3 第 01、02 張;SPEC §11;AC-O04、AC-O05、AC-O07)。由告警 job 在判定之後執行。
# 測試:tests/test_alert_issue.py(假 gh)。
#
# 用法: tools/alert_issue.sh <告警種類> <failing|healthy|noop> <單行說明>
#   告警種類:collector-failure(收集或提交 job 失敗)、site-stale(公開站台過期)共用標籤 collector-failure;
#     data-quality(公開站台的資料品質)、deploy-quality(部署失敗或部署後不一致)共用標籤 data-quality(M3 第 11 張)。
#     repo-visibility(儲存庫不是 Private)自己一個標籤;ruleset-drift(規則集漂移)、pages-source(Pages 來源)共用標籤
#     ruleset-drift(M3 第 08 張)。confirmation-review(確認清單有待覆核的項目;M3 第 09 張)自己一個標籤。
#     actions-usage(Actions 用量接近或超過預算;M3 第 14 張)用 data-quality 標籤。
#     同標籤的種類以**標題**分辨,各自只開關自己的單——否則收集成功、部署一直失敗時,收集的 alert job
#     會關掉看門狗開的單,看門狗下一次檢查又開,如此反覆。
#   failing:沒有自己的單 → 開單並指派(指派失敗仍開單);已有 → 在第一張留言,不重開
#     (confirmation-review、actions-usage 是「內容有變才留言」:見下方 again=changed)
#     (看門狗的種類——site-stale、data-quality、repo-visibility、ruleset-drift、pages-source——是每 6 小時重判同一份狀態,
#      已有單時不重複留言;說明之後若有變化也不會留言,以最新一次執行的日誌為準)
#   healthy:自己開啟中的單全部留言並關閉
#   noop:什麼都不做
# 環境變數:GH_TOKEN、GH_REPO(必填);ASSIGNEE(可空:不指派);BODY_FILE(可空:存放多行明細的檔案路徑,接在說明之後);
#   FP_KEY(可空:只有 actions-usage 讀它,當指紋的來源;不含機密、不含明細)
# 結束碼:0 完成;1 查不到現有的單或開不成單;2 用法錯誤
set -u

usage() { echo "用法: $0 <告警種類> <failing|healthy|noop> <單行說明>" >&2; exit 2; }
[ $# -eq 3 ] || usage
kind="$1"; state="$2"; detail="$3"

# 告警種類 → 標籤、顏色、標籤說明、單的標題(同標籤內必須唯一)、已有單時是否再留言、單尾的說明
case "$kind" in
  collector-failure)
    label=collector-failure; color=B60205; about="排程收集失敗或資料過期"
    title="排程收集失敗:儀表板資料未更新"; again=yes
    footer="本單由收集工作流程的 alert job 自動開立;下一輪收集成功時會自動留言並關閉。" ;;
  site-stale)
    label=collector-failure; color=B60205; about="排程收集失敗或資料過期"
    title="公開站台資料過期:超過門檻沒有新資料"; again=no
    footer="本單由站台看門狗(watchdog.yml,每 6 小時)自動開立;公開站台的資料恢復新鮮時會自動留言並關閉。" ;;
  data-quality)
    label=data-quality; color=D93F0B; about="收集成功但資料或部署有問題"
    title="資料品質異常:收集成功但來源或資料有問題"; again=no
    footer="本單由站台看門狗(watchdog.yml,每 6 小時)依公開站台的 latest.json 與 run-status.json 自動開立;資料品質恢復時會自動留言並關閉(收集成功本身不會關閉本單)。" ;;
  deploy-quality)
    label=data-quality; color=D93F0B; about="收集成功但資料或部署有問題"
    title="部署異常:公開站台沒有更新成剛部署的資料"; again=yes
    footer="本單由部署工作流程(deploy-pages.yml)的 alert job 自動開立;下一次部署成功且站台內容一致時會自動留言並關閉。" ;;
  actions-usage)
    label=data-quality; color=D93F0B; about="收集成功但資料或部署有問題"
    title="Actions 用量接近預算"; again=changed
    footer="本單由儲存庫看門狗(watchdog.yml 的 repo job,一天量一次)依本庫近 30 天各 job 的執行時間自動開立;用量降回提醒門檻以下時會自動留言並關閉。開單後只有在「接近預算」與「超過預算」之間變動時才會留言;數字平常的漲跌以最新一次量測的日誌為準。" ;;
  repo-visibility)
    label=repo-visibility; color=000000; about="儲存庫必須維持 Private"
    title="儲存庫不是 Private:內容與 git 歷史已公開"; again=no
    footer="本單由儲存庫看門狗(watchdog.yml 的 repo job,每 6 小時)自動開立;儲存庫改回 Private 後會自動留言並關閉。" ;;
  ruleset-drift)
    label=ruleset-drift; color=5319E7; about="線上的保護設定與定義不一致"
    title="main 的規則集與定義檔不一致"; again=no
    footer="本單由儲存庫看門狗(watchdog.yml 的 repo job,每 6 小時)自動開立;線上的規則集與定義檔恢復一致時會自動留言並關閉。差異之後若有變化不會另外留言,以最新一次執行的日誌為準。" ;;
  pages-source)
    label=ruleset-drift; color=5319E7; about="線上的保護設定與定義不一致"
    title="Pages 的來源不是 GitHub Actions"; again=no
    footer="本單由儲存庫看門狗(watchdog.yml 的 repo job,每 6 小時)自動開立;Pages 的來源改回 GitHub Actions 後會自動留言並關閉。" ;;
  confirmation-review)
    label=confirmation-review; color=FBCA04; about="確認清單有待覆核的項目"
    title="確認清單有待覆核的項目"; again=changed
    footer="本單由儲存庫看門狗(watchdog.yml 的 repo job,每 6 小時)依 state/confirmation-diagnostics.json 自動開立;明細有變時會留言更新,診斷清空後會自動留言並關閉。" ;;
  *) echo "::error title=告警設定錯誤::沒有定義的告警種類 $kind" >&2; exit 2 ;;
esac
case "$state" in
  noop) exit 0 ;;
  failing|healthy) ;;
  *) usage ;;
esac
[ -n "$detail" ] || usage
for name in GH_TOKEN GH_REPO; do
  [ -n "${!name:-}" ] || { echo "::error title=告警設定錯誤::缺少環境變數 $name" >&2; exit 2; }
done
assignee="${ASSIGNEE:-}"
# 多行的明細(可空)接在單行說明之後;只用在開單與留言,不印到日誌。只從檔案讀(BODY_FILE 是路徑):
# 明細若放在環境變數裡,Actions 會把它印在步驟日誌的開頭。檔案不存在或是空的就當作沒有明細。
# 關單(healthy)的留言只用單行說明,不帶明細
details=""
if [ -n "${BODY_FILE:-}" ]; then
  details="$(cat "$BODY_FILE" 2> /dev/null)" || details=""
fi
content="$detail"
[ -z "$details" ] || content="$detail"$'\n\n'"$details"
# again=changed 的種類:每次貼文附一個指紋,與自己上一次貼的比對,內容有變才留言。
# 指紋的來源:actions-usage 只看 FP_KEY(級別;說明裡的數字每次都變,沒傳到時用固定字串,不退回看說明);
# 其他種類看明細(有的話),沒有明細才看單行說明——單行說明可能含每輪都變的時間,不能讓它觸發留言
marker=""
if [ "$again" = changed ]; then
  # 用 python3 算(腳本本來就依賴它):開發機不一定有 sha256sum
  fp_source="${details:-$detail}"
  [ "$kind" != actions-usage ] || fp_source="${FP_KEY:-level-unknown}"
  marker="<!-- fp:$(printf '%s' "$fp_source" | python3 -c 'import hashlib, sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest()[:16])') -->"
fi

# 查不到現況就停:不得當成「沒有單」而重複開單,也不得略過關單卻回報成功
if ! rows="$(gh issue list --label "$label" --state open --limit 200 --json number,title --jq '.[] | "\(.number)\t\(.title)"')"; then
  echo "::error title=告警失敗::查不到 $label 開啟中的單;本次判定是 $state:$detail"
  exit 1
fi
# 只認標題完全相同的單(篩選在這裡做,不靠 --jq):同標籤下別種告警的單、人手動開的單都不碰
nums=""
while IFS=$'\t' read -r n t; do
  [ "$t" = "$title" ] && nums="$nums $n"
done <<< "$rows"

if [ "$state" = "healthy" ]; then
  for n in $nums; do
    gh issue comment "$n" --body "$detail" || echo "::warning title=告警留言失敗::#$n"
    gh issue close "$n" || echo "::warning title=告警關單失敗::#$n"
  done
  exit 0
fi

first=""
for n in $nums; do first="$n"; break; done
if [ -n "$first" ]; then
  [ "$again" != no ] || exit 0
  if [ "$again" = changed ]; then
    # 自己最後一則帶指紋的貼文(內文或留言;人的留言沒有指紋,不算)。讀不到就照樣留言:寧可多一則,不讓內容過期
    last=""
    if posted="$(gh issue view "$first" --json body,comments)"; then
      last="$(printf '%s' "$posted" | python3 -c '
import json, re, sys
try:
    d = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    texts = [d.get("body") or ""] + [(c or {}).get("body") or "" for c in d.get("comments") or []]
    found = re.findall(r"<!-- fp:[0-9a-f]{16} -->", "\n".join(texts))
    print(found[-1] if found else "")
except Exception:
    print("")
')" || last=""
    fi
    [ "$last" != "$marker" ] || exit 0
    content="$content"$'\n\n'"$marker"
  fi
  gh issue comment "$first" --body "$content" || echo "::warning title=告警留言失敗::#$first"
  [ -z "$assignee" ] || gh issue edit "$first" --add-assignee "$assignee" > /dev/null 2>&1 || true
  exit 0
fi
gh label create "$label" --color "$color" --description "$about" > /dev/null 2>&1 || true   # 已存在時會失敗,無妨
body="$content"$'\n\n'"$footer"
[ -z "$marker" ] || body="$body"$'\n\n'"$marker"
if [ -n "$assignee" ] && gh issue create --assignee "$assignee" --label "$label" --title "$title" --body "$body"; then
  exit 0
fi
# 被指派者一定收到通知;但指派失敗(帳號不存在、沒有權限)不得讓單開不出來
gh issue create --label "$label" --title "$title" --body "$body" && exit 0
echo "::error title=告警失敗::開不成 $label 單;內容:$detail"
exit 1
