# 05: 讀檔例外補齊與降級行為

**What to build:** `pipeline.read_previous`、`history.read_history`、`kev_flags.read` 只攔 `FileNotFoundError`,檔案含非 UTF-8 位元組或讀取發生 `OSError` 時整輪崩潰,而不是照設計處理(L2-09)。逐一依 SPEC 決定每個檔的行為並補測試:歷史檔損毀 → 整輪中止、不寫 `latest.json`(AC-O02);來源帳欄位是非數字或非物件 → 當 0 或空帳、不中止(AC-O03、INV-29);上一輪 `latest.json` 與 KEV 旗標檔依 §7.1 的既定行為。AC-O02、AC-O03 目前沒有測試標代號,盤點時先確認行為是否已實作、只是沒標。規格依據:§7.1、§5.9、AC-O01～O03、INV-29。

**Blocked by:** 無

**Status:** done

- [x] 盤點:列出每個讀檔點、目前攔的例外、SPEC 要求的行為(中止或降級)(新庫 #151 說明內文(`.scratch/m3-05/inventory.md`))
- [x] 歷史檔含非 UTF-8 位元組、截斷的 JSON、型別不對 → 整輪中止,不寫 `latest.json`(AC-O02)(`test_history.test_content_that_cannot_be_read_is_corrupt_too`、`test_pipeline.UnreadableFilesRoundTest.test_an_unreadable_history_aborts_before_any_write`)
- [x] 來源帳人工檔與自動檔的欄位是非數字、非物件 → 當 0 或空帳,整輪照常(AC-O03)(`tests/test_source_ledger.py`(既有測試,本票補標代號))
- [x] 上一輪 `latest.json`、KEV 旗標檔含非 UTF-8 位元組 → 依 SPEC 的行為,不以未攔的例外崩潰(`test_pipeline.UnreadableFilesRoundTest`、`tests/test_kev_flags.py`)
- [x] AC-O01(衍生元件拋例外時主資料照寫)已有測試:核對仍成立,不重做(`tests/test_acceptance_coverage.py`(既有))
- [x] 變異驗證(新庫 #151 說明內文(20 個全殺))
