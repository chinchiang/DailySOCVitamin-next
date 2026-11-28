# 02: 站台過期看門狗

**What to build:** 排程根本沒被觸發時不會有 `workflow_run` 事件,第 01 張抓不到。每 6 小時以 HTTPS 取**公開站台**的 `latest.json`(判準是公開站台上的產出,不是流程有沒有跑;INV-54),`generatedAt` 超過 18 小時即開 `collector-failure` 單;缺檔、JSON 損毀、`generatedAt` 缺漏或不帶時區也開單(舊庫 `alert_state.data_age` 的做法,但舊庫讀的是庫內檔案,這裡改讀公開站台)。恢復後關單。看門狗與失敗告警分屬不同 concurrency 群組,避免互相取消。18 小時與 6 小時的值放進 `rules_table.PARAMS` 或工作流程設定,二選一在盤點時決定並寫明。規格依據:§11、R-3、INV-54、AC-O05、AC-O07、AC-G06。

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] `generatedAt` 距今超過 18 小時 → `failing`;剛好 18 小時與不足者 → `healthy`(邊界各一個測試)(AC-O05)
- [ ] 取不到、404、非 JSON、缺 `generatedAt`、不帶時區 → `failing`,說明寫明原因;不拋例外
- [ ] 恢復後關單;與第 01 張的單互不誤關(同標籤時的規則寫明並測試)(AC-O07)
- [ ] 工作流程:排程每 6 小時、可手動觸發;逾時上限 5 分鐘;不動 `docs/**`
- [ ] 線上驗證(人工項目):手動觸發一次,記錄判定輸出
- [ ] 變異驗證
