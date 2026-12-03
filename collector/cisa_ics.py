"""來源 `cisa_ics`:CISA ICS 工控系統通告(SPEC §4.2 T4;M4 第 03 張)。只用標準函式庫。

資料取自 CISA 官方的 CSAF 發布庫(GitHub `cisagov/CSAF`,TLP:WHITE):`changes.csv` 列出每份通告的路徑與時間,再逐份抓通告的 JSON。
不直接抓 cisa.gov:它對 GitHub Actions 的 IP 一律回 403(舊系統 2026-09-30 的實測);CSAF 庫與網站同步發布。

擁有者 2026-11-29 裁示:
  - **視窗 7 天、上限 40**(`rules_table.PARAMS`)。通告發布很不平均(2026-10～11 每週 2～50 則);舊系統的 14 天在發布集中的週會截斷。
    上限算的是列出的通告:被撤銷與只有格式修訂的不佔名額(由新到舊逐則讀,列滿 40 則就停;沒讀到的記為截斷)。
  - **取 CVE、CVSS、產品**(比照 `twcert`):`cve` 取第一個、`cvss` 取最高分、`assets` 是廠商與產品名;全部 CVE 寫在摘要開頭。舊系統只取標題與摘要。
  - **不做備援 feed**:舊系統在 CSAF 失敗時退回 cisa.gov 的 feed 與 Google News 鏡像;前者在線上被 403 擋下,後者只有標題。
    CSAF 抓不到就記為這個來源失敗,下一輪再試(它不是關鍵來源)。

  - **只有格式修訂的不算新**:CISA 會整批重發舊通告(2026-11-18 有 24 則 2017～2025 年的通告被標上當天的時間,修訂說明是
    「Revision - Correcting encoding conversions」)。最新一筆修訂說明以「Revision -」開頭時,改用前一筆實質修訂(初次發布、
    「Update A - …」、「CISA Republication …」)的日期判斷是否在視窗內:不在就不列、備註記下編號;在視窗內的照常列出,日期用實質修訂的。

失敗的界線(INV-20、AC-S04):`changes.csv` 抓不到、或一列通告都認不出來(格式改版)→ 來源失敗;個別通告抓不到或看不懂 → 略過那一則並留
降級備註;視窗內的通告全部失敗、或抓完清單預算就用盡(一則都沒讀到)→ 來源失敗。視窗內沒有通告是正常的(有過一整週只有 3 則)。

撤銷(SPEC §4.2;2026-09 的實例 ICSA-26-209-02):CSAF 的 `tracking.status` 仍是 `final`,不能靠它;實際靠的是摘要(「This advisory is
revoked…」)。最新一筆修訂說明寫「Revoked advisory …」時也算(那個實例的撤銷修訂之後又多了一筆例行的重發修訂,所以只看修訂紀錄會漏)。
只認「通告被撤銷」的句型——內文提到被撤銷的憑證、撤下的產品不算。被撤銷的通告不列出,備註記下編號。

標題一律附上通告編號(「… (ICSA-26-328-03)」):CISA 會在同一天發出標題完全相同的不同通告(ICSA-26-274-04 與 -05,CVE 不同),
去重以「同來源、同標題、7 天內」併卡,不區分就會掉一則。

帶了 CVSS 與產品之後,判定層會多兩種結果(舊系統沒有):命中邊界設備關鍵字且 CVSS ≥ 9 的通告落在 `R-CVSS-EDGE`(優先序同為 P2);
產品含 Microsoft 產品名的通告會多 `msft` 標籤。

項目的 id 沿用舊系統(`make_id("ics", 通告頁網址)`),封存不會出現重複。醫療器材通告(ICSMA)的網址是 `ics-medical-advisories/…`
——舊系統一律寫成 `ics-advisories/…`,所以 ICSMA 的 id 與舊系統不同(舊封存裡的 ICSMA 紀錄不會被新紀錄接上)。
"""
import re
from dataclasses import dataclass, field
from datetime import timedelta

from collector import dates, rules_table as rt, source_contract as sc
from collector.ids import make_id

SPEC = sc.SourceSpec("cisa_ics", 4, "CISA ICS 工控系統通告", "CISA ICS Advisories")
BASE_URL = "https://raw.githubusercontent.com/cisagov/CSAF/develop/csaf_files/OT/white/"
WINDOW_DAYS = rt.PARAMS["cisaIcsWindowDays"]
CAP = rt.PARAMS["cisaIcsCap"]
PAGE_TIMEOUT_SEC = 30
SUMMARY_MAX = 400
ASSETS_MAX_PRODUCTS = 6
SOURCE_NAME = "CISA ICS Advisory"
TAGS = ("ot",)

_ROW = re.compile(r'^"(\d{4}/(icsm?a-\d{2}-\d{3}-\d{2}[a-z]?)\.json)","([^"]+)"$', re.I)
_REVOKED = re.compile(r"\badvisory\s+(?:is|was|has\s+been)\s+(?:revoked|withdrawn)\b|\b(?:revoked|withdrawn)\s+(?:this\s+|the\s+)?advisory\b", re.I)
_COSMETIC = re.compile(r"^\s*Revision\s*[-–—:]", re.I)      # CISA 對格式修正的固定寫法;實質更新寫「Update A - …」「… Republication …」
_PAGE = "https://www.cisa.gov/news-events/{section}/{code}"


def page_url(code):
    """通告頁的正規網址;醫療器材通告(ICSMA)在另一個區段。"""
    section = "ics-medical-advisories" if code.startswith("icsma") else "ics-advisories"
    return _PAGE.format(section=section, code=code)


def parse_changes(text):
    """`changes.csv` → `[(路徑, 通告編號(小寫), 時間字串)]`,照檔案裡的順序;同一通告多列只留時間最新的一列。
    一列通告都認不出來 → `SourceFailure`(格式改版不得以「0 筆、ok」呈現)。"""
    newest = {}
    for line in str(text).splitlines():
        m = _ROW.match(line.strip())
        if not m:
            continue
        code = m.group(2).lower()
        if code not in newest or m.group(3) > newest[code][2]:            # 時間是同一格式的 ISO 字串,字典序即時間序
            newest[code] = (m.group(1), code, m.group(3))
    if not newest:
        raise sc.SourceFailure("bad_shape", "changes.csv 沒有任何可辨識的通告列")
    return list(newest.values())


@dataclass
class Advisory:
    title: str
    summary: str
    released: str                   # `tracking.current_release_date`(原字串);沒有就是 None
    url: str
    cves: list = field(default_factory=list)
    cvss: float = None
    products: list = field(default_factory=list)
    revoked: bool = False
    cosmetic: bool = False          # 最新一筆修訂只是格式修正
    substantive: str = None         # `cosmetic` 時:最後一筆實質修訂的日期(原字串);找不到就是 None


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _dicts(value):
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def _products(branches, vendor=""):
    """產品樹 → 「廠商 產品」字串(不含版本);照出現順序、不重複。"""
    out = []
    for node in _dicts(branches):
        name, category = _text(node.get("name")), node.get("category")
        if category == "vendor":
            out += _products(node.get("branches"), name)
        elif category == "product_name":
            if name:                                             # 產品名已含廠商名(或兩者同名)時不重複
                out.append(name if not vendor or name.lower().startswith(vendor.lower()) else f"{vendor} {name}")
        else:
            out += _products(node.get("branches"), vendor)
    return list(dict.fromkeys(out))


def _scores(vulnerabilities):
    for vuln in vulnerabilities:
        for entry in _dicts(vuln.get("scores")):
            for key in ("cvss_v3", "cvss_v4", "cvss_v2"):
                score = entry.get(key).get("baseScore") if isinstance(entry.get(key), dict) else None
                if isinstance(score, (int, float)) and not isinstance(score, bool) and 0 <= score <= 10:
                    yield float(score)


def parse_advisory(data, code):
    """一份 CSAF 通告(已解析的 JSON)→ `Advisory`。沒有 `document` 物件 → `SourceFailure`;其餘欄位缺漏或型別不對就留空。"""
    doc = data.get("document") if isinstance(data, dict) else None
    if not isinstance(doc, dict):
        raise sc.SourceFailure("bad_shape", "CSAF 文件缺少 document 物件")
    tracking = doc.get("tracking") if isinstance(doc.get("tracking"), dict) else {}
    summary = next((_text(n.get("text")) for n in _dicts(doc.get("notes")) if n.get("category") == "summary"), "")
    revisions = _dicts(tracking.get("revision_history"))
    latest_revision = _text(revisions[-1].get("summary")) if revisions else ""
    cosmetic = bool(_COSMETIC.match(latest_revision))
    real_dates = [_text(r.get("date")) for r in revisions if not _COSMETIC.match(_text(r.get("summary")))]
    name = _text(doc.get("title"))
    vulnerabilities = _dicts(data.get("vulnerabilities"))
    tree = data.get("product_tree") if isinstance(data.get("product_tree"), dict) else {}
    scores = list(_scores(vulnerabilities))
    return Advisory(
        title=f"{name} ({code.upper()})" if name else code.upper(),     # 附編號:同標題的不同通告才不會被去重併掉(見檔頭)
        summary=summary,
        released=_text(tracking.get("current_release_date")) or None,
        url=page_url(code),                                     # 一律由編號組出;不採信通告自帶的連結(真實通告的 self 連結就是這個網址)
        cves=[c for c in (_text(v.get("cve")) for v in vulnerabilities) if c],
        cvss=max(scores) if scores else None,
        products=_products(tree.get("branches")),
        revoked=bool(_REVOKED.search(summary) or _REVOKED.search(latest_revision)),
        cosmetic=cosmetic,
        substantive=(real_dates[-1] or None) if cosmetic and real_dates else None,
    )


def _item(adv, listed, now, effective=None):
    released = dates.parse_date(adv.released, now=now) if adv.released else None
    when = effective or released or listed
    summary = adv.summary
    if adv.cves:
        summary = ("CVE:" + ", ".join(adv.cves) + (" | " + summary if summary else ""))
    item = {
        "id": make_id("ics", adv.url),                           # 與舊系統相同(ICSMA 除外,見檔頭)
        "date": dates.to_iso(when or now),
        "dateInferred": when is None,
        "title": adv.title,
        "summary": summary[:SUMMARY_MAX].strip(),
        "url": adv.url,
        "tier": SPEC.tier,
        "sourceKey": SPEC.key,
        "sources": [{"name": SOURCE_NAME, "url": adv.url}],
        "tags": list(TAGS),
    }
    if adv.cves:
        item["cve"] = adv.cves[0]
    if adv.cvss is not None:
        item["cvss"] = adv.cvss
    if adv.products:
        item["assets"] = "; ".join(adv.products[:ASSETS_MAX_PRODUCTS])
    return item


def collect(ctx, fetch, now):
    """來源函式(交給 `Run.collect`)。`fetch(url, timeout=…, expect=…)` 回傳有 `.body` 與 `.status` 的物件。"""
    get_json = sc.tracked(fetch, ctx, expect="json")
    get_csv = sc.tracked(fetch, ctx, expect=None)             # changes.csv 是 CSV:不宣告格式(擁有者 2026-12-03 裁示)

    body = bytes(get_csv(BASE_URL + "changes.csv", timeout=ctx.budget.timeout(PAGE_TIMEOUT_SEC)).body)
    rows = parse_changes(body.decode("utf-8", errors="replace"))
    sc.require_parseable_dates(rows, lambda row: row[2], now=now)
    cutoff = now - timedelta(days=WINDOW_DAYS)
    # 清單是整份歷史(四千多列):先留視窗內的,健康表的原始筆數才是「視窗內的通告數」;時間看不懂的列不採計
    dated = [(row, when) for row, when in ((row, dates.parse_date(row[2], now=now)) for row in rows) if when is not None and when >= cutoff]
    # 上限算的是「列出的通告」:被撤銷與只有格式修訂的不佔名額(否則整批重發的舊通告會擠掉新通告),所以這裡只排序、不截斷
    kept = ctx.apply(sc.finalize_items(dated, date_of=lambda e: e[1]))
    items, failed, revoked, reissued, skipped = [], [], [], [], 0
    for position, ((path, code, _), listed) in enumerate(kept):
        if len(items) >= CAP:
            ctx.truncated = len(kept) - position
            ctx.note(f"視窗內的通告超過上限 {CAP} 則,只取最新的 {CAP} 則(另有 {ctx.truncated} 則未列)")
            break
        if ctx.budget.exhausted():
            skipped += 1
            continue
        try:
            adv = parse_advisory(sc.parse_json_body(bytes(get_json(BASE_URL + path, timeout=ctx.budget.timeout(PAGE_TIMEOUT_SEC)).body)),
                                 code)
        except Exception as exc:  # noqa: BLE001 —— 個別通告失敗只影響那一則(INV-20)
            failed.append(f"{code} → {type(exc).__name__}: {exc}")
            continue
        if adv.revoked:
            revoked.append(code)
            continue
        effective = dates.parse_date(adv.substantive, now=now) if adv.substantive else None
        if effective is not None and effective < cutoff:          # 舊通告只被修了格式:不算新(日期看不懂時照常列出)
            reissued.append(code)
            continue
        items.append(_item(adv, listed, now, effective))
    attempted = len(kept) - skipped - (ctx.truncated or 0)
    if kept and not attempted:
        raise sc.SourceFailure("budget", f"清單取得後時間預算就用盡,{len(kept)} 則通告一則都沒讀到")
    if attempted and len(failed) == attempted:
        raise sc.SourceFailure("bad_shape", f"{attempted} 則通告全部無法取得:{failed[0]}")
    if failed:
        ctx.note(f"{len(failed)}/{attempted} 則通告無法取得,本輪略過:{failed[0]}")
    if revoked:
        ctx.note(f"{len(revoked)} 則通告已被撤銷,不列出:{', '.join(revoked)}")
    if reissued:
        ctx.note(f"{len(reissued)} 則舊通告只有格式修訂,不列出:{', '.join(reissued)}")
    if skipped:
        ctx.note(f"超過時間預算,{skipped} 則通告未取得")
    return items
