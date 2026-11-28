# 02: 預重構:寫檔出口支援封存與歷史

**What to build:** 封存與歷史也必須經唯一的寫檔出口寫出,遮蔽先於寫入(第 21 張的不變式)。目前出口只遮蔽「項目清單」:舊系統的月封存是 `{id: 項目}` 字典,歷史的事件也帶 `title`、`companies`,兩者都會繞過遮蔽;保留天數也需要一個經守門的刪檔出口。本票擴充出口,**現有輸出不變**。規格依據:§5 開頭(原子寫入)、§5.1、§10.1、INV-31 的保留語意。

**Blocked by:** 無(可立即開始)

**Status:** done

- [x] 以 id 為鍵的項目字典與歷史事件,寫出前都經同一套遮蔽;測試以含個資樣式的固定資料證明遮蔽後才落地(新庫 #100:`KeyedItemsTest` 月封存與歷史的字典遮蔽;新庫 #106(`a06bfef`):歷史事件改以遮蔽後的項目建立(第 07 張決議 K1),`tests/test_events.py` `UpdateTest` 含 email 與受害者名稱的暗網事件落地前已遮蔽,`KpiRoundTest` 寫出的歷史檔沒有受害者名稱、通過公開守門)
- [x] 刪檔只經寫檔出口,且只能刪公開守門允許路徑內的檔案;越界路徑被拒(新庫 #100(`bafe3c5`):`write_gate.remove_public_file(rel, docs)` 只允許 `data/archive/YYYY-MM.json`、`data/preempt/YYYY-MM-DD.json`(比 G1 允許路徑窄,擁有者決定);`RemovePublicFileTest` 13 種其他路徑(`..`、絕對路徑、全形數字、符號連結越界、`docs/` 以外)一律 `ValueError` 且檔案都還在;`SingleExitTest` 偵測器加上 `unlink`、`remove`、`rmtree`、`rmdir`,現有 7 處用法逐條白名單;變異 `remove-any-path`、`no-ascii`、`no-symlink-check` 等殺死)
- [x] 寫入仍是原子寫入(先寫暫存檔再改名);寫到一半失敗不留下半份檔案(新庫 #100:`test_a_failed_replace_keeps_the_existing_file_and_leaves_no_temp_file`:`os.replace` 拋 `OSError` 時既有檔不變、目錄只剩原檔;防護型測試,`no-temp-cleanup` 變異確認有效)
- [x] 現有 `latest.json`、`run-status.json` 等輸出位元組相同(新庫 #100:特徵比對同一組固定輸入連跑三輪,每輪 `latest.json`、`run-status.json` 與合併前 `main` 相同;清單形式行為不變、現有測試全過;回放 `回放差異筆數:0`)
