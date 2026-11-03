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

from collector import http_fetch, ransomlook, ransomware_live as rlive, source_contract as sc  # noqa: E402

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
    def fetch(url):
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


if __name__ == "__main__":
    unittest.main()
