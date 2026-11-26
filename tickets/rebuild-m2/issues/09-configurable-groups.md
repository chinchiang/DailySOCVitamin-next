# 09: 可設定的監控名單與 KPI 群組

**What to build:** 監控名單是組態:群組數量不限,每個群組對應一個 KPI(`kpiKey`),群組 A 可宣告 `suppressKeywordOnly: [B]`(只靠 B 的產業關鍵字命中、受害公司又只屬 A 時不計 B)。KPI 分類的第 7 步依名單泛化,前端所有群組文字只讀 `watchlistMeta`。名單與比對邏輯納入規則變更紀律(決議 M2-Q5;增刪公司與群組由擁有者決定,M2-Q4;不遞增 `RULES_VERSION`,M2-Q6)。SPEC 把這項標為 C 級新設計、建議先做原型:**開工先以 `mattpocock-skills:prototype` 驗證群組泛化的資料形狀,擁有者確認後再實作**。規格依據:§5.8、§6.8 第 7 步、F-15、AC-W01、AC-W03。

**Blocked by:** 07(事件分類與 KPI 計數)

**Status:** done

- [x] 開工先做原型並經擁有者確認群組泛化的資料形狀(SPEC 第 14 行的 C 級建議)(擁有者已確認原型輸出:bank 名單一整輪的 kpis、watchlistMeta、總覽文字與 A suppress B 正反例;見新庫 #115)
- [x] AC-W01:名單只有一個群組 `bank` 時,KPI 鍵為 `ransomLeak`、`unverified`、`bank`,前端沒有「電子五哥」等寫死字樣(單元與整頁測試)(`tests/test_pipeline.py` 的 `test_ac_w01_a_single_bank_group_list_gives_exactly_its_kpi_keys`、`tests/test_events.py` 的 `test_a_single_group_list_counts_its_own_kpi_key`、`tests/frontend/tabs.test.js` 的 AC-W01 全分頁中英文測試、`tests/test_frontend.py` 的 `NoHardcodedGroupNamesTest`;新庫 #115)
- [x] AC-W03:群組 A 宣告 `suppressKeywordOnly: [B]`、受害公司只屬 A 且只有 B 的產業關鍵字命中時不計 B;受害公司同時有 B 的公司則照計(`tests/test_events.py` 的 `CustomGroupsTest`:正例、反例、單向、不受抑制的群組照計;新庫 #115)
- [x] `watchlistMeta` 帶前端需要的群組欄位;前端群組名稱、KPI 標籤、子產業標籤全部讀它(`watchlistMeta` 帶 id、kpiKey、zh、en、subsectors、companies;群組名稱與 KPI 標籤已讀它,子產業標籤的前端顯示由第 10 張第 1 項涵蓋,新庫 #118 已完成;新庫 #115)
- [x] 監控名單檔與比對邏輯檔列入判定層檔案清單,改動它們的 PR 須附三節與回放差異筆數(決議 M2-Q5)(`JUDGMENT_FILES` 加入 `collector/watchlist.json`、`collector/watchlist.py`,`tests/test_pr_body_check.py` 涵蓋,SPEC §6.13 同步;KPI 差異的 CI 核對另見第 20 張;新庫 #115)
- [x] 預設三群組資料集的 KPI 與第 07 張的結果相同(泛化不改變預設行為)(`collector.replay --archive docs/data/archive --base-ref origin/main`:回放差異筆數 0、KPI 差異 0;新庫 #115)
