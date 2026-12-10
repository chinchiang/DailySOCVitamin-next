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

第 14 張先從對應部署版本的 checkout 執行 `python3 -B -m tools.audit_pages`。工具從本機部署樹取得檔案清單，逐路徑下載與比對 SHA-256。沿用公開守門對 confirmations 私有欄位與 state 子物件的比對，另掃來源帳人工依據、原始碼識別字與既有機密樣式。輸出只記錄路徑、雜湊、命中類別；限制(站台多出的檔案查不到等)寫在工具檔頭。

2026-12-10 在部署版本 `2a8710d`(部署工作流程該次執行的 `headSha`)的 `origin/main` worktree 執行，32 個檔案全部抓下，逐檔位元組相同，異常 0，結束碼 0。先前另一個環境連 chinchiang.github.io 時 CONNECT 回 403，沒有抓到檔案；這次是第一次真正抓到站台。

這還不算第 14 張驗收完成，三項都還沒勾：檔案清單取自本機樹，站台多出來的檔案查不到；來源帳數值沒掃；特徵字串清單的出處只寫在工具檔頭。

第 10 張的樣本探測 run 47762576922 在 Fetch 成功後因 out/ 為空而無法上傳。待取得兩個來源的真實樣本。第 15 張須自最後來源上線起累計連續 7 天 14 輪，逐輪對照關鍵來源健康與告警開關，再彙整 AC、Actions 用量與 M5 前置條件。
