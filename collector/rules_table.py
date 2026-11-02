"""宣告式判定規則表骨架與 rulesVersion(SPEC §6.13、附錄 E、INV-01、INV-71;只用標準函式庫)。

規則以資料表定義(順序、`key`、代號、優先序、條件說明、`probe`),條件函式另掛在 `CONDITIONS`。
`serialize()` 把資料表轉成黃金檔 `tests/golden/rules-table.json` 的內容(不含函式);
`python -m collector.rules_table` 把它印到標準輸出,用來重新產生黃金檔。

**規則變更紀律**:任何改動規則表的票,必須在同一個拉取請求更新黃金檔並遞增 `RULES_VERSION`。
本檔目前只放「已實作」的規則,框架先跑起來;完整規則表在 M1 第 14 張收斂成規格附錄 E。
"""
import json
import re
import sys

# `YYYY-MM-DD` 加可選字母(同日多次變更用 a、b…)。程式內版本必須等於黃金檔的 rulesVersion。
RULES_VERSION = "2026-11-02a"
SCHEMA_VERSION = 1

# 黃金檔頂層必須有的七節(AC-C07):§6.5、§6.4、§6.7、§6.6、§6.8、§6.9、§5.6
# `admiralty` 一節是物件(shortCircuit、sourceReliability…,同附錄 E),其餘節是清單。
SECTIONS = ("priorityRules", "admiralty", "assessment", "sop", "kpiClassification", "transition", "confirmation")

PROBE_NOTE = ("probe 為判定函式的輸入快照(欄位名同 §5.2);衍生量以直接注入的測試縫提供,使每列只受自己的條件影響。"
              "優先序規則列的預期輸出就是該列自己的 key、id、priority;negativeProbes 的預期輸出為 expectKey。")

PARAMS = {}

PRIORITY_RULES = [
    {"order": 1, "key": "P0-KEV-RANSOM", "id": "R-KEV-RANSOM", "priority": "P0", "when": "kev AND kevRansom",
     "specRef": "6.5 #1", "probe": {"tags": ["kev"], "kevRansom": True}},
    {"order": 2, "key": "P1-KEV", "id": "R-KEV", "priority": "P1", "when": "kev", "specRef": "6.5 #4",
     "probe": {"tags": ["kev"], "kevRansom": False},
     "negativeProbes": [{"probe": {"tags": ["kev"], "kevRansom": True}, "expectKey": "P0-KEV-RANSOM"}]},
    {"order": 3, "key": "P3-RESEARCH", "id": "R-RESEARCH", "priority": "P3", "when": "其餘", "specRef": "6.5 #14",
     "probe": {"tags": []},
     "negativeProbes": [{"probe": {"tags": ["kev"]}, "expectKey": "P1-KEV"}]},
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


def _tags(item):
    tags = item.get("tags")
    return tags if isinstance(tags, (list, tuple, set, frozenset)) else ()


def _kev_ransom(item, params):
    return "kev" in _tags(item) and item.get("kevRansom") is True


def _kev(item, params):
    return "kev" in _tags(item)


def _otherwise(item, params):
    return True


# 條件函式:key → f(item, params) -> bool。不進黃金檔。
CONDITIONS = {
    "P0-KEV-RANSOM": _kev_ransom,
    "P1-KEV": _kev,
    "P3-RESEARCH": _otherwise,
}

TABLES = {"priorityRules": PRIORITY_RULES, "admiralty": ADMIRALTY, "assessment": [], "sop": [],
          "kpiClassification": [], "transition": [], "confirmation": []}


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
