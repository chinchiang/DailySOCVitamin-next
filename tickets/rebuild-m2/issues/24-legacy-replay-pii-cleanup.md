# 24: 舊封存回放讀入後先經個資清理

**What to build:** M2 第 15 張的說明要求「讀入舊封存時(含第 17 張回放)要先經同一套清理」。主流程的部分已完成(新庫 #136);回放工具 `tools/legacy_replay.py` 沒有改,仍以舊封存的原名(舊庫 `docs/data/archive/` 7670 筆中暗網 4171 筆,`victimName` 全是原名、4024 筆留著 leak site 原文簡介)在記憶體內重判。它不寫封存,報告只輸出 id、`sourceKey` 與判定欄位的前後值,所以目前不會把名稱寫出去;風險在日後有人讓報告多輸出標題或名稱。本票讓回放讀入紀錄後先過 `pii.mask_item`,並確認回放結果不因此改變。規格依據:§10.3、AC-P02、§13.11。來源:M2 第 15 張(新庫 #136 合併風險第 1 點)。

**Blocked by:** 15(封存與歷史的個資自動清理)、17(舊封存回放)

**Status:** done

- [x] `tools/legacy_replay.py` 重判用原文;產生報告的函式只拿得到經 `pii.mask_item` 遮蔽過的紀錄;規則不另寫一份(2026-11-28 改寫:原文是「讀入後先遮蔽、再重判」。實測那樣做回放差異會從 264 變 267 筆、§13.11 預期差異 (b) 不再重現——遮蔽會清空簡介,而判定會讀簡介;擁有者同日裁示改為「判定用原文,輸出前才遮蔽」)(`for_report`;`tests/test_legacy_replay.py::ReportRecordsTest`、`MaskedReportFlowTest::test_rejudging_gets_the_raw_records`;新庫 #173)
- [x] 以舊輸入(舊庫提交 `30874a0`;取法見 `reports/m2-17-legacy-replay.md` 的重現指令)重跑,`回放差異筆數` 與 `KPI 差異` 和 `reports/m2-17-legacy-replay.md` 相同;不同時逐筆說明原因並更新報告(輸出與 `reports/evidence/m2-17/replay-output.txt` 逐位元組相同:264 筆、KPI 差異 0;報告已加「補記:第 24 張之後」;新庫 #173)
- [x] 測試:輸入含原名與個資樣式的舊格式紀錄時,報告全文找不到原字串(`MaskedReportFlowTest::test_a_report_that_also_prints_titles_names_and_summaries_still_has_no_raw_text`、`CommandLineTest::test_a_darkweb_record_with_a_raw_name_goes_through_real_rejudging_without_leaking`;新庫 #173)
- [x] 變異驗證:拿掉清理時新測試變紅(`tools/mutrun.py` 9 個全殺;新庫 #173。已知限制:差異的新舊值與重判失敗的錯誤訊息沒有經過遮蔽,靠「判定欄位都是固定文字」的前提成立)
