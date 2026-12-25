"""多網址新聞來源的逾期補查。"""
import unittest
from datetime import timedelta

from test_pipeline import Repo, world
from test_news_rss import NOW, entry, rss, news_rss
from collector import pipeline


class RecoveryTest(unittest.TestCase):
    def test_all_existing_alternates_recover_independently(self):
        repo = Repo()
        self.addCleanup(repo.close)
        feeds = {s.spec.key: s.urls for s in news_rss.SOURCES if len(s.urls) > 1 and s.spec.key != "research_team82"}
        self.assertEqual(set(feeds), {"news_securityweek", "news_databreaches", "news_csn",
                                      "research_mandiant", "ot_securityweek", "cert_nukib"})
        table = world()
        for urls in feeds.values():
            table[urls[-1]] = rss(entry())
        table[feeds["news_csn"][1]] = rss()

        def observe(day):
            result = repo.run(table, now=NOW + timedelta(days=day))
            return {h["key"]: h for h in result.latest["health"]}

        self.assertEqual(observe(-60)["news_csn"]["raw"], 0)
        for day in (0, 1):
            rows = observe(day)
            for key in feeds:
                with self.subTest(key=key, day=day):
                    self.assertEqual((rows[key]["status"], rows[key]["items"]), ("ok", 1))
                    self.assertIn("備援", rows[key]["degraded"])
            self.assertEqual(rows["research_dragos"]["degraded"], "")
        table[feeds["news_csn"][0]] = rss(entry(n=2))
        self.assertEqual(observe(1)["news_csn"]["degraded"], "")
        table[feeds["news_csn"][0]] = rss()
        rows = observe(1)
        self.assertEqual(rows["news_csn"]["raw"], 0)
        self.assertEqual(rows["cert_nukib"]["items"], 1)
        self.assertNotIn("news_csn", repo.read(pipeline.SOURCE_DIAGNOSTICS)["rssFallbacks"])

    def test_twcert_and_vendor_keep_their_own_parsers(self):
        repo = Repo()
        self.addCleanup(repo.close)
        repo.run(now=NOW - timedelta(days=90))
        table = world()
        for src in (pipeline.twcert.SOURCES_BY_KEY["twcert_news"], pipeline.psirt.SOURCES_BY_KEY["psirt_fortinet"]):
            table[src.urls[1]] = rss(entry())
        rows = {h["key"]: h for h in repo.run(table, now=NOW).latest["health"]}
        for key in ("twcert_news", "psirt_fortinet"):
            self.assertIn("備援", rows[key]["degraded"])
            self.assertEqual(rows[key]["raw"], 1)
