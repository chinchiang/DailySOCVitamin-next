# 03: 抓取時間預算傳進每個來源

**What to build:** 抓取的時間預算沒有傳進底層:只有 `twcert.py` 傳 `ctx.budget.timeout()`,其他來源用預設 30 秒乘上重試,單一來源卡住可耗掉數分鐘並拖垮排在後面的關鍵來源(M2 報告 L2-08)。讓 `source_contract` 的抓取包裝統一帶入剩餘預算:每次連線的逾時不得超過該來源剩餘預算,預算用完即停止重試並記為該來源失敗(不中止整輪,INV-20)。規格依據:§4(來源外殼與時間預算)、INV-20、INV-21。

**Blocked by:** 無

**Status:** done

- [x] 盤點:列出每個來源模組的抓取呼叫與目前的逾時、重試次數,算出最壞情況的總耗時(新庫 #145 說明內文(`.scratch/m3-03/inventory.md`))
- [x] 每個來源的單次逾時 ≤ 剩餘預算;預算用完不再重試(以假時鐘測試,不真的等待)(`test_http_fetch.TimeBudgetTest`、`test_source_contract.BudgetedFetchTest`、`BudgetTest`)
- [x] 一個來源耗盡預算時,排在後面的關鍵來源仍拿得到自己的預算(整輪測試)(`test_pipeline.FetchBudgetRoundTest`、`test_source_contract.RunBudgetTest`)
- [x] 來源逾時記為該來源失敗並進 `run-status`,整輪不中止(`test_pipeline.FetchBudgetRoundTest`)
- [x] `source_contract.py` 不在 `JUDGMENT_FILES`;若改到清單內的檔案,說明內文附三節與兩行計數(新庫 #145 說明內文)
- [x] 變異驗證(新庫 #145 說明內文)
