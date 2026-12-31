"""M4-33 來源進度、資料品質告警與跨輪恢復。"""
import json
import sys
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from collector import cisa_kev, data_quality, pipeline, source_contract as sc
import test_epss as epss
import test_news_rss as news
import test_nvd as nvd
from test_pipeline import NOW, Repo, kev_catalog, world
from test_source_contract import spec


class ProgressTest(unittest.TestCase):
    def setUp(self):
        self.state = {}

    def observe(self, days, items, key="news_x", raw=10):
        run = sc.Run()

        def collect(ctx):
            ctx.raw = raw
            return items

        run.collect(spec(key, category="filtered_news"), collect)
        run.record_health("other", 1, "其他", "Other", "ok", items=1)
        run.record_health("extra", 1, "其他", "Other", "ok", items=1)
        run.record_health("another", 1, "其他", "Other", "ok", items=1)
        stale = sc.update_stale(self.state, run.health.values(), NOW + timedelta(days=days))
        status = pipeline.build_run_status(run, stale, "stamp")
        decision, detail = data_quality.decide('{"generatedAt":"stamp"}', json.dumps(status))
        if decision == "failing":
            self.assertIn(key, detail)
        return run.health[key], status, decision

    def test_repeated_data_does_not_refresh_on_reordering_or_inferred_dates(self):
        rows = [{"id": "a", "dateInferred": True, "date": "one"}, {"id": "b"}]
        self.observe(0, rows)
        rows[0]["date"] = "two"
        self.assertEqual(self.observe(5, rows[::-1])[2], "healthy")
        h, status, decision = self.observe(6, rows[::-1])
        self.assertEqual((h.stale_days, h.last_data), (6, NOW.isoformat()))
        self.assertEqual((status["sourcesOk"], status["criticalStale"], decision), (3, [], "failing"))
        self.assertIn("內容未變", str(status["warnings"]))
        self.assertEqual(self.observe(7, [{"id": "c"}])[2], "healthy")

    def test_quiet_and_filtered_feeds_warn_after_threshold_and_recover(self):
        for raw in (0, 30):
            self.state = {}
            self.assertEqual(self.observe(0, [], raw=raw)[2], "healthy")
            self.assertEqual(self.observe(5, [], raw=raw)[2], "healthy")
            h, status, decision = self.observe(6, [], raw=raw)
            self.assertEqual((h.stale_days, decision), (6, "failing"))
            self.assertIn(f"原始 {raw}", str(status["warnings"]))
            self.assertEqual(self.observe(7, [{"id": "new"}])[2], "healthy")

    def test_no_epss_query_does_not_mean_a_failed_feed(self):
        self.observe(0, [], "epss", 0)
        self.assertEqual(self.observe(9, [], "epss", 0)[2], "healthy")
        self.assertEqual(self.observe(9, [], "epss", 1)[2], "healthy")
        self.assertEqual(self.observe(11, [], "epss", 1)[2], "failing")

    def test_stalled_kev_survives_restart_and_recovers_on_new_cve(self):
        repo = Repo()
        self.addCleanup(repo.close)
        repo.run(now=NOW)
        result = repo.run(now=NOW + timedelta(days=2))
        self.assertIn("cisa_kev", result.run_status["criticalStale"])
        digest = repo.read(pipeline.SOURCE_DIAGNOSTICS)["sourceDigests"]["cisa_kev"]
        self.assertRegex(digest, r"^[a-f0-9]{64}$")
        self.assertFalse(any(digest in p.read_text() for p in (repo.root / "docs").rglob("*.json")))
        result = repo.run(world(**{cisa_kev.KEV_URL: kev_catalog("CVE-2026-0002")}), now=NOW + timedelta(days=3))
        self.assertNotIn("cisa_kev", result.run_status["criticalStale"])

    def test_an_unusable_feed_tries_backup_and_fails_if_neither_has_valid_rows(self):
        urls = news.news_rss.SOURCES_BY_KEY["news_securityweek"].urls
        bad = news.rss(news.entry(title=""), news.entry(link=None))
        health, rows = news.collected("news_securityweek", {urls[0]: bad, urls[1]: news.rss(news.entry())})
        self.assertEqual((health.status, len(rows)), ("ok", 1))
        health, rows = news.collected("news_securityweek", dict.fromkeys(urls, bad))
        self.assertEqual((health.status, rows), ("error", []))

    def test_epss_requires_a_matching_response_and_uses_actual_score_dates(self):
        def fetch(cve, date):
            return epss.one_round([epss.item("CVE-2026-0001")], epss.fixed(epss.reply(epss.row(cve, date=date))))[0]
        self.assertEqual(fetch("CVE-2026-0002", "2026-11-10").status, "error")
        a = fetch("CVE-2026-0001", "2026-11-10")
        b = fetch("CVE-2026-0001", "2026-11-11")
        self.assertNotEqual(a.digest, b.digest)

    def test_nvd_summary_same_count_different_cves_and_daily_rollover(self):
        def collect(number, day):
            return nvd.one_round({0: nvd.page([nvd.cve(number, text="ordinary component")])},
                                 now=nvd.NOW + timedelta(days=day))
        a, first = collect(1, 0)
        b, second = collect(1, 1)
        self.assertEqual(len(first), 1)
        self.assertNotEqual(first[0]["id"], second[0]["id"])
        self.assertEqual(a.digest, b.digest)
        self.assertNotEqual(a.digest, collect(2, 1)[0].digest)

    def test_bad_response_is_alerted_even_when_many_other_sources_succeed(self):
        run = sc.Run()
        for n in range(5):
            run.record_health(f"ok{n}", 1, "正常", "OK", "ok", items=1)
        run.record_health("broken", 6, "錯誤", "Bad", "error", http=200, error="private-body")
        s = pipeline.build_run_status(run, [], "stamp")
        self.assertNotIn("private-body", str(s))
        decision, detail = data_quality.decide('{"generatedAt":"stamp"}', json.dumps(s))
        self.assertEqual(decision, "failing")
        self.assertIn("broken", detail)

    def test_failed_epss_batch_does_not_drop_old_scores_or_accept_another_batch(self):
        rows = [epss.item(f"CVE-2026-{n:04d}") for n in range(1, 102)]
        wrong = epss.fixed(epss.reply(epss.row("CVE-2026-0101")))
        h, got = epss.one_round(rows, wrong, previous=epss.CarryOverTest.PREVIOUS)
        self.assertEqual((h.status, len(got)), ("ok", 1))
        self.assertEqual(rows[0].get("epss"), 0.61)
        self.assertTrue(any("1/2 批" in s for s in h.notes))

    def test_identical_data_after_an_error_and_empty_round_is_still_old(self):
        self.observe(0, [{"id": "first"}])
        self.observe(1, [])
        run = sc.Run()
        run.collect(spec("news_x"), lambda ctx: 123)
        sc.update_stale(self.state, run.health.values(), NOW + timedelta(days=4))
        self.assertEqual(self.observe(6, [{"id": "first"}])[2], "failing")

    def test_mirror_first_seen_is_the_start_even_if_raw_is_zero(self):
        start = NOW
        for days in [0, 14, 15]:
            run = sc.Run()
            run.collect(news.news_rss.SOURCES_BY_KEY["research_team82"].spec, lambda ctx: [])
            stale = sc.update_stale(self.state, run.health.values(), start + timedelta(days=days))
            self.assertEqual(bool(stale), days > 14)

    def test_overdue_noncritical_source_error_is_not_a_recovery(self):
        self.observe(0, [])
        self.assertEqual(self.observe(6, [])[2], "failing")
        run = sc.Run()
        run.collect(spec("news_x", category="filtered_news"), lambda ctx: "invalid")
        for n in range(5):
            run.record_health(str(n), 1, "正常", "OK", "ok", items=1)
        stale = sc.update_stale(self.state, run.health.values(), NOW + timedelta(days=7))
        self.assertEqual(stale, [])
        s = pipeline.build_run_status(run, stale, "stamp")
        decision, detail = data_quality.decide('{"generatedAt":"stamp"}', json.dumps(s))
        self.assertEqual(decision, "failing")
        self.assertIn("news_x", detail)
        self.assertEqual(self.observe(8, [{"id": "new"}])[2], "healthy")

    def test_unconfigured_time_does_not_start_an_observation_window(self):
        run = sc.Run()
        run.record_health("news_x", 6, "新聞", "News", "unconfigured")
        sc.update_stale(self.state, run.health.values(), NOW)
        self.assertEqual(self.observe(30, [])[2], "healthy")

    def test_private_digest_does_not_move_with_daily_summary_ids(self):
        rows = [{"id": "summary-1", "tags": ["summary"], "title": "same", "date": "day1"}]
        self.observe(0, rows)
        rows[0].update(id="summary-2", date="day2")
        self.assertEqual(self.observe(6, rows)[2], "failing")
        rows[0]["title"] = "changed"
        self.assertEqual(self.observe(7, rows)[2], "healthy")

    def test_future_baseline_is_repaired(self):
        self.state = {"firstSeen": {"news_x": (NOW + timedelta(days=900)).isoformat()},
                      "lastKept": {"news_x": (NOW + timedelta(days=900)).isoformat()}}
        self.assertEqual(self.observe(0, [])[2], "healthy")
        self.assertEqual(self.observe(6, [])[2], "failing")


class QuietNewsWarningTest(unittest.TestCase):
    """M4 第 40 張:原始 feed 在變的新聞來源,過濾後沒有新內容不算逾期;兩種真正的逾期各有文字,都仍是品質告警。"""

    def setUp(self):
        self.state = {}

    def observe(self, days, raw_keys, items=()):
        run = sc.Run()

        def collect(ctx):
            ctx.raw, ctx.raw_progress = len(raw_keys), raw_keys
            return list(items)

        run.collect(spec("news_x", category="filtered_news"), collect)
        run.record_health("other", 1, "其他", "Other", "ok", items=1)
        stale = sc.update_stale(self.state, run.health.values(), NOW + timedelta(days=days))
        status = pipeline.build_run_status(run, stale, "stamp")
        decision, detail = data_quality.decide('{"generatedAt":"stamp"}', json.dumps(status))
        return run.health["news_x"], status, decision, detail

    def test_live_feed_with_nothing_kept_is_healthy_counted_and_visible(self):
        self.observe(0, ["a0"])
        h, status, decision, _ = self.observe(5, ["a5"])
        self.assertEqual((decision, status["sourcesOk"], h.to_dict()["degraded"]), ("healthy", 2, ""))
        h, status, decision, _ = self.observe(9, ["a9"])
        self.assertEqual((decision, status["sourcesOk"], h.to_dict()["staleDays"]), ("healthy", 2, None))
        self.assertNotIn("source-stale", str(status["warnings"]))
        self.assertEqual(h.to_dict()["degraded"], "已 9 天沒有新的保留內容(原始內容仍在更新)")
        self.assertIn("news_x: 已 9 天沒有新的保留內容(原始內容仍在更新)", status["warnings"])

    def test_frozen_feed_warns_that_the_raw_content_stopped_changing(self):
        self.observe(0, ["a", "b"])
        h, status, decision, detail = self.observe(6, ["a", "b"])
        self.assertEqual((decision, status["sourcesOk"], h.to_dict()["staleDays"]), ("failing", 1, 6))
        self.assertIn("source-stale: news_x 原始內容已 6 天沒有變化(原始 2 筆)", status["warnings"])
        self.assertIn("news_x", detail)
        self.assertEqual(h.to_dict()["degraded"], "")

    def test_live_feed_with_nothing_new_kept_past_the_quiet_threshold_warns(self):
        self.observe(0, ["a0"], [{"id": "k"}])
        self.assertEqual(self.observe(30, ["a30"])[2], "healthy")
        h, status, decision, detail = self.observe(31, ["a31", "b31"])
        self.assertEqual((decision, status["sourcesOk"], h.to_dict()["staleDays"]), ("failing", 1, 31))
        self.assertIn("source-stale: news_x 已 31 天沒有新的保留內容(原始 2 筆,保留 0 筆)", status["warnings"])
        self.assertIn("news_x", detail)
        h, status, decision, _ = self.observe(32, ["a32"], [{"id": "k"}])     # 重播同一則:原因寫保留內容未變
        self.assertIn("source-stale: news_x 已 32 天沒有新的保留內容(原始 1 筆,保留 1 筆)", status["warnings"])
        self.assertEqual(self.observe(33, ["a33"], [{"id": "new"}])[2], "healthy")
