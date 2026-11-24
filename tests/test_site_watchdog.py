"""站台過期看門狗的判定 collector/site_watchdog.py(M3 第 02 張;SPEC §11、R-3、INV-54;AC-O05、AC-O07、AC-G06)。

判準是**公開站台**上 `latest.json` 的 `generatedAt`,不是流程有沒有跑。判定是純函式,時鐘由參數給;
取資料的函式由外面注入,測試不連網(INV-53)。門檻取自 `rules_table.PARAMS["siteStaleHours"]`,
這裡另外寫死 18(SPEC §11、INV-54「超過 18 小時須告警」),兩邊不一致時測試變紅。
"""
import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone

from collector import rules_table as rt
from collector import site_watchdog as wd

NOW = datetime(2026, 11, 24, 12, 0, 0, tzinfo=timezone.utc)
URL = "https://example.github.io/site/data/latest.json"
SPEC_STALE_HOURS = 18


def body(generated_at):
    return json.dumps({"generatedAt": generated_at, "items": []})


def at(delta):
    return (NOW - delta).isoformat()


class ThresholdTest(unittest.TestCase):
    """AC-O05:公開站台超過 18 小時沒有新資料 → 開單。"""

    def test_the_threshold_is_the_one_in_the_spec(self):
        self.assertEqual(rt.PARAMS["siteStaleHours"], SPEC_STALE_HOURS)

    def test_just_under_the_threshold_is_healthy(self):
        state, detail = wd.decide(body(at(timedelta(hours=17, minutes=59))), None, NOW)
        self.assertEqual(state, "healthy")
        self.assertIn("generatedAt", detail)

    def test_exactly_at_the_threshold_is_still_healthy(self):
        self.assertEqual(wd.decide(body(at(timedelta(hours=SPEC_STALE_HOURS))), None, NOW)[0], "healthy")

    def test_one_second_over_the_threshold_is_stale(self):
        stamp = at(timedelta(hours=SPEC_STALE_HOURS, seconds=1))
        state, detail = wd.decide(body(stamp), None, NOW)
        self.assertEqual(state, "failing")
        self.assertIn("超過 18 小時", detail)
        self.assertIn(stamp, detail)

    def test_the_age_is_reported_in_hours(self):
        _, detail = wd.decide(body(at(timedelta(hours=30, minutes=30))), None, NOW)
        self.assertIn("已 30.5 小時", detail)

    def test_offsets_are_converted_not_ignored(self):
        """臺北時間 01:00(+08:00)是 UTC 前一天 17:00:距 NOW 19 小時,過期;同一個鐘點寫成 Z 則是 11 小時,新鮮。"""
        self.assertEqual(wd.decide(body("2026-11-24T01:00:00+08:00"), None, NOW)[0], "failing")
        self.assertEqual(wd.decide(body("2026-11-24T01:00:00Z"), None, NOW)[0], "healthy")

    def test_a_small_clock_skew_into_the_future_is_still_fresh(self):
        self.assertEqual(wd.decide(body(at(timedelta(minutes=-59))), None, NOW)[0], "healthy")
        self.assertEqual(wd.decide(body(at(timedelta(hours=-1))), None, NOW)[0], "healthy")

    def test_a_timestamp_well_in_the_future_cannot_keep_the_site_fresh_forever(self):
        """寫錯的未來時間(例如 9999 年)若算新鮮,站台再怎麼停更都不會告警。"""
        for stamp in (at(timedelta(hours=-1, seconds=-1)), "9999-12-31T23:59:59-14:00"):
            with self.subTest(stamp=stamp):
                state, detail = wd.decide(body(stamp), None, NOW)
                self.assertEqual(state, "failing")
                self.assertIn("在未來", detail)


class UnreadableTest(unittest.TestCase):
    """讀不到就是無法確認新鮮度:一律開單並寫明原因,不拋例外。"""

    def failing(self, text, error=None):
        state, detail = wd.decide(text, error, NOW)
        self.assertEqual(state, "failing")
        return detail

    def test_a_fetch_error_is_reported_with_its_reason(self):
        self.assertIn("HTTP 404", self.failing(None, "HTTP 404"))

    def test_a_fetch_error_wins_over_any_body(self):
        self.assertIn("逾時", self.failing(body(at(timedelta(hours=1))), "逾時"))

    def test_bodies_that_are_not_a_json_object(self):
        for text, words in (("", "不是 JSON"), ("<html>404</html>", "不是 JSON"), ("[1, 2]", "不是物件"),
                            ("null", "不是物件"), ('"x"', "不是物件")):
            with self.subTest(text=text):
                self.assertIn(words, self.failing(text))

    def test_a_missing_or_wrongly_typed_timestamp(self):
        for value in ({}, {"generatedAt": None}, {"generatedAt": 1732449600}, {"generatedAt": ""}):
            with self.subTest(value=value):
                self.assertIn("缺少 generatedAt", self.failing(json.dumps(value)))

    def test_a_timestamp_that_cannot_be_parsed(self):
        self.assertIn("無法解析", self.failing(body("昨天下午")))

    def test_a_timestamp_without_a_zone_cannot_be_compared(self):
        detail = self.failing(body("2026-11-24T08:00:00"))
        self.assertIn("不帶時區", detail)
        self.assertIn("2026-11-24T08:00:00", detail)

    def test_json_nested_too_deep_to_parse_is_just_not_json(self):
        self.assertIn("不是 JSON", self.failing("[" * 200000))

    def test_an_oversized_timestamp_is_cut_before_it_reaches_the_issue(self):
        detail = self.failing(body("9" * 5000))
        self.assertLess(len(detail), 200)

    def test_no_body_and_no_error_is_still_a_failure(self):
        self.assertIn("不是 JSON", self.failing(None))


class ReadSiteTest(unittest.TestCase):
    """取資料的包裝:回傳 (內容, 錯誤說明),兩者恰有一個不是 None;任何例外都轉成錯誤說明。"""

    class Reply:
        """比照 collector.http_fetch.Response:內容在 `body`(位元組)。"""

        def __init__(self, text):
            self.body = text.encode("utf-8")

    def test_the_body_is_returned_and_the_url_gets_a_cache_buster(self):
        seen = []

        def fetch(url, **kwargs):
            seen.append((url, kwargs))
            return self.Reply("{}")

        self.assertEqual(wd.read_site(URL, fetch=fetch, now=NOW), ("{}", None))
        [(url, kwargs)] = seen
        self.assertEqual(url, f"{URL}?cb={int(NOW.timestamp())}")
        self.assertEqual(kwargs.get("expect"), "json")
        # 最壞情況的抓取時間要遠小於 job 的 5 分鐘逾時,否則站台連不上時 job 會被取消而開不了單
        self.assertLessEqual(kwargs["timeout"], 10)
        self.assertLessEqual(kwargs["retries"], 1)

    def test_the_real_response_type_is_understood(self):
        from collector.http_fetch import Response
        reply = Response("u", 200, {}, "{\"generatedAt\": \"時間\"}".encode("utf-8"), "default")
        self.assertEqual(wd.read_site(URL, fetch=lambda url, **kw: reply, now=NOW), ('{"generatedAt": "時間"}', None))

    def test_bytes_that_are_not_utf8_do_not_crash(self):
        from collector.http_fetch import Response
        text, error = wd.read_site(URL, fetch=lambda url, **kw: Response("u", 200, {}, b"\xff\xfe{", "default"), now=NOW)
        self.assertIsNone(error)
        self.assertEqual(wd.decide(text, error, NOW)[0], "failing")

    def test_an_existing_query_string_is_extended_not_replaced(self):
        seen = []
        wd.read_site(URL + "?v=1", fetch=lambda url, **kw: seen.append(url) or self.Reply("{}"), now=NOW)
        self.assertEqual(seen, [f"{URL}?v=1&cb={int(NOW.timestamp())}"])

    def test_only_https_is_accepted_and_nothing_is_fetched_otherwise(self):
        calls = []
        for url in ("http://example.github.io/data/latest.json", "file:///etc/passwd", "", "example.github.io/x"):
            with self.subTest(url=url):
                text, error = wd.read_site(url, fetch=lambda *a, **k: calls.append(a), now=NOW)
                self.assertIsNone(text)
                self.assertIn("https", error)
        self.assertEqual(calls, [])

    def test_a_fetch_exception_becomes_an_error_text(self):
        def boom(url, **kwargs):
            raise OSError("connection reset")

        text, error = wd.read_site(URL, fetch=boom, now=NOW)
        self.assertIsNone(text)
        self.assertIn("connection reset", error)


class MainTest(unittest.TestCase):
    def run_main(self, env, text=None, error=None):
        out = io.StringIO()
        with redirect_stdout(out):
            code = wd.main(env, read=lambda url, **kw: (text, error), now=NOW)
        return code, dict(line.split("=", 1) for line in out.getvalue().splitlines())

    def test_a_fresh_site_prints_healthy(self):
        code, out = self.run_main({"SITE_URL": URL}, text=body(at(timedelta(hours=3))))
        self.assertEqual((code, out["state"]), (0, "healthy"))
        self.assertEqual(set(out), {"state", "detail"})

    def test_a_stale_site_prints_failing_and_names_the_url(self):
        code, out = self.run_main({"SITE_URL": URL}, text=body(at(timedelta(hours=40))))
        self.assertEqual((code, out["state"]), (0, "failing"))
        self.assertIn(URL, out["detail"])

    def test_the_url_is_passed_to_the_reader(self):
        seen = []
        with redirect_stdout(io.StringIO()):
            wd.main({"SITE_URL": f"  {URL}\n"}, read=lambda url, **kw: seen.append(url) or ("{}", None), now=NOW)
        self.assertEqual(seen, [URL])

    def test_a_missing_url_alerts_without_reading(self):
        calls = []
        out = io.StringIO()
        with redirect_stdout(out):
            code = wd.main({}, read=lambda url, **kw: calls.append(url) or (None, None), now=NOW)
        self.assertEqual(code, 0)
        self.assertIn("state=failing", out.getvalue())
        self.assertIn("SITE_URL", out.getvalue())
        self.assertEqual(calls, [])

    def test_an_internal_error_still_prints_failing(self):
        def broken(url, **kw):
            raise RuntimeError("boom")

        out = io.StringIO()
        with redirect_stdout(out):
            code = wd.main({"SITE_URL": URL}, read=broken, now=NOW)
        self.assertEqual(code, 0)
        self.assertIn("state=failing", out.getvalue())
        self.assertIn("RuntimeError", out.getvalue())

    def test_a_value_that_cannot_be_encoded_does_not_break_the_output(self):
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with redirect_stdout(out):
            code = wd.main({"SITE_URL": URL}, read=lambda url, **kw: (json.dumps({"generatedAt": "\ud800"}), None), now=NOW)
            out.flush()
        self.assertEqual(code, 0)
        self.assertIn(b"state=failing", out.buffer.getvalue())

    def test_a_newline_in_the_site_content_cannot_add_an_output_line(self):
        _, out = self.run_main({"SITE_URL": URL}, text=body("x\nstate=healthy"))
        self.assertEqual(out["state"], "failing")
        self.assertEqual(set(out), {"state", "detail"})


if __name__ == "__main__":
    unittest.main()
