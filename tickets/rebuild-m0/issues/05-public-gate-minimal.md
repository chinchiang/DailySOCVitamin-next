# 05: 公開守門最小版

**What to build:** 對 `docs/` 發布樹執行四項檢查的最小可運作版:路徑白名單、鍵名白名單、標記掃描、私有比對。檢查失敗時以非零退回碼結束,供工作流程使用。這是「空內容可通過守門並部署」的守門一半。完整強度(同形字折疊、URL 與 CSS 跳脫解碼等)屬 M1,不在這張票。規格依據:§10.1 檢查 1–4、§12.3 `INV-40`、`INV-41`、`INV-42`。

**Blocked by:** 02(拉取請求驗證骨架與 main 規則集)

**Status:** done

- [x] 路徑白名單:`docs/` 只允許首頁、樣式、腳本、`assets/**`、`data/**` 與 `.nojekyll`,其他一律失敗(`tests/test_public_gate.py` `G1PathTest`;新庫 #9。白名單後來不收 `.nojekyll`:任何點開頭的路徑一律失敗(新庫 #12,SPEC §10.1 已修訂))
- [x] 鍵名白名單:`run-status.json` 只能有已知的鍵(同檔 `G2KeyTest`)
- [x] 標記掃描:欄位或標記類鍵名出現 `AMBER`、`RED`、`GREEN` 或 `Internal`、`Confidential` 等分級值時失敗(`AC-P03` 的最小版)(同檔 `G3MarkingTest`)
- [x] 私有比對:`docs/` 內的檔案或子物件與私有目錄(`confirmations/`、`state/`)的內容位元組相同或正規化後重疊時失敗(`AC-P04` 的最小版)(同檔 `G4PrivateOverlapTest`)
- [x] 空樹通過守門(同檔 `EmptyTreeTest.test_empty_tree_passes`)
- [x] 失敗訊息只列出路徑與檢查編號,不得印出被比對的私有內容(同檔 `OutputDisciplineTest`)
- [x] 每項檢查都有一個「應失敗」與一個「應通過」的測試(上列四個類別各含兩種案例,例:`test_allowed_paths_pass`/`test_disallowed_paths_fail`、`test_known_keys_pass`/`test_unknown_key_fails`)
