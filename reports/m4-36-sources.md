# M4-36 全來源健康與備援盤點

截至 ecb05f8，依最近 40 份 latest.json 提交，來源加入時間不同。空窗只統計 ok。備援欄為健康列明載「備援」的輪數。單一網址、非新聞 API 和衍生來源沿用專屬契約。

|來源|樣本|最新狀態|錯誤|原始零|有原始但留零|逾期|備援|新聞 RSS 網址數|
|---|---:|---|---:|---:|---:|---:|---:|---:|
| cisa_kev|40|ok|0|0|0|0|0|— |
| twcert|40|ok|0|0|0|0|0|— |
| nvd|40|ok|0|0|0|0|0|— |
| ransomware_live|40|ok|0|0|0|0|0|— |
| ransomlook|40|ok|0|0|0|0|0|— |
| twcert_news|40|ok|10|5|4|0|25|— |
| cisa_ics|40|ok|0|1|0|0|0|— |
| psirt_msrc|40|ok|0|0|6|0|0|— |
| psirt_fortinet|40|ok|0|18|0|0|0|— |
| euvd|40|ok|0|0|0|0|0|— |
| greynoise|40|unconfigured|0|0|0|0|0|— |
| news_bleeping|40|ok|0|0|0|0|0|1 |
| news_therecord|40|ok|0|0|19|0|0|1 |
| news_hackernews|40|ok|0|0|11|0|0|1 |
| news_securityweek|40|ok|0|0|5|0|0|2 |
| news_databreaches|40|ok|2|0|0|0|0|2 |
| news_csn|40|ok|0|0|8|0|0|3 |
| research_unit42|40|ok|0|0|0|0|0|1 |
| research_mandiant|40|ok|0|0|14|0|0|2 |
| ot_securityweek|40|ok|0|0|1|0|0|2 |
| ot_industrialcyber|40|ok|0|0|0|0|0|1 |
| cert_jpcert|40|ok|0|0|0|0|0|1 |
| cert_certeu|40|ok|2|0|10|0|0|1 |
| cert_nukib|40|ok|0|0|0|0|0|2 |
| cert_enisa|39|ok|0|0|0|0|0|1 |
| research_dragos|39|ok|0|0|13|0|0|1 |
| research_nozomi|39|ok|0|0|0|0|0|1 |
| research_sansics|39|ok|0|0|0|0|0|1 |
| research_team82|39|ok|0|39|0|7|0|2 |
| ot_darkreading|39|ok|0|0|0|0|0|1 |
| epss|40|ok|0|0|0|0|0|— |
| threatfox|40|unconfigured|0|0|0|0|0|— |
| otx|40|unconfigured|0|0|0|0|0|— |
| community|40|derived|0|0|0|0|0|— |

TWCERT 新聞 40 輪中錯誤 10 輪、出現備援備註 25 輪，應列為後續觀察重點。Fortinet 的 raw 僅計視窗內項目，18 輪為零不能推斷原始 feed 已停更。Team82 是這批健康列中實際發生長期逾期的鏡像來源。

多網址 RSS 共九個來源，含表內七個新聞來源、TWCERT 新聞、Fortinet。以暫存庫模擬原站空窗、第二網址空而第三網址可用、原站恢復與來源隔離。其他 API 未新增外部端點。此次為歷史與固定回應驗證，未對所有上游進行即時可用性探測。
