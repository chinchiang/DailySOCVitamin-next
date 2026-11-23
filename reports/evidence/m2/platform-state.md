# M2 驗收的線上狀態與截圖(2026-11-23)

取證時間:2026-11-23 20:31–20:45(臺北)。執行環境是雲端容器:讀得到儲存庫與公開站台,讀不到 GitHub Actions 執行紀錄與儲存庫設定。

## 資料(`main` = `26ce204`,排程收集 2026-11-23 19:28 CST)

```
git log --format='%h %ad %s' --date=iso -1 origin/main
→ 26ce204 2026-11-23 11:30:17 +0000 chore(intel): 排程收集 2026-11-23 19:28 CST(UTC+8)

curl -s https://chinchiang.github.io/DailySOCVitamin-next/data/latest.json  →  generatedAt 2026-11-23T19:28:24+08:00
docs/data/latest.json(main)                                                →  generatedAt 2026-11-23T19:28:24+08:00
```

| 項目 | 值 |
|---|---|
| `rulesVersion` | `2026-11-20a` |
| 項目數 | 137(P0 0、P1 68、P2 5、P3 64) |
| `transitionStatus` | `ONGOING` 84、`NEW` 52、`ESCALATED` 1 |
| `kpis` | `ransomLeak` 0、`unverified` 1、`big5` 0、`semi` 0、`ems` 0 |
| `run-status.json` | `sourcesOk` 11、`sourcesTotal` 14、`sourcesUnconfigured` 3;`criticalErrors`、`criticalStale`、`warnings` 皆為 `[]` |
| 暗網項目 | 60 筆;`url`:`https://www.ransomware.live` 45、`https://www.ransomlook.io/recent` 15;來源條目的網址也只有這兩個;`pii.has_unlisted_darkweb_url` 為真者 0 筆 |
| 月封存索引 | 2026-09:14、2026-10:36、2026-11:542 |

這一輪是第 15 張(#136,封存與歷史的個資清理)與第 22 張(#137,公開守門檢查 6)合併後的第一輪排程收集。

## 截圖

無頭 Chromium(Playwright),視窗 1280×1150,`deviceScaleFactor` 1(比照 `reports/evidence/m1/` 既有截圖的大小),2026-11-23 20:42(臺北)。
每個畫面以 `waitUntil: 'networkidle'` 載入後再等 0.8 秒。

| 檔案 | 網址 | 畫面上可見的重點 |
|---|---|---|
| `01-overview-kpi-trend-zh.png` | `#overview` | 資料時間 2026-11-23 19:28(臺北)、規則版本 2026-11-20a;營運概況(本輪新增 52);近 30 天事件五個 KPI 磚與走勢線 |
| `02-p1-zh.png` | `#p1` | P0(0)、P1(68) |
| `03-darkweb-escalated-and-new-zh.png` | `#dark-all`,捲到升級的那張卡 | 多張 `NEW 新增`;一張「▲ 升級 未核實→可能」(id `8a537fd313edfb3e`,兩個聚合器都列出後佐證數變 2) |
| `04-sector-groups-zh.png` | `#sector` | 電子五哥(5 家)、半導體(18 家)的 KPI 磚、監控範圍、相關情資 |
| `05-archive-zh.png` | `#archive` | 三個月份與筆數、優先序與信心篩選、「2026-11:顯示 50 筆,共 542 筆」 |
| `06-overview-en.png` | `#overview`,按語言切換鈕 | 英文版(`<html lang="en">`) |

頁面上 `.new-badge` 元素 52 個、升級標記 1 個,與 `latest.json` 的 `NEW` 52、`ESCALATED` 1 相符。
這一輪沒有 `DE-ESCALATED` 的項目,所以沒有降級標記的畫面。
