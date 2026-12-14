# M4-31 臺灣相關性判定理由回歸紀錄

2026-12-14，以新庫 `8eff088` 為比較基準，工作區保留 M4-27 至 M4-30 的修改。Python 3.12.14、Node.js 22.24.0。未觸發正式收集、部署，也沒有改寫已發布的 JSON。

## 實際修正

[判定程式](../collector/assessment.py) 原本把 §6.7 第 4 列（內容命中）及第 6 列（標籤）都寫成「內文含臺灣關鍵字」。現在由同一份監控名單比對標題、摘要與受影響產品，可列出多欄；跨欄才命中時說明為合併文字。單靠標籤時不推論國別、文字或受害事實。規則順序、優先序、等級及 KPI 算法維持原樣。

[卡片](../docs/app.js) 在主清單與封存顯示當前語言的等級和理由，文字均跳脫。沒有有效等級或理由時不顯示該行。舊版共用說明本身無法證明屬於哪一列，卡片會標示「舊資料未區分文字關鍵字與標籤」。正式資料仍待正常收集及封存重判更新。

## 回放證據

| 輸入 | 相對修正前的改變 | KPI 差異 |
|---|---|---|
| 固定輸入 | 1 筆，`tw-ransom` 標明標題、摘要命中 | 固定模式不算 KPI |
| 新庫 2,359 筆封存 | 1 筆，`6b59ff83ba648a66` 改為依據標籤 | 0 |
| 舊庫 `30874a0`，5,694 筆 | 3 筆 RansomLook 的中英說明改變，原始差異合計維持 264 筆 | 0 |
| 舊庫 `973abd2`，8,807 筆 | 相同輸入重判僅 2 筆中英說明改變，原始差異合計維持 332 筆 | 0 |

原始差異合計指舊系統落地資料與新版重判的差異，包含 M4-31 之前就存在的差異。兩個舊庫窗口各自比對修正前後，只有 `assessment.twNoteZh`、`assessment.twNoteEn` 改變。

| 封存 id | 臺灣相關性 | 實際證據 |
|---|---|---|
| `095e028ed70cbc80` | 中 | 摘要命中 |
| `7c0e1eec07bc01a3` | 中 | 摘要命中 |
| `8b31bf3d64e11482` | 中 | 只剩 taiwan 標籤 |
| `1a5ec85263129686` | 中 | 摘要命中 |
| `77d563ce7bb39992` | 中 | 只剩 taiwan 標籤 |

前三筆為 10 月窗口，後兩筆為 12 月窗口。核對時讀取原始封存，在報告中只列 id 與判定依據。12 月窗口五項 KPI 分別為 ransomLeak 2、unverified 3、big5 0、semi 1、ems 1。

初版把所有舊說明改成逐欄文字，導致 10 月窗口有 4 張 OTX 卡片多出措辭差異，符合 §13.11(a) 的筆數由 258 降為 254。最後採用封存相容規則，原等級為中、雙語均為舊版共用文字，且標題或摘要仍確實命中時才沿用原文。產品單獨命中、只剩標籤、任一語言過時均會重算。未改動回放工具、分類標準、黃金檔或規則版本。

最終 10 月報告保持 258 筆 (a)、1 筆 (b)、5 筆需說明。12 月為 329 筆 (a)、1 筆 (b)、2 筆需說明。這項驗證不代替 M4-13 來源接入後的正式驗收。

## 重跑方式

在新庫根目錄執行。舊庫回放使用同層的 DailySOCVitamin，僅讀取指定版本。

```sh
set -eu
PYTHONPATH=tests python3 -B -m unittest test_sop_assessment test_rejudge test_replay test_legacy_replay test_rules_golden test_pr_body_check
node --test tests/frontend/*.test.js
python3 -B -m unittest discover -s tests -v
python3 -B -m collector.replay --base-ref 8eff088
python3 -B -m collector.replay --archive docs/data/archive --base-ref 8eff088
python3 -B -m collector.rule_discipline golden --base-ref 8eff088
for revision in 30874a0 973abd2; do
  out=$(mktemp -d)
  git -C ../DailySOCVitamin archive "$revision" docs/data/archive docs/data/latest.json > "$out/input.tar"
  tar -xf "$out/input.tar" -C "$out"
  python3 -B tools/legacy_replay.py --archive "$out/docs/data/archive" --legacy-latest "$out/docs/data/latest.json"
done
```

## 驗證結果

- 新增案例在修正前重現了標籤被說成文字命中、未指出命中欄位及前端未顯示理由。修正後上述 Python 專項 298 項通過，前端 283 項通過，失敗與略過均為 0。專項包含在 Python 全庫測試中。
- 在隔離副本逐一注入 16 個錯誤，判定 7 個、封存相容性 3 個、前端 6 個，全部觸發測試失敗。涵蓋標籤誤報、欄位遺漏、保留不一致的舊說明、語言選錯、未跳脫與空白理由。
- 本機 Chromium 使用舊庫重判樣本和模擬的舊版共用理由。1280 與 390 像素寬度、中英兩種語言、臺灣清單與 2026-12 封存，共 8 個畫面，各核對 3 張卡片。24 次可見文字檢查全部通過，無橫向溢位及 JavaScript 錯誤。
- 黃金檔版本紀律、公開資料守門通過。部署包 32 個檔案逐檔與通過守門的內容一致。以上為本機驗證，不涵蓋正式站 M4-13 驗收。
- Python 全庫執行結果為 `Ran 2742 tests in 171.603s`、`OK`。另執行 `git diff --check` 通過。
