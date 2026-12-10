# 14: 公開面驗收(§13.11 第 5 點)

**What to build:** 抓取公開站台的**全部檔案**,搜尋私有特徵字串(確認清單備註與撤回原因、來源帳數值與人工依據、原始碼識別字如 `classify_priority`、金鑰名稱以外的機密樣式),命中數必須為 0。M4 加了金鑰與很多來源,做一次完整的對外檢查。只讀公開站台,不需要任何權限。規格依據:§13.11 第 5 點、§10.1。

**Blocked by:** 無(建議在最後一個來源上線後做)

**Status:** done

- [x] 列出站台實際提供的每個檔案(含封存各月、`run-status.json`、靜態資源)並全部抓下(清單以部署 artifact `github-pages` 為準——Pages 每次整站替換,artifact 就是站台提供的檔案;2026-12-10 對照部署執行 48467625727(`47dc9f1`)共 32 個檔案全部抓下、逐檔位元組相同;公開爬取推出的 9 個路徑都在清單內;14 個私有路徑都回 404;`test_audit_pages.ArtifactFilesTest`、`CrawlTest`、`ProbeTest`;M4 報告「公開面與排程」;PR #252)
- [x] 特徵字串清單寫明來源(哪些取自 `confirmations/`、`state/`、原始碼);命中數 0,或逐筆說明為何不是外洩(原始碼識別字自 `collector/*.py` 自動收集 264 個,加舊系統的 `classify_priority`;來源帳 7 個欄位名與人工依據;確認清單與 `state/`、`confirmations/` 的子物件經公開守門 G4;機密樣式 9 種,M4 四把來源金鑰沒有專屬格式、外洩查不出來,防線在收集端(見報告);出處與筆數由工具逐類輸出,命中 0。來源帳裸數字不搜,理由見報告(SPEC §13.11 第 5 點由 `RoundTest` 保證);確認清單與人工依據目前 0 筆,以固定資料的測試證明抓得到;`test_audit_pages.SourceIdentifiersTest`、`LedgerFieldsTest`、`MainTest.test_the_summary_names_each_kind_of_private_marker_with_its_origin_and_count`;PR #252)
- [x] 做法寫成可重跑的指令或工具(不進部署包),結果寫進 M4 報告(`tools/audit_pages.py`,用法、結束碼與限制在檔頭;下載 artifact 需私有庫讀取權限,放在工具外;`tools/` 不在部署包;變異驗證 36 個全部殺死;M4 報告「公開面與排程」;#240、PR #252)
