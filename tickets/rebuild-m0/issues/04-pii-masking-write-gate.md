# 04: 個資遮蔽模組與單一寫檔出口

**What to build:** 暗網項目中的 email、電話、內部主機名、私有 IP 與受害者名稱,在寫入任何檔案之前就先被遮蔽,遮罩帶原值的短雜湊,使兩個勒索聚合器對同一宣稱仍可交叉比對。專案內寫入公開資料的**唯一出口**一律先經遮蔽;遮蔽失敗時,該項目不得進入任何會被提交或發布的檔案。已發布的內容視為不可逆地公開,所以這張票必須在任何資料寫入之前完成。規格依據:§10.3、§12.3 `INV-44`、§12.5 `INV-70`。

**Blocked by:** 02(拉取請求驗證骨架與 main 規則集)

**Status:** done

- [x] email、電話、內部主機名(`.local`、`.lan`、`.internal`、`.corp` 等)、私有 IPv4、受害者名稱都會被遮蔽(`tests/test_pii_masking.py` `MaskKindsTest`、`VictimNameInOtherFieldsTest`;新庫 #7、#8)
- [x] 遮罩帶原值的短雜湊;同一個原值在不同來源得到相同遮罩(`AC-P01`)(同檔 `test_same_value_same_mask_across_sources`)
- [x] 專案內寫入公開資料的函式只有一個出口,且一律先遮蔽;測試證明含個資的輸入無法原樣落地(`tests/test_write_gate.py` `SingleExitTest.test_project_has_no_other_write_path`、`test_pii_cannot_land_verbatim`;新庫 #7)
- [x] 遮蔽過程拋出例外時,該項目被丟棄並計入警示,不寫入任何檔案(`AC-G09`)(同檔 `test_mask_failure_drops_item_and_reports`)
- [x] 日期、IP 版本號、非電話的數字串不被誤遮蔽(誤遮蔽測試)(`tests/test_pii_masking.py` `NoFalsePositiveTest`)
- [x] 只使用 Python 標準函式庫,專案內沒有相依宣告檔(`INV-70`)(`tests/test_write_gate.py` `StdlibOnlyTest`)
