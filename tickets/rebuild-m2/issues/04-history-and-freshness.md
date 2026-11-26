# 04: 歷史檔與來源新鮮度遷移

**What to build:** 建立 `history.json`:記每一輪的摘要(保留 180 筆),`latest.json` 的 `runsSummary` 取最近 12 輪;M1 暫存在私有狀態檔的來源新鮮度(各來源上次保留項目與首次出現時間)遷入歷史檔,舊檔遷移後刪除,「已 N 天無新資料」的判定改讀歷史檔。歷史檔損毀時整輪中止(不覆寫掉過去),個別欄位型別錯誤則略過該欄並警示。`events` 的內容由第 07 張填。規格依據:§5.1、§5.7、INV-22、INV-29。

**Blocked by:** 01(預重構:主流程分出「已排序、未截斷」清單與上一輪索引)、02(預重構:寫檔出口支援封存與歷史)

**Status:** done

- [x] 一輪收集後 `history.json` 多一筆輪次摘要(時間、各計數、成功與否);超過 180 筆時刪最舊的(新庫 #104(`b0cde7f`):輪次摘要 `{ts,kpis,newCounts,prioCounts,confCounts,ok,total}`(§5.7、決議 H3;`kpis`、`newCounts` 先空殼,第 05、07 張填;`ok`/`total` 與 `run-status.json` 同口徑);`tests/test_history.py` `RecordRunTest`(多一筆且不改呼叫端物件、180 筆邊界);`tests/test_pipeline.py` `HistoryRoundTest` 兩輪各記一筆;`collector/history.py` 變異 26 殺 0 存活;正式環境:新庫資料 PR #108(`0c67ab4`,#104 合併後第一份,2026-11-19 13:48 手動觸發收集) 的 `history.json` `runs` 1 筆,`ts` 等於 `latest.json` 的 `generatedAt`)
- [x] `latest.json` 的 `runsSummary` 是最近 12 輪,不再是空清單(新庫 #104:`RecordRunTest` 最近 12 輪、`HistoryRoundTest` 整輪驗 `runsSummary`;`tests/test_committed_data.py` `history_violations` 與 `latest.json` 交叉檢查,`HistoryContractCatchesViolationsTest` 3 種 `runsSummary` 不一致都抓到;正式環境:新庫資料 PR #108(`0c67ab4`,#104 合併後第一份,2026-11-19 13:48 手動觸發收集) 的 `runsSummary` 1 筆,`runs[-1].kpis` 等於 `latest.kpis`)
- [x] 第一次執行時把現有私有新鮮度狀態遷入歷史檔並刪除舊檔;「已 N 天無新資料」(INV-22)的既有測試改以歷史檔為來源仍全過(新庫 #104:`MigrateFreshnessTest`(首次遷入、歷史已有新鮮度時以歷史為準、舊檔壞掉的部分捨棄);舊檔經 `write_gate.remove_private_state` 在寫出歷史後刪除(`RemovePrivateStateTest`、`HistoryRoundTest`);`collect.yml` 提交 job 下載前先刪舊檔(`download-artifact` 不會刪檔),`test_the_legacy_freshness_file_is_removed_before_the_download`;INV-22 測試 `test_freshness_is_remembered_so_a_quiet_kev_becomes_critical_stale` 改讀歷史檔仍過。正式環境:新庫資料 PR #108(`0c67ab4`,#104 合併後第一份,2026-11-19 13:48 手動觸發收集) 刪除 `state/source-freshness.json`、新增 `docs/data/history.json`;舊檔 `firstSeen` 14 個來源全部原值遷入(沒有從頭算)、本輪無 `staleDays`)
- [x] 歷史檔無法解析時整輪中止、歷史檔不被改寫,`run-status` 記失敗(INV-29);欄位型別錯誤時略過並警示,整輪照常(新庫 #104:**「`run-status` 記失敗」改為「整輪失敗並告警」**(決議 H1):只寫 `run-status.json` 會違反 INV-30(其 `generatedAt` 須等於同輪 `latest.json`),故比照 INV-50 一個檔都不寫、結束碼 2、`collect_job` 發 `::error` 由收集失敗告警開單;`ReadHistoryTest` 四種損毀拋 `HistoryCorrupt`、`HistoryRoundTest` 損毀時 `Abort`、`writes` 為空、檔案不被改寫、`main` 回 2;型別錯誤(`runs` 項目不是物件、`ts` 不是字串、新鮮度不是物件或值不是字串)捨棄並成為公開警示)
- [x] 歷史檔經寫檔出口寫出並通過公開守門(新庫 #104:`write_gate.write_public_json` 寫出;`HistoryRoundTest` 整棵 `docs/` 通過 `public_gate`;暗網事件改在建事件時先遮蔽(第 07 張決議 K1,新庫 #106);正式環境:#108 的 `history.json` 通過提交資料契約與公開守門)
