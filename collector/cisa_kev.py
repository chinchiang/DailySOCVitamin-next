"""來源 `cisa_kev`:CISA 已知遭利用漏洞目錄(SPEC §4.2、§5.2、§6.5 #1 #4;只用標準函式庫)。

官方 JSON 為主、GitHub 鏡像為備援,取近 `KEV_WINDOW_DAYS`(60)天收錄。用 `source_contract` 的外殼:
- 主網址回 HTML、結構不符、目錄為空、或有資料列卻沒有任何可解析的 `dateAdded`,都改用備援(S-4);
- 兩者都失敗才讓來源記 `error`。

`knownRansomwareCampaignUse` 只有 `Known` 才是「已知被勒索使用」;`Unknown` 不等於「未被勒索使用」
(AC-R02),所以 `kevRansom` 只在 `Known` 時為真,畫面對非 `Known` 一律寫「未知」,不寫「否」。

**尚未實作的欄位**(本切片刻意不產生,由後續票補齊,不假裝完整):見 `PENDING_FIELDS`。
**不在本切片**:勒索旗標翻轉(§6.5.1,M2)、與 NVD/EUVD 的 CVE 合併(M2)。
"""
from datetime import timedelta

from collector import dates, rules_table, source_contract as sc
from collector.ids import make_id

KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
KEV_MIRROR_URL = "https://raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json"
KEV_WINDOW_DAYS = 60
RANSOM_FIELD = "knownRansomwareCampaignUse"
KEV_HOME = "https://www.cisa.gov/known-exploited-vulnerabilities-catalog"

SPEC = sc.SourceSpec("cisa_kev", 1, "CISA KEV 已知遭利用漏洞", "CISA Known Exploited Vulnerabilities")

# 規格 §5.2 的項目欄位中,本切片還沒有產生的(之後的票補齊):
PENDING_FIELDS = (
    "mergedIds", "corroboration", "sourceTags", "sectors", "matchedCompanies",          # 第 7、17、18 張
    "cvss", "epss", "epssMeta",                                                          # 第 3 層來源(M2)
    "admiralty", "admiraltyBasis", "confidence",                                         # 第 9 張
    "action", "owner", "sla", "assessment",                                              # 第 13 張
    "transitionStatus", "transition", "isNew",                                           # M2
    "independentConfirmation", "confirmationSources", "claimStatus", "confirmationRetractions",  # 第 8 張
    "unverifiedClaim",
)


def _text(value):
    """第三方欄位一律先轉成字串:數字、None、巢狀物件都不得讓整輪出錯,None 也不得變成字串 "None"。"""
    if value is None:
        return ""
    return value if isinstance(value, str) else str(value)


def parse_catalog(body):
    """官方或鏡像的回應 → 目錄資料列。結構不符、目錄為空、沒有任何可解析日期都丟 `SourceFailure`。"""
    data = sc.parse_json_body(body, lambda d: isinstance(d, dict) and isinstance(d.get("vulnerabilities"), list))
    rows = [r for r in data["vulnerabilities"] if isinstance(r, dict)]
    if not rows:                                   # 目錄為空或沒有任何有效條目:不得記成「正常 0 筆」
        raise sc.SourceFailure("bad_shape", "目錄沒有任何有效條目")
    return sc.require_parseable_dates(rows, lambda r: r.get("dateAdded"))


def build_item(row, added):
    """目錄條目 → 項目(規格 §5.2 中本切片已實作的欄位),再由規則表補上 `priority`/`priorityRule`。"""
    cve = _text(row.get("cveID")).strip()
    item = {
        "id": make_id("kev", row.get("cveID")),
        "date": dates.to_iso(added),
        "dateInferred": False,
        "title": f"{cve} — {_text(row.get('vulnerabilityName'))}",
        "summary": _text(row.get("shortDescription"))[:400],
        "url": f"https://www.cve.org/CVERecord?id={cve}",
        "tier": 1,
        "sourceKey": "cisa_kev",
        "sources": [{"name": "CISA KEV", "url": KEV_HOME}],
        "tags": ["kev", "vuln"],
        "assets": f"{_text(row.get('vendorProject'))} {_text(row.get('product'))}".strip(),
        "cve": cve or None,
        "kevDueDate": _text(row.get("dueDate")) or None,
        "kevRequiredAction": _text(row.get("requiredAction"))[:300],
        "kevRansom": _text(row.get(RANSOM_FIELD)).strip() == "Known",
    }
    return rules_table.apply_priority(item)


def collect(ctx, fetch, now):
    """來源函式(交給 `Run.collect`)。`fetch(url)` 回傳有 `.body` 與 `.status` 的物件。"""
    def tracked_fetch(url):
        response = fetch(url)
        ctx.http = getattr(response, "status", None)
        return response

    rows, _ = sc.fetch_with_fallback([KEV_URL, KEV_MIRROR_URL], tracked_fetch, parse_catalog, note=ctx.note)
    entries = []
    for row in rows:
        added = dates.parse_date(row.get("dateAdded"), now=now)
        if added is not None:
            entries.append((row, added))
    cutoff = now - timedelta(days=KEV_WINDOW_DAYS)
    result = sc.finalize_items(entries, date_of=lambda e: e[1], cutoff=cutoff)
    result.raw = len(rows)                     # 健康列的 raw ＝ 目錄總筆數(之後也當 kevCatalogTotal)
    kept = ctx.apply(result)
    return [build_item(row, added) for row, added in kept]
