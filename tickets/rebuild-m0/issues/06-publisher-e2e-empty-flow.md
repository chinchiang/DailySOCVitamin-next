# 06: 發布器介面與端到端空流程

**What to build:** 發布層對外只暴露一個動作:「把守門通過的發布樹交給發布器」,現行實作是 `pages-artifact`,判定層與收集層不得知道發布方式(這就是日後拆庫的接縫)。端到端流程:取 `main` 最新內容 → 公開守門 → 確認部署包內容等於守門通過的樹 → 部署 → 部署後確認公開站台 `latest.json` 的 `generatedAt` 等於剛部署的那一份。內容是一份空的 `latest.json`(含 `schemaVersion` 與 `generatedAt`)。規格依據:§3.5 R-1–R-4、§7.4、§10.1 檢查 5、§12.3 `INV-46`、`INV-51`、`INV-54`。

**Blocked by:** 03(供應鏈與機密防護)、04(個資遮蔽模組與單一寫檔出口)、05(公開守門最小版)

**Status:** done

- [x] 發布層只有一個對外動作,現行實作 `pages-artifact`;判定層與收集層的程式不引用部署細節(`tests/test_publisher.py` `test_only_one_public_action`、`LayeringTest`;新庫 #13)
- [x] 流程每次都從 `main` 取最新內容再守門,不沿用先前步驟的產物(`INV-46`)(`tests/test_deploy_workflow.py` `test_checkout_must_pin_main`、`test_gate_step_cannot_be_removed`)
- [x] 上傳部署包前列出其內容,並確認逐檔等於守門通過的樹,不同則不上傳(`AC-G10`)(`tests/test_publisher.py` `VerifyStagedArtifactTest`;`tests/test_deploy_workflow.py` `test_pre_upload_verification_cannot_be_removed`)
- [x] 部署包只含 `docs/` 發布樹,沒有工作流程檔、原始碼、測試或私有狀態(`AC-G02`、`INV-51`)(`tests/test_deploy_workflow.py` `ArtifactScopeTest`、`test_artifact_path_must_be_the_staged_dir`;新庫 `reports/m0-acceptance.md` §3.1:`/SPEC.md` 等六個路徑皆 404)
- [x] 部署後取公開站台的 `latest.json`,`generatedAt` 與剛部署者一致;最多等 10 分鐘,逾時只警示、不使 job 失敗(`AC-G12`)(`tests/test_publisher.py` `AwaitLiveTest`、`test_cli_timeout_is_warning_only_and_exit_zero`;run `41275764956` 的 `verify` 輸出「部署後核對通過」)
- [x] 驗證:空內容通過守門並成功部署(新庫 `reports/m0-acceptance.md` §3.2:三次部署皆 success)
- [x] 驗證:故意放入含 `TLP:AMBER` 字樣的檔案時,守門失敗、不部署、站台維持上一份(`tests/test_publisher.py` `test_stage_fails_on_tlp_amber_and_produces_nothing`;線上實證在 M1:新庫 `reports/m1-acceptance.md` §4.3 探針階段 D)
- [x] 驗證:模擬部署失敗時,不影響資料提交,下一輪可重新部署完整樹(`INV-54`)(`tests/test_publisher.py` `DeliveryFailureTest`;線上實例:2026-11-14 部署 `43536035729` 失敗,資料 PR 照常合併、下一輪部署完整樹蓋過,見新庫 `reports/m1-acceptance.md` §7 L-04 (2))
- [x] 部署 job 的權限僅有 `contents: read`、`pages: write`、`id-token: write`(`INV-49`)(新庫 `reports/m0-acceptance.md` §3.6;`tests/test_deploy_workflow.py` `test_extra_permission`)
