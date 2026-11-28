# 12: 跨來源去重

**What to build:** 同一則情資被多個來源收錄時只留一張卡:依 §6.10 的去重鍵(含同一 CVE)與來源優先序決定留哪一張,被併入者的 `sources` 合併、缺漏欄位補入,但**不增加 `corroboration`**;併入使標籤改變時重判;通用網址不當作去重鍵。去重在升降級之前執行(§7.1)。目前唯一的合併路徑是暗網交叉比對,本票守住同一個「被併入者不增加佐證數」不變式。規格依據:§6.10、§7.1、AC-D01～D03、第 29 張(§5.2 `corroboration`)。

**Blocked by:** 01(預重構:主流程分出「已排序、未截斷」清單與上一輪索引)

**Status:** done

- [x] AC-D01 KEV 與 EUVD 同一 CVE 只留 KEV 卡,`sources` 合併,`corroboration` 不增(`tests/test_dedupe.py` 的 `test_ac_d01_kev_and_euvd_on_one_cve_keep_only_the_kev_card`、`test_ac_d01_kev_and_euvd_on_one_cve_count_as_one_p1`;EUVD 尚未上線,於模組層驗證;新庫 #122)
- [x] AC-D02 99 筆 `/recent` 網址不會被併成 1 張(通用網址排除)(`test_ac_d02_ninety_nine_cards_on_the_generic_recent_url_stay_ninety_nine`;資料 PR #123 後線上 ransomware.live 53 張、ransomlook 7 張照舊;新庫 #122)
- [x] AC-D03 併入使標籤改變時重判,判定結果與直接以合併後內容判定相同(`test_ac_d03_a_merged_exploited_tag_updates_the_priority_as_if_judged_merged`:判定欄位與直接以合併後內容判定相同;新庫 #122)
- [x] 暗網交叉比對的既有不增佐證數測試仍全過;去重後每個項目仍滿足提交資料契約(`corroboration` 為 ≥1 整數)(全部測試 1672 項通過,含 `test_darkweb_cross` 與 `test_every_written_item_carries_an_integer_corroboration_of_at_least_one`;循環轉載測試改為去重成一張後 `corroboration` 仍為 1;新庫 #122)
- [x] 改動判定層時依規則變更紀律附回放差異筆數(#122 說明內文附三節與 `回放差異筆數:0`,CI 說明內文檢查通過;`collector/dedupe.py` 列入 `JUDGMENT_FILES`;新庫 #122)
