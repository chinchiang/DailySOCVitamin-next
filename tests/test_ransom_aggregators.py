"""兩個勒索聚合器同一輪走 `Run`(SPEC §4.1 S-1、S-2、S-10、S-11;票 17 的驗收)。

- 互不影響:任一方失敗,另一方的項目與健康列照常,兩方各有自己的健康列。
- 關鍵來源:兩者的 `error` 進 `criticalErrors`;「狀態正常但逾 1 天沒有保留項目」進 `criticalStale`。
全部用固定資料,不連外網。
"""
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unittest import mock  # noqa: E402

from collector import admiralty, darkweb_cross as dc, http_fetch, judgment as jd  # noqa: E402
from collector import ransomlook, ransomware_live as rlive, source_contract as sc  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

UTC = timezone.utc
DAY0 = datetime(2026, 10, 31, 12, 0, tzinfo=UTC)
RLIVE_URLS = ("https://api.ransomware.live/v2/recentvictims", "https://api.ransomware.live/v2/countryvictims/TW")
RLOOK_URL = "https://www.ransomlook.io/api/recent/200"
FRESH, OLD = "2026-10-30 10:00:00", "2026-09-01 09:00:00"          # 相對 DAY0:窗口內／窗口外(14 天)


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


def live_rows(*dates):
    return json.dumps([{"victim": f"Live {i}", "group": "g", "discovered": d} for i, d in enumerate(dates)]).encode()


def look_rows(*dates):
    return json.dumps([{"post_title": f"Look {i}", "group_name": "g", "discovered": d} for i, d in enumerate(dates)]).encode()


def serve_live(body):
    return serving({RLIVE_URLS[0]: body, RLIVE_URLS[1]: b"[]"})


def serve_look(body):
    return serving({RLOOK_URL: body})


DOWN = serving({})                                                      # 兩個來源的所有網址都連不上


def one_round(now, live_fetch, look_fetch, state=None):
    """同一輪依序收集兩個來源,回傳 `(run, summary)`;給 `state` 時一併更新新鮮度。"""
    run = sc.Run()
    live = run.collect(rlive.SPEC, lambda ctx: rlive.collect(ctx, live_fetch, now))
    look = run.collect(ransomlook.SPEC, lambda ctx: ransomlook.collect(ctx, look_fetch, now))
    stale = sc.update_stale(state, list(run.health.values()), now) if state is not None else []
    return run, live, look, sc.summarize(run, stale)


class IndependenceTest(unittest.TestCase):
    def test_each_source_has_its_own_health_row_when_both_work(self):
        run, live, look, summary = one_round(DAY0, serve_live(live_rows(FRESH)), serve_look(look_rows(FRESH)))
        self.assertEqual(list(run.health), ["ransomware_live", "ransomlook"])
        self.assertEqual([(h.status, h.items) for h in run.health.values()], [("ok", 1), ("ok", 1)])
        self.assertEqual((len(live), len(look)), (1, 1))
        self.assertEqual((summary["criticalErrors"], summary["criticalStale"], summary["sourcesOk"]), ([], [], 2))

    def test_ransomware_live_failing_leaves_ransomlook_untouched(self):
        run, live, look, summary = one_round(DAY0, DOWN, serve_look(look_rows(FRESH, FRESH)))
        self.assertEqual((live, len(look)), ([], 2))
        self.assertEqual((run.health["ransomware_live"].status, run.health["ransomlook"].status), ("error", "ok"))
        self.assertEqual(run.health["ransomlook"].items, 2)
        self.assertEqual(summary["criticalErrors"], ["ransomware_live"])

    def test_ransomlook_failing_leaves_ransomware_live_untouched(self):
        run, live, look, summary = one_round(DAY0, serve_live(live_rows(FRESH, FRESH, FRESH)), DOWN)
        self.assertEqual((len(live), look), (3, []))
        self.assertEqual((run.health["ransomware_live"].status, run.health["ransomlook"].status), ("ok", "error"))
        self.assertEqual(run.health["ransomware_live"].items, 3)
        self.assertEqual(summary["criticalErrors"], ["ransomlook"])

    def test_both_failing_are_both_critical_errors_and_the_round_still_completes(self):
        run, live, look, summary = one_round(DAY0, DOWN, DOWN)
        self.assertEqual((live, look), ([], []))
        self.assertEqual(summary["criticalErrors"], ["ransomlook", "ransomware_live"])
        self.assertEqual((summary["sourcesOk"], summary["sourcesTotal"]), (0, 2))


class CriticalStaleTest(unittest.TestCase):
    """兩者的過期門檻都是 1 天(S-10):距離上次保留項目「超過」1 天才算逾期;只有狀態 `ok` 才可能逾期。"""

    def primed_state(self):
        state = {}
        one_round(DAY0, serve_live(live_rows(FRESH)), serve_look(look_rows(FRESH)), state)      # 第 0 天:兩者都有保留項目
        return state

    def stale_round(self, state, now, live_fetch=None, look_fetch=None):
        """窗口外的舊貼文:來源正常、收到資料,但保留 0 筆(feed 凍結的樣子)。"""
        return one_round(now, live_fetch or serve_live(live_rows(OLD)), look_fetch or serve_look(look_rows(OLD)), state)

    def test_one_day_without_kept_items_is_not_yet_stale(self):
        state = self.primed_state()
        for now in (DAY0 + timedelta(days=1), DAY0 + timedelta(days=2) - timedelta(seconds=1)):
            with self.subTest(now=now):
                run, _, _, summary = self.stale_round(state, now)
                self.assertEqual([h.items for h in run.health.values()], [0, 0])
                self.assertEqual(summary["criticalStale"], [])

    def test_more_than_one_day_without_kept_items_makes_both_critical_stale(self):
        state = self.primed_state()
        run, _, _, summary = self.stale_round(state, DAY0 + timedelta(days=2))
        self.assertEqual(summary["criticalStale"], ["ransomlook", "ransomware_live"])
        self.assertEqual([(h.status, h.stale_days) for h in run.health.values()], [("ok", 2), ("ok", 2)])
        self.assertEqual(summary["criticalErrors"], [])                       # 逾期不是錯誤,兩者分開彙總

    def test_only_the_source_that_has_gone_quiet_is_stale(self):
        state = self.primed_state()
        _, _, _, summary = self.stale_round(state, DAY0 + timedelta(days=3), live_fetch=serve_live(live_rows("2026-11-03 08:00:00")))
        self.assertEqual(summary["criticalStale"], ["ransomlook"])

    def test_a_source_in_error_is_a_critical_error_not_a_critical_stale(self):
        state = self.primed_state()
        _, _, _, summary = self.stale_round(state, DAY0 + timedelta(days=5), look_fetch=DOWN)
        self.assertEqual(summary["criticalErrors"], ["ransomlook"])
        self.assertEqual(summary["criticalStale"], ["ransomware_live"])

    def test_keeping_an_item_resets_the_clock(self):
        state = self.primed_state()
        self.stale_round(state, DAY0 + timedelta(days=1), live_fetch=serve_live(live_rows(OLD)), look_fetch=serve_look(look_rows(OLD)))
        _, _, _, fresh = one_round(DAY0 + timedelta(days=2), serve_live(live_rows("2026-11-02 10:00:00")),
                                   serve_look(look_rows("2026-11-02 10:00:00")), state)
        self.assertEqual(fresh["criticalStale"], [])
        _, _, _, later = self.stale_round(state, DAY0 + timedelta(days=3))        # 距上次保留 1 天:還不算逾期
        self.assertEqual(later["criticalStale"], [])


class CoverageTest(unittest.TestCase):
    """本輪清單涵蓋期(§7.3,AC-S13 的輸入):清單最舊一筆的時間,含窗口外者;失敗時沒有涵蓋期。"""

    def test_ransomware_live_coverage_is_the_oldest_row_of_the_recent_list_only(self):
        fetch = serving({RLIVE_URLS[0]: live_rows(FRESH, "2026-10-20 08:00:00", OLD.replace("09-01", "09-02")),
                         RLIVE_URLS[1]: live_rows("2025-01-01 00:00:00")})     # 國別端點回臺灣全期,不算涵蓋期
        run, _, _, _ = one_round(DAY0, fetch, DOWN)
        self.assertEqual(run.coverage["ransomware_live"], datetime(2026, 9, 2, 9, 0, tzinfo=UTC))

    def test_ransomlook_coverage_reads_the_listing_in_luxembourg_time(self):
        run, _, _, _ = one_round(DAY0, DOWN, serve_look(look_rows(FRESH, "2026-10-20 10:00:00")))
        self.assertEqual(run.coverage["ransomlook"], datetime(2026, 10, 20, 8, 0, tzinfo=UTC))

    def test_failed_sources_have_no_coverage(self):
        run, _, _, _ = one_round(DAY0, DOWN, DOWN)
        self.assertEqual(run.coverage, {})

    def test_source_failing_after_setting_coverage_leaves_no_coverage(self):
        def flaky(ctx):
            ctx.coverage = DAY0 - timedelta(days=5)
            raise RuntimeError("清單之後的處理失敗")
        run = sc.Run()
        run.collect(ransomlook.SPEC, flaky)
        self.assertEqual((run.health["ransomlook"].status, run.coverage), ("error", {}))

    def test_rows_without_a_parseable_date_do_not_count_toward_coverage(self):
        body = json.dumps([{"post_title": "A", "group_name": "g", "discovered": FRESH},
                           {"post_title": "B", "group_name": "g", "discovered": "garbage"}]).encode()
        run, _, _, _ = one_round(DAY0, DOWN, serve_look(body))
        self.assertEqual(run.coverage["ransomlook"], datetime(2026, 10, 30, 9, 0, tzinfo=UTC))   # 10/25 起冬令 UTC+1


def same_claim(victim, group, date=FRESH):
    return (json.dumps([{"victim": victim, "group": group, "discovered": date}]).encode(),
            json.dumps([{"post_title": victim.lower(), "group_name": group.lower(), "discovered": date}]).encode())


class CrossRoundTest(unittest.TestCase):
    """一輪收集之後的雙聚合器交叉(§7.3):`cross_round(run, live, look, prior)`。"""

    def crossed(self, live_fetch, look_fetch, prior=None):
        run, live, look, _ = one_round(DAY0, live_fetch, look_fetch)
        items = dc.cross_round(run, live, look, prior or {})
        return run, items, sc.summarize(run, [])

    def test_same_claim_from_both_is_rated_credibility_three_not_one(self):    # INV-05
        live_body, look_body = same_claim("Acme Widgets", "Storm")
        _, items, _ = self.crossed(serve_live(live_body), serve_look(look_body))
        self.assertEqual([c["corroboration"] for c in items], [2])
        rated = admiralty.rate(items[0], jd.JudgmentContext(Watchlist.load(), Ledger({})))
        self.assertEqual(rated["admiralty"][1], "3")

    def test_claim_survives_when_the_other_aggregator_fails(self):            # AC-S12
        live_body, look_body = same_claim("Acme Widgets", "Storm")
        for live_fetch, look_fetch, key in ((DOWN, serve_look(look_body), "ransomlook"),
                                            (serve_live(live_body), DOWN, "ransomware_live")):
            with self.subTest(survivor=key):
                _, items, _ = self.crossed(live_fetch, look_fetch)
                self.assertEqual([(c["sourceKey"], c["corroboration"]) for c in items], [(key, 1)])

    def test_cross_failing_as_a_whole_keeps_ransomware_live_alone_and_warns(self):
        live_body, look_body = same_claim("Acme Widgets", "Storm")
        with mock.patch.object(dc, "cross", side_effect=RuntimeError("boom")):
            run, items, summary = self.crossed(serve_live(live_body), serve_look(look_body))
        self.assertEqual([(c["sourceKey"], c["corroboration"]) for c in items], [("ransomware_live", 1)])
        self.assertTrue(any("交叉比對失敗" in n for n in run.health["ransomlook"].notes))
        self.assertTrue(any(w.startswith("ransomlook:") and "交叉比對失敗" in w for w in summary["warnings"]))

    def test_bad_row_notes_land_on_the_ransomlook_health_row(self):
        _, look_body = same_claim("Acme Widgets", "Storm")
        run, live, look, _ = one_round(DAY0, DOWN, serve_look(look_body))
        items = dc.cross_round(run, live, look + [{"sourceKey": "ransomlook"}], {})
        self.assertEqual(len(items), 1)
        self.assertTrue(any("1 筆" in n for n in run.health["ransomlook"].notes))


if __name__ == "__main__":
    unittest.main()
