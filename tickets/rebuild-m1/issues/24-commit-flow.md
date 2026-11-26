# 24: 資料提交流程

**What to build:** 收集到的資料不得直推 `main`:推到 `intel/collect-<run>` 分支 → 開拉取請求 → 等該拉取請求的驗證 → 通過後壓縮合併,合併以 `--match-head-commit` 綁定已驗證的提交;最多重試 3 次(每次重新對齊最新 `main` 並重新驗證),驗證失敗即停、拉取請求留著不關。**舊庫的實測經驗(必須照做)**:(1) 拉取請求只認 `pull_request` 事件產生的 `test`,同一提交上用 `workflow_dispatch` 跑出的 `test` 不算(舊庫 10-07 實測,三次都成功仍被擋);(2) 機器開的拉取請求,驗證會停在 `action_required`,需用具 `actions: write` 的 API 核准後才會執行;(3) 個人帳號的儲存庫無法把 GitHub Actions 列為規則集旁路對象(API 回 422),所以不能靠旁路。**合併進 `main` 之後必須主動觸發部署**(自第 23 張移入):`GITHUB_TOKEN` 的推送不會觸發其他工作流程的 `push` 事件;資料拉取請求確實合併後,以 `gh workflow run deploy-pages.yml --ref main`(`workflow_dispatch`;GitHub 文件明載 `GITHUB_TOKEN` 觸發的 `workflow_dispatch` 一律建立執行)觸發,沒有資料變更就不觸發,觸發失敗只警示(SPEC 0.7.9 §7.4)。**人工步驟**(自第 23 張移入):第一次排程成功並部署後,到 `healthchecks.io` 取消暫停新庫的 check(解決遺留問題 L-03),並確認『忽略 ping、維持暫停』選項已關閉;新庫目前尚未設定 `HEALTHCHECK_PING_URL`(第 23 張合併時的部署顯示「略過外部存活回報」)。**人工前提**:新庫的 Actions 設定『允許 GitHub Actions 建立與核准拉取請求』目前是關閉的(2026-11-01 以 `gh api` 確認 `can_approve_pull_request_reviews: false`;舊庫為開啟),需擁有者同意後開啟。規格依據:§3.4、§7.4、`INV-45`/`46`/`54`。

**Blocked by:** 23(收集工作流程)

**Status:** done

- [x] 【人工】擁有者同意並開啟新庫的『允許 GitHub Actions 建立與核准拉取請求』設定,並以 `gh api` 讀回確認(2026-11-11:`can_approve_pull_request_reviews: true`,`default_workflow_permissions` 仍為 `read`)
- [x] 資料經 `intel/collect-<run>` 分支與拉取請求進 `main`,從不直推;`main` 的規則集(旁路 `pull_request`)不被改動(新庫 #62;規則集 `main-require-pr-and-ci` 最後更新 2026-11-01,旁路仍為 `pull_request`)
- [x] 合併綁定已驗證的提交;驗證期間分支被改動時合併被拒(`AC-P09` 同類情境)(`gh pr merge --match-head-commit`;`tests/test_commit_data.py` 的 `RetryTest`,新庫 #59)
- [x] 重試最多 3 次,每次重新驗證;3 次都失敗時拉取請求留著、流程明確失敗,資料不丟(`RetryTest`;衝突時先推分支保存。線上:PR #60 驗證失敗即停、PR 與分支留著)
- [x] 部署失敗不使資料提交失敗;下一輪部署完整的樹(`INV-54`、`AC-G06` 的資料面)(觸發失敗只 `::warning`,`DeployTriggerTest`;發布 job 每次從 `main` 取完整 `docs/`)
- [x] 合併資料進 `main` 後,部署確實被觸發並成功(不靠 `push` 事件);有線上證據(自第 23 張移入)(`workflow_dispatch` 部署 [`42981079040`](https://github.com/chinchiang/DailySOCVitamin-next/actions/runs/42981079040),deploy/verify/heartbeat 皆成功)
- [x] 【人工】第一次排程成功後,取消暫停 `healthchecks.io` 的 check,並確認接下來一輪的存活回報讓它維持正常(遺留問題 L-03;自第 23 張移入)(2026-11-15 擁有者確認 check 狀態 up、「暫停時忽略 ping」已關閉;`HEALTHCHECK_PING_URL` 自 2026-11-11 設定,部署 [`0`](https://github.com/chinchiang/DailySOCVitamin-next/actions/runs/0) 的 heartbeat 送出 ping 成功)
- [x] 有一次完整的線上演練:收集 → 拉取請求 → 驗證 → 合併 → 部署 → 部署後核對,附執行連結(2026-11-11:收集 [`42980832465`](https://github.com/chinchiang/DailySOCVitamin-next/actions/runs/42980832465) → #62 → 驗證 [`42980961783`](https://github.com/chinchiang/DailySOCVitamin-next/actions/runs/42980961783) → 合併 `2938207` → 部署與核對 [`42981079040`](https://github.com/chinchiang/DailySOCVitamin-next/actions/runs/42981079040))
