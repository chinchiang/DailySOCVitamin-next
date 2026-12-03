"""來源 `ransomlook`(SPEC §4.2、§4.1 S-9、AC-Z04):無時區的時間戳以盧森堡時間解讀。"""
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import claims, http_fetch, ransomlook, source_contract as sc  # noqa: E402

UTC = timezone.utc
NOW = datetime(2030, 1, 1, tzinfo=UTC)


def u(*args):
    return datetime(*args, tzinfo=UTC)


class ParseDiscoveredTest(unittest.TestCase):
    # 預期值依歐盟夏令時間規則手算(2026:3 月 29 日與 10 月 25 日,01:00 UTC 切換;冬令 UTC+1、夏令 UTC+2)
    NAIVE_CASES = (
        ("冬季一般日 UTC+1", "2026-01-15 12:00:00", u(2026, 1, 15, 11)),
        ("夏季一般日 UTC+2", "2026-07-15 12:00:00", u(2026, 7, 15, 10)),
        ("春季切換前一秒仍是冬令", "2026-03-29 01:59:59", u(2026, 3, 29, 0, 59, 59)),
        ("春季 02:00 不存在,視為夏令", "2026-03-29 02:00:00", u(2026, 3, 29, 0, 0)),
        ("春季 02:30 不存在,視為夏令", "2026-03-29 02:30:00", u(2026, 3, 29, 0, 30)),
        ("春季 03:00 是夏令", "2026-03-29 03:00:00", u(2026, 3, 29, 1, 0)),
        ("秋季切換前一秒是夏令", "2026-10-25 01:59:59", u(2026, 10, 24, 23, 59, 59)),
        ("秋季 02:30 重複的那一小時,固定取第一次(夏令)", "2026-10-25 02:30:00", u(2026, 10, 25, 0, 30)),
        ("秋季 03:00 是冬令", "2026-10-25 03:00:00", u(2026, 10, 25, 2, 0)),
    )

    def test_naive_timestamps_are_luxembourg_time(self):
        for label, text, want in self.NAIVE_CASES:
            with self.subTest(label):
                self.assertEqual(ransomlook.parse_discovered(text, now=NOW), want)

    def test_timestamps_that_carry_a_zone_are_not_reinterpreted(self):
        self.assertEqual(ransomlook.parse_discovered("2026-07-15T12:00:00Z", now=NOW), u(2026, 7, 15, 12))
        self.assertEqual(ransomlook.parse_discovered("2026-07-15T12:00:00+02:00", now=NOW), u(2026, 7, 15, 10))

    def test_empty_unparseable_and_future_values_give_none(self):
        for value in (None, "", "   ", "not a date", 3.5e20):
            with self.subTest(value):
                self.assertIsNone(ransomlook.parse_discovered(value, now=NOW))
        self.assertIsNone(ransomlook.parse_discovered("2031-01-01 00:00:00", now=NOW))

    def test_future_is_judged_against_the_injected_now_not_the_wall_clock(self):
        earlier = datetime(2020, 1, 1, tzinfo=UTC)
        self.assertIsNone(ransomlook.parse_discovered("2025-01-01 00:00:00", now=earlier))
        self.assertEqual(ransomlook.parse_discovered("2025-01-01 00:00:00", now=NOW), u(2024, 12, 31, 23))     # 盧森堡冬令 UTC+1


# ── collect:假 fetch 走 Run.collect ──────────────────────────────────────

RUN_NOW = datetime(2026, 10, 31, 12, 0, tzinfo=UTC)       # 盧森堡已回標準時間(UTC+1)
RECENT = "https://www.ransomlook.io/recent"


def post(title="Acme Corp", group="Storm", discovered="2026-10-30 10:00:00", description="leaked data", **extra):
    rec = {"post_title": title, "group_name": group, "discovered": discovered, "description": description}
    rec.update(extra)
    return rec


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status = body, status


def listing(*rows):
    return json.dumps(list(rows)).encode()


def fetcher(body):
    calls = []

    def fetch(url, **kw):
        calls.append(url)
        if isinstance(body, Exception):
            raise body
        return Resp(body)
    fetch.calls = calls
    return fetch


def run_collect(fetch, now=RUN_NOW):
    run = sc.Run()
    items = run.collect(ransomlook.SPEC, lambda ctx: ransomlook.collect(ctx, fetch, now))
    return run, items


class CollectTest(unittest.TestCase):
    def test_a_post_becomes_a_darkweb_claim_item_and_the_health_row_is_recorded(self):
        fetch = fetcher(listing(post("Acme Corp", "Storm", "2026-10-30 10:00:00", "leaked data")))
        run, items = run_collect(fetch)
        self.assertEqual(fetch.calls, ["https://www.ransomlook.io/api/recent/200"])
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item["sourceKey"], "ransomlook")
        self.assertEqual(item["tier"], 5)
        self.assertEqual(item["tags"], ["darkweb", "ransom", "leak"])
        self.assertEqual(item["url"], RECENT)                                        # 不提供逐筆網址,一律 /recent
        self.assertEqual(item["sources"], [{"name": "RansomLook", "url": RECENT}])
        self.assertEqual(item["victimName"], "Acme Corp")                            # 收集時不遮蔽(§10.3)
        self.assertEqual(item["group"], "storm")                                     # §5.2:正規化集團名
        self.assertEqual(item["date"], "2026-10-30T09:00:00+00:00")                  # 盧森堡 10:00(UTC+1)→ 09:00 UTC
        self.assertIs(item["dateInferred"], False)
        self.assertEqual(item["summary"], "leaked data")
        self.assertEqual(item["title"], "Acme Corp — 遭 Storm 勒索集團公布於 leak site")   # 標題用原始集團名,不是正規化後的
        self.assertEqual(item["id"], claims.claim_id("Storm", "Acme Corp"))          # 與 Ransomware.live 共用宣稱 id
        health = run.health["ransomlook"].to_dict()
        self.assertEqual((health["status"], health["items"], health["raw"], health["http"]), ("ok", 1, 1, 200))
        self.assertEqual((health["key"], health["tier"]), ("ransomlook", 5))

    def test_summary_is_cut_at_exactly_300_characters(self):
        rows = listing(post("A", discovered="2026-10-30 10:00:00", description="x" * 300),
                       post("B", discovered="2026-10-30 09:00:00", description="y" * 301))
        _, items = run_collect(fetcher(rows))
        self.assertEqual([len(i["summary"]) for i in items], [300, 300])
        self.assertEqual(items[1]["summary"], "y" * 300)

    def test_surrounding_whitespace_of_names_is_stripped(self):
        _, items = run_collect(fetcher(listing(post("  Padded Co \t", "  Storm  "))))
        self.assertEqual(items[0]["victimName"], "Padded Co")
        self.assertEqual(items[0]["title"], "Padded Co — 遭 Storm 勒索集團公布於 leak site")

    def test_posts_dated_in_the_future_are_dropped_but_counted_as_received(self):
        """相對於注入的 `now`(2026-10-31 12:00 UTC):盧森堡 16:00 = 15:00 UTC,超出容忍的 1 小時。"""
        rows = listing(post("Fresh", discovered="2026-10-30 10:00:00"), post("Future", discovered="2026-10-31 16:00:00"))
        run, items = run_collect(fetcher(rows))
        self.assertEqual([i["victimName"] for i in items], ["Fresh"])
        self.assertEqual(run.health["ransomlook"].raw, 2)

    def test_window_is_fourteen_days_inclusive_and_dst_aware(self):
        """視窗起點 = 2026-10-17 12:00 UTC。該日盧森堡仍是夏令(UTC+2),所以當地 14:00:00 恰好在起點上(保留),
        13:59:59 在起點前 1 秒(捨棄)。原始筆數是過濾前的總數(S-5)。"""
        fetch = fetcher(listing(post("Edge In", discovered="2026-10-17 14:00:00"),
                                post("Edge Out", discovered="2026-10-17 13:59:59"),
                                post("Fresh", discovered="2026-10-31 11:00:00"),
                                post("Old", discovered="2026-09-01 09:00:00")))
        run, items = run_collect(fetch)
        self.assertEqual([i["victimName"] for i in items], ["Fresh", "Edge In"])     # 由新到舊
        health = run.health["ransomlook"].to_dict()
        self.assertEqual((health["items"], health["raw"]), (2, 4))


class FailureTest(unittest.TestCase):
    """單一網址、沒有備援:任何一種不合格的回應都讓來源記 `error`,不得記成「正常 0 筆」(S-4、AC-S02、AC-S04)。"""

    def assert_error(self, fetch, expect_in_error):
        run, items = run_collect(fetch)
        health = run.health["ransomlook"].to_dict()
        self.assertEqual(items, [])
        self.assertEqual(health["status"], "error")
        self.assertIn(expect_in_error, health["error"])
        return health

    def test_a_response_that_is_not_a_list_of_posts_is_an_error(self):
        self.assert_error(fetcher(json.dumps({"posts": []}).encode()), "JSON 結構不符")

    def test_an_html_page_is_an_error(self):
        self.assert_error(fetcher(b"<!DOCTYPE html><html><body>captcha</body></html>"), "HTML")

    def test_unparseable_json_is_an_error(self):
        self.assert_error(fetcher(b"{not json"), "JSON 無法解析")

    def test_rows_without_any_parseable_date_are_an_error_not_a_green_zero(self):
        body = listing(post("A", discovered="n/a"), post("B", discovered=""), post("C", discovered=None))
        self.assert_error(fetcher(body), "沒有任何可解析的日期")

    def test_a_fetch_exception_is_an_error_and_other_sources_are_unaffected(self):
        run = sc.Run()
        other = sc.SourceSpec("other", 1, "其他", "Other")
        run.collect(ransomlook.SPEC, lambda ctx: ransomlook.collect(
            ctx, fetcher(http_fetch.FetchError("timeout", "連線逾時")), RUN_NOW))
        run.collect(other, lambda ctx: [{"id": "x"}])
        self.assertEqual(run.health["ransomlook"].status, "error")
        self.assertIn("連線逾時", run.health["ransomlook"].error)
        self.assertEqual((run.health["other"].status, run.health["other"].items), ("ok", 1))

    def test_an_empty_list_is_ok_with_zero_items(self):
        """空清單不是格式錯誤;長期無新資料由 stale 門檻(1 天)處理(S-10)。"""
        run, items = run_collect(fetcher(listing()))
        self.assertEqual((items, run.health["ransomlook"].status, run.health["ransomlook"].raw), ([], "ok", 0))


class HostileRowTest(unittest.TestCase):
    """第三方欄位型別錯誤只影響該筆,不得拖垮整批(§7.3、§5.2 欄位型別容錯)。"""

    def test_bad_rows_are_dropped_or_coerced_one_by_one_and_good_rows_survive(self):
        body = listing(
            post("Good Co", discovered="2026-10-30 10:00:00"),
            "just a string", 42, None, ["list"],                                   # 非物件的元素
            post(12345, "Storm", "2026-10-30 09:00:00"),                           # 數字標題 → "12345"
            post("", "Storm", "2026-10-30 08:00:00"),                              # 沒有受害者名稱:不是宣稱
            post(None, "Storm", "2026-10-30 07:00:00"),
            post("No Group Co", None, "2026-10-30 06:00:00"),                      # 缺集團名
            post({"name": "Dict Co"}, ["Storm", "Gang"], "2026-10-30 05:00:00"),   # 巢狀型別
            post("Bad Date Co", discovered={"x": 1}),                              # 日期型別錯誤:只丟該筆
            post("Desc Co", description=["a", "b"], discovered="2026-10-30 04:00:00"),
        )
        run, items = run_collect(fetcher(body))
        self.assertEqual(run.health["ransomlook"].status, "ok")
        self.assertEqual(run.health["ransomlook"].raw, 8)             # 收到的物件貼文都計入(含被略過者);非物件元素不計
        self.assertEqual([i["victimName"] for i in items],
                         ["Good Co", "12345", "No Group Co", "Dict Co", "Desc Co"])
        self.assertTrue(all(isinstance(i["id"], str) and len(i["id"]) == 16 for i in items))
        self.assertEqual(items[-1]["summary"], "a b")


if __name__ == "__main__":
    unittest.main()
