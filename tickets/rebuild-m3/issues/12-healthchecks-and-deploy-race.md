# 12: healthchecks 通知驗證與部署競爭

**What to build:** 人工項目。(一)M0 第 07 張第 7 項延後到這裡:healthchecks 的 check 已設定並啟用,但「停止回報後確實通知」沒有驗證過。暫停排程或把 check 的 period 調短,確認超過 period + grace 沒有 ping 時擁有者收到通知,再復原;check 要不要從舊庫移交、何時移交,依第 13 張(舊庫退場計畫);ping 失敗只警示、不使 job 失敗(AC-O10)。(二)收集後部署與人工部署競爭時站台資料不倒退(AC-O08):以兩次接近同時的部署驗證,或以 concurrency 設定與部署後核對的紀錄佐證。驗證完把 M0 第 07 張第 7 項勾起來。規格依據:§11、§7.4、決議 D-5、AC-O08、AC-O10。

**Blocked by:** 01

**Status:** ready-for-human

- [ ] healthchecks:停止回報後在 period + grace(16 小時)內收到通知,附通知的時間與管道(不含網址與機密)
- [ ] 驗證後復原設定;下一輪收集並部署後 check 回到正常
- [ ] ping 失敗不使 job 失敗(既有測試,核對仍成立)(AC-O10)
- [ ] 兩個部署競爭:站台的 `generatedAt` 不倒退,附兩次執行的連結與部署後核對的輸出(AC-O08)
- [ ] 勾 M0 第 07 張第 7 項,`Status` 改為 done
