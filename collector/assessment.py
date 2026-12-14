"""評估欄位 `assessment`(SPEC §6.7、決議 V-1;只用標準函式庫)。

皆由 Admiralty 評鑑與既有欄位決定性導出,**不推論**:`confLevel`、`verify`、`twLevel`(含 `twNoteZh`/`twNoteEn`)、
`action`(建議行動,不是處置代號)、`srcHealth`。

- `twLevel` 用「**未與內文矛盾的國別**」:國別矛盾(來源標臺灣、內文明寫中國企業)的項目不再顯示「高」(V-1);
- `action` 在處置對映之後計算:處置代號為 `T-04`、`T-06` 的 IOC 彙總卡建議「建議納入日報」(V-1);
- 項目的 `action` 欄位是處置代號,`assessment.action` 是建議行動,兩者不同。
"""
from collector import judgment, rules_table

_TABLE = rules_table.ASSESSMENT


def _results(name):
    return {row["order"]: row["result"] for row in _TABLE[name]}


_CONF = _results("confLevel")
_VERIFY = _results("verify")
_TW = _results("twLevel")
_ACTION = _results("action")
_HEALTH = _results("srcHealth")

GRADES = "ABCDEF"
DEFAULT_REL, DEFAULT_CRED = "C", 3


def _tags(f):
    tags = f.get("tags")
    return frozenset(t for t in tags if isinstance(t, str)) if isinstance(tags, (list, tuple, set, frozenset)) else frozenset()


def grade_of(item):
    """`(來源可靠度, 資訊可信度)`:優先讀 `admiraltyBasis`,讀不到再解析 `admiralty` 字串(如 `B3`),都不行用預設 C3。"""
    basis = item.get("admiraltyBasis")
    basis = basis if isinstance(basis, dict) else {}
    rel, cred = basis.get("rel"), basis.get("cred")
    text = item.get("admiralty")
    if not (isinstance(rel, str) and rel in tuple(GRADES)) and isinstance(text, str) and text[:1] in tuple(GRADES):
        rel = text[0]
    if not (isinstance(cred, int) and not isinstance(cred, bool) and 1 <= cred <= 6):
        cred = int(text[1]) if isinstance(text, str) and len(text) == 2 and text[1] in "123456" else DEFAULT_CRED
    return (rel if isinstance(rel, str) and rel in tuple(GRADES) else DEFAULT_REL), cred


def conf_level(cred, rel):
    """回傳 `(order, 結果)`。"""
    if cred == 1:
        return 1, _CONF[1]
    if cred == 2 and rel in ("A", "B"):
        return 2, _CONF[2]
    if cred == 3 and rel in ("A", "B", "C"):
        return 3, _CONF[3]
    return 4, _CONF[4]


def verify(cred):
    if cred <= 2:
        return 1, _VERIFY[1]
    return (2, _VERIFY[2]) if cred == 3 else (3, _VERIFY[3])


def tw_level(item, *, text_china=False, taiwan_keyword=False, taiwan_content=False):
    """臺灣相關性,回傳 `(order, 結果)`。內文衍生量由呼叫端依監控名單算好傳入(探針直接注入)。"""
    tags = _tags(item)
    hits = {
        1: bool(item.get("matchedCompanies")),
        2: item.get("sourceKey") == "twcert",
        3: item.get("victimCountry") == "TW" and not judgment.country_conflict("TW", text_china, taiwan_keyword),
        4: bool(taiwan_content),
        5: item.get("sourceKey") == "twcert_news",
        6: "taiwan" in tags,
        7: bool(item.get("sectors")),
        8: True,
    }
    for order in sorted(_TW):
        if hits[order]:
            return order, _TW[order]
    raise LookupError("twLevel 沒有保底列")


def _names(item, key):
    return [c[key] for c in item.get("matchedCompanies") or [] if isinstance(c, dict) and isinstance(c.get(key), str)]


def tw_note(order, item, *, watchlist=None):
    """臺灣相關性的書面說明 `(中文, 英文)`;「無」為空字串。"""
    if order == 1:
        return "命中監控名單:" + "、".join(_names(item, "zh")), "Watchlist hit: " + ", ".join(_names(item, "en"))
    if order == 2:
        return "臺灣官方(TWCERT/CC)通告", "Taiwan official (TWCERT/CC) advisory"
    if order == 3:
        return "來源標記受害者位於臺灣", "Source tags victim located in Taiwan"
    if order == 4:
        # 判定用三欄串接後的文字；跨欄片語不歸給任一單欄。
        fields = (("title", "標題", "the title"), ("summary", "摘要", "the summary"),
                  ("assets", "受影響產品", "affected products"))
        hits = [field for field in fields if watchlist and watchlist.kw_hit(item.get(field[0]) or "", "taiwan")]
        if not hits:
            return "合併文字含臺灣關鍵字", "Taiwan keyword in the combined text"
        # 封存重判只保留仍有標題或摘要支持的舊版成對說明，避免純措辭改寫歷史。
        previous = item.get("assessment")
        legacy = ("內文含臺灣關鍵字", "Content mentions Taiwan keywords")
        if (item.get("firstSeen") and isinstance(previous, dict) and previous.get("twLevel") == "中"
                and (previous.get("twNoteZh"), previous.get("twNoteEn")) == legacy
                and any(key in ("title", "summary") for key, _, _ in hits)):
            return legacy
        _, zh, en = zip(*hits)
        return "、".join(zh) + "含臺灣關鍵字", "Taiwan keyword in " + " and ".join(en)
    if order == 5:
        # 由臺灣 CERT 轉載 ≠ 事件與臺灣相關(2026-10 審查)
        return "TWCERT/CC 轉載之國際資訊(內文未涉臺灣)", "International news syndicated by TWCERT/CC (no Taiwan nexus in content)"
    if order == 6:
        # 舊封存可能只有衍生標籤，無法據此還原受害者國別或關鍵字。
        return "依據 taiwan 標籤", "Based on the taiwan tag"
    if order == 7:
        return "涉及監控中之臺灣產業別", "Touches monitored Taiwan industry sectors"
    return "", ""


def action_row(facts):
    """建議行動,回傳 `(order, 文字)`。`facts` 需有 `priority`、`priorityRule`、`sopCode`、`twLevel`、`tags`、`cred`。"""
    priority = facts.get("priority")
    cred = facts.get("cred") if isinstance(facts.get("cred"), int) and not isinstance(facts.get("cred"), bool) else DEFAULT_CRED
    hits = {
        1: facts.get("priorityRule") == "R-COMPANY-VERIFY",
        2: facts.get("sopCode") in ("T-04", "T-06"),
        3: priority == "P0",
        4: priority == "P1",
        5: priority == "P2" and (facts.get("twLevel") in ("高", "中") or "kev" in _tags(facts)),
        6: priority == "P2" and cred >= 3,
        7: priority == "P2",
        8: priority == "P3" and cred >= 4,
        9: True,
    }
    for order in sorted(_ACTION):
        if hits[order]:
            return order, _ACTION[order]
    raise LookupError("action 沒有保底列")


def src_health(status):
    """來源狀態 `ok`/`derived`/無資料 → OK;`unconfigured` → Not configured;其餘 → Error。"""
    if status is None or status in ("ok", "derived"):
        return 1, _HEALTH[1]
    return (2, _HEALTH[2]) if status == "unconfigured" else (3, _HEALTH[3])


def assess(item, ctx, source_status):
    """回傳補上 `assessment` 的新項目(不改動輸入)。

    項目須已依序經過 `judge_tags`、`admiralty.rate`、`priority.judge_priority`、`sop.assign`。
    `source_status` 是這一輪各來源的狀態 `{sourceKey: 狀態}`(必傳:漏傳會讓失敗的來源顯示成 OK)。"""
    rel, cred = grade_of(item)
    china, taiwan_kw = judgment.china_vs_taiwan(judgment.item_text(item), ctx)
    tw_order, tw = tw_level(item, text_china=china, taiwan_keyword=taiwan_kw,
                            taiwan_content=judgment.taiwan_content(item, ctx))
    note_zh, note_en = tw_note(tw_order, item, watchlist=ctx.watchlist)
    facts = {"priority": item.get("priority"), "priorityRule": item.get("priorityRule"), "sopCode": item.get("action"),
             "twLevel": tw, "tags": item.get("tags"), "cred": cred}
    key = item.get("sourceKey")
    status = source_status.get(key) if isinstance(key, str) else None
    out = dict(item)
    out["assessment"] = {
        "confLevel": conf_level(cred, rel)[1], "verify": verify(cred)[1],
        "twLevel": tw, "twNoteZh": note_zh, "twNoteEn": note_en,
        "action": action_row(facts)[1], "srcHealth": src_health(status)[1],
    }
    return out
