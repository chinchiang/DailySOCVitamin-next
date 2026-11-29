"""`epss` 富化:替帶 CVE 的項目查 FIRST EPSS(SPEC §4.2 T3、§7.1 第 8 步;M4 第 06 張)。關鍵來源。

全部用固定資料,不連外網。`tests/fixtures/epss/batch.json` 是 2026-11-29 以線上 85 個 CVE 查到的真實回應(取得 83 個)。
"""
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import epss, http_fetch, rules_table as rt, source_contract as sc  # noqa: E402

UTC = timezone.utc
REAL = (ROOT / "tests" / "fixtures" / "epss" / "batch.json").read_bytes()
REAL_ROWS = json.loads(REAL)["data"]
NOW = datetime(2026, 11, 29, 5, 0, tzinfo=UTC)


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status = body, status


def reply(*rows):
    return json.dumps({"status": "OK", "status-code": 200, "total": len(rows), "data": list(rows)}).encode("utf-8")


def row(cve, score="0.123450000", date="2026-11-28"):
    return {"cve": cve, "epss": score, "percentile": "0.5", "date": date}


def asked(url):
    return parse_qs(urlsplit(url).query)["cve"][0].split(",")


def answering(score="0.123450000", calls=None, failing=()):
    """`fetch`:每個被問到的 CVE 都回一列;第 `failing` 批(從 0 起算)拋連線失敗。"""
    state = {"n": 0}

    def fetch(url, **kw):
        n, state["n"] = state["n"], state["n"] + 1
        if calls is not None:
            calls.append((url, kw))
        if n in failing:
            raise http_fetch.FetchError("network", "連線失敗")
        return Resp(reply(*(row(c, score) for c in asked(url))))
    return fetch


def fixed(body, calls=None):
    def fetch(url, **kw):
        if calls is not None:
            calls.append((url, kw))
        if isinstance(body, Exception):
            raise body
        return Resp(body)
    return fetch


def item(cve=None, **extra):
    return {"id": f"x-{cve}", "title": "t", **({"cve": cve} if cve else {}), **extra}


def one_round(items, fetch, *, sleeps=None, mono=None, previous=None):
    run = sc.Run(**({"monotonic": mono} if mono else {}))
    sleep = (lambda seconds: sleeps.append(seconds)) if sleeps is not None else (lambda seconds: None)
    got = run.collect(epss.SPEC, lambda ctx: epss.enrich(ctx, fetch, items, now=NOW, sleep=sleep, previous=previous))
    return run.health["epss"], got


class SpecTest(unittest.TestCase):
    def test_the_coverage_floor_comes_from_the_rules_table(self):
        self.assertEqual((rt.PARAMS["epssMinCoverage"], epss.MIN_COVERAGE), (0.5, 0.5))

    def test_epss_is_a_critical_source_with_its_own_budget(self):
        self.assertEqual((epss.SPEC.key, epss.SPEC.tier), ("epss", 3))
        self.assertIn("epss", sc.CRITICAL_SOURCES)
        self.assertEqual(sc.source_budget_sec("epss"), 90)
        self.assertEqual((epss.BATCH_SIZE, epss.BATCH_INTERVAL_SEC), (100, 1))


class RealReplyTest(unittest.TestCase):
    def test_the_real_reply_fills_scores_dates_and_the_source(self):
        cves = [r["cve"] for r in REAL_ROWS] + ["CVE-2026-120705", "CVE-2026-129243"]          # 後兩個是真實回應裡沒有的(剛發布)
        items = [item(c) for c in cves]
        health, got = one_round(items, fixed(REAL))
        self.assertEqual((health.status, health.raw, len(got), health.notes), ("ok", 85, 83, []))
        first = items[0]
        self.assertEqual(first["epss"], round(float(REAL_ROWS[0]["epss"]), 4))
        self.assertEqual(first["epssMeta"], {"scoreDate": "2026-11-28", "modelVersion": "未取得", "source": "FIRST EPSS API"})
        self.assertTrue(all("epss" not in i and "epssMeta" not in i for i in items[-2:]), "查不到的留空,不是 0")
        self.assertTrue(all(0 <= i["epss"] <= 1 for i in items[:-2]))


class QueryTest(unittest.TestCase):
    def test_every_cve_is_asked_once_whatever_the_case_and_items_without_one_are_left_alone(self):
        calls = []
        items = [item("CVE-2026-0001"), item("cve-2026-0001"), item(), item("CVE-2026-0002"), item(cve=None), {"id": "y", "cve": 7}]
        health, _ = one_round(items, answering(calls=calls))
        [(url, _)] = calls
        self.assertTrue(url.startswith("https://api.first.org/data/v1/epss?cve="), url)
        self.assertEqual(asked(url), ["CVE-2026-0001", "CVE-2026-0002"])
        self.assertEqual(health.raw, 2)
        self.assertEqual([i.get("epss") for i in items], [0.1235, 0.1235, None, 0.1235, None, None])

    def test_no_cves_means_no_request(self):
        calls = []
        health, got = one_round([item(), item()], answering(calls=calls))
        self.assertEqual((health.status, got, calls, health.raw), ("ok", [], [], 0))

    def test_a_hundred_per_batch_with_a_second_between_batches(self):
        calls, sleeps = [], []
        items = [item(f"CVE-2026-{n:04d}") for n in range(250)]
        health, got = one_round(items, answering(calls=calls), sleeps=sleeps)
        self.assertEqual([len(asked(url)) for url, _ in calls], [100, 100, 50])
        self.assertEqual(sleeps, [1, 1])                                                        # 批與批之間;最後一批之後不等
        self.assertEqual((health.status, health.raw, len(got)), ("ok", 250, 250))
        self.assertTrue(all("epss" in i for i in items))


class ValueTest(unittest.TestCase):
    def values(self, *rows):
        items = [item("CVE-2026-0001"), item("CVE-2026-0002")]
        health, _ = one_round(items, fixed(reply(*rows)))
        return health, items

    def test_scores_are_rounded_to_four_places(self):
        _, items = self.values(row("CVE-2026-0001", "0.930345000"), row("CVE-2026-0002", 0.5))
        self.assertEqual([i["epss"] for i in items], [0.9303, 0.5])

    def test_a_row_without_a_date_is_dated_today(self):
        _, items = self.values({"cve": "CVE-2026-0001", "epss": "0.2"}, row("CVE-2026-0002", date=""))
        self.assertEqual([i["epssMeta"]["scoreDate"] for i in items], ["2026-11-29", "2026-11-29"])

    def test_only_a_plain_date_is_taken_as_the_score_date(self):
        _, items = self.values(row("CVE-2026-0001", date=" 2026-11-28 "), row("CVE-2026-0002", date="<b>yesterday</b>" * 50))
        self.assertEqual([i["epssMeta"]["scoreDate"] for i in items], ["2026-11-28", "2026-11-29"])

    def test_a_negative_score_is_a_bad_row(self):
        _, items = self.values(row("CVE-2026-0001", "-0.1"), row("CVE-2026-0002", "0"))
        self.assertEqual([i.get("epss") for i in items], [None, 0.0])

    def test_bad_rows_are_skipped_and_counted(self):
        health, items = self.values(row("CVE-2026-0001", "high"), row("CVE-2026-0001", "1.7"), row("CVE-2026-0001", True), None,
                                    {"epss": "0.3"}, row("CVE-2026-0002", "0.3"))
        self.assertEqual([i.get("epss") for i in items], [None, 0.3])
        self.assertTrue(any("5 筆" in n and "格式異常" in n for n in health.notes), health.notes)

    def test_a_row_for_a_cve_that_was_not_asked_is_ignored(self):
        items = [item("CVE-2026-0001"), item("CVE-2026-0002")]
        health, got = one_round(items, fixed(reply(row("CVE-1999-0001", "0.9"), row("cve-2026-0002", "0.4"))))
        self.assertEqual([i.get("epss") for i in items], [None, 0.4])
        self.assertEqual(got, [{"cve": "CVE-2026-0002", "epss": 0.4}])                          # 健康表的「取得」只算問過的


class MalformedCveTest(unittest.TestCase):
    """審查發現:項目的 `cve` 來自外部 feed。帶空白、逗號、`&`、`#` 的值拼進網址會讓整批失敗,或把別的參數帶進請求。"""

    def test_only_well_formed_cve_numbers_are_asked_and_the_rest_are_noted(self):
        calls = []
        bad = ["CVE 2026 0002", "CVE-2026-0002, CVE-2026-0003", "CVE-2026-0002&envelope=true", "CVE-2026-0001#frag", "CVE-2026-" + "9" * 9000,
               "CVE-2026-123", "GHSA-xxxx", "CVE-2026-０００１"]
        items = [item("CVE-2026-0001")] + [item(b) for b in bad]
        health, got = one_round(items, answering(calls=calls))
        self.assertEqual([asked(url) for url, _ in calls], [["CVE-2026-0001"]])
        self.assertEqual((health.status, health.raw, len(got)), ("ok", 1, 1))
        self.assertTrue(any("8 個" in n and "格式" in n for n in health.notes), health.notes)
        self.assertTrue(all("epss" not in i for i in items[1:]))


class CarryOverTest(unittest.TestCase):
    """審查發現:查詢失敗的那一輪,靠 EPSS 撐住 P2 的卡會整批假降級、下一輪再假升級。
    本輪**沒查成**的 CVE(整體失敗、該批失敗、該批沒輪到)沿用上一輪的分數(`scoreDate` 看得出是舊的);
    FIRST **有回應但沒有**該 CVE 時才留空。"""

    PREVIOUS = {"CVE-2026-0001": {"epss": 0.61, "epssMeta": {"scoreDate": "2026-11-27", "modelVersion": "未取得", "source": "FIRST EPSS API"}}}

    def test_a_total_failure_keeps_the_previous_scores_and_still_fails_the_source(self):
        items = [item("cve-2026-0001"), item("CVE-2026-0002")]
        health, got = one_round(items, fixed(http_fetch.FetchError("network", "x")), previous=self.PREVIOUS)
        self.assertEqual((health.status, got), ("error", []))
        self.assertEqual((items[0]["epss"], items[0]["epssMeta"]["scoreDate"]), (0.61, "2026-11-27"))
        self.assertNotIn("epss", items[1])

    def test_a_failed_or_skipped_batch_keeps_the_previous_scores_of_its_cves(self):
        items = [item(f"CVE-2026-{n:04d}") for n in range(250)]
        previous = {"CVE-2026-0150": {"epss": 0.7, "epssMeta": {"scoreDate": "2026-11-27"}}, "CVE-2026-0005": {"epss": 0.9, "epssMeta": {"scoreDate": "2026-11-27"}}}
        health, _ = one_round(items, answering(failing=(1,)), previous=previous)
        self.assertEqual((items[150]["epss"], items[150]["epssMeta"]), (0.7, {"scoreDate": "2026-11-27"}))   # 第 2 批失敗:沿用
        self.assertEqual(items[5]["epss"], 0.1235)                                              # 第 1 批查到了:用新的
        self.assertTrue(any("沿用上一輪" in n and "1 個" in n for n in health.notes), health.notes)

    def test_a_cve_that_first_answered_without_is_left_empty(self):
        items = [item("CVE-2026-0001"), item("CVE-2026-0002")]
        _, _ = one_round(items, fixed(reply(row("CVE-2026-0002", "0.2"))), previous=self.PREVIOUS)
        self.assertNotIn("epss", items[0])

    def test_a_batch_that_was_never_reached_keeps_the_previous_scores_too(self):
        clock = {"t": 0.0}

        def slow(url, **kw):
            clock["t"] += 100
            return Resp(reply(*(row(c) for c in asked(url))))
        items = [item(f"CVE-2026-{n:04d}") for n in range(150)]
        previous = {"CVE-2026-0120": {"epss": 0.8, "epssMeta": {"scoreDate": "2026-11-27"}}}
        health, _ = one_round(items, slow, mono=lambda: clock["t"], previous=previous)
        self.assertEqual((items[120]["epss"], items[0]["epss"]), (0.8, 0.1235))                 # 第 2 批沒輪到:沿用

    def test_previous_scores_are_read_from_last_rounds_items(self):
        meta = {"scoreDate": "2026-11-27", "modelVersion": "未取得", "source": "FIRST EPSS API"}
        last = [{"cve": "cve-2026-0001", "epss": 0.61, "epssMeta": meta}, {"cve": "CVE-2026-0002", "epss": "high", "epssMeta": meta},
                {"cve": "CVE-2026-0003", "epss": 0.3}, {"cve": "CVE-2026-0004", "epss": True, "epssMeta": meta},
                {"cve": "CVE-2026-0005", "epss": 1.5, "epssMeta": meta}, {"cve": "not a cve", "epss": 0.5, "epssMeta": meta}, {"title": "x"}, None]
        self.assertEqual(epss.previous_scores(last), {"CVE-2026-0001": {"epss": 0.61, "epssMeta": meta}})

    def test_previous_values_that_are_not_scores_are_ignored(self):
        items = [item("CVE-2026-0001")]
        one_round(items, fixed(http_fetch.FetchError("network", "x")), previous={"CVE-2026-0001": {"epss": "high", "epssMeta": "x"}})
        self.assertNotIn("epss", items[0])


class CoverageTest(unittest.TestCase):
    def cover(self, got, of):
        items = [item(f"CVE-2026-{n:04d}") for n in range(of)]
        return one_round(items, fixed(reply(*(row(f"CVE-2026-{n:04d}") for n in range(got)))))

    def test_under_half_coverage_is_flagged(self):                                              # SPEC §4.2:EPSS_MIN_COVERAGE
        health, _ = self.cover(4, 10)
        self.assertEqual(health.status, "ok")
        self.assertTrue(any("4/10" in n and "40%" in n and "覆蓋率" in n for n in health.notes), health.notes)

    def test_exactly_half_is_not_flagged(self):
        health, _ = self.cover(5, 10)
        self.assertEqual(health.notes, [])


class FailureTest(unittest.TestCase):
    def test_one_failed_batch_keeps_the_others_and_is_flagged(self):
        items = [item(f"CVE-2026-{n:04d}") for n in range(250)]
        health, got = one_round(items, answering(failing=(1,)))
        self.assertEqual((health.status, len(got)), ("ok", 150))
        self.assertEqual(sum("epss" in i for i in items), 150)
        self.assertTrue(any("1/3 批" in n and "失敗" in n for n in health.notes), health.notes)

    def test_every_batch_failing_fails_the_source_and_leaves_items_alone(self):                # AC-S02
        items = [item(f"CVE-2026-{n:04d}") for n in range(150)]
        health, got = one_round(items, answering(failing=(0, 1)))
        self.assertEqual((health.status, got), ("error", []))
        self.assertIn("2 批", health.error)
        self.assertFalse(any("epss" in i for i in items))

    def test_a_reply_that_is_not_the_expected_shape_fails_the_source(self):
        for body in (b"not json", b"<!DOCTYPE html><html></html>", b"[]", json.dumps({"status": "OK"}).encode(),
                     json.dumps({"data": {}}).encode()):
            health, got = one_round([item("CVE-2026-0001")], fixed(body))
            self.assertEqual((health.status, got), ("error", []), body)

    def test_rows_that_are_all_unreadable_fail_the_source(self):
        """有回資料列、卻沒有一列讀得懂(欄位改名):不得以「覆蓋率低」的 ok 呈現。"""
        health, got = one_round([item("CVE-2026-0001")], fixed(reply({"cveId": "CVE-2026-0001", "score": "0.3"})))
        self.assertEqual((health.status, got), ("error", []))

    def test_an_empty_reply_is_low_coverage_not_a_failure(self):
        health, got = one_round([item("CVE-2026-0001")], fixed(reply()))
        self.assertEqual((health.status, got), ("ok", []))
        self.assertTrue(any("0/1" in n for n in health.notes), health.notes)

    def test_batches_past_the_budget_are_left_out_and_flagged(self):
        clock = {"t": 0.0}

        def slow(url, **kw):
            clock["t"] += 50
            return Resp(reply(*(row(c) for c in asked(url))))
        items = [item(f"CVE-2026-{n:04d}") for n in range(350)]
        health, got = one_round(items, slow, mono=lambda: clock["t"])
        self.assertEqual((health.status, len(got)), ("ok", 200))                                # 90 秒只夠兩批
        self.assertTrue(any("2/4 批未查詢" in n and "預算" in n for n in health.notes), health.notes)

    def test_every_attempted_batch_failing_is_a_failure_even_when_others_were_skipped(self):
        clock = {"t": 0.0}

        def slow_fail(url, **kw):
            clock["t"] += 100
            raise http_fetch.FetchError("timeout", "x")
        health, got = one_round([item(f"CVE-2026-{n:04d}") for n in range(250)], slow_fail, mono=lambda: clock["t"])
        self.assertEqual((health.status, got), ("error", []))

    def test_the_http_status_is_recorded(self):
        health, _ = one_round([item("CVE-2026-0001")], answering())
        self.assertEqual(health.http, 200)

    def test_each_request_is_bounded_by_the_budget(self):
        calls = []
        one_round([item("CVE-2026-0001")], answering(calls=calls))
        self.assertEqual([kw["timeout"] for _, kw in calls], [30])
        with mock.patch.dict(sc.SOURCE_BUDGET_SEC, {"epss": 10}):
            calls.clear()
            one_round([item("CVE-2026-0001")], answering(calls=calls))
        self.assertLessEqual(calls[0][1]["timeout"], 11)


if __name__ == "__main__":
    unittest.main()
