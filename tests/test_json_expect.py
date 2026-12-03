"""抓 JSON 時宣告預期格式(M4 第 16 張的延伸;SPEC §4.1 S-4、AC-S01)。

比照 `tests/test_feed_expect.py`:`http_fetch.fetch` 只有在知道預期是 JSON 時,才把回 200 的 HTML 頁面當成這次嘗試失敗、
改用瀏覽器標頭重試。這裡逐一跑每個以 `parse_json_body` 解析的來源模組,鎖住每個 JSON 抓取點(含備援、分批、補收)
都帶 `expect="json"`;`cisa_ics` 的 `changes.csv` 是 CSV,不帶。
新增解析 JSON 的模組時,`JsonModulesAreKnownTest` 會要求把它加進 `RUNS`、並改走 `sc.tracked`。
"""
import unittest
from datetime import UTC, datetime
from pathlib import Path

from collector import cisa_ics, cisa_kev, epss, euvd, http_fetch, nvd, ransomlook, ransomware_live
from collector import source_contract as sc
from collector.watchlist import Watchlist

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
WATCHLIST = Watchlist.load()
COLLECTOR = Path(__file__).resolve().parents[1] / "collector"


def html_error(url):
    return http_fetch.FetchError("html", f"預期 json 卻收到 HTML 頁面:{url}", 200)


class Resp:
    def __init__(self, body, status=200, notes=()):
        self.body, self.status, self.notes = body, status, list(notes)


def recording(calls, reply=html_error):
    """每次請求記下 (網址, 參數);`reply(url)` 回傳例外就丟出,否則當成回應。"""
    def fetch(url, **kw):
        calls.append((url, kw))
        v = reply(url)
        if isinstance(v, Exception):
            raise v
        return v
    return fetch


CHANGES = f'"2026/icsa-26-330-01.json","{NOW.strftime("%Y-%m-%dT%H:%M:%S")}.000000Z"\n'.encode()


def ics_reply(url):
    return Resp(CHANGES) if url.endswith("changes.csv") else html_error(url)


# 模組名 → (SourceSpec, 一輪的寫法, 該模組的回應)。回應預設每次都是 HTML;要走到後段抓取點的模組自己給。
RUNS = {
    "cisa_kev": (cisa_kev.SPEC, lambda ctx, fetch: cisa_kev.collect(ctx, fetch, NOW), html_error),
    "ransomlook": (ransomlook.SPEC, lambda ctx, fetch: ransomlook.collect(ctx, fetch, NOW), html_error),
    "ransomware_live": (ransomware_live.SPEC, lambda ctx, fetch: ransomware_live.collect(ctx, fetch, NOW), html_error),
    "nvd": (nvd.SPEC, lambda ctx, fetch: nvd.collect(ctx, fetch, NOW, WATCHLIST, environ={}, sleep=lambda s: None),
            html_error),
    "euvd": (euvd.SPEC, lambda ctx, fetch: euvd.collect(ctx, fetch, NOW), html_error),
    "epss": (epss.SPEC, lambda ctx, fetch: epss.enrich(ctx, fetch, [{"cve": "CVE-2026-0001"}], now=NOW,
                                                       sleep=lambda s: None), html_error),
    "cisa_ics": (cisa_ics.SPEC, lambda ctx, fetch: cisa_ics.collect(ctx, fetch, NOW), ics_reply),
}


def one_round(name, reply=None):
    spec, collect, default = RUNS[name]
    calls, run = [], sc.Run()
    run.collect(spec, lambda ctx: collect(ctx, recording(calls, reply or default)))
    return run.health[spec.key], calls


def is_csv(url):
    return url.endswith(".csv")


class JsonRequestsDeclareJsonTest(unittest.TestCase):
    def test_every_json_request_is_made_as_json(self):
        for name in RUNS:
            with self.subTest(module=name):
                _, calls = one_round(name)
                json_calls = [(url, kw.get("expect")) for url, kw in calls if not is_csv(url)]
                self.assertTrue(json_calls, "至少走到一個 JSON 抓取點")
                self.assertEqual([e for _, e in json_calls], ["json"] * len(json_calls), json_calls)

    def test_fallbacks_and_supplementary_queries_are_reached(self):
        reached = {name: [url for url, _ in one_round(name)[1]] for name in RUNS}
        self.assertEqual(reached["cisa_kev"], [cisa_kev.KEV_URL, cisa_kev.KEV_MIRROR_URL])
        self.assertIn(euvd.FALLBACK_URL, reached["euvd"])
        self.assertEqual(reached["ransomware_live"], [ransomware_live.RECENT_API_URL])  # 主清單失敗就不補收

    def test_the_changes_file_is_csv_and_is_not_requested_as_json(self):
        _, calls = one_round("cisa_ics")
        self.assertEqual([(url, kw.get("expect")) for url, kw in calls],
                         [(cisa_ics.BASE_URL + "changes.csv", None),
                          (cisa_ics.BASE_URL + "2026/icsa-26-330-01.json", "json")])

    def test_html_everywhere_still_reads_as_an_html_failure(self):
        """訊息與改版前相同(逐字):有備援清單的來源寫原因標籤,直接抓的來源轉述抓取層的錯誤;狀態碼保留。"""
        label = sc.reason_label("html")
        for name in RUNS:
            with self.subTest(module=name):
                health, calls = one_round(name, html_error)
                first = calls[0][0]
                expected = {
                    "cisa_kev": f"AllUrlsFailed: 所有網址皆失敗:{label}、{label}",
                    "ransomlook": f"AllUrlsFailed: 所有網址皆失敗:{label}",
                    "ransomware_live": f"AllUrlsFailed: 所有網址皆失敗:{label}",
                    "epss": f"SourceFailure: 1 批查詢全部失敗:FetchError: {html_error(first)}",
                }.get(name, f"FetchError: {html_error(calls[-1][0])}")
                self.assertEqual((health.status, health.error, health.http), ("error", expected, 200))


class LaterPagesAndBatchesTest(unittest.TestCase):
    """分頁(NVD)與分批(EPSS)的後段請求也帶 `expect="json"`:首頁或第一批成功、之後每次都回 HTML。"""

    def test_nvd_pages_after_the_first_are_requested_as_json(self):
        first = ('{"totalResults": %d, "vulnerabilities": [%s]}'
                 % (nvd.PAGE_SIZE + 1, ",".join('{"cve": {"id": "CVE-2026-%04d"}}' % n for n in range(nvd.PAGE_SIZE))))

        def reply(url):
            return html_error(url) if "startIndex" in url else Resp(first.encode())
        _, calls = one_round("nvd", reply)
        self.assertEqual(len(calls), 2)
        self.assertIn("startIndex", calls[1][0])
        self.assertEqual([kw.get("expect") for _, kw in calls], ["json", "json"])

    def test_every_epss_batch_is_requested_as_json(self):
        cves = [{"cve": f"CVE-2026-{n:04d}"} for n in range(epss.BATCH_SIZE + 1)]
        calls, run = [], sc.Run()
        run.collect(epss.SPEC, lambda ctx: epss.enrich(ctx, recording(calls), cves, now=NOW, sleep=lambda s: None))
        self.assertEqual(len(calls), 2)
        self.assertEqual([kw.get("expect") for _, kw in calls], ["json", "json"])


class TaiwanSupplementTest(unittest.TestCase):
    """勒索聚合器的臺灣補收:健康表的狀態碼只記主清單的,但抓取層的備援說明照樣寫進備註(擁有者 2026-12-03 裁示)。"""

    def test_the_supplement_is_requested_as_json_and_its_fallback_is_noted_without_its_status(self):
        def reply(url):
            if url == ransomware_live.TAIWAN_API_URL:
                return Resp(b"[]", status=203, notes=["改用瀏覽器標頭備援"])
            return Resp(b"[]", status=200)
        health, calls = one_round("ransomware_live", reply)
        self.assertEqual([(url, kw.get("expect")) for url, kw in calls],
                         [(ransomware_live.RECENT_API_URL, "json"), (ransomware_live.TAIWAN_API_URL, "json")])
        self.assertEqual(health.http, 200)
        self.assertIn(f"改用瀏覽器標頭備援:{ransomware_live.TAIWAN_API_URL}", health.notes)


class JsonModulesAreKnownTest(unittest.TestCase):
    """新的 JSON 模組不會繞過上面的逐模組檢查:解析 JSON 的模組都在 `RUNS`,而且只經 `sc.tracked` 抓取、不自己記狀態碼。"""

    def json_modules(self):
        return sorted(p.stem for p in COLLECTOR.glob("*.py")
                      if p.name != "source_contract.py" and "parse_json_body" in p.read_text(encoding="utf-8"))

    def test_every_module_that_parses_json_is_checked(self):
        self.assertEqual(self.json_modules(), sorted(RUNS))

    def test_no_collector_module_records_the_status_code_itself(self):
        writers = sorted(p.stem for p in COLLECTOR.glob("*.py")
                         if p.name != "source_contract.py" and "ctx.http =" in p.read_text(encoding="utf-8"))
        self.assertEqual(writers, [], "狀態碼由 sc.tracked 記")

    def test_json_modules_fetch_through_the_shared_wrapper(self):
        for name in self.json_modules():
            with self.subTest(module=name):
                text = (COLLECTOR / f"{name}.py").read_text(encoding="utf-8")
                self.assertTrue('sc.tracked(fetch, ctx, expect="json"' in text, f"{name} 沒有經 sc.tracked 抓 JSON")


if __name__ == "__main__":
    unittest.main()
