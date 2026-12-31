# 42:抓取層對重新導向與來源給的網址加上目的地檢查(SSRF 強化)

**What to build:** `collector/http_fetch.py` 追重新導向時只檢查協定是 http/https、跨來源時拿掉認證標頭(S-7、AC-S07),沒有檢查目的地:(1) https 的來源可以被導向 http(`_open_once` 與 curl 備援的 `--proto-redir =http,https` 都允許),之後的內容走明文、可被竄改;(2) 目的地可以是 loopback、私有網段、link-local(含雲端的 metadata 位址 `169.254.169.254`)或任何主機名稱;(3) `collector/twcert.py` 逐篇抓公告頁時,網址直接取自 feed 的 `<link>`(`fetch(e["link"], …)`),來源被入侵或被中間人改寫時,收集器會去抓對方指定的網址。現況的風險是縱深防禦等級:執行環境是 GitHub 代管、用完即丟的 runner,收集 job 只有 `contents: read`,回應內容要過解析與公開守門才會上站;但收集 job 的環境裡有來源的金鑰,且儲存庫公開後(M4 第 39 張)抓取邏輯人人可讀。要讓抓取層自己擋掉不該去的目的地,不依賴執行環境。規格依據:§4.3 S-7、AC-S07、AC-S09、§10.2;INV-70(只用標準函式庫)。

**Blocked by:** 無(與新庫 #303 不同檔;#303 若先合併,從合併後的 `main` 開分支)

**Status:** ready-for-agent

**決議(擁有者 2026-12-30;盤點見說明內文):** (D1) https 起始的請求被導向 http 一律拒絕。(D2) 起始網址是 http,線上一律拒絕;測試走注入的縫。
(D3) 拒絕範圍:loopback、RFC 1918、link-local、CGNAT `100.64.0.0/10`、`0.0.0.0/8`、多播與保留、IPv6 的對應範圍,IPv4-mapped 依內含的 IPv4 判
(`http_fetch.address_class`)。(D4) 自己解析 → 全部位址通過 → 對通過的位址連線。(D5) `twcert` 公告頁只准 `https://www.twcert.org.tw`;不符的那一則照收、
不逐頁抓、健康列加註。(D6) curl 子行程不再自己追重新導向;路徑不刪(線上沒有呼叫端開啟它)。(D7) **分兩階段**:線上有哪些來源實際經過重新導向查不到
(最終網址沒有留下紀錄),所以第一階段只記錄、不拒絕(`state/source-diagnostics.json` 的 `destinations`、`foreignLinks`),跑幾輪有證據後第二階段才開擋。
(D8) `publisher/pages_artifact.py`、`tools/audit_pages.py` 的 `urlopen` 目的地是自己的站台,這張票不動。

- [ ] 盤點:(1) 所有進抓取層的網址來源——寫死在程式的、從 feed 或 API 回應取出的(已知 `twcert.py` 的 `e["link"]`;`euvd.py`、`epss.py`、PSIRT、鏡像等逐一確認)、來自設定或環境變數的;(2) 目前線上有哪些來源實際經過重新導向、有沒有 https→http 的(列出每個來源最終的網址;沒有線上紀錄可查時,以本機實抓一輪或在收集日誌加一次性的統計,做法先給擁有者確認);(3) `publisher/pages_artifact.py` 與 `tools/audit_pages.py` 自己呼叫 `urllib.request.urlopen`、不經抓取層:目的地是寫死的還是可被輸入影響;(4) 兩條抓取路徑(`http.client` 與 curl 子行程)各自能做到哪些檢查
- [ ] 做法給擁有者裁示(寫進 `.scratch/m4-42/decisions.md`)。要定的事:(A) https 起始的請求不得降到 http(建議:一律拒絕);(B) 目的地位址的拒絕範圍(建議:loopback、RFC 1918 私有網段、link-local、IPv6 的 unique-local 與 link-local、`0.0.0.0/8`、IPv4-mapped IPv6);(C) 檢查的時機——解析一次、對解析到的位址連線,避免檢查之後 DNS 換位址(DNS rebinding);https 連到位址時憑證仍以主機名稱驗證;(D) 從 feed 取出的網址要不要限制在該來源的主機名稱(建議:`twcert` 的公告頁只允許 `www.twcert.org.tw`);(E) curl 備援做不到 (C) 時怎麼辦(候選:`--resolve` 釘住位址;或這條路徑不追重新導向,由 Python 逐跳檢查後再交給 curl)
- [ ] 規格:§4.3 S-7 增列目的地規則,§12 增列對應的 AC(新代碼的範圍歸屬依 §15.1,`tests/test_acceptance_coverage.py` 的筆數同步)
- [ ] https → http 的重新導向被拒絕,`FetchError.kind` 為 `redirect`,訊息不含金鑰與查詢字串(測試;兩條抓取路徑都要)
- [ ] 導向或直接指向被拒絕範圍的位址時不連線(測試:以注入的解析結果涵蓋 `127.0.0.1`、`10.0.0.0/8`、`172.16.0.0/12`、`192.168.0.0/16`、`169.254.169.254`、`::1`、`fc00::/7`、`fe80::/10`、`::ffff:127.0.0.1`、十進位與八進位寫法的 IPv4)
- [ ] 主機名稱解析到多個位址、其中一個在拒絕範圍時整筆拒絕;檢查過的位址就是實際連線的位址(測試)
- [ ] 從 feed 取出的網址不在允許的主機名稱時不抓,該則照樣收、只是沒有逐頁內容,健康列加註(測試)
- [ ] 被拒絕的請求不重試、不換瀏覽器標頭、不落到 curl 備援(與現有 `too_large`、`config`、`redirect` 的處理一致)(測試)
- [ ] 既有行為不變:跨來源拿掉認證標頭(AC-S07)、10 MB 上限(AC-S09)、最多 5 次重新導向;盤點 (2) 列出的每個正常來源仍抓得到(測試與線上)
- [ ] `JUDGMENT_FILES`:`http_fetch.py` 不在清單內,確認回放沒有載入它;若因這張票開始匯入新的 `collector` 模組,依 AGENTS.md 處理
- [ ] 變異驗證
- [ ] 線上:合併後連續 3 輪,`sourcesOk` 不低於合併前 3 輪,沒有來源因新規則變成 `error`;有的話逐一列出原因
