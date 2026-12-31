"""核心新聞 RSS(五個 B 級媒體;SPEC §4.2 T6、§4.1 S-5、S-10、§6.2;AC-S14;票 19)。

全部用固定資料,不連外網。
"""
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import http_fetch, judgment as jd, news_rss, source_contract as sc  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.ids import make_id  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

UTC = timezone.utc
NOW = datetime(2026, 11, 10, 12, 0, tzinfo=UTC)
CORE = ["news_bleeping", "news_therecord", "news_hackernews", "news_securityweek", "news_databreaches"]     # M1/M2 的五個專業資安媒體
CORE_SOURCES = [news_rss.SOURCES_BY_KEY[k] for k in CORE]
WL = Watchlist.load()
RELEVANT = "Foxconn hit by ransomware attack"                    # 資安語意 + 監控名單公司


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status = body, status


def serving(table):
    """`table`:{網址: bytes 或例外};未列的網址視為連不上。"""
    def fetch(url, **kw):
        v = table.get(url, http_fetch.FetchError("network", "連線失敗"))
        if isinstance(v, Exception):
            raise v
        return Resp(v)
    return fetch


def rss(*entries):
    """`entries`:dict(title, link, date(datetime 或 None), summary, guid)。"""
    rows = []
    for e in entries:
        parts = [f"<title>{escape(e.get('title', ''))}</title>"]
        if e.get("link"):
            parts.append(f"<link>{escape(e['link'])}</link>")
        if e.get("guid"):
            parts.append(f"<guid>{escape(e['guid'])}</guid>")
        if e.get("date"):
            parts.append(f"<pubDate>{e['date'].strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate>")
        if e.get("summary"):
            parts.append(f"<description>{escape(e['summary'])}</description>")
        rows.append("<item>" + "".join(parts) + "</item>")
    return ('<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>'
            + "".join(rows) + "</channel></rss>").encode()


def entry(title=RELEVANT, n=0, age=timedelta(hours=1), **kw):
    return {"title": title, "link": f"https://news.example.test/a/{n}", "date": NOW - age, **kw}


def collected(key, table):
    """經 `Run` 收集一個來源,回傳 `(health, items)`。"""
    src = news_rss.SOURCES_BY_KEY[key]
    run = sc.Run()
    items = run.collect(src.spec, lambda ctx: news_rss.collect(src, ctx, serving(table), NOW, WL))
    return run.health[key], items


def primary(key):
    return news_rss.SOURCES_BY_KEY[key].urls[0]


class MarketingTest(unittest.TestCase):
    """AC-S14:行銷文、徵才、網站靜態頁被濾除;標題具威脅語意的一般行銷字樣不得誤殺。"""

    def test_soft_marketing_titles_are_filtered(self):
        for title in ("We're hiring: Senior Security Engineer", "Careers at The Record",
                      "Acme named Partner of the Year", "Security Awards 2026 winners",
                      "Press release: Acme launches new platform", "Product launch: SuperFirewall 9",
                      "Customer stories: how Acme stays secure", "Job openings in our newsroom"):
            with self.subTest(title=title):
                self.assertTrue(news_rss.is_marketing(title))

    def test_soft_marketing_words_do_not_hide_a_threat_headline(self):
        for title in ("Career-themed phishing targets Taiwan chip engineers",
                      "Hackers pose as job openings recruiters to breach Taiwan chip firms",
                      "Acme ransomware attack disclosed in press release",
                      "Supply-chain attack on Acme disclosed in press release",
                      "Data breach at Acme disclosed in press release"):
            with self.subTest(title=title):
                self.assertFalse(news_rss.is_marketing(title))

    def test_events_and_static_pages_are_filtered_even_with_threat_words(self):
        for title in ("Webinar: Defending against ransomware", "Ransomware Summit 2026 agenda",
                      "Frequently Asked Questions - ENISA", "FAQ | BleepingComputer", "FAQs about phishing", "Ransomware FAQ - CISA",
                      "Terms of Use", "Terms and Conditions", "Privacy Policy", "Cookie notice",
                      "Legal notice", "Glossary of ransomware terms", "Vacancies", "About us",
                      "Accessibility statement", "Sitemap", "Contact us", "Home | SecurityWeek",
                      "SecurityWeek - Home", "Untitled", "News - DataBreaches.net", "Page 2 - The Record",
                      "User guide for the breach portal", "SANS Institute - SANS Institute"):
            with self.subTest(title=title):
                self.assertTrue(news_rss.is_marketing(title))

    def test_ordinary_news_is_not_marketing(self):
        self.assertFalse(news_rss.is_marketing("Foxconn confirms cyberattack on Mexico plant"))



class CollectTest(unittest.TestCase):
    def test_a_relevant_entry_becomes_an_item(self):
        e = entry(summary="<p>The <b>Taiwanese</b> manufacturer said &amp; confirmed.</p>")
        health, items = collected("news_bleeping", {primary("news_bleeping"): rss(e)})
        self.assertEqual((health.status, health.items, health.raw, health.http), ("ok", 1, 1, 200))
        item = items[0]
        self.assertEqual(item["id"], make_id("rss", "news_bleeping", e["link"]))
        self.assertEqual((item["title"], item["url"], item["date"], item["dateInferred"]),
                         (RELEVANT, e["link"], e["date"].isoformat(), False))
        self.assertEqual(item["summary"], "The Taiwanese manufacturer said & confirmed.")
        self.assertEqual((item["tier"], item["sourceKey"], item["tags"]), (6, "news_bleeping", []))
        self.assertEqual(item["sources"], [{"name": "BleepingComputer", "url": e["link"]}])


    def test_window_relevance_and_marketing_filters_apply_and_raw_counts_everything(self):
        feed = rss(entry(n=0, age=timedelta(days=4)),                                  # 視窗邊界:含
                   entry(n=1, age=timedelta(days=4, seconds=1)),                       # 視窗外
                   entry("Foxconn reports record quarterly revenue", n=2),             # 無資安語意
                   entry("New Android banking malware spreads in Brazil", n=3),       # 有資安語意但無關聯
                   entry("Webinar: Foxconn ransomware attack lessons", n=4),           # 活動頁
                   entry("Ransomware gang hits Taiwan hospital", n=5))                 # 臺灣關鍵字
        health, items = collected("news_bleeping", {primary("news_bleeping"): feed})
        self.assertEqual([i["url"].rsplit("/", 1)[1] for i in items], ["5", "0"])
        self.assertEqual((health.raw, health.items, health.truncated), (6, 2, None))


    def test_cap_applies_after_filtering_to_the_newest_entries(self):                        # S-5
        cap = news_rss.SOURCES_BY_KEY["news_bleeping"].cap
        self.assertEqual(cap, 30)
        noise = [entry("Webinar: Foxconn ransomware", n=100 + i, age=timedelta(minutes=i)) for i in range(10)]
        real = [entry(n=i, age=timedelta(hours=1 + i)) for i in range(cap + 5)]
        health, items = collected("news_bleeping", {primary("news_bleeping"): rss(*reversed(noise + real))})
        self.assertEqual([i["url"].rsplit("/", 1)[1] for i in items], [str(i) for i in range(cap)])
        self.assertEqual((health.raw, health.items, health.truncated), (10 + cap + 5, cap, 5))


    def test_relevance_reads_the_summary_too(self):
        e = entry("Hackers breach electronics maker", summary="The victim is Foxconn.")
        _, items = collected("news_bleeping", {primary("news_bleeping"): rss(e)})
        self.assertEqual(len(items), 1)

    def test_summary_is_cut_to_400_characters(self):
        _, items = collected("news_bleeping", {primary("news_bleeping"): rss(entry(summary="x" * 1000))})
        self.assertEqual(items[0]["summary"], "x" * 400)

    def test_undated_entry_is_stamped_now_and_marked_inferred(self):                          # S-6 由第 20 張回填
        health, items = collected("news_bleeping", {primary("news_bleeping"): rss(entry(date=None))})
        self.assertEqual([(i["date"], i["dateInferred"]) for i in items], [(NOW.isoformat(), True)])

    def test_entry_without_link_is_identified_by_its_guid(self):
        e = entry(link=None, guid="tag:bleepingcomputer.com,2026:12345")
        _, items = collected("news_bleeping", {primary("news_bleeping"): rss(e)})
        self.assertEqual([i["id"] for i in items], [make_id("rss", "news_bleeping", e["guid"])])

    def test_entries_without_title_or_without_any_identifier_are_dropped_but_counted(self):
        feed = rss(entry(n=0), entry(title="", n=1, summary=RELEVANT), entry(n=2, link=None),
                   entry(title="   ", n=3, summary=RELEVANT))
        health, items = collected("news_bleeping", {primary("news_bleeping"): feed})
        self.assertEqual([i["url"].rsplit("/", 1)[1] for i in items], ["0"])
        self.assertEqual((health.raw, health.items), (4, 1))



    def test_html_primary_switches_to_the_backup_and_leaves_a_note(self):
        urls = news_rss.SOURCES_BY_KEY["news_securityweek"].urls
        health, items = collected("news_securityweek", {urls[0]: b"<!DOCTYPE html><html>captcha</html>",
                                                        urls[1]: rss(entry())})
        self.assertEqual((health.status, len(items)), ("ok", 1))
        self.assertTrue(any("備援" in n for n in health.notes))

    def test_all_urls_failing_is_an_error_with_no_items(self):
        health, items = collected("news_securityweek", {})
        self.assertEqual((health.status, items), ("error", []))

    def test_databreaches_items_carry_the_leak_tag(self):
        _, items = collected("news_databreaches", {primary("news_databreaches"): rss(entry())})
        self.assertEqual([i["tags"] for i in items], [["leak"]])


class SourceTableTest(unittest.TestCase):
    """§4.2 T6:核心五個 B 級媒體;`news_csn`、`news_reuters`(C 級)不在 M1。"""

    def test_the_five_core_news_sources_come_first(self):
        """M4 第 08 張起這張表還有 CERT、研究與 OT 來源(`tests/test_rss_batch1.py`);核心五個排在最前面、設定不變。"""
        self.assertEqual([s.spec.key for s in news_rss.SOURCES][:5], CORE)

    def test_caps_tags_tier_and_stale_category(self):
        table = {s.spec.key: (s.cap, s.tags, s.spec.tier, s.spec.category) for s in CORE_SOURCES}
        self.assertEqual(table, {
            "news_bleeping": (30, (), 6, "filtered_news"), "news_therecord": (30, (), 6, "filtered_news"),
            "news_hackernews": (30, (), 6, "filtered_news"), "news_securityweek": (30, (), 6, "filtered_news"),
            "news_databreaches": (20, ("leak",), 6, "filtered_news")})
        self.assertEqual(news_rss.NEWS_WINDOW_DAYS, 4)

    def test_feed_urls(self):
        self.assertEqual({s.spec.key: s.urls for s in CORE_SOURCES}, {
            "news_bleeping": ("https://www.bleepingcomputer.com/feed/",),
            "news_therecord": ("https://therecord.media/feed",),
            "news_hackernews": ("https://feeds.feedburner.com/TheHackersNews",),
            "news_securityweek": ("https://www.securityweek.com/feed/", "https://feeds.feedburner.com/securityweek"),
            "news_databreaches": ("https://databreaches.net/feed/", "https://www.databreaches.net/feed/")})

    def test_out_of_scope_news_sources_have_no_collector(self):
        for path in sorted((ROOT / "collector").glob("*.py")):
            if path.name == "rules_table.py":                     # 可靠度 C 的成員清單(§6.4.1)不是收集程式
                continue
            text = path.read_text(encoding="utf-8")
            for key in ("news_reuters",):                         # `news_csn` 自 M4 第 08 張起收;Reuters 依 M4 第 09 張的裁示不收(鏡像回的是一般新聞)
                with self.subTest(file=path.name, key=key):
                    self.assertFalse(key in text, f"{path.name} 出現 {key}")



def one_round(now, table, state):
    """五個新聞來源同一輪走 `Run`,回傳 `(run, items_by_key, summary)`。"""
    run = sc.Run()
    items = {src.spec.key: run.collect(src.spec, lambda ctx, src=src: news_rss.collect(src, ctx, serving(table), now, WL))
             for src in CORE_SOURCES}
    stale = sc.update_stale(state, list(run.health.values()), now)
    return run, items, sc.summarize(run, stale)


def all_serving(feed_of):
    return {s.urls[0]: feed_of(s.spec.key) for s in news_rss.SOURCES}


class RoundTest(unittest.TestCase):
    """五個來源各自獨立失敗、各自有健康列與過期門檻(S-2、S-10)。"""

    def test_one_failing_source_leaves_the_other_four_untouched(self):
        table = all_serving(lambda key: rss(entry()))
        table[primary("news_therecord")] = b"not a feed"
        run, items, summary = one_round(NOW, table, {})
        self.assertEqual({k: (h.status, h.items) for k, h in run.health.items()}, {
            "news_bleeping": ("ok", 1), "news_therecord": ("error", 0), "news_hackernews": ("ok", 1),
            "news_securityweek": ("ok", 1), "news_databreaches": ("ok", 1)})
        self.assertEqual(summary["criticalErrors"], [])                       # 新聞不是關鍵來源

    def test_stale_after_more_than_five_days_without_kept_items_and_never_critical(self):
        state = {}
        one_round(NOW, all_serving(lambda key: rss(entry())), state)
        quiet = all_serving(lambda key: rss())                                # 正常回應、0 筆
        _, _, at_five = one_round(NOW + timedelta(days=5, hours=23), quiet, state)
        self.assertEqual(at_five["criticalStale"], [])
        run, _, at_six = one_round(NOW + timedelta(days=6), quiet, state)
        self.assertEqual({k: h.stale_days for k, h in run.health.items()}, dict.fromkeys(CORE, 6))
        self.assertEqual(at_six["criticalStale"], [])

    def test_five_day_threshold_comes_from_the_filtered_news_category(self):
        for src in CORE_SOURCES:
            with self.subTest(key=src.spec.key):
                self.assertEqual(sc.stale_threshold(src.spec.key, src.spec.category), 5)


class AttributionTest(unittest.TestCase):
    """§6.2:新聞項目只歸給標題點名的公司;順帶提及者(摘要裡的客戶)不是受害公司。"""

    def test_news_item_is_attributed_only_to_the_company_named_in_the_title(self):
        e = entry(summary="The incident may affect customers including Quanta Computer.")
        _, items = collected("news_bleeping", {primary("news_bleeping"): rss(e)})
        ctx = jd.JudgmentContext(WL, Ledger({}))
        item = {**items[0], "matchedCompanies": jd.attribute_companies(items[0], ctx)}
        self.assertEqual(sorted(c["id"] for c in item["matchedCompanies"]), ["foxconn", "quanta"])
        self.assertEqual([c["id"] for c in jd.victim_companies(item, ctx)], ["foxconn"])


if __name__ == "__main__":
    unittest.main()


class RawProgressTest(unittest.TestCase):
    """M4 第 40 張:來源回報「原始 feed 的指紋」,S-10 才分得出來源停了、還是活著但沒有相關新聞。"""

    def digest(self, *entries, key="news_hackernews"):
        health, _ = collected(key, {primary(key): rss(*entries)})
        self.assertEqual(health.status, "ok")
        return health.raw_digest

    def test_a_new_raw_entry_changes_it_even_when_the_filter_drops_everything(self):
        one = self.digest(entry("Cooking tips", n=1), entry("Sports news", n=2))
        two = self.digest(entry("Cooking tips", n=1), entry("Weather report", n=3))
        self.assertRegex(one, r"^[0-9a-f]{64}$")
        self.assertNotEqual(one, two)

    def test_order_titles_dates_and_the_window_do_not_matter(self):
        a, b = entry("Cooking tips", n=1), entry("Sports news", n=2)
        base = self.digest(a, b)
        self.assertEqual(self.digest(b, a), base)
        self.assertEqual(self.digest(entry("Retitled", n=1, age=timedelta(days=40)), b), base)
        self.assertEqual(self.digest(a, b, a), base)                       # 重複的項目只算一次

    def test_an_empty_feed_has_one_fixed_fingerprint(self):
        self.assertEqual(self.digest(), self.digest())
        self.assertNotEqual(self.digest(), self.digest(entry("Cooking tips", n=1)))

    def test_entries_without_any_identifier_are_ignored(self):
        a = entry("Cooking tips", n=1)
        self.assertEqual(self.digest(a, {"title": "No link", "date": NOW}), self.digest(a))

    def test_the_fingerprint_is_private(self):
        health, _ = collected("news_hackernews", {primary("news_hackernews"): rss(entry(n=1))})
        self.assertNotIn(health.raw_digest, json.dumps(health.to_dict()))

    def test_a_failed_source_reports_none(self):
        health, _ = collected("news_hackernews", {})
        self.assertEqual((health.status, health.raw_digest), ("error", None))

    def test_a_mirror_backup_is_fingerprinted_by_publisher_and_title_not_by_its_rotating_links(self):
        """Google News 的包裝網址每輪輪換:用連結當指紋,停更的來源會被當成一直有新內容。"""
        key = "news_csn"
        mirror = news_rss.SOURCES_BY_KEY[key].urls[-1]
        self.assertTrue(sc.is_mirror(mirror))

        def digest(*entries):
            health, _ = collected(key, {mirror: rss(*entries)})                 # 前兩個網址沒有回應 → 走鏡像備援
            self.assertEqual(health.status, "ok")
            return health.raw_digest

        def wrapped(title, token):
            return {"title": title, "link": f"https://news.google.com/rss/articles/{token}", "date": NOW}

        base = digest(wrapped("Story one", "aaa"), wrapped("Story two", "bbb"))
        self.assertEqual(digest(wrapped("Story two", "ccc"), wrapped("Story one", "ddd")), base)   # 同樣的報導、網址換了
        self.assertNotEqual(digest(wrapped("Story one", "aaa"), wrapped("Story three", "bbb")), base)
        self.assertNotEqual(digest(wrapped("Story one", "aaa")), base)

    def test_an_official_feed_is_still_fingerprinted_by_link(self):
        a, b = entry("Same title", n=1), entry("Same title", n=2)                # 官方 feed:標題相同、連結不同是兩則
        self.assertNotEqual(self.digest(a), self.digest(b))
