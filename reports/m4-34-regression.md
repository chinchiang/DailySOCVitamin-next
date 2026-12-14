# M4-34 統計交叉驗證與回歸紀錄

2026-12-14，以 DailySOCVitamin-next 本機 `8eff088` 及工作區先前的 M4 修正為基礎。測試使用固定回應、暫存目錄及 Git 已提交資料。未改寫正式情資、歷史或狀態檔，未觸發線上收集或部署。

## 本輪對帳

臺北時間 2026-12-14 08:57:39 的 [latest.json](../docs/data/latest.json) 共 275 張顯示卡片。P0～P3 分別為 3、80、32、160，已證實、可能、未核實分別為 164、88、23，兩組各合計 275。本輪新增 27 張，P0 與 P1 均為 0。

以現有 2,359 筆月封存重建事件，6 筆紀錄的 id 及所有欄位均與 [history.json](../docs/data/history.json) 相同。直接以本輪 275 張卡片分類，沒有一張符合事件資格。以下事件都源自先前輪次，仍在 11 月 15 日至 12 月 14 日的臺北日曆視窗內。

| KPI | 件數 | 逐日核對 |
|---|---:|---|
| 勒索／外洩 | 1 | 12 月 3、4 日三筆報導合併，計在 12 月 3 日 |
| 電子製造 | 1 | 同一件事件也符合此類別 |
| 未核實宣稱 | 3 | 11 月 19、24、30 日各一件 |
| 電子五哥、半導體 | 各 0 | 30 天均為零 |

## 歷史稽核

沿本機 `git log --format=%H -- docs/data/latest.json` 取得 74 個版本，逐一用 `git show` 取同提交資料。合計 12,942 張次，逐輪 id 無重複。具備相應欄位的 73 輪優先序、72 輪可信度、55 輪新增數全部重算相符。

- 55 個有歷史檔的版本，當輪最後一筆摘要與目前歷史內對應時間的摘要逐欄相同。
- 其中 53 個符合完整現行檢查。最早的兩個版本 `0c67ab4d`、`022eb29d` 只有空走勢，無法驗證日分布。另 19 個版本尚無歷史檔。保留原始紀錄，未將缺資料列為通過。

## 修正與驗證

[事件計數](../collector/events.py) 原先依讀取順序逐筆刪除被合併 id，稍後讀到同一筆封存就會加回。現在整批先決定合併關係，本輪獨立主卡優先，封存互併成環時保留最小 id。公司、類別以集合計算。同日具名宣稱依正規化名稱排序，再處理未具名宣稱。這些決策已納入 SPEC §6.8。

[統計核對](../collector/statistics_check.py) 先用本輪完整清單驗證事件，用顯示清單核對優先序、可信度與新增數。共用併件規則，以獨立的逐日計數核對走勢及 KPI。對照最近 12 輪、最新一輪四組統計與來源健康，較舊的完整摘要檢查內部關係。寫檔前不符即回傳結束碼 2。資料 PR 的 [CommittedDataTest](../tests/test_committed_data.py) 也檢查三份輸出。卡片與完整事件的逐筆關係在收集階段驗證，公開清單受顯示上限限制。

| 回歸項目 | 最終結果 |
|---|---|
| Python 3.12.14 全庫 | 依 unittest discovery 分 102 批，逐一核對 2,774 個唯一測試名稱與成功紀錄，全部通過 |
| 核心回歸 | 290 項通過，涵蓋寫檔、統計、事件、歷史、管線及正式檔契約 |
| Node 22.24.0 | 289 項通過，失敗與略過均為 0 |
| Chromium 離線畫面 | 1280、390 像素各測中英文，4 組皆通過。每組核對 8 個卡片計數、5 個 KPI、30 天 × 5 欄及日期，無橫向溢位 |
| 變異驗證 | 18/18 個注入錯誤被測試攔下，含合併順序、重複類別、布林冒充整數、舊摘要超額、走勢及中止機制 |
| 版本、發布 | 黃金檔紀律、說明內文檢查、32 檔暫存與驗證、git diff --check 通過 |

首次回歸涵蓋尚未加入雙語文字的紅燈測試，另有舊測試預期停用去重後可寫入重複卡片。現保留兩張重複卡進入核對的斷言，並要求零寫入。全庫分批測試另發現寫檔掃描會攔截集合的 remove 方法，改用 discard，未放寬掃描器。重跑涵蓋受影響的六組共 290 項。首次變異存活的 P0 新增數上限已補上獨立反例，整批變異重跑通過。

固定輸入與 2,359 筆封存回放相對 HEAD 各有 1 筆臺灣相關性文字差異，分別為 tw-ransom 與 6b59ff83ba648a66，來自同工作區 M4-31。封存 KPI 差異 0。回放不驗證所有顯示文字，雙語說明另做畫面測試。

## 重現主要檢查

在專案根目錄使用 Python 3.12、Node 22，以下的全庫指令可循序執行相同測試。回放基準固定為本次資料版本。

```sh
PYTHONPATH=tests python3 -B -m unittest test_write_gate test_statistics_check test_events test_history test_pipeline test_committed_data
python3 -B -m unittest discover -s tests -v
node --test tests/frontend/*.test.js
python3 -B -m collector.rule_discipline golden --base-ref 8eff088
python3 -B -m collector.replay --base-ref 8eff088
python3 -B -m collector.replay --base-ref 8eff088 --archive docs/data/archive
out=$(mktemp -d)
python3 -B -m publisher stage --docs docs --out "$out/site" --manifest "$out/manifest.json" --require-latest-json
python3 -B -m publisher verify --dir "$out/site" --manifest "$out/manifest.json"
```
