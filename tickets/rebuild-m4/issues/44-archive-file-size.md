# 44:月封存檔的大小(12 月已超過規格的容量假設)

**What to build:** 月封存檔沒有任何大小或筆數的上限與告警,實際規模已超過規格的假設:SPEC §14 的容量假設是「封存單月檔可達約 1,800 筆」,`docs/data/archive/2026-12.json` 在 2026-12-30 08:44 是 3,011 筆、6.9 MB(gzip 後約 0.4 MB),而且月份還沒結束(12-05 1.4 MB、12-10 2.6、12-15 3.3、12-20 5.2、12-25 6.2,約每天 0.2 MB)。11 月是 975 筆、2.2 MB(新庫 11 月中才開始收)。影響有三:(1) 讀者開「封存」頁要整月一次載入並解析;(2) 這個檔每輪整份重寫、一天兩次進版本庫,歷史會跟著膨脹;(3) 沒有人會在它逼近 GitHub 的單檔限制(50 MB 警告、100 MB 拒收)或拖慢部署之前收到通知。要先決定規模的上限與超過時怎麼辦,再讓它看得見。規格依據:§14 容量、§15.2 規模假設(「重新檢視月封存檔大小」)、§9.1 封存頁、INV-24(封存用完整清單)。

**Blocked by:** (A) 已完成(#340);(B)～(E) 待擁有者裁示

**Status:** ready-for-agent

- [ ] 盤點(寫進 `.scratch/m4-44/inventory.md`):各月封存的筆數、位元組、gzip 後大小;依來源與欄位的佔比;每輪 `2026-12.json` 的差異大小與版本庫的成長(完整複製後量 `.git`,開發環境是淺層複製、量不到);封存頁實際的載入與解析時間;讀封存的模組清單(`archive.py`、`replay.py`、`rejudge.py`、`rule_discipline.py`、`id_migration.py`、`darkweb_cross.py`、`public_gate.py`、`commit_guard.py` 等)各自一次讀幾個月。已知(12 月檔):`ransomlook` 1,622 筆 2.5 MB、`ransomware_live` 720 筆 1.1 MB,兩者合計佔筆數 78%;欄位以 `admiraltyBasis`(0.67 MB)、`transition`(0.43)、`assessment`(0.37)、`sources`(0.34)最大;檔案是縮排格式,改成緊湊格式是 4.6 MB(少三分之一)(待補:依來源與欄位的佔比沿用票上數字、沒有重量;手機與慢速網路的載入時間沒量;舊庫同名檔沒重查,見新庫 #340)
- [x] 做法給擁有者裁示(寫進 `.scratch/m4-44/decisions.md`)。候選(可併用):(A) 只加量測與告警——每輪把各月封存的筆數與位元組寫進診斷檔,超過門檻時看門狗發 `data-quality`;門檻進 `rules_table.PARAMS`。(B) 封存檔改緊湊格式(不縮排):省三分之一,但每輪的差異變成整行、審查資料 PR 時看不出改了什麼。(C) 封存的項目不存每輪可重算的衍生欄位(`admiraltyBasis`、`assessment` 等),讀的時候重算:省得多,但封存不再是「當時判定的紀錄」,回放與重新判定的基準要重新定義。(D) 月檔再切(半月或依來源分檔),封存頁分段載入:前端、索引、所有讀封存的模組都要動。(E) 勒索聚合器的宣稱另訂較短的封存保留或只存彙總。建議先做 (A),並把 §14 的容量假設改成實測值;(B)～(E) 等量測有了數字再決定 — 2026-12-31 裁示先做 (A),D1～D10 全部照建議(#340)
- [x] 規格:§14 的「約 1,800 筆」改為實測並寫明上限與超過時的行為;§15.2 的規模假設同步;選 (A) 時 §11 `data-quality` 的條件加一項、附錄 E 的 `params` 同步(黃金檔內容有變就依 AC-C08 遞增 `RULES_VERSION` 並貼回附錄 E) — §14、§15.2、§11、§5.1、附錄 B、附錄 E、AC-O11～O13;`RULES_VERSION` 改為 `2026-12-31`(#340)
- [x] 選 (A) 時:診斷檔有各月的筆數與位元組(測試);超過門檻有警示、未超過沒有(邊界測試);警示不影響收集與發布(只是 `data-quality`) — `ArchiveRoundTest.test_the_diagnostics_list_every_month_file_with_its_real_size`、`test_a_month_exactly_at_the_limit_does_not_warn`、`test_a_month_over_the_limit_warns_in_public_and_the_round_goes_on`、`SizeWarningsTest.test_warns_only_strictly_above_the_limit`、`test_archive_size_warning_is_a_quality_problem`(#340)
- [ ] 選 (B)～(E) 任一項時:既有封存的遷移(一次性、可重跑、經 `write_gate`);`archive/index.json` 的 `count` 與實際一致;封存頁、回放、重新判定、id 遷移讀新格式的測試;INV-24(完整清單)與 INV-25(`NEW` 的已知集合)不變(未做:(B)～(E) 待量測有數字後由擁有者裁示)
- [x] `JUDGMENT_FILES`:改到清單內的檔案時,說明內文附三節與兩行計數 — 說明內文有三節與兩行計數,回放差異筆數 0、KPI 差異 0(#340)
- [x] 變異驗證 — 39 個全部殺死(#340)
- [x] 線上:合併後第一輪,診斷檔有各月封存的大小,數字與 `docs/data/archive/` 的實際檔案相符 — 2026-12-31 19:29 那一輪(`094bec3`):四個月的位元組與實際檔案相符,合計 9,450,222;筆數與 `index.json` 相符
