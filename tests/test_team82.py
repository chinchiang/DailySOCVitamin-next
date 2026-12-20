"""#293 以暫存庫跨輪驗證 Team82 備援與來源健康。"""
import unittest
from datetime import timedelta

from test_pipeline import Repo, world
from test_rss_batch2 import NOW, news_rss, real, rss
from collector import data_quality, pipeline

KEY = "research_team82"
PRIMARY, BACKUP = news_rss.SOURCES_BY_KEY[KEY].urls
EMPTY = real(KEY)
COVERAGE = real(KEY + "-fallback")


class Team82Recovery(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        self.observe(-15)

    def observe(self, day, backup=COVERAGE, primary=EMPTY):
        result = self.repo.run(world(**{PRIMARY: primary, BACKUP: backup}), now=NOW + timedelta(days=day))
        issues = data_quality.problems(result.latest, result.run_status)
        self.alert = any(w.startswith("source-stale: " + KEY) for w in issues)
        for row in result.latest["health"]:
            if row["key"] in ("research_sansics", "ot_darkreading"):
                self.assertEqual((row["status"], row["raw"], row["degraded"]), ("ok", 0, ""))
        self.cards = [i for i in result.latest["items"] if i["sourceKey"] == KEY]
        return next(h for h in result.latest["health"] if h["key"] == KEY)

    def test_threshold_restart_and_return_to_primary(self):
        self.assertEqual(self.observe(-1)["raw"], 0)
        row = self.observe(0)
        self.assertEqual((row["status"], row["raw"], row["items"]), ("ok", 5, 5))
        self.assertIn("備援", row["degraded"])
        self.assertFalse(self.alert)
        self.assertIn("Industrial Cyber", {i["sources"][0]["name"] for i in self.cards})
        self.assertTrue(self.repo.read(pipeline.SOURCE_DIAGNOSTICS)["team82Fallback"])
        self.assertNotIn("team82Fallback", self.repo.read(pipeline.LATEST))
        again = self.observe(1)
        self.assertEqual((again["raw"], again["lastData"]), (5, row["lastData"]))
        restored = self.observe(2, primary=rss(("Team82 threat research", "https://claroty.com/team82/x",
                                                "2026-12-02", "Claroty")))
        self.assertEqual((restored["items"], restored["degraded"]), (1, ""))
        self.assertEqual(self.observe(3)["raw"], 0)

    def test_no_false_recovery(self):
        for body, status in [(EMPTY, "ok"), (b"<html>blocked</html>", "error"),
                             (rss(("Team82 webinar", "https://example.org/x", "2026-12-01", "Press"),
                                  ("Old threat report", "https://example.org/y", "2026-09-01", "Press")), "ok")]:
            with self.subTest(status=status, size=len(body)):
                row = self.observe(0, body)
                self.assertEqual((row["status"], row["items"], row["lastData"]), (status, 0, None))
                self.assertTrue(self.alert)
                self.assertIn("備援", row["degraded"])

    def test_missing_publisher_never_claims_claroty(self):
        row = self.observe(0, rss(("Team82 threat analysis", "https://example.org/x", "2026-12-01")))
        self.assertEqual(row["items"], 1)
        self.assertEqual(self.cards[0]["sources"][0]["name"], "Google News")

    def test_failed_primary_still_rejects_empty_backup(self):
        self.assertEqual(self.observe(0, EMPTY, b"<html>blocked</html>")["status"], "error")
        self.assertTrue(self.alert)

    def test_overdue_primary_error_then_empty_keeps_coverage(self):
        row = self.observe(0, primary=b"<html>blocked</html>")
        self.assertEqual(row["items"], 5)
        self.assertEqual(self.observe(1)["items"], 5)

    def test_unchanged_coverage_still_goes_stale(self):
        body = rss(("Team82 threat research", "https://example.org/report", "2026-12-01", "Press"))
        first = self.observe(0, body)
        later = self.observe(15, body)
        self.assertEqual((later["items"], later["staleDays"], later["lastData"]), (1, 15, first["lastData"]))
        self.assertTrue(self.alert)
