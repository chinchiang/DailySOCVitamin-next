# 07: 事件分類與 KPI 計數

**What to build:** 總覽顯示 KPI:勒索外洩(`ransomLeak`)、未核實宣稱(`unverified`)與各群組事件數。事件資格只由 `event_kinds` 判定(單一判準);合格的事件記進歷史檔的 `events`;KPI 為 30 天視窗,同公司同類別 7 天內併為一件,未核實宣稱依「集團＋時間窗」判定同一宣稱;重判後不再是事件者自 `events` 移除。本票先以目前的固定三群組計(群組泛化在第 09 張)。規格依據:§6.8 第 1～6 步、§5.7、INV-28、AC-K01～K06、K08、K09;M1 延後的 INV-04、AC-R03、R04、R10、R24 的 KPI 部分。

**Blocked by:** 04(歷史檔與來源新鮮度遷移)

**Status:** done

- [x] `event_kinds` 是事件資格的唯一判準,KPI 與歷史事件都由它決定(INV-28)(新庫 #106(`a06bfef`):附錄 E `kpiClassification` 進規則表與黃金檔(`RULES_VERSION` 2026-11-19b),7 列探針與反例經 `events.classify`(`KpiClassificationSectionTest`);`events.update` 與 `events.count` 都只看 `event_kinds`;`collector/events.py` 變異 43 殺 0 存活)
- [x] AC-K01 同公司同類別 7 天內 3 則計 1 件;AC-K02、K09 間隔 8 日另計、7 日併件(新庫 #106:`tests/test_events.py` `CountTest` AC-K01、AC-K02/K09 從首則起算(7 日併、8 日另計)、依日期排序)
- [x] AC-K03 同一宣稱的 leak 卡與新聞卡,`unverified` 只計 1 件;AC-K04 兩個不同集團的宣稱計 2 件(新庫 #106:`CountTest` AC-K03(新聞認不出集團可併入)、AC-K04;只有產業命中、沒有監控公司的宣稱照 §6.8 字面各自計件,寫於 #106 合併風險)
- [x] AC-K05 只屬 big5 的事件不計入 ems;AC-K06 視窗外的舊報導不吃掉新件、未來日期不計(新庫 #106:`EventKindsTest` AC-K05(電子五哥事件的電子製造關鍵字被剔除);規則 7 照 SPEC 內文(決議 K3);`CountTest` AC-K06 窗口為臺北今天往回 29 天、先篩窗口再分群、未來日期不計)
- [x] AC-K08 重判後不成事件者自 `history.events` 移除;AC-R10 撤回確認後該事件不再留在 P0 的 KPI(新庫 #106:`UpdateTest` 重判後不成事件者移除、本輪沒出現的舊事件保留(封存重判屬第 06 張);`tests/test_pipeline.py` `KpiRoundTest` AC-R10 撤回確認後下一輪事件為 P1、只計 unverified)
- [x] INV-04、AC-R03、R04、R24 的 KPI 部分有測試(M1 報告附錄 A 列為延後的那幾項)(新庫 #106:`EventKindsTest` INV-04/AC-R03 單聚合器、AC-R04 雙聚合器 D3 都只計 unverified,AC-R24 VPN 遭駭計入且不標 vuln)
- [x] 歷史事件寫出時能被遮蔽辨識:建事件時保留 `pii.mask_item` 判斷暗網所需的欄位(`sourceKey`/`tags`),或以遮蔽後的項目建事件;測試以含個資樣式的暗網事件證明落地前已遮蔽(承接第 02 張第 1 項,見新庫 #100)(新庫 #106:採「以遮蔽後的項目建事件」(決議 K1):`events.record` 先經 `pii.mask_item` 再取標題;`UpdateTest` 含 email 與受害者名稱的暗網事件落地前已遮蔽;`KpiRoundTest` 寫出的歷史檔沒有受害者名稱、通過公開守門與契約)
- [x] `write_gate.screen()` 的預檢與寫出時的計數口徑一致:封存、歷史改走 `{id: 項目}` 字典後,`screen()` 也要吃字典(目前只吃清單),同一份資料預檢與寫出回報的筆數相同(見新庫 #100)(新庫 #106:`write_gate.screen` 吃 `{id: 項目}` 字典,`KeyedItemsTest` 預檢與寫出同一份字典的 `WriteReport` 相同;主流程的歷史事件由已預檢的項目建出,沒有另以字典呼叫 `screen()`,寫於 #106 合併風險)
- [x] 無日期項目的日期回填也查封存(SPEC §7.1 第 10 步「以先前已知日期回填」;舊系統以封存加上一輪項目回填):不在上一輪 `latest.json`、但已封存的無日期項目沿用封存紀錄的日期,不因每輪蓋上當下時間而無限期留在 KPI 時間窗(INV-27 的 KPI 部分;第 03 張決議 D7,見新庫 #101)(新庫 #106:`prepare_items` 也查合併前封存的日期,兩者取最早(`PrepareItemsTest`);`KpiRoundTest` 無日期事件來源失敗一輪後回來仍是第一輪日期)
- [x] 總覽顯示各 KPI 磚,標籤讀 `watchlistMeta`(不寫死群組名稱),整頁安全測試涵蓋(新庫 #107(`b765619`):總覽「近 30 天事件」勒索/外洩、未核實宣稱與名單各群組,標籤讀 `watchlistMeta`(以假群組證明不寫死)、中英字串、缺值顯示 —;`app.test.js` 整頁安全涵蓋 `kpis`、`watchlistMeta`、`kpiWindowDays`;前端變異 11 殺 0 存活;正式環境:#108 起 `latest.kpis` 有數字(unverified 1),`runs[-1].kpis` 一致)
