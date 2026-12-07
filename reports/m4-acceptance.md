# M4 驗收進度（截至 2026-12-07 臺北 08:48 資料輪）

## 來源觀察

本次使用資料提交 `446c2e4` 及其前序收集提交。第 16 張的指定窗口如下。

| 提交 | 臺北時間 | TWCERT 新聞 | DataBreaches |
|---|---|---|---|
| 3d920e4 | 12-03 19:35 | error，時間預算耗盡 | ok，5 筆 |
| 5c50b6a | 12-04 09:15 | ok，備援 1 筆 | ok，5 筆 |
| 1631e8e | 12-04 19:29 | ok，備援 1 筆 | ok，5 筆 |
| 7dc320b | 12-05 08:45 | ok，備援 1 筆 | ok，3 筆 |

延長到 12-07 08:48 共八輪，兩來源各有一輪 error。DataBreaches 的失敗在 12-06 19:29。備援讓 TWCERT 新聞在指定窗口內恢復出刊。

第 04 張自 11-29 19:28 起有 16 輪。MSRC 全部 ok，其中 7 輪有保留項目，最後一輪 4 筆；Fortinet 全部 ok 且 0 筆。仍待 Fortinet 實際項目與大量發布時的線上彙總卡。

第 09 張自 12-01 19:35 起取得 12 輪，六個鏡像查詢全部 ok。下表的備註包含內容過濾等正常行為。票定的一週窗口到 12-08，尚待補齊。

| 來源 | ok 但 0 筆 | 含 degraded 備註 |
|---|---:|---:|
| cert_enisa | 0 | 12 |
| research_dragos | 8 | 7 |
| research_nozomi | 0 | 0 |
| research_team82 | 12 | 0 |
| research_sansics | 0 | 12 |
| ot_darkreading | 0 | 0 |

從相同提交重現：

```sh
python3 -B tools/health_history.py --fingerprints twcert_news news_databreaches --since 2026-12-03T19:00+08:00
python3 -B tools/health_history.py psirt_msrc psirt_fortinet --since 2026-11-29
python3 -B tools/health_history.py cert_enisa research_dragos research_nozomi research_team82 research_sansics ot_darkreading --since 2026-12-01T19:00+08:00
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

第 14 張先從對應部署版本的 checkout 執行 `python3 -B -m tools.audit_pages`。工具從 pages 部署樹取得檔案清單，逐路徑下載與比對 SHA-256。沿用公開守門對 confirmations 私有欄位與 state 子物件的比對，另掃來源帳人工依據、原始碼識別字與既有機密樣式。輸出只記錄路徑、雜湊、命中類別。替換回應的回歸測試可偵測標記及版本不符。本機 32 個檔案查核通過；此環境至 chinchiang.github.io 的 CONNECT 回應 403，待線上查核。

第 10 張的樣本探測 run 47762576922 在 Fetch 成功後因 out/ 為空而無法上傳。待取得兩個來源的真實樣本。第 15 張須自最後來源上線起累計連續 7 天 14 輪，逐輪對照關鍵來源健康與告警開關，再彙整 AC、Actions 用量與 M5 前置條件。
