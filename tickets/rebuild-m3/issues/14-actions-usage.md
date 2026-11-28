# 14: Actions 用量實測與提醒

**What to build:** Actions 用量沒有量測過(M1 報告 L1-14),新舊兩庫又同時排程。以工作流程執行時間加總,算連續 30 天的用量;超過 2,400 分鐘(預算 3,000 的 80%)時開 `data-quality` 提醒。先量出基準並記入報告,再決定槓桿(看門狗頻率、部署觸發條件、PR 驗證的併發取消)。兩個門檻放 `rules_table.PARAMS` 或工作流程設定,盤點時決定。舊庫的用量是否併計,依第 13 張(舊庫退場計畫)定下的時程。規格依據:決議 N-4、§11、§14、AC-O09。

**Blocked by:** 02、08、09、11、13(看門狗都上線後量到的才是實際用量)

**Status:** done

- [x] 盤點:GitHub 提供哪些用量資料、需要什麼權限;私有庫的計費分鐘與執行時間的差別(進位規則)(盤點與裁示記在新庫 #165 的說明內文與 SPEC §11「用量實測與提醒」:各 job 進位到整分鐘再加總、只算本庫、工作流程自己的權杖即可讀)
- [x] 計算是純函式:輸入各次執行的起訖時間,輸出 30 天加總;超過 2,400 → 提醒,剛好 2,400 → 不提醒(AC-O09)(`tests/test_actions_usage.py`(`summarize`、`level`、`DecideTest`);門檻在 `rules_table.PARAMS`,`tests/test_rules_golden.py`;新庫 #165)
- [x] 取不到用量資料 → 只警示,不開單(`tests/test_actions_usage.py`(查詢失敗、額度不足、逾時 → noop 加警示);`tests/test_alert_issue.py::ActionsUsageKindTest`;新庫 #165)
- [x] 基準:列出各工作流程近 30 天的執行次數與分鐘數,寫進 M3 報告(看門狗第 19 次執行,2026-11-28 18:45 UTC:821 分鐘、healthy;`reports/m3-acceptance.md` §4.4,新庫 #174。附註:只算新庫;舊庫的數字待擁有者從帳務頁提供)
- [x] 每月實測的做法寫進 SPEC §11 或營運文件(SPEC §11「用量實測與提醒」:一天量一次、在同一張單留言一次;舊庫並行期間由擁有者人工記錄;新庫 #165)
- [x] 變異驗證(`tools/mutrun.py`:`actions_usage.py` 86、`alert_issue.sh` 8、`watchdog.yml` 8,共 102 個全殺;新庫 #165 的說明內文。已知風險見報告 L3-03:量測一次約 487 個請求、60 秒,時限 90 秒)
