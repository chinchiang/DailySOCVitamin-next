# 08: KPI 走勢

**What to build:** 總覽顯示 30 天的 KPI 走勢:`trend.days` 與各 KPI 的每日序列,事件記在首則報導那一天。走勢與 KPI 用同一個 30 天視窗,序列加總等於 KPI。規格依據:§5.3、§6.8、AC-K07。

**Blocked by:** 07(事件分類與 KPI 計數)

**Status:** done

- [x] `trend{days[], series{kind:int[]}}` 有 30 天的值,序列的鍵與 `kpis` 的鍵相同(新庫 #112(`7e9b722`):`events.trend` 以 `window_days`(臺北今天往回 29 天、由舊到新)為 `days`,`series` 鍵同 `kpis`;`tests/test_events.py` `TrendTest`;提交資料契約在 `trend.days` 非空時檢查 30 個連續日、最後一天是本輪、鍵與加總,8 種改壞各被抓到;正式環境:資料 PR #114(`56d142a`,2026-11-19 16:47 手動觸發收集) 的 `trend.days` 為 2026-10-21～2026-11-19、鍵與 `kpis` 相同)
- [x] AC-K07:每個 KPI 的序列總和等於該 KPI 值,視窗同為 30 天(新庫 #112:`count` 與 `trend` 都由同一個 `_incidents` 導出,序列總和必然等於 KPI;`TrendTest` 總和等於 `count`、窗口外與未來不計;`tests/test_pipeline.py` `KpiRoundTest` 整輪加總等於 `kpis`;正式環境:資料 PR #114(`56d142a`,2026-11-19 16:47 手動觸發收集) 的序列加總等於 `kpis`(unverified 1))
- [x] 事件記在首則報導日;併件後不重複計到第二天(新庫 #112:`TrendTest` 每件記在首則報導日、7 天內的後續報導併件不再計到後面的日子、沒有監控公司的各自計;變異 `events.py` 9 殺 0 存活)
- [x] 前端顯示走勢,軸與標籤讀資料與 `watchlistMeta`,資料缺漏時顯示空狀態;整頁安全測試涵蓋(新庫 #112:總覽每塊 KPI 磚附 30 天迷你長條(白名單不允許 svg/style,高度用 h0～h5 類別、共用刻度,第 08 張決議 W1),標籤讀 `watchlistMeta`、title 寫日期與件數(中英)、可展開表格、缺漏時「尚無走勢資料」;`tests/frontend/tabs.test.js` 長條、空狀態、表格,`app.test.js` 整頁安全涵蓋 `trend`;前端變異 14 殺 0 存活;#114 部署後站上顯示走勢)
