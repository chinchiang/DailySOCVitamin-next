# 23: 判定層檔案清單補齊

**What to build:** 改動判定層檔案的拉取請求要附「變更內容」「還原方式」「連帶影響的項目」三節與 `回放差異筆數`、`KPI 差異` 兩行(§6.13),適用範圍由 `collector/rule_discipline.py` 的 `JUDGMENT_FILES` 決定。這份清單漏了幾個實際會改變判定結果的模組,改它們的 PR 目前不必附回放差異:`collector/pii.py`(`mask_victim_name` 就是宣稱 id 的鍵,`claims.victim_key` 直接用它;改它會改所有暗網項目的 id)、`collector/darkweb_cross.py`(決定 `corroboration`,進而影響 Admiralty 評鑑)、`collector/news_rss.py`(行銷與相關性過濾決定哪些新聞進來)、`collector/rejudge.py`(封存重判與延續)、`collector/id_migration.py`(宣稱 id 遷移)。本票逐一判定這些模組該不該列入,列入者加進清單。規格依據:§6.13、INV-71。來源:2026-11-23 全庫審視;M2 第 15、22 張(新庫 #136、#137)都改了 `pii.py` 而不必附回放差異。

**Blocked by:** 無

**Status:** done

- [x] 上列五個模組逐一寫明列入或不列入的理由(改動它能不能在輸入不變時改變 `REPLAY_FIELDS` 或 KPI);另外盤點 `pipeline.py`(暗網上限、排序)、`archive.py`、`source_contract.py` 是否該列入(SPEC §6.13 新增的一段:列入 `rejudge.py`、`pii.py` 與盤點時另外找到的 `dates.py`、`ids.py`、`source_ledger.py`(回放會載入),以及 `darkweb_cross.py`(回放量不到,比照 `dedupe.py`);不列入 `id_migration.py`、`news_rss.py`、`source_contract.py`、`archive.py`、`pipeline.py` 並寫明理由;新庫 #141)
- [x] 決定列入的檔案加進 `JUDGMENT_FILES`;測試鎖住清單內容(少一個就變紅)(`tests/test_pr_body_check.py` `test_the_list_in_the_code_is_exactly_the_one_written_here`;`ReplayLoadedModulesTest` 另以回放實際載入的模組核對,豁免表 `REPLAY_LOADED_EXEMPT` 只有 `write_gate.py`、`public_gate.py`;新庫 #141)
- [x] 改動新列入檔案而說明內文缺三節或缺兩行計數時,`rule_discipline body` 失敗(每個新列入的檔案至少一個案例)(`tests/test_pr_body_check.py` `test_every_judgment_file_makes_the_check_apply` 逐檔跑,手寫清單含新列入的 6 個;新庫 #141)
- [x] SPEC §6.13 的適用範圍、AGENTS.md「規則表」段同步(新庫 #141)
- [x] 變異驗證:從清單拿掉任一新列入的檔案時測試變紅(9 個全殺:拿掉 6 個新模組各一、拿掉 2 個豁免各一、豁免表多放一個;新庫 #141)
