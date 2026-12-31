"""宣告式判定規則表骨架與 rulesVersion(SPEC §6.13、附錄 E、INV-01、INV-71;只用標準函式庫)。

規則以資料表定義(順序、`key`、代號、優先序、條件說明、`probe`),條件函式另掛在 `CONDITIONS`。
`serialize()` 把資料表轉成黃金檔 `tests/golden/rules-table.json` 的內容(不含函式);
`python -m collector.rules_table` 把它印到標準輸出,用來重新產生黃金檔。

**規則變更紀律**:任何改動規則表的票,必須在同一個拉取請求更新黃金檔並遞增 `RULES_VERSION`。
本檔目前只放「已實作」的規則,框架先跑起來;完整規則表在 M1 第 14 張收斂成規格附錄 E。
"""
import json
import math
import re
import sys

# `YYYY-MM-DD` 加可選字母(同日多次變更用 a、b…)。程式內版本必須等於黃金檔的 rulesVersion。
RULES_VERSION = "2026-12-31b"
SCHEMA_VERSION = 1

# 黃金檔頂層必須有的七節(AC-C07):§6.5、§6.4、§6.7、§6.6、§6.8、§6.9、§5.6
# `admiralty`、`assessment` 兩節是物件(同附錄 E),其餘節是清單。
SECTIONS = ("priorityRules", "admiralty", "assessment", "sop", "kpiClassification", "transition", "confirmation")

PROBE_NOTE = ("probe 為判定函式的輸入快照(欄位名同 §5.2);衍生量以直接注入的測試縫提供,使每列只受自己的條件影響。"
              "優先序規則列的預期輸出就是該列自己的 key、id、priority;negativeProbes 的預期輸出為 expectKey。")

# 規則用到的門檻與天數(附錄 E `params` 全部 13 項)。`kpiWindowDays`、`incidentMergeDays` 屬 M2 的 §6.8、§6.9,
# 這裡只記錄數值;確認清單的三個天數由 `collector/confirmations.py`、雙聚合器交叉的容差由
# `collector/darkweb_cross.py`、封存的保留天數由 `collector/archive.py`、§6.11 的延續天數由 `collector/rejudge.py`、
# §6.5.1 的翻轉門檻與天數由 `collector/kev_flags.py` 從這裡取值,不另寫一份。
PARAMS = {
    "epssHigh": 0.5,
    "cvssCritical": 9.0,
    "iocHighConfidence": 75,
    "iocC2ThreatTypes": ["botnet_cc"],
    "kpiWindowDays": 30,
    "incidentMergeDays": 7,
    "confirmationLookbackDays": 30,
    "confirmationReachDays": 14,
    "confirmationGroupReachDays": 45,
    "aggregatorDateToleranceDays": 2,
    "aggregatorVictimSubstringMinLen": 6,
    "eventRetentionDays": 120,
    "carryDays": 30,
    "kevFlipSuspect": 20,        # §6.5.1:單輪翻轉數嚴格大於此值視為數量異常(附錄 B KEV_FLIP_SUSPECT_THRESHOLD)
    "kevFlipDays": 60,           # §6.5.1:翻轉紀錄保留、舊條目補進的天數
    "siteStaleHours": 18,        # §11、INV-54:公開站台 generatedAt 超過這個小時數即告警(站台看門狗;第 07 張前端燈號同源)
    "minSourceRatio": 0.7,       # §11:可用來源(總數 − 未設定)中正常的比例低於此值即開 data-quality 單
    "actionsBudgetMinutes": 3000,  # 決議 N-4:連續 actionsWindowDays 天的 Actions 用量預算(分鐘;只算本庫)
    "actionsAlertMinutes": 2400,   # AC-O09:用量嚴格大於此值即開 data-quality 標籤的用量提醒單(預算的 80%)
    "actionsWindowDays": 30,       # 用量的滑動視窗天數
    "archiveMonthWarnBytes": 20_000_000,   # §11、§14:單一月封存檔的位元組嚴格大於此值即警示(`archive-size:`;M4 第 44 張)
    # 來源的時間視窗、數量上限與內容門檻(M3 第 15 張;原本寫死在各模組,黃金檔保護不到)
    "kevWindowDays": 60,           # §4.1:KEV 近期收錄的視窗(附錄 B KEV_WINDOW_DAYS)
    "ransomWindowDays": 14,        # 勒索受害者清單的視窗,兩個聚合器共用(附錄 B RANSOM_WINDOW_DAYS)
    "newsWindowDays": 4,           # 新聞/研究的預設視窗(附錄 B NEWS_WINDOW_DAYS)
    "twcertWindowDays": 7,         # §4.2:TWCERT 公告的視窗
    "twcertChannelCap": 20,        # §4.2:TWCERT 每個頻道的數量上限(過濾之後才套用)
    "cisaIcsWindowDays": 7,        # §4.2:CISA ICS 通告的視窗(M4 第 03 張;舊系統 14 天)
    "cisaIcsCap": 40,              # §4.2:CISA ICS 通告的數量上限(`CSAF_CAP`)
    "psirtWindowDays": 7,          # §4.2:廠商通告(MSRC、Fortinet)的視窗(M4 第 04 張;舊系統為新聞視窗 + 3)
    "psirtCap": 15,                # §4.2:廠商通告個別列出的上限(`PSIRT_CAP`);超過時另出一張彙總卡
    "nvdWindowDays": 3,            # §4.2:NVD 查「近幾天發布」的 CVE(M4 第 05 張;沿用舊系統)
    "nvdCap": 10,                  # §4.2:NVD 重大漏洞個別列出的上限;其餘只計入每日彙總卡
    "epssMinCoverage": 0.5,        # §4.2:EPSS 覆蓋率下限(`EPSS_MIN_COVERAGE`);低於它記為降級
    "euvdWindowDays": 21,          # §4.2:EUVD「已遭利用」的視窗,看遭利用日期(M4 第 07 張;舊系統看發布日)
    "darkwebDisplayLimit": 60,     # §5.3、§6.12:顯示清單的暗網項目上限(附錄 B DARKWEB_LIMIT)
    "sourceStaleDays": 30,         # §4.3:來源多久沒有新資料算「長期無新資料」的預設天數
    "shortSummaryMinChars": 10,    # §6.4:沒有網址且摘要短於此字數算內容不足
    # §4.3 S-10:各來源多久沒有新資料算異常(天);先看來源 key,再看類別,都沒有才用 sourceStaleDays
    "sourceStaleDaysByKey": {"cisa_kev": 1, "ransomware_live": 1, "ransomlook": 1, "epss": 1, "nvd": 2, "psirt_fortinet": 40},
    "sourceStaleDaysByCategory": {"filtered_news": 5, "mirror_research": 14},
    # §4.3 S-10(M4 第 40 張):列在這裡的類別另看「原始 feed 有沒有變」。原始內容在變時,要超過這個天數沒有新的保留內容
    # 才算異常(濾網可能壞了);原始內容超過 sourceStaleDaysByCategory 的天數沒變,照舊算異常(來源停了)
    "sourceQuietDaysByCategory": {"filtered_news": 30},
    # 各新聞來源的數量上限(過濾之後才套用);鍵必須與 news_rss.SOURCES 一一對應
    "newsSourceCaps": {"news_bleeping": 30, "news_therecord": 30, "news_hackernews": 30, "news_securityweek": 30, "news_databreaches": 20,
                       # M4 第 08 張:有官方 feed 的八個來源(§4.2;沿用舊系統)
                       "news_csn": 30, "research_unit42": 10, "research_mandiant": 10, "ot_securityweek": 8, "ot_industrialcyber": 8,
                       "cert_jpcert": 8, "cert_certeu": 8, "cert_nukib": 8,
                       # M4 第 09 張:只靠 Google News 鏡像的六個來源
                       "cert_enisa": 8, "research_dragos": 10, "research_nozomi": 8, "research_sansics": 6, "research_team82": 10,
                       "ot_darkreading": 8},
    # 視窗不是 `newsWindowDays` 的 RSS 來源(§4.2):CERT、研究與 OT 專區發布得慢,視窗較長
    "newsSourceWindowDays": {"research_unit42": 14, "research_mandiant": 14, "ot_securityweek": 14, "ot_industrialcyber": 14,
                             "cert_jpcert": 14, "cert_certeu": 14, "cert_nukib": 30,
                             "cert_enisa": 30, "research_dragos": 14, "research_nozomi": 30, "research_sansics": 30, "research_team82": 30,
                             "ot_darkreading": 14},
}

def _probe_row(order, key, rule_id, priority, when, spec_ref, probe, negatives=None, members=None, note=None):
    row = {"order": order, "key": key, "id": rule_id, "priority": priority, "when": when, "specRef": spec_ref,
           "probe": probe}
    if negatives:
        row["negativeProbes"] = [{"probe": p, "expectKey": k} for p, k in negatives]
    if members:
        row["memberProbes"] = members            # 同一列的其他成員(例如 tier 1、2),各自也必須落在這一列
    if note:
        row["note"] = note
    return row


_CONFIRMED_LEAK = {"leakClaim": True, "isVuln": False, "independentConfirmation": True, "matchedCompanies": ["c1"],
                   "tags": ["darkweb", "ransom"]}
_CONFIRMED_INCIDENT = {"leakClaim": False, "matchedCompanies": ["c1"], "tags": ["ransom"], "isVuln": False,
                       "independentConfirmation": True, "isIncident": True, "confidence": "confirmed"}
_WATCH_HIT = {"matchedCompanies": ["c1"], "isVuln": False, "confidence": "credible", "isIncident": True, "tags": []}

# 附錄 E `priorityRules` 的全部列(§6.5 #1~#14 與保底列)。
# 派生量(`leakClaim`、`isVuln`、`isIncident`)在探針裡直接注入,真實項目由 `collector/priority.py` 導出。
PRIORITY_RULES = [
    _probe_row(1, "P0-KEV-RANSOM", "R-KEV-RANSOM", "P0", "kev AND kevRansom", "6.5 #1",
               {"tags": ["kev"], "kevRansom": True},
               [({"tags": ["kev"], "kevRansom": False}, "P1-KEV"),
                ({"tags": [], "kevRansom": True}, "P3-RESEARCH")]),
    _probe_row(2, "P0-CONFIRMED-LEAKSITE", "R-WATCH-RANSOM-CONFIRMED", "P0",
               "leak_claim AND NOT is_vuln AND independently_confirmed", "6.5 #2a", {**_CONFIRMED_LEAK},
               [({**_CONFIRMED_LEAK, "independentConfirmation": False}, "P1-COMPANY-VERIFY"),
                ({**_CONFIRMED_LEAK, "isVuln": True, "tags": ["darkweb", "ransom", "vuln"]}, "P2-WATCH-VULN")]),
    _probe_row(3, "P1-COMPANY-VERIFY", "R-COMPANY-VERIFY", "P1",
               "leak_claim AND NOT is_vuln AND NOT independently_confirmed", "6.5 #2b",
               {**_CONFIRMED_LEAK, "independentConfirmation": False},
               [({**_CONFIRMED_LEAK, "independentConfirmation": False, "leakClaim": False}, "P3-RESEARCH")]),
    _probe_row(4, "P0-CONFIRMED-INCIDENT", "R-WATCH-RANSOM-CONFIRMED", "P0",
               "watch_hit AND ransomish AND NOT is_vuln AND independently_confirmed AND is_incident", "6.5 #3",
               {**_CONFIRMED_INCIDENT},
               [({**_CONFIRMED_INCIDENT, "isIncident": False}, "P3-RESEARCH"),
                ({**_CONFIRMED_INCIDENT, "independentConfirmation": False}, "P1-WATCH-HIT"),
                ({**_CONFIRMED_INCIDENT, "tags": []}, "P1-WATCH-HIT"),
                ({**_CONFIRMED_INCIDENT, "isVuln": True}, "P2-WATCH-VULN")]),
    _probe_row(5, "P1-KEV", "R-KEV", "P1", "kev", "6.5 #4", {"tags": ["kev"], "kevRansom": False},
               [({"tags": ["kev"], "kevRansom": True}, "P0-KEV-RANSOM")]),
    _probe_row(6, "P1-EXPLOITED", "R-EXPLOITED-AUTH", "P1", "exploited", "6.5 #5", {"tags": ["exploited"]},
               [({"tags": ["exploited", "kev"], "kevRansom": False}, "P1-KEV")]),
    _probe_row(7, "P1-WATCH-HIT", "R-WATCH-HIT", "P1",
               "watch_hit AND NOT is_vuln AND confidence IN (confirmed, credible) AND is_incident", "6.5 #6",
               {**_WATCH_HIT},
               [({**_WATCH_HIT, "isVuln": True}, "P2-WATCH-VULN"),
                ({**_WATCH_HIT, "confidence": "unverified"}, "P3-UNVERIFIED"),
                ({**_WATCH_HIT, "isIncident": False}, "P3-RESEARCH"),
                ({**_WATCH_HIT, "matchedCompanies": []}, "P3-RESEARCH")]),
    _probe_row(8, "P2-WATCH-VULN", "R-WATCH-VULN", "P2", "watch_hit AND is_vuln", "6.5 #7",
               {"matchedCompanies": ["c1"], "isVuln": True, "tags": ["vuln"]},
               [({"matchedCompanies": ["c1"], "isVuln": False, "confidence": "credible"}, "P3-RESEARCH"),
                ({"matchedCompanies": [], "isVuln": True, "tags": ["vuln"]}, "P3-RESEARCH")]),
    _probe_row(9, "P3-UNVERIFIED", "R-UNVERIFIED", "P3", "confidence = unverified", "6.5 #8",
               {"confidence": "unverified", "epss": 0.9},
               [({"confidence": "credible", "epss": 0.9}, "P2-EPSS-HIGH"),
                ({"confidence": "unverified", "epss": 0.9, "matchedCompanies": ["c1"], "isVuln": True}, "P2-WATCH-VULN")],
               note="刻意先於 R-EPSS-HIGH(決議 D-1);probe 的 epss=0.9 即鎖住這個順序"),
    _probe_row(10, "P2-EPSS-HIGH", "R-EPSS-HIGH", "P2", "epss >= params.epssHigh", "6.5 #9",
               {"confidence": "credible", "epss": 0.5},
               [({"confidence": "credible", "epss": 0.49}, "P3-RESEARCH"),
                ({"confidence": "credible", "epss": "0.9"}, "P3-RESEARCH")]),
    _probe_row(11, "P2-CVSS-EDGE", "R-CVSS-EDGE", "P2", "cvss >= params.cvssCritical AND edge_keywords hit", "6.5 #10",
               {"confidence": "credible", "cvss": 9.0, "edgeKeywordHit": True},
               [({"confidence": "credible", "cvss": 8.9, "edgeKeywordHit": True}, "P3-RESEARCH"),
                ({"confidence": "credible", "cvss": 9.0, "edgeKeywordHit": False}, "P3-RESEARCH")]),
    _probe_row(12, "P2-TVN-CRITICAL", "R-TVN-CRITICAL", "P2", "sourceKey = twcert AND is_vuln AND cvss >= params.cvssCritical",
               "6.5 #11",
               {"confidence": "confirmed", "sourceKey": "twcert", "isVuln": True, "cvss": 9.0, "tags": ["vuln"]},
               [({"confidence": "confirmed", "sourceKey": "twcert", "isVuln": True, "cvss": 8.9, "tags": ["vuln"]},
                 "P3-RESEARCH"),
                ({"confidence": "confirmed", "sourceKey": "news_bleeping", "isVuln": True, "cvss": 9.0, "tags": ["vuln"]},
                 "P3-RESEARCH"),
                ({"confidence": "confirmed", "sourceKey": "twcert", "isVuln": False, "cvss": 9.0}, "P3-RESEARCH")]),
    _probe_row(13, "P2-OT-ADVISORY", "R-OT-ADVISORY", "P2", "ot AND confidence = confirmed AND tier IN (1, 2, 4)",
               "6.5 #12", {"confidence": "confirmed", "tags": ["ot"], "tier": 4},
               [({"confidence": "confirmed", "tags": ["ot"], "tier": 3}, "P3-RESEARCH"),
                ({"confidence": "credible", "tags": ["ot"], "tier": 4}, "P3-RESEARCH")],
               members=[{"confidence": "confirmed", "tags": ["ot"], "tier": 1},
                        {"confidence": "confirmed", "tags": ["ot"], "tier": 2}]),
    _probe_row(14, "P2-TW-RANSOM", "R-TW-RANSOM-CONTEXT", "P2", "(taiwan_content OR sectors) AND ransomish", "6.5 #13",
               {"confidence": "credible", "tags": ["ransom"], "taiwanContent": True},
               [({"confidence": "credible", "tags": ["ransom"], "taiwanContent": False, "sectors": []}, "P3-RESEARCH"),
                ({"confidence": "credible", "tags": [], "taiwanContent": True}, "P3-RESEARCH")],
               members=[{"confidence": "credible", "tags": ["leak"], "sectors": ["g1"]}]),
    _probe_row(15, "P3-RESEARCH", "R-RESEARCH", "P3", "otherwise", "6.5 #14", {"confidence": "credible"},
               [({"tags": ["kev"]}, "P1-KEV")]),
]


# §6.4 Admiralty 評鑑(附錄 E `admiralty` 一節;條件實作在 `collector/admiralty.py`,來源集合的單一真相就是各列的 `members`)。
# 評分用的書面理由不進黃金檔,在 `admiralty.py`。
ADMIRALTY = {
    "shortCircuit": {
        "when": "no url AND summary length < 10",
        "result": {
            "admiralty": "F6",
            "confidence": "unverified"
        },
        "probe": {
            "url": "",
            "summary": "short"
        }
    },
    "sourceReliability": [
        {
            "order": 1,
            "when": "sourceKey IN official",
            "result": "A",
            "members": [
                "cisa_kev",
                "twcert",
                "cisa_ics",
                "cert_jpcert",
                "cert_certeu",
                "cert_enisa",
                "cert_nukib",
                "nvd",
                "euvd"
            ]
        },
        {
            "order": 2,
            "when": "sourceKey startswith psirt_",
            "result": "B",
            "members": [
                "psirt_msrc",
                "psirt_fortinet"
            ]
        },
        {
            "order": 3,
            "when": "sourceKey startswith research_",
            "result": "B",
            "members": [
                "research_unit42",
                "research_mandiant",
                "research_dragos",
                "research_nozomi",
                "research_sansics",
                "research_team82"
            ]
        },
        {
            "order": 4,
            "when": "sourceKey IN securityMedia",
            "result": "B",
            "members": [
                "news_bleeping",
                "news_therecord",
                "news_securityweek",
                "news_hackernews",
                "news_databreaches",
                "ot_securityweek",
                "ot_darkreading"
            ]
        },
        {
            "order": 5,
            "when": "sourceKey IN secondhand",
            "result": "C",
            "members": [
                "news_csn",
                "news_reuters",
                "ot_industrialcyber",
                "twcert_news"
            ]
        },
        {
            "order": 6,
            "when": "sourceKey IN (threatfox, otx)",
            "result": "B",
            "members": [
                "threatfox",
                "otx"
            ]
        },
        {
            "order": 7,
            "when": "sourceKey IN (ransomware_live, ransomlook)",
            "result": "D",
            "members": [
                "ransomware_live",
                "ransomlook"
            ]
        },
        {
            "order": 8,
            "when": "otherwise",
            "result": "C",
            "members": [
                "some_unlisted_source"
            ]
        }
    ],
    "sourceLedgerOverride": {
        "when": "rel != A AND manual_reliability in A-F AND manual_basis non-empty",
        "result": "manual_reliability",
        "probe": {
            "sourceKey": "news_csn",
            "ledger": {
                "manual_reliability": "B",
                "manual_basis": "x"
            }
        },
        "expectRel": "B"
    },
    "infoCredibility": [
        {
            "order": 1,
            "when": "independentConfirmation AND NOT darkweb",
            "result": 1,
            "probe": {
                "tags": [],
                "sourceKey": "news_bleeping",
                "independentConfirmation": True
            }
        },
        {
            "order": 2,
            "when": "victimCountry = TW AND china_markers AND NOT taiwan_keywords AND NOT matchedCompanies AND NOT independentConfirmation",
            "result": 5,
            "probe": {
                "tags": [
                    "darkweb"
                ],
                "sourceKey": "ransomware_live",
                "victimCountry": "TW",
                "textChina": True,
                "corroboration": 2,
                "matchedCompanies": []
            },
            "negativeProbes": [
                {
                    "probe": {
                        "tags": [
                            "darkweb"
                        ],
                        "sourceKey": "ransomware_live",
                        "victimCountry": "TW",
                        "textChina": True,
                        "corroboration": 2,
                        "matchedCompanies": [
                            "c1"
                        ]
                    },
                    "expectCred": 3
                },
                {
                    "probe": {
                        "tags": [
                            "darkweb"
                        ],
                        "sourceKey": "ransomware_live",
                        "victimCountry": "TW",
                        "textChina": True,
                        "independentConfirmation": True
                    },
                    "expectCred": 1
                },
                {
                    "probe": {
                        "tags": [
                            "darkweb"
                        ],
                        "sourceKey": "ransomware_live",
                        "victimCountry": "TW",
                        "textChina": True,
                        "taiwanKeyword": True,
                        "corroboration": 1
                    },
                    "expectCred": 4
                }
            ],
            "note": "決議 D-3"
        },
        {
            "order": 3,
            "when": "kev",
            "result": 1,
            "probe": {
                "tags": [
                    "kev"
                ],
                "sourceKey": "cisa_kev"
            }
        },
        {
            "order": 4,
            "when": "exploited",
            "result": 1,
            "probe": {
                "tags": [
                    "exploited"
                ],
                "sourceKey": "euvd"
            }
        },
        {
            "order": 5,
            "when": "sourceKey IN official OR startswith psirt_",
            "result": 2,
            "probe": {
                "tags": [],
                "sourceKey": "cert_jpcert"
            },
            "memberProbesFrom": "admiralty.sourceReliability[1..2].members"
        },
        {
            "order": 6,
            "when": "darkweb AND independentConfirmation",
            "result": 1,
            "probe": {
                "tags": [
                    "darkweb"
                ],
                "sourceKey": "ransomware_live",
                "independentConfirmation": True
            }
        },
        {
            "order": 7,
            "when": "darkweb AND corroboration >= 2",
            "result": 3,
            "probe": {
                "tags": [
                    "darkweb"
                ],
                "sourceKey": "ransomware_live",
                "corroboration": 2
            }
        },
        {
            "order": 8,
            "when": "darkweb",
            "result": 4,
            "probe": {
                "tags": [
                    "darkweb"
                ],
                "sourceKey": "ransomlook",
                "corroboration": 1
            }
        },
        {
            "order": 9,
            "when": "sourceKey IN (threatfox, otx)",
            "result": 3,
            "probe": {
                "tags": [
                    "ioc"
                ],
                "sourceKey": "threatfox"
            }
        },
        {
            "order": 10,
            "when": "corroboration >= 2",
            "result": 3,
            "probe": {
                "tags": [],
                "sourceKey": "news_bleeping",
                "corroboration": 2
            }
        },
        {
            "order": 11,
            "when": "otherwise",
            "result": 3,
            "probe": {
                "tags": [],
                "sourceKey": "news_bleeping",
                "corroboration": 1
            }
        }
    ],
    "confidenceMap": {
        "1-2": "confirmed",
        "3": "credible",
        "4-6": "unverified"
    }
}


# §6.7 評估欄位(附錄 E `assessment` 一節;條件實作在 `collector/assessment.py`)。
ASSESSMENT = {
    "confLevel": [
        {
            "order": 1,
            "when": "cred = 1",
            "result": "高",
            "probe": {
                "cred": 1,
                "rel": "D"
            }
        },
        {
            "order": 2,
            "when": "cred = 2 AND rel IN (A, B)",
            "result": "高",
            "probe": {
                "cred": 2,
                "rel": "B"
            }
        },
        {
            "order": 3,
            "when": "cred = 3 AND rel IN (A, B, C)",
            "result": "中",
            "probe": {
                "cred": 3,
                "rel": "C"
            }
        },
        {
            "order": 4,
            "when": "otherwise",
            "result": "低",
            "probe": {
                "cred": 3,
                "rel": "D"
            }
        }
    ],
    "verify": [
        {
            "order": 1,
            "when": "cred <= 2",
            "result": "已核實",
            "probe": {
                "cred": 2
            }
        },
        {
            "order": 2,
            "when": "cred = 3",
            "result": "需人工覆核",
            "probe": {
                "cred": 3
            }
        },
        {
            "order": 3,
            "when": "otherwise",
            "result": "未核實",
            "probe": {
                "cred": 5
            }
        }
    ],
    "twLevel": [
        {
            "order": 1,
            "when": "matchedCompanies",
            "result": "高",
            "probe": {
                "matchedCompanies": [
                    "c1"
                ]
            }
        },
        {
            "order": 2,
            "when": "sourceKey = twcert",
            "result": "高",
            "probe": {
                "sourceKey": "twcert"
            }
        },
        {
            "order": 3,
            "when": "victimCountry = TW AND NOT country_contradiction",
            "result": "高",
            "probe": {
                "victimCountry": "TW",
                "textChina": False
            },
            "negativeProbes": [
                {
                    "probe": {
                        "victimCountry": "TW",
                        "textChina": True
                    },
                    "expect": "無"
                }
            ],
            "note": "決議 V-1:舊實作直接看 victimCountry"
        },
        {
            "order": 4,
            "when": "taiwan_content",
            "result": "中",
            "probe": {
                "taiwanContent": True
            }
        },
        {
            "order": 5,
            "when": "sourceKey = twcert_news",
            "result": "低",
            "probe": {
                "sourceKey": "twcert_news"
            }
        },
        {
            "order": 6,
            "when": "taiwan tag",
            "result": "中",
            "probe": {
                "tags": [
                    "taiwan"
                ]
            }
        },
        {
            "order": 7,
            "when": "sectors",
            "result": "低",
            "probe": {
                "sectors": [
                    "semiconductor"
                ]
            }
        },
        {
            "order": 8,
            "when": "otherwise",
            "result": "無",
            "probe": {}
        }
    ],
    "action": [
        {
            "order": 1,
            "when": "priorityRule = R-COMPANY-VERIFY",
            "result": "2h 內複查(不得宣告遭入侵)",
            "probe": {
                "priorityRule": "R-COMPANY-VERIFY",
                "priority": "P1"
            }
        },
        {
            "order": 2,
            "when": "sopCode IN (T-04, T-06)",
            "result": "建議納入日報",
            "probe": {
                "sopCode": "T-04",
                "priority": "P3",
                "cred": 3,
                "twLevel": "無"
            },
            "note": "決議 V-1"
        },
        {
            "order": 3,
            "when": "priority = P0",
            "result": "建議立即告警",
            "probe": {
                "priority": "P0"
            }
        },
        {
            "order": 4,
            "when": "priority = P1",
            "result": "建議納入日報",
            "probe": {
                "priority": "P1"
            }
        },
        {
            "order": 5,
            "when": "priority = P2 AND (twLevel IN (高, 中) OR kev)",
            "result": "建議納入日報",
            "probe": {
                "priority": "P2",
                "twLevel": "高",
                "tags": []
            }
        },
        {
            "order": 6,
            "when": "priority = P2 AND cred >= 3",
            "result": "需交叉驗證",
            "probe": {
                "priority": "P2",
                "twLevel": "無",
                "tags": [],
                "cred": 3
            }
        },
        {
            "order": 7,
            "when": "priority = P2",
            "result": "僅記錄",
            "probe": {
                "priority": "P2",
                "twLevel": "無",
                "tags": [],
                "cred": 2
            }
        },
        {
            "order": 8,
            "when": "priority = P3 AND cred >= 4",
            "result": "需交叉驗證",
            "probe": {
                "priority": "P3",
                "cred": 4,
                "sopCode": "HUNT"
            }
        },
        {
            "order": 9,
            "when": "otherwise",
            "result": "僅記錄",
            "probe": {
                "priority": "P3",
                "cred": 3,
                "sopCode": "HUNT"
            }
        }
    ],
    "srcHealth": [
        {
            "order": 1,
            "when": "sourceStatus IN (ok, derived) OR unknown",
            "result": "OK",
            "probe": {
                "sourceStatus": "ok"
            }
        },
        {
            "order": 2,
            "when": "sourceStatus = unconfigured",
            "result": "Not configured",
            "probe": {
                "sourceStatus": "unconfigured"
            }
        },
        {
            "order": 3,
            "when": "otherwise",
            "result": "Error",
            "probe": {
                "sourceStatus": "error"
            }
        }
    ]
}


# §6.6 處置對映(附錄 E `sop` 一節;條件實作在 `collector/sop.py`)。`T-07`、`T-08` 為保留代號,任何輸入下都不得被指派(決議 D-8)。
SOP = [
    {
        "order": 1,
        "when": "priorityRule = R-COMPANY-VERIFY",
        "code": "T-05-VERIFY",
        "owner": "CSIRT / CTI 分析師",
        "sla": "2h 複查",
        "probe": {
            "priorityRule": "R-COMPANY-VERIFY"
        }
    },
    {
        "order": 2,
        "when": "kev AND edge_keywords hit (title + assets)",
        "code": "T-01",
        "owner": "SOC → IT 基礎架構",
        "sla": "24h",
        "probe": {
            "tags": [
                "kev"
            ],
            "edgeKeywordHit": True
        }
    },
    {
        "order": 3,
        "when": "ot AND (kev OR tier IN (1, 4))",
        "code": "T-02",
        "owner": "OT 據點資安窗口",
        "sla": "24h 評估 / 72h 落地",
        "probe": {
            "tags": [
                "ot"
            ],
            "tier": 4
        }
    },
    {
        "order": 4,
        "when": "credential",
        "code": "T-03",
        "owner": "SOC / IAM",
        "sla": "4h",
        "status": "dormant",
        "probe": {
            "tags": [
                "credential"
            ]
        }
    },
    {
        "order": 5,
        "when": "matchedCompanies OR (ransom AND taiwan)",
        "code": "T-05",
        "owner": "CSIRT",
        "sla": "24h",
        "probe": {
            "matchedCompanies": [
                "c1"
            ]
        },
        "memberProbes": [
            {
                "tags": [
                    "ransom",
                    "taiwan"
                ]
            }
        ]
    },
    {
        "order": 6,
        "when": "kev",
        "code": "T-01",
        "owner": "SOC → IT 基礎架構",
        "sla": "24h",
        "probe": {
            "tags": [
                "kev"
            ]
        }
    },
    {
        "order": 7,
        "when": "darkweb",
        "code": "T-05",
        "owner": "CSIRT(人工複核)",
        "sla": "24h",
        "probe": {
            "tags": [
                "darkweb"
            ]
        }
    },
    {
        "order": 8,
        "when": "ioc AND sourceKey = threatfox AND iocStats.c2HighConfidence > 0",
        "code": "T-06",
        "owner": "SOC L2(Detection Queue)",
        "sla": "24h",
        "probe": {
            "tags": [
                "ioc"
            ],
            "sourceKey": "threatfox",
            "iocStats": {
                "c2HighConfidence": 3
            }
        },
        "note": "決議 D-2、D-6"
    },
    {
        "order": 9,
        "when": "ioc",
        "code": "T-04",
        "owner": "SOC → IT 基礎架構",
        "sla": "24h",
        "probe": {
            "tags": [
                "ioc"
            ],
            "sourceKey": "otx"
        },
        "memberProbes": [
            {
                "tags": [
                    "ioc"
                ],
                "sourceKey": "threatfox",
                "iocStats": {
                    "c2HighConfidence": 0
                }
            },
            {
                "tags": [
                    "ioc"
                ],
                "sourceKey": "threatfox"
            }
        ],
        "note": "決議 D-2、D-6"
    },
    {
        "order": 10,
        "when": "otherwise",
        "code": "HUNT",
        "owner": "SOC L2(Detection Queue)",
        "sla": "本週",
        "probe": {
            "tags": []
        }
    }
]

RESERVED_SOP_CODES = ['T-07', 'T-08']


def _tags(item):
    tags = item.get("tags")
    return tags if isinstance(tags, (list, tuple, set, frozenset)) else ()


def _flag(item, name):
    """派生量與旗標一律嚴格比對 `True`:字串 "false" 之類的怪值不能被當成真。"""
    return item.get(name) is True


def _kev_ransom(item, params):
    return "kev" in _tags(item) and _flag(item, "kevRansom")


def _kev(item, params):
    return "kev" in _tags(item)


def _exploited(item, params):
    return "exploited" in _tags(item)


def _watch_hit(item):
    return bool(item.get("matchedCompanies"))


def _ransomish(item):
    tags = _tags(item)
    return "ransom" in tags or "leak" in tags


def _independently_confirmed(item):
    """`independentConfirmation` 為真,或 `claimStatus = Confirmed-CompanyCompromise`(§6.5)。

    兩者都只由確認清單導出;每輪重判前會先被清空(INV-08),所以撤回後不會自我增強。"""
    return _flag(item, "independentConfirmation") or item.get("claimStatus") == "Confirmed-CompanyCompromise"


def _confirmed_leak_claim(item, params):
    return _flag(item, "leakClaim") and not _flag(item, "isVuln") and _independently_confirmed(item)


def _company_verify(item, params):
    # 規格 #2b 另有 ¬independently_confirmed:第 2 列已先收走「已獨立確認」的宣稱(首個命中即定案),走到這裡必然未確認
    return _flag(item, "leakClaim") and not _flag(item, "isVuln")


def _confirmed_incident(item, params):
    return (_watch_hit(item) and _ransomish(item) and not _flag(item, "isVuln") and _independently_confirmed(item)
            and _flag(item, "isIncident"))


def _watch_hit_incident(item, params):
    return (_watch_hit(item) and not _flag(item, "isVuln") and item.get("confidence") in ("confirmed", "credible")
            and _flag(item, "isIncident"))


def _number(item, name):
    """數值欄位:只認有限的整數或浮點數(布林、字串、NaN、無限大一律當沒有)。"""
    v = item.get(name)
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def _at_least(item, name, threshold):
    n = _number(item, name)
    return n is not None and n >= threshold


def _watch_vuln(item, params):
    return _watch_hit(item) and _flag(item, "isVuln")


def _unverified(item, params):
    return item.get("confidence") == "unverified"


def _epss_high(item, params):
    return _at_least(item, "epss", params["epssHigh"])


def _cvss_edge(item, params):
    return _at_least(item, "cvss", params["cvssCritical"]) and _flag(item, "edgeKeywordHit")


def _tvn_critical(item, params):
    return (item.get("sourceKey") == "twcert" and _flag(item, "isVuln")
            and _at_least(item, "cvss", params["cvssCritical"]))


def _ot_advisory(item, params):
    tier = item.get("tier")
    return ("ot" in _tags(item) and item.get("confidence") == "confirmed"
            and isinstance(tier, int) and not isinstance(tier, bool) and tier in (1, 2, 4))


def _tw_ransom(item, params):
    return (_flag(item, "taiwanContent") or bool(item.get("sectors"))) and _ransomish(item)


def _otherwise(item, params):
    return True


# 條件函式:key → f(item, params) -> bool。不進黃金檔。
CONDITIONS = {
    "P0-KEV-RANSOM": _kev_ransom,
    "P0-CONFIRMED-LEAKSITE": _confirmed_leak_claim,
    "P1-COMPANY-VERIFY": _company_verify,
    "P0-CONFIRMED-INCIDENT": _confirmed_incident,
    "P1-KEV": _kev,
    "P1-EXPLOITED": _exploited,
    "P1-WATCH-HIT": _watch_hit_incident,
    "P2-WATCH-VULN": _watch_vuln,
    "P3-UNVERIFIED": _unverified,
    "P2-EPSS-HIGH": _epss_high,
    "P2-CVSS-EDGE": _cvss_edge,
    "P2-TVN-CRITICAL": _tvn_critical,
    "P2-OT-ADVISORY": _ot_advisory,
    "P2-TW-RANSOM": _tw_ransom,
    "P3-RESEARCH": _otherwise,
}

# 附錄 E `confirmation`(§5.6 確認清單套用規則)。`cases` 的 `T` 是確認時點 `confirmed_at`;
# 每個 case 由黃金檔驅動測試轉成真實的確認列與項目,經 `parse_confirmations` / `ConfirmationBook.apply` 執行。
CONFIRMATION = {
    "requiredFields": ["evidence_type", "evidence_urls"],
    "statusValues": ["confirmed", "retracted", "pending"],
    "evidenceTypes": ["VICTIM_STATEMENT", "REGULATOR", "LAW_ENFORCEMENT", "INDEPENDENT_REPORTING"],
    "companyMatchRequiresConfirmedAt": True,
    "windowInclusive": True,
    "cases": [
        {"match": "company", "itemDate": "T-30d", "expect": "hit"},
        {"match": "company", "itemDate": "T-30d-1s", "expect": "miss"},
        {"match": "company", "itemDate": "T+14d", "expect": "hit"},
        {"match": "company", "itemDate": "T+14d+1s", "expect": "miss"},
        {"match": "company+group", "itemDate": "T+45d", "expect": "hit"},
        {"match": "company+group", "itemDate": "T+45d+1s", "expect": "miss"},
        {"match": "id", "itemDate": "T+400d", "expect": "hit"},
        {"match": "company", "confirmedAt": None, "expect": "rejected"},
    ],
}

# 附錄 E `kpiClassification`(§6.8 KPI 事件分類)。各列依 `order` 由 `collector/events.py` 的 `classify` 執行
# (第 1～4 列命中即定案;第 5～7 列累加後再剔除);探針注入衍生量 `isIncident`、`victimGroups`、`keywordSectors`。
KPI_CLASSIFICATION = [{'order': 1,
  'when': 'vuln',
  'result': [],
  'probe': {'tags': ['vuln'], 'matchedCompanies': ['c1'], 'sectors': ['semiconductor']}},
 {'order': 2,
  'when': 'no sectors AND no matchedCompanies',
  'result': [],
  'probe': {'tags': [], 'sectors': [], 'matchedCompanies': []}},
 {'order': 3,
  'when': 'confidence = unverified OR unverifiedClaim',
  'result': ['unverified'],
  'probe': {'tags': ['darkweb'], 'sectors': ['semiconductor'], 'confidence': 'unverified'}},
 {'order': 4,
  'when': 'NOT is_incident',
  'result': [],
  'probe': {'tags': ['ransom'], 'sectors': ['semiconductor'], 'confidence': 'credible', 'isIncident': False}},
 {'order': 5,
  'when': 'ransom OR leak → add ransomLeak',
  'result': ['ransomLeak', 'semi'],
  'probe': {'tags': ['ransom'],
            'sectors': ['semiconductor'],
            'victimGroups': ['semiconductor'],
            'confidence': 'confirmed',
            'isIncident': True}},
 {'order': 6,
  'when': 'add kpiKey of victim groups and keyword sectors',
  'result': ['ems'],
  'probe': {'tags': [],
            'sectors': ['electronics'],
            'victimGroups': ['electronics'],
            'confidence': 'confirmed',
            'isIncident': True}},
 {'order': 7,
  'when': 'group A suppressKeywordOnly B AND victims only in A AND B only by keyword → drop B',
  'result': ['big5'],
  'probe': {'tags': [],
            'sectors': ['big5'],
            'victimGroups': ['big5'],
            'keywordSectors': ['electronics'],
            'confidence': 'confirmed',
            'isIncident': True},
  'negativeProbes': [{'probe': {'tags': [],
                                'sectors': ['big5', 'electronics'],
                                'victimGroups': ['big5', 'electronics'],
                                'confidence': 'confirmed',
                                'isIncident': True},
                      'expect': ['big5', 'ems']}]}]


# 附錄 E `transition`(§6.9 升降級)。以(優先序順位, 信心順位)元組比較;`cases` 由黃金檔驅動測試逐例經
# `collector/transition.py` 的 `status` 執行。
TRANSITION = {
    "priorityRank": {"P3": 0, "P2": 1, "P1": 2, "P0": 3},
    "confidenceRank": {"unverified": 0, "credible": 1, "confirmed": 2},
    "compare": "tuple(priorityRank, confidenceRank)",
    "status": {"greater": "ESCALATED", "less": "DE-ESCALATED", "equal": "ONGOING", "noPrevious": "NEW"},
    "cases": [
        {"from": ["P2", "credible"], "to": ["P1", "credible"], "expect": "ESCALATED"},
        {"from": ["P1", "credible"], "to": ["P1", "confirmed"], "expect": "ESCALATED"},
        {"from": ["P1", "confirmed"], "to": ["P1", "confirmed"], "expect": "ONGOING"},
        {"from": ["P1", "confirmed"], "to": ["P2", "confirmed"], "expect": "DE-ESCALATED"},
        {"from": ["P1", "confirmed"], "to": ["P1", "credible"], "expect": "DE-ESCALATED"},
        {"from": None, "to": ["P3", "credible"], "expect": "NEW"},
    ],
}

TABLES = {"priorityRules": PRIORITY_RULES, "admiralty": ADMIRALTY, "assessment": ASSESSMENT, "sop": SOP,
          "kpiClassification": KPI_CLASSIFICATION, "transition": TRANSITION, "confirmation": CONFIRMATION}


def evaluate_priority(item, table=None, conditions=None, params=None):
    """依資料表的 `order` 評估,首個命中即定案。回傳 `{"key", "priority", "priorityRule"}`。"""
    table = PRIORITY_RULES if table is None else table
    conditions = CONDITIONS if conditions is None else conditions
    params = PARAMS if params is None else params
    for row in sorted(table, key=lambda r: r["order"]):
        if conditions[row["key"]](item, params):
            return {"key": row["key"], "priority": row["priority"], "priorityRule": row["id"]}
    raise LookupError("規則表沒有任何一列命中(最後一列必須是保底規則)")


def apply_priority(item, **kw):
    """回傳補上 `priority` 與 `priorityRule` 的新項目(不改動輸入;INV-01:每個項目都帶 `priorityRule`)。"""
    hit = evaluate_priority(item, **kw)
    out = dict(item)
    out["priority"] = hit["priority"]
    out["priorityRule"] = hit["priorityRule"]
    return out


def validate_table(tables=None, conditions=None):
    """程式內規則表自身的一致性。回傳問題清單(空表示通過)。"""
    tables = TABLES if tables is None else tables
    conditions = CONDITIONS if conditions is None else conditions
    problems = []
    rows = tables.get("priorityRules", [])
    keys = [r.get("key") for r in rows]
    orders = [r.get("order") for r in rows]
    if len(set(keys)) != len(keys):
        problems.append("priorityRules 的 key 重複")
    if len(set(orders)) != len(orders):
        problems.append("priorityRules 的 order 重複")
    for k in keys:
        if k not in conditions:
            problems.append(f"{k} 沒有條件函式")
    for k in conditions:
        if k not in keys:
            problems.append(f"條件函式 {k} 沒有對應的規則列")
    return problems


def serialize(version=None, tables=None):
    """程式內規則表 → 黃金檔內容(純資料,不含函式)。"""
    tables = TABLES if tables is None else tables
    out = {"schemaVersion": SCHEMA_VERSION, "rulesVersion": RULES_VERSION if version is None else version,
           "probeNote": PROBE_NOTE, "params": PARAMS}
    for name in SECTIONS:
        out[name] = json.loads(json.dumps(tables.get(name, [])))
    out["reservedSopCodes"] = list(RESERVED_SOP_CODES)          # 附錄 E 頂層:任何輸入下都不得被指派的處置代號
    return out


def golden_text(**kw):
    return json.dumps(serialize(**kw), ensure_ascii=False, indent=2) + "\n"


def valid_version(text):
    if not isinstance(text, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}[a-z]?", text):
        return False
    import datetime
    try:
        datetime.date.fromisoformat(text[:10])
    except ValueError:
        return False
    return True


def with_rules_version(payload):
    """給 `latest.json` 頂層補上 `rulesVersion`(AC-C04)。回傳新字典,不改動輸入。"""
    out = dict(payload)
    out["rulesVersion"] = RULES_VERSION
    return out


if __name__ == "__main__":
    sys.stdout.write(golden_text())
