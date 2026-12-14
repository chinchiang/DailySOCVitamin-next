# M4-27 至 M4-29 回歸紀錄（2026-12-14）

基準為 `8eff088`，使用 Python 3.12.14、Node.js 22.24.0。以下為工作區驗證，未觸發正式收集或部署。

## 驗收範圍

| 項目 | 修正前證據 | 修正後證據 |
|---|---|---|
| M4-27 | 修正前 `5d27d38` 有 5 筆差異，`83097f6` 為 0 | [工單列出的四輪](../tickets/rebuild-m4/issues/27-corroboration-from-archive.md)對當輪和前版封存均為 0 筆差異。交叉比對與管線 208 項通過 |
| M4-28 | 同一瞬間改用 UTC 會重繪，無時區時間取代正常資料。兩項新增測試均失敗 | 同輪不換資料，舊輪與無效日期被拒，後續有效更新成功。單獨修正後分頁測試 214 項通過 |
| M4-29 | 有時間與空陣列但缺其他欄位仍載入，且缺少輪詢警示。兩項新增測試均失敗 | 首次失敗可重試，已載入時保留畫面，同輪可解除警示，合法零筆可顯示。最終前端 280 項通過 |
| Actions 用量查詢 | 首筆失敗時，原測試偶發超過上限。新增測試在 399 筆模擬執行中觀察到 337 次查詢 | 保留 16 個並行工作、按順序取回；每次取回成功才補一筆。53 項通過。重複 100 次首筆失敗模擬，每次只查 16 筆 |

## 畫面與部署包

以無頭 Chromium 分別設定寬 1280 和 390 像素，瀏覽器載入本機 docs。攔截資料請求，手動觸發頁面註冊的輪詢回呼。兩種寬度均通過下列流程。

1. 首次僅回傳空 items，確認出現載入失敗提示。按重試後於 P0／P1 分頁載入 `8eff088` 的 12 月 14 日 08:57 資料，將焦點放在第一張卡片的 Admiralty 摘要。
2. 依序回傳 `6192cd0` 的 12 月 13 日 19:31 資料、僅含空 items 的物件、時間較新但 health 為 null 的物件。每次確認警示可見，畫面仍是 08:57，卡片與焦點保留。
3. 每次異常後送回有效同輪資料，確認警示解除。再次送入過舊資料並切換英文，確認警示切換為英文。最後送入模擬的 09:00 輪次，確認警示消失、顯示時間更新，分頁維持不變，無瀏覽器程式錯誤。

公開守門通過，暫存與驗證的發布包共 32 檔，逐檔相符。app.js SHA-256 為 `65c60dce624130a121f46d76d8c60edd16198f0983f23d7964a3e6e64bf393d3`。

## 變異驗證

在隔離副本逐一改動前端時間比較、日期正規化、版本、健康列、數值與必要鍵、警示文字。四個新增測試抓到 11 個變異中的全部 11 個。另在記憶體中測試 Actions 查詢多送一筆、停止補入、顛倒取回順序，3 個均被測試抓到。

## 重跑指令

在專案根目錄使用上述執行環境。Python 全套已包含前端測試入口，兩套數字不可直接相加。

```sh
set -eu
PYTHONPATH=tests python3 -B -m unittest test_darkweb_cross test_pipeline
PYTHONPATH=tests python3 -B -m unittest test_actions_usage
node --check docs/app.js
node --test --test-name-pattern='M4-2[89]' tests/frontend/tabs.test.js
node --test tests/frontend/*.test.js
python3 -B -m unittest discover -s tests -v
python3 -B -m collector.public_gate
out=$(mktemp -d)
python3 -B -m publisher stage --docs docs --out "$out/site" --manifest "$out/manifest.json" --require-latest-json
python3 -B -m publisher verify --dir "$out/site" --manifest "$out/manifest.json"
```

## 最終結果

首次全庫執行共 2,732 項，唯一失敗為 `test_a_failure_while_asking_for_jobs_stops_the_remaining_requests`，首筆失敗仍送出 399 筆。修正查詢排程並新增上限測試後，原測試與新增測試都通過。全庫重新執行結束碼 0，無跳過、失敗或錯誤。

```text
Ran 2733 tests in 386.594s

OK
```

最終 Node 測試獨立執行結束碼 0。

```text
# tests 280
# pass 280
# fail 0
# cancelled 0
# skipped 0
# todo 0
```
