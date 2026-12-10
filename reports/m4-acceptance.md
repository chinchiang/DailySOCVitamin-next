# M4 驗收進度（截至 2026-12-10 臺北 08:54 資料輪）

## 來源觀察

本次使用資料提交 `2a8710d`(2026-12-10 08:54)及其前序收集提交。`health_history.py` 讀目前分支的歷史,要在 `origin/main` 的 worktree 執行。第 16 張的指定窗口如下(資料 PR 依序為 #210、#224、#232、#233)。

| 提交 | 臺北時間 | TWCERT 新聞 | DataBreaches |
|---|---|---|---|
| 3d920e4 | 12-03 19:35 | error，時間預算耗盡 | ok，5 筆 |
| 5c50b6a | 12-04 09:15 | ok，備援 1 筆 | ok，5 筆 |
| 1631e8e | 12-04 19:29 | ok，備援 1 筆 | ok，5 筆 |
| 7dc320b | 12-05 08:45 | ok，備援 1 筆 | ok，3 筆 |

延長到 12-10 08:54 共 14 輪，兩來源各有一輪 error：TWCERT 新聞在 12-03 19:35(鏡像上線前)，DataBreaches 在 12-06 19:29(兩個網址都回 HTML)。備援讓 TWCERT 新聞在指定窗口內恢復出刊。

遺留：TWCERT 新聞自 12-09 08:46 起連續三輪 `ok` 但 0 筆，原始筆數也是 0——原站回 HTML、改用的 Google News 鏡像查詢沒有結果。健康表仍是綠燈，要等 `stale` 門檻天數過後才會標出；是否在「備援回 0 筆原始資料」時直接記降級，另開票決定。

第 04 張自 11-29 19:28 起有 22 輪，兩個來源全部 ok。MSRC 有 13 輪有保留項目；12-09 08:46 起(12-08 Patch Tuesday 之後)連續三輪各 16 筆，視窗內 1,330 筆通告個別列出 15 筆、其餘進彙總卡。Fortinet 前 21 輪都是 0 筆，12-10 08:54 第一次有項目：視窗內 16 筆通告，個別列出 15 筆、其餘進彙總卡。兩個來源的實際卡與大量發布時的彙總卡都已在線上出現。

第 09 張票定的一週窗口(12-01 19:35～12-08 19:28)共 15 輪，六個鏡像查詢的失敗輪數都是 0，全部 ok。下表的備註包含內容過濾等正常行為。延長到 12-10 08:54 共 18 輪，仍無失敗；Dragos 的 0 筆輪數變為 13、degraded 備註 13，Team82 仍是每輪 0 筆。

| 來源 | ok 但 0 筆 | 含 degraded 備註 |
|---|---:|---:|
| cert_enisa | 0 | 15 |
| research_dragos | 11 | 10 |
| research_nozomi | 0 | 0 |
| research_team82 | 15 | 0 |
| research_sansics | 0 | 15 |
| ot_darkreading | 0 | 0 |

從相同提交重現：

```sh
python3 -B tools/health_history.py --fingerprints twcert_news news_databreaches --since 2026-12-03T19:00+08:00
python3 -B tools/health_history.py psirt_msrc psirt_fortinet --since 2026-11-29
python3 -B tools/health_history.py cert_enisa research_dragos research_nozomi research_team82 research_sansics ot_darkreading --since 2026-12-01T19:00+08:00 --until 2026-12-08T23:59+08:00
```

## 回放（第 13 張）

舊庫 `973abd2146931e326024dff6c38afed8f36fd235` 的 12-07 窗口有產業群組命中。使用新版分類修正 `b55fc49` 重判 8,807 筆，5 個 KPI 逐鍵相同。原值與回放值均為 ransomLeak 2、unverified 3、big5 0、semi 1、ems 1。判定欄位有 332 筆差異，完整輸出的 SHA-256 為 `b40346850e884cb235b890a86892347fba157e34e0bfc8a9cdf84c2bc0bd632d`。

```sh
set -eu
out=$(mktemp -d)
git -C ../DailySOCVitamin archive 973abd2146931e326024dff6c38afed8f36fd235 docs/data/archive docs/data/latest.json > "$out/input.tar"
tar -xf "$out/input.tar" -C "$out"
python3 -B tools/legacy_replay.py --archive "$out/docs/data/archive" --legacy-latest "$out/docs/data/latest.json" > "$out/replay.txt"
sha256sum "$out/replay.txt"
```

舊庫固定基準 `30874a0` 的 5,694 筆也已另行回放，與 M2 存證逐位元組相同。待第 10 張兩個來源上線後，再跑兩次固定基準並完成第 13 張最終驗收。

## 公開面與排程

第 14 張(公開面驗收,§13.11 第 5 點)以 `tools/audit_pages.py` 執行。工具的用法、查什麼、結束碼與限制寫在檔頭;重跑方式:

```sh
run=$(gh run list -w deploy-pages.yml -L 1 --json databaseId -q '.[0].databaseId')
gh run download "$run" -n github-pages -D "$dir"            # 需要私有庫讀取權限;artifact 保留 1 天
python3 -B -m tools.audit_pages --artifact "$dir/artifact.tar"
```

**檔案清單以部署 artifact 為準**:Pages 由 Actions 部署、每次整站替換,站台提供的檔案就是最近一次部署的 artifact `github-pages`。下載 artifact 要私有庫的讀取權限,所以這一步放在工具外,工具本身只讀公開站台(票寫「不需要任何權限」,這是放寬的理由)。另以公開爬取交叉核對:`index.html`、`app.js` 引用的路徑與封存索引列出的月份,都要在 artifact 裡。

**2026-12-10 的結果**:對照部署執行 48467625727(`headSha` `47dc9f1`,#247 合併後的部署;這之後的 #248～#251 沒有動 `docs/**`、沒有重新部署),結束碼 0。

- 站台提供 32 個檔案,全部抓下,逐檔與 artifact 位元組相同:`index.html`、`app.js`、`style.css`、`data/latest.json`、`data/history.json`、`data/run-status.json`、`data/archive/index.json` 與 2026-09～12 四個月的封存,以及 `assets/` 的 21 張吉祥物圖。
- 公開爬取推出的 9 個路徑都在 artifact 裡(工具輸出「爬取 9」)。
- 14 個已知私有路徑(`state/` 五個檔、`confirmations/confirmed_incidents.json`、`collector/pipeline.py`、`tests/test_pipeline.py`、`tools/audit_pages.py`、`.git/config`、`.github/workflows/collect.yml`、`SPEC.md`、`AGENTS.md`、`docs/index.html`)全部回 404。
- 私有特徵命中 0。各類特徵的出處與筆數(工具輸出的「特徵」列;不印字串本身):

| 類別 | 出處 | 筆數 | 怎麼比對 |
|---|---|---:|---|
| 原始碼識別字 | `collector/*.py`(含底線、10 字以上的函式與類別名稱,自動收集) | 264 | 子字串 |
| 原始碼識別字(舊系統) | 舊庫 `collector/collect.py` 的 `classify_priority`(SPEC §13.11 舉例;新庫沒有,另列) | 1 | 子字串 |
| 來源帳欄位名 | `collector/source_ledger.py` 讀寫的 7 個鍵 | 7 | 子字串 |
| 來源帳人工依據 | `state/source-ledger-manual.json` 的 `manual_basis`(8 字以上) | 0 | 子字串 |
| 確認清單 | `confirmations/confirmed_incidents.json`(非白名單欄位,如 `note`、`retracted_reason`) | 0 筆確認 | 公開守門 G4 |
| 私有目錄子物件 | `state/`、`confirmations/` 的 JSON 檔 | 6 個檔 | 公開守門 G4(正規化 JSON 雜湊) |
| 機密樣式 | `tools/secret_scan.py` | 9 種 | 逐行;金鑰的環境變數名稱不算。**M4 的四把來源金鑰沒有專屬格式可認、工具也讀不到金鑰值,這四把的外洩查不出來**;防線在收集端(金鑰只放請求標頭、錯誤訊息遮蔽、curl 備援不繼承) |

- 公開守門 G1～G6 跑在**下載的內容**上,0 項發現。
- **來源帳的裸數字不搜**:公開資料裡到處都是數字,搜了沒有意義。SPEC §13.11 第 5 點寫明來源帳由整輪測試保證(`tests/test_pipeline.py` 的 `RoundTest`:帳與人工檔都有內容時,`docs/` 找不到帳的欄位名、附註字樣與 `manual_basis` 原文,且累積幾輪前後卡的等級與理由相同);這裡另查欄位名、人工依據與 G4 的子物件比對。
- 確認清單與人工依據目前都是 0 筆,實際沒有字串可比;`tests/test_audit_pages.py` 以固定資料證明有內容時抓得到(`test_a_confirmation_note_in_live_content_fails_the_gate_without_being_printed`、`test_manual_basis_is_found_but_not_printed`)。

第 10 張的樣本探測 run 47762576922 在 Fetch 成功後因 out/ 為空而無法上傳。待取得兩個來源的真實樣本。第 15 張須自最後來源上線起累計連續 7 天 14 輪，逐輪對照關鍵來源健康與告警開關，再彙整 AC、Actions 用量與 M5 前置條件。
