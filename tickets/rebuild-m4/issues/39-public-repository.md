# 39:儲存庫正式公開,修訂規格

**What to build:** 儲存庫自 2026-12-20 起是 Public(看門狗開了 `repo-visibility` 單 #304)。擁有者 2026-12-29 裁示維持公開、修訂規格。把「庫是私有的」這個前提從規格、看門狗與文件拿掉,並處理公開後才成立的外流路徑。盤點與決議在 `.scratch/m4-39/`。規格依據:§3.5、§10.2、§11、INV-40、INV-43。

**Blocked by:** 無

**Status:** ready-for-agent

- [x] 規格:§0 決議 3/N-2/N-6、§3.1、§3.5(站台與庫內兩層)、§5.1、§5.6、§10.2(公開庫的防護)、§11、INV-40、INV-43、AC-P06 撤銷、AC-G11、AC-O09、§15(新庫 #328;`tests/test_acceptance_coverage.py` 的 `M1ScopeTest`:AC-P06 撤銷後 M1 範圍 137)
- [x] 移除可見性檢查:`repo_guard` 的 `visibility` 模式、`watchdog.yml` 的兩個步驟、`alert_issue.sh` 的 `repo-visibility` 種類;移除後不會回來(新庫 #328;`test_repo_guard.RemovedVisibilityTest`、`test_alert_issue.RepoGuardKindsTest.test_repo_visibility_is_no_longer_a_kind`、`test_watchdog_workflow` 的 `RETIRED`;變異 7 項殺死。線上:看門狗執行 52649450924(2026-12-30 00:51 UTC,`ee59794`)`repo` job 成功,步驟只剩規則集、Pages、確認覆核、用量量測,沒有可見性步驟)
- [x] Actions 用量只量測、不開單(公開庫的標準執行機不計費);量測步驟仍排在最後(新庫 #328;`test_watchdog_workflow.CheckerCatchesViolationsTest.test_repo_job`;變異 5 項殺死。線上:同一次執行,`Measure Actions usage` 是 `repo` job 最後一步、成功,沒有開單步驟)
- [x] 刪除 `probe-ioc-samples.yml`(公開庫的 artifact 任何登入者都能下載);第 10 張的樣本改由擁有者在本機取得(新庫 #328;`test_workflow_hygiene` 對現存工作流程全綠;第 10 張的盤點項同步改寫)
- [x] 文件:`README.md`、`SECURITY.md`;`CODING_STANDARDS.md` 的去向表;確認清單範本、工具檔頭、緊急手冊的措辭(新庫 #328)
- [ ] 擁有者:開啟 secret scanning、push protection、Dependabot alerts 與 security updates、private vulnerability reporting;fork PR 一律核准才執行;手動關 #304(待補:儲存庫設定與關單只有擁有者能做,見新庫 #328 合併風險)
- [ ] 擁有者:以完整歷史跑一次機密掃描(盤點時只掃了最近 50 個提交)(待補:擁有者執行,見新庫 #328 合併風險)
- [ ] 擁有者:選定授權條款(程式、資料、吉祥物圖)(待補:擁有者裁示,見新庫 #328 合併風險)
- [ ] `collector/source_ledger.py` 的檔頭與 `OVERRIDE_ZH`(「依據保存在私有的來源帳」會顯示在站台)改措辭:判定層檔案,另開 PR 附三節與兩行計數(待補:判定層檔案要另開 PR 附三節與兩行計數,見新庫 #328 合併風險)
- [ ] `alert_issue.sh` 的指紋只認機器人自己的貼文(現在讀全部留言,外人可貼假指紋壓掉一次更新);要先在線上確認 `gh issue view` 回傳的機器人帳號名稱(待補:要先在線上確認 `gh issue view` 回傳的機器人帳號名稱,見新庫 #328 合併風險)
