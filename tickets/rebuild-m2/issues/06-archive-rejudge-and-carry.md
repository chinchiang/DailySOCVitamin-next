# 06: 封存重判與監控名單廠商漏洞的延續

**What to build:** 規則或名單改變後,過去的判定要跟著更新:每輪重判封存中 120 天內的項目並寫回封存;監控名單廠商的漏洞即使來源本輪沒列出,也自封存延續 30 天(延續前先重判);受害公司的歸屬也在重判時更新。暗網項目沿用封存的 `matchedCompanies`。規格依據:§7.2、§6.11、AC-R13、INV-12(歷史受害公司重判,M1 延後的部分)。

**Blocked by:** 03(月封存)

**Status:** done

- [x] 改了判定規則後跑一輪,封存中 120 天內受影響的項目判定欄位被更新;超過 120 天的不動(AC-R13)(新庫 #109(`766decc`):`collector/rejudge.py` `archive` 對項目日期在現在往回 120 天內、不在本輪、欄位完整的封存紀錄重判(先剝衍生標籤),`record` 只回寫判定欄位(`srcHealth` 保留、`admiraltyBasis` 等級變才換、空值與標籤順序不算改變,決議 R3);`tests/test_rejudge.py` `ArchiveTest` 120 天邊界剛好在內與差一秒在外、本輪 id 與殘缺紀錄不動;`tests/test_pipeline.py` `RejudgeRoundTest` 舊判定改寫、邊界外不動、沒變的月份不改寫;規則表新增 `carryDays` 後 `RULES_VERSION` 2026-11-19c;變異 `rejudge.py` 41、`pipeline.py` 6 殺 0 存活。正式環境:資料 PR #110 的 2026-11 封存 226 筆非本輪紀錄中 4 筆依現行規則改判(佐證 2 → D3),2026-09、2026-10 沒有非本輪紀錄被改寫)
- [x] 監控名單廠商的漏洞本輪來源沒列出時,自封存延續到顯示清單,滿 30 天後不再延續;延續前先重判(§6.11)(新庫 #109:`rejudge.carried` 候選為封存 ∪ 上一輪(上一輪優先)、不在本輪、30 天內(`PARAMS["carryDays"]`,SPEC 附錄 E/B 同步,決議 R7),先以另一本確認清單重判篩選、加回者再以本輪的判定重判,`isNew` 為 False;`CarriedTest`、`RejudgeRoundTest` 延續 30 天且 ONGOING、滿 30 天消失、只有加回者的確認命中計入本輪。正式環境:#110 時清單與封存裡沒有監控名單廠商的漏洞,尚無延續實例)
- [x] 名單新增一家公司後,封存中提及它的項目在重判後帶上新的受害公司歸屬(INV-12 延後部分)(新庫 #109:`RecordTest`、`RejudgeRoundTest` 名單新增公司後,封存中提及它的紀錄重判後帶上受害公司與產業別;受害公司只認標題點名(INV-12,沿用 `judgment.attribute_companies`))
- [x] 暗網項目重判時沿用封存的 `matchedCompanies`(§7.2)(新庫 #109:`judge_chain.judge_item` 新增 `keep_attribution`,暗網紀錄沿用封存的 `matchedCompanies`、`sectors`,其餘照常重算(決議 R6);新庫 #111:資料 PR #110 發現遮罩後無從重算的關鍵字標籤會被剝掉,改為一併沿用 `taiwan`、`msft`、`ot`(SPEC §7.2 同步),已剝掉的 1 筆從 #109 合併時的版本補回;`RecordTest`、`tests/test_judge_chain.py`、`RejudgeRoundTest` 暗網紀錄一輪後仍保留受害公司)
- [x] 回放差異報告會列出被改寫的封存項目(§6.13 第 715 行;第 16 張完成後補整合測試)(新庫 #113(`561a175`):封存模式 `--archive` 以各版的 `rejudge.record` 重判,改一條規則後,會被改寫的封存紀錄逐筆列出並帶 `transitionStatus`;`tests/test_replay.py` `ReplayArchiveTest.test_records_a_rule_change_would_rewrite_are_listed_with_their_transition`(epss-high:P2 → P3、ONGOING → DE-ESCALATED)、命令列 `test_archive_mode_lists_rewritten_records_and_is_byte_identical_across_runs`)
