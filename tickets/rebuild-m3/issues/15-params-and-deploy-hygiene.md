# 15: 散落的門檻與部署流程的雜項

**What to build:** M2 報告留下的小項,集中在一張票盤點後逐項處理或明寫不做。(一)門檻與天數散落在 `rules_table.PARAMS` 之外(`cisa_kev.KEV_WINDOW_DAYS`、`claims.RANSOM_WINDOW_DAYS`、`news_rss.NEWS_WINDOW_DAYS`、`twcert.WINDOW_DAYS` 等),黃金檔保護不到(L2-10):逐一判定哪些該進 `PARAMS`;進去的會改黃金檔與 `RULES_VERSION`,並要整份貼回 SPEC 附錄 E。(二)部署流程沒有照 §7.4 重驗前端、沒有固定 Node 版本(SPEC 寫 Node 22);去重對帶 `?utm_source=` 的網址會漏合併;前端沒有 CSP(L2-17)。(三)`publisher/__init__.py` 與 `deploy-pages.yml` 註解的「檢查 1–4」同步成「1–4、6」(L2-06)。(四)`.gitignore` 加 `.scratch/`、`.env*`(L2-16;**開工前待決**:擁有者尚未決定要不要加)。動 `docs/**` 或部署流程的項目會觸發部署。規格依據:§6.13、§7.4、§9、§10.1、AC-C08。

**Blocked by:** 無(建議排在 06、07 之後,同一批前端改動一起驗)

**Status:** done

- [x] 盤點:逐項列出現況、要不要做、做了會動到哪些檔;結果先給擁有者確認(擁有者 2026-11-27、11-28 的裁示,記在新庫 #166、#167 的說明內文)
- [x] 決定收進 `PARAMS` 的門檻:各模組改從 `PARAMS` 取值;黃金檔、`RULES_VERSION`、附錄 E 同步;說明內文附三節與兩行計數(新庫 #166:新增 11 個鍵,`RULES_VERSION` `2026-11-27`,回放差異 0、KPI 差異 0;線上:第 44 次收集後 `rulesVersion` 為 `2026-11-27`)
- [x] 部署流程固定 Node 版本並重驗前端(新庫 #167;`tests/test_node_version.py`、`tests/test_deploy_workflow.py`;線上:部署第 61、62 次的 `setup-node` 與「Re-verify the frontend」成功,收集第 44 次的 `setup-node` 成功)
- [x] 去重對追蹤參數(`utm_*` 等)正規化,清單寫明;回放差異記入說明內文(新庫 #166:`dedupe.url_key`,清單在 SPEC;回放差異 0;當時線上沒有任何網址帶追蹤參數)
- [x] CSP:以 `<meta>` 設定,不擋現有功能(真實站台核對)(新庫 #167;`tests/test_frontend.py`;線上 2026-11-28:真實站台走過七個分頁、展開依據、封存篩選、語言切換、列印,0 則違規;注入的行內指令碼被擋)
- [x] 註解與 `.gitignore` 的小修(新庫 #166:`.gitignore` 加 `.scratch/`、`.env*`;新庫 #167:「檢查 1–4」改「1–4、6」)
- [x] 變異驗證(有邏輯改動的項目)(`tools/mutrun.py`:新庫 #166 共 28 個全殺、#167 共 13 個全殺,數字見各自的說明內文)
