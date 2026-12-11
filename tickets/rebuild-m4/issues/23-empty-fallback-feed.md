# 23: 備援回空的 feed 時不得記成正常 0 筆

**What to build:** `twcert_news` 自 2026-12-09 08:46 起連續三輪 `ok` 但 0 筆:原站回 200 的錯誤頁,改用的 Google News 鏡像回**空的 feed**(0 則)。健康表只寫「改用備援網址 #1」,看起來和備援有拿到資料一樣;`stale` 門檻 30 天,要到 2027-01 才會標出;`twcert_news` 不是關鍵來源,也不開告警單。
`cisa_kev` 已有「空目錄不得記成正常 0 筆」的規則,feed 類來源沒有。擁有者 2026-12-10 裁示:**備援網址回空的 feed 視為該網址失敗**,接著試下一個,全部失敗就記 `error`;判定看 feed 本身的則數(不看視窗內的 `raw`);只動備援路徑,主網址回空的 feed 照舊(`research_team82` 第一種查詢回 0 則依 2026-12-01 裁示不算失敗)。
有備援網址的 feed 來源共 9 個(`twcert_news`、`news_csn`、`ot_securityweek`、`cert_nukib`、`news_securityweek`、`research_mandiant`、`news_databreaches`、`research_team82`、`psirt_fortinet`)。盤點見未追蹤的 `.scratch/m4-23/inventory.md`。
規格依據:§4.2(`twcert_news` 列)、S-4、AC-S01、S-10。

**Blocked by:** 無

**Status:** done

- [x] 盤點:現象的逐輪證據、現行機制(stale、告警)為什麼抓不到、有備援網址的來源與兩種「0」的口徑;做法由擁有者裁示(`.scratch/m4-23/inventory.md`:12-09 08:46 起三輪鏡像回 0 則、stale 門檻 30 天要到 2027-01-08 晚上才標出、`twcert_news` 不是關鍵來源不開單、9 個有備援網址的 feed 來源;擁有者 2026-12-10 裁示 A、看 feed 本身則數、只動備援路徑;PR #258)
- [x] `source_contract.fetch_feed`:序號 > 0 的網址回空的 feed 視為失敗、接著試下一個;全部失敗時 `AllUrlsFailed` 的原因含「備援回空的 feed」;主網址回空的 feed 照舊;`fetch_with_fallback` 的其他呼叫端(JSON 來源)不受影響(`fetch_with_fallback` 的 `accept_backup`、`_reject_empty_feed`;`test_source_contract.FetchFeedTest` 六項、`FallbackTest` 兩項、`test_twcert.NewsMirrorFallbackTest.test_an_empty_mirror_is_an_error_not_a_normal_empty_round`;PR #258)
- [x] SPEC:§4.2 `twcert_news` 列與 AC-S01 寫明(另依規格審查補 S-4 清單與 `research_team82` 列;PR #258)
- [x] 線上:合併後第一次「原站失敗、鏡像又空」的輪次,`twcert_news` 健康表為 `error`、錯誤含新原因;原站正常或鏡像有資料的輪次照常 `ok`(#258 於 2026-12-11 09:11 合併。前半段:排程收集 run 48773769455(資料提交 5d27d38,資料 PR #270),2026-12-11 19:33 原站回錯誤頁、鏡像回空的 feed,記 `error`、http 200、0 筆,錯誤「AllUrlsFailed: 所有網址皆失敗:回應是 HTML 頁面而非預期格式、備援回空的 feed」。後半段:擁有者手動觸發的收集 run 48690236166(資料提交 1b78d24,資料 PR #260),2026-12-11 09:29 原站正常、`ok`、2 筆(raw 20)。合併前 2026-12-09 08:46～12-11 08:52 連續五輪記 `ok` 0 筆。依據:`python3 -B tools/health_history.py twcert_news --since 2026-12-11T09:00+08:00`(在 `origin/main` 的 worktree 執行);PR #258)
- [x] 變異驗證(`tools/mutrun.py collector/source_contract.py tests.test_source_contract,tests.test_twcert`:7 個全部殺死;PR #258)
