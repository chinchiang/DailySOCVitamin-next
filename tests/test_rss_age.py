"""M4-37 時窗、重複與來源進度。"""
import unittest
from datetime import timedelta

from test_news_rss import collected, rss, entry, primary, NOW
from test_pipeline import Repo, world
from test_rss_batch2 import one_round, rss as mirror, news_rss


class AgeTest(unittest.TestCase):
    def test_duplicate_links_cannot_displace_unique_reports(self):
        key = "news_bleeping"
        body = rss(*([entry()] * 30), entry(n=1, title="Foxconn malware attack in Taiwan"))
        health, items = collected(key, {primary(key): body})
        self.assertEqual((health.raw, health.items, health.truncated), (31, 2, None))
        self.assertEqual(len({i["id"] for i in items}), 2)

    def test_future_is_not_an_undated_new_report(self):
        key = "news_bleeping"
        body = rss(entry(age=timedelta(days=-30)), entry(n=1, date=None))
        health, items = collected(key, {primary(key): body})
        self.assertEqual((health.raw, health.items), (2, 1))
        self.assertTrue(items[0]["dateInferred"])

    def test_undated_replay_expires_even_after_gap(self):
        repo = Repo()
        self.addCleanup(repo.close)
        key = "news_bleeping"
        table = world(**{primary(key): rss(entry(date=None))})
        def observe(day, feeds):
            result = repo.run(feeds, now=NOW + timedelta(days=day))
            return next(h for h in result.latest["health"] if h["key"] == key)
        self.assertEqual(observe(0, table)["items"], 1)
        observe(1, world())
        self.assertEqual(observe(10, table)["items"], 0)

    def test_mirror_link_rotation_does_not_refresh_progress(self):
        key = "research_team82"
        url = news_rss.SOURCES_BY_KEY[key].urls[0]
        def digest(path, publisher):
            return one_round(key, {url: mirror(("Team82 threat research", "https://news.google.com/" + path,
                                               "2026-11-30", publisher))})[0].digest
        self.assertEqual(digest("a", "Press"), digest("b", "Press"))
        self.assertNotEqual(digest("a", "Press"), digest("a", "Other"))

    def test_mirror_digest_upgrade_does_not_reset_an_existing_alarm(self):
        from collector import source_contract as sc
        key = "research_team82"
        url = news_rss.SOURCES_BY_KEY[key].urls[0]
        health, items = one_round(key, {url: mirror(("Team82 threat research", "https://news.google.com/a",
                                                    "2026-11-30", "Press"))})
        start = NOW - timedelta(days=16)
        state = {"lastKept": {key: start.isoformat()}, "sourceDigests": {key: sc.progress_digest(items)}}
        sc.update_stale(state, [health], NOW)
        self.assertEqual(health.stale_days, 16)
        self.assertEqual(state["sourceDigests"][key], health.digest)
        self.assertEqual(state["lastKept"][key], start.isoformat())
