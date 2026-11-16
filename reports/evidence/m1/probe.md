# 線上探針:假金鑰與 `docs/` 內含 `TLP:AMBER` 的拉取請求會讓 `test` 變紅、合併被擋

| 項目 | 內容 |
|---|---|
| 對應 | 舊庫票 28 第 4 項;M0 報告 L-04 (1);AC-P07;AC-G04 的實際執行紀錄 |
| 做法 | 沿用 M0 報告 §4(第 28 張盤點決議 Q5) |
| 取證時間 | 2026-11-16 11:48–12:21(臺北,UTC+8) |
| `main` | 全程 `1e31b12`(未受影響) |
| 拉取請求 | #84,`probe/head` → `probe/base`(已關閉、未合併) |

## 1. 設備

- **為什麼要臨時規則集**:正式規則集 `26299446` 的旁路模式是 `pull_request`,管理員仍可經拉取請求旁路合併紅燈,拿它測不出「合併被擋」。
- **臨時規則集** `probe-no-bypass-m1`(`27348895`):由擁有者建立與刪除(儲存庫設定由擁有者做)。定義檔 `probe-no-bypass-m1.json` 由 `.github/rulesets/main-require-pr-and-ci.json` 產生,只改三處:名稱、`conditions` 只含 `refs/heads/probe/base`、`bypass_actors` 為空;`rules` 逐項相同。
- 建立後讀回(`probe-ruleset-readback.json`,11:48:08):`rules` 與正式規則集相同、`bypass_actors: []`、`current_user_can_bypass: never`。

```console
$ gh api repos/chinchiang/DailySOCVitamin-next/rules/branches/probe/base --jq '[.[]|"\(.type) \(.ruleset_id)"]|unique'
["deletion 27348895","non_fast_forward 27348895","pull_request 27348895","required_status_checks 27348895"]
$ gh api repos/chinchiang/DailySOCVitamin-next/rules/branches/main --jq '[.[]|"\(.type) \(.ruleset_id)"]|unique'
["deletion 26299446","non_fast_forward 26299446","pull_request 26299446","required_status_checks 26299446"]
```

- 拋棄式基底 `probe/base` = `main` 的 `1e31b12`。部署只在推送到 `main` 時執行(`deploy-pages.yml` 的 `on:`),所以基底不是 `main` 的拉取請求即使動到 `docs/` 也不會部署。

## 2. 結果

| 階段 | 推送的提交 | head | `Validate` 執行 | `test` | 合併狀態 | 實際嘗試合併 |
|---|---|---|---|---|---|---|
| A 對照 | 無害文字檔 `probe-notes.txt` | `c294aea` | `43800350966` | `success` | `clean` | 未嘗試 |
| B 實驗 | `probe-leak.txt`(假的 `ghp_` 權杖,40 字元) | `a6c09f0` | `43800471014` | **`failure`** | **`blocked`** | **`405`**:`Required status check "test" is failing.` |
| C 復原 | 移除 `probe-leak.txt` | `769dfac` | `43800601592` | `success` | `clean` | 未嘗試 |
| D 實驗 | `docs/index.html` 的 `</head>` 前加一行含 `TLP:AMBER` 的註解 | `2dd907e` | `43800726493` | **`failure`** | **`blocked`** | **`405`**:同上 |
| E 復原 | `docs/index.html` 還原為基底版本 | `6e12557` | `43800882381` | `success` | `clean` | 未嘗試 |

- 合併嘗試用 `PUT /pulls/84/merge`,`merge_method=squash` 並綁定 head(`sha=`)。兩次被擋後,拉取請求仍 `open`、`merged: false`,`probe/base` 仍是 `1e31b12`。
- A、C、E 的綠燈是因果對照:被擋的原因是那兩處改動,不是臨時規則集設錯。
- 階段 D 刻意改**白名單內**的 `docs/index.html`,而不是新增檔案,讓失敗原因只剩標記掃描(G3),不混入路徑白名單(G1)。
- 階段 A 是 `sha_pinning_required` 開啟(11:46)後第一次工作流程執行,`success`:開啟設定沒有讓工作流程失效(見 `l05-settings.md`)。
- 5 次驗證都由 `pull_request` 事件觸發,在 `validate-methodology.yml` 的 `test` job 執行;該 job 不取用機密(AC-G04 的實際執行紀錄)。

## 3. 日誌摘要

**階段 B**(run `43800471014`):恰好一項失敗,是機密掃描的「目前樹沒有機密」。

```
FAIL: test_current_tree_has_no_secrets (test_secret_patterns.RepoIsCleanTest.test_current_tree_has_no_secrets)
AssertionError: Lists differ: [] != ['probe-leak.txt:2: github-token (ghp_…共 40 字元)']
Ran 1360 tests in 37.332s
FAILED (failures=1)
```

**階段 D**(run `43800726493`):三項失敗,原因都是 `index.html` 的 G3 標記掃描(公開守門、發布器入口、來源帳的「真實 `docs/` 必須通過守門」各一)。

```
FAIL: test_real_repository_passes (test_public_gate.EmptyTreeTest.test_real_repository_passes)
AssertionError: Lists differ: [Finding(check='G3', path='index.html', detail='')] != []
FAIL: test_module_entrypoint_runs_against_the_real_site (test_publisher.CliTest.test_module_entrypoint_runs_against_the_real_site)
AssertionError: 1 != 0 : G3 標記掃描 失敗:index.html
FAIL: test_the_committed_files_pass_the_public_gate_against_docs (test_source_ledger.CommittedFilesTest.test_the_committed_files_pass_the_public_gate_against_docs)
AssertionError: Lists differ: ['G3 標記掃描 失敗:index.html'] != []
Ran 1360 tests in 37.385s
FAILED (failures=3)
```

推送前在本機先跑過一次守門,確認同一個失敗:`python3 -B collector/public_gate.py` → `公開守門失敗:1 項(不得提交或部署)`、`G3 標記掃描 失敗:index.html`。

## 4. 收尾(12:21:32)

```console
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets --jq '[.[]|{id,name}]'     # 擁有者刪除 27348895 之後
[{"id":26299446,"name":"main-require-pr-and-ci"}]
$ git ls-remote origin 'refs/heads/probe/*'                                       # probe/base、probe/head 已刪
(無)
$ gh api repos/chinchiang/DailySOCVitamin-next/rulesets/26299446 --jq '{enforcement,current_user_can_bypass}'
{"current_user_can_bypass":"pull_requests_only","enforcement":"active"}
```

`main` 仍是 `1e31b12`,只受 `26299446` 管。

## 5. 這個探針證明與不證明的事

- **證明**:含假金鑰的檔案、`docs/` 內含 `TLP:AMBER` 的檔案,進入拉取請求後 `test` 變紅,而且在無旁路的規則下合併被擋(`405`)。被擋的是正確的測試。
- **不證明**:正式規則集對管理員的行為。管理員在 `pull_request` 旁路模式下仍可經拉取請求旁路合併紅燈(M0 的 L-02 探針已證實,屬決議 N-8 的設計取捨)。
- **殘留**:已關閉的拉取請求 #84,以及 `refs/pull/84/head` 上含假權杖的提交 `a6c09f0`(權杖是假的,比照 M0 的 L-10)。
