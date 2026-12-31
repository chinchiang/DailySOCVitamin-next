"""RSS 來源:新聞、各國 CERT、研究機構與 OT 媒體(SPEC §4.2;只用標準函式庫)。

每個來源一列(`SOURCES`):層級、網址(主網址在前,其餘為備援)、數量上限與視窗(`rules_table.PARAMS`)、
要不要過**相關性濾網**(新聞才過;CERT、研究、OT 專區的 feed 本身就是資安內容,而且有日文、捷克文)、
是不是**研究類**(另有較嚴的行銷頁過濾)、固定標籤。

**非情資過濾**(`is_marketing`,AC-S14):行銷字樣分兩級。一般行銷字樣(徵才、獎項、新聞稿…)在標題具威脅語意時
不算行銷(「career-themed phishing」不得誤殺);網路研討會、高峰會、網站靜態頁一律排除。
研究類(`research=True`;M4 第 08 張,沿用舊系統)再擋課程、活動、白皮書、併購等行銷頁,以及去掉站名後不到五個字、
又沒有威脅或研究字樣的產品頁(「Exposure Management - Dragos」)。

M4 第 08 張加入八個有官方 feed 的來源。擁有者 2026-11-30 裁示:
  - **JPCERT 的 Weekly Report 不收**:一週十幾則其實在同一頁的不同錨點,去重的網址鍵忽略錨點,會併成一張(留下哪一則不一定),
    還會佔滿上限、擠掉真正的警示(注意喚起)。健康表備註濾掉幾則。
  - **拿掉已經 404 的備援**:JPCERT 的英文版 feed、CERT-EU 的 `rss.xml`。
  - `ot_securityweek` 的官方分類 feed 對一般的請求回 403,要靠 `http_fetch` 換瀏覽器標頭重試才取得到(線上的 `real_fetch` 有開)。

M4 第 09 張加入六個**只靠 Google News 鏡像**的來源(官方沒有 feed;`NewsSource.mirror`,由網址推得)。鏡像的項目:
  - 標題結尾的「 - 站名」去掉——站名取自該則的 `<source>`,標題確實以它結尾才去(不用猜的:站名本身可能含連字號,
    真正的標題也可能以「 - part 2」結尾);摘要欄只是一段指回同一連結的 HTML,清空。
  - 項目的出處名稱(`sources[].name`)用 `<source>` 的站名:Team82 的備援查詢回的是別家媒體的報導,不得掛 Claroty 的名字。
  - 連結是 `news.google.com/rss/articles/…` 的不透明網址,**不還原**(還原要逐則多一次請求):項目的網址與 id 都用它,
    所以跨來源的同一篇不會以網址併卡(同來源內照常)。
  - 一律套研究類的行銷頁過濾(查詢是 `site:` 全站,回的多半是產品頁、活動頁、資料庫頁)。
擁有者 2026-12-01 裁示:
  - **鏡像排在表的最後**:收集照這張表的順序,整輪時間不夠時先被略過的是鏡像(`source_contract.ENRICH_RESERVE_SEC`)。
  - **不收 Reuters**(SPEC §4.2 的鍵仍保留在可靠度表):鏡像查詢回的是 Reuters 的一般新聞,過相關性濾網後 0 則。
  - Team82 主查詢失敗或長期無進度且回空時試關鍵字備援(#293)。
"""
import re
from dataclasses import dataclass
from datetime import timedelta

from collector import dates, html_text, judgment, rules_table as rt, source_contract as sc
from collector.ids import make_id

NEWS_WINDOW_DAYS = rt.PARAMS["newsWindowDays"]          # 附錄 B:預設視窗
WINDOWS = rt.PARAMS["newsSourceWindowDays"]              # 視窗不是預設值的來源
CAPS = rt.PARAMS["newsSourceCaps"]                       # 各來源的數量上限(過濾之後才套用)
SUMMARY_MAX = 400

# 標題具威脅語意:一般行銷字樣遇到這些字不算行銷
THREAT_TITLE_PAT = (
    r"unauthori[sz]ed access|data exfiltration|資料外泄|phish|hack(?!athons?\b)|breach|ransom|malware|spyware|stealer|trojan|botnet|backdoor|exploit|vulnerab|\bCVE-\d"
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


# 研究類來源的行銷/活動/課程頁(舊系統 2026-10 審查:dragos、sansics 的鏡像幾乎全是這類)。只套用於研究類,
# 免得誤殺新聞來源的產業與政策報導;標題具威脅語意的不算。
_RESEARCH_MARKETING = re.compile(
    r"^(?!.*(?:" + THREAT_TITLE_PAT + r"))(?:.*?)(?:"
    r"\bcourses?\b|\btraining\b|certification|\bcertified\b|\bworkshops?\b|\bsummit\b|\bforum\b"
    r"|white ?paper|\be-?books?\b|data ?sheet|solution brief|\bbrochure|forrester|gartner|magic quadrant"
    r"|named (?:a )?leader|\bacquires?\b|\bacquisition\b|\bpartners? (?:with|to)\b|\bpartnership\b"
    r"|\bdemo\b|tour viewer|community night|\btournament|netwars|register now|registration"
    r"|(?-i:\b(?:SEC|FOR|ICS|GRID|LDR|MGT|AUD|SANSFIRE|NETSEC)\s?\d{2,4}\b)|\bpodcast\b|\bfactsheet\b"
    r"|^SANS\b.*\b20\d\d\b|\b(?:January|February|March|April|May|June|July|August|September|October"
    r"|November|December)\s+20\d\d\s*[-–|]\s*SANS|\bevents? 20\d\d\b|newsletter|newsbites|\batrisk\b"
    r"|curated news|\bcompliance\b|cybersecurity (?:awareness )?month|\bjoin the\b|\bsurvey\b(?!.*report)"
    r"|\b(?:senior|junior|principal|lead)\s+[\w ]{0,30}(?:expert|officer|specialist|analyst|engineer)\s*[-–|]"
    r")", re.I | re.S)
_SITE_SUFFIX = re.compile(r"\s+[-–|]\s+[^-–|]{2,40}$")
_SHORT_PAGE_KEEP = re.compile(THREAT_TITLE_PAT + r"|threat|advisor(?:y|ies)|\breports?\b|landscape|\bresearch\b|\banalysis\b", re.I)
SHORT_PAGE_WORDS = 4


def is_marketing(title, research=False):
    """非情資內容:行銷、活動、徵才、網站靜態頁。`research=True`(研究類)另擋課程/活動/白皮書等行銷頁,
    以及去掉站名後不超過 `SHORT_PAGE_WORDS` 個字、又沒有威脅或研究字樣的產品頁。"""
    title = title or ""
    if _MARKETING.search(title):
        return True
    if not research:
        return False
    if _RESEARCH_MARKETING.search(title):
        return True
    core = _SITE_SUFFIX.sub("", title).strip()
    return len(core.split()) <= SHORT_PAGE_WORDS and not _SHORT_PAGE_KEEP.search(core)


MIRROR_PREFIX = sc.MIRROR_PREFIX
MIRROR_CATEGORY = "mirror_research"


@dataclass(frozen=True)
class NewsSource:
    spec: sc.SourceSpec
    label: str                # 項目 `sources[].name`
    urls: tuple               # 主網址在前,其餘為備援
    cap: int                  # 數量上限(過濾之後才套用,S-5)
    window_days: int          # 視窗(天)
    tags: tuple = ()          # 固定標籤
    relevance: bool = True    # 要不要過相關性濾網(`judgment.news_relevant`)
    research: bool = False    # 研究類:另套較嚴的行銷頁過濾
    skip: re.Pattern = None   # 標題符合就不收(備註筆數);`skip_label` 是備註裡的名稱
    skip_label: str = ""

    @property
    def mirror(self):
        """只靠 Google News 鏡像的來源(有官方 feed、鏡像只是備援的不算)。"""
        return self.spec.category == MIRROR_CATEGORY


def _source(key, tier, zh, en, label, urls, *, tags=(), relevance=True, research=False, skip=None, skip_label=""):
    """無資料天數的分類:只靠鏡像的是 `mirror_research`(14 天);過相關性濾網的新聞是 `filtered_news`(5 天);其餘用預設(30 天)。"""
    mirror = all(u.startswith(MIRROR_PREFIX) for u in urls)
    spec = sc.SourceSpec(key, tier, zh, en, category=MIRROR_CATEGORY if mirror else "filtered_news" if relevance else None)
    return NewsSource(spec, label, tuple(urls), CAPS[key], WINDOWS.get(key, NEWS_WINDOW_DAYS), tuple(tags), relevance, research, skip, skip_label)


def _gnews(query):
    return f"{MIRROR_PREFIX}rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"


SOURCES = (
    # 五個專業資安媒體(M1/M2;可靠度 B)。上限沿用舊系統 `RSS_SOURCES`(§4.2 T6)。
    _source("news_bleeping", 6, "BleepingComputer 資安新聞", "BleepingComputer security news", "BleepingComputer",
            ["https://www.bleepingcomputer.com/feed/"]),
    _source("news_therecord", 6, "The Record 資安新聞", "The Record security news", "The Record", ["https://therecord.media/feed"]),
    _source("news_hackernews", 6, "The Hacker News 資安新聞", "The Hacker News", "The Hacker News",
            ["https://feeds.feedburner.com/TheHackersNews"]),
    _source("news_securityweek", 6, "SecurityWeek 資安新聞", "SecurityWeek", "SecurityWeek",
            ["https://www.securityweek.com/feed/", "https://feeds.feedburner.com/securityweek"]),
    _source("news_databreaches", 6, "DataBreaches.net 外洩報導", "DataBreaches.net breach reporting", "DataBreaches.net",
            ["https://databreaches.net/feed/", "https://www.databreaches.net/feed/"], tags=("leak",)),
    # M4 第 08 張:有官方 feed 的八個來源(層級、上限、視窗沿用舊系統;可靠度在 `rules_table.ADMIRALTY`)
    _source("news_csn", 6, "Cyber Security News 資安新聞", "Cyber Security News", "Cyber Security News",
            # 原站 /feed/ 對 GitHub Actions 的 IP 回 CAPTCHA 頁(舊系統 2026-09 起),所以以該站官方的 FeedBurner 鏡像為主
            ["https://feeds.feedburner.com/cyber-security-news", "https://cybersecuritynews.com/feed/",
             "https://news.google.com/rss/search?q=site:cybersecuritynews.com%20when:4d&hl=en-US&gl=US&ceid=US:en"]),
    _source("research_unit42", 6, "Palo Alto Unit 42 研究報告", "Palo Alto Unit 42 research", "Palo Alto Unit 42",
            ["https://unit42.paloaltonetworks.com/feed/"], relevance=False, research=True),
    _source("research_mandiant", 6, "Mandiant/Google 威脅情資", "Mandiant / Google Threat Intelligence", "Mandiant / Google Threat Intelligence",
            # 官方 feed 的主機是 cloudblog.withgoogle.com(cloud.google.com 的 /rss/ 回 HTML);FeedBurner 是 Google 自營的鏡像
            ["https://cloudblog.withgoogle.com/topics/threat-intelligence/rss/", "https://feeds.feedburner.com/threatintelligence/pvexyqv7v0v"],
            relevance=False, research=True),
    _source("ot_securityweek", 4, "SecurityWeek ICS/OT 專區", "SecurityWeek ICS/OT", "SecurityWeek ICS/OT",
            ["https://www.securityweek.com/category/ics-ot/feed/",
             "https://news.google.com/rss/search?q=site:securityweek.com%20ics-ot%20when:14d&hl=en-US&gl=US&ceid=US:en"],
            tags=("ot",), relevance=False),
    _source("ot_industrialcyber", 4, "Industrial Cyber 產業媒體", "Industrial Cyber news", "Industrial Cyber",
            ["https://industrialcyber.co/feed/"], tags=("ot",), relevance=False),
    _source("cert_jpcert", 1, "JPCERT/CC(日本)", "JPCERT/CC (Japan)", "JPCERT/CC",
            ["https://www.jpcert.or.jp/rss/jpcert.rdf"], relevance=False,
            skip=re.compile(r"^\s*Weekly Report\s*[::]"), skip_label="Weekly Report"),
    _source("cert_certeu", 1, "CERT-EU(歐盟)", "CERT-EU (European Union)", "CERT-EU",
            ["https://cert.europa.eu/publications/security-advisories-rss"], relevance=False),
    _source("cert_nukib", 1, "NÚKIB(捷克)", "NÚKIB (Czechia)", "NÚKIB",
            # 首頁公告的正式 feed 是 /rss.xml;Google News 要用捷克語系,en-US 對同一查詢回 0 筆
            ["https://nukib.gov.cz/rss.xml", "https://news.google.com/rss/search?q=site:nukib.gov.cz%20when:30d&hl=cs&gl=CZ&ceid=CZ:cs"],
            relevance=False),
    # M4 第 09 張:只靠 Google News 鏡像的六個來源。必須排在表的最後(見檔頭);全部不過相關性濾網、套研究類的行銷頁過濾。
    _source("cert_enisa", 1, "ENISA(歐盟網路安全局)", "ENISA (EU Agency for Cybersecurity)", "ENISA",
            [_gnews("site:enisa.europa.eu%20when:30d")], relevance=False, research=True),
    _source("research_dragos", 4, "Dragos 工控威脅研究", "Dragos ICS threat research", "Dragos",
            [_gnews("site:dragos.com%20inurl:blog%20when:30d")], tags=("ot",), relevance=False, research=True),
    _source("research_nozomi", 4, "Nozomi Networks Labs 研究", "Nozomi Networks Labs research", "Nozomi Networks",
            [_gnews("site:nozominetworks.com/blog%20when:30d")], tags=("ot",), relevance=False, research=True),
    _source("research_sansics", 4, "SANS ICS 研究", "SANS ICS research", "SANS ICS",
            [_gnews("site:sans.org%20(%22ics%22%20OR%20%22operational%20technology%22)%20when:30d")],
            tags=("ot",), relevance=False, research=True),
    _source("research_team82", 4, "Claroty Team82 研究", "Claroty Team82 research", "Claroty Team82",
            # 第二種(關鍵字)回的多半是別家媒體對 Team82 的報導,短期空窗不啟用
            [_gnews("site:claroty.com/team82%20when:30d"), _gnews("%22team82%22%20claroty%20when:30d")],
            tags=("ot",), relevance=False, research=True),
    _source("ot_darkreading", 4, "Dark Reading ICS/OT 專區", "Dark Reading ICS/OT", "Dark Reading ICS/OT",
            [_gnews("site:darkreading.com/ics-ot-security%20when:14d")], tags=("ot",), relevance=False, research=True),
)
SOURCES_BY_KEY = {s.spec.key: s for s in SOURCES}


def collect(source, ctx, fetch, now, watchlist, *, known=()):
    """來源函式(交給 `Run.collect`)。`fetch(url)` 回傳有 `.body` 與 `.status` 的物件。"""
    feed, index = sc.fetch_feed(source.urls, fetch, ctx)
    # 原始 feed 的指紋(過濾與視窗之前的全部項目;M4 第 40 張)。Google News 鏡像的包裝網址每輪輪換,改用出處與標題
    mirrored = sc.is_mirror(source.urls[index])
    ctx.raw_progress = [f"{e['source']}\n{e['title']}" if mirrored else _key_of(e) for e in feed.items]
    entries = [(e, *dates.parse_date_detail(e["published"], now=now)) for e in feed.items]
    future = sum(reason == "future" for _, _, reason in entries)
    if future:
        ctx.note(f"排除 {future} 則未來日期")
    cutoff = now - timedelta(days=source.window_days)
    in_window = [e for e, posted, reason in entries if reason != "future" and (posted is None or posted >= cutoff)]
    skipped = sum(1 for e in in_window if _skipped(source, e))
    marketing = sum(1 for e in in_window if source.research and not _skipped(source, e) and e["title"]
                    and is_marketing(e["title"], research=True))

    seen = set()

    def keep(entry_):
        e, posted, reason = entry_
        if reason == "future":
            return False
        if not e["title"] or not _key_of(e):                  # 沒有標題或沒有任何識別碼:不成項目(仍計入 raw)
            return False
        if _skipped(source, e) or is_marketing(e["title"], research=source.research):
            return False
        # 只把可見文字交給初篩，連結網址與 HTML 屬性不構成資安證據。
        if source.relevance:
            summary = html_text.html_to_text(e["summary"])
            if not judgment.news_relevant(f"{e['title']} {summary}", watchlist, title=e["title"]):
                return False
        # finalize_items 已按日期降冪排序，同一識別碼只讓最新合格的一則占額度。
        key = _key_of(e)
        if key in seen:
            return False
        if posted is None:
            item_id = make_id("rss", source.spec.key, key)
            for records in known:
                prior = records.get(item_id)
                when = dates.parse_date(prior.get("date"), now=now) if prior else None
                if when and when < cutoff:
                    return False
        seen.add(key)
        return True

    result = sc.finalize_items(entries, date_of=lambda e: e[1], cutoff=cutoff, keep=keep, cap=source.cap)
    if skipped:
        ctx.note(f"視窗內 {skipped} 則 {source.skip_label} 不收")
    if marketing:                                             # 研究類的過濾較嚴,短標題的研究報告也可能被丟:寫出來才看得見
        ctx.note(f"視窗內 {marketing} 則被行銷頁過濾濾掉")
    items = [_build_item(source, e, posted, now, backup=index > 0) for e, posted, _ in ctx.apply(result)]
    if source.mirror:
        # Google News 的包裝網址會輪換。保留卡片 id，只在進度判定排除網址。
        ctx.prior_format_digest = sc.progress_digest(items)
        ctx.progress = [(i["sources"][0]["name"], i["title"], None if i["dateInferred"] else i["date"])
                        for i in items]
    return items


def _skipped(source, e):
    return bool(source.skip and source.skip.search(e["title"] or ""))


def _key_of(e):
    """項目識別:網址;沒有網址時用 guid(沿用舊系統 `make_id("rss", key, link)`,回放才對得上 id)。
    `feed_parser` 產出的欄位已去除頭尾空白。"""
    return e["link"] or e["id"]


def _build_item(source, e, posted, now, *, backup=False):
    label = "Google News" if backup and source.spec.key == "research_team82" else source.label
    link = e["link"]
    return {
        "id": make_id("rss", source.spec.key, _key_of(e)),
        "date": dates.to_iso(posted or now),
        "dateInferred": posted is None,
        # 鏡像:標題結尾是「 - 站名」、摘要欄只是指回同一連結的 HTML
        "title": sc.mirror_title(e) if source.mirror else e["title"],
        "summary": "" if source.mirror else html_text.html_to_text(e["summary"])[:SUMMARY_MAX].strip(),
        "url": link,
        "tier": source.spec.tier,
        "sourceKey": source.spec.key,
        "sources": [{"name": (e["source"] if source.mirror else "") or label, "url": link}],
        "tags": list(source.tags),
    }
