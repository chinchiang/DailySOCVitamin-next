"""來源 `cisa_kev`:CISA 已知遭利用漏洞目錄(SPEC §4.2、§5.2、§6.5 #1 #4;只用標準函式庫)。

官方 JSON 為主、GitHub 鏡像為備援,取近 `KEV_WINDOW_DAYS`(60)天收錄。用 `source_contract` 的外殼:
- 主網址回 HTML、結構不符、目錄為空、或有資料列卻沒有任何可解析的 `dateAdded`,都改用備援(S-4);
- 兩者都失敗才讓來源記 `error`。

`knownRansomwareCampaignUse` 只有 `Known` 才是「已知被勒索使用」;`Unknown` 不等於「未被勒索使用」
(AC-R02),所以 `kevRansom` 只在 `Known` 時為真,畫面對非 `Known` 一律寫「未知」,不寫「否」。

**尚未實作的欄位**(本切片刻意不產生,由後續票補齊,不假裝完整):見 `PENDING_FIELDS`。
勒索旗標翻轉(§6.5.1;M2 第 11 張):比對在 `kev_flags`;這裡把收錄窗外翻轉的舊條目補進本輪(`KevFlagRound`)。
**不在本切片**:與 NVD/EUVD 的 CVE 合併(M2)。
"""
from datetime import timedelta

from collector import dates, judgment, kev_flags, rules_table as rt, source_contract as sc
from collector.ids import make_id

KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
KEV_MIRROR_URL = "https://raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json"
KEV_WINDOW_DAYS = rt.PARAMS["kevWindowDays"]
RANSOM_FIELD = kev_flags.RANSOM_FIELD
KEV_HOME = "https://www.cisa.gov/known-exploited-vulnerabilities-catalog"
SUMMARY_MAX = 400

SPEC = sc.SourceSpec("cisa_kev", 1, "CISA KEV 已知遭利用漏洞", "CISA Known Exploited Vulnerabilities")

# 規格 §5.2 的項目欄位中,本切片還沒有產生的(之後的票補齊):
PENDING_FIELDS = (
    "mergedIds", "corroboration", "sourceTags", "sectors", "matchedCompanies",          # 第 7、17、18 張
    "cvss",                                                                              # KEV 目錄沒有分數
    "epss", "epssMeta",                                                                  # 由 `collector/epss.py` 在判定前補上(M4 第 06 張)
    "admiralty", "admiraltyBasis", "confidence", "priority", "priorityRule",             # 判定層(judge_chain)
    "action", "owner", "sla", "assessment",                                              # 第 13 張
    "transitionStatus", "transition", "isNew",                                           # 主流程(transition.py)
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
    """目錄條目 → 項目(規格 §5.2 中本切片已實作的欄位)。`priority`/`priorityRule` 由判定層(`judge_chain`)補上。"""
    cve = _text(row.get("cveID")).strip()
    return {
        "id": make_id("kev", row.get("cveID")),
        "date": dates.to_iso(added),
        "dateInferred": False,
        "title": f"{cve} — {_text(row.get('vulnerabilityName'))}",
        "summary": _text(row.get("shortDescription"))[:SUMMARY_MAX],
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


class KevFlagRound:
    """一輪的勒索旗標翻轉(§6.5.1)。輸入:上一輪快照(`kev_flags.Snapshot`,None 為首次執行)、讀快照時的問題
    (損毀時;決議 F3)、合併前封存的最後判定(補進時取回原項目;決議 F1)。

    `collect` 成功後 `snapshot` 是要寫回的新快照(問題已記進健康列);KEV 取得失敗時 `snapshot` 維持 None,
    快照不動(AC-V02),已知的翻轉改由 `carried` 從上一輪帶回,讀快照的問題由主流程記成整輪警示。"""

    def __init__(self, previous, problem, archived):
        self.previous, self.problem, self.archived = previous, problem, archived or {}
        self.snapshot = None

    def carried(self, previous_by_id, now):
        """KEV 取得失敗的一輪:上一輪快照裡仍有效的翻轉,自上一輪(優先)或封存帶回原項目,不讓 P0 消失一輪。"""
        if self.previous is None:
            return []
        out = []
        for cve in sorted(self.previous.known_flips(now)):
            iid = make_id("kev", cve)
            rec = previous_by_id.get(iid) or self.archived.get(iid)
            if rec:
                out.append(_item_base(rec))
        return out


ARCHIVE_ONLY = ("firstSeen", "lastSeen")            # 封存的紀錄欄位,不是項目欄位
FLIP_KEV_FIELDS = ("kevDueDate", "kevRequiredAction", "assets")


def _item_base(rec):
    """上一輪或封存的紀錄 → 重新判定用的項目:剝衍生標籤(判定時重算)、去掉封存的紀錄欄位。"""
    return {k: v for k, v in judgment.strip_derived_tags(rec).items() if k not in ARCHIVE_ONLY}


def _date_added(row):
    return _text(row.get("dateAdded")).strip() or None


def _flip_record(row, detected_at):
    return {"detectedAt": detected_at, "dateAdded": _date_added(row)}


def flip_item(row, detected_at, archived, now):
    """收錄窗外翻轉為 Known 的舊條目(決議 F1、F5):沿用原 id;封存有原項目就以它為底,KEV 欄位取當輪目錄;
    日期取偵測時點,原收錄日記在 `kevRansomFlip`,摘要前置說明(總長仍是 `SUMMARY_MAX`)。"""
    detected = dates.parse_date(detected_at, now=now) or now
    fresh = build_item(row, detected)
    if archived:
        base = _item_base(archived)
        base.update({k: fresh[k] for k in FLIP_KEV_FIELDS})
        base.update(date=fresh["date"], dateInferred=False)
    else:
        base = fresh
    note = (f"【KEV 勒索旗標翻轉】CISA 已將此漏洞改標為「已知遭勒索活動利用」"
            f"(偵測於 {dates.to_taipei(detected).date().isoformat()};原收錄 {_date_added(row) or '—'})。")
    return {**base, "summary": (note + _text(row.get("shortDescription")))[:SUMMARY_MAX], "kevRansom": True,
            "kevRansomFlip": _flip_record(row, detected_at)}


def _apply_flips(ctx, flags, rows, items, now):
    outcome = kev_flags.evaluate(flags.previous, rows, now)
    for problem in (flags.problem, outcome.problem):
        if problem:
            ctx.note(problem)                       # 健康列降級＋run-status 警示(§6.5.1)
    flags.snapshot = outcome.snapshot
    by_cve = {i["cve"]: i for i in items if i.get("cve")}
    for cve, it in by_cve.items():                  # 異常時窗內條目雙向沿用上一輪(否則 P0 整批跳動)
        it["kevRansom"] = outcome.ransom(cve, it["kevRansom"])
    extra = []
    rows_by_cve = {_text(r.get("cveID")).strip(): r for r in rows}
    for cve, at in sorted(outcome.snapshot.flips.items()):
        row = rows_by_cve.get(cve)
        if row is None:
            continue
        if cve in by_cve:                           # 仍在收錄窗內:目錄已帶 kevRansom,只補翻轉紀錄
            by_cve[cve]["kevRansomFlip"] = _flip_record(row, at)
            continue
        extra.append(flip_item(row, at, flags.archived.get(make_id("kev", row.get("cveID"))), now))
    return items + extra


def collect(ctx, fetch, now, *, flags=None):
    """來源函式(交給 `Run.collect`)。`fetch(url)` 回傳有 `.body` 與 `.status` 的物件;`flags` 是本輪的 `KevFlagRound`
    (None 時不處理翻轉)。"""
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
    items = [build_item(row, added) for row, added in kept]
    return _apply_flips(ctx, flags, rows, items, now) if flags is not None else items
