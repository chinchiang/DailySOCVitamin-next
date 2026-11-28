# 19: 公開守門 G1 允許路徑只收半形數字

**What to build:** 公開守門 G1 的允許路徑(`collector/public_gate.py` 的 `ALLOWED_PATHS`)以 `\d` 比對月份與日期檔名,卻沒加 `re.ASCII`;Python 的 `\d` 預設也命中全形數字等 Unicode 數字,例如 `data/archive/２０２６-１１.json` 會被當成允許路徑放行。寫檔出口的刪檔樣式(`write_gate._REMOVABLE_PATHS`)在新庫 #100 已加 `re.ASCII`,G1 本身還沒有。本票讓 G1 只收半形數字。規格依據:§10.1(公開守門 G1)。

**Blocked by:** 無(可立即開始)

**Status:** done

- [x] 月封存、先制簡報每日檔的檔名含全形數字(或其他非 ASCII 數字)時,G1 回報違規;測試以資料表列出全形與其他 Unicode 數字的檔名(`tests/test_public_gate.py` `test_month_and_day_files_with_non_ascii_digits_fail`,10 筆;缺口在年份與日期個位數,#128)
- [x] 現有允許的檔名(半形數字的月份、日期檔,`index.json` 等)照舊通過;`python3 -B collector/public_gate.py` 對目前 `docs/` 結束碼 0(`test_allowed_paths_pass`、`test_real_repository_passes`,#128)
- [x] 加 `re.ASCII` 也會讓 `assets` 路徑段的 `\w` 只收 ASCII;先確認 `docs/assets/` 沒有非 ASCII 檔名,再決定整條加或只限數字部分,決定寫在程式說明裡(整條加;`ALLOWED_PATHS` 上方說明;`test_asset_names_with_non_ascii_characters_fail`,#128)
- [x] 變異驗證:拿掉 `re.ASCII` 時新測試變紅(`no-ascii` 被殺;另 `[0-9]` 改回 `\d` 的 2 個也被殺,#128)
