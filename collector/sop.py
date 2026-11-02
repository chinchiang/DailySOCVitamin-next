"""處置對映(SPEC §6.6、決議 D-2、D-6、D-8;只用標準函式庫)。

依 `rules_table.SOP` 的順序評估,首個命中即定案,回傳處置代號(項目的 `action` 欄位)、Owner 與初動 SLA。
**本系統只給處置建議與責任歸屬,不執行阻擋**:`T-04`、`T-06` 的卡片不攜帶逐筆 IOC。

- `T-07`、`T-08` 是保留代號,規則表裡沒有任何一列會指派它們(任何輸入下都不得被指派);
- `T-03` 有觸發條件(`credential` 標籤),目前沒有來源會設定該標籤,所以實際上休眠,但規則可測試;
- 舊的 ThreatFox 彙總卡沒有 `iocStats` 時視為 `c2HighConfidence = 0` → `T-04`,不得崩潰。

條件的實作以 `order` 對應規則表的列;代號、Owner 與 SLA 的字串全部來自規則表(黃金檔)。
"""
import math

from collector import judgment, rules_table

_ROWS = {row["order"]: row for row in rules_table.SOP}
_ORDERED = sorted(_ROWS)
EDGE_KEY = "edge"


def _tags(f):
    tags = f.get("tags")
    return frozenset(t for t in tags if isinstance(t, str)) if isinstance(tags, (list, tuple, set, frozenset)) else frozenset()


def _tier(f):
    tier = f.get("tier")
    return tier if isinstance(tier, int) and not isinstance(tier, bool) else None


def _c2_high_confidence(f):
    """高信心 C2 數量;沒有 `iocStats`(舊彙總卡)或型別不對一律視為 0。"""
    stats = f.get("iocStats")
    n = stats.get("c2HighConfidence") if isinstance(stats, dict) else None
    return n if isinstance(n, (int, float)) and not isinstance(n, bool) and math.isfinite(n) else 0


def _conditions(f):
    tags = _tags(f)
    kev = "kev" in tags
    return {
        1: f.get("priorityRule") == "R-COMPANY-VERIFY",
        2: kev and f.get("edgeKeywordHit") is True,
        3: "ot" in tags and (kev or _tier(f) in (1, 4)),
        4: "credential" in tags,
        5: bool(f.get("matchedCompanies")) or ("ransom" in tags and "taiwan" in tags),
        6: kev,
        7: "darkweb" in tags,
        8: "ioc" in tags and f.get("sourceKey") == "threatfox" and _c2_high_confidence(f) > 0,
        9: "ioc" in tags,
        10: True,
    }


def sop_row(facts):
    """命中的規則列:回傳規則表上的那一列(`order`、`code`、`owner`、`sla`…)。"""
    hits = _conditions(facts)
    for order in _ORDERED:
        if hits[order]:
            return _ROWS[order]
    raise LookupError("處置對映沒有任何一列命中(最後一列必須是保底)")


def sop_facts(item, ctx):
    """項目加上規則要用的衍生量:`edgeKeywordHit` 只看**標題與資產**(不看摘要,§6.6 第 2 列)。"""
    title = item.get("title") if isinstance(item.get("title"), str) else ""
    assets = item.get("assets") if isinstance(item.get("assets"), str) else ""
    return {**item, "edgeKeywordHit": bool(ctx.watchlist.kw_hit(f"{title} {assets}", EDGE_KEY))}


def assign(item, ctx):
    """回傳補上 `action`(處置代號)、`owner`、`sla` 的新項目(不改動輸入)。

    項目須已有 `priorityRule`(`priority.judge_priority`)與標籤(`judgment.judge_tags`)。"""
    row = sop_row(sop_facts(item, ctx))
    out = dict(item)
    out["action"] = row["code"]
    out["owner"] = row["owner"]
    out["sla"] = row["sla"]
    return out
