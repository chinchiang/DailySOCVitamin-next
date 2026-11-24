#!/usr/bin/env bash
# 告警單的開、更新與關閉(M3 第 01 張;SPEC §11;AC-O04、AC-O07)。由告警 job 在判定之後執行。
# 測試:tests/test_alert_issue.py(假 gh)。
#
# 用法: tools/alert_issue.sh <標籤> <failing|healthy|noop> <單行說明>
#   failing:該標籤沒有開啟中的單 → 開單並指派(指派失敗仍開單);已有 → 在第一張留言,不重開
#   healthy:該標籤開啟中的單全部留言並關閉(兩個告警來源可能各開過一張,恢復時一併關)
#   noop:什麼都不做
# 環境變數:GH_TOKEN、GH_REPO(必填);ASSIGNEE(可空:不指派)
# 結束碼:0 完成;1 查不到現有的單或開不成單;2 用法錯誤
set -u

usage() { echo "用法: $0 <標籤> <failing|healthy|noop> <單行說明>" >&2; exit 2; }
[ $# -eq 3 ] || usage
label="$1"; state="$2"; detail="$3"

# 標籤 → 顏色、標籤說明、單的標題、單尾的說明(新增告警種類時在這裡加一列)
case "$label" in
  collector-failure)
    color=B60205; about="排程收集失敗或資料過期"
    title="排程收集失敗:儀表板資料未更新"
    footer="本單由收集工作流程的 alert job 自動開立;下一輪收集成功時會自動留言並關閉。" ;;
  *) echo "::error title=告警設定錯誤::沒有定義的標籤 $label" >&2; exit 2 ;;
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

# 查不到現況就停:不得當成「沒有單」而重複開單,也不得略過關單卻回報成功
if ! nums="$(gh issue list --label "$label" --state open --json number --jq '.[].number')"; then
  echo "::error title=告警失敗::查不到 $label 開啟中的單;本次判定是 $state:$detail"
  exit 1
fi

if [ "$state" = "healthy" ]; then
  for n in $nums; do
    gh issue comment "$n" --body "$detail" || echo "::warning title=告警留言失敗::#$n"
    gh issue close "$n" || echo "::warning title=告警關單失敗::#$n"
  done
  exit 0
fi

first="$(printf '%s\n' "$nums" | head -n 1)"
if [ -n "$first" ]; then
  gh issue comment "$first" --body "$detail" || echo "::warning title=告警留言失敗::#$first"
  [ -z "$assignee" ] || gh issue edit "$first" --add-assignee "$assignee" > /dev/null 2>&1 || true
  exit 0
fi
gh label create "$label" --color "$color" --description "$about" > /dev/null 2>&1 || true   # 已存在時會失敗,無妨
body="$detail"$'\n\n'"$footer"
if [ -n "$assignee" ] && gh issue create --assignee "$assignee" --label "$label" --title "$title" --body "$body"; then
  exit 0
fi
# 被指派者一定收到通知;但指派失敗(帳號不存在、沒有權限)不得讓單開不出來
gh issue create --label "$label" --title "$title" --body "$body" && exit 0
echo "::error title=告警失敗::開不成 $label 單;內容:$detail"
exit 1
