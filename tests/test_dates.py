"""日期解析(SPEC S-9、AC-Z04)。"""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import dates  # noqa: E402
from collector.dates import LUXEMBOURG, UTC, parse_date, parse_date_detail  # noqa: E402

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def u(*a):
    return datetime(*a, tzinfo=UTC)


class FormatsTest(unittest.TestCase):
    CASES = [
        ("Sun, 01 Nov 2026 10:00:00 GMT", u(2026, 11, 1, 10)),
        ("Sun, 01 Nov 2026 10:00:00 +0800", u(2026, 11, 1, 2)),
        ("Sun, 01 Nov 2026 10:00:00 -0500", u(2026, 11, 1, 15)),
        ("Sun, 1 Nov 2026 10:00 PST", u(2026, 11, 1, 18)),
        ("01 Nov 26 10:00:00 GMT", u(2026, 11, 1, 10)),
        ("Mon, 01 Nov 2026 10:00:00 +0000 (UTC)", u(2026, 11, 1, 10)),
        ("2026-11-01 10:00:00 -0000", u(2026, 11, 1, 10)),
        ("2026-11-01T10:00:00Z", u(2026, 11, 1, 10)),
        ("2026-11-01T10:00:00+08:00", u(2026, 11, 1, 2)),
        ("2026-11-01T10:00:00.123456+00:00", datetime(2026, 11, 1, 10, 0, 0, 123456, tzinfo=UTC)),
        ("2026-11-01", u(2026, 11, 1)),
        ("20261101T100000Z", u(2026, 11, 1, 10)),
        ("2026-11-01 10:30 PM", u(2026, 11, 1, 22, 30)),
        ("2026-11-01 12:05 AM", u(2026, 11, 1, 0, 5)),
        ("2026-11-01 12:05 PM", u(2026, 11, 1, 12, 5)),
        ("Nov 1, 2026, 10:30 PM EST", u(2026, 11, 2, 3, 30)),
        ("Nov 1, 2026 10:30 p.m. EST", u(2026, 11, 2, 3, 30)),
        ("November 1, 2026 10:30:15PM UTC", u(2026, 11, 1, 22, 30, 15)),
        ("11/01/2026 10:30 PM", u(2026, 11, 1, 22, 30)),
        ("11/01/2026", u(2026, 11, 1)),
        ("1 November 2026 22:30:00 CEST", u(2026, 11, 1, 20, 30)),
        ("2026-11-01 10:00:00 UTC+8", u(2026, 11, 1, 2)),
        ("2026-11-01 10:00:00 GMT-0530", u(2026, 11, 1, 15, 30)),
        ("1 Nov 2026 10:00 JST", u(2026, 11, 1, 1)),
        ("  Sun,   01 Nov 2026   10:00:00   GMT  ", u(2026, 11, 1, 10)),
        ("1793000000", u(2026, 10, 26, 7, 33, 20)),
        ("1793000000000", u(2026, 10, 26, 7, 33, 20)),
        (1793000000, u(2026, 10, 26, 7, 33, 20)),
        (1793000000000, u(2026, 10, 26, 7, 33, 20)),
    ]

    def test_every_format_gives_aware_utc(self):
        for text, expected in self.CASES:
            with self.subTest(text=text):
                got = parse_date(text, now=NOW)
                self.assertEqual(got, expected)
                self.assertIsNotNone(got.tzinfo)
                self.assertEqual(got.utcoffset(), timedelta(0))

    def test_cst_default_is_us_central_and_overridable(self):
        self.assertEqual(parse_date("2026-11-01 10:00 CST", now=NOW), u(2026, 11, 1, 16))
        self.assertEqual(parse_date("2026-11-01 10:00 CST", now=NOW, tz_abbreviations={"cst": 480}),
                         u(2026, 11, 1, 2))


class NoDateTest(unittest.TestCase):
    def test_unparseable_is_none_with_reason_never_now(self):
        for bad in ["garbage", "10:30pm", "2026-13-45", "Sun, 01 Nov 2026 10:00:00 XYZ", "2026-02-30",
                    "x" * 500, "1.2.3", "99999999999999", "0000-00-00", "1960-01-01", "2200-01-01",
                    "2026-11-01 10:00 +9999", "\x00", True, object(), [], {}]:
            with self.subTest(bad=repr(bad)[:30]):
                dt, reason = parse_date_detail(bad, now=NOW)
                self.assertIsNone(dt)
                self.assertIn(reason, ("unparseable",))

    def test_overlong_input_rejected_even_if_it_would_otherwise_parse(self):
        ok = "Sun, 01 Nov 2026 10:00:00 GMT"
        self.assertEqual(parse_date(ok + " (" + "c" * 100 + ")", now=NOW), u(2026, 11, 1, 10))
        self.assertIsNone(parse_date(ok + " (" + "c" * 300 + ")", now=NOW))

    def test_empty(self):
        for v in (None, "", "   "):
            self.assertEqual(parse_date_detail(v, now=NOW), (None, "empty"))

    def test_future_not_trusted(self):
        for v in ("2027-01-01", "Fri, 01 Jan 2027 00:00:00 GMT", 1893456000):
            with self.subTest(v=v):
                self.assertEqual(parse_date_detail(v, now=NOW), (None, "future"))
        self.assertIsNone(parse_date("2027-01-01", now=NOW))

    def test_future_tolerance_boundary(self):
        edge = NOW + timedelta(hours=1)
        self.assertEqual(parse_date(edge.isoformat(), now=NOW), edge)
        self.assertIsNone(parse_date((edge + timedelta(seconds=1)).isoformat(), now=NOW))
        self.assertEqual(parse_date((NOW + timedelta(hours=3)).isoformat(), now=NOW,
                                    future_tolerance=timedelta(hours=3)), NOW + timedelta(hours=3))

    def test_default_now_is_real_clock(self):
        self.assertIsNone(parse_date("2999-01-01"))
        self.assertIsNotNone(parse_date("2020-01-01"))


class NaiveTimezoneTest(unittest.TestCase):
    def test_naive_defaults_to_utc(self):
        self.assertEqual(parse_date("2026-11-01 10:00:00", now=NOW), u(2026, 11, 1, 10))

    def test_naive_with_given_zone(self):
        taipei = timezone(timedelta(hours=8))
        self.assertEqual(parse_date("2026-11-01 10:00:00", naive_tz=taipei, now=NOW), u(2026, 11, 1, 2))
        self.assertEqual(parse_date("11/01/2026 10:00 AM", naive_tz=taipei, now=NOW), u(2026, 11, 1, 2))

    def test_explicit_offset_beats_naive_tz(self):
        self.assertEqual(parse_date("2026-11-01T10:00:00Z", naive_tz=LUXEMBOURG, now=NOW), u(2026, 11, 1, 10))


class LuxembourgDstTest(unittest.TestCase):
    """RansomLook 以盧森堡時間;歐洲夏令時間切換日(2026-03-29、2026-10-25)。"""

    def lux(self, text):
        return parse_date(text, naive_tz=LUXEMBOURG, now=datetime(2030, 1, 1, tzinfo=UTC))

    def test_winter_is_utc_plus_1_summer_plus_2(self):
        self.assertEqual(self.lux("2026-01-15 12:00:00"), u(2026, 1, 15, 11))
        self.assertEqual(self.lux("2026-07-15 12:00:00"), u(2026, 7, 15, 10))

    def test_spring_forward_day_2026_03_29(self):
        self.assertEqual(self.lux("2026-03-28 12:00:00"), u(2026, 3, 28, 11))
        self.assertEqual(self.lux("2026-03-29 01:59:59"), u(2026, 3, 29, 0, 59, 59))    # 仍是 +1
        self.assertEqual(self.lux("2026-03-29 03:00:00"), u(2026, 3, 29, 1))            # 已是 +2
        self.assertEqual(self.lux("2026-03-29 12:00:00"), u(2026, 3, 29, 10))
        self.assertEqual(self.lux("2026-03-30 12:00:00"), u(2026, 3, 30, 10))

    def test_spring_gap_hour_and_exact_boundaries(self):
        # 02:00–03:00 在春季切換日不存在,一律視為夏令時間(+2);恰好 02:00:00 已是夏令時間
        self.assertEqual(self.lux("2026-03-29 02:00:00"), u(2026, 3, 29, 0))
        self.assertEqual(self.lux("2026-03-29 02:30:00"), u(2026, 3, 29, 0, 30))
        self.assertEqual(self.lux("2026-03-29 01:59:59"), u(2026, 3, 29, 0, 59, 59))

    def test_fall_back_day_2026_10_25(self):
        self.assertEqual(self.lux("2026-10-24 12:00:00"), u(2026, 10, 24, 10))
        self.assertEqual(self.lux("2026-10-25 01:59:59"), u(2026, 10, 24, 23, 59, 59))  # 夏令 +2
        self.assertEqual(self.lux("2026-10-25 03:00:00"), u(2026, 10, 25, 2))           # 冬令 +1
        self.assertEqual(self.lux("2026-10-25 12:00:00"), u(2026, 10, 25, 11))

    def test_ambiguous_hour_uses_fold(self):
        first = datetime(2026, 10, 25, 2, 30, tzinfo=LUXEMBOURG)           # fold=0 → 夏令時間
        second = datetime(2026, 10, 25, 2, 30, fold=1, tzinfo=LUXEMBOURG)  # fold=1 → 標準時間
        self.assertEqual(first.astimezone(UTC), u(2026, 10, 25, 0, 30))
        self.assertEqual(second.astimezone(UTC), u(2026, 10, 25, 1, 30))
        self.assertEqual(self.lux("2026-10-25 02:30:00"), u(2026, 10, 25, 0, 30))   # 解析結果固定取 fold=0
        self.assertEqual(self.lux("2026-10-25 02:00:00"), u(2026, 10, 25, 0))       # 重複時段的起點仍是夏令
        self.assertEqual(self.lux("2026-10-25 02:59:59"), u(2026, 10, 25, 0, 59, 59))
        self.assertEqual(datetime(2026, 10, 25, 2, 0, fold=1, tzinfo=LUXEMBOURG).astimezone(UTC), u(2026, 10, 25, 1))

    def test_boundary_years_follow_last_sunday_rule(self):
        # 2027:3/28 與 10/31;2024:3/31 與 10/27
        for (y, m, d, h, expect_h) in [(2027, 3, 28, 3, 1), (2027, 3, 28, 1, 0), (2027, 10, 31, 3, 2),
                                       (2027, 10, 31, 1, -1), (2024, 3, 31, 3, 1), (2024, 10, 27, 3, 2)]:
            with self.subTest(y=y, m=m, d=d, h=h):
                got = parse_date(f"{y}-{m:02d}-{d:02d} {h:02d}:00:00", naive_tz=LUXEMBOURG,
                                 now=datetime(2030, 1, 1, tzinfo=UTC))
                self.assertEqual(got, datetime(y, m, d, expect_h if expect_h >= 0 else 0, 0, tzinfo=UTC)
                                 + (timedelta(days=-1, hours=23) if expect_h < 0 else timedelta(0)))

    def test_tz_metadata(self):
        self.assertEqual(LUXEMBOURG.tzname(None), "Europe/Luxembourg")
        self.assertEqual(LUXEMBOURG.dst(None), timedelta(0))


class OutputHelpersTest(unittest.TestCase):
    def test_iso_and_taipei(self):
        dt = u(2026, 11, 1, 16, 30)
        self.assertEqual(dates.to_iso(dt), "2026-11-01T16:30:00+00:00")
        self.assertEqual(dates.to_taipei(dt).isoformat(), "2026-11-02T00:30:00+08:00")
        for fn in (dates.to_iso, dates.to_taipei):
            with self.assertRaises(ValueError):
                fn(datetime(2026, 1, 1))


if __name__ == "__main__":
    unittest.main()
