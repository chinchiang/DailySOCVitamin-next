# L-05 (b)(c):`sha_pinning_required` 與 Dependabot 安全性警示

| 項目 | 內容 |
|---|---|
| 對應 | M0 報告 L-05 (b)(c);舊庫票 28 第 2 項;第 28 張盤點決議 Q6 |
| 儲存庫 | `chinchiang/DailySOCVitamin-next` |
| 操作者 | 擁有者(儲存庫設定由擁有者做,`AGENTS.md`) |
| 取證 | 2026-11-16(臺北,UTC+8) |

## 開啟前的前提:所有工作流程的動作都固定到完整 SHA

```console
$ grep -h 'uses:' .github/workflows/*.yml | grep -cvE '@[0-9a-f]{40}( |$)'
0
```

`main` = `1e31b12`。沒有任何一行 `uses:` 未固定到 40 位 SHA,所以開啟 `sha_pinning_required` 不會讓現有工作流程失效(`tests/test_workflow_hygiene.py` 本來就在拉取請求驗證中強制這件事;平台設定是重複把關)。

## 開啟前(兩次讀取)

```console
# 2026-11-16 11:40:26 +0800
$ gh api repos/chinchiang/DailySOCVitamin-next/actions/permissions
{"enabled":true,"allowed_actions":"all","sha_pinning_required":false}
$ gh api -i repos/chinchiang/DailySOCVitamin-next/vulnerability-alerts | head -1
HTTP/2.0 404 Not Found

# 2026-11-16 11:42:42 +0800(同上,未變)
{"enabled":true,"allowed_actions":"all","sha_pinning_required":false}
HTTP/2.0 404 Not Found
```

`vulnerability-alerts` 回 `404` 表示未啟用,啟用時回 `204`(GitHub REST 文件 "Check if vulnerability alerts are enabled for a repository")。

## 擁有者執行的設定

```console
$ gh api -X PUT repos/chinchiang/DailySOCVitamin-next/actions/permissions -F enabled=true -f allowed_actions=all -F sha_pinning_required=true
(無輸出,成功)
$ gh api -X PUT repos/chinchiang/DailySOCVitamin-next/vulnerability-alerts
(無輸出,成功)
```

`enabled`、`allowed_actions` 照原值帶入,只改 `sha_pinning_required`。

## 開啟後

```console
# 2026-11-16 11:46:23 +0800(第一項設定之後)
{"enabled":true,"allowed_actions":"all","sha_pinning_required":true}
HTTP/2.0 404 Not Found

# 2026-11-16 11:46:39 +0800(兩項設定之後)
$ gh api repos/chinchiang/DailySOCVitamin-next/actions/permissions
{"enabled":true,"allowed_actions":"all","sha_pinning_required":true}
$ gh api -i repos/chinchiang/DailySOCVitamin-next/vulnerability-alerts | head -1
HTTP/2.0 204 No Content
$ gh api repos/chinchiang/DailySOCVitamin-next --jq '{private,visibility}'
{"private":true,"visibility":"private"}
```

## 結論

- L-05 (b) `sha_pinning_required`:**已解決**(`false` → `true`)。
- L-05 (c) Dependabot 安全性警示:**已解決**(`404` → `204`)。
- 未變更:`enabled`、`allowed_actions`、儲存庫可見性。
- 範圍外、未開啟:Dependabot 安全性更新(`automated-security-fixes` 讀回 `{"enabled":false,"paused":false}`)。決議 Q6 只要求警示;專案零相依,更新只會涉及 GitHub Actions,而動作版本已由 `.github/dependabot.yml` 的版本更新處理。
- 開啟後第一次工作流程執行的結果,見 M1 驗收報告的探針段(階段 A 的 `test` 執行)。

## 重查

```bash
gh api repos/chinchiang/DailySOCVitamin-next/actions/permissions --jq .sha_pinning_required   # true
gh api -i repos/chinchiang/DailySOCVitamin-next/vulnerability-alerts | head -1              # 204
```
