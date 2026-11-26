# 08: M0 驗收彙整

**What to build:** 逐項核對 M0 的完成標準,並為每一項留下可回查的證據,作為進入 M1 的關卡。規格依據:§15.1 M0 列的完成標準、§15.3「動工時須驗證的前提」。

**Blocked by:** 01(空站台上線)、02(拉取請求驗證骨架與 main 規則集)、03(供應鏈與機密防護)、04(個資遮蔽模組與單一寫檔出口)、05(公開守門最小版)、06(發布器介面與端到端空流程)、07(外部存活監控接上)

**Status:** done

- [x] 儲存庫為 Private、公開站台可存取;附指令輸出或連結作為證據(新庫 `reports/m0-acceptance.md` §3.1;新庫 #16)
- [x] 空內容可通過守門並部署;附成功執行的連結(新庫 `reports/m0-acceptance.md` §3.2)
- [x] `INV-43` 儲存庫 Private,`Pages` 來源是 `Actions`:證據已附(新庫 `reports/m0-acceptance.md` §3.1)
- [x] `INV-44` 個資遮蔽先於任何資料寫入:附測試輸出(新庫 `reports/m0-acceptance.md` §3.3)
- [x] `INV-45` `main` 不得直推、合併前驗證必須通過:附被拒絕的直推紀錄(新庫 `reports/m0-acceptance.md` §3.4;新庫 `reports/evidence/inv45-direct-push-probe.md`)
- [x] `INV-47` 金鑰不出現在日誌、命令列或網址:附檢查規則與一次日誌抽查(新庫 `reports/m0-acceptance.md` §3.5)
- [x] `INV-49` 部署 job 權限僅限三項,不持有跨儲存庫憑證:附權限宣告(新庫 `reports/m0-acceptance.md` §3.6)
- [x] `INV-53` 拉取請求驗證不使用機密:附工作流程宣告(新庫 `reports/m0-acceptance.md` §3.7)
- [x] 規格書 §15.3 的 M0 驗證前提全部勾選:方案可從私有庫發布公開 `Pages`、`healthchecks.io` 帳號與 check 已建立(私有庫發布公開 Pages:新庫 `reports/m0-acceptance.md` §3.1、§3.8;healthchecks.io 帳號與 check 已建立:M0 取證時記為「部分通過」,之後由擁有者確認,見第 07 張第 1 項。通知功能的驗證是第 07 張第 7 項,延後到 M3)
- [x] 整理一份 M0 完成報告,列出遺留問題;沒有遺留問題時明寫「無」(新庫 `reports/m0-acceptance.md`,遺留問題 12 項;新庫 `reports/m1-acceptance.md` §7 逐項給出結論;新庫 #16、#17、#19、#23、#24)
