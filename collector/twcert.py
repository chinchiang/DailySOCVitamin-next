"""TWCERT/CC 的兩個來源(SPEC §4.2 T1、T6;只用標準函式庫)。

- `twcert`:TVN 漏洞公告 RSS + 逐頁解析,依定義涉臺,可靠度 A,關鍵來源(S-11),預算 120 秒。
- `twcert_news`:TWCERT/CC 轉載他人報導的資安新聞,可靠度 C;**必須與 `twcert` 分列**,不因平台身分取得已證實地位。

**公告頁解析**(`parse_tvn_page`):TVN feed 的 description 只重複標題,CVE/CVSS 只在公告頁上。頁面是
`<th>標籤</th><td>值</td>` 的表格;先在儲存格與換行標籤處切行,再依標籤分段。標籤寫法放寬(「CVE 編號」
「CVSS 分數」「影響範圍」…),任何欄位缺漏都回空值,不拋例外。
"""
import re
from dataclasses import dataclass, field
from datetime import timedelta

from collector import dates, html_text, rules_table as rt, source_contract as sc
from collector.ids import make_id

WINDOW_DAYS = rt.PARAMS["twcertWindowDays"]               # 沿用舊系統(NEWS_WINDOW_DAYS + 3);§4.2 T1/T6
CAP = rt.PARAMS["twcertChannelCap"]                      # 每個頻道的數量上限(過濾之後才套用,S-5)
# 資安新聞的 Google News 鏡像(M4 第 16 張):原站 rss-104 對 Actions 的執行機時而回 200 的錯誤頁,主網址失敗才用。
# 只收資安新聞的路徑 cp-104——整個 site:twcert.org.tw 會混進 TVN 公告,違反兩頻道分列。天數跟著頻道的視窗
NEWS_MIRROR = (f"https://news.google.com/rss/search?q=site:twcert.org.tw/tw/cp-104%20when:{WINDOW_DAYS}d"
               "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant")
SUMMARY_MAX = 600
FEED_SUMMARY_MAX = 400
PAGE_TIMEOUT_SEC = 20         # 單篇公告頁逾時(仍受來源 120 秒預算收斂)

# 在 `<td>` 處切行:`html_text` 已在 tr/br 等區塊標籤換行,但不在儲存格換行,頁面壓成一行時標籤與值會黏在一起。
# 「<th>標籤</th><td>值</td>」與「<td>標籤</td><td>值</td>」兩種版面都只需在 td 切開
_CELL_BREAK = re.compile(r"<\s*/?\s*td\b[^>]*>", re.I)
# 各標籤以整行比對(可帶全形/半形冒號)
_LABELS = [(sec, re.compile(pat + r"\s*[:：]?$", re.I)) for sec, pat in (
    ("tvn", r"TVN\s*(?:ID|編號)"),
    ("cve", r"CVE\s*(?:ID|編號|識別碼)?"),
    ("cvss", r"CVSS(?:\s*(?:v?\d(?:\.\d)?|分數|評分|score|base\s*score))*"),
    ("products", r"(?:受)?影響(?:產品|範圍|版本|平台)"),
    ("description", r"(?:問題|漏洞)(?:描述|說明)"),
    ("solution", r"解決(?:方法|方案|辦法)|建議措施|修補(?:方式|建議)"),
    ("reporter", r"(?:漏洞)?通報者"),
    ("published", r"(?:公開|發布|發佈)日期"),
    ("links", r"相關連結|參考(?:資料|連結)"),
)]
_CVSS_LINE = re.compile(r"(\d{1,2}(?:\.\d)?)\s*\((?:Critical|High|Medium|Low|None)\)\s*(CVSS:\d\.\d/\S+)", re.I)


@dataclass
class TvnPage:
    tvn_id: str = ""
    cves: list = field(default_factory=list)
    cvss: float = None             # 所有 CVE、所有版本(4.0/3.1)的最高分
    vectors: list = field(default_factory=list)
    products: list = field(default_factory=list)
    description: str = ""
    solution: str = ""
    published: str = ""


def _section_of(line):
    return next((sec for sec, pat in _LABELS if pat.match(line)), None)


def parse_tvn_page(markup):
    """TVN 公告頁 → `TvnPage`。任何輸入都不拋例外;抽不到的欄位為空值。"""
    text = html_text.html_to_text(_CELL_BREAK.sub("\n", markup if isinstance(markup, str) else ""))
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    sections, cur = {}, None
    for ln in lines:
        sec = _section_of(ln)
        if sec:
            cur = sec
            sections.setdefault(cur, [])
        elif cur:
            sections[cur].append(ln)
    page = TvnPage()
    m = re.search(r"TVN-\d+", " ".join(sections.get("tvn", [])))
    page.tvn_id = m.group(0) if m else ""
    for cve in re.findall(r"CVE-\d{4}-\d{4,}", " ".join(sections.get("cve", []))):
        if cve not in page.cves:
            page.cves.append(cve)
    cvss_lines = sections.get("cvss", [])
    if not any(_CVSS_LINE.match(ln) for ln in cvss_lines):
        # CVSS 標籤改名到無法辨識時,「9.8 (Critical) CVSS:3.1/…」這種向量行本身就足以辨識
        cvss_lines = [ln for ln in lines if _CVSS_LINE.match(ln)]
    scores = []
    for ln in cvss_lines:
        sm = _CVSS_LINE.match(ln)
        if sm:
            scores.append(float(sm.group(1)))
            page.vectors.append(sm.group(2))
    page.cvss = max(scores) if scores else None
    page.products = list(sections.get("products", []))
    page.description = " ".join(sections.get("description", []))
    page.solution = " ".join(sections.get("solution", []))
    page.published = " ".join(sections.get("published", []))
    return page


# ── 來源 ──────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class TwcertSource:
    spec: sc.SourceSpec
    label: str                # 項目 `sources[].name` 為「TWCERT/CC <label>」
    urls: tuple               # 依序嘗試:原站 feed,其後是備援(M4 第 16 張:`twcert_news` 的 Google News 鏡像)
    tags: tuple               # 固定標籤(第 20 張改存 `sourceTags`;判定層不看來源的 `taiwan` 標籤)
    enrich: bool              # 是否逐篇抓公告頁

    @property
    def url(self):
        """原站 feed(主網址)。"""
        return self.urls[0]


SOURCES = (
    TwcertSource(sc.SourceSpec("twcert", 1, "TWCERT/CC 漏洞公告(TVN)", "TWCERT/CC vulnerability advisories (TVN)"),
                 "TVN 漏洞公告", ("https://www.twcert.org.tw/tw/rss-132-1.xml",), ("taiwan", "vuln"), True),
    TwcertSource(sc.SourceSpec("twcert_news", 6, "TWCERT/CC 資安新聞(轉載)", "TWCERT/CC security news (syndicated)"),
                 "資安新聞", ("https://www.twcert.org.tw/tw/rss-104-1.xml", NEWS_MIRROR), ("taiwan",), False),
)
SOURCES_BY_KEY = {s.spec.key: s for s in SOURCES}
PAGE_HOST = "www.twcert.org.tw"       # 公告頁該在的主機:網址取自 feed 的 `<link>`,不在這裡的要看得見(M4 第 42 張)


def collect(source, ctx, fetch, now):
    """來源函式(交給 `Run.collect`)。`fetch(url, timeout=…)` 回傳有 `.body` 與 `.status` 的物件。"""
    feed, used = sc.fetch_feed(source.urls, fetch, ctx, timeout=ctx.budget.timeout(PAGE_TIMEOUT_SEC))
    mirrored = sc.is_mirror(source.urls[used])                 # 看實際用到的網址,不看序號:備援不一定是鏡像
    entries = [(e, dates.parse_date(e["published"], now=now)) for e in feed.items]
    result = sc.finalize_items(entries, date_of=lambda e: e[1], cutoff=now - timedelta(days=WINDOW_DAYS), cap=CAP)
    items, tried, failed, extracted, skipped = [], 0, [], 0, 0
    for e, posted in ctx.apply(result):
        item = _build_item(source, e, posted, now, mirrored)
        if source.enrich and ctx.budget.exhausted():
            skipped += 1                   # 超過預算:不再抓公告頁,保留 feed 欄位
        elif source.enrich:
            # 公告頁失敗只影響這一篇:沿用 feed 欄位,不讓整個來源失敗,但要留下降級紀錄
            tried += 1
            ctx.foreign_link(e["link"], PAGE_HOST)     # 第一階段只記錄,照樣抓(M4 第 42 張)
            try:
                extracted += _enrich(item, fetch(e["link"], timeout=ctx.budget.timeout(PAGE_TIMEOUT_SEC)), now)
            except Exception as exc:  # noqa: BLE001
                failed.append(f"{type(exc).__name__}: {exc}")
        items.append(item)
    if failed:
        ctx.note(f"{len(failed)}/{tried} 篇公告頁抓取失敗,沿用 feed 欄位:{failed[0]}")
    fetched = tried - len(failed)
    if fetched and not extracted:
        # 頁面抓得到卻一篇都抽不出 CVE/CVSS:多半是頁面改版,R-TVN-CRITICAL 會靜默停擺
        ctx.note(f"{fetched} 篇公告頁皆未抽出 CVE / CVSS,頁面結構可能已改版")
    if skipped:
        ctx.note(f"超過時間預算,{skipped} 篇公告頁未豐富化")
    return items


def _build_item(source, e, posted, now, mirrored=False):
    """`mirrored`:這一則來自 Google News 鏡像——標題結尾是「 - 站名」、摘要只是指回同一連結的 HTML,
    連結是不透明的 news.google.com 網址(不還原;id 因此與原站那一則不同,跨輪可能重複,擁有者 2026-12-03 接受)。"""
    title = sc.mirror_title(e) if mirrored else e["title"]
    return {
        "id": make_id("twcert", e["link"], title),            # 兩個頻道共用命名空間(沿用舊系統,回放才對得上)
        "date": dates.to_iso(posted or now),
        "dateInferred": posted is None,
        "title": title,
        "summary": "" if mirrored else html_text.html_to_text(e["summary"])[:FEED_SUMMARY_MAX],
        "url": e["link"],
        "tier": source.spec.tier,
        "sourceKey": source.spec.key,
        "sources": [{"name": f"TWCERT/CC {source.label}", "url": e["link"]}],
        "tags": list(source.tags),
    }


def _enrich(item, response, now):
    """以公告頁補欄位;回傳是否抽出 CVE 或 CVSS。feed 沒有日期時改用公告頁的公開日期(臺北時間)。"""
    page = parse_tvn_page(bytes(response.body).decode("utf-8", errors="replace"))
    published = dates.parse_date(page.published, naive_tz=dates.TAIPEI, now=now) if page.published else None
    if item["dateInferred"] and published is not None:
        item["date"], item["dateInferred"] = dates.to_iso(published), False
    if page.cves:
        item["cve"] = page.cves[0]
    if page.cvss is not None:
        item["cvss"] = page.cvss
    if page.products:
        item["assets"] = "; ".join(page.products[:6])
    parts = [page.tvn_id] if page.tvn_id else []
    if page.cves:
        parts.append("CVE:" + ", ".join(page.cves))
    if page.cvss is not None:
        parts.append(f"CVSS 最高 {page.cvss:.1f}(" + "、".join(page.vectors) + ")")
    if page.description:
        parts.append(page.description)
    if page.solution:
        parts.append("解決方法:" + page.solution)
    if parts:
        item["summary"] = " | ".join(parts)[:SUMMARY_MAX]
    return bool(page.cves or page.cvss is not None)
