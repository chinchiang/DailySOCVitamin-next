# 01: 預重構:主流程分出「已排序、未截斷」清單與上一輪索引

**What to build:** 封存、歷史、KPI、升降級、KEV 勒索旗標翻轉都要用到「本輪判定後、排序完但還沒截斷」的完整清單,以及以 id 查得到的上一輪項目。目前排序、暗網截斷與各項計數都包在建 `latest.json` 的那一步裡,上一輪也只回傳項目清單(只用來回填無日期項目的日期)。本票把這兩件事拆成可共用的形狀,**行為不變**:上一輪讀回時帶 `generatedAt` 與依 id 建的索引;完整清單與顯示清單(暗網截斷後)分開,計數基準寫明取哪一份。規格依據:§7.1、INV-23、INV-24、AC-S10。

**Blocked by:** 無(可立即開始)

**Status:** done

- [x] `latest.json` 的內容與目前完全相同(以固定資料整輪測試比對),回放差異筆數為 0(新庫 #99(`d68988b`):回放 `回放差異筆數:0`、黃金檔版本紀律檢查通過;特徵比對以同一組固定輸入連跑三輪(暗網 71 筆截到 60、無日期新聞跨輪回填、雙聚合器佐證跨輪沿用),每輪 `latest.json`、`run-status.json` 與合併前 `main` 相同(`health[].ms` 抓取耗時歸零後比);全套測試 OK)
- [x] 上一輪讀回結果帶 `generatedAt` 與依 id 建的索引;上一輪檔缺漏或損毀時照舊當成沒有上一輪、記警告(新庫 #99:`read_previous` 回傳 `Previous(items, by_id, generated_at)`;`tests/test_pipeline.py` `ReadPreviousTest` 改斷言三個欄位,新增 `test_generated_at_is_kept_only_when_it_is_a_string`、`test_duplicate_ids_index_the_first_one`;缺漏與損毀照舊當成沒有上一輪並記警告(既有測試);變異 `by_id-last`、`generated_at-untyped` 殺死)
- [x] 主流程可以同時取得完整清單與顯示清單;`prioCounts` 等計數取哪一份寫在程式說明與測試裡(INV-24:暗網上限只作用於顯示清單)(新庫 #99:`rank_items` 回傳 `Ranked(full, shown)`,`shown` 是 `full` 套暗網上限後的子序列;`build_latest` 只用 `shown`,`prioCounts`、`confCounts` 以顯示清單為基準寫在 docstring;`RankItemsTest.test_the_full_list_keeps_every_darkweb_item_and_the_shown_list_is_its_subsequence`、`BuildLatestCountsTest.test_counts_follow_the_shown_list_not_the_full_one`(防護型,`counts-from-full` 變異確認有效);變異 6 殺死 0 存活)
- [x] 無日期項目的日期回填(AC-S10)與暗網佐證沿用改用新索引,既有測試全過(新庫 #99:日期回填改吃 `Previous.by_id`(`backfill-not-earliest`、`backfill-all` 變異殺死);**暗網佐證沿用實際改吃 `Previous.items` 而非新索引**(擁有者同意):`prior_corroboration` 要以宣稱 id 與 `mergedIds` 逐筆建索引,依項目 id 的索引用不上。**有意的語意變更**:上一輪重複 id 時回填改取第一筆(M1 取最後一筆有效日期),提交資料契約已擋重複 id,線上資料不會出現;既有測試全過)
