"""來源 `euvd`:ENISA 歐盟漏洞資料庫的「已遭利用」清單(SPEC §4.2 T1;M4 第 07 張)。只用標準函式庫。

EUVD 標為「已遭利用」的漏洞與 KEV 同級:項目帶固定標籤 `exploited`,判定為 P1(`R-EXPLOITED-AUTH`);
同一個 CVE 也在 KEV/NVD 時由去重併成一張並互補欄位(§6.10)。不是關鍵來源。

擁有者 2026-11-30 裁示:**視窗看「遭利用日期」**(`exploitedSince`),21 天(`params.euvdWindowDays`)。
舊系統與原規格看發布日(search 端點的 `fromDate`/`toDate` 篩的是發布日):2026-11-30 的實測,發布日在 21 天內的 19 筆,
但遭利用日期在 21 天內的有 39 筆——多出來的是早就發布、最近才被確認遭利用的舊漏洞(例:2023 年發布、2026-11-25 才列入)。
做法:查詢不帶日期;端點依**更新日由新到舊**回傳,取最新的幾頁(每頁 100、最多 3 頁),再以遭利用日期篩。
某一頁最舊的更新日已在視窗之前就停(後面不可能有視窗內才列入的);實測 39 筆全在第一頁。
沒有遭利用日期的紀錄以發布日判斷。項目的日期是遭利用日期。

失敗的界線:search 第一頁抓不到或不是預期的結構 → 退回舊端點 `exploitedvulnerabilities`(只回最新數筆、沒有產品)並備註降級(AC-S01);
兩者都失敗 → 來源失敗。第二頁以後失敗、頁數上限、時間預算造成的缺頁 → 保住已取得的並備註「覆蓋率偏低」(結論寫在備註最前面)。
有資料卻沒有任何一筆日期可讀 → 來源失敗;個別紀錄日期讀不到、或編號不是 `EUVD-年-數字`(網址由編號組出)→ 略過並備註。

欄位沿用舊系統:id 是 `make_id("euvd", EUVD 編號)`;標題「編號 — 廠商 產品 · CVE — EUVD 確認遭利用漏洞」;`cve` 取別名裡的第一個
CVE、`cvss` 取 `baseScore`、`assets` 是「廠商 產品」(去重、最多 3 個;產品名已含廠商名時不重複)。
舊系統在清單沒帶產品時會逐筆再查單筆端點——search 端點現在已帶產品(實測 19/19),不再查;沒有產品的只列廠商。
"""
import re
from datetime import timedelta

from collector import dates, rules_table as rt, source_contract as sc
from collector.ids import make_id

SPEC = sc.SourceSpec("euvd", 1, "EUVD 歐盟漏洞資料庫(已遭利用)", "ENISA EUVD exploited vulnerabilities")
API = "https://euvdservices.enisa.europa.eu/api/"
FALLBACK_URL = API + "exploitedvulnerabilities"
SITE_URL = "https://euvd.enisa.europa.eu"
WINDOW_DAYS = rt.PARAMS["euvdWindowDays"]
PAGE_SIZE = 100                    # search 端點每頁的上限
MAX_PAGES = 3
REQUEST_TIMEOUT_SEC = 45
SUMMARY_MAX = 400
ASSETS_MAX = 3
SOURCE_NAME = "ENISA EUVD"
TAGS = ("vuln", "exploited")
_ID = re.compile(r"EUVD-[0-9]{4}-[0-9]{1,12}\Z")
_CVE = re.compile(r"CVE-[0-9]{4}-[0-9]{4,19}", re.I)
_PLACEHOLDERS = {"n/a", "na", "unknown", "-"}


def page_url(page):
    return f"{API}search?exploited=true&size={PAGE_SIZE}&page={page}"


def _is_page(data):
    return isinstance(data, dict) and isinstance(data.get("items"), list)


def _name(node, key):
    inner = node.get(key) if isinstance(node, dict) else None
    name = inner.get("name") if isinstance(inner, dict) else None
    name = name.strip() if isinstance(name, str) else ""
    return "" if name.lower() in _PLACEHOLDERS else name


def affected(row):
    """「廠商 產品」字串(去重、最多 `ASSETS_MAX` 個);沒有產品時列廠商;都沒有回空字串。"""
    def entries(field):
        return row[field] if isinstance(row.get(field), list) else []
    out = []
    for entry in entries("enisaIdProduct"):
        product = _name(entry, "product")
        vendor = _name(entry.get("product") if isinstance(entry, dict) else None, "vendor")
        if product:
            out.append(product if not vendor or product.lower().startswith(vendor.lower()) else f"{vendor} {product}")
    if not out:
        out = [_name(entry, "vendor") for entry in entries("enisaIdVendor")]
    return ", ".join(list(dict.fromkeys(x for x in out if x))[:ASSETS_MAX])


def _score(value):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 10 else None


def collect(ctx, fetch, now):
    """來源函式(交給 `Run.collect`)。`fetch(url, timeout=…)` 回傳有 `.body` 與 `.status` 的物件。"""
    cutoff = now - timedelta(days=WINDOW_DAYS)

    def get(url, shape):
        response = fetch(url, timeout=ctx.budget.timeout(REQUEST_TIMEOUT_SEC))
        ctx.http = getattr(response, "status", None)
        return sc.parse_json_body(bytes(response.body), shape)

    try:
        rows, short = _search(ctx, get, cutoff, now)
    except Exception as exc:  # noqa: BLE001 —— search 失敗改用舊端點(AC-S01);它也失敗才算來源失敗
        ctx.note(f"search 端點失敗,改用備援 exploitedvulnerabilities(只回最新數筆,覆蓋不全):{type(exc).__name__}: {exc}")
        data = get(FALLBACK_URL, lambda d: isinstance(d, list) or _is_page(d))
        rows, short = (data if isinstance(data, list) else data["items"]), None
    if short:
        ctx.note(short)                                           # 在其他備註之前寫:健康表只留備註的前幾百字
    rows = [r for r in rows if isinstance(r, dict)]
    sc.require_parseable_dates(rows, lambda r: r.get("exploitedSince") or r.get("datePublished"), now=now)

    dated, undated, bad_ids = [], 0, 0
    for r in rows:
        when = dates.parse_date(r.get("exploitedSince"), now=now) or dates.parse_date(r.get("datePublished"), now=now)
        if when is None:
            undated += 1
        elif when >= cutoff:
            if isinstance(r.get("id"), str) and _ID.match(r["id"].strip()):
                dated.append((r, when))
            else:
                bad_ids += 1
    if undated:
        ctx.note(f"{undated} 筆的日期讀不到,略過")
    if bad_ids:
        ctx.note(f"{bad_ids} 筆的編號不是 EUVD 編號,略過")
    items, seen = [], set()
    for r, when in ctx.apply(sc.finalize_items(dated, date_of=lambda pair: pair[1])):   # 由新到舊;原始筆數是視窗內的筆數
        vid = r["id"].strip()
        if vid not in seen:
            seen.add(vid)
            items.append(_item(r, vid, when))
    return items


def _search(ctx, get, cutoff, now):
    """取最新更新的幾頁。回傳 `(紀錄, 缺頁的備註或 None)`;第一頁失敗時例外往外丟(由呼叫端改用備援)。"""
    rows, total = [], None
    for page in range(MAX_PAGES):
        try:
            data = get(page_url(page), _is_page)
        except Exception as exc:  # noqa: BLE001 —— 第二頁以後失敗:保住前面的
            if page == 0:
                raise
            return rows, f"覆蓋率偏低:EUVD 回報 {total} 筆,第 {page + 1} 頁取得失敗({type(exc).__name__}),只取得較新的 {len(rows)} 筆"
        batch = data["items"]
        rows += batch
        reported = data.get("total")
        total = reported if isinstance(reported, int) and not isinstance(reported, bool) else len(rows)
        if not batch or len(rows) >= total:
            return rows, None
        updated = [d for d in (dates.parse_date(r.get("dateUpdated"), now=now) for r in batch if isinstance(r, dict)) if d]
        if updated and min(updated) < cutoff:                     # 依更新日由新到舊排:後面的頁都更舊
            return rows, None
        if ctx.budget.exhausted():
            break
    return rows, f"覆蓋率偏低:EUVD 回報 {total} 筆,只取得最新更新的 {len(rows)} 筆(頁數上限或時間預算),視窗內的項目可能不全"


def _item(row, vid, when):
    aliases = row.get("aliases") if isinstance(row.get("aliases"), str) else ""
    cve = _CVE.search(aliases)
    cve = cve.group(0).upper() if cve else None
    assets = affected(row)
    head = " · ".join(x for x in (assets, cve) if x)
    description = row.get("description") if isinstance(row.get("description"), str) else ""
    item = {
        "id": make_id("euvd", vid),                              # 與舊系統相同
        "date": dates.to_iso(when),
        "dateInferred": False,
        "title": f"{vid} — {head} — EUVD 確認遭利用漏洞" if head else f"{vid} — EUVD 確認遭利用漏洞",
        "summary": description[:SUMMARY_MAX].strip(),
        "url": f"{SITE_URL}/vulnerability/{vid}",
        "tier": SPEC.tier,
        "sourceKey": SPEC.key,
        "sources": [{"name": SOURCE_NAME, "url": SITE_URL}],
        "tags": list(TAGS),
    }
    if cve:
        item["cve"] = cve
    score = _score(row.get("baseScore"))
    if score is not None:
        item["cvss"] = score
    if assets:
        item["assets"] = assets
    return item
