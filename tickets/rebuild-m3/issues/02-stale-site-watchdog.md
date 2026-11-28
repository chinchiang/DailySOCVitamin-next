# 02: 站台過期看門狗

**What to build:** 排程根本沒被觸發時不會有 `workflow_run` 事件,第 01 張抓不到。每 6 小時以 HTTPS 取**公開站台**的 `latest.json`(判準是公開站台上的產出,不是流程有沒有跑;INV-54),`generatedAt` 超過 18 小時即開 `collector-failure` 單;缺檔、JSON 損毀、`generatedAt` 缺漏或不帶時區也開單(舊庫 `alert_state.data_age` 的做法,但舊庫讀的是庫內檔案,這裡改讀公開站台)。恢復後關單。看門狗與失敗告警分屬不同 concurrency 群組,避免互相取消。18 小時與 6 小時的值放進 `rules_table.PARAMS` 或工作流程設定,二選一在盤點時決定並寫明。規格依據:§11、R-3、INV-54、AC-O05、AC-O07、AC-G06。

**Blocked by:** 01

**Status:** done

- [x] `generatedAt` 距今超過 18 小時 → `failing`;剛好 18 小時與不足者 → `healthy`(邊界各一個測試)(AC-O05)(`test_site_watchdog.ThresholdTest`;新庫 #144)
- [x] 取不到、404、非 JSON、缺 `generatedAt`、不帶時區 → `failing`,說明寫明原因;不拋例外(`test_site_watchdog.UnreadableTest`、`ReadSiteTest`;新庫 #144)
- [x] 恢復後關單;與第 01 張的單互不誤關(同標籤時的規則寫明並測試)(AC-O07)(`test_alert_issue.TwoKindsOneLabelTest`;線上:新庫 #149 於 2026-11-25 12:45 UTC 由看門狗自動留言並關閉,而 #148 早一小時由收集的 `alert` job 關閉,兩張各由各的來源關)
- [x] 工作流程:排程每 6 小時、可手動觸發;逾時上限 5 分鐘;不動 `docs/**`(`tests/test_watchdog_workflow.py`;新庫 #144)
- [x] 線上驗證(人工項目):手動觸發一次,記錄判定輸出(排程執行第 1～4 次皆成功;第 3 次(2026-11-24 18:45 UTC)在站台超過 18 小時未更新時開了新庫 #149。註:票面寫「手動觸發一次」,實際是以排程執行為證,沒有手動觸發)
- [x] 變異驗證(新庫 #144 說明內文)
