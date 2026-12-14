"""Admiralty 評鑑兩軸(SPEC §6.4、INV-05、INV-10、INV-11;只用標準函式庫)。

- **來源可靠度**只看來源類型(`sourceKey`),不看本則內容(INV-10);再依來源帳的人工覆蓋調整(§6.4.1)。
- **資訊可信度**只看本則主張的特徵(標籤、佐證數、獨立確認、國別是否矛盾),**不引用來源等級**(INV-10)。
- `confidence` 恆由資訊可信度導出:≤2 已證實、3 可能、≥4 未核實(INV-11)。
- 兩軸各自把書面理由留在 `admiraltyBasis`(中英文),由前端與稽核使用。

規則表資料(來源集合、結果、順序)在 `collector/rules_table.py` 的 `ADMIRALTY`,來源集合的單一真相就是各列的
`members`;各列的條件實作在這裡,以 `order` 對應。`rate()` 是整個項目的入口,吃已經 `judge_tags` 過的項目。
"""
from collector import judgment
from collector import rules_table
from collector.source_ledger import apply_track_record

_TABLE = rules_table.ADMIRALTY
_REL_ROWS = {row["order"]: row for row in _TABLE["sourceReliability"]}
_CRED_ROWS = sorted(_TABLE["infoCredibility"], key=lambda row: row["order"])

OFFICIAL = frozenset(_REL_ROWS[1]["members"])
SECURITY_MEDIA = frozenset(_REL_ROWS[4]["members"])
SECONDHAND = frozenset(_REL_ROWS[5]["members"])
MACHINE_FEEDS = frozenset(_REL_ROWS[6]["members"])
AGGREGATORS = frozenset(_REL_ROWS[7]["members"])

SHORT_MIN_SUMMARY = rules_table.PARAMS["shortSummaryMinChars"]

# ── 來源可靠度 ────────────────────────────────────────────────────────────

# 各列的條件(以 `order` 對應規則表);第一個命中的列定案
_REL_CONDITIONS = (
    (1, lambda key: key in OFFICIAL),
    (2, lambda key: key.startswith("psirt_")),
    (3, lambda key: key.startswith("research_")),
    (4, lambda key: key in SECURITY_MEDIA),
    (5, lambda key: key in SECONDHAND),
    (6, lambda key: key in MACHINE_FEEDS),
    (7, lambda key: key in AGGREGATORS),
    (8, lambda key: True),
)

_REL_REASONS = {
    1: ("官方機構、CERT 或漏洞資料庫",
        "Official agency, CERT or vulnerability database"),
    2: ("原廠官方通告來源（PSIRT）",
        "Vendor advisory source (PSIRT)"),
    3: ("研究機構類來源",
        "Research source"),
    4: ("資安專業媒體來源",
        "Security media source"),
    5: ("一般媒體或二手轉載來源",
        "General media or second-hand reporting source"),
    6: ("機器/平台來源（ThreatFox 或 OTX）",
        "Machine/platform source (ThreatFox or OTX)"),
    7: ("勒索集團宣稱的聚合來源",
        "Aggregator of ransomware claims"),
    8: ("來源類型未分級，採保守起評",
        "Ungraded source type, conservative default"),
}


def _key_of(item):
    key = item.get("sourceKey")
    return key if isinstance(key, str) else ""


def reliability_row(source_key):
    """來源可靠度命中的規則列:回傳 `(order, 等級)`。只看 `sourceKey`(INV-10)。"""
    key = source_key if isinstance(source_key, str) else ""
    for order, condition in _REL_CONDITIONS:
        if condition(key):
            return order, _REL_ROWS[order]["result"]
    raise LookupError("來源可靠度規則表沒有保底列")


def source_reliability(source_key, ledger):
    """來源可靠度及其書面理由:`(等級, 中文理由, 英文理由)`,已套用來源帳(§6.4.1)。"""
    order, rel = reliability_row(source_key)
    zh, en = _REL_REASONS[order]
    key = source_key if isinstance(source_key, str) else ""
    return apply_track_record(key, rel, zh, en, ledger)


# ── 資訊可信度 ────────────────────────────────────────────────────────────

def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _tags(item):
    tags = item.get("tags")
    if not isinstance(tags, (list, tuple, set, frozenset)):
        return frozenset()
    return frozenset(t for t in tags if isinstance(t, str))


def _corroboration(item):
    """非循環佐證數;非整數視為 1。只用來比較「≥ 2」與顯示,所以不必另外排除布林或負數。"""
    n = item.get("corroboration")
    return n if isinstance(n, int) else 1


def is_short_circuit(item):
    """無網址且摘要長度 < 10:資料不足,整體評為 F6(嚴禁過度推論)。"""
    return not _text(item.get("url")) and len(_text(item.get("summary"))) < SHORT_MIN_SUMMARY


def _cred_conditions(item, text_china, taiwan_keyword):
    """回傳 `{order: bool}`;只依本則主張的特徵,**不看來源可靠度**(INV-10)。"""
    tags = _tags(item)
    key = _key_of(item)
    darkweb = "darkweb" in tags
    independent = item.get("independentConfirmation") is True
    corroboration = _corroboration(item)
    conflict = (judgment.country_conflict(item.get("victimCountry"), text_china, taiwan_keyword)
                and not item.get("matchedCompanies") and not independent)
    return {
        1: independent and not darkweb,
        2: conflict,
        3: "kev" in tags,
        4: "exploited" in tags,
        5: key in OFFICIAL or key.startswith("psirt_"),
        6: independent,                # 走到這裡的獨立確認必為 darkweb:第 1 列已收走其餘(規格 darkweb ∧ 獨立確認)
        7: darkweb and corroboration >= 2,
        8: darkweb,
        9: key in MACHINE_FEEDS,
        10: corroboration >= 2,
        11: True,
    }


def _cred_reason(order, corroboration):
    if order == 10:
        return (f"{corroboration} 個來源出現,惟自動化無法排除循環報導(同源轉載),未達獨立確認——落 3 不得評 1",
                f"Seen in {corroboration} feeds, but automation cannot rule out circular reporting — "
                "not independent confirmation, capped at 3")
    return _CRED_REASONS[order]


_CRED_REASONS = {
    1: ("人工確認清單已標記獨立確認",
        "Independent confirmation recorded in the analyst confirmation ledger"),
    2: ("國別矛盾。受害者標為臺灣，文字命中中國企業線索，無臺灣關鍵字、監控名單命中或獨立確認",
        "Country conflict. The Taiwan victim label conflicts with a China marker in the text. No Taiwan keyword, watchlist match or independent confirmation."),
    3: ("含 KEV 標籤，依已知遭利用漏洞清單評級",
        "KEV tag indicates a known exploited vulnerability"),
    4: ("含 exploited 標籤，來源標示漏洞已遭利用",
        "The exploited tag indicates reported exploitation"),
    5: ("依官方或原廠通告來源評為 2，無須額外佐證",
        "Rated 2 based on an official or vendor source without requiring additional corroboration"),
    6: ("暗網宣稱已由人工確認清單標記獨立確認",
        "Dark web claim marked independently confirmed in the analyst ledger"),
    7: ("暗網宣稱有至少兩筆佐證，仍可能同源，未達獨立確認",
        "Dark web claim with at least two reports that may share an origin. No independent confirmation."),
    8: ("暗網單一宣稱，未達多來源佐證或獨立確認",
        "Dark web single claim without multiple reports or independent confirmation"),
    9: ("機器來源指標僅供偵測比對，不能據此認定組織遭入侵",
        "Machine source indicators support detection only and do not establish compromise"),
    11: ("未命中其他可信度條件，採暫時性評分 3",
        "No other credibility rule matched. Provisional rating of 3."),
}


def credibility_row(item, text_china=False, taiwan_keyword=False):
    """資訊可信度命中的規則列:回傳 `(order, 可信度)`。

    `text_china`、`taiwan_keyword` 是內文衍生量(內文有中國企業字樣、有臺灣關鍵字),由呼叫端依監控名單算好傳入;
    黃金檔的探針直接注入它們,使每列只受自己的條件影響。"""
    hits = _cred_conditions(item, text_china, taiwan_keyword)
    for row in _CRED_ROWS:
        if hits[row["order"]]:
            return row["order"], row["result"]
    raise LookupError("資訊可信度規則表沒有保底列")


def confidence_of(cred):
    """信心分級的單一真相來源(INV-11):≤2 已證實、3 可能、≥4 未核實。"""
    if cred <= 2:
        return "confirmed"
    return "credible" if cred == 3 else "unverified"


# ── 入口 ──────────────────────────────────────────────────────────────────

def rate(item, ctx):
    """逐則重新評鑑,回傳補上 `admiralty`、`admiraltyBasis`、`confidence` 的新項目(不改動輸入)。

    項目須已經 `judgment.judge_tags`(需要 `matchedCompanies`)。每一主張都重評,不因來源過去準確而自動沿用高分。"""
    out = dict(item)
    if is_short_circuit(item):
        out["admiralty"] = "F6"
        out["admiraltyBasis"] = {
            "rel": "F", "relZh": "缺少網址且摘要過短，暫不評定來源", "relEn": "No URL and a short summary prevent source assessment",
            "cred": 6, "credZh": "缺少網址且摘要過短，資料不足，評為 F6",
            "credEn": "No URL and a short summary. Insufficient data, rated F6."}
        out["confidence"] = confidence_of(6)
        return out
    rel, rel_zh, rel_en = source_reliability(_key_of(item), ctx.ledger)
    text_china, taiwan_keyword = judgment.china_vs_taiwan(judgment.item_text(item), ctx)
    order, cred = credibility_row(item, text_china, taiwan_keyword)
    cred_zh, cred_en = _cred_reason(order, _corroboration(item))
    out["admiralty"] = f"{rel}{cred}"
    out["admiraltyBasis"] = {"rel": rel, "relZh": rel_zh, "relEn": rel_en,
                             "cred": cred, "credZh": cred_zh, "credEn": cred_en}
    out["confidence"] = confidence_of(cred)
    return out
