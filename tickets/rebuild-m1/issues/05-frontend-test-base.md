# 05: 前端測試基礎

**What to build:** 前端測試只用 `Node` 內建模組:語法檢查(`node --check`),以及不需要瀏覽器的繪製煙霧測試座,能以固定資料繪製頁面並檢查輸出。惡意字串(`<script>`、引號、`javascript:` 網址)必須先跳脫才進 DOM。規格依據:§9 `F-9`、`AC-Z02`、`AC-F01`。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 測試座能以固定資料繪製一個頁面並斷言輸出,不需要網路或瀏覽器(新庫 #28;`tests/frontend/render_smoke.test.js`「固定資料繪製頁面:結構與文字」;重寫後的 `docs/app.js` 另由 `tests/frontend/tabs.test.js`「renderView:每個分頁以固定資料繪製都安全、不空殼(AC-F02)」涵蓋)
- [x] 資料欄位含 `<script>`、引號、`javascript:` 網址時,輸出已跳脫,且測試證明未跳脫的版本會失敗(`AC-F01`)(`render_smoke.test.js`「跳脫:每個惡意字串放進每個欄位…」、「跳脫:網址欄位的危險協定被改成 #…」、「未跳脫的版本會讓同一組斷言失敗(AC-F01)」)
- [x] 專案沒有 `package.json` 相依,前端測試只用 `Node` 內建模組(`AC-Z02`)(`tests/test_frontend.py` `ZeroDependencyTest.test_no_package_manifests`、`test_js_imports_only_builtins_or_relative`、`test_import_detector_catches_packages`、`test_no_node_modules_directory`)
- [x] `node --check` 納入拉取請求驗證(`tests/test_frontend.py` `SyntaxCheckTest.test_all_js_files_pass_node_check`、`test_check_actually_detects_syntax_errors`;CI 經 `validate-methodology.yml` 的 `unittest discover` 執行,`NodePresentTest.test_node_is_installed` 防止沒有 Node 時被略過)
