# 20: 說明內文檢查也核對 KPI 差異

**What to build:** 持續整合(CI)的說明內文檢查(`collector/rule_discipline.py` 的 `body` 子命令)目前只跑固定資料回放(`replay.replay`,以 `tests/fixtures/replay_inputs.json` 為輸入):只比 `REPLAY_FIELDS`,不比 KPI,而且 `NOT_REPLAYED` 排除了 `matchedCompanies`、`sectors`。第 09 張把監控名單(`collector/watchlist.json`、`collector/watchlist.py`)列入判定層後,只改 `suppressKeywordOnly`、`kpiKey` 或公司的群組歸屬,CI 仍會接受 `回放差異筆數:0`;KPI 差異只在手動跑 `collector.replay --archive` 時看得到。§6.13 要求回放差異報告「另列 KPI 鍵的數值差異」,CI 卻沒有核對。本票讓說明內文檢查也跑封存回放,並核對內文所附的 KPI 差異筆數。規格依據:§6.13、AC-C09。來源:新庫 #115(第 09 張)合併風險段。

**Blocked by:** 09(可設定的監控名單與 KPI 群組)、16(回放工具完整版)

**Status:** done

- [x] 說明內文檢查改動判定層檔案時,另跑 `replay --archive docs/data/archive`,要求內文有一行 `KPI 差異:N`,N 等於工具實際輸出;不符時失敗訊息說明缺什麼(封存取自基準參照,決議 Q1;`tests/test_pr_body_check.py` `KpiLineTest`、`BodyCliTest`,#127)
- [x] 只改名單的 `suppressKeywordOnly`(或公司的群組歸屬)而 KPI 改變的測試案例:內文寫 `KPI 差異:0` 時 CI 失敗(`test_a_watchlist_change_that_moves_a_kpi_fails_when_the_body_says_no_kpi_difference`,#127)
- [x] 封存模式無法比對時(基準版沒有封存驅動程式)的寫法,比照 `回放差異筆數:無法比對`(`KPI 差異:無法比對`;`test_when_only_the_archive_replay_cannot_compare_the_kpi_line_must_say_so`、`test_unavailable_archive_mode_also_states_the_kpi_line`,#127)
- [x] SPEC §6.13、AGENTS.md 規則表段同步;`tests/test_pr_body_check.py` 涵蓋(另同步 AC-C09,#127)
- [x] 變異驗證:拿掉 KPI 核對時新測試變紅(`kpi-check-off` 被殺;rule_discipline 13、replay 2 全殺,#127)
