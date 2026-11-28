# 15: 散落的門檻與部署流程的雜項

**What to build:** M2 報告留下的小項,集中在一張票盤點後逐項處理或明寫不做。(一)門檻與天數散落在 `rules_table.PARAMS` 之外(`cisa_kev.KEV_WINDOW_DAYS`、`claims.RANSOM_WINDOW_DAYS`、`news_rss.NEWS_WINDOW_DAYS`、`twcert.WINDOW_DAYS` 等),黃金檔保護不到(L2-10):逐一判定哪些該進 `PARAMS`;進去的會改黃金檔與 `RULES_VERSION`,並要整份貼回 SPEC 附錄 E。(二)部署流程沒有照 §7.4 重驗前端、沒有固定 Node 版本(SPEC 寫 Node 22);去重對帶 `?utm_source=` 的網址會漏合併;前端沒有 CSP(L2-17)。(三)`publisher/__init__.py` 與 `deploy-pages.yml` 註解的「檢查 1–4」同步成「1–4、6」(L2-06)。(四)`.gitignore` 加 `.scratch/`、`.env*`(L2-16;**開工前待決**:擁有者尚未決定要不要加)。動 `docs/**` 或部署流程的項目會觸發部署。規格依據:§6.13、§7.4、§9、§10.1、AC-C08。

**Blocked by:** 無(建議排在 06、07 之後,同一批前端改動一起驗)

**Status:** ready-for-agent

- [ ] 盤點:逐項列出現況、要不要做、做了會動到哪些檔;結果先給擁有者確認
- [ ] 決定收進 `PARAMS` 的門檻:各模組改從 `PARAMS` 取值;黃金檔、`RULES_VERSION`、附錄 E 同步;說明內文附三節與兩行計數
- [ ] 部署流程固定 Node 版本並重驗前端
- [ ] 去重對追蹤參數(`utm_*` 等)正規化,清單寫明;回放差異記入說明內文
- [ ] CSP:以 `<meta>` 設定,不擋現有功能(真實站台核對)
- [ ] 註解與 `.gitignore` 的小修
- [ ] 變異驗證(有邏輯改動的項目)
