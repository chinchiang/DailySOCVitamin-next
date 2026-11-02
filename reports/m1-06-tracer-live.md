# M1 第 06 張(追蹤彈)上線證據

| 項目 | 內容 |
|---|---|
| 對應票 | 舊庫 `.scratch/rebuild-m1/issues/06-tracer-kev-live.md` |
| 規格依據 | `SPEC.md` 0.7.2:§4.2 `cisa_kev`、§5.2、§5.3、§6.5 #1 #4、§7.4 |
| 取證時間 | 2026-11-02 05:45(臺北時間,UTC+8)／2026-11-01T21:45Z |
| 實作拉取請求 | `#30`(合併提交 `3765265481fd5bf735e73738129b9a05fd479e3a`,合併於 2026-11-01T21:43:17Z) |
| 儲存庫 | `chinchiang/DailySOCVitamin-next`(私有) |
| 公開站台 | `https://chinchiang.github.io/DailySOCVitamin-next/` |

本報告放在 `reports/`,**不在** `docs/`,所以不會進入部署包,合併本報告的拉取請求也**不會觸發部署**
(部署只在改動 `docs/**`、`publisher/**` 或 `deploy-pages.yml` 時觸發)。
會隨時間變動的狀態(執行紀錄、機密、線上內容)請用第 6 節的指令重查,不要只信本文。

## 1. 結論

追蹤彈已上線:真實的 `cisa_kev` 資料經收集、規則表判定、唯一寫檔出口、守門與發布流程,線上站台的
`latest.json` 與倉庫內**逐位元組一致**,部署的四個階段全部成功。存活回報(外部 `healthchecks.io`)
**目前是暫時略過**(見第 4 節),這是刻意的狀態,不是故障。

票的 6 項驗收:

| # | 驗收項 | 結果 | 證據 |
|---|---|---|---|
| 1 | 官方來源失敗時改用鏡像,兩者都失敗才記 `error`,有固定資料測試 | 通過 | `#30`:`tests/test_cisa_kev.py`(13 種官方失敗各自精確比對備註原因;兩者都失敗記 `error`) |
| 2 | `Known` 走 `R-KEV-RANSOM`,其餘走 `R-KEV`;`Unknown` 不被當成「未被勒索使用」(`AC-R01`、`AC-R02`) | 通過 | `#30`:固定資料測試與真實目錄片段;頁面對非 `Known` 一律寫「未知」 |
| 3 | `latest.json` 經唯一寫檔出口寫出,頂層有 `schemaVersion`、`generatedAt`、`rulesVersion`(`AC-C04`) | 通過 | `#30`:`tests/test_tracer.py`;線上內容見第 3 節 |
| 4 | 線上站台的 `latest.json` 與倉庫內的值一致,部署與部署後核對皆成功 | **通過** | 第 2、3 節 |
| 5 | 頁面顯示的所有資料字串都已跳脫 | 通過(以 Node 測試座驗證;我沒有用真實瀏覽器驗證,但**擁有者於 2026-11-02 自述已目視確認線上頁面正常顯示**,見第 5 節) | `#30`:`tests/frontend/app.test.js` |
| 6 | 票內明列尚未實作的欄位,不假裝完整 | 通過 | `collector/cisa_kev.py` 的 `PENDING_FIELDS`(測試從規格 §5.2 直接解析並要求完全相等) |

## 2. 部署執行(第 4 項的一部分)

執行編號 **`41353451511`**,工作流程 `Deploy site to GitHub Pages`,事件 `push`,觸發提交 `3765265`,
總結 `success`。完整 API 回應存在 `reports/evidence/m1-06-deploy-run-41353451511.json`。

| 階段 | 對應工作與步驟 | 結果 | 時間(UTC) |
|---|---|---|---|
| 守門 | `deploy`:Public gate and stage publish tree(日誌:`已暫存 3 個檔案到暫存目錄`) | 成功 | 21:43:23–21:43:40(整個 `deploy` 工作) |
| 核對 | `deploy`:Verify staged artifact equals the gated tree | 成功 | 同上 |
| 部署 | `deploy`:Deploy to GitHub Pages | 成功 | 同上 |
| 部署後核對 | `verify`:Verify live site generatedAt(`publisher await-live`) | 成功 | 21:43:42–21:43:47 |
| 存活回報 | `heartbeat`:Send external heartbeat | **略過**(工作本身成功) | 21:43:42–21:43:46 |

合併於 21:43:17Z,執行於 21:43:19Z 建立,約 28 秒完成。部署後核對只比對 `generatedAt`;
逐位元組比對由第 3 節補上。

## 3. 線上與倉庫內檔案的雜湊比對(第 4 項的另一部分)

倉庫版本取自合併提交(`git show 3765265:docs/<檔名>`),線上版本以快取破壞參數與 `Cache-Control: no-cache`
取得。完整雜湊存在 `reports/evidence/m1-06-live-vs-repo-hashes.md`。

| 檔案 | 狀態碼 | 位元組 | SHA-256(前 16 碼) | 結果 |
|---|---|---|---|---|
| `data/latest.json` | 200 | 96,592 | `8a48ec3adb9bc25c` | 逐位元組一致 |
| `app.js` | 200 | 5,668 | `856dc248ee178f7a` | 逐位元組一致 |
| `index.html` | 200 | 1,926 | `5230029ba1de3870` | 逐位元組一致 |

線上 `latest.json` 的內容:`generatedAt` 為 `2026-11-02T05:31:19+08:00`、`rulesVersion` 為 `2026-11-02`、
`kevCatalogTotal` 為 1766、72 筆項目(`prioCounts`:P0 0、P1 72、P2 0、P3 0)、健康列 `cisa_kev` 為 `ok`。
這 60 天內目錄沒有 `Known` 的項目,所以線上沒有 P0;`R-KEV-RANSOM` 路徑由固定資料測試覆蓋,
尚未在線上資料上出現過。

站台只有這三個檔案:`/reports/m0-acceptance.md`、`/SPEC.md`、`/.nojekyll`、`/collector/dates.py` 都回 404;
首頁保有 `noindex`。

## 4. 存活回報目前暫時略過

- 擁有者在合併 `#30` 前刪除了儲存庫機密 `HEALTHCHECK_PING_URL`(M0 報告 L-03 的處理選項「刪除密鑰」)。
  取證當下 `gh api repos/chinchiang/DailySOCVitamin-next/actions/secrets` 回傳 `{"total_count": 0, "names": []}`。
- 因此 `heartbeat` 的「Check whether the heartbeat URL is configured」判定為未設定,「Send external heartbeat」
  被略過,只輸出略過的備註與警告;**`healthchecks.io` 沒有收到 ping,所以暫停中的 check 沒有被這次部署解除**。
- **這是暫時狀態,不是 M0 報告第 9 項的轉為通過**:M0 報告第 9 項與 L-03 描述的是「機密存在、部署後會送 ping」
  的設計;目前部署後**不會**送 ping,外部看門狗等於暫時沒有訊號。「停止回報後外部服務確實通知」仍未驗證。
- **待辦(M1 第 23 張)**:重新設定 `HEALTHCHECK_PING_URL`(需擁有者執行)、取消暫停 check、
  確認部署後確實送出 ping。在此之前,每一次部署都會是「略過」。

## 5. 未驗證與限制

- **我沒有用真實瀏覽器繪製頁面。** 這裡驗證的是檔案內容與伺服器回應;頁面繪製與跳脫由 `docs/app.js` 的 Node 測試涵蓋
  (惡意字串逐欄位放進去仍安全)。
- **擁有者目視結果(自述)**:擁有者於 2026-11-02 在瀏覽器開啟 `https://chinchiang.github.io/DailySOCVitamin-next/`,
  回報「頁面正常顯示」。這是擁有者的口頭回報:**沒有附截圖,也沒有記錄瀏覽器種類與版本、裝置、開啟時間**,
  我無法獨立驗證,所以它補上的是「真實瀏覽器下頁面確實能載入並顯示」這一點,不是繪製細節
  (版面、行動版、列印、無障礙屬第 27 張的範圍,尚未驗證)。
- **資料是手動產生的快照**(`generatedAt` 2026-11-02 05:31 臺北):在第 23、24 張的排程上線前不會自動更新,
  頁面會如實顯示資料時間。
- 目前站台只有 `cisa_kev` 一個來源、一條規則表(3 列);`PENDING_FIELDS` 列出的欄位與 `kpis`、`trend`、
  `newCounts`、`runsSummary` 等頂層欄位尚未產生。
- 部署後核對只比對 `generatedAt`;逐位元組比對是本報告人工補做的,日後可考慮納入 `publisher await-live`。

## 6. 重查指令

```sh
R=repos/chinchiang/DailySOCVitamin-next
gh api $R/pulls/30 --jq '{merged,merged_at,merge_commit_sha}'
git fetch origin && git merge-base --is-ancestor 3765265481fd5bf735e73738129b9a05fd479e3a origin/main && echo 在-main-上
gh api $R/actions/runs/41353451511 --jq '{status,conclusion,head_sha,event}'
gh api $R/actions/runs/41353451511/jobs --jq '.jobs[]|{name,conclusion,steps:[.steps[]|"\(.name): \(.conclusion)"]}'
for f in data/latest.json app.js index.html; do
  curl -s -H 'Cache-Control: no-cache' "https://chinchiang.github.io/DailySOCVitamin-next/$f?cb=$(date +%s)" | sha256sum
  git show 3765265:docs/$f | sha256sum
done
gh api $R/actions/secrets --jq '{total_count, names: [.secrets[].name]}'
```

注意:線上內容會隨後續部署改變;要驗證本報告的結論,請與合併提交 `3765265` 的內容比對,而不是與最新的 `main`。
