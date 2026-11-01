# M0 驗收彙整與完成報告

| 項目 | 內容 |
|---|---|
| 對應票 | 舊庫 `.scratch/rebuild-m0/issues/08-m0-acceptance.md` |
| 規格依據 | `SPEC.md` 0.7.1:§15.1 M0 列的完成標準、§15.3「動工時須驗證的前提」 |
| 取證時間 | 2026-11-01 14:58–15:00(臺北時間,UTC+8) |
| 取證時的 `main` | `ba0349dc4efcba31598be3afda3ab388f0408127` |
| 儲存庫 | `chinchiang/DailySOCVitamin-next`(私有) |
| 公開站台 | `https://chinchiang.github.io/DailySOCVitamin-next/` |

本報告放在 `reports/`,**不在** `docs/`,所以不會進入部署包(公開守門的路徑白名單也不收)。
所有數字都是取證當下用指令重新取得的,指令列在附錄;**會隨時間變動的狀態(執行紀錄、規則集、密鑰)請用附錄指令重查,不要只信本文**。

## 1. 結論

**M0 的程式與設定部分達成;驗收清單 10 項中 9 項通過、1 項部分通過,沒有未達成項。**(取證後於 15:06 補做 L-01,第 5 項由「部分通過」轉為「通過」。)

| 結果 | 項數 | 項目 |
|---|---|---|
| 通過 | 9 | 第 1、2、3、4、5、6、7、8、10 項 |
| 部分通過 | 1 | 第 9 項(`healthchecks.io`:儀表板不可見、通知功能未驗證;check 已由擁有者暫停,但可能被下一次部署的 ping 恢復) |
| 未達成 | 0 | — |

「部分通過」的一項不是做錯了,而是**證據不全**:`healthchecks.io` 儀表板只有擁有者看得到,細節與處理方式見第 5 節 L-03。

## 2. 驗收清單逐項結果

| # | 驗收項 | 結果 | 證據 |
|---|---|---|---|
| 1 | 儲存庫為 Private、公開站台可存取 | 通過 | §3.1 |
| 2 | 空內容可通過守門並部署 | 通過 | §3.2 |
| 3 | `INV-43` 儲存庫 Private,`Pages` 來源是 `Actions` | 通過 | §3.1 |
| 4 | `INV-44` 個資遮蔽先於任何資料寫入 | 通過 | §3.3 |
| 5 | `INV-45` `main` 不得直推、合併前驗證必須通過 | 通過 | §3.4、`reports/evidence/inv45-direct-push-probe.md`;旁路模式見 L-02(已套用 `pull_request`) |
| 6 | `INV-47` 金鑰不出現在日誌、命令列或網址 | 通過 | §3.5 |
| 7 | `INV-49` 部署 job 權限僅限三項,不持有跨儲存庫憑證 | 通過 | §3.6 |
| 8 | `INV-53` 拉取請求驗證不使用機密 | 通過 | §3.7 |
| 9 | §15.3 的 M0 驗證前提全部勾選 | **部分通過** | §3.8、L-03 |
| 10 | 整理一份 M0 完成報告,列出遺留問題 | 通過 | 本文件,遺留問題見第 5 節(共 12 項,非「無」) |

## 3. 證據

### 3.1 儲存庫 Private、`Pages` 來源是 `Actions`、站台可存取(第 1、3 項)

```
gh api repos/chinchiang/DailySOCVitamin-next --jq '{private,visibility,default_branch,archived}'
→ {"archived":false,"default_branch":"main","private":true,"visibility":"private"}

gh api repos/chinchiang/DailySOCVitamin-next/pages --jq '{build_type,public,html_url,https_enforced}'
→ {"build_type":"workflow","html_url":"https://chinchiang.github.io/DailySOCVitamin-next/","https_enforced":true,"public":true}
```

不帶任何憑證存取公開站台:`/` → `200`、`/index.html` → `200`、`/data/latest.json` → `200`。
部署包沒有外洩:`/.nojekyll`、`/SPEC.md`、`/publisher/__init__.py`、`/.github/workflows/deploy-pages.yml`、`/tests/test_publisher.py`、`/collector/pii.py` 皆 `404`(第 06 張合併後的第一次部署時實測)。

這同時完成 §15.3 的前提「帳號方案確實能從私有庫發布公開 Pages」:**私有庫、Pages 來源為 Actions、站台公開可讀,三者同時成立。**

### 3.2 空內容通過守門並部署(第 2 項)

線上站台內容是空的 `latest.json`:`{"schemaVersion":1,"generatedAt":"2026-11-01T12:53:53+08:00","items":[]}`,與倉庫 `main` 的值一致。

| 部署執行 | 事件 | 結果 | 提交 | 連結 |
|---|---|---|---|---|
| `41275764956` | `push`(第 06 張合併) | `success` | `5ce9b70` | https://github.com/chinchiang/DailySOCVitamin-next/actions/runs/41275764956 |
| `41277267189` | `push`(第 07 張合併) | `success` | `ba0349d` | https://github.com/chinchiang/DailySOCVitamin-next/actions/runs/41277267189 |
| `41278307334` | `workflow_dispatch` | `success` | `ba0349d` | https://github.com/chinchiang/DailySOCVitamin-next/actions/runs/41278307334 |

第一次含守門的部署(`41275764956`)的日誌證據:守門與暫存步驟輸出 `已暫存 2 個檔案`;上傳前核對輸出 `部署包內容與守門通過的樹逐檔相同(2 個檔案)`;`deploy`、`verify` 兩個工作皆 `success`;`verify` 輸出 `部署後核對通過:公開站台的 generatedAt 等於剛部署者`(不是逾時警示)。

### 3.3 `INV-44` 個資遮蔽先於任何資料寫入(第 4 項)

```
python3 -m unittest tests.test_pii_masking tests.test_write_gate
→ Ran 36 tests ... OK
```

對應驗收項的測試(節錄):

| 驗收項 | 測試 |
|---|---|
| `AC-P01` 同一原值跨來源得到相同遮罩 | `test_same_value_same_mask_across_sources` |
| `AC-G09` 含個資的輸入無法原樣落地 | `test_pii_cannot_land_verbatim`、`test_victim_name_never_lands_verbatim` |
| `AC-G09` 遮蔽失敗的項目被丟棄並計入報告 | `test_mask_failure_drops_item_and_reports` |
| 專案內寫檔只有一個出口 | `test_collector_has_no_other_write_path`(掃描 `collector/` 的語法樹,偵測器本身另有測試) |

變異測試(寫檔出口、遮蔽、雜湊、正規化、冪等、詞邊界共 10 種破壞)皆被抓到,結果記在第 04 張的拉取請求 `#7`、`#8`。

**限制(承接到 M1)**:`write_gate` 目前**沒有呼叫端**(收集層尚未建立),「先於任何資料寫入」現在由測試保證,不是由執行中的流程保證。見 L-08。

### 3.4 `INV-45` `main` 不得直推、合併前驗證必須通過(第 5 項:通過)

`main` 目前生效的規則(`gh api repos/.../rules/branches/main`):`deletion`、`non_fast_forward`、`pull_request`、`required_status_checks`(`test`,`integration_id: 15368`)。規則集 `main-require-pr-and-ci`(`26299446`)的旁路:`RepositoryRole 5`(管理員),模式 `always`。

| 子項 | 結果 | 證據 |
|---|---|---|
| 合併前驗證必須通過 | **已線上實證** | 探針(第 4 節):`test` 失敗時,合併被擋,回 `405 Repository rule violations found — Required status check "test" is failing`。兩次(階段 B、D) |
| 規則已宣告在 `main` 上 | **已實證** | 上列規則清單;線上定義與倉庫定義檔 `.github/rulesets/main-require-pr-and-ci.json` 逐欄位一致(第 02 張時核對) |
| 直推被拒 | **已實證** | 原始輸出:`reports/evidence/inv45-direct-push-probe.md`。同一個提交推到範圍外的 `scratch/ctrl` **成功**(對照組),推到受保護的 `probe/direct` 被拒:`GH013 ... Changes must be made through a pull request` 與 `Required status check "test" is expected` |
| 刪除被拒 | **已實證** | `git push origin --delete probe/direct` → `Cannot delete this branch` |
| 強制推送被拒 | **已實證** | `git push --force`(本機提交與遠端歷史無共同祖先)與 `+refspec` 兩種寫法,皆回 `Cannot force-push to this branch`;未測 `--force-with-lease` |
| 被拒之後遠端沒被改動 | **已實證** | 每次實驗後 `probe/direct` 都仍是 `ba0349d` |
| 擁有者能否直推 `main` | 取證當時**能**(旁路 `always`);**2026-11-01 19:01:54(臺北)起不能**(旁路已改為 `pull_request`,見 L-02) | 取證當時旁路 `always` 給管理員。原先 `SPEC.md` §10.2 允許這樣(「旁路只留管理員(緊急修復)」),不是缺陷;擁有者決議改為 `pull_request`(決議 N-8)並已套用,探針證實管理員在該模式下直推、刪除、強制推送皆被拒,僅能經拉取請求旁路。**所以直推實驗不能在 `main` 上做**——上述被拒的是「規則與 `main` 逐項相同、但無旁路」的臨時規則集(`probe-direct-push`,規則清單以程式比對與 `main-require-pr-and-ci` 逐項相同,已刪除)。見 L-02 |

直推被拒的取證時間為 2026-11-01 15:05(臺北);探針沒有開拉取請求,所以**沒有留下**已關閉的拉取請求或 `refs/pull/N/head`;`main` 全程仍是 `ba0349d`,探針期間沒有部署執行。

### 3.5 `INV-47` 金鑰不出現在日誌、命令列或網址(第 6 項)

**檢查規則**(`tests/workflow_lint.py`,由 `tests/test_workflow_hygiene.py` 對每個工作流程檔執行,35 項測試):

1. 每個 `uses:` 都以 40 位完整 SHA 固定;
2. 頂層 `permissions: {}`,每個 job 明確宣告 `permissions:`;
3. 不得以 `pull_request_target`、`workflow_run` 觸發;
4. 每個 `actions/checkout` 設 `persist-credentials: false`;
5. 金鑰:只能經 `env:` 綁定、只能綁在步驟層級、`run:` 中只允許 `[ -z/-n "$VAR" ]` 或 `printf ... "$VAR" ... |`(經標準輸入),禁止 `set -x`、`bash -x`、`ACTIONS_*_DEBUG`。

機密樣式掃描(`tools/secret_scan.py`,14 項測試)另在每次拉取請求驗證中執行;回報只印路徑、行號、樣式名稱與前 4 個字元。

**日誌抽查 1**(有設定密鑰時,run `41278307334`,整份日誌 575 行):

| 檢查 | 結果 |
|---|---|
| `heartbeat` 工作中 `HEALTHCHECK_PING_URL:` 顯示為 `***` 的行 | 2(判斷步驟與回報步驟各一) |
| `hc-ping`、`healthchecks.io` 出現次數 | 0、0 |
| `heartbeat` 日誌含 `https://` 的行 | 2,皆為執行器映像檔說明連結 |
| 回報指令列 | `printf 'url = "%s"\n' "$HEALTHCHECK_PING_URL" \| curl -fsS -m 10 --retry 3 -o /dev/null -K -`;`$HEALTHCHECK_PING_URL` 只出現在管線左側,右側 0 次 |

**日誌抽查 2**(機密掃描真的失敗時,探針階段 B 的失敗日誌,run `41282637832`):完整假金鑰出現 0 次、假值中段 `FAKEFAKE` 出現 0 次;掃描器回報行為 `probe-leak.txt:2: github-token (ghp_…共 40 字元)`。

**誠實的邊界**:我沒有、也不該有密鑰的真值,所以「網址不外洩」是用 `***`、關鍵字與 `https://` 搜尋間接證明的。第一次部署時密鑰尚未設定,走的是略過路徑(run `41277267189`),日誌當然沒有網址,**那一次不算證據**。

### 3.6 `INV-49` 部署 job 權限僅限三項(第 7 項)

`.github/workflows/deploy-pages.yml`(取證時的內容):

```
第 17 行  permissions: {}                      ← 頂層預設為空
第 27 行  deploy:   if: github.ref == 'refs/heads/main'
第 30–33 行  deploy 的權限: contents: read / pages: write / id-token: write(恰為三項)
第 71–75 行  verify:  needs: deploy,權限 contents: read
第 100–103 行 heartbeat: needs: deploy,權限 permissions: {}
```

不持有跨儲存庫憑證:儲存庫唯一的密鑰是 `HEALTHCHECK_PING_URL`(`gh api .../actions/secrets` → `["HEALTHCHECK_PING_URL"]`),它是 `healthchecks.io` 的回報網址,不是儲存庫憑證;只有 `heartbeat` 工作使用它(`deploy-pages.yml` 內 `secrets.` 的 2 處引用都在該工作),`deploy` 與 `verify` 完全不使用。該規則由 `tests/test_deploy_workflow.py` 鎖住(41 項測試,含變異測試)。

### 3.7 `INV-53` 拉取請求驗證不使用機密(第 8 項)

`.github/workflows/validate-methodology.yml`:觸發只有 `pull_request` 與 `push` 到 `main`(無 `pull_request_target`、`workflow_run`);頂層 `permissions: {}`;`test` job 權限 `contents: read`;檔內 `secrets.` 引用 0 處。測試只用固定資料(全套 246 項皆不連網)。
探針的拉取請求 `#15` 也證明了:來自分支的拉取請求,驗證工作流程照常執行並給出結論(五次執行,見第 4 節)。

### 3.8 規格書 §15.3 的 M0 驗證前提(第 9 項:部分通過)

| 前提 | 結果 | 證據 |
|---|---|---|
| 帳號方案確實能從私有庫發布公開 `Pages` | 通過 | §3.1:私有庫、`build_type: workflow`、站台公開可讀,並已實際部署三次 |
| `healthchecks.io` 帳號與 check 已建立 | **部分** | 新庫的回報網址有效:run `41278307334` 的回報步驟 `success`(`curl -f` 收到 2xx),日誌輸出 `外部存活回報已送出`。**但我看不到儀表板**:check 的週期 12 小時、寬限 4 小時是擁有者自述,未獨立驗證;「停止回報後外部服務確實通知」(第 07 張最後一項)尚未驗證。**2026-11-01 擁有者自述已在儀表板暫停該 check**:這不增加任何證據,反而使通知驗證暫時無法進行;而且依官方文件,暫停預設會在下一次 ping 時被解除(除非啟用 sticky 選項)。見 L-03 |

## 4. 線上探針:機密掃描與規則集(階段 A 到 E)

目的:驗證第 03 張票的「含假金鑰的檔案進入拉取請求後,`test` 失敗且規則集擋住合併」,以及「以版本標籤引用動作,檢查失敗」。

**為什麼需要臨時規則集**:正式規則集對管理員是 `always` 旁路,拿它實驗測不出「擋住合併」。探針建立一條**無旁路**的臨時規則集 `probe-no-bypass`(`26302992`),只套用在拋棄式基底分支 `probe/base`;`main` 全程不受影響。最壞情況(臨時規則集設錯)也只會合併進拋棄式分支。

**設備**:基底 `probe/base`(= `main` 的 `ba0349d`);拉取請求 `#15`,`probe/head` → `probe/base`;臨時規則集規則照抄正式規則集的 `pull_request` 與 `required_status_checks`(`test`);臨時規則集的旁路清單為空(`[]`),並確認只套用在 `probe/base`、`main` 仍只受正式規則集管。

### 4.1 結果表

| 階段 | 推送的提交 | 提交 | `Validate` 執行 | `test` | 合併狀態 | 實際嘗試合併 |
|---|---|---|---|---|---|---|
| A 對照 | 無害文字檔 | `3ba84d3` | `41282592239` | `success` | `clean` | 未嘗試 |
| B 實驗 | 含假金鑰的檔案 | `bbdb0b2` | `41282637832` | **`failure`** | **`blocked`** | **`405`**:`Repository rule violations found — Required status check "test" is failing.` |
| C 復原 | 移除假金鑰檔 | `bf07ebd` | `41282698039` | `success` | `clean` | 未嘗試 |
| D 實驗 | 以版本標籤引用 `actions/checkout@v7` 的工作流程檔 | `39bbee0` | `41282739067` | **`failure`** | **`blocked`** | **`405`**:同上 |
| E 復原 | 移除該工作流程檔 | `403df19` | `41282783983` | `success` | `clean` | 未嘗試 |

階段 A、C、E 的綠燈證明:被擋的原因是那兩個檔案,不是臨時規則集設錯(因果對照)。合併嘗試用 `squash` 並綁定 head 提交(`sha=` 參數)。兩次被擋後,拉取請求仍是 `open`、`merged: false`,`probe/base` 仍是 `ba0349d`。

### 4.2 日誌摘要

**階段 B**(run `41282637832`):

```
Ran 246 tests ... FAILED (failures=1)
FAIL: test_current_tree_has_no_secrets (test_secret_patterns.RepoIsCleanTest.test_current_tree_has_no_secrets)
AssertionError: Lists differ: [] != ['probe-leak.txt:2: github-token (ghp_…共 40 字元)']
```

- 恰好一個測試失敗,是機密掃描的「目前樹沒有機密」。
- 完整假金鑰在失敗日誌中出現 0 次,假值中段 `FAKEFAKE` 出現 0 次;日誌只含路徑、行號、樣式名稱、前 4 字元與長度(`INV-47` 的線上實證)。
- 假金鑰在階段 B 期間**確實已在遠端的 `probe/head` 上**:證實第 03 張票的「限制」——掃描是合併前把關,不是推送前把關。

**階段 D**(run `41282739067`):

```
FAIL: test_every_real_workflow_passes (test_workflow_hygiene.RealWorkflowsTest.test_every_real_workflow_passes) (workflow='probe-unpinned.yml')
AssertionError: Lists differ: [] != ['動作未以完整 SHA 固定: actions/checkout@v7']
```

探針工作流程只設 `workflow_dispatch`,**從未被執行**(查不到任何執行紀錄)。

### 4.3 清理與殘留

清理順序:先關閉拉取請求(不合併)→ 先刪臨時規則集 → 再刪 `probe/head`、`probe/base`。

| 驗證 | 結果 |
|---|---|
| `git ls-remote --heads origin` | 只剩 `refs/heads/main ba0349d` |
| `gh api .../git/ref/heads/main` | `ba0349dc4efcba31598be3afda3ab388f0408127`,與探針開始前相同 |
| 規則集 | 只剩正式的 `26299446`;套用到 `main` 的規則仍只來自它 |
| 探針期間的部署執行 | 無;最新一筆仍是探針開始前的 `41278307334` |
| 本機 `DailySOCVitamin-next` | 未動(操作在 `/tmp` 的全新複製,事後已刪) |

**已接受的殘留**(擁有者已同意):已關閉的拉取請求 `#15`;`refs/pull/15/head` 仍指向 `403df19`,歷史中含假金鑰的提交 `bbdb0b2`(假值,非有效權杖)。

### 4.4 這個探針證明與不證明的事

- 證明「規則機制」:紅燈會被擋,且是被正確的測試擋下。
- 本探針本身不證明擁有者能否合併紅燈進 `main`:取證當時(旁路 `always`)**可以**。L-02 已另做 `pull_request` 模式的探針(`reports/evidence/l02-pull-request-bypass-probe.md`),結果是管理員仍可經拉取請求旁路合併,但不能直推;該模式已於2026-11-01 19:01:54(臺北)套用到正式規則集。

## 5. 遺留問題

沒有「無」。共 12 項,其中 **L-01、L-02 已於取證後解決**、**L-05 的 (a) 已解決**(其餘兩小項仍待決定),待處理 10 項(含 L-05 剩餘兩小項);依優先序處理即可。

| 編號 | 嚴重度 | 問題 | 建議處理 | 誰 |
|---|---|---|---|---|
| L-01 | 已解決 | `INV-45`「直推被拒」缺原始紀錄 | 2026-11-01 15:05 補做:無旁路臨時規則集 + 直推、刪除、強制推送三項實驗與對照組,原始輸出存於 `reports/evidence/inv45-direct-push-probe.md`;已清理,`main` 仍是 `ba0349d` | 已完成 |
| L-02 | 已解決 | 規則集對管理員是 `always` 旁路:擁有者可直推 `main`,也可合併紅燈拉取請求 | 擁有者決議 **O1** 並已**套用到線上**:2026-11-01 19:01:54(臺北)對 `26299446` 送出一次 `PUT`(整份定義檔,`gh api -X PUT repos/chinchiang/DailySOCVitamin-next/rulesets/26299446 --input .github/rulesets/main-require-pr-and-ci.json`),旁路模式 `always` → `pull_request`。送出前線上與定義檔的差異恰為旁路模式一行;讀回六個可寫欄位與定義檔逐欄位相同,`current_user_can_bypass` 由 `always` 變為 **`pull_requests_only`**,`enforcement` 仍 `active`;`main` 仍是 `df63d3e`、沒有新部署、沒有產生旁路紀錄。**前後 JSON 備份**:`reports/evidence/l02-main-ruleset-before.json`(`always`)、`reports/evidence/l02-main-ruleset-after.json`(`pull_request`);過程記錄 `reports/evidence/l02-main-ruleset-put.md`。探針與演練依據:`reports/evidence/l02-pull-request-bypass-probe.md`、`reports/evidence/runbook-window-drill.md`。**限制**:沒有對 `main` 做真實的直推測試(沒生效的話會寫進 `main`),依據是平台算出的 `current_user_can_bypass` 與臨時規則集上的實測;緊急停用視窗對 `26299446` 本身仍未實測(手冊 §2)。還原:`PUT` `l02-main-ruleset-before.json`(手冊 §5.1 區塊 0),並同步定義檔、規格與測試 | 已完成 |
| L-03 | 中(已緩解,但脆弱) | `healthchecks.io`:新庫沒有每 12 小時的部署,收集器要到 M1;check 已被回報過而開始計時,16 小時內沒有新部署就會通知(假警報)。「停止回報後外部服務確實通知」未驗證 | **擁有者於 2026-11-01 在儀表板暫停了該 check**(擁有者自述;我看不到儀表板,無法由命令列驗證),假警報風險暫時解除。**但暫停很脆弱**:`healthchecks.io` 官方文件(Configuring checks)寫明「預設情況下,對已暫停的 check 送 ping,它會離開暫停狀態、回到 up」,除非在該 check 啟用「忽略 ping、維持暫停」(sticky)選項;我無法確認有沒有啟用。新庫的 `heartbeat` 在每次**部署成功**後都會送 ping(`HEALTHCHECK_PING_URL` 仍存在),而部署會被推送到 `main` 且改動 `docs/**`、`publisher/**` 或 `deploy-pages.yml` 觸發,或手動觸發;只改 `reports/`、`tests/` 的拉取請求不會觸發。所以**下一次這類部署就會讓 check 恢復並重新計時,16 小時後又會響**。處理(擇一或並用,皆需擁有者):(a) 在儀表板確認或啟用 sticky 選項;(b) 刪除新庫的 `HEALTHCHECK_PING_URL`,讓 `heartbeat` 走明確的「略過外部存活回報」路徑(M1 再補回,需擁有者同意);(c) M1 排程上線後取消暫停。「停止回報後外部服務確實通知」仍未驗證,**暫停期間無法驗證**,延到取消暫停後用縮短週期的測試 check 做 | 擁有者(人工) |
| L-04 | 低 | 第 06 張的兩項驗證只在單元測試與命令列層做過:(1) `TLP:AMBER` 檔案擋下部署未在線上驗證;(2) 真正的 `deploy-pages` 失敗行為未製造 | (1) 拉取請求驗證其實已對真實 `docs/` 跑公開守門(`tests/test_public_gate.py` 的 `test_real_repository_passes`),所以含 `TLP:AMBER` 的 `docs/` 檔案在拉取請求階段就會讓 `test` 變紅,另外發布時守門再擋一次;沿用第 4 節的探針、把階段 B 換成 `docs/` 內含標記的檔案即可線上實證;(2) 由 `needs: deploy` 與工作流程測試鎖住。是否值得線上驗證請擁有者決定 | 擁有者決定 |
| L-05 | 低(部分已解決) | 平台層設定三小項:(a) `delete_branch_on_merge` — **已解決**:設定前 `false`(取證時 2026-11-01 15:00 與設定前一刻各讀到一次)→ 設定後 `true`(`gh api -X PATCH repos/chinchiang/DailySOCVitamin-next -F delete_branch_on_merge=true`,另以獨立的一次查詢讀回確認);三種合併方式、規則集與 `Pages` 設定未被動到。(b) `sha_pinning_required: false` — 仍待決定。(c) Dependabot 安全性警示停用 — 仍待決定 | (a) 之後合併的拉取請求,來源分支由 GitHub 自動刪除;本機分支不會被刪,仍需 `git fetch --prune` 與 `git branch -D`。**清理分支改用 `refs/pull/N/head` 做 `git merge-tree` 驗證**(`origin/<分支>` 合併後即消失),已用 `#16` 實際演練:抓取 `refs/pull/16/head` 得 `c0ed520`、等於 API 的 `head.sha`,結果樹等於 `origin/main`。(b)(c) 皆為儲存庫設定,需擁有者同意;`sha_pinning_required` 與檢查器重複把關,可開 | (a) 已完成;(b)(c) 擁有者 |
| L-06 | 資訊 | `generatedAt` 部署後核對只有在值**改變**時才有意義;目前的 `latest.json` 是固定值 | M1 收集器每輪更新 `generatedAt` 後自然成立 | M1 |
| L-07 | 資訊 | 部署 job 現在會在持有 `pages: write`、`id-token: write` 的環境執行儲存庫內的 Python(守門與發布器) | 緩解:只允許 `main` 的定義、`main` 受規則集保護、該 job 沒有機密。屬設計取捨 | 知悉 |
| L-08 | 中 | `write_gate` 與 `publisher` 尚無呼叫端:「遮蔽先於寫入」現由測試保證,非執行中的流程 | M1 的 `latest.json` 寫出必須走 `write_public_json`,並加整合驗收(`AC-P11`) | M1 |
| L-09 | 資訊 | 決議 `N-7` 的代價:遮蔽後無法比對監控名單,部分相符與重新比對只限同輪記憶體內;封存的暗網項目沿用已寫入的判定欄位;短雜湊 24 位元可被字典反查 | 已寫入 `SPEC.md` §10.3;M1 實作時須遵守 | M1 |
| L-10 | 資訊 | 探針殘留:已關閉的拉取請求 `#15`、`refs/pull/15/head` 的假金鑰提交 | 已由擁有者接受 | 無 |
| L-11 | 低 | 舊庫周邊:今天 19:23(臺北)的晚間排程尚未發生(取證時 15:00);舊庫 `Main ruleset drift check` 已轉成功但只觀察到一天 | 明天回頭看一次舊庫的排程與漂移檢查 | 我(下次) |
| L-12 | 低 | 舊庫票的狀態與勾選未隨新庫進度更新:第 01、07 張仍標 `ready-for-human`,所有驗收框都是未勾選 | 以本報告為準;如需要,另開小拉取請求同步票的狀態 | 擁有者決定 |

## 6. 進入 M1 的建議

1. ~~先處理 L-01~~ 已完成(見 §3.4)。驗收清單目前 9 項通過、1 項部分通過。
2. ~~決定 L-02~~ 已完成並套用到線上(見 L-02)。**L-03**:擁有者已暫停 check(自述),但暫停預設會被下一次部署的 ping 解除,需要確認 sticky 選項或移除密鑰(見 L-03);第 9 項要轉為通過,還需要儀表板上的證據與通知驗證。
3. ~~L-05 的 `delete_branch_on_merge` 建議順手開啟~~ 已完成:之後合併的分支由 GitHub 自動刪除,清理改用 `refs/pull/N/head` 驗證(見 L-05)。L-05 剩下 `sha_pinning_required` 與 Dependabot 安全性警示兩小項。
4. M1 開工第一件事:把 `write_public_json` 與 `publisher` 接到真的收集流程(L-06、L-08),並依 `N-7` 實作遮蔽時機(L-09)。

## 附錄:重現指令

```bash
R=chinchiang/DailySOCVitamin-next; API=repos/$R
gh api $API --jq '{private,visibility}'                                   # §3.1
gh api $API/pages --jq '{build_type,public,html_url}'                     # §3.1
curl -s -o /dev/null -w '%{http_code}\n' https://chinchiang.github.io/DailySOCVitamin-next/data/latest.json
gh run list -R $R --workflow deploy-pages.yml --limit 6                   # §3.2
python3 -m unittest tests.test_pii_masking tests.test_write_gate          # §3.3
gh api $API/rules/branches/main --jq '[.[].type]'                         # §3.4
gh api $API/rulesets/26299446 --jq '.bypass_actors'                       # §3.4
gh run view 41278307334 -R $R --log | grep -c 'HEALTHCHECK_PING_URL: \*\*\*'   # §3.5
gh api $API/actions/secrets --jq '[.secrets[].name]'                      # §3.6
grep -n -E '^permissions:|^    permissions:|^      (contents|pages|id-token):' .github/workflows/deploy-pages.yml
python3 -m unittest discover -s tests                                     # 全套 246 項
python3 tools/secret_scan.py && python3 collector/public_gate.py
gh api $API/pulls/15 --jq '{state,merged,base:.base.ref}'                 # §4
cat reports/evidence/inv45-direct-push-probe.md                           # §3.4 直推、刪除、強制推送的原始輸出
gh api $API/actions/permissions --jq '.sha_pinning_required'              # L-05 (b)
gh api $API --jq '.delete_branch_on_merge'                                # L-05 (a) → true
git fetch origin refs/pull/16/head:refs/tmp/pr16 && git merge-tree --write-tree origin/main refs/tmp/pr16   # 合併後分支已刪,仍可驗證
gh api $API/rulesets/26299446 --jq '.current_user_can_bypass'             # L-02 → pull_requests_only
```

測試項數(取證時,`python3 -m unittest discover -s tests -p <檔名>`):`test_deploy_workflow` 41、`test_publisher` 41、`test_public_gate` 36、`test_pii_masking` 與 `test_write_gate` 合計 36、`test_workflow_hygiene` 35、`test_secret_patterns` 14、`test_pr_validation_workflow` 14、`test_ruleset_definition` 11、`test_dependabot_config` 10、`test_heartbeat_behavior` 8;合計 **246**,全部 `OK`。
