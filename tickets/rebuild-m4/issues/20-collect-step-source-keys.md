# 20: 收集步驟取用來源金鑰(白名單)

**What to build:** `collect.yml` 的收集步驟目前拿不到任何來源金鑰:`tests/test_collect_workflow.py` 規定執行收集器的步驟不得取用機密,
所以 `NVD_API_KEY`、`ABUSECH_AUTH_KEY`、`OTX_API_KEY`、`GREYNOISE_API_KEY` 即使設了 Secret 也讀不到(M4 第 05 張發現、第 11 張再次發現)。
INV-53 原文只管 PR 驗證與測試;第 10 張要求在「白名單」與「獨立 job」間提方案,擁有者 2026-12-04 裁示先抽出來做,採**白名單**(方案 A;獨立 job 等於重寫收集流程,而需要金鑰的來源本身就在解析外部回應,隔離效益有限)。
收集步驟以步驟層級 `env:` 恰好綁定這四個來源金鑰;測試步驟仍不得取用任何機密;白名單外的機密與 token 照擋。curl 備援子程序不繼承這些金鑰。
規格依據:§4.2(`nvd` 列)、§4.3、§10.2、INV-47、INV-53。

**Blocked by:** 無

**Status:** ready-for-agent

- [ ] 盤點:現行規則與 INV-53 原文的差距、舊庫做法、方案 A/B 的取捨;擁有者確認方案
- [ ] `collect.yml` 收集步驟以步驟層級 `env:` 綁定四個來源金鑰,名稱與 `secrets.<同名>` 一致
- [ ] `tests/test_collect_workflow.py`:收集步驟只准白名單內的金鑰(白名單與 SPEC §4.3 一致);白名單外的機密、名稱不一致、綁到測試步驟、token 都違規,各有應通過/應失敗的測試
- [ ] SPEC §4.2 `nvd` 列與 §4.3 照實改寫;第 10 張票末「盤點時要先決定」那段改為指向本票
- [ ] curl 備援子程序不繼承來源金鑰(`http_fetch._fetch_subprocess` 給 `env=`),附測試
- [ ] 線上:合併後的下一輪行為不變(沒有金鑰:`nvd` 無金鑰模式、`greynoise` `unconfigured`),收集 job 照常成功
- [ ] 變異驗證
