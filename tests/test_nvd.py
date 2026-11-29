"""來源 `nvd`:NVD 重大漏洞(SPEC §4.2 T1、§4.3;M4 第 05 張)。關鍵來源。

全部用固定資料,不連外網。`tests/fixtures/nvd/cves-slice.json` 取自 2026-11-29 的真實回應(近 3 天 874 筆)裁出的 25 筆,
保留 API 的順序(發布時間由舊到新):CVSS ≥ 9 的 15 筆(其中 7 筆命中邊界設備關鍵字)、低於 9 的、沒有分數的、被駁回的。
"""
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import confirmations as cf, http_fetch, judge_chain, judgment as jd, nvd  # noqa: E402
from collector import rules_table as rt, source_contract as sc  # noqa: E402
from collector.ids import make_id  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

UTC = timezone.utc
SLICE = (ROOT / "tests" / "fixtures" / "nvd" / "cves-slice.json").read_bytes()
NOW = datetime(2026, 11, 29, 5, 0, tzinfo=UTC)
WATCHLIST = Watchlist.load()
EDGE = "A flaw in the SSL VPN firewall allows remote code execution."


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status = body, status


def cve(n, *, score=9.8, published="2026-11-28T10:00:00.000", text=EDGE, metric="cvssMetricV31", status="Received"):
    """最小的合成紀錄(欄位位置與真實回應相同)。"""
    metrics = {metric: [{"type": "Primary", "cvssData": {"baseScore": score}}]} if score is not None else {}
    return {"cve": {"id": f"CVE-2026-{n:04d}", "published": published, "vulnStatus": status,
                    "descriptions": [{"lang": "es", "value": "texto"}, {"lang": "en", "value": text}], "metrics": metrics}}


def page(rows, total=None):
    return json.dumps({"resultsPerPage": len(rows), "startIndex": 0, "totalResults": len(rows) if total is None else total,
                       "vulnerabilities": rows}).encode("utf-8")


def start_index(url):
    return int(parse_qs(urlsplit(url).query).get("startIndex", ["0"])[0])


def paged(pages, calls=None):
    """`fetch`:依網址的 `startIndex` 回應 `pages[startIndex]`;值是例外就拋出。"""
    def fetch(url, **kw):
        if calls is not None:
            calls.append((url, kw))
        v = pages[start_index(url)]
        if isinstance(v, Exception):
            raise v
        return Resp(v)
    return fetch


def one_round(pages, now=NOW, *, environ=None, calls=None, sleeps=None, mono=None, budget=None):
    environ = {} if environ is None else environ
    run = sc.Run(**({"monotonic": mono} if mono else {}), **({"budget_sec": budget} if budget else {}))
    sleep = (lambda seconds: sleeps.append(seconds)) if sleeps is not None else (lambda seconds: None)
    items = run.collect(nvd.SPEC, lambda ctx: nvd.collect(ctx, paged(pages, calls), now, WATCHLIST, environ=environ, sleep=sleep),
                        secrets=nvd.secrets(environ))
    return run.health["nvd"], items


def listed(items):
    return [i for i in items if "summary" not in i["tags"]]


def summary_of(items):
    [card] = [i for i in items if "summary" in i["tags"]]
    return card


class SpecTest(unittest.TestCase):
    def test_window_and_cap_come_from_the_rules_table(self):
        self.assertEqual((rt.PARAMS["nvdWindowDays"], rt.PARAMS["nvdCap"]), (3, 10))
        self.assertEqual((nvd.WINDOW_DAYS, nvd.CAP, nvd.CRITICAL), (3, 10, rt.PARAMS["cvssCritical"]))

    def test_nvd_is_a_tier_one_critical_source(self):
        self.assertEqual((nvd.SPEC.key, nvd.SPEC.tier), ("nvd", 1))
        self.assertIn("nvd", sc.CRITICAL_SOURCES)

    def test_paging_limits_follow_the_spec(self):                                               # SPEC §4.2
        self.assertEqual((nvd.PAGE_SIZE, nvd.MAX_EXTRA_PAGES, nvd.INTERVAL_SEC, nvd.KEYED_INTERVAL_SEC), (2000, 4, 6, 0.6))


class RealSliceTest(unittest.TestCase):
    def test_the_edge_device_criticals_are_listed_and_the_rest_are_counted(self):
        health, items = one_round({0: SLICE})
        self.assertEqual((health.status, len(listed(items)), health.raw, health.truncated), ("ok", 7, 25, None))
        self.assertEqual(summary_of(items)["title"], "NVD:近 3 日新增 15 筆 CVSS≥9.0 重大漏洞")

    def test_the_listed_items_are_newest_first(self):
        _, items = one_round({0: SLICE})
        dates_ = [i["date"] for i in listed(items)]
        self.assertEqual(dates_, sorted(dates_, reverse=True))
        self.assertEqual(listed(items)[0]["cve"], "CVE-2026-135279")

    def test_an_item_carries_the_legacy_id_the_score_and_the_description(self):
        _, items = one_round({0: SLICE})
        item = next(i for i in items if i.get("cve") == "CVE-2026-123903")
        url = "https://nvd.nist.gov/vuln/detail/CVE-2026-123903"
        self.assertEqual(item["id"], make_id("nvd", "CVE-2026-123903"))
        self.assertEqual((item["title"], item["url"], item["tier"], item["sourceKey"], item["tags"], item["cvss"], item["dateInferred"]),
                         ("CVE-2026-123903 — CVSS 9.8 重大漏洞", url, 1, "nvd", ["vuln"], 9.8, False))
        self.assertEqual(item["sources"], [{"name": "NVD", "url": url}])
        self.assertTrue(item["summary"].startswith("VMware vCenter contains an authentication bypass"), item["summary"])
        self.assertTrue(item["date"].startswith("2026-11-2") and item["date"].endswith("+00:00"), item["date"])

    def test_the_summary_card_is_one_per_taipei_day(self):
        """擁有者 2026-11-29 裁示:每天一張,照舊系統(id 含臺北的日期)。"""
        _, items = one_round({0: SLICE})
        card = summary_of(items)
        self.assertEqual(card["id"], make_id("nvd-summary", "2026-11-29"))
        self.assertEqual((card["url"], card["tier"], card["sourceKey"], card["tags"], card["date"]),
                         ("https://nvd.nist.gov/vuln/search", 1, "nvd", ["vuln", "summary"], "2026-11-29T05:00:00+00:00"))
        self.assertIn("彙總項", card["summary"])
        _, evening = one_round({0: SLICE}, datetime(2026, 11, 29, 17, 0, tzinfo=UTC))          # 臺北已是 11-30
        self.assertEqual(summary_of(evening)["id"], make_id("nvd-summary", "2026-11-30"))


class QueryTest(unittest.TestCase):
    def test_the_query_asks_for_the_last_three_days_in_utc(self):
        calls = []
        one_round({0: page([])}, calls=calls)
        [(url, _)] = calls
        query = parse_qs(urlsplit(url).query)
        self.assertTrue(url.startswith("https://services.nvd.nist.gov/rest/json/cves/2.0?"), url)
        self.assertEqual((query["pubStartDate"], query["pubEndDate"], query["resultsPerPage"]),
                         (["2026-11-26T05:00:00.000+00:00"], ["2026-11-29T05:00:00.000+00:00"], ["2000"]))
        self.assertNotIn("startIndex", query)

    def test_a_now_in_another_time_zone_is_converted(self):
        calls = []
        one_round({0: page([])}, NOW.astimezone(timezone(timedelta(hours=8))), calls=calls)
        self.assertEqual(parse_qs(urlsplit(calls[0][0]).query)["pubEndDate"], ["2026-11-29T05:00:00.000+00:00"])


class SelectionTest(unittest.TestCase):
    def test_nine_is_critical_and_just_under_is_not(self):
        health, items = one_round({0: page([cve(1, score=9.0), cve(2, score=8.9)])})
        self.assertEqual(([i["cve"] for i in listed(items)], summary_of(items)["title"]), (["CVE-2026-0001"], "NVD:近 3 日新增 1 筆 CVSS≥9.0 重大漏洞"))

    def test_the_highest_of_the_v4_and_v3_scores_counts_and_v2_does_not(self):
        rows = [cve(1, score=7.0), cve(2, score=9.5, metric="cvssMetricV40"), cve(3, score=9.1, metric="cvssMetricV30"), cve(4, score=10.0, metric="cvssMetricV2")]
        rows[0]["cve"]["metrics"]["cvssMetricV40"] = [{"cvssData": {"baseScore": 9.9}}, {"cvssData": {"baseScore": 3.0}}]
        _, items = one_round({0: page(rows)})
        self.assertEqual(sorted((i["cve"], i["cvss"]) for i in listed(items)), [("CVE-2026-0001", 9.9), ("CVE-2026-0002", 9.5), ("CVE-2026-0003", 9.1)])

    def test_odd_scores_and_shapes_are_ignored_without_raising(self):
        rows = [cve(1, score="9.8"), cve(2, score=True), cve(3, score=99), cve(4, score=None), cve(5)]
        rows[3]["cve"]["metrics"] = "x"
        rows.append({"cve": {"id": "CVE-2026-0006", "published": "2026-11-28T10:00:00.000", "descriptions": "x",
                             "metrics": {"cvssMetricV31": [None, {"cvssData": None}, {"cvssData": {"baseScore": 9.7}}]}}})
        rows += [None, {"cve": "x"}]
        _, items = one_round({0: page(rows)})
        self.assertEqual(summary_of(items)["title"], "NVD:近 3 日新增 2 筆 CVSS≥9.0 重大漏洞")       # 0005 與 0006(後者沒有說明,不會被列出)
        self.assertEqual([i["cve"] for i in listed(items)], ["CVE-2026-0005"])

    def test_only_edge_ot_or_watchlist_criticals_are_listed(self):
        """擁有者 2026-11-29 裁示:照舊系統——命中邊界設備/OT 關鍵字或監控名單公司的才個別列出,其餘只算進彙總數字。"""
        rows = [cve(1, text="A WordPress plugin allows SQL injection."), cve(2, text="The SCADA server allows code execution."),
                cve(3, text="The ASUS notebook utility allows privilege escalation."), cve(4, text=EDGE)]
        _, items = one_round({0: page(rows)})
        self.assertEqual(sorted(i["cve"] for i in listed(items)), ["CVE-2026-0002", "CVE-2026-0003", "CVE-2026-0004"])
        self.assertEqual(summary_of(items)["title"], "NVD:近 3 日新增 4 筆 CVSS≥9.0 重大漏洞")

    def test_at_most_ten_are_listed_and_they_are_the_newest(self):
        rows = [cve(n, published=f"2026-11-28T{n:02d}:00:00.000") for n in range(1, 13)]
        health, items = one_round({0: page(rows)})
        self.assertEqual([i["cve"] for i in listed(items)], [f"CVE-2026-{n:04d}" for n in range(12, 2, -1)])
        self.assertEqual((health.truncated, summary_of(items)["title"]), (2, "NVD:近 3 日新增 12 筆 CVSS≥9.0 重大漏洞"))
        self.assertTrue(any("上限 10" in n and "2 筆" in n for n in health.notes), health.notes)

    def test_exactly_ten_is_not_truncated(self):
        rows = [cve(n, published=f"2026-11-28T{n:02d}:00:00.000") for n in range(1, 11)]
        health, items = one_round({0: page(rows)})
        self.assertEqual((len(listed(items)), health.truncated, health.notes), (10, None, []))

    def test_criticals_that_match_nothing_still_give_the_summary_card(self):
        _, items = one_round({0: page([cve(1, text="A WordPress plugin allows SQL injection.")])})
        self.assertEqual([i["title"] for i in items], ["NVD:近 3 日新增 1 筆 CVSS≥9.0 重大漏洞"])

    def test_a_rejected_cve_is_not_counted(self):
        _, items = one_round({0: page([cve(1, status="Rejected"), cve(2)])})
        self.assertEqual(([i["cve"] for i in listed(items)], summary_of(items)["title"]), (["CVE-2026-0002"], "NVD:近 3 日新增 1 筆 CVSS≥9.0 重大漏洞"))

    def test_no_criticals_means_no_items_and_no_summary_card(self):
        health, items = one_round({0: page([cve(1, score=5.0)])})
        self.assertEqual((health.status, items, health.raw), ("ok", [], 1))
        health, items = one_round({0: page([])})
        self.assertEqual((health.status, items, health.raw), ("ok", [], 0))

    def test_a_keyword_beyond_the_kept_summary_does_not_list_the_item(self):
        """審查發現:個別列出看整段說明、判定只看得到前 400 字,會列出一張判定層認不出來的卡。兩邊用同一段文字。"""
        _, items = one_round({0: page([cve(1, text="A plugin flaw. " + "x" * 500 + " It affects the SSL VPN firewall.")])})
        self.assertEqual(listed(items), [])

    def test_the_english_description_is_used_and_cut(self):
        _, items = one_round({0: page([cve(1, text=EDGE + " word" * 200)])})
        self.assertTrue(items[0]["summary"].startswith(EDGE))
        self.assertLessEqual(len(items[0]["summary"]), nvd.SUMMARY_MAX)

    def test_one_cve_returned_on_two_pages_is_one_item(self):
        with mock.patch.object(nvd, "PAGE_SIZE", 2):
            _, items = one_round({0: page([cve(1), cve(2)], total=4), 2: page([cve(2), cve(3)], total=4)})
        self.assertEqual(sorted(i["cve"] for i in listed(items)), ["CVE-2026-0001", "CVE-2026-0002", "CVE-2026-0003"])
        self.assertEqual(summary_of(items)["title"], "NVD:近 3 日新增 3 筆 CVSS≥9.0 重大漏洞")


class PagingTest(unittest.TestCase):
    """單頁 2000;這裡把頁面大小縮成 2 來測分頁(SPEC §4.2、§4.3)。"""

    def pages(self, total, failing=()):
        table = {}
        for start in range(0, total, 2):
            rows = [cve(n + 1, published=f"2026-11-28T{n:02d}:00:00.000") for n in range(start, min(start + 2, total))]
            table[start] = http_fetch.FetchError("network", "x") if start in failing else page(rows, total=total)
        return table

    def run_pages(self, total, **kw):
        with mock.patch.object(nvd, "PAGE_SIZE", 2):
            return one_round(self.pages(total, kw.pop("failing", ())), **kw)

    def test_every_page_is_fetched_newest_first_with_the_page_size_in_the_query(self):
        calls = []
        health, items = self.run_pages(7, calls=calls)
        self.assertEqual([start_index(url) for url, _ in calls], [0, 6, 4, 2])
        self.assertTrue(all("resultsPerPage=2" in url for url, _ in calls))
        self.assertEqual((health.status, health.raw, summary_of(items)["title"]), ("ok", 7, "NVD:近 3 日新增 7 筆 CVSS≥9.0 重大漏洞"))
        self.assertEqual(health.notes, [])

    def test_without_a_key_the_pages_are_six_seconds_apart_and_carry_no_auth(self):
        calls, sleeps = [], []
        self.run_pages(5, calls=calls, sleeps=sleeps)
        self.assertEqual(sleeps, [6, 6])
        self.assertTrue(all(not kw.get("auth_headers") for _, kw in calls))

    def test_with_a_key_the_pages_are_closer_and_every_request_carries_it(self):               # SPEC §4.2;AC-S07 的轉址由 http_fetch 負責
        calls, sleeps = [], []
        self.run_pages(5, calls=calls, sleeps=sleeps, environ={"NVD_API_KEY": " s3cr3t-key "})
        self.assertEqual(sleeps, [0.6, 0.6])
        self.assertEqual([kw.get("auth_headers") for _, kw in calls], [{"apiKey": "s3cr3t-key"}] * 3)
        self.assertTrue(all("s3cr3t-key" not in url for url, _ in calls))

    def test_beyond_four_extra_pages_the_oldest_are_left_out_and_coverage_is_flagged(self):
        calls = []
        health, items = self.run_pages(13, calls=calls)                                         # 首頁之外還有 6 頁
        self.assertEqual([start_index(url) for url, _ in calls], [0, 12, 10, 8, 6])
        self.assertEqual((health.status, health.raw), ("ok", 13))
        self.assertTrue(any("13 筆" in n and "2 頁未取得" in n and "覆蓋率偏低" in n for n in health.notes), health.notes)
        self.assertEqual(summary_of(items)["title"], "NVD:近 3 日新增 9 筆 CVSS≥9.0 重大漏洞")

    def test_a_failed_page_keeps_the_others_and_is_flagged(self):
        health, items = self.run_pages(7, failing=(4,))
        self.assertEqual(health.status, "ok")
        self.assertTrue(any("1 頁取得失敗" in n and "覆蓋率偏低" in n for n in health.notes), health.notes)
        self.assertEqual(summary_of(items)["title"], "NVD:近 3 日新增 5 筆 CVSS≥9.0 重大漏洞")

    def test_the_coverage_warning_survives_long_error_messages(self):
        """審查發現:逐頁的錯誤訊息很長時,健康表只留前 300 字,「覆蓋率偏低」排在後面會被截掉。"""
        long = "讀取逾時(https://services.nvd.nist.gov/rest/json/cves/2.0 重試 3 次後仍無回應)" * 3
        table = self.pages(9)
        for start in (2, 4, 6, 8):
            table[start] = http_fetch.FetchError("timeout", long)
        with mock.patch.object(nvd, "PAGE_SIZE", 2):
            health, _ = one_round(table)
        self.assertEqual(health.status, "ok")
        self.assertIn("覆蓋率偏低", health.notes[0])
        self.assertIn("覆蓋率偏低", health.to_dict()["degraded"][:200])
        self.assertTrue(any("startIndex 8" in n for n in health.notes), health.notes)       # 細節仍留著,只是排在後面

    def test_an_empty_first_page_with_a_total_is_a_failure(self):
        health, items = one_round({0: page([], total=874)})
        self.assertEqual((health.status, items), ("error", []))

    def test_a_full_first_page_with_an_unreadable_total_is_flagged(self):
        with mock.patch.object(nvd, "PAGE_SIZE", 1):                                            # True 不是筆數(即使它等於 1)
            health, _ = one_round({0: json.dumps({"totalResults": True, "vulnerabilities": [cve(1)]}).encode()})
        self.assertTrue(any("覆蓋率偏低" in n for n in health.notes), health.notes)
        for total in ("many", True, None, 1):                                                   # 1 比首頁的筆數還少:不可信
            body = json.dumps({"totalResults": total, "vulnerabilities": [cve(1), cve(2)]}).encode()
            with mock.patch.object(nvd, "PAGE_SIZE", 2):
                health, _ = one_round({0: body})
            self.assertEqual((health.status, health.raw), ("ok", 2), total)
            self.assertTrue(any("覆蓋率偏低" in n for n in health.notes), (total, health.notes))

    def test_the_key_never_appears_in_a_note(self):
        table = self.pages(5)
        table[2] = http_fetch.FetchError("http", "403 for apiKey=s3cr3t-key")
        with mock.patch.object(nvd, "PAGE_SIZE", 2):
            health, _ = one_round(table, environ={"NVD_API_KEY": "s3cr3t-key"})
        self.assertTrue(health.notes)
        self.assertFalse(any("s3cr3t-key" in n for n in health.notes), health.notes)

    def test_pages_stop_when_the_budget_cannot_cover_the_wait(self):
        clock = {"t": 0.0}
        calls = []

        def sleep(seconds):
            clock["t"] += seconds
        table = self.pages(9)
        run = sc.Run(monotonic=lambda: clock["t"])
        with mock.patch.object(nvd, "PAGE_SIZE", 2), mock.patch.dict(sc.SOURCE_BUDGET_SEC, {"nvd": 15}):
            run.collect(nvd.SPEC, lambda ctx: nvd.collect(ctx, paged(table, calls), NOW, WATCHLIST, environ={}, sleep=sleep))
        health = run.health["nvd"]
        self.assertEqual([start_index(url) for url, _ in calls], [0, 8, 6])                     # 15 秒只夠等兩次 6 秒
        timeouts = [kw["timeout"] for _, kw in calls]                                           # 單次逾時跟著剩下的預算縮短
        self.assertTrue(timeouts[0] <= 16 and timeouts == sorted(timeouts, reverse=True) and timeouts[-1] < timeouts[0], timeouts)
        self.assertTrue(any("2 頁未取得" in n for n in health.notes), health.notes)

    def test_an_unreadable_total_falls_back_to_the_first_page(self):
        body = json.dumps({"totalResults": "many", "vulnerabilities": [cve(1)]}).encode()
        calls = []
        health, items = one_round({0: body}, calls=calls)
        self.assertEqual((health.status, health.raw, len(calls), health.notes), ("ok", 1, 1, []))   # 首頁沒滿:不是缺頁


class FailureTest(unittest.TestCase):
    def test_a_first_page_that_cannot_be_fetched_or_read_fails_the_source(self):               # AC-S02、AC-S09(10 MB 由 http_fetch 拒收)
        for body in (http_fetch.FetchError("network", "x"), http_fetch.FetchError("too_large", "回應超過 10 MB"), b"not json",
                     b"<!DOCTYPE html><html></html>", b"[]", json.dumps({"totalResults": 3}).encode(),
                     json.dumps({"vulnerabilities": {}}).encode()):
            health, items = one_round({0: body})
            self.assertEqual((health.status, items), ("error", []), body)

    def test_rows_without_any_cve_id_fail_the_source(self):
        health, items = one_round({0: page([{"cve": {"published": "2026-11-28T10:00:00.000"}}, {"cve": {"id": "GHSA-1", "published": "2026-11-28T10:00:00.000"}}])})
        self.assertEqual((health.status, items), ("error", []))

    def test_rows_without_any_readable_date_fail_the_source(self):                              # AC-S04
        health, items = one_round({0: page([cve(1, published="soon"), cve(2, published="")])})
        self.assertEqual((health.status, items), ("error", []))

    def test_one_row_with_a_bad_date_is_dated_now_and_marked(self):
        _, items = one_round({0: page([cve(1, published="soon"), cve(2)])})
        self.assertEqual([i["cve"] for i in listed(items)], ["CVE-2026-0002", "CVE-2026-0001"])     # 日期讀不到的排最後
        by = {i["cve"]: i for i in listed(items)}
        self.assertEqual((by["CVE-2026-0001"]["date"], by["CVE-2026-0001"]["dateInferred"], by["CVE-2026-0002"]["dateInferred"]),
                         ("2026-11-29T05:00:00+00:00", True, False))


CTX = jd.JudgmentContext(WATCHLIST, Ledger({}))
BOOK = cf.ConfirmationBook(cf.parse_confirmations({"schemaVersion": cf.SCHEMA_VERSION, "confirmations": []}, NOW), CTX)


class JudgmentTest(unittest.TestCase):
    def test_a_listed_edge_critical_is_p2_with_reliability_a(self):
        _, items = one_round({0: SLICE})
        item = next(i for i in items if i.get("cve") == "CVE-2026-123903")
        out = judge_chain.judge_item({**item, "sourceTags": list(item["tags"]), "corroboration": 1}, CTX, {"nvd": "ok"}, BOOK)
        self.assertEqual((out["priority"], out["priorityRule"], out["admiralty"][0]), ("P2", "R-CVSS-EDGE", "A"))


if __name__ == "__main__":
    unittest.main()
