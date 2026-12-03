# 17: 回 HTML 而失敗時留下指紋(`state/source-diagnostics.json`)

**What to build:** 收集器擋下 HTML 頁面時什麼都沒留(`collect` 日誌不印來源明細),間歇性的失敗事後去探測抓不到(第 16 張:`twcert_news` 12-01 起連續失敗,12-03 14:16 的探測卻正常)。改為在抓取的單一入口 `sc.tracked` 遇到 `FetchError("html")` 時記一份小指紋,隨該輪資料一起提交到私有的 `state/source-diagnostics.json`,讓每一輪失敗自帶證據。擁有者 2026-12-03 指示開票(第 16 張回顧)。規格依據:§4.1(S-4)、§7.1 的寫檔步驟、`CODING_STANDARDS.md`「公開邊界」(診斷放 `state/**`)。

**Blocked by:** 無

**Status:** ready-for-agent

- [ ] 盤點:`http_fetch` 在 `FetchError("html")` 時手上有哪些資訊(狀態碼、標頭、內容開頭);要不要讓錯誤帶上指紋所需欄位;`state/confirmation-diagnostics.json` 的寫法(`write_gate`、拒絕 `docs/`)與 `collect.yml` 提交 `state/` 的方式能否沿用;結果與待決事項先給擁有者確認
- [ ] 指紋欄位:來源鍵、去查詢字串的網址、抓取方式(預設/瀏覽器標頭)、狀態碼、`Server`、`Content-Type`、有無 `CF-Ray`/`CF-Mitigated`、`<title>` 前 80 字、內容位元組數、耗時;不存內容本身、不存 cookie 值(只存名稱)
- [ ] 只在 `state/**`:經 `write_gate` 寫入、拒絕寫進 `docs/`;公開的健康列與 `run-status.json` 不多任何欄位
- [ ] 每輪覆寫(只留本輪);沒有 HTML 失敗的輪次寫空清單,看得出「這輪沒有」與「沒寫」的差別
- [ ] 預設標頭與瀏覽器標頭各自的回應都記(第 16 張要分辨換標頭有沒有用)
- [ ] SPEC:§7.1 的寫檔步驟與私有檔清單加上這個檔
- [ ] 線上:合併後第一輪資料 PR 帶上這個檔並自動合併;若該輪有 HTML 失敗,核對指紋內容
- [ ] 變異驗證(`collector/source_contract.py`、`collector/http_fetch.py` 改到的部分);改到判定層清單內的檔案時說明內文附三節與兩行計數
