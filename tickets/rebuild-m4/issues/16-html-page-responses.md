# 16: 對執行機回 HTML 頁面的來源

**What to build:** 有些來源對 GitHub Actions 的執行機回 HTML 頁面(驗證頁、阻擋頁或錯誤頁)而不是 feed,收集器依「HTML 即異常」記為該來源失敗。已知的兩個:`twcert_news`(2026-11-28 19:29 起時好時壞:11-28 晚、11-29 早晚、12-01 早失敗,11-30 早成功;HTTP 200、約 0.7 秒就回 HTML)、`news_databreaches`(2026-12-01 09:03 那一輪兩個網址都回 HTML,第一次看到)。同一時間從別的網路抓同樣的網址是正常的 RSS。兩者都不是關鍵來源,不會開告警單,所以要有人主動查。本票先查清楚原因,再決定對策。擁有者 2026-12-01 指示開票。規格依據:§4.1(S-4 網址層級的失敗與備援)、AC-S01、AC-S02。

**Blocked by:** 無

**Status:** done

- [x] 盤點:從近兩週每一輪的 `latest.json` 健康表(`git log` 的資料提交)整理這兩個來源(以及其他曾回 HTML 的來源)的失敗輪次、HTTP 狀態與耗時;從 `collect` job 的日誌看得到的訊息一併整理;結果與待決事項先給擁有者確認(2026-11-19～12-03 共 32 輪,只有這兩個來源回過 HTML;`collect` 日誌不印來源明細,只看得到執行機區域,區域解釋不了失敗;找到缺口:`real_fetch` 沒傳 `expect`,`browser_retry` 對回 200 的 HTML 從不觸發;擁有者 2026-12-03 確認)
- [x] 判斷原因:對方擋雲端或 Actions 的 IP、挑戰頁(要執行指令碼才放行)、還是暫時性錯誤——以回應的狀態碼、標頭與頁面開頭(不落地、不進任何提交)為據;取不到證據的寫明(`twcert_news`:對方間歇性回 200 的錯誤頁或不回應,不是固定擋 Actions 的 IP,也不是要執行指令碼的挑戰頁。證據:資料提交 3d920e4(2026-12-03 19:35)的 `state/source-diagnostics.json` 指紋——預設標頭 200、`text/html`、730 位元組、`<title>Error</title>`、沒有 `Server`、cookie 與 Cloudflare 標頭;換瀏覽器標頭後約 14 秒沒有回應、時間額度用盡;同日兩次探測 run 47048719200(14:16,eastus)與 run 47095764120(19:25,westus)兩組標頭都回正常 RSS。取不到的:是依頻率限流還是後端暫時異常,現有證據分不出來。`news_databreaches`:間歇性的 Cloudflare 挑戰頁(`<title>One moment, please...`),本機 2026-12-03 13:43 也遇到、換瀏覽器標頭一樣、約半小時後恢復,不只針對 Actions)
- [x] 對策由擁有者決定:加備援網址或官方鏡像、換瀏覽器標頭重試(`http_fetch` 已有 `browser_retry`,確認這兩個來源有沒有用到)、調整重試間隔,或接受並在健康表寫明(擁有者 2026-12-03 裁示:feed 與 JSON 來源回 HTML 時換瀏覽器標頭重試,#201、#203,`tests/test_feed_expect.py`、`tests/test_json_expect.py`;換標頭對 `twcert_news` 的錯誤頁沒用,改以 Google News 鏡像 `site:twcert.org.tw/tw/cp-104` 當備援網址、id 跨輪重複經擁有者接受並寫進 SPEC §4.2,#212,`test_twcert.NewsMirrorFallbackTest`;預算用盡等錯誤時健康表的 `http` 改記 HTML 指紋的狀態碼,#211,`test_source_contract.TrackedFetchTest`;`news_databreaches` 接受並只記錄;換瀏覽器標頭的重試這次不對 `twcert_news` 關掉,看之後幾輪的指紋再決定)
- [x] 實作後:線上連續四輪(兩天)這兩個來源的狀態,寫進票與 M4 報告(四輪:第 1 輪 2026-12-03 19:35(資料提交 3d920e4,資料 PR #210)`twcert_news` error「所有網址皆失敗:抓取的時間額度用盡」,當時 #212 的鏡像還沒上線,原站預設標頭指紋 200 Error 頁;第 2～4 輪 2026-12-04 09:15(5c50b6a,#224)、12-04 19:29(1631e8e,#232)、12-05 08:45(7dc320b,#233)`twcert_news` 都是 ok、1 筆,degraded「改用備援網址 #1:主網址失敗,原因:回應是 HTML 頁面而非預期格式」,原站預設與瀏覽器標頭的指紋都是 200 Error 頁;`news_databreaches` 四輪都是 ok,依序 5、5、5、3 筆。依據:`python3 -B tools/health_history.py --fingerprints twcert_news news_databreaches --since 2026-12-03T19:00+08:00 --until 2026-12-05T12:00+08:00`(在 `origin/main` 的 worktree 執行);M4 報告「來源觀察」,#240)
- [x] 若對策動到 `collector/source_contract.py`、`collector/http_fetch.py`:變異驗證;改到判定層清單內的檔案時說明內文附三節與兩行計數(#201:兩檔都有改,`tools/mutrun.py` 共 23 個變異全部殺死,包括 `source_contract` 11 個、`http_fetch` 1 個;改到的檔案都不在 `JUDGMENT_FILES`,不需附三節與計數)

> 附註(2026-12-03):票面「`news_databreaches`(2026-12-01 09:03 那一輪…第一次看到)」有誤,第一次失敗是 **2026-11-30 19:30**(兩個網址都回 HTML),12-01 09:04 是第二次。
> 「同一時間從別的網路抓同樣的網址是正常的 RSS」對 `news_databreaches` 不成立:本機 12-03 13:43 也拿到 Cloudflare 挑戰頁。
> `twcert_news` 12-01 起連續失敗(到 12-03 09:02 共 5 輪)。
