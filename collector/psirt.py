"""來源 `psirt_msrc`、`psirt_fortinet`:廠商產品安全通告(SPEC §4.2 T2;M4 第 04 張)。只用標準函式庫。

兩個來源都是 RSS,都在每月第二個週二集中發布(MSRC 單日上千則、Fortinet 四十多則)。共同的做法:
  - **視窗 7 天、個別列出上限 15**(`rules_table.PARAMS`;沿用舊系統)。先濾視窗與不列的類別,超過上限才挑選(S-5)。
  - 超過上限時,另出**一張彙總卡**交代總數與分布,不把儀表板灌爆、也不靜默丟棄。
    擁有者 2026-11-29 裁示:**同一批只有一張**(舊系統 id 含當天日期,每天多一筆)。彙總卡的 id 與日期以「單日就超過上限的最新一天」
    為準;沒有這樣的一天(零星累積超過上限)才用筆數最多的一天,同數取較新。日以 UTC 分。
    限制:大批滑出視窗後若剩下的仍超過上限,會換成另一張(日期是剩下那批的日子);零星累積期間,筆數最多的一天換了,卡也會換。
  - 「僅資訊性修訂」(說明含 informational update/change only)不列。
  - 同一個連結在視窗內出現多次只留一則:最新的、沒被上面濾掉的那一則(MSRC 每次修訂各一則;舊系統會產生 id 相同的兩筆)。
  - 個別項目的日期讀不到或在未來:略過並備註(feed 保留約 90 天,當成「現在」收進來會一直留在視窗裡)。全部讀不到 → 來源失敗。
  - 項目的 id 與固定標籤 `vuln` 沿用舊系統(`make_id("psirt", 來源, 連結, 原標題)`;彙總卡另帶 `summary`)。
    `vuln` 不能靠判定層從標題導出:Fortinet 的標題多半是弱點類型名稱(「Numeric truncation error」)。
  - `cve` 取標題與說明裡的第一個編號(一則多個 CVE 時只帶第一個)。

MSRC(feed 約 3 MB、近 90 天 5,000 多則;沒有 CVSS 與嚴重度):
  - 挑選順序:影響類型(RCE > 權限提升 > 安全功能繞過 > 資訊洩漏/偽冒/竄改 > 阻斷服務 > 其他)→ 命中邊界設備關鍵字 → 較新。
  - 擁有者 2026-11-29 裁示:**非微軟產品的 CVE 不列**——說明以「This CVE was assigned by Chrome」開頭者(Edge 沿用的 Chromium CVE),
    以及說明只有「Information published.」者(實際多半是 Chromium、Linux 核心與第三方元件;微軟自己的 CVE 都有說明)。舊系統照列。
    以連結為單位:feed 裡該連結任何一則符合,整個 CVE 都不列(之後的修訂則說明會換成別的文字)。
  - 沒有第二個網址;抓不到就記為失敗。

Fortinet:
  - 擁有者 2026-11-29 裁示:**取 CVSS**(說明欄開頭的「CVSSv3 Score: N」;真實回應 50 則全有)。挑選順序:分數高 → 命中邊界設備關鍵字 → 較新。
    讀不到分數的排最後並備註筆數(格式改版時看得出來)。
    舊系統不取分數。帶了分數後,CVSS ≥ 9 且命中邊界設備關鍵字的通告會落在 `R-CVSS-EDGE`(P2)。
  - **標題附通告編號**(「… (FG-IR-26-247)」):不同通告常用同一個標題(「Heap-based buffer overflow」),不區分會被去重的
    「同來源、同標題、7 天內」併成一張。id 仍用原標題計算。
  - 備援是 feed 自己宣告的網址(`fortiguard.fortinet.com/rss/ir.xml`)。
  - 修訂只在說明尾端加「Revised on …」、發布日期不變,舊通告不會因修訂重新出現。
"""
import re
from collections import Counter
from dataclasses import dataclass
from datetime import timedelta

from collector import dates, html_text, rules_table as rt, source_contract as sc
from collector.ids import make_id

WINDOW_DAYS = rt.PARAMS["psirtWindowDays"]
CAP = rt.PARAMS["psirtCap"]
SUMMARY_MAX = 400

_INFORMATIONAL = re.compile(r"\binformational (?:update|change) only\b", re.I)
_CVE = re.compile(r"\bCVE-\d{4}-\d{4,}", re.I)          # 結尾不設字界:Fortinet 的說明去標籤後編號直接接下一個字
_CHROME = re.compile(r"^This CVE was assigned by Chrome\b", re.I)
_PUBLISHED_ONLY = "information published."
_FORTINET_CVSS = re.compile(r"CVSSv3 Score:\s*(\d{1,2}(?:\.\d+)?)", re.I)
_FORTINET_CODE = re.compile(r"/psirt/(FG-IR-[\w-]+?)(?:[/?#]|$)", re.I)
_IMPACTS = (("遠端程式碼執行", r"remote code execution"), ("權限提升", r"elevation of privilege"), ("安全功能繞過", r"security feature bypass"),
            ("資訊洩漏/偽冒/竄改", r"information disclosure|spoofing|tampering"), ("阻斷服務", r"denial of service"))
_IMPACT_PATTERNS = [re.compile(p, re.I) for _, p in _IMPACTS]
_IMPACT_LABELS = [zh for zh, _ in _IMPACTS] + ["其他"]
_SEVERITY_LABELS = ["重大(CVSS ≥ 9)", "高(7–8.9)", "其他"]


def impact_rank(title):
    """MSRC 標題以影響類型結尾;回傳它在挑選順序裡的位置(認不出來排最後)。"""
    return next((n for n, pattern in enumerate(_IMPACT_PATTERNS) if pattern.search(title or "")), len(_IMPACT_PATTERNS))


def fortinet_cvss(description):
    """Fortinet 說明欄(HTML 或純文字)開頭的「CVSSv3 Score: N」;沒有或不在 0～10 就是 None。"""
    m = _FORTINET_CVSS.search(html_text.html_to_text(description or ""))
    score = float(m.group(1)) if m else None
    return score if score is not None and 0 <= score <= 10 else None


def _severity_rank(score):
    return 0 if score is not None and score >= 9 else 1 if score is not None and score >= 7 else 2


@dataclass(frozen=True)
class PsirtSource:
    spec: sc.SourceSpec
    short: str                # id 用的來源代號(沿用舊系統)
    label: str                # 項目 `sources[].name`
    urls: tuple               # 主網址在前,其餘為備援
    portal: str               # 彙總卡指向的原廠公告頁
    vendor_only: bool         # 是否濾掉非該廠商產品的 CVE(MSRC)
    scored: bool              # 說明欄是否帶 CVSS(Fortinet)


SOURCES = (
    PsirtSource(sc.SourceSpec("psirt_msrc", 2, "Microsoft MSRC 產品安全通告", "Microsoft MSRC advisories"), "msrc", "Microsoft MSRC",
                ("https://api.msrc.microsoft.com/update-guide/rss",), "https://msrc.microsoft.com/update-guide/", True, False),
    PsirtSource(sc.SourceSpec("psirt_fortinet", 2, "Fortinet PSIRT 產品安全通告", "Fortinet PSIRT advisories"), "fortinet", "Fortinet PSIRT",
                ("https://filestore.fortinet.com/fortiguard/rss/ir.xml", "https://fortiguard.fortinet.com/rss/ir.xml"),
                "https://www.fortiguard.com/psirt", False, True),
)
SOURCES_BY_KEY = {s.spec.key: s for s in SOURCES}


@dataclass
class _Entry:
    title: str
    link: str
    text: str                 # 說明(純文字)
    when: object              # datetime 或 None
    cvss: float = None
    edge: bool = False


def collect(source, ctx, fetch, now, watchlist):
    """來源函式(交給 `Run.collect`)。`fetch(url)` 回傳有 `.body` 與 `.status` 的物件。"""
    def tracked_fetch(url):
        response = fetch(url, expect="feed")       # 回 HTML 才會換瀏覽器標頭(M4 第 16 張)
        ctx.http = getattr(response, "status", None)
        return response

    def parse(body):
        feed = sc.parse_feed_body(body, note=ctx.note)
        sc.require_parseable_dates(feed.items, lambda e: e["published"], now=now)
        return feed

    feed, _ = sc.fetch_with_fallback(list(source.urls), tracked_fetch, parse, note=ctx.note)
    cutoff = now - timedelta(days=WINDOW_DAYS)
    window, undated, other_vendor = [], 0, set()
    for e in feed.items:                                          # feed 是近 90 天的全部:原始筆數只算視窗內的
        if source.vendor_only and _other_vendor(html_text.html_to_text(e["summary"])):
            other_vendor.add(e["link"])                           # 以連結為單位:不論這一則在不在視窗內
        when = dates.parse_date(e["published"], now=now)
        if when is None:
            undated += 1
        elif when >= cutoff:
            window.append((e, when))
    dropped = Counter()

    def keep(pair):
        e = pair[0]
        if not e["title"] or not e["link"]:
            return False
        if _INFORMATIONAL.search(html_text.html_to_text(e["summary"])):
            dropped["informational"] += 1
            return False
        if e["link"] in other_vendor:
            dropped["other_vendor"] += 1
            return False
        return True

    eligible = {}
    for e, when in ctx.apply(sc.finalize_items(window, date_of=lambda pair: pair[1], keep=keep)):   # 由新到舊:同連結先到的是最新的
        if e["link"] not in eligible:
            text = html_text.html_to_text(e["summary"]).strip()
            eligible[e["link"]] = _Entry(e["title"], e["link"], text, when, fortinet_cvss(e["summary"]) if source.scored else None,
                                         bool(watchlist.kw_hit(f"{e['title']} {text}", "edge")))
    entries = list(eligible.values())
    if undated:
        ctx.note(f"{undated} 則的日期讀不到或在未來,略過")
    if dropped["informational"]:
        ctx.note(f"{dropped['informational']} 則資訊性修訂不列出")
    if dropped["other_vendor"]:
        ctx.note(f"{dropped['other_vendor']} 則非微軟產品的 CVE(Chromium、第三方元件)不列出")
    unscored = sum(entry.cvss is None for entry in entries) if source.scored else 0
    if unscored:
        ctx.note(f"{unscored} 則通告讀不到 CVSS 分數(排在最後)")
    if len(entries) <= CAP:
        return [_item(source, entry) for entry in entries]

    def rank(entry):
        first = -(entry.cvss if entry.cvss is not None else -1.0) if source.scored else impact_rank(entry.title)
        return (first, not entry.edge, -entry.when.timestamp())
    listed = sorted(entries, key=rank)[:CAP]
    ctx.truncated = len(entries) - len(listed)
    ctx.note(f"視窗內 {len(entries)} 筆通告,個別列出 {len(listed)} 筆,其餘見彙總卡")
    return [_summary_card(source, entries, len(listed))] + [_item(source, entry) for entry in listed]


def _other_vendor(text):
    text = text.strip()
    return bool(_CHROME.match(text)) or text.lower() == _PUBLISHED_ONLY


def _display_title(source, entry):
    code = _FORTINET_CODE.search(entry.link) if source.scored else None
    return f"{entry.title} ({code.group(1).upper()})" if code else entry.title


def _item(source, entry):
    item = {
        "id": make_id("psirt", source.short, entry.link, entry.title),      # 與舊系統相同(用原標題)
        "date": dates.to_iso(entry.when),
        "dateInferred": False,
        "title": _display_title(source, entry),
        "summary": entry.text[:SUMMARY_MAX].strip(),
        "url": entry.link,
        "tier": source.spec.tier,
        "sourceKey": source.spec.key,
        "sources": [{"name": source.label, "url": entry.link}],
        "tags": ["vuln"],
    }
    cve = _CVE.search(f"{entry.title} {entry.text}")
    if cve:
        item["cve"] = cve.group(0).upper()
    if entry.cvss is not None:
        item["cvss"] = entry.cvss
    return item


def _summary_card(source, entries, listed):
    """大量發布時的彙總卡。id 與日期的基準日見檔頭;同一批發布在視窗內的每一輪都是同一張。"""
    by_day = Counter(entry.when.date() for entry in entries)
    over = [day for day in by_day if by_day[day] > CAP]
    anchor = max(over) if over else max(by_day, key=lambda day: (by_day[day], day))
    when = max(entry.when for entry in entries if entry.when.date() == anchor)
    if source.scored:
        labels, counts = _SEVERITY_LABELS, Counter(_severity_rank(entry.cvss) for entry in entries)
        basis = "個別列出者依 CVSS 由高到低選取"
    else:
        labels, counts = _IMPACT_LABELS, Counter(impact_rank(entry.title) for entry in entries)
        basis = "個別列出者優先取遠端程式碼執行與邊界設備相關之項目"
    parts = "、".join(f"{label} {counts[n]}" for n, label in enumerate(labels) if counts[n])
    kind = "嚴重度分布" if source.scored else "影響類型分布"
    excluded = "資訊性修訂已排除。" if source.scored else "資訊性修訂與非微軟產品的 CVE 已排除。"
    return {
        "id": make_id("psirt-summary", source.short, anchor.isoformat()),
        "date": dates.to_iso(when),
        "dateInferred": False,
        "title": f"{source.label}:近 {WINDOW_DAYS} 日 {len(entries)} 筆產品安全通告(個別列出 {listed} 筆)",
        "summary": f"彙總項。{kind}:{parts}。{basis};其餘請至原廠公告頁查詢。{excluded}",
        "url": source.portal,
        "tier": source.spec.tier,
        "sourceKey": source.spec.key,
        "sources": [{"name": source.label, "url": source.portal}],
        "tags": ["vuln", "summary"],
    }
