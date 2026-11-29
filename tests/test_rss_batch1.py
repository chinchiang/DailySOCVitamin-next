"""RSS 第一批:八個有官方 feed 的來源(SPEC §4.2;M4 第 08 張)。都走 `collector/news_rss.py`。

全部用固定資料,不連外網。`tests/fixtures/rss_batch1/` 是 2026-11-30 各官方 feed 的真實回應裁出的片段(每個來源 5～10 則;
拿掉全文欄位)。`ot_securityweek` 的官方分類 feed 對一般的請求回 403,要用收集器的抓取(會換瀏覽器標頭重試)才取得到。
"""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import confirmations as cf, http_fetch, judge_chain, judgment as jd, news_rss, rules_table as rt  # noqa: E402
from collector import source_contract as sc  # noqa: E402
from collector.ids import make_id  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

UTC = timezone.utc
FIXTURES = ROOT / "tests" / "fixtures" / "rss_batch1"
NOW = datetime(2026, 11, 29, 22, 0, tzinfo=UTC)
WATCHLIST = Watchlist.load()
BATCH = ("cert_jpcert", "cert_certeu", "cert_nukib", "research_unit42", "research_mandiant", "news_csn", "ot_securityweek", "ot_industrialcyber")


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status = body, status


def real(key):
    return (FIXTURES / f"{key}.xml").read_bytes()


def rss(*entries):
    """最小的合成 feed;`entries` 是 `(標題, 連結, pubDate)`。"""
    body = "".join(f"<item><title>{t}</title><link>{link}</link><description>text</description><pubDate>{p}</pubDate></item>" for t, link, p in entries)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>{body}</channel></rss>'.encode("utf-8")


def one_round(key, table, now=NOW, calls=None):
    source = news_rss.SOURCES_BY_KEY[key]

    def fetch(url, **kw):
        if calls is not None:
            calls.append(url)
        v = table.get(url, http_fetch.FetchError("network", "連線失敗"))
        if isinstance(v, Exception):
            raise v
        return Resp(v)
    run = sc.Run()
    items = run.collect(source.spec, lambda ctx: news_rss.collect(source, ctx, fetch, now, WATCHLIST))
    return run.health[key], items


def collected(key, body=None):
    source = news_rss.SOURCES_BY_KEY[key]
    return one_round(key, {source.urls[0]: real(key) if body is None else body})


DAY = "Sat, 28 Nov 2026 08:00:00 GMT"


class TableTest(unittest.TestCase):
    def test_the_eight_sources_follow_the_spec_table(self):                                     # SPEC §4.2
        got = {k: (s.spec.tier, s.cap, s.window_days, s.relevance, s.research, s.tags, len(s.urls)) for k, s in news_rss.SOURCES_BY_KEY.items() if k in BATCH}
        self.assertEqual(got, {
            "cert_jpcert": (1, 8, 14, False, False, (), 1),                                     # 擁有者 2026-11-30 裁示:拿掉已 404 的備援
            "cert_certeu": (1, 8, 14, False, False, (), 1),
            "cert_nukib": (1, 8, 30, False, False, (), 2),
            "research_unit42": (6, 10, 14, False, True, (), 1),
            "research_mandiant": (6, 10, 14, False, True, (), 2),
            "news_csn": (6, 30, 4, True, False, (), 3),
            "ot_securityweek": (4, 8, 14, False, False, ("ot",), 2),
            "ot_industrialcyber": (4, 8, 14, False, False, ("ot",), 1),
        })

    def test_caps_and_windows_come_from_the_rules_table(self):
        for key in BATCH:
            source = news_rss.SOURCES_BY_KEY[key]
            self.assertEqual(source.cap, rt.PARAMS["newsSourceCaps"][key], key)
            self.assertEqual(source.window_days, rt.PARAMS["newsSourceWindowDays"].get(key, rt.PARAMS["newsWindowDays"]), key)
        self.assertNotIn("news_csn", rt.PARAMS["newsSourceWindowDays"], "新聞用預設的 4 天")

    def test_the_first_five_news_sources_are_unchanged(self):
        for key in ("news_bleeping", "news_therecord", "news_hackernews", "news_securityweek", "news_databreaches"):
            source = news_rss.SOURCES_BY_KEY[key]
            self.assertEqual((source.window_days, source.relevance, source.research, source.spec.category), (4, True, False, "filtered_news"), key)

    def test_only_the_relevance_filtered_news_source_has_the_five_day_stale_threshold(self):
        self.assertEqual(sc.stale_threshold("news_csn", news_rss.SOURCES_BY_KEY["news_csn"].spec.category), 5)
        for key in BATCH:
            if key != "news_csn":
                self.assertEqual(sc.stale_threshold(key, news_rss.SOURCES_BY_KEY[key].spec.category), 30, key)

    def test_the_official_addresses(self):
        urls = {k: news_rss.SOURCES_BY_KEY[k].urls for k in BATCH}
        self.assertEqual(urls["cert_jpcert"], ("https://www.jpcert.or.jp/rss/jpcert.rdf",))
        self.assertEqual(urls["cert_certeu"], ("https://cert.europa.eu/publications/security-advisories-rss",))
        self.assertEqual(urls["cert_nukib"][0], "https://nukib.gov.cz/rss.xml")
        self.assertIn("hl=cs", urls["cert_nukib"][1])                                           # Google News 要用捷克語系才有結果
        self.assertEqual(urls["research_unit42"], ("https://unit42.paloaltonetworks.com/feed/",))
        self.assertEqual(urls["research_mandiant"], ("https://cloudblog.withgoogle.com/topics/threat-intelligence/rss/",
                                                     "https://feeds.feedburner.com/threatintelligence/pvexyqv7v0v"))
        self.assertEqual(urls["news_csn"][:2], ("https://feeds.feedburner.com/cyber-security-news", "https://cybersecuritynews.com/feed/"))
        self.assertEqual(urls["ot_securityweek"][0], "https://www.securityweek.com/category/ics-ot/feed/")
        self.assertEqual(urls["ot_industrialcyber"], ("https://industrialcyber.co/feed/",))


class JpcertTest(unittest.TestCase):
    def test_weekly_report_entries_are_not_collected(self):
        """擁有者 2026-11-30 裁示。Weekly Report 的十幾則其實在同一頁的不同錨點:去重的網址鍵忽略錨點,會併成一張,還會佔滿上限、擠掉警示。"""
        health, items = collected("cert_jpcert")
        self.assertEqual([i["title"][:4] for i in items], ["注意喚起"])
        self.assertEqual((health.status, health.raw), ("ok", 8))
        self.assertTrue(any("6 則" in n and "Weekly Report" in n for n in health.notes), health.notes)

    def test_an_alert_is_kept_without_passing_the_relevance_filter(self):
        _, items = collected("cert_jpcert")
        [item] = items
        self.assertEqual((item["tier"], item["sourceKey"], item["tags"], item["dateInferred"]), (1, "cert_jpcert", [], False))
        self.assertEqual(item["id"], make_id("rss", "cert_jpcert", item["url"]))
        self.assertTrue(item["url"].startswith("https://www.jpcert.or.jp/at/"), item["url"])
        self.assertEqual(item["sources"], [{"name": "JPCERT/CC", "url": item["url"]}])

    def test_only_titles_that_start_with_weekly_report_are_skipped_and_only_those_in_the_window_are_counted(self):
        body = rss(("Weekly Report: 複数の製品に脆弱性", "https://www.jpcert.or.jp/wr/1.html#1", DAY),
                   ("Weekly Report:古い号", "https://www.jpcert.or.jp/wr/0.html#1", "Thu, 01 Oct 2026 08:00:00 GMT"),
                   ("注意喚起: Annual Threat Report に関する注意", "https://www.jpcert.or.jp/at/1.html", DAY))
        health, items = collected("cert_jpcert", body)
        self.assertEqual([i["url"] for i in items], ["https://www.jpcert.or.jp/at/1.html"])
        self.assertTrue(any("1 則" in n for n in health.notes), health.notes)

    def test_the_weekly_report_rule_is_only_for_jpcert(self):
        _, items = collected("cert_certeu", rss(("Weekly Report: something", "https://cert.europa.eu/x", DAY)))
        self.assertEqual(len(items), 1)


class WindowAndFilterTest(unittest.TestCase):
    def test_cert_eu_keeps_the_advisories_of_the_last_fourteen_days(self):
        health, items = collected("cert_certeu")
        self.assertEqual(([i["title"][:8] for i in items], health.raw), (["2026-022", "2026-021"], 6))

    def test_nukib_keeps_thirty_days_in_czech(self):
        health, items = collected("cert_nukib")
        self.assertEqual((len(items), health.raw, items[0]["tier"]), (5, 7, 1))

    def test_each_source_uses_its_own_window(self):
        entries = [("Advisory ten days old", "https://x.example/10", "Thu, 19 Nov 2026 22:00:00 GMT"), ("Advisory twenty days old", "https://x.example/20", "Mon, 09 Nov 2026 22:00:00 GMT"),
                   ("Advisory forty days old", "https://x.example/40", "Tue, 20 Oct 2026 22:00:00 GMT")]
        self.assertEqual(len(collected("cert_certeu", rss(*entries))[1]), 1)                    # 14 天
        self.assertEqual(len(collected("cert_nukib", rss(*entries))[1]), 2)                     # 30 天
        self.assertEqual(len(collected("news_csn", rss(("Ransomware attack hits Taiwan chip maker TSMC", "https://x.example/1", "Wed, 25 Nov 2026 21:59:00 GMT"),
                                                       ("Ransomware attack hits Taiwan chip maker Foxconn", "https://x.example/2", "Wed, 25 Nov 2026 22:00:00 GMT")))[1]), 1)   # 4 天

    def test_csn_is_the_only_one_that_passes_the_relevance_filter(self):
        health, items = collected("news_csn")
        self.assertEqual((len(items), health.raw), (2, 10))
        plain = rss(("Company publishes quarterly results", "https://x.example/q", DAY))
        self.assertEqual(len(collected("news_csn", plain)[1]), 0)
        for key in ("cert_certeu", "cert_nukib", "ot_industrialcyber", "ot_securityweek"):
            self.assertEqual(len(collected(key, plain)[1]), 1, key)

    def test_securityweek_ot_keeps_fourteen_days_and_is_tagged_ot(self):
        health, items = collected("ot_securityweek")
        self.assertEqual((len(items), health.raw), (3, 6))
        self.assertTrue(all(i["tags"] == ["ot"] and i["tier"] == 4 and i["url"].startswith("https://www.securityweek.com/") for i in items))

    def test_industrial_cyber_is_capped_at_eight_and_tagged_ot(self):
        health, items = collected("ot_industrialcyber")
        self.assertEqual((len(items), health.truncated), (8, 1))
        self.assertTrue(all(i["tags"] == ["ot"] and i["tier"] == 4 for i in items))
        dates_ = [i["date"] for i in items]
        self.assertEqual(dates_, sorted(dates_, reverse=True))

    def test_long_summaries_are_cut(self):
        for key in ("research_mandiant", "ot_industrialcyber"):
            _, items = collected(key)
            self.assertTrue(items and all(len(i["summary"]) <= news_rss.SUMMARY_MAX and "<" not in i["summary"] for i in items), key)


class ResearchFilterTest(unittest.TestCase):
    """研究類來源另有較嚴的行銷頁過濾(AC-S14;沿用舊系統 `is_boring(research=True)`):課程、活動、白皮書、併購、
    以及去掉站名後不到五個字又沒有威脅或研究字樣的產品頁。標題具威脅語意的不算。"""

    def test_marketing_pages_are_dropped_only_for_research_sources(self):
        for title in ("ICS Security Training Course", "Acme Named a Leader in the Gartner Magic Quadrant", "Join the 2026 Threat Summit", "Exposure Management - Dragos",
                      "New White Paper on OT Visibility"):
            self.assertTrue(news_rss.is_marketing(title, research=True), title)
            self.assertFalse(news_rss.is_marketing(title), title)

    def test_a_short_product_page_is_at_most_four_words_after_the_site_name_is_removed(self):
        self.assertTrue(news_rss.is_marketing("Industrial Asset Visibility Platform", research=True))                 # 4 個字
        self.assertFalse(news_rss.is_marketing("Industrial Asset Visibility Platform Overview", research=True))       # 5 個字
        self.assertTrue(news_rss.is_marketing("Secure Remote Access Platform - Dragos", research=True))               # 去掉站名後 4 個字
        self.assertTrue(news_rss.is_marketing("Secure Remote Access Platform | Nozomi Networks", research=True))

    def test_threat_wording_keeps_a_title(self):
        for title in ("Phishing Campaign Abuses Training Portals", "ARMORY CASTLE Exploits vSphere", "Threat Landscape Report", "OT Threat Research - Dragos",
                      "Ransomware Group Targets Summit Attendees"):
            self.assertFalse(news_rss.is_marketing(title, research=True), title)

    def test_the_real_research_feeds(self):
        health, items = collected("research_unit42")
        self.assertEqual((len(items), health.raw, items[0]["tier"], items[0]["tags"]), (6, 8, 6, []))
        health, items = collected("research_mandiant")
        self.assertEqual((len(items), health.raw), (3, 5))

    def test_a_course_page_in_a_research_feed_is_dropped(self):
        body = rss(("OT Security Training Course", "https://x.example/c", DAY), ("New Backdoor Targets Routers", "https://x.example/b", DAY))
        self.assertEqual([i["title"] for i in collected("research_unit42", body)[1]], ["New Backdoor Targets Routers"])
        self.assertEqual(len(collected("ot_industrialcyber", body)[1]), 2)                      # 非研究類不套這層


class FallbackTest(unittest.TestCase):
    def test_csn_falls_back_from_the_mirror_to_the_site_when_it_gets_html(self):                # AC-S01:原站對 runner 回 CAPTCHA
        source = news_rss.SOURCES_BY_KEY["news_csn"]
        calls = []
        health, items = one_round("news_csn", {source.urls[0]: b"<!DOCTYPE html><html><body>captcha</body></html>", source.urls[1]: real("news_csn")}, calls=calls)
        self.assertEqual((health.status, len(items), calls), ("ok", 2, list(source.urls[:2])))
        self.assertTrue(any("備援" in n for n in health.notes), health.notes)

    def test_securityweek_ot_falls_back_to_the_mirror(self):
        source = news_rss.SOURCES_BY_KEY["ot_securityweek"]
        body = rss(("Hackers Target Water Utility PLCs", "https://www.securityweek.com/a", DAY))
        health, items = one_round("ot_securityweek", {source.urls[1]: body})
        self.assertEqual((health.status, [i["tags"] for i in items], items[0]["tier"]), ("ok", [["ot"]], 4))

    def test_a_single_address_source_that_fails_is_an_error(self):                              # AC-S02
        for key in ("cert_jpcert", "cert_certeu", "research_unit42", "ot_industrialcyber"):
            health, items = one_round(key, {})
            self.assertEqual((health.status, items), ("error", []), key)

    def test_a_feed_with_a_doctype_is_refused(self):                                            # AC-S03
        body = b'<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY x "y">]><rss version="2.0"><channel><title>t</title></channel></rss>'
        health, items = collected("cert_certeu", body)
        self.assertEqual((health.status, items), ("error", []))


CTX = jd.JudgmentContext(WATCHLIST, Ledger({}))
BOOK = cf.ConfirmationBook(cf.parse_confirmations({"schemaVersion": cf.SCHEMA_VERSION, "confirmations": []}, NOW), CTX)


class JudgmentTest(unittest.TestCase):
    def reliability(self, key):
        _, items = collected(key)
        out = judge_chain.judge_item({**items[0], "sourceTags": list(items[0]["tags"]), "corroboration": 1}, CTX, {key: "ok"}, BOOK)
        return out["admiralty"][0], out["priority"]

    def test_reliability_follows_the_source_table(self):                                        # SPEC §6.5:CERT A、研究與資安媒體 B、二手轉載 C
        got = {key: self.reliability(key) for key in BATCH}
        self.assertEqual({k: v[0] for k, v in got.items()}, {"cert_jpcert": "A", "cert_certeu": "A", "cert_nukib": "A", "research_unit42": "B",
                                                              "research_mandiant": "B", "news_csn": "C", "ot_securityweek": "B", "ot_industrialcyber": "C"})


if __name__ == "__main__":
    unittest.main()
