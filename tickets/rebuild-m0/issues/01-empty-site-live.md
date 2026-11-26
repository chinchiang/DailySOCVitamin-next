# 01: 空站台上線(追蹤彈)

**What to build:** 新建私有儲存庫 `DailySOCVitamin-next`,讓一個佔位首頁經 `Actions` 部署包(artifact)上線成公開的 `Pages` 站台。這張票同時證明「私有庫能發布公開 `Pages`」在你的帳號方案可行,它是整個重製計畫最大的未知,所以排第一。規格依據:§3.5、§10.2、§15.1 M0、§15.3「動工時須驗證的前提」。

前置(已滿足):規格書 0.7 版已合併進原儲存庫 `main`(拉取請求 `#124`),新庫的第一個提交以該版本為準。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 新儲存庫 `DailySOCVitamin-next` 已建立,可見性為 Private(新庫 `reports/m0-acceptance.md` §3.1:`private: true`、`visibility: private`;新庫 #5)
- [x] 第一個提交包含規格書 0.7 版,內容與原儲存庫 `main` 上的版本逐字相同(新庫第一個提交 `7959236` 的 `SPEC.md` 與舊庫 `18c59c6`(#124)的 `SPEC.md` SHA-256 相同,2026-11-23 比對)
- [x] `Pages` 的來源設定為 `Actions`(不是分支)(新庫 `reports/m0-acceptance.md` §3.1:`build_type: workflow`)
- [x] 一個佔位首頁經部署工作流程上線;未登入的瀏覽器(或不帶憑證的 `curl`)可取得該首頁(新庫 `reports/m0-acceptance.md` §3.1:不帶憑證取 `/`、`/index.html`、`/data/latest.json` 皆 200;新庫 #5)
- [x] 部署工作流程的權限僅有 `contents: read`、`pages: write`、`id-token: write`,沒有其他(`INV-49`)(新庫 `reports/m0-acceptance.md` §3.6;`tests/test_deploy_workflow.py` `test_extra_permission`、`test_missing_permission`)
- [x] 在儲存庫維持 Private 的狀態下,公開站台可正常存取,並把這個結果記在票上,作為「方案可行」的證據(新庫 `reports/m0-acceptance.md` §3.1、§3.8:私有庫、Pages 來源為 Actions、站台公開可讀三者同時成立,已實際部署三次)
- [x] 若方案不支援私有庫發布公開 `Pages`:停止後續票,改啟用規格書 §3.5 的「日後拆庫的接縫」,並回報(不適用:方案支援,見上一項;拆庫接縫未啟用)
