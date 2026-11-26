# 07: 監控名單載入、公司比對、標籤、受害歸屬與宣稱判定

**What to build:** 載入單一份監控名單(M1 使用靜態的預設資料集;可設定的群組屬 M2),依既有比對規則辨識公司(名稱、中英別名、`zh_exclude`、官方網域、`victim_aliases`;`victim_aliases` 不得用於新聞全文比對)。在此之上實作標籤(§6.1)、受害歸屬(§6.2:只認標題點名,leak-site 只看 `victimName`,簡介不用於比對)與宣稱判定(§6.3:`leak_claim`、媒體轉述宣稱、宣稱身分)。宣稱身分的正規化必須與個資遮蔽使用同一個正規化函式,避免同一宣稱因遮蔽前後產生兩個 id(決議 N-7)。規格依據:§5.8、§6.1~6.3、`INV-12`。

**Blocked by:** 04(宣告式規則表骨架、rulesVersion 與黃金檔驅動測試框架)

**Status:** done

- [x] 同一輪只有一份監控名單,收集器預先過濾與判定共用同一物件(新庫 #33;`tests/test_judgment.py` `ContextTest.test_a_round_has_exactly_one_watchlist_shared_by_prefilter_and_judgment`;主流程層見 `tests/test_pipeline.py` `test_collector_prefilter_and_judgment_share_one_watchlist`)
- [x] 『Foxconn hit by ransomware』摘要順帶提及 Quanta 時,只歸給 Foxconn(`AC-R13`)(`AttributionTest.test_summary_mention_is_not_the_victim_ac_r13`:`victim_companies` 只有 foxconn)
- [x] Ransomware.live 貼文簡介列出別家公司時,簡介不用於比對(`AC-R14`);`victimName` 空白時只看標題(`AttributionTest.test_leak_site_description_never_matches_ac_r14`、`test_blank_victim_name_looks_only_at_the_title`)
- [x] 媒體轉述宣稱(標題含宣稱措辭且無受害者證實措辭)被辨識,但不構成獨立確認(`AC-R11`)(`ClaimJudgmentTest.test_media_claim_is_recognised_ac_r11`、`test_media_claim_is_not_an_independent_confirmation`;`tests/test_claims.py` `LeakClaimTest.test_a_news_claim_is_recognised_but_is_not_an_independent_confirmation`)
- [x] 宣稱身分只看(正規化集團名,正規化受害者名);`Storm` 與 `storm`、`incransom` 與 `inc ransom` 得到同一個身分(`tests/test_claims.py` `ClaimIdentityTest.test_group_spelling_variants_share_one_id`;`tests/test_judgment.py` `ClaimJudgmentTest.test_claim_identity_ignores_group_spelling`)
- [x] 宣稱身分的正規化與個資遮蔽共用同一函式,有測試鎖住兩者一致(`tests/test_claims.py` `SharedNormalizationWithMaskingTest` 的 `test_the_victim_key_is_the_mask_itself`、`test_same_mask_if_and_only_if_same_claim_id`、`test_normalization_function_is_the_one_masking_uses`)
- [x] 規則表(第 4 張)與黃金檔同步更新,`rulesVersion` 遞增(**不適用**:#33 沒有動規則表與黃金檔,提交訊息寫明不遞增 `rulesVersion`;用到監控名單的規則列由 #37、#38 加入,當時已同步黃金檔(`rulesVersion` 2026-11-02b、2026-11-02c))
