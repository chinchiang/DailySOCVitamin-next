"""RSS 第二批:只靠 Google News 鏡像的六個來源(SPEC §4.2;M4 第 09 張)。都走 `collector/news_rss.py`。

全部用固定資料,不連外網。`tests/fixtures/rss_batch2/` 是 2026-12-01 各鏡像查詢的真實回應(`cert_enisa` 由 100 則裁成 12 則,其餘是整份)。
鏡像的連結是 `news.google.com/rss/articles/…` 的不透明網址、摘要欄只是指回同一連結的 HTML、標題結尾帶「 - 站名」。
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
FIXTURES = ROOT / "tests" / "fixtures" / "rss_batch2"
NOW = datetime(2026, 12, 1, 3, 0, tzinfo=UTC)
WATCHLIST = Watchlist.load()
MIRRORS = ("cert_enisa", "research_dragos", "research_nozomi", "research_sansics", "research_team82", "ot_darkreading")
DAY = "Mon, 30 Nov 2026 08:00:00 GMT"


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status = body, status


def real(name):
    return (FIXTURES / f"{name}.xml").read_bytes()


def rss(*entries):
    """最小的合成鏡像 feed;`entries` 是 `(標題, 連結, pubDate[, <source> 的站名])`,摘要比照真實回應(一段連結)。"""
    body = "".join(f'<item><title>{e[0]}</title><link>{e[1]}</link><description>&lt;a href="{e[1]}"&gt;{e[0]}&lt;/a&gt;</description>'
                   f"<pubDate>{e[2]}</pubDate>" + (f'<source url="https://example.test">{e[3]}</source>' if len(e) > 3 else "") + "</item>"
                   for e in entries)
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


class TableTest(unittest.TestCase):
    def test_the_six_mirror_sources_follow_the_spec_table(self):                                # SPEC §4.2
        got = {k: (s.spec.tier, s.cap, s.window_days, s.relevance, s.research, s.tags, len(s.urls), s.mirror, s.spec.category)
               for k, s in news_rss.SOURCES_BY_KEY.items() if k in MIRRORS}
        self.assertEqual(got, {
            "cert_enisa": (1, 8, 30, False, True, (), 1, True, "mirror_research"),
            "research_dragos": (4, 10, 14, False, True, ("ot",), 1, True, "mirror_research"),
            "research_nozomi": (4, 8, 30, False, True, ("ot",), 1, True, "mirror_research"),
            "research_sansics": (4, 6, 30, False, True, ("ot",), 1, True, "mirror_research"),
            "research_team82": (4, 10, 30, False, True, ("ot",), 2, True, "mirror_research"),
            "ot_darkreading": (4, 8, 14, False, True, ("ot",), 1, True, "mirror_research"),
        })

    def test_the_mirrors_are_exactly_the_sources_whose_addresses_are_all_google_news(self):
        mirrors = [s.spec.key for s in news_rss.SOURCES if s.mirror]
        self.assertEqual(sorted(mirrors), sorted(MIRRORS))
        self.assertFalse(news_rss.SOURCES_BY_KEY["ot_securityweek"].mirror, "有官方 feed、鏡像只是備援的不算")
        self.assertFalse(news_rss.SOURCES_BY_KEY["cert_nukib"].mirror)

    def test_the_mirrors_come_last_in_the_table(self):
        """擁有者 2026-12-01 裁示:鏡像排最後——整輪時間不夠時先被略過的是它們(收集照這張表的順序)。"""
        keys = [s.spec.key for s in news_rss.SOURCES]
        self.assertEqual(sorted(keys[-len(MIRRORS):]), sorted(MIRRORS))

    def test_reuters_is_not_collected(self):
        """擁有者 2026-12-01 裁示:鏡像查詢回的是 Reuters 的一般新聞,過相關性濾網後是 0 則。"""
        self.assertNotIn("news_reuters", news_rss.SOURCES_BY_KEY)
        self.assertNotIn("news_reuters", rt.PARAMS["newsSourceCaps"])

    def test_caps_windows_and_the_stale_threshold_come_from_the_rules_table(self):
        for key in MIRRORS:
            source = news_rss.SOURCES_BY_KEY[key]
            self.assertEqual((source.cap, source.window_days), (rt.PARAMS["newsSourceCaps"][key], rt.PARAMS["newsSourceWindowDays"][key]), key)
            self.assertEqual(sc.stale_threshold(key, source.spec.category), rt.PARAMS["sourceStaleDaysByCategory"]["mirror_research"], key)
        self.assertEqual(rt.PARAMS["sourceStaleDaysByCategory"]["mirror_research"], 14)

    def test_the_queries(self):
        urls = {k: news_rss.SOURCES_BY_KEY[k].urls for k in MIRRORS}
        self.assertTrue(all(u.startswith("https://news.google.com/rss/search?q=") for us in urls.values() for u in us))
        self.assertTrue(all(u.endswith("&hl=en-US&gl=US&ceid=US:en") for us in urls.values() for u in us), "語系換了,同一查詢回的筆數會不同")
        self.assertIn("site:sans.org%20(%22ics%22%20OR%20%22operational%20technology%22)%20when:30d", urls["research_sansics"][0])
        self.assertIn("site:enisa.europa.eu%20when:30d", urls["cert_enisa"][0])
        self.assertIn("site:dragos.com%20inurl:blog", urls["research_dragos"][0])
        self.assertIn("site:nozominetworks.com/blog", urls["research_nozomi"][0])
        self.assertIn("site:claroty.com/team82", urls["research_team82"][0])
        self.assertIn("%22team82%22%20claroty", urls["research_team82"][1])
        self.assertIn("site:darkreading.com/ics-ot-security", urls["ot_darkreading"][0])


class MirrorItemTest(unittest.TestCase):
    def test_the_site_name_is_dropped_from_the_title_and_the_link_only_summary_is_emptied(self):
        _, items = collected("research_dragos")
        self.assertEqual([i["title"] for i in items], ["The Patch You Didn’t Apply: MTSA’s Risk Management Requirement",
                                                       "Three breaches, endless leaks: Your AI supply chain needs canaries",
                                                       "What Frontier AI Can Do in xOT, and What It Means for Defenders"])
        self.assertEqual({i["summary"] for i in items}, {""})

    def test_the_google_news_link_is_kept_as_the_address_and_the_id(self):
        """連結不還原(還原要逐則多一次請求):項目的網址就是 Google News 的網址,id 沿用 `make_id("rss", 來源, 連結)`。"""
        _, items = collected("research_dragos")
        item = items[0]
        self.assertTrue(item["url"].startswith("https://news.google.com/rss/articles/"), item["url"])
        self.assertEqual(item["id"], make_id("rss", "research_dragos", item["url"]))
        self.assertEqual((item["tier"], item["sourceKey"], item["tags"], item["sources"]),
                         (4, "research_dragos", ["ot"], [{"name": "Dragos", "url": item["url"]}]))

    def test_the_site_name_comes_from_the_entry_and_is_dropped_only_when_the_title_ends_with_it(self):
        """站名不用猜:取該則的 `<source>`。站名含連字號或很長也去得掉;沒附站名、或標題不是以它結尾,就原樣保留。"""
        g = "https://news.google.com/rss/articles/"
        long_name = "Infosecurity Magazine - Information Security & IT Security News and Resources"
        body = rss(("Volt Typhoon - A Deep Dive into the Campaign - Dragos", g + "a", DAY, "Dragos"),
                   ("Grid operators warned of exploited flaw - E-ISAC", g + "b", DAY, "E-ISAC"),
                   (f"ICS attack hits utilities - {long_name}".replace("&", "&amp;"), g + "c", DAY, long_name.replace("&", "&amp;")),
                   ("Attack on the grid - part 2", g + "d", DAY),
                   ("Ransomware Trends in Energy - Somebody Else", g + "e", DAY, "Dragos"),
                   ("Dragos - Dragos", g + "f", DAY, "Dragos"))
        _, items = collected("research_dragos", body)
        self.assertEqual(sorted(i["title"] for i in items), [
            "Attack on the grid - part 2", "Grid operators warned of exploited flaw", "ICS attack hits utilities",
            "Ransomware Trends in Energy - Somebody Else", "Volt Typhoon - A Deep Dive into the Campaign"])

    def test_the_publisher_named_by_the_entry_is_the_one_shown(self):
        g = "https://news.google.com/rss/articles/"
        body = rss(("Hackers breach a water plant - Some Outlet", g + "a", DAY, "Some Outlet"), ("Ransomware hits a refinery", g + "b", DAY))
        _, items = collected("research_dragos", body)
        self.assertEqual({i["title"]: i["sources"][0]["name"] for i in items},
                         {"Hackers breach a water plant": "Some Outlet", "Ransomware hits a refinery": "Dragos"})

    def test_mirror_items_only_merge_within_a_source_by_title(self):
        """連結不還原的後果(SPEC §4.2):不同文章的 Google 網址不會誤併;同來源同標題(Google 偶爾給同一篇兩個網址)在 7 天內併成一張。"""
        from collector import dedupe
        _, dragos = collected("research_dragos")
        _, nozomi = collected("research_nozomi")
        g = "https://news.google.com/rss/articles/"
        _, twins = collected("ot_darkreading", rss(("Hackers breach a water utility - Dark Reading", g + "x?oc=5", DAY, "Dark Reading"),
                                                    ("Hackers breach a water utility - Dark Reading", g + "y?oc=5", DAY, "Dark Reading")))
        items = [{**i, "priority": "P3", "sourceTags": list(i["tags"])} for i in dragos + nozomi + twins]
        merged = dedupe.dedupe(items, lambda item: item)
        self.assertEqual(len(merged), len(dragos) + len(nozomi) + 1)

    def test_sources_with_an_official_feed_keep_their_titles_and_summaries(self):
        source = news_rss.SOURCES_BY_KEY["ot_industrialcyber"]
        body = rss(("Hackers hit a water plant - Other Outlet", "https://industrialcyber.co/a", DAY, "Other Outlet"))
        _, items = one_round("ot_industrialcyber", {source.urls[0]: body})
        self.assertEqual(items[0]["title"], "Hackers hit a water plant - Other Outlet")
        self.assertNotEqual(items[0]["summary"], "")
        self.assertEqual(items[0]["sources"][0]["name"], "Industrial Cyber", "官方 feed 的出處名稱照來源表,不看 <source>")


class RealFeedTest(unittest.TestCase):
    def test_enisa_keeps_the_reports_and_drops_the_database_and_static_pages(self):
        """真實回應 30 天內 95 則裡 92 則是「EUVD-2026-… - EUVD」之類的站內頁;FAQ、徵才等靜態頁也不收(SPEC §4.2)。"""
        health, items = collected("cert_enisa")
        self.assertEqual(sorted(i["title"] for i in items), ["2026 Report on the State of Cybersecurity in the Union",
                                                             "Joint Advisory on the Use of Frontier AI Models for Code Review"])
        self.assertEqual((health.status, health.raw, items[0]["tier"], items[0]["tags"]), ("ok", 12, 1, []))
        self.assertTrue(any("5 則" in n and "行銷" in n for n in health.notes), health.notes)

    def test_dragos_keeps_fourteen_days(self):
        health, items = collected("research_dragos")
        self.assertEqual((len(items), health.raw, health.notes), (3, 7, []))

    def test_nozomi_keeps_thirty_days(self):
        health, items = collected("research_nozomi")
        self.assertEqual((len(items), health.raw), (4, 4))

    def test_sans_drops_events_courses_and_newsletters(self):
        health, items = collected("research_sansics")
        self.assertEqual(sorted(i["title"] for i in items), [
            "Commonly Targeted ICS/OT Assets and How to Protect Them",
            "From Cyber Risk to Operational Risk: Making Better Security Decisions in OT",
            "Now What? From Design to Daily Operation: Governance, Monitoring and Improvement",
            "The SANS 2026 State of ICS/OT Security Report: Moving From Detection to Resilience"])
        self.assertEqual(health.raw, 16)
        self.assertTrue(any("11 則" in n for n in health.notes), health.notes)

    def test_dark_reading_keeps_the_one_recent_article(self):
        health, items = collected("ot_darkreading")
        self.assertEqual(([i["title"] for i in items], health.raw), (["Industrial Serial Gateways Broadcast That They're Insecure"], 2))


class Team82Test(unittest.TestCase):
    """擁有者 2026-12-01 裁示:第一種查詢(限定 claroty.com/team82)**失敗**才用第二種(關鍵字;回的多半是別家媒體的報導)。回 0 則不算失敗。"""

    def test_an_empty_first_query_is_a_normal_empty_round(self):
        source = news_rss.SOURCES_BY_KEY["research_team82"]
        calls = []
        health, items = one_round("research_team82", {source.urls[0]: real("research_team82"), source.urls[1]: real("research_team82-fallback")}, calls=calls)
        self.assertEqual((health.status, items, calls, health.notes), ("ok", [], [source.urls[0]], []))

    def test_a_failing_first_query_falls_back_to_the_keyword_query_and_says_so(self):
        source = news_rss.SOURCES_BY_KEY["research_team82"]
        for broken in (http_fetch.FetchError("network", "x"), b"<!DOCTYPE html><html><body>Before you continue</body></html>"):
            health, items = one_round("research_team82", {source.urls[0]: broken, source.urls[1]: real("research_team82-fallback")})
            self.assertEqual((health.status, len(items)), ("ok", 5), broken)
            self.assertTrue(any("備援" in n for n in health.notes), health.notes)
        # 備援回的是別家媒體的報導:出處照實寫那家媒體,不掛 Claroty 的名字;標題的站名一樣去掉
        self.assertNotIn("Claroty Team82", {i["sources"][0]["name"] for i in items})
        self.assertIn("Industrial Cyber", {i["sources"][0]["name"] for i in items})
        self.assertFalse([i["title"] for i in items if i["title"].endswith(i["sources"][0]["name"])])

    def test_both_queries_failing_is_an_error(self):
        source = news_rss.SOURCES_BY_KEY["research_team82"]
        health, items = one_round("research_team82", {})
        self.assertEqual((health.status, items), ("error", []))


class FailureTest(unittest.TestCase):
    def test_a_consent_page_or_an_unreachable_mirror_is_an_error(self):                         # AC-S01、AC-S02
        for key in ("cert_enisa", "research_dragos", "research_nozomi", "research_sansics", "ot_darkreading"):
            source = news_rss.SOURCES_BY_KEY[key]
            for body in (b"<!DOCTYPE html><html><body>Before you continue to Google</body></html>", http_fetch.FetchError("network", "x")):
                health, items = one_round(key, {source.urls[0]: body})
                self.assertEqual((health.status, items), ("error", []), (key, body))

    def test_an_empty_mirror_is_a_normal_empty_round(self):
        health, items = collected("research_nozomi", rss())
        self.assertEqual((health.status, items), ("ok", []))


CTX = jd.JudgmentContext(WATCHLIST, Ledger({}))
BOOK = cf.ConfirmationBook(cf.parse_confirmations({"schemaVersion": cf.SCHEMA_VERSION, "confirmations": []}, NOW), CTX)


class JudgmentTest(unittest.TestCase):
    def judged(self, key):
        _, items = collected(key)
        return [judge_chain.judge_item({**i, "sourceTags": list(i["tags"]), "corroboration": 1}, CTX, {key: "ok"}, BOOK) for i in items]

    def test_the_real_samples_are_p3_with_the_reliability_of_their_source(self):
        expect = {"cert_enisa": ("A", "confirmed"), "research_dragos": ("B", "credible"), "research_nozomi": ("B", "credible"),
                  "research_sansics": ("B", "credible"), "ot_darkreading": ("B", "credible")}
        for key, (reliability, confidence) in expect.items():
            results = self.judged(key)
            self.assertTrue(results, key)
            self.assertEqual({(r["priority"], r["admiralty"][0], r["confidence"]) for r in results}, {("P3", reliability, confidence)}, key)


    def test_an_enisa_title_about_industrial_control_systems_is_an_ot_advisory(self):
        """明示的後果(SPEC §6.5 #12:層級 1 的已證實來源命中 OT 關鍵字 → P2):ENISA 的鏡像是全站查詢,指引與報告也走這條規則。"""
        source = news_rss.SOURCES_BY_KEY["cert_enisa"]
        body = rss(("ENISA Threat Landscape for Industrial Control Systems and SCADA - ENISA", "https://news.google.com/rss/articles/a", DAY, "ENISA"))
        _, items = one_round("cert_enisa", {source.urls[0]: body})
        got = judge_chain.judge_item({**items[0], "sourceTags": [], "corroboration": 1}, CTX, {"cert_enisa": "ok"}, BOOK)
        self.assertEqual((got["priority"], got["priorityRule"]), ("P2", "R-OT-ADVISORY"))


if __name__ == "__main__":
    unittest.main()
