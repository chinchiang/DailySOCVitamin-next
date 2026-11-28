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
    1: ("官方政府/CERT/國家級漏洞資料庫", "Official government / CERT / national vuln database"),
    2: ("原廠官方通告(商業利益已權衡)", "Vendor official advisory (commercial interest weighed)"),
    3: ("具方法論與長期準確紀錄之研究機構", "Researcher / org with methodology and multi-year track record"),
    4: ("編輯標準完善之資安專業媒體", "Security media with strong editorial standards"),
    5: ("一般媒體或經聚合器之二手轉載", "General media / second-hand via aggregator"),
    6: ("機器/平台來源:方法透明可重現(authenticity)、已知誤報率(competency)、變更有公告(trustworthiness)",
        "Machine/platform source: reproducible method (authenticity), known FP rate (competency), "
        "changes announced (trustworthiness)"),
    7: ("聚合犯罪集團 leak site 宣稱——主張源頭本質不可靠", "Aggregates criminal leak-site claims — origin inherently unreliable"),
    8: ("來源類型未分級,依 OSINT 紀律保守起評", "Ungraded source type; conservative default per OSINT discipline"),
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
    1: ("已由受害者聲明、主管/執法機關公告或非同溯源之獨立報導確認(人工確認清單,附證據連結)",
        "Independently confirmed by victim statement, regulator/law-enforcement notice or non-circular "
        "independent reporting (analyst confirmation ledger, evidence linked)"),
    2: ("國別矛盾:來源標示受害者在臺灣,內文卻明寫中國企業,無臺灣關鍵字、未命中監控名單、亦無獨立確認——"
        "與既有資訊矛盾,逕行排除;雙聚合器佐證亦不改變",
        "Country conflict: the source tags the victim as Taiwan but the text names a China-based company, with no "
        "Taiwan keyword, no watchlist match and no independent confirmation — contradicts known information and is "
        "excluded; corroboration by two trackers does not change this"),
    3: ("KEV 收錄門檻即要求原廠確認+多方獨立遙測證實在野利用(非循環轉載)",
        "KEV listing requires vendor confirmation plus independent telemetry — truly independent, not circular"),
    4: ("ENISA EUVD 依獨立證據確認遭利用", "ENISA EUVD confirmed exploited on independent evidence"),
    5: ("未經獨立證實,但為第一手官方文件:自洽且與既有資訊一致(2 不需佐證)",
        "Unconfirmed but primary official document: self-consistent and consistent with known info "
        "(2 needs no corroboration)"),
    6: ("leak-site 宣稱已由受害者聲明或其他獨立來源確認;非同源鏡像或循環轉載",
        "Leak-site claim independently confirmed by victim statement or another independent source; "
        "not a mirror or circular report"),
    7: ("雙聚合器僅證實「確有此貼文」,兩者同溯源自集團原始貼文——有佐證但未達獨立確認,落 3",
        "Two trackers only confirm the post exists; both trace to the gang's original post — corroborated "
        "but not independently confirmed, hence 3"),
    8: ("未經證實之單一宣稱;犯罪來源具欺騙動機(MISP g 值風險),且無其他資訊可供比對——存疑",
        "Unconfirmed single claim; criminal source has deception incentive (MISP 'g' risk) and nothing else "
        "to compare against — doubtful"),
    9: ("機器來源:採集方法透明但誤報率非零;僅供偵測比對,不代表特定組織已遭入侵;對指標之「解讀」屬另一則資訊須另評",
        "Machine source: transparent collection but non-zero FP rate; for detection matching only, does not imply "
        "compromise; any interpretation is a separate info item"),
    11: ("未經獨立證實;內容合理且與主題既有資訊部分相符——評分屬暫時性,待升降級",
         "Not independently confirmed; plausible and partially consistent with known info — provisional rating"),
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
            "rel": "F", "relZh": "無法取得來源紀錄或來歷", "relEn": "Source origin/history cannot be established",
            "cred": 6, "credZh": "資料不足,無任何可驗證要素——依規則不推論、標 F6",
            "credEn": "Insufficient data, no verifiable element — rated F6 per rules, no inference made"}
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
