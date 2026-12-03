# 16: 對執行機回 HTML 頁面的來源

**What to build:** 有些來源對 GitHub Actions 的執行機回 HTML 頁面(驗證頁、阻擋頁或錯誤頁)而不是 feed,收集器依「HTML 即異常」記為該來源失敗。已知的兩個:`twcert_news`(2026-11-28 19:29 起時好時壞:11-28 晚、11-29 早晚、12-01 早失敗,11-30 早成功;HTTP 200、約 0.7 秒就回 HTML)、`news_databreaches`(2026-12-01 09:03 那一輪兩個網址都回 HTML,第一次看到)。同一時間從別的網路抓同樣的網址是正常的 RSS。兩者都不是關鍵來源,不會開告警單,所以要有人主動查。本票先查清楚原因,再決定對策。擁有者 2026-12-01 指示開票。規格依據:§4.1(S-4 網址層級的失敗與備援)、AC-S01、AC-S02。

**Blocked by:** 無

**Status:** ready-for-agent

- [x] 盤點:從近兩週每一輪的 `latest.json` 健康表(`git log` 的資料提交)整理這兩個來源(以及其他曾回 HTML 的來源)的失敗輪次、HTTP 狀態與耗時;從 `collect` job 的日誌看得到的訊息一併整理;結果與待決事項先給擁有者確認(2026-11-19～12-03 共 32 輪,只有這兩個來源回過 HTML;`collect` 日誌不印來源明細,只看得到執行機區域,區域解釋不了失敗;找到缺口:`real_fetch` 沒傳 `expect`,`browser_retry` 對回 200 的 HTML 從不觸發;擁有者 2026-12-03 確認)
- [ ] 判斷原因:對方擋雲端或 Actions 的 IP、挑戰頁(要執行指令碼才放行)、還是暫時性錯誤——以回應的狀態碼、標頭與頁面開頭(不落地、不進任何提交)為據;取不到證據的寫明(待補:`news_databreaches` 已確認是間歇性的 Cloudflare 挑戰頁(`<title>One moment, please...`,本機 12-03 13:43 也遇到,換瀏覽器標頭無效,半小時後恢復);`twcert_news` 第一次探測(run 47048719200,eastus)沒有重現失敗,看不出固定擋 IP,要在排程收集時段再探測,見新庫 #200)
- [ ] 對策由擁有者決定:加備援網址或官方鏡像、換瀏覽器標頭重試(`http_fetch` 已有 `browser_retry`,確認這兩個來源有沒有用到)、調整重試間隔,或接受並在健康表寫明(待補:已決定並實作「回 HTML 時換瀏覽器標頭重試」,見新庫 #201,`tests/test_feed_expect.py`、`test_source_contract.FetchFeedTest`;`news_databreaches` 接受並只記錄;`twcert_news` 要不要加備援網址,等探測結果再決定)
- [ ] 實作後:線上連續四輪(兩天)這兩個來源的狀態,寫進票與 M4 報告(待補:#201 於 2026-12-03 合併,從當晚 19:30 那輪起算,四輪到 12-05 早上那輪,見新庫 #201)
- [x] 若對策動到 `collector/source_contract.py`、`collector/http_fetch.py`:變異驗證;改到判定層清單內的檔案時說明內文附三節與兩行計數(#201:兩檔都有改,`tools/mutrun.py` 共 23 個變異全部殺死,包括 `source_contract` 11 個、`http_fetch` 1 個;改到的檔案都不在 `JUDGMENT_FILES`,不需附三節與計數)

> 附註(2026-12-03):票面「`news_databreaches`(2026-12-01 09:03 那一輪…第一次看到)」有誤,第一次失敗是 **2026-11-30 19:30**(兩個網址都回 HTML),12-01 09:04 是第二次。
> 「同一時間從別的網路抓同樣的網址是正常的 RSS」對 `news_databreaches` 不成立:本機 12-03 13:43 也拿到 Cloudflare 挑戰頁。
> `twcert_news` 12-01 起連續失敗(到 12-03 09:02 共 5 輪)。
