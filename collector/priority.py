"""全球優先序判定(SPEC §6.5、INV-01~04、INV-06、INV-09、決議 D-1;只用標準函式庫)。

規則表(順序、代號、優先序、探針)在 `collector/rules_table.py`;這裡負責由項目導出規則要用的衍生量
(`leakClaim`、`isVuln`、`isIncident`、`edgeKeywordHit`、`taiwanContent`),呼叫規則表評估,再設定與優先序連動的欄位。

**項目須已依序經過**:`judge_tags`(標籤、`matchedCompanies`)→ `ConfirmationBook.apply`(確認狀態)→
`admiralty.rate`(`confidence`)→ 本模組。

**P0 的唯一入口**:`R-KEV-RANSOM`(機器判定)與確認清單(`independentConfirmation`,人工);本模組不設定
`independentConfirmation`(INV-03),只讀它。
"""
from collector import claims, judgment, rules_table

UNVERIFIED = "Unverified-CompanySpecific"
CONFIRMED = "Confirmed-CompanyCompromise"


def priority_facts(item, ctx):
    """項目加上規則要用的衍生量。衍生量一律覆蓋項目上同名的欄位(項目自帶的 `leakClaim` 之類不可信)。"""
    derived = {
        "leakClaim": claims.is_leak_claim(item, ctx.watchlist.match),
        "isVuln": "vuln" in (item.get("tags") or []),
        "isIncident": judgment.is_incident(item, ctx),
        "edgeKeywordHit": bool(ctx.watchlist.kw_hit(judgment.item_text(item), "edge")),
        "taiwanContent": judgment.taiwan_content(item, ctx),
    }
    return {**item, **derived}


def judge_priority(item, ctx):
    """回傳補上 `priority`、`priorityRule`、`claimStatus`、`unverifiedClaim` 的新項目(不改動輸入)。

    - `R-COMPANY-VERIFY`:`claimStatus = Unverified-CompanySpecific`,並加上衍生標籤 `company-verify`;
    - `R-WATCH-RANSOM-CONFIRMED`:`claimStatus = Confirmed-CompanyCompromise`;
    - 其餘規則不碰 `claimStatus`(確認清單套用時已清空)。"""
    hit = rules_table.evaluate_priority(priority_facts(item, ctx))
    unverified_claim = claims.is_unverified_claim(item, ctx.watchlist.match)
    out = dict(item)
    out["priority"] = hit["priority"]
    out["priorityRule"] = hit["priorityRule"]
    out["tags"] = list(item.get("tags") or [])
    if hit["priorityRule"] == "R-COMPANY-VERIFY":
        out["claimStatus"] = UNVERIFIED
        if "company-verify" not in out["tags"]:
            out["tags"].append("company-verify")
    elif hit["priorityRule"] == "R-WATCH-RANSOM-CONFIRMED":
        out["claimStatus"] = CONFIRMED
    out["unverifiedClaim"] = unverified_claim
    return out
