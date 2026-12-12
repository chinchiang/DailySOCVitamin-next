# 26: 資料 PR 的驗證被取消時改盯較新的那輪,跟不到才失敗且不寫成「驗證失敗」

**What to build:** `validate-methodology.yml` 的 `pull_request` 含 `edited`(M1 第 15 張 #45),`concurrency` 以 `github.ref`(`refs/pull/<N>/merge`)分組且 `cancel-in-progress: true`。資料 PR 開出後、`tools/commit_data.sh` 盯著第一輪驗證的約 1～6 分鐘內,若有人改了資料 PR 的標題、說明內文或 base,新一輪驗證會取消原本那輪;腳本讀到 `cancelled` 就以 `validation-failed` 結束:PR 不合併、不部署(新那輪全綠也沒人合併),告警單寫「資料 PR 的方法論驗證失敗」(誤導)。資料不會丟(PR 與分支留著,下一輪合併時清掉),實際影響是該輪資料晚一輪上站加一張誤導的單。
2026-12-11 查線上:資料分支上的驗證執行 69 筆,`cancelled` 0(預防性缺口)。舊庫沒有這支腳本,驗證工作流程也沒有 `edited`,沒有要帶過來的東西。
擁有者 2026-12-11 裁示(C+B):
- 讀到 `cancelled` 時,重查同一個 sha 有沒有較新的 `pull_request` 驗證執行(`databaseId` 比目前盯的大),有就改盯它,照樣走核准/等待/兩道檢查;**最多跟 2 輪**。
- 跟不到(沒有較新的執行,或跟滿 2 輪仍被取消)時以新原因代碼 `validation-cancelled` 結束,告警說明:「資料 PR 的驗證被較新的事件取消(例如有人改了 PR 說明);看該 PR 最新的驗證,通過後手動合併即可」。
- 不改 `validate-methodology.yml` 的 `concurrency`(會影響所有 PR)。
盤點與決議見未追蹤的 `.scratch/m4-26/inventory.md`、`decisions.md`。規格依據:§3.4「寫入 `main`」、§7.4 提交 job 第 4、7 點、§11、AC-O04。

**Blocked by:** 無

**Status:** done

- [x] 盤點:失敗情境、線上紀錄、測試現況、SPEC 缺口、可行做法;做法由擁有者裁示(`.scratch/m4-26/inventory.md`:69 筆資料 PR 驗證 `cancelled` 0;擁有者 2026-12-11 裁示 C+B、跟 2 輪)
- [x] 驗證被取消時改盯同一個 sha 較新的執行,最多 2 輪,照樣走核准/等待/兩道檢查(`tests/test_commit_data.py`)(`CancelledValidationTest` 11 個測試,例如 `test_a_cancelled_run_with_a_newer_run_that_passes_is_merged`、`test_a_newer_run_waiting_for_approval_is_approved_once_and_so_was_the_cancelled_one`、`test_after_following_two_newer_runs_a_third_cancellation_stops_without_looking_again`、`test_a_newer_run_that_passes_while_its_watch_fails_is_not_merged`;`RunIdTest.test_output_that_is_not_a_run_id_is_not_taken_as_the_validation_run`;PR #271)
- [x] 跟不到時以 `validation-cancelled` 結束,告警說明不寫成「驗證失敗」(`collector/alert_state.py` 的 `COMMIT_REASONS`;`test_every_reason_the_script_can_write_is_explained_and_nothing_else_is`)(`test_a_cancelled_run_without_a_newer_run_stops_as_cancelled_with_the_pr_open`、`test_a_failing_run_list_while_following_warns_and_stops_as_cancelled`;告警文字照擁有者原文;PR #271)
- [x] 既有鎖定「`cancelled` = 驗證失敗」的兩個測試改成新行為(`test_a_validation_that_is_not_success_does_not_merge`、`test_a_validation_that_really_failed_after_approval_is_not_waited_for`)(兩者拿掉 `cancelled`,改由 `test_only_a_cancelled_first_run_is_followed` 鎖住只有 `cancelled` 會跟;PR #271)
- [x] SPEC:§3.4「寫入 `main`」與 §7.4 提交 job 第 4 點寫明驗證被取消時的處理(§3.4 寫明跟 2 輪與告警寫「被取消」;§7.4 第 4 點寫明每次嘗試 2 輪、只跟「被取消」、最壞時間、不另加總時間上限;PR #271)
- [x] 變異驗證(`tools/mutrun.py tools/commit_data.sh test_commit_data`)(`tests.test_commit_data,tests.test_alert_state` 19 個變異全數殺死、存活 0;PR #271)
- [x] 線上:合併後下一次資料 PR 照常合併(沒有自然發生取消的機會;不刻意改資料 PR 製造取消)(#271 於 2026-12-11 21:47 UTC 合併;下一次是排程收集 run 48908712696(2026-12-12 08:54,資料提交 `83097f6`),資料 PR #279 唯一一輪驗證 48909179740 `success`、於 2026-12-12 00:57 UTC 照常合併;`collect`、`commit`、`alert` 三個 job 都是 `success`,commit job 沒寫 `reason`(alert job 的 `REASON` 為空、`collector-failure` 判定 `healthy`),之後部署成功)
