"""核心新聞 RSS:五個專業資安媒體(SPEC §4.2 T6,可靠度 B;只用標準函式庫)。

**非情資過濾**(`is_marketing`,AC-S14):行銷字樣分兩級。一般行銷字樣(徵才、獎項、新聞稿…)在標題具威脅語意時
不算行銷(「career-themed phishing」不得誤殺);網路研討會、高峰會、網站靜態頁一律排除。
研究類與 Google News 鏡像另有更嚴格的行銷頁過濾,屬 M4,不在此。
"""
import re
from dataclasses import dataclass
from datetime import timedelta

from collector import dates, html_text, judgment, rules_table as rt, source_contract as sc
from collector.ids import make_id

NEWS_WINDOW_DAYS = rt.PARAMS["newsWindowDays"]          # 附錄 B
CAPS = rt.PARAMS["newsSourceCaps"]                       # 各來源的數量上限(過濾之後才套用)
SUMMARY_MAX = 400

# 標題具威脅語意:一般行銷字樣遇到這些字不算行銷
THREAT_TITLE_PAT = (
    r"phish|hack|breach|ransom|malware|spyware|stealer|trojan|botnet|backdoor|exploit|vulnerab|\bCVE-\d"
    r"|zero[- ]day|0-day|\bAPT ?\d+|espionage|threat actor|attack|intrusion|compromis|\bleak|\bstole"
    r"|scam|fraud|impersonat|extort|wiper|\bDDoS|cyber-?crim|釣魚|駭|攻擊|入侵|外洩|勒索|詐騙|惡意")
_SOFT_MARKETING = (r"open position|we'?re hiring|\bcareers?\b|job openings?|partner of the year|\bawards?\b"
                   r"|insurance premium|conference recap|press release|company news|product launch"
                   r"|why choose|customer stor(?:y|ies)")
# 活動頁一律排除(不論標題語意)
_HARD_MARKETING = r"webinar|summit 20\d\d"
# 網站靜態頁:FAQ、條款、詞彙表、徵才、隱私聲明、首頁、分頁索引、使用手冊、站名頁等常設頁面;頁面存在不等於威脅資訊
_STATIC_PAGE = (
    r"^(?:frequently asked questions|faqs?)\b|\bfaqs?\s+[-–|]"
    r"|terms (?:and|&) conditions|terms of (?:use|service)|privacy (?:policy|statement|notice)"
    r"|cookie (?:policy|notice)|legal notice|glossary|vacanc(?:y|ies)|^about us\b"
    r"|accessibility statement|site ?map|^contact(?: us)?\b"
    r"|^home\s*[|–-]|[|–-]\s*home$|^untitled\b"
    r"|^(?:publications|news|events?|blog|resources|newsroom)\s*[-–|]"
    r"|\bpage \d+\s*[-–|]|\buser (?:manual|guide|registration)\b"
    r"|^(.{3,60}?)\s*[-–|]\s*\1$")              # 「SANS Institute - SANS Institute」之站名頁
_MARKETING = re.compile(r"^(?!.*(?:" + THREAT_TITLE_PAT + r")).*?(?:" + _SOFT_MARKETING + r")"
                        r"|" + _HARD_MARKETING + r"|" + _STATIC_PAGE, re.I | re.S)


def is_marketing(title):
    """非情資內容:行銷、活動、徵才、網站靜態頁。"""
    return bool(_MARKETING.search(title or ""))


# 只接五個專業資安媒體(可靠度 B)。可靠度 C 的兩個新聞來源(Google News 鏡像等,降噪成本高,§15.2)
# 與其餘新聞/研究來源屬 M4,這裡不收。上限沿用舊系統 `RSS_SOURCES`(§4.2 T6)。
@dataclass(frozen=True)
class NewsSource:
    spec: sc.SourceSpec
    label: str                # 項目 `sources[].name`
    urls: tuple               # 主網址在前,其餘為備援
    cap: int                  # 數量上限(過濾之後才套用,S-5)
    tags: tuple = ()          # 固定標籤


def _news(key, zh, en, label, urls, cap, tags=()):
    return NewsSource(sc.SourceSpec(key, 6, zh, en, category="filtered_news"), label, tuple(urls), cap, tuple(tags))


SOURCES = (
    _news("news_bleeping", "BleepingComputer 資安新聞", "BleepingComputer security news", "BleepingComputer",
          ["https://www.bleepingcomputer.com/feed/"], CAPS["news_bleeping"]),
    _news("news_therecord", "The Record 資安新聞", "The Record security news", "The Record",
          ["https://therecord.media/feed"], CAPS["news_therecord"]),
    _news("news_hackernews", "The Hacker News 資安新聞", "The Hacker News", "The Hacker News",
          ["https://feeds.feedburner.com/TheHackersNews"], CAPS["news_hackernews"]),
    _news("news_securityweek", "SecurityWeek 資安新聞", "SecurityWeek", "SecurityWeek",
          ["https://www.securityweek.com/feed/", "https://feeds.feedburner.com/securityweek"], CAPS["news_securityweek"]),
    _news("news_databreaches", "DataBreaches.net 外洩報導", "DataBreaches.net breach reporting", "DataBreaches.net",
          ["https://databreaches.net/feed/", "https://www.databreaches.net/feed/"], CAPS["news_databreaches"], tags=("leak",)),
)
SOURCES_BY_KEY = {s.spec.key: s for s in SOURCES}


def collect(source, ctx, fetch, now, watchlist):
    """來源函式(交給 `Run.collect`)。`fetch(url)` 回傳有 `.body` 與 `.status` 的物件。"""
    def tracked_fetch(url):
        response = fetch(url)
        ctx.http = getattr(response, "status", None)
        return response

    feed, _ = sc.fetch_with_fallback(list(source.urls), tracked_fetch,
                                     lambda body: sc.parse_feed_body(body, note=ctx.note), note=ctx.note)
    entries = [(e, dates.parse_date(e["published"], now=now)) for e in feed.items]
    def keep(entry_):
        e = entry_[0]
        if not e["title"] or not _key_of(e):                  # 沒有標題或沒有任何識別碼:不成項目(仍計入 raw)
            return False
        return not is_marketing(e["title"]) and judgment.news_relevant(f"{e['title']} {e['summary']}", watchlist)

    result = sc.finalize_items(entries, date_of=lambda e: e[1], cutoff=now - timedelta(days=NEWS_WINDOW_DAYS),
                               keep=keep, cap=source.cap)
    return [_build_item(source, e, posted, now) for e, posted in ctx.apply(result)]


def _key_of(e):
    """項目識別:網址;沒有網址時用 guid(沿用舊系統 `make_id("rss", key, link)`,回放才對得上 id)。
    `feed_parser` 產出的欄位已去除頭尾空白。"""
    return e["link"] or e["id"]


def _build_item(source, e, posted, now):
    link = e["link"]
    return {
        "id": make_id("rss", source.spec.key, _key_of(e)),
        "date": dates.to_iso(posted or now),
        "dateInferred": posted is None,
        "title": e["title"],
        "summary": html_text.html_to_text(e["summary"])[:SUMMARY_MAX].strip(),
        "url": link,
        "tier": source.spec.tier,
        "sourceKey": source.spec.key,
        "sources": [{"name": source.label, "url": link}],
        "tags": list(source.tags),
    }
