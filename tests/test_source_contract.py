"""來源契約外殼(SPEC §4.1 S-1~S-5、S-10、S-11;AC-S01、AC-S02、AC-S04、AC-S05、AC-S08;INV-20、INV-21、INV-23)。"""
import itertools
import sys
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import http_fetch, source_contract as sc  # noqa: E402

UTC = timezone.utc
FAKE_KEY = "sk-FAKE-contract-0123456789"


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def advance(self, seconds):
        self.t += seconds


def spec(key, **kw):
    return sc.SourceSpec(key, kw.pop("tier", "T1"), f"{key}中文", f"{key} en", **kw)


def make_run(**kw):
    clock = Clock()
    return sc.Run(monotonic=clock, **kw), clock


def good(n=2):
    return lambda ctx: [{"id": f"{ctx.spec.key}-{i}"} for i in range(n)]


def boom(exc):
    def fn(ctx):
        raise exc
    return fn


class FailureIsolationTest(unittest.TestCase):
    """INV-20:任一來源失敗不中止整輪;單一來源的 error 不造成其他來源結果遺失。"""

    def test_exception_only_affects_its_own_source(self):
        run, _ = make_run()
        out = run.run_all([(spec("a"), good()), (spec("b"), boom(RuntimeError("boom"))), (spec("c"), good(3))])
        self.assertEqual({k: len(v) for k, v in out.items()}, {"a": 2, "b": 0, "c": 3})
        self.assertEqual([h.status for h in run.health.values()], ["ok", "error", "ok"])
        self.assertEqual(run.health["b"].error, "RuntimeError: boom")
        self.assertEqual(run.health["c"].items, 3)

    def test_any_subset_of_failing_sources_leaves_the_rest_intact(self):
        keys = ["a", "b", "c", "d", "e"]
        for mask in itertools.product([False, True], repeat=len(keys)):
            run, _ = make_run()
            run.run_all([(spec(k), boom(ValueError(k)) if bad else good()) for k, bad in zip(keys, mask)])
            self.assertEqual(len(run.health), 5)
            for k, bad in zip(keys, mask):
                self.assertEqual(run.health[k].status, "error" if bad else "ok", (k, mask))

    def test_many_exception_types(self):
        for exc in (ValueError("x"), KeyError("k"), ZeroDivisionError(), TypeError("t"), OSError("o"),
                    RecursionError("r"), MemoryError(), UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad"),
                    http_fetch.FetchError("http", "HTTP 500", status=500), sc.AllUrlsFailed(["x"])):
            with self.subTest(exc=type(exc).__name__):
                run, _ = make_run()
                self.assertEqual(run.collect(spec("s"), boom(exc)), [])
                self.assertEqual(run.health["s"].status, "error")
                self.assertTrue(run.health["s"].error.startswith(type(exc).__name__))

    def test_keyboard_interrupt_is_recorded_then_propagates(self):
        run, _ = make_run()
        with self.assertRaises(KeyboardInterrupt):
            run.collect(spec("s"), boom(KeyboardInterrupt()))
        self.assertEqual(run.health["s"].status, "error")
        self.assertIn("KeyboardInterrupt", run.health["s"].error)

    def test_bad_return_values_are_errors(self):
        for bad in ("text", 5, {"a": 1}, [1, 2], [{"ok": 1}, "x"], (x for x in [])):
            with self.subTest(bad=repr(bad)[:20]):
                run, _ = make_run()
                self.assertEqual(run.collect(spec("s"), lambda ctx, b=bad: b), [])
                self.assertEqual(run.health["s"].status, "error")

    def test_none_return_is_ok_with_zero_items(self):
        run, _ = make_run()
        self.assertEqual(run.collect(spec("s"), lambda ctx: None), [])
        self.assertEqual((run.health["s"].status, run.health["s"].items), ("ok", 0))


class ExactlyOnceTest(unittest.TestCase):
    def test_second_record_for_same_key_raises(self):
        run, _ = make_run()
        run.record_health("k", "T1", "中", "en", "ok")
        with self.assertRaises(sc.DuplicateHealth):
            run.record_health("k", "T1", "中", "en", "ok")
        called = []
        with self.assertRaises(sc.DuplicateHealth):
            run.collect(spec("k"), lambda ctx: called.append(1) or [])
        self.assertEqual(called, [])                   # 重複的來源根本不該被執行
        self.assertEqual(len(run.health), 1)

    def test_every_outcome_produces_exactly_one_row(self):
        run, clock = make_run(budget_sec=10)

        def derived(ctx):
            ctx.derived = True
            return [{"id": 1}]

        def slow(ctx):
            clock.advance(11)
            return [{"id": 1}]
        run.run_all([(spec("ok"), good()), (spec("err"), boom(RuntimeError("x"))),
                     (spec("unc"), boom(sc.Unconfigured("尚未實作"))), (spec("der"), derived),
                     (spec("slow"), slow), (spec("skipped"), good())])
        self.assertEqual(list(run.health), ["ok", "err", "unc", "der", "slow", "skipped"])
        self.assertEqual([h.status for h in run.health.values()],
                         ["ok", "error", "unconfigured", "derived", "ok", "error"])

    def test_invalid_status_rejected(self):
        run, _ = make_run()
        for bad in ("OK", "done", "", None):
            with self.assertRaises(ValueError):
                run.record_health("k", "T1", "中", "en", bad)
        self.assertEqual(sc.STATUSES, ("ok", "error", "unconfigured", "derived"))


class StatusesTest(unittest.TestCase):
    def test_missing_secret_is_unconfigured_not_error(self):
        run, _ = make_run()
        run.collect(spec("s"), lambda ctx: http_fetch.auth_from_env("X-KEY", "ABUSECH_AUTH_KEY", environ={}))
        h = run.health["s"]
        self.assertEqual(h.status, "unconfigured")
        self.assertIn("ABUSECH_AUTH_KEY", h.error)

    def test_unconfigured_keeps_hint(self):
        run, _ = make_run()
        run.collect(spec("s"), boom(sc.Unconfigured("請到 https://example.com 申請金鑰")))
        self.assertEqual(run.health["s"].status, "unconfigured")
        self.assertIn("申請金鑰", run.health["s"].error)

    def test_unconfigured_does_not_affect_others(self):
        run, _ = make_run()
        run.run_all([(spec("a"), boom(sc.Unconfigured("x"))), (spec("b"), good())])
        self.assertEqual(run.health["b"].status, "ok")

    def test_derived(self):
        def fn(ctx):
            ctx.derived = True
            return [{"id": 1}]
        run, _ = make_run()
        run.collect(spec("community"), fn)
        self.assertEqual((run.health["community"].status, run.health["community"].items), ("derived", 1))

    def test_counts_http_and_notes_pass_through(self):
        def fn(ctx):
            ctx.http = 200
            ctx.note("覆蓋率偏低")
            return ctx.apply(sc.finalize_items([{"d": datetime(2026, 1, i + 1, tzinfo=UTC)} for i in range(5)],
                                               date_of=lambda e: e["d"], cap=3))
        run, clock = make_run()

        def timed(ctx):
            clock.advance(1.5)
            return fn(ctx)
        run.collect(spec("s", category="filtered_news"), timed)
        h = run.health["s"]
        self.assertEqual((h.items, h.raw, h.truncated, h.http, h.ms, h.category),
                         (3, 5, 2, 200, 1500, "filtered_news"))
        self.assertEqual(h.notes, ["覆蓋率偏低"])

    def test_to_dict_shape_and_truncation(self):
        run, _ = make_run()
        direct = sc.Health("k", "T1", "中", "en", "error", error="e" * 500, notes=["n" * 400])   # 不經 record_health
        self.assertEqual(len(direct.to_dict()["error"]), 200)
        self.assertEqual(len(direct.to_dict()["degraded"]), 300)
        h = run.record_health("k", "T1", "中", "en", "error", error="e" * 500, notes=["n" * 400])
        self.assertEqual(len(h.error), 200)                         # record_health 本身也截斷
        d = h.to_dict()
        self.assertEqual(len(d["error"]), 200)
        self.assertEqual(len(d["degraded"]), 300)
        self.assertEqual(set(d), {"key", "tier", "name_zh", "name_en", "status", "items", "raw", "truncated", "ms",
                                  "http", "error", "degraded", "staleDays", "lastData"})


class SecretHygieneTest(unittest.TestCase):
    def test_secret_is_masked_in_error_and_notes(self):
        def fn(ctx):
            ctx.note(f"retry with {FAKE_KEY}")
            raise RuntimeError(f"auth failed for token={FAKE_KEY}")
        run, _ = make_run()
        run.collect(spec("s"), fn, secrets=[FAKE_KEY, ""])
        h = run.health["s"]
        self.assertNotIn(FAKE_KEY, h.error)
        self.assertNotIn(FAKE_KEY, " ".join(h.notes))
        self.assertIn("***", h.error)
        self.assertNotIn(FAKE_KEY, str(h.to_dict()))
        self.assertEqual(sc.scrub_text(f"a{FAKE_KEY}b{FAKE_KEY}", [FAKE_KEY]), "a***b***")


# ── S-4 備援 ──────────────────────────────────────────────────────────────

class Resp:
    def __init__(self, body):
        self.body = body


RSS = b"<rss><channel><item><title>t</title><link>http://x/1</link><pubDate>Sun, 01 Nov 2026 10:00:00 GMT</pubDate></item></channel></rss>"
HTML = b"<!DOCTYPE html><html><body>captcha</body></html>"
EMPTY_RSS = b"<rss><channel><title>t</title></channel></rss>"   # 合法但 0 則(Google News 鏡像查無結果時)
DTD = b'<!DOCTYPE r [<!ENTITY a "b">]><rss><channel></channel></rss>'
NO_ROOT = b"<div>nothing</div>"


def table_fetch(table):
    calls = []

    def fetch(url):
        calls.append(url)
        v = table[url]
        if isinstance(v, Exception):
            raise v
        return Resp(v)
    fetch.calls = calls
    return fetch


class FallbackTest(unittest.TestCase):
    """INV-21:HTML 取代 feed、結構不符都算該網址失敗,不得以綠燈掩蓋漏收(日期全不可解析見 `ParseableDatesTest`)。"""

    def test_primary_ok_no_backup_no_note(self):
        notes = []
        fetch = table_fetch({"p": RSS, "b": RSS})
        result, idx = sc.fetch_with_fallback(["p", "b"], fetch, sc.parse_feed_body, note=notes.append)
        self.assertEqual((idx, len(result.items), notes, fetch.calls), (0, 1, [], ["p"]))

    def test_without_a_backup_check_an_empty_backup_is_returned_as_is(self):   # JSON 來源(KEV 鏡像)不受第 23 張影響
        fetch = table_fetch({"p": HTML, "b": EMPTY_RSS})
        result, idx = sc.fetch_with_fallback(["p", "b"], fetch, sc.parse_feed_body)
        self.assertEqual((idx, result.items), (1, []))

    def test_the_backup_check_is_never_applied_to_the_primary_url(self):
        checked = []
        fetch = table_fetch({"p": EMPTY_RSS, "b": RSS})
        result, idx = sc.fetch_with_fallback(["p", "b"], fetch, sc.parse_feed_body, accept_backup=checked.append)
        self.assertEqual((idx, checked), (0, []))

    def test_every_s4_failure_triggers_backup_with_reason_in_note(self):
        cases = {
            "html": (HTML, "HTML 頁面"),
            "no root": (NO_ROOT, "缺少合法根元素"),
            "dtd": (DTD, "DTD"),
            "malformed": (b"<rss><channel><item><title>x", "XML 格式錯誤"),
            "fetch html": (http_fetch.FetchError("html", "x"), "HTML 頁面"),
            "fetch too_large": (http_fetch.FetchError("too_large", "x"), "10 MB"),
            "fetch timeout": (http_fetch.FetchError("timeout", "x"), "逾時"),
            "fetch http": (http_fetch.FetchError("http", "x", status=500), "HTTP 錯誤"),
        }
        for name, (primary, label) in cases.items():
            with self.subTest(name):
                notes = []
                fetch = table_fetch({"p": primary, "b": RSS})
                result, idx = sc.fetch_with_fallback(["p", "b"], fetch, sc.parse_feed_body, note=notes.append)
                self.assertEqual(idx, 1)
                self.assertEqual(len(notes), 1)
                self.assertIn("改用備援", notes[0])
                self.assertIn(label, notes[0])

    def test_note_names_the_primary_failure_and_the_backup_index(self):
        notes = []
        fetch = table_fetch({"p": HTML, "b": DTD, "c": RSS})
        _, idx = sc.fetch_with_fallback(["p", "b", "c"], fetch, sc.parse_feed_body, note=notes.append)
        self.assertEqual(idx, 2)
        self.assertEqual(len(notes), 1)
        self.assertIn("#2", notes[0])
        self.assertIn("HTML 頁面", notes[0])
        self.assertNotIn("DTD", notes[0])

    def test_oversize_body_from_feed_parser_counts_as_failure(self):
        big = b"<rss>" + b"x" * (feed_max() + 1)
        fetch = table_fetch({"p": big, "b": RSS})
        notes = []
        _, idx = sc.fetch_with_fallback(["p", "b"], fetch, sc.parse_feed_body, note=notes.append)
        self.assertEqual(idx, 1)
        self.assertIn("10 MB", notes[0])

    def test_all_urls_failed_carries_each_reason(self):
        fetch = table_fetch({"p": HTML, "b": DTD, "c": http_fetch.FetchError("timeout", "x")})
        with self.assertRaises(sc.AllUrlsFailed) as cm:
            sc.fetch_with_fallback(["p", "b", "c"], fetch, sc.parse_feed_body)
        self.assertEqual(len(cm.exception.reasons), 3)
        self.assertIn("HTML 頁面", cm.exception.reasons[0])
        self.assertIn("DTD", cm.exception.reasons[1])
        self.assertIn("逾時", cm.exception.reasons[2])
        self.assertEqual(fetch.calls, ["p", "b", "c"])

    def test_error_only_when_primary_and_backup_both_fail_ac_s02(self):
        run, _ = make_run()
        fetch_bad = table_fetch({"p": HTML, "b": NO_ROOT})
        fetch_ok = table_fetch({"p": HTML, "b": RSS})

        def src(fetch):
            def fn(ctx):
                res, _ = sc.fetch_with_fallback(["p", "b"], fetch, lambda b: sc.parse_feed_body(b, note=ctx.note),
                                                note=ctx.note)
                return [{"title": i["title"]} for i in res.items]
            return fn
        run.run_all([(spec("bad"), src(fetch_bad)), (spec("ok"), src(fetch_ok)), (spec("other"), good())])
        self.assertEqual(run.health["bad"].status, "error")
        self.assertIn("所有網址皆失敗", run.health["bad"].error)
        self.assertEqual((run.health["ok"].status, run.health["ok"].items), ("ok", 1))
        self.assertIn("改用備援", run.health["ok"].notes[0])
        self.assertEqual(run.health["other"].status, "ok")

    def test_missing_secret_propagates_without_trying_backup(self):
        calls = []

        def fetch(url):
            calls.append(url)
            raise http_fetch.MissingSecret("KEY")
        with self.assertRaises(http_fetch.MissingSecret):
            sc.fetch_with_fallback(["p", "b"], fetch, sc.parse_feed_body)
        self.assertEqual(calls, ["p"])

    def test_unexpected_parser_bug_is_just_a_failed_url(self):
        def parse(body):
            raise ZeroDivisionError("bug")
        fetch = table_fetch({"p": RSS, "b": RSS})
        with self.assertRaises(sc.AllUrlsFailed) as cm:
            sc.fetch_with_fallback(["p", "b"], fetch, parse)
        self.assertIn("未預期", cm.exception.reasons[0])

    def test_empty_url_list(self):
        with self.assertRaises(sc.AllUrlsFailed):
            sc.fetch_with_fallback([], table_fetch({}), sc.parse_feed_body)

    def test_feed_regex_fallback_leaves_a_note(self):
        notes = []
        res = sc.parse_feed_body(b"<rss><channel><item><title>a</title></item><item><title>cut", note=notes.append)
        self.assertTrue(res.used_fallback)
        self.assertEqual(notes, ["feed 格式異常,改用正規式備援解析"])
        sc.parse_feed_body(RSS, note=notes.append)
        self.assertEqual(len(notes), 1)


def feed_max():
    from collector import feed_parser
    return feed_parser.MAX_RESPONSE_BYTES


class FeedResp:
    def __init__(self, body, status=200, notes=()):
        self.body, self.status, self.notes = body, status, list(notes)


class FetchFeedTest(unittest.TestCase):
    """feed 來源的共用抓取 `fetch_feed`(M4 第 16 張;S-4、AC-S01)。"""

    def collect(self, urls, reply, **kw):
        calls, run = [], sc.Run()

        def fetch(url, **kwargs):
            calls.append((url, kwargs))
            v = reply(url)
            if isinstance(v, Exception):
                raise v
            return v

        def source(ctx):
            feed, index = sc.fetch_feed(urls, fetch, ctx, **kw)
            ctx.note(f"用了網址 #{index}、{len(feed.items)} 筆")
            return []
        run.collect(spec("f"), source)
        return run.health["f"], calls

    def test_every_url_is_requested_as_a_feed_with_the_callers_options(self):
        _, calls = self.collect(["https://a/feed", "https://b/feed"],
                                lambda url: http_fetch.FetchError("html", "x", 200) if "a/" in url else FeedResp(RSS),
                                timeout=7)
        self.assertEqual(calls, [("https://a/feed", {"expect": "feed", "timeout": 7}),
                                 ("https://b/feed", {"expect": "feed", "timeout": 7})])

    def test_browser_header_fallback_is_noted_in_the_health_row(self):
        health, _ = self.collect(["https://a/feed?k=1"], lambda url: FeedResp(RSS, notes=["改用瀏覽器標頭備援"]))
        self.assertEqual((health.status, health.http), ("ok", 200))
        self.assertEqual(health.notes, ["改用瀏覽器標頭備援:https://a/feed", "用了網址 #0、1 筆"])

    def test_html_failure_keeps_the_status_code_in_the_health_row(self):
        health, _ = self.collect(["https://a/feed"], lambda url: http_fetch.FetchError("html", "x", 200))
        self.assertEqual((health.status, health.http), ("error", 200))
        self.assertEqual(health.error, f"AllUrlsFailed: 所有網址皆失敗:{sc.reason_label('html')}")

    def test_other_failures_leave_the_status_code_as_before(self):
        health, _ = self.collect(["https://a/feed"], lambda url: http_fetch.FetchError("http", "x", 404))
        self.assertEqual((health.status, health.http), ("error", None))

    def test_backup_url_is_noted_and_html_body_from_the_fetcher_is_still_rejected(self):
        health, _ = self.collect(["https://a/feed", "https://b/feed"],
                                 lambda url: FeedResp(HTML) if "a/" in url else FeedResp(RSS, status=203))
        self.assertEqual(health.http, 203)
        self.assertEqual(health.notes[0], f"改用備援網址 #1:主網址失敗,原因:{sc.reason_label('html')}")

    def test_a_backup_that_returns_an_empty_feed_counts_as_failed(self):   # M4 第 23 張
        health, _ = self.collect(["https://a/feed", "https://b/feed"],
                                 lambda url: FeedResp(HTML) if "a/" in url else FeedResp(EMPTY_RSS))
        self.assertEqual(health.status, "error")
        self.assertEqual(health.error, f"AllUrlsFailed: 所有網址皆失敗:{sc.reason_label('html')}、備援回空的 feed")

    def test_an_empty_feed_at_the_primary_url_is_still_a_normal_empty_round(self):   # 只動備援路徑(第 23 張裁示 Q3)
        health, calls = self.collect(["https://a/feed", "https://b/feed"], lambda url: FeedResp(EMPTY_RSS))
        self.assertEqual((health.status, health.notes, len(calls)), ("ok", ["用了網址 #0、0 筆"], 1))

    def test_an_empty_backup_moves_on_to_the_next_backup(self):   # news_csn 有三個網址
        replies = {"https://a/feed": FeedResp(HTML), "https://b/feed": FeedResp(EMPTY_RSS), "https://c/feed": FeedResp(RSS)}
        health, calls = self.collect(list(replies), replies.get)
        self.assertEqual((health.status, len(calls)), ("ok", 3))
        self.assertEqual(health.notes, [f"改用備援網址 #2:主網址失敗,原因:{sc.reason_label('html')}", "用了網址 #2、1 筆"])

    def test_a_backup_with_only_old_entries_is_not_empty(self):   # 看 feed 本身的則數,不看視窗內(第 23 張裁示 Q2)
        old = RSS.replace(b"Sun, 01 Nov 2026", b"Mon, 01 Jan 2024")
        health, _ = self.collect(["https://a/feed", "https://b/feed"],
                                 lambda url: FeedResp(HTML) if "a/" in url else FeedResp(old))
        self.assertEqual((health.status, health.notes[-1]), ("ok", "用了網址 #1、1 筆"))

    def test_an_empty_backup_fails_with_a_custom_parser_too(self):   # psirt 自己給 parse(檢查日期)
        health, _ = self.collect(["https://a/feed", "https://b/feed"],
                                 lambda url: FeedResp(HTML) if "a/" in url else FeedResp(EMPTY_RSS),
                                 parse=lambda body: sc.parse_feed_body(body))
        self.assertEqual((health.status, health.error),
                         ("error", f"AllUrlsFailed: 所有網址皆失敗:{sc.reason_label('html')}、備援回空的 feed"))

    def test_a_custom_parser_replaces_the_default(self):
        seen = []
        health, _ = self.collect(["https://a/feed"], lambda url: FeedResp(RSS),
                                 parse=lambda body: seen.append(body) or sc.parse_feed_body(body))
        self.assertEqual((health.status, seen), ("ok", [RSS]))


class TrackedFetchTest(unittest.TestCase):
    """共用的抓取包裝 `tracked`(M4 第 16 張:feed 與 JSON 來源都經它宣告預期格式)。"""

    def run_with(self, reply, urls=("https://a/x?k=1",), **kw):
        calls, run, got = [], sc.Run(), []

        def fetch(url, **kwargs):
            calls.append((url, kwargs))
            v = reply(url)
            if isinstance(v, Exception):
                raise v
            return v

        def source(ctx):
            get = sc.tracked(fetch, ctx, **kw)
            for url in urls:
                try:
                    got.append(get(url, timeout=5))
                except http_fetch.FetchError as err:
                    got.append(err.kind)
            return []
        run.collect(spec("t"), source)
        return run.health["t"], calls, got

    def test_the_expected_format_and_the_callers_options_are_passed_on(self):
        reply = FeedResp(b"{}")
        _, calls, got = self.run_with(lambda url: reply, expect="json")
        self.assertEqual(calls, [("https://a/x?k=1", {"expect": "json", "timeout": 5})])
        self.assertEqual(got, [reply])

    def test_the_last_status_code_is_recorded(self):
        health, _, _ = self.run_with(lambda url: FeedResp(b"{}", status=203 if "b" in url else 200),
                                     urls=("https://a/x", "https://b/x"), expect="json")
        self.assertEqual(health.http, 203)

    def test_an_html_failure_records_its_status_code_but_other_failures_do_not(self):
        health, _, got = self.run_with(lambda url: http_fetch.FetchError("html", "x", 200), expect="json")
        self.assertEqual((health.http, got), (200, ["html"]))
        health, _, _ = self.run_with(lambda url: http_fetch.FetchError("http", "x", 404), expect="json")
        self.assertIsNone(health.http)

    def fingerprint(self, status=200):
        return {**HtmlFingerprintCollectionTest.MARK, "status": status}

    def test_a_budget_stop_after_an_html_attempt_records_that_attempts_status(self):   # M4 第 16 張:twcert_news 12-03 19:35
        health, _, got = self.run_with(lambda url: http_fetch.FetchError("budget", "x", html_seen=[self.fingerprint()]),
                                       expect="feed")
        self.assertEqual((got, health.http), (["budget"], 200))

    def test_the_last_html_attempts_status_is_recorded(self):                                  # 第 2 條
        seen = [self.fingerprint(200), self.fingerprint(202)]
        health, _, _ = self.run_with(lambda url: http_fetch.FetchError("budget", "x", html_seen=seen), expect="feed")
        self.assertEqual(health.http, 202)

    def test_a_budget_stop_without_html_attempts_records_nothing(self):                       # 第 3 條
        health, _, got = self.run_with(lambda url: http_fetch.FetchError("budget", "x"), expect="feed")
        self.assertEqual((got, health.http), (["budget"], None))

    def test_a_supplementary_query_records_no_status_even_with_html_attempts(self):          # 第 4 條
        health, _, _ = self.run_with(lambda url: http_fetch.FetchError("budget", "x", html_seen=[self.fingerprint()]),
                                     expect="json", record_http=False)
        self.assertIsNone(health.http)

    def test_a_failing_supplementary_query_keeps_the_main_listings_status(self):              # 第 4 條(審查補強)
        run = sc.Run()

        def fetch(url, **kw):
            if "main" in url:
                return FeedResp(b"[]", status=203)
            raise http_fetch.FetchError("budget", "x", html_seen=[self.fingerprint(200)])

        def source(ctx):
            sc.tracked(fetch, ctx, expect="json")("https://a/main")
            with self.assertRaises(http_fetch.FetchError):
                sc.tracked(fetch, ctx, expect="json", record_http=False)("https://a/supplement")
            return []
        run.collect(spec("t"), source)
        self.assertEqual(run.health["t"].http, 203)

    def test_an_html_failure_still_records_its_own_status(self):                              # 第 5 條
        health, _, _ = self.run_with(lambda url: http_fetch.FetchError("html", "x", 203, html_seen=[self.fingerprint()]),
                                     expect="feed")
        self.assertEqual(health.http, 203)

    def test_a_timeout_or_network_failure_after_an_html_attempt_records_that_attempts_status(self):   # 第 7 條
        for kind in ("timeout", "network"):
            with self.subTest(kind=kind):
                health, _, got = self.run_with(lambda url: http_fetch.FetchError(kind, "x", html_seen=[self.fingerprint()]),
                                               expect="feed")
                self.assertEqual((got, health.http), ([kind], 200))

    def test_the_errors_own_status_outranks_the_fingerprints(self):                           # 第 8 條
        health, _, _ = self.run_with(lambda url: http_fetch.FetchError("http", "x", 503, html_seen=[self.fingerprint()]),
                                     expect="feed")
        self.assertEqual(health.http, 503)

    def test_fallbacks_inside_the_fetcher_are_noted_with_the_url_stripped_of_its_query(self):
        health, _, _ = self.run_with(lambda url: FeedResp(b"{}", notes=["改用瀏覽器標頭備援"]), expect="json")
        self.assertEqual(health.notes, ["改用瀏覽器標頭備援:https://a/x"])

    def test_the_same_fallback_on_many_requests_is_noted_once(self):
        """分頁、分批的來源每次都換標頭時只留一條:健康表只留備註的前幾百字,重複的會把「覆蓋率偏低」擠掉。"""
        health, _, _ = self.run_with(lambda url: FeedResp(b"{}", notes=["改用瀏覽器標頭備援"]),
                                     urls=("https://a/x?page=1", "https://a/x?page=2", "https://b/x"), expect="json")
        self.assertEqual(health.notes, ["改用瀏覽器標頭備援:https://a/x", "改用瀏覽器標頭備援:https://b/x"])

    def test_without_recording_the_status_code_the_fallback_is_still_noted(self):
        health, _, _ = self.run_with(lambda url: FeedResp(b"{}", status=203, notes=["改用瀏覽器標頭備援"]),
                                     expect="json", record_http=False)
        self.assertEqual((health.http, health.notes), (None, ["改用瀏覽器標頭備援:https://a/x"]))
        health, _, _ = self.run_with(lambda url: http_fetch.FetchError("html", "x", 200), expect="json",
                                     record_http=False)
        self.assertIsNone(health.http)

    def test_no_expectation_is_passed_as_none(self):
        _, calls, _ = self.run_with(lambda url: FeedResp(b"a,b"), expect=None)
        self.assertEqual(calls, [("https://a/x?k=1", {"expect": None, "timeout": 5})])


class HtmlFingerprintCollectionTest(unittest.TestCase):
    """`tracked` 把抓取層的 HTML 指紋加上來源鍵收進本輪(M4 第 17 張)。"""

    MARK = {"url": "https://a/x", "via": "default", "status": 200, "ms": 600, "bytes": 10, "server": "",
            "contentType": "text/html", "cfRay": False, "cfMitigated": None, "cookieNames": [],
            "title": f"blocked {FAKE_KEY}"}

    def collect(self, reply, key="t", record_http=True, secrets=(FAKE_KEY,)):
        run = sc.Run()

        def fetch(url, **kw):
            v = reply(url)
            if isinstance(v, Exception):
                raise v
            return v

        def source(ctx):
            get = sc.tracked(fetch, ctx, expect="json", record_http=record_http)
            try:
                get("https://a/x")
            except http_fetch.FetchError:
                pass
            return []
        run.collect(spec(key), source, secrets=secrets)
        return run

    def expected(self, key="t"):
        return [{**self.MARK, "source": key, "title": "blocked ***"}]

    def test_fingerprints_on_a_failure_are_kept_with_the_source_key_and_scrubbed(self):
        run = self.collect(lambda url: http_fetch.FetchError("html", "x", 200, html_seen=[self.MARK]))
        self.assertEqual(run.html_fingerprints, self.expected())

    def test_fingerprints_on_a_rescued_success_are_kept_too(self):
        reply = FeedResp(b"{}")
        reply.html_seen = [self.MARK]
        run = self.collect(lambda url: reply, key="u")
        self.assertEqual(run.html_fingerprints, self.expected("u"))

    def test_a_supplementary_query_keeps_its_fingerprints(self):
        run = self.collect(lambda url: http_fetch.FetchError("html", "x", 200, html_seen=[self.MARK]), record_http=False)
        self.assertEqual(run.html_fingerprints, self.expected())

    def test_responses_without_fingerprints_add_nothing(self):
        self.assertEqual(self.collect(lambda url: FeedResp(b"{}")).html_fingerprints, [])
        self.assertEqual(self.collect(lambda url: http_fetch.FetchError("http", "x", 404)).html_fingerprints, [])

    def test_fingerprints_survive_a_source_that_fails_afterwards(self):
        run = sc.Run()

        def source(ctx):
            get = sc.tracked(lambda url, **kw: (_ for _ in ()).throw(
                http_fetch.FetchError("html", "x", 200, html_seen=[self.MARK])), ctx, expect="json")
            get("https://a/x")
        run.collect(spec("t"), source, secrets=[FAKE_KEY])
        self.assertEqual((run.health["t"].status, run.html_fingerprints), ("error", self.expected()))


class MirrorTitleTest(unittest.TestCase):
    """Google News 鏡像的標題去掉結尾的「 - 站名」(`news_rss` 與 `twcert_news` 共用;M4 第 09、16 張)。"""

    def test_the_site_name_comes_from_the_entrys_source(self):
        self.assertEqual(sc.mirror_title({"title": "ICS advisory roundup - Dragos", "source": "Dragos"}),
                         "ICS advisory roundup")

    def test_a_title_not_ending_with_its_source_is_kept(self):
        self.assertEqual(sc.mirror_title({"title": "ICS advisory roundup - Dragos", "source": "Nozomi"}),
                         "ICS advisory roundup - Dragos")

    def test_extra_spaces_before_the_site_name_are_trimmed(self):
        self.assertEqual(sc.mirror_title({"title": "冒名短劇APP  - 資安電子報", "source": "資安電子報"}), "冒名短劇APP")

    def test_an_entry_without_a_source_keeps_its_title(self):
        self.assertEqual(sc.mirror_title({"title": "標題 - 某站", "source": ""}), "標題 - 某站")


class JsonShapeTest(unittest.TestCase):
    def test_json_failures_and_shape(self):
        self.assertEqual(sc.parse_json_body(b'{"vulnerabilities": []}', lambda d: "vulnerabilities" in d),
                         {"vulnerabilities": []})
        for body, reason in ((b"<html></html>", "html"), (b"<!DOCTYPE html><html>x</html>", "html"),
                             (b"", "bad_json"), (b"plain", "bad_json"), (b"{", "bad_json"),
                             (b"[" * 100000, "bad_json"), (b'{"x": 1}', "bad_shape"), (b"[]", "bad_shape")):
            with self.subTest(body=body[:15]), self.assertRaises(sc.SourceFailure) as cm:
                sc.parse_json_body(body, lambda d: isinstance(d, dict) and "vulnerabilities" in d)
            self.assertEqual(cm.exception.reason, reason)
        self.assertEqual(sc.parse_json_body("[1]"), [1])          # 不給 shape 就只要求是合法 JSON

    def test_json_primary_html_then_backup(self):
        notes = []
        fetch = table_fetch({"p": HTML, "b": b'{"vulnerabilities": [1]}'})
        data, idx = sc.fetch_with_fallback(["p", "b"], fetch, lambda b: sc.parse_json_body(b, lambda d: "vulnerabilities" in d),
                                           note=notes.append)
        self.assertEqual((idx, data["vulnerabilities"]), (1, [1]))
        self.assertIn("HTML 頁面", notes[0])


class ParseableDatesTest(unittest.TestCase):
    """INV-21:有資料列卻沒有任何可解析的日期,視為該網址失敗。"""

    NOW = datetime(2026, 12, 1, tzinfo=UTC)

    def test_rows_without_any_parseable_date_fail_ac_s04(self):
        rows = [{"d": "garbage"}] * 200
        with self.assertRaises(sc.SourceFailure) as cm:
            sc.require_parseable_dates(rows, lambda r: r["d"], now=self.NOW)
        self.assertEqual(cm.exception.reason, "no_parseable_dates")
        self.assertIn("200", str(cm.exception))

    def test_one_parseable_row_is_enough(self):
        rows = [{"d": "garbage"}, {"d": None}, {"d": ""}, {"d": "2026-11-01"}]
        self.assertIs(sc.require_parseable_dates(rows, lambda r: r["d"], now=self.NOW), rows)

    def test_future_date_counts_as_parseable(self):
        rows = [{"d": "2027-06-01"}]
        self.assertIs(sc.require_parseable_dates(rows, lambda r: r["d"], now=self.NOW), rows)

    def test_empty_rows_are_not_a_date_failure(self):
        self.assertEqual(sc.require_parseable_dates([], lambda r: r), [])

    def test_missing_dates_for_all_rows_fail(self):
        for rows in ([{}], [{"d": None}] * 3, [{"d": 5.5e30}]):
            with self.subTest(rows=rows), self.assertRaises(sc.SourceFailure):
                sc.require_parseable_dates(rows, lambda r: r.get("d"), now=self.NOW)

    def test_naive_tz_is_respected_for_parseability(self):
        rows = [{"d": "2026-11-01 10:00:00"}]
        sc.require_parseable_dates(rows, lambda r: r["d"], naive_tz=timezone(timedelta(hours=1)), now=self.NOW)

    def test_in_a_fallback_chain_primary_with_undated_rows_switches_to_backup(self):
        undated = b'[{"d": "x"}, {"d": "y"}]'
        dated = b'[{"d": "2026-11-01"}]'

        def parse(body):
            rows = sc.parse_json_body(body, lambda d: isinstance(d, list))
            return sc.require_parseable_dates(rows, lambda r: r["d"], now=self.NOW)
        notes = []
        rows, idx = sc.fetch_with_fallback(["p", "b"], table_fetch({"p": undated, "b": dated}), parse, note=notes.append)
        self.assertEqual((idx, len(rows)), (1, 1))
        self.assertIn("沒有任何可解析的日期", notes[0])


# ── 端到端:AC-S01 用真的 HTTP 抓取元件 ───────────────────────────────────

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):  # noqa: N802
        body, ctype = {"/captcha": (HTML, "text/html"), "/feed": (RSS, "application/rss+xml")}.get(
            self.path, (b"", "text/plain"))
        self.send_response(200 if body else 404)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class EndToEndTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def test_captcha_primary_real_backup_marked_in_notes_ac_s01(self):
        def fn(ctx):
            fetch = lambda url: http_fetch.fetch(url, expect="feed", retries=0, browser_retry=False)  # noqa: E731
            res, _ = sc.fetch_with_fallback([self.base + "/captcha", self.base + "/feed"], fetch,
                                            lambda b: sc.parse_feed_body(b, note=ctx.note), note=ctx.note)
            return [{"title": i["title"]} for i in res.items]
        run, _ = make_run()
        run.collect(spec("s"), fn)
        h = run.health["s"]
        self.assertEqual((h.status, h.items), ("ok", 1))
        self.assertIn("改用備援", h.notes[0])
        self.assertIn("HTML 頁面", h.notes[0])

    def test_both_urls_dead_is_error_ac_s02(self):
        def fn(ctx):
            fetch = lambda url: http_fetch.fetch(url, expect="feed", retries=0, browser_retry=False)  # noqa: E731
            sc.fetch_with_fallback([self.base + "/captcha", self.base + "/missing"], fetch, sc.parse_feed_body)
        run, _ = make_run()
        run.collect(spec("s"), fn)
        self.assertEqual(run.health["s"].status, "error")


# ── S-5 ───────────────────────────────────────────────────────────────────

def day(n):
    return datetime(2026, 11, 1, tzinfo=UTC) + timedelta(days=n)


class FinalizeTest(unittest.TestCase):
    """INV-23:先過濾、後截斷;`raw` 為截斷前筆數。"""

    def fin(self, entries, **kw):
        return sc.finalize_items(entries, date_of=lambda e: e.get("d"), **kw)

    def test_sorted_newest_first_undated_last(self):
        es = [{"id": "old", "d": day(-5)}, {"id": "none"}, {"id": "new", "d": day(0)}, {"id": "mid", "d": day(-2)}]
        self.assertEqual([e["id"] for e in self.fin(es).items], ["new", "mid", "old", "none"])

    def test_filter_before_truncate_not_the_other_way(self):
        # 回歸:Google News 鏡像依相關性排序,先截斷再過濾會把視窗內的新文章截掉
        es = [{"id": f"junk{i}", "d": day(-100), "ok": False} for i in range(10)]
        es += [{"id": f"good{i}", "d": day(-i), "ok": True} for i in range(6)]
        res = self.fin(es, cutoff=day(-30), keep=lambda e: e["ok"], cap=4)
        self.assertEqual([e["id"] for e in res.items], ["good0", "good1", "good2", "good3"])
        self.assertEqual((res.raw, res.truncated), (16, 2))

    def test_keep_predicate_filters_on_its_own(self):
        es = [{"id": i, "d": day(-i), "ok": i % 2 == 0} for i in range(6)]        # 全在視窗內
        res = self.fin(es, keep=lambda e: e["ok"])
        self.assertEqual([e["id"] for e in res.items], [0, 2, 4])
        self.assertEqual((res.raw, res.truncated), (6, None))
        res = self.fin(es, keep=lambda e: e["ok"], cap=2)
        self.assertEqual(([e["id"] for e in res.items], res.truncated), ([0, 2], 1))

    def test_raw_is_count_before_filtering_truncated_is_overflow(self):
        es = [{"id": i, "d": day(-i)} for i in range(10)]
        res = self.fin(es, cutoff=day(-6), cap=3)           # 視窗內 7 筆
        self.assertEqual((len(res.items), res.raw, res.truncated), (3, 10, 4))
        self.assertIsNone(self.fin(es, cap=10).truncated)
        self.assertIsNone(self.fin(es, cap=99).truncated)
        self.assertIsNone(self.fin(es).truncated)

    def test_cap_zero_and_empty(self):
        es = [{"id": 1, "d": day(0)}]
        res = self.fin(es, cap=0)
        self.assertEqual((res.items, res.raw, res.truncated), ([], 1, 1))
        res = self.fin([])
        self.assertEqual((res.items, res.raw, res.truncated), ([], 0, None))

    def test_window_boundary_inclusive_and_undated_not_filtered(self):
        es = [{"id": "edge", "d": day(-30)}, {"id": "out", "d": day(-30) - timedelta(seconds=1)}, {"id": "nodate"}]
        self.assertEqual([e["id"] for e in self.fin(es, cutoff=day(-30)).items], ["edge", "nodate"])

    def test_stable_for_equal_dates_and_input_unchanged(self):
        es = [{"id": c, "d": day(0)} for c in "abcde"]
        snapshot = list(es)
        self.assertEqual([e["id"] for e in self.fin(es).items], list("abcde"))
        self.assertEqual(es, snapshot)

    def test_timezone_aware_comparison(self):
        taipei = timezone(timedelta(hours=8))
        es = [{"id": "a", "d": datetime(2026, 11, 1, 7, 0, tzinfo=taipei)},        # = 前一日 23:00 UTC
              {"id": "b", "d": datetime(2026, 11, 1, 0, 30, tzinfo=UTC)}]
        self.assertEqual([e["id"] for e in self.fin(es).items], ["b", "a"])


# ── S-10 ──────────────────────────────────────────────────────────────────

class StaleTest(unittest.TestCase):
    NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)

    def test_threshold_table_matches_s10(self):
        for key, days in (("cisa_kev", 1), ("ransomware_live", 1), ("ransomlook", 1), ("epss", 1), ("nvd", 2),
                          ("psirt_fortinet", 40), ("twcert", 30), ("cert_jpcert", 30), ("anything", 30)):
            self.assertEqual(sc.stale_threshold(key), days, key)
        self.assertEqual(sc.stale_threshold("news_bleeping", "filtered_news"), 5)
        self.assertEqual(sc.stale_threshold("research_dragos", "mirror_research"), 14)
        self.assertEqual(sc.stale_threshold("nvd", "filtered_news"), 2)            # 指名的 key 優先於類別
        self.assertEqual(sc.stale_threshold("x", "unknown-category"), 30)

    def health(self, key="s", status="ok", items=0, category=None):
        return sc.Health(key, "T1", "中", "en", status, items=items, category=category)

    def test_ok_with_zero_kept_for_longer_than_threshold_is_stale_ac_s05(self):
        state = {"lastKept": {"s": (self.NOW - timedelta(days=31)).isoformat()}, "firstSeen": {"s": "2026-01-01T00:00:00+00:00"}}
        h = self.health()
        h.raw = 40                                # 原始筆數大於 0 也一樣:以保留筆數判定
        stale = sc.update_stale(state, [h], self.NOW)
        self.assertEqual((h.stale_days, stale), (31, [{"key": "s", "staleDays": 31, "threshold": 30}]))
        self.assertEqual(sc.stale_message(h.stale_days), "⚠ 已 31 天無新資料")

    def test_threshold_is_strictly_greater_than(self):
        for days, flagged in ((29, False), (30, False), (31, True)):
            state = {"lastKept": {"s": (self.NOW - timedelta(days=days)).isoformat()}}
            h = self.health()
            sc.update_stale(state, [h], self.NOW)
            self.assertEqual(h.stale_days is not None, flagged, days)
        state = {"lastKept": {"cisa_kev": (self.NOW - timedelta(days=1)).isoformat()}}
        h = self.health("cisa_kev")
        sc.update_stale(state, [h], self.NOW)
        self.assertIsNone(h.stale_days)
        state = {"lastKept": {"cisa_kev": (self.NOW - timedelta(days=2)).isoformat()}}
        sc.update_stale(state, [h], self.NOW)
        self.assertEqual(h.stale_days, 2)

    def test_kept_items_refresh_the_clock(self):
        state = {"lastKept": {"s": (self.NOW - timedelta(days=99)).isoformat()}}
        h = self.health(items=3)
        self.assertEqual(sc.update_stale(state, [h], self.NOW), [])
        self.assertEqual(state["lastKept"]["s"], self.NOW.isoformat())
        self.assertEqual((h.stale_days, h.last_data), (None, self.NOW.isoformat()))

    def test_never_kept_counts_from_first_seen(self):
        state = {}
        h = self.health()
        self.assertEqual(sc.update_stale(state, [h], self.NOW), [])               # 第一次出現:起點就是現在
        self.assertEqual(state["firstSeen"]["s"], self.NOW.isoformat())
        later = self.NOW + timedelta(days=31)
        self.assertEqual(sc.update_stale(state, [h], later)[0]["staleDays"], 31)
        self.assertNotIn("s", state["lastKept"])

    def test_only_ok_status_can_be_stale(self):
        for status in ("error", "unconfigured", "derived"):
            state = {"lastKept": {"s": "2020-01-01T00:00:00+00:00"}}
            h = self.health(status=status)
            self.assertEqual(sc.update_stale(state, [h], self.NOW), [], status)
            self.assertIsNone(h.stale_days)

    def test_derived_with_items_refreshes_clock(self):
        state = {}
        sc.update_stale(state, [self.health(status="derived", items=2)], self.NOW)
        self.assertEqual(state["lastKept"]["s"], self.NOW.isoformat())

    def test_category_thresholds_apply(self):
        base = {"lastKept": {"n": (self.NOW - timedelta(days=6)).isoformat(),
                             "r": (self.NOW - timedelta(days=6)).isoformat()}}
        hn, hr = self.health("n", category="filtered_news"), self.health("r", category="mirror_research")
        stale = sc.update_stale(base, [hn, hr], self.NOW)
        self.assertEqual([s["key"] for s in stale], ["n"])

    def test_bad_or_naive_timestamps(self):
        state = {"lastKept": {"s": "not-a-date"}, "firstSeen": {"s": "also bad"}}
        h = self.health()
        self.assertEqual(sc.update_stale(state, [h], self.NOW), [])
        self.assertEqual(state["firstSeen"]["s"], self.NOW.isoformat())            # 壞掉的起點重設為現在
        state = {"lastKept": {"s": "2026-10-01T00:00:00"}}                         # 無時區:視為臺北時間
        h = self.health()
        sc.update_stale(state, [h], datetime(2026, 11, 20, 0, 0, tzinfo=timezone(timedelta(hours=8))))
        self.assertEqual(h.stale_days, 50)

    def test_state_is_created_when_missing(self):
        state = {}
        sc.update_stale(state, [], self.NOW)
        self.assertEqual(state, {"lastKept": {}, "firstSeen": {}})


# ── 預算 ──────────────────────────────────────────────────────────────────

class BudgetedFetchTest(unittest.TestCase):
    """M3 第 03 張(M2 報告 L2-08):來源的抓取一律帶著該來源的時間預算;底層(`http_fetch.fetch` 的 `time_left`)負責強制。

    一次抓取最多拿剩餘預算的一半(`CALL_SHARE`):主網址不回應時,備援網址才還有時間可用——
    否則 KEV 的主網址一卡住就把 120 秒用光,備援形同沒有。
    """

    def setUp(self):
        self.clock = Clock()
        self.spec = sc.SourceSpec("x", 1, "測試", "test")
        self.ctx = sc.SourceContext(self.spec, sc.Budget("x", monotonic=self.clock, seconds=100), [])
        self.calls = []

    def fake(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return "reply"

    def test_the_share_is_a_half(self):
        self.assertEqual(sc.CALL_SHARE, 0.5)

    def test_every_call_carries_a_time_left_and_returns_the_reply(self):
        fetch = sc.budgeted(self.fake, self.ctx)
        self.assertEqual(fetch("https://a"), "reply")
        [(url, kwargs)] = self.calls
        self.assertEqual(url, "https://a")
        self.assertEqual(kwargs["time_left"](), 50)

    def test_the_callers_own_arguments_are_passed_through(self):
        sc.budgeted(self.fake, self.ctx)("https://a", timeout=8)
        self.assertEqual(self.calls[0][1]["timeout"], 8)

    def test_time_left_counts_down_with_the_clock(self):
        sc.budgeted(self.fake, self.ctx)("https://a")
        left = self.calls[0][1]["time_left"]
        self.clock.advance(20)
        self.assertEqual(left(), 30)
        self.clock.advance(40)
        self.assertEqual(left(), -10)

    def test_a_later_call_gets_half_of_what_is_then_left(self):
        fetch = sc.budgeted(self.fake, self.ctx)
        fetch("https://primary")
        self.clock.advance(50)                                   # 主網址把自己的那一半用完
        fetch("https://mirror")
        self.assertEqual(self.calls[0][1]["time_left"](), 0)
        self.assertEqual(self.calls[1][1]["time_left"](), 25)    # 備援還有時間

    def test_a_call_never_gets_more_than_the_source_has_left(self):
        """整輪期限比來源預算先到時,以整輪為準(`Budget` 已收斂)。"""
        ctx = sc.SourceContext(self.spec, sc.Budget("x", run_deadline=self.clock.t + 10, monotonic=self.clock, seconds=100), [])
        sc.budgeted(self.fake, ctx)("https://a")
        self.assertEqual(self.calls[0][1]["time_left"](), 5)

    def test_an_exhausted_budget_is_passed_down_as_nothing_left(self):
        self.clock.advance(100)
        sc.budgeted(self.fake, self.ctx)("https://a")
        self.assertLessEqual(self.calls[0][1]["time_left"](), 0)

    def test_running_out_is_a_named_reason(self):
        self.assertEqual(sc.reason_label(sc.classify_failure(http_fetch.FetchError("budget", "x"))), "抓取的時間額度用盡")


class BudgetTest(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(sc.RUN_BUDGET_SEC, 540)
        self.assertEqual(sc.SOURCE_BUDGET_SEC["twcert"], 120)
        self.assertEqual(sc.SOURCE_BUDGET_SEC["nvd"], 150)
        self.assertEqual(sc.DEFAULT_SOURCE_BUDGET_SEC, 120)
        self.assertEqual(sc.NONCRITICAL_SOURCE_BUDGET_SEC, 30)

    def test_noncritical_sources_get_a_short_budget_unless_listed(self):
        """M4 第 01 張:來源一個接一個抓,幾個非關鍵來源同時卡到底不得吃光整輪的 540 秒。
        明列的照表;關鍵來源沒列的 120 秒;其餘(新聞、研究、鏡像類,正常不到 1 秒)30 秒。"""
        for key, seconds in (("nvd", 150), ("epss", 90), ("twcert", 120), ("cisa_ics", 120), ("greynoise", 60),
                             ("cisa_kev", 120), ("ransomware_live", 120), ("ransomlook", 120),
                             ("twcert_news", 30), ("news_bleeping", 30), ("research_dragos", 30), ("unknown", 30)):
            self.assertEqual(sc.source_budget_sec(key), seconds, key)
        self.assertTrue(all(sc.source_budget_sec(k) >= 90 for k in sc.CRITICAL_SOURCES), "關鍵來源不得落到短預算")

    def test_per_source_budget_and_run_cap(self):
        clock = Clock()
        b = sc.Budget("nvd", monotonic=clock)
        self.assertEqual(b.left(), 150)
        self.assertEqual(sc.Budget("unknown", monotonic=clock).left(), 30)
        self.assertEqual(sc.Budget("cisa_kev", monotonic=clock).left(), 120)
        capped = sc.Budget("nvd", run_deadline=clock.t + 40, monotonic=clock)
        self.assertEqual(capped.left(), 40)
        self.assertEqual(sc.Budget("epss", run_deadline=clock.t + 500, monotonic=clock).left(), 90)
        self.assertEqual(sc.Budget("x", monotonic=clock, seconds=7).left(), 7)

    def test_exhausted_and_timeout(self):
        clock = Clock()
        b = sc.Budget("x", monotonic=clock, seconds=100)
        self.assertFalse(b.exhausted())
        self.assertEqual(b.timeout(30), 30)
        clock.advance(80)
        self.assertEqual(b.timeout(30), 21)          # int(20) + 1
        clock.advance(19.5)
        self.assertEqual(b.timeout(30), 5)           # 下限 5 秒
        clock.advance(0.5)
        self.assertTrue(b.exhausted())               # 剛好用完也算
        clock.advance(10)
        self.assertTrue(b.exhausted())
        self.assertEqual(b.timeout(30), 5)


class SlowRunWarningTest(unittest.TestCase):
    """M4 第 01 張:抓取用掉整輪預算的一半以上才警示(剛好一半不算);從這一輪開始時起算。"""

    def run_after(self, seconds):
        clock = Clock()                                           # 起點不是 0:經過時間要扣掉起點
        run = sc.Run(monotonic=clock)
        for key, ms in (("a", 5000), ("b", 90000), ("c", 1000), ("d", 60000), ("e", 60000)):
            run.record_health(key, 6, key, key, "ok", ms=ms)
        clock.advance(seconds)
        return run

    def test_up_to_half_the_budget_is_quiet(self):
        for seconds in (0, 200, 269, 270):
            self.assertIsNone(self.run_after(seconds).slow_warning(), seconds)

    def test_more_than_half_names_the_seconds_the_budget_and_the_three_slowest(self):
        self.assertEqual(self.run_after(271).slow_warning(),
                         "fetch-slow: 本輪到抓取結束已用 271 秒(整輪預算 540 秒);最慢:b 90 秒、d 60 秒、e 60 秒")

    def test_the_share_follows_the_budget_of_the_run(self):
        clock = Clock()
        run = sc.Run(budget_sec=100, monotonic=clock)
        clock.advance(51)
        self.assertEqual(run.slow_warning(), "fetch-slow: 本輪到抓取結束已用 51 秒(整輪預算 100 秒);最慢:")


class EnrichmentReserveTest(unittest.TestCase):
    """M4 第 06 張(擁有者 2026-11-29 裁示):替判定前的富化(EPSS,關鍵來源)保留預算。收集階段剩下的時間少於保留量時,
    後面的**非關鍵**來源直接略過;關鍵來源不受影響。"""

    def takes(self, clock, seconds):
        def fn(ctx):
            clock.advance(seconds)
            return [{"id": ctx.spec.key}]
        return fn

    def test_the_reserve_is_the_epss_budget_and_off_by_default(self):
        self.assertEqual(sc.ENRICH_RESERVE_SEC, sc.source_budget_sec("epss"))
        run, clock = make_run()
        clock.advance(500)                                                       # 剩 40 秒:沒有保留時非關鍵來源照跑
        self.assertEqual(len(run.collect(spec("news_x"), self.takes(clock, 1))), 1)

    def test_a_non_critical_source_is_skipped_once_only_the_reserve_is_left(self):
        run, clock = make_run(reserve_sec=90)
        clock.advance(449)                                                       # 剩 91 秒:還可以
        self.assertEqual(len(run.collect(spec("news_a"), self.takes(clock, 1))), 1)
        self.assertEqual(len(run.collect(spec("news_b"), self.takes(clock, 1))), 0)   # 剩 90 秒:只剩保留的
        self.assertEqual(run.health["news_b"].status, "error")
        self.assertIn("保留", run.health["news_b"].error)
        self.assertEqual((run.skipped, run.degraded), (["news_b"], True))

    def test_critical_sources_may_use_the_reserve(self):
        run, clock = make_run(reserve_sec=90)
        clock.advance(500)
        self.assertEqual(len(run.collect(spec("nvd"), self.takes(clock, 1))), 1)
        self.assertEqual(len(run.collect(spec("epss"), self.takes(clock, 1))), 1)

    def test_a_non_critical_source_cannot_run_into_the_reserve(self):
        """來源自己的預算也以「整輪期限減保留量」為界:它的抓取不會吃掉留給富化的時間。"""
        run, clock = make_run(reserve_sec=90)
        clock.advance(440)                                                       # 剩 100 秒,扣掉保留只剩 10 秒
        left = []
        run.collect(spec("news_a"), lambda ctx: left.append(ctx.budget.left()) or [])
        run.collect(spec("twcert"), lambda ctx: left.append(ctx.budget.left()) or [])
        self.assertEqual(left, [10, 100])


class RunBudgetTest(unittest.TestCase):
    def test_run_stops_at_540_and_marks_degraded_ac_s08(self):
        run, clock = make_run()                       # 預設 540 秒

        def takes(seconds):
            def fn(ctx):
                clock.advance(seconds)
                return [{"id": ctx.spec.key}]
            return fn
        out = run.run_all([(spec("a"), takes(300)), (spec("b"), takes(300)), (spec("c"), takes(1)),
                           (spec("d"), takes(1))])
        # a 完成;b 跑到一半整輪預算用盡但資料保留;c、d 不再執行
        self.assertEqual([len(out[k]) for k in "abcd"], [1, 1, 0, 0])
        self.assertEqual([run.health[k].status for k in "abcd"], ["ok", "ok", "error", "error"])
        self.assertTrue(run.degraded)
        self.assertEqual(run.skipped, ["c", "d"])
        self.assertIn("整輪預算在此來源執行中用盡", run.health["b"].notes[0])
        self.assertIn("未執行", run.health["c"].error)
        self.assertEqual(run.health["a"].items, 1)       # 已完成的來源資料保留、不被降級標記污染
        self.assertEqual(run.health["a"].notes, [])
        self.assertEqual(clock.t, 1000.0 + 600)          # 被跳過的來源沒有消耗時間

    def test_budget_that_runs_out_between_sources_also_marks_degraded(self):
        run, clock = make_run(budget_sec=100)
        run.collect(spec("a"), good())
        self.assertFalse(run.degraded)
        clock.advance(150)                           # 來源之間的空檔(例如提交、等待)用掉了預算
        run.collect(spec("b"), good())
        self.assertTrue(run.degraded)
        self.assertEqual(run.skipped, ["b"])
        self.assertEqual(run.health["b"].status, "error")

    def test_exactly_at_budget_edge(self):
        run, clock = make_run(budget_sec=100)
        run.collect(spec("a"), lambda ctx: clock.advance(99) or [])
        self.assertFalse(run.degraded)
        run.collect(spec("b"), lambda ctx: clock.advance(1) or [])      # 剛好 100 秒:用盡
        self.assertTrue(run.degraded)
        run.collect(spec("c"), good())
        self.assertEqual(run.skipped, ["c"])

    def test_within_budget_is_not_degraded(self):
        run, clock = make_run()
        run.run_all([(spec(k), lambda ctx: clock.advance(100) or [{"id": 1}]) for k in "abcde"])
        self.assertFalse(run.degraded)
        self.assertEqual(run.skipped, [])

    def test_source_sees_shrinking_budget_and_can_stop_itself(self):
        run, clock = make_run(budget_sec=200)
        seen = []

        def fn(ctx):
            items = []
            while not ctx.budget.exhausted():
                clock.advance(30)
                items.append({"id": len(items)})
                seen.append(ctx.budget.left())
            return items
        run.collect(spec("nvd"), fn)                  # 受整輪 200 秒而非 nvd 的 150 秒以外約束,取較小者
        self.assertEqual(run.health["nvd"].items, 5)  # 150 秒 / 30
        self.assertFalse(run.degraded)

    def test_skipped_critical_source_surfaces_in_summary(self):
        run, clock = make_run(budget_sec=10)
        run.collect(spec("a"), lambda ctx: clock.advance(20) or [])
        run.collect(spec("nvd"), good())
        s = sc.summarize(run, [])
        self.assertEqual(s["criticalErrors"], ["nvd"])
        self.assertTrue(s["degraded"])
        self.assertEqual(s["skipped"], ["nvd"])
        self.assertIn("整輪時間預算用盡,部分來源未執行或降級", s["warnings"])
        self.assertEqual(len(s["warnings"]), 3)        # a 的「執行中用盡」備註、nvd 的「未執行」備註、降級總警示
        self.assertTrue(s["warnings"][0].startswith("a: "))
        self.assertTrue(s["warnings"][1].startswith("nvd: "))


# ── S-11 彙總 ─────────────────────────────────────────────────────────────

class SummaryTest(unittest.TestCase):
    def test_critical_set_is_exactly_the_six(self):
        self.assertEqual(sc.CRITICAL_SOURCES, {"cisa_kev", "twcert", "ransomware_live", "ransomlook", "nvd", "epss"})
        self.assertTrue(spec("nvd").critical)
        self.assertFalse(spec("euvd").critical)

    def test_critical_errors_and_stale_flow_into_summary(self):
        def derived(ctx):
            ctx.derived = True
            return [{"id": 1}]
        run, _ = make_run()
        run.run_all([
            (spec("cisa_kev"), boom(RuntimeError("down"))),
            (spec("twcert"), good()),
            (spec("ransomware_live"), good(0)),
            (spec("euvd"), boom(RuntimeError("down"))),                      # 非關鍵來源的 error 不進 criticalErrors
            (spec("nvd"), boom(sc.Unconfigured("x"))),                       # unconfigured 不是 error
            (spec("epss"), good()),
            (spec("news_x"), good(0)),
            (spec("community"), derived),
        ])
        now = datetime(2026, 11, 20, tzinfo=UTC)
        state = {"lastKept": {"ransomware_live": (now - timedelta(days=5)).isoformat(),
                              "news_x": "2020-01-01T00:00:00+00:00"}}
        stale = sc.update_stale(state, list(run.health.values()), now)
        s = sc.summarize(run, stale)
        self.assertEqual(s["criticalErrors"], ["cisa_kev"])
        self.assertEqual(s["criticalStale"], ["ransomware_live"])               # news_x 逾期但非關鍵
        self.assertEqual((s["sourcesTotal"], s["sourcesOk"], s["sourcesUnconfigured"]), (8, 3, 1))
        self.assertFalse(s["degraded"])
        self.assertEqual(s["skipped"], [])

    def test_warnings_from_notes_truncated_to_200(self):
        run, _ = make_run()
        run.collect(spec("a"), lambda ctx: ctx.note("x" * 500) or [])
        run.collect(spec("b"), good())
        s = sc.summarize(run, [])
        self.assertEqual(len(s["warnings"]), 1)
        self.assertEqual(len(s["warnings"][0]), 200)
        self.assertTrue(s["warnings"][0].startswith("a: "))

    def test_summary_keys_are_run_status_keys(self):
        run, _ = make_run()
        s = sc.summarize(run, [])
        self.assertTrue({"sourcesOk", "sourcesTotal", "sourcesUnconfigured", "criticalErrors", "criticalStale",
                         "warnings"} <= set(s))
        self.assertEqual((s["sourcesTotal"], s["criticalErrors"], s["criticalStale"], s["warnings"]), (0, [], [], []))


class QuietNewsTest(unittest.TestCase):
    """M4 第 40 張:經相關性過濾的新聞另看「原始 feed 有沒有變」(`sourceQuietDaysByCategory`)。

    原始內容在變 → 來源活著,要 30 天沒有新的保留內容才算異常(AC-S16);原始內容超過 5 天沒變 → 來源停了,
    照舊算異常(AC-S17);沒有原始時鐘或當輪失敗時的銜接(AC-S18)。"""
    NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)

    def setUp(self):
        self.state = {}

    def observe(self, day, raw_keys, items=0, *, digest="kept", status="ok", category="filtered_news", key="news_x"):
        h = sc.Health(key, "T1", "中", "en", status, items=items, category=category)
        if raw_keys is not None:
            h.raw, h.raw_digest = len(raw_keys), sc.raw_digest(raw_keys)
        h.digest = digest if items else None
        stale = sc.update_stale(self.state, [h], self.NOW + timedelta(days=day))
        return h, stale

    def test_params(self):
        self.assertEqual(sc.QUIET_DAYS_BY_CATEGORY, {"filtered_news": 30})
        self.assertIs(sc.QUIET_DAYS_BY_CATEGORY, sc.rt.PARAMS["sourceQuietDaysByCategory"])

    def test_a_live_feed_with_nothing_kept_is_not_stale(self):
        """`news_hackernews` 2026-12 的情境:每輪都是新的原始項目、保留 0 筆。"""
        for day in range(0, 10):
            h, stale = self.observe(day, [f"a{day}", f"b{day}"])
            self.assertEqual((h.stale_days, h.stale_reason, stale), (None, None, []), day)
        self.assertEqual(h.quiet_days, 9)                              # 超過 5 天:不逾期,但看得見
        self.assertEqual(self.observe(5, ["x"])[0].quiet_days, None)   # 5 天整還不提

    def test_a_frozen_feed_is_stale_after_the_category_threshold(self):
        self.observe(0, ["a", "b"])
        self.assertEqual(self.observe(5, ["b", "a"])[0].stale_days, None)       # 同樣的項目、順序不同:5 天整不算
        h, stale = self.observe(6, ["a", "b"])
        self.assertEqual((h.stale_days, h.stale_reason), (6, "raw"))
        self.assertEqual(stale, [{"key": "news_x", "staleDays": 6, "threshold": 5}])
        h, stale = self.observe(7, ["a", "b", "c"])                             # 原始內容有變:恢復
        self.assertEqual((h.stale_days, stale), (None, []))

    def test_a_frozen_feed_is_stale_even_while_it_keeps_the_same_item(self):
        self.observe(0, ["a"], items=1)
        h, _ = self.observe(6, ["a"], items=1)
        self.assertEqual((h.stale_days, h.stale_reason), (6, "raw"))

    def test_an_empty_feed_never_advances_the_raw_clock(self):
        self.observe(0, ["a"])
        self.assertEqual(self.observe(3, [])[0].stale_days, None)
        h, _ = self.observe(6, [])                                              # 從有項目變成空的,不算「有變化」
        self.assertEqual((h.stale_days, h.stale_reason), (6, "raw"))
        self.state = {}
        self.observe(0, [])                                                     # 一開始就是空的:從第一次看到起算
        self.assertEqual(self.observe(5, [])[0].stale_days, None)
        self.assertEqual(self.observe(6, [])[0].stale_days, 6)

    def test_a_live_feed_with_nothing_new_kept_is_stale_after_the_quiet_threshold(self):
        self.observe(0, ["k0"], items=1)
        for day in (10, 20, 30):
            h, stale = self.observe(day, [f"k{day}"])
            self.assertEqual((h.stale_days, stale), (None, []), day)
        h, stale = self.observe(31, ["k31"])
        self.assertEqual((h.stale_days, h.stale_reason, h.quiet_days), (31, "quiet", None))
        self.assertEqual(stale, [{"key": "news_x", "staleDays": 31, "threshold": 30}])
        h, stale = self.observe(32, ["k32"], items=1, digest="new")             # 有新的保留內容:恢復
        self.assertEqual((h.stale_days, stale), (None, []))

    def test_replaying_the_same_kept_item_counts_as_nothing_new(self):
        self.observe(0, ["r0"], items=1)
        h, _ = self.observe(9, ["r9"], items=1)                                 # 保留的是同一則(指紋沒變),原始在變
        self.assertEqual((h.stale_days, h.quiet_days), (None, 9))
        h, _ = self.observe(31, ["r31"], items=1)
        self.assertEqual((h.stale_days, h.stale_reason), (31, "quiet"))

    def test_the_first_round_without_a_raw_clock_starts_one_and_keeps_last_kept(self):
        kept = (self.NOW - timedelta(days=9)).isoformat()
        self.state = {"lastKept": {"news_x": kept}, "firstSeen": {"news_x": "2026-01-01T00:00:00+00:00"}}
        h, stale = self.observe(0, ["a"])
        self.assertEqual((h.stale_days, stale, h.quiet_days), (None, [], 9))
        self.assertEqual(self.state["lastKept"]["news_x"], kept)
        self.assertEqual(self.state["sourceRaw"]["news_x"],
                         {"digest": sc.raw_digest(["a"]), "changedAt": self.NOW.isoformat()})

    def test_a_damaged_raw_clock_is_rebuilt(self):
        for bad in ("text", {"digest": 1}, {"digest": sc.raw_digest(["a"]), "changedAt": "not a time"},
                    {"digest": sc.raw_digest(["a"]), "changedAt": (self.NOW + timedelta(days=3)).isoformat()}):
            self.state = {"sourceRaw": {"news_x": bad}}
            h, _ = self.observe(0, ["a"])
            self.assertEqual(h.stale_days, None, bad)
            self.assertEqual(self.state["sourceRaw"]["news_x"]["changedAt"], self.NOW.isoformat(), bad)
        self.state = {"sourceRaw": "not a dict"}
        self.assertEqual(self.observe(0, ["a"])[0].stale_days, None)

    def test_a_failed_round_does_not_advance_the_raw_clock_and_outage_follows_it(self):
        self.observe(0, ["a"])
        h, _ = self.observe(4, None, status="error")
        self.assertEqual((h.stale_days, h.outage_days), (None, None))
        self.assertEqual(self.state["sourceRaw"]["news_x"]["changedAt"], self.NOW.isoformat())
        h, _ = self.observe(6, None, status="error")
        self.assertEqual((h.stale_days, h.outage_days), (None, 6))
        self.state = {"lastKept": {"news_x": (self.NOW - timedelta(days=9)).isoformat()}}
        self.observe(0, ["a"])                                                  # 活著、安靜 9 天
        h, _ = self.observe(1, None, status="error")                            # 隔天失敗一輪:不該立刻算「逾期後仍失敗」
        self.assertEqual(h.outage_days, None)

    def test_sources_without_a_raw_fingerprint_or_outside_the_category_are_unchanged(self):
        self.state = {"lastKept": {"news_x": (self.NOW - timedelta(days=6)).isoformat()}}
        h, stale = self.observe(0, None)                                        # 沒回報原始指紋:照舊(保留時鐘、5 天)
        self.assertEqual((h.stale_days, h.stale_reason, stale), (6, None, [{"key": "news_x", "staleDays": 6, "threshold": 5}]))
        self.assertNotIn("news_x", self.state.get("sourceRaw", {}))
        self.state = {"lastKept": {"news_x": (self.NOW - timedelta(days=15)).isoformat()}}
        h, _ = self.observe(0, ["a"], category="mirror_research")               # 不在名單的類別:原始指紋不影響
        self.assertEqual((h.stale_days, h.stale_reason), (15, None))
        self.assertNotIn("news_x", self.state.get("sourceRaw", {}))

    def test_the_days_reported_are_those_of_the_clock_that_tripped(self):
        self.state = {"lastKept": {"news_x": (self.NOW - timedelta(days=20)).isoformat()}}
        self.observe(0, ["a"])                                                  # 保留時鐘 20 天前,原始時鐘從今天起算
        h, stale = self.observe(6, ["a"])
        self.assertEqual((h.stale_days, h.stale_reason), (6, "raw"))            # 不是 26
        self.assertEqual(stale[0]["staleDays"], 6)
        h, _ = self.observe(7, None, status="error")
        self.assertEqual(h.outage_days, 7)                                      # 失敗的輪也看原始時鐘,不是 27

    def test_outage_needs_strictly_more_than_the_threshold(self):
        self.observe(0, ["a"])
        self.assertEqual(self.observe(5, None, status="error")[0].outage_days, None)
        self.assertEqual(self.observe(6, None, status="error")[0].outage_days, 6)

    def test_marks_from_an_earlier_call_are_cleared(self):
        h = sc.Health("news_x", "T1", "中", "en", "ok", items=0, category="filtered_news")
        h.raw_digest = sc.raw_digest(["a"])
        h.stale_reason, h.quiet_days = "raw", 12
        sc.update_stale(self.state, [h], self.NOW)
        self.assertEqual((h.stale_days, h.stale_reason, h.quiet_days), (None, None, None))

    def test_an_ok_round_without_a_fingerprint_ignores_an_existing_raw_clock(self):
        self.observe(0, ["a"], items=1)
        h, stale = self.observe(6, None, items=1, digest="other")              # 這輪沒回報原始指紋:只看保留時鐘(剛有新內容)
        self.assertEqual((h.stale_days, h.stale_reason, stale), (None, None, []))

    def test_an_unconfigured_source_drops_its_raw_clock(self):
        self.observe(0, ["a"])
        self.observe(1, None, status="unconfigured")
        self.assertNotIn("news_x", self.state["sourceRaw"])


if __name__ == "__main__":
    unittest.main()
