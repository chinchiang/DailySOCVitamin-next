# 22: 暗網項目網址改白名單

**What to build:** 寫檔出口對暗網項目的網址遮蔽只認 `https://www.ransomware.live/id/` 這一種前綴(`collector/pii.py` 的 `_mask_urls`),而 `ransomware_live` 的項目網址直接採用 API 的 `url` 欄位(`collector/ransomware_live.py` 的 `build_item`)。來源改成不帶 `www`、`http`、大寫或子網域的逐筆網址,或直接給受害者官網、`.onion` 貼文網址時,受害者名稱會隨網址落地並公開(逐筆網址是 `base64(受害者名稱@集團)`),公開守門也不檢查網址;發布後不可逆(R-5)。改為白名單:暗網項目只留聚合器的通用網址(`https://www.ransomware.live`、`https://www.ransomlook.io/recent`),公開守門以同一份規則再查一次。去重併入的新聞連結,以及只帶 `darkweb` 標籤的新聞卡自己的網址不動。`collector/pii.py` 是否列入判定層清單(`JUDGMENT_FILES`)不在本票。規格依據:§10.3、§10.1、AC-P10、R-5。來源:2026-11-23 全庫審視(當時線上 60 筆暗網項目的網址都已是通用網址,沒有外洩)。

**Blocked by:** 無

**Status:** done

- [x] 指向聚合器的網址不論寫法(少了 `www`、`http`、大小寫、子網域、被別的網站包一層)一律換成該聚合器的通用網址;主要來源是聚合器的項目,`url` 是受害者官網或 `.onion` 時也換成通用網址;已是通用網址者不變(冪等)(`tests/test_pii_masking.py` `DarkwebUrlAllowlistTest`:`test_every_spelling_of_a_per_claim_page_becomes_the_home_page`、`test_a_url_that_is_not_the_aggregators_becomes_the_sources_generic_url`、`test_the_generic_urls_stay_as_they_are`、`test_the_aggregator_is_recognised_from_the_url_itself_whatever_the_case_and_whoever_the_main_source_is`;新庫 #137)
- [x] 來源清單的條目同樣處理(網址指向聚合器,或條目名稱就是聚合器);去重併入的新聞連結與只帶 `darkweb` 標籤的新聞卡自己的網址不動(`DarkwebUrlAllowlistTest`:`test_source_entries_that_point_at_an_aggregator_get_its_generic_url`、`test_a_news_card_that_only_carries_the_darkweb_tag_keeps_its_own_link`;新庫 #137)
- [x] 公開守門新增檢查(§10.1 檢查 6、`G6`):`docs/` 的 JSON 裡,暗網項目帶著白名單以外的網址即失敗;規則與寫檔出口同一份;失敗訊息只列路徑與筆數,不印網址(`tests/test_public_gate.py` `G6DarkwebUrlTest` 四個測試與 `ScriptModeTest`;另修正 `pii.is_darkweb_item` 對非容器 `tags` 拋例外;新庫 #137)
- [x] 整輪測試:來源給不帶 `www` 的逐筆網址與受害者官網時,任何落地檔案都找不到,且守門通過;已提交的 `latest.json` 與月封存通過新檢查(`tests/test_pipeline.py` `test_whatever_url_the_aggregator_gives_for_a_claim_only_its_home_page_lands`、`tests/test_write_gate.py` `test_a_per_claim_url_never_lands_whatever_its_spelling`;已提交資料由 `tests/test_public_gate.py` `test_real_repository_passes` 涵蓋;新庫 #137)
- [x] SPEC §10.1、§10.3、AC-P10 同步(§10.1 檢查表第 6 列、「檢查 1–4」改為「檢查 1–4、6」;`publisher/__init__.py` 與 `deploy-pages.yml` 註解裡的「檢查 1–4」未同步,改它們會觸發部署;新庫 #137)
- [x] 變異驗證:拿掉白名單或守門檢查時新測試變紅(`pii.py` 21、`public_gate.py` 7,共 28 個全殺;新庫 #137)
