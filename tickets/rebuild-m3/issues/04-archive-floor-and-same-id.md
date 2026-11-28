# 04: 封存下限保護與同輪同 id 去重

**What to build:** 兩個會讓資料遺失或收集卡住的缺口。(一)提交 job 先 `rm -rf docs/data/archive` 再下載產物,沒有下限保護:收集端少產出封存時,整個封存會被刪掉並自動合併(L2-11)。在提交前的契約驗證加一條:月份數不得少於上一輪減去本輪到期的月份數,違反即失敗、不開資料 PR。(二)同一宣稱在 Ransomware.live 最新清單出現兩次時產生兩筆同 id 的項目,網址不同時去重不會合併,資料 PR 的驗證失敗而卡住收集(L2-12)。收集時以 id 去重,保留規則寫明(例如保留日期較新的一筆)。規格依據:§5.7、§7.4、§6.10、INV-22(以 SPEC 實際編號為準,盤點時核對)。

**Blocked by:** 無

**Status:** done

- [x] 盤點:`tools/commit_data.sh` 與提交 job 的步驟;現有契約驗證檢查了什麼;同 id 重複在哪一步被擋下(新庫 #146 說明內文(`.scratch/m3-04/inventory.md`;其中一處寫得太寬,已在說明內文更正))
- [x] 產物的封存月份比上一輪少(扣除到期者)→ 提交前驗證失敗,`docs/data/archive` 不被改動(以暫存目錄的整合測試驗證)(`test_commit_guard.MissingMonthsTest`、`MainTest`、`BaseMonthsTest`)
- [x] 正常到期(超過保留月數)→ 通過(`test_commit_guard.MissingMonthsTest`)
- [x] 同一輪兩筆同 id 的暗網宣稱 → 只落地一筆,保留規則有測試;兩筆網址不同時亦然(`test_ransomware_live.RecentDuplicateTest`、`test_pipeline.UniqueIdRoundTest`、`UniqueByIdTest`)
- [x] 改到 `dedupe.py`、`claims.py` 等清單內檔案時,說明內文附三節與兩行計數(不適用:沒有改 `JUDGMENT_FILES` 內的檔案(新庫 #146 合併風險第 6 點))
- [x] 變異驗證(新庫 #146 說明內文)
