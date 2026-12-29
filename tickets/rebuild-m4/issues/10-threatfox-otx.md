# 10: 來源 `threatfox`、`otx`(IOC 彙總卡)

**What to build:** 需要金鑰(`ABUSECH_AUTH_KEY`、`OTX_API_KEY`;擁有者 2026-11-29 裁示申請)。每個來源每天產生**一張彙總卡**(標籤 `ioc`、`summary`,id 以日期固定),不逐筆列 IOC;資訊可信度固定 3。彙總卡帶 `iocStats{total, byType, c2HighConfidence}`:`c2HighConfidence` 只計 `botnet_cc` 且 `confidence_level ≥ 75`(`IOC_HIGH_CONFIDENCE`)。缺金鑰 → `unconfigured`。取代 `pipeline.FIXED_UNCONFIGURED` 裡這兩個佔位。規格依據:§4.2 T3、§4.3、AC-S06、AC-S15、決議 D-7。

**Blocked by:** 03;20(收集步驟取用來源金鑰);擁有者設定兩個金鑰

**Status:** ready-for-agent

- [ ] 盤點:以 ThreatFox、OTX 的**實際回應**建立固定資料(SPEC §15.3);需要金鑰才取得到的樣本由擁有者在本機取得後提供(原本的 Actions 探測 `probe-ioc-samples.yml` 已於第 39 張刪除:公開庫的 artifact 任何登入者都能下載),做法先給擁有者確認
- [ ] 缺金鑰 → `unconfigured`,其餘來源照常(AC-S06);金鑰不進日誌與任何輸出;跨來源重新導向不轉送認證標頭(AC-S07)
- [ ] `c2HighConfidence` 的邊界:`botnet_cc` 的 74 不計、75 與 90 計;`cc_skimming` 的 90 不計(AC-S15)
- [ ] 彙總卡的 id 以日期固定、同一天重跑不產生第二張
- [ ] 線上:金鑰設定後的下一輪,兩個來源由 `unconfigured` 變 `ok`,各有一張彙總卡
- [ ] `JUDGMENT_FILES`:新模組若被回放載入,加進清單或寫明豁免理由;改到清單內的檔案時說明內文附三節與兩行計數
- [ ] 變異驗證

**金鑰如何進收集步驟:已由第 20 張處理**(擁有者 2026-12-04 裁示白名單;PR #223)。收集步驟以步驟層級 `env:` 同名綁定 `ABUSECH_AUTH_KEY`、`OTX_API_KEY`(連同 `NVD_API_KEY`、`GREYNOISE_API_KEY`);名單的單一來源是 `collector/http_fetch.py` 的 `SOURCE_KEY_ENVS`,規則見 SPEC §4.3。新模組照 `nvd`、`greynoise` 以 `KEY_ENV` 常數讀取金鑰,並加進 `tests/test_collect_workflow.py` 的 `SourceKeysMatchSpecTest.test_the_modules_read_their_keys_under_whitelisted_names` 模組清單。
