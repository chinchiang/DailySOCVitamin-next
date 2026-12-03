"""抓 feed 時宣告預期格式(M4 第 16 張;SPEC §4.1 S-4、AC-S01)。

`http_fetch.fetch` 只有在知道預期是 feed 時,才把回 200 的 HTML 頁面當成這次嘗試失敗、改用瀏覽器標頭重試;
沒宣告時 HTML 照常回傳,`browser_retry` 對挑戰頁從來不會觸發。這裡走過每個以 `parse_feed_body` 解析的來源模組
(`twcert`、`news_rss`、`psirt`)的全部來源,鎖住每個 feed 網址(含備援)都帶 `expect="feed"`(由 `sc.fetch_feed` 統一處理)。
新增來源到這三個模組時自動涵蓋;新增解析 feed 的模組時,`FeedModulesAreKnownTest` 會要求把它加進 `MODULES`、並改走 `sc.fetch_feed`。
本來就是 HTML 的請求(TVN 逐篇抓公告頁)不得帶,否則每頁都會誤判為失敗。
"""
import unittest
from pathlib import Path
from datetime import UTC, datetime, timedelta

from collector import http_fetch, news_rss, psirt, twcert
from collector import source_contract as sc
from collector.watchlist import Watchlist

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
WATCHLIST = Watchlist.load()
HTML = http_fetch.FetchError("html", "預期 feed 卻收到 HTML 頁面:https://x")


def recording(calls, reply=HTML):
    """每次請求記下 (網址, 參數);`reply` 是例外就丟出,否則當成回應內容。"""
    def fetch(url, **kw):
        calls.append((url, kw))
        if isinstance(reply, Exception):
            raise reply
        return Resp(reply(url) if callable(reply) else reply)
    return fetch


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status = body, status


def feed_urls(source):
    return [source.url] if hasattr(source, "url") else list(source.urls)


MODULES = (
    ("twcert", twcert, lambda src, ctx, fetch: twcert.collect(src, ctx, fetch, NOW)),
    ("news_rss", news_rss, lambda src, ctx, fetch: news_rss.collect(src, ctx, fetch, NOW, WATCHLIST)),
    ("psirt", psirt, lambda src, ctx, fetch: psirt.collect(src, ctx, fetch, NOW, WATCHLIST)),
)


def every_feed_source():
    for name, module, collect in MODULES:
        for src in module.SOURCES:
            yield name, src, collect


def one_round(src, collect, fetch):
    run = sc.Run()
    items = run.collect(src.spec, lambda ctx: collect(src, ctx, fetch))
    return run.health[src.spec.key], items


class FeedRequestsDeclareFeedTest(unittest.TestCase):
    def test_the_registry_is_not_empty(self):
        self.assertGreaterEqual(len(list(every_feed_source())), 20)

    def test_every_feed_url_including_fallbacks_is_requested_as_a_feed(self):
        for name, src, collect in every_feed_source():
            with self.subTest(module=name, source=src.spec.key):
                calls = []
                one_round(src, collect, recording(calls))
                self.assertEqual([url for url, _ in calls], feed_urls(src), "每個網址(含備援)都試過一次")
                self.assertEqual([kw.get("expect") for _, kw in calls], ["feed"] * len(calls))

    def test_html_on_every_url_still_reads_as_an_html_failure(self):
        for name, src, collect in every_feed_source():
            with self.subTest(module=name, source=src.spec.key):
                health, items = one_round(src, collect, recording([]))
                self.assertEqual((health.status, items), ("error", []))
                labels = "、".join([sc.reason_label("html")] * len(feed_urls(src)))
                self.assertEqual(health.error, f"AllUrlsFailed: 所有網址皆失敗:{labels}")


COLLECTOR = Path(__file__).resolve().parents[1] / "collector"


class FeedModulesAreKnownTest(unittest.TestCase):
    """新的 feed 模組不會繞過上面的逐來源檢查:解析 feed 的模組都在 `MODULES`,而且只經 `sc.fetch_feed` 抓 feed。"""

    def feed_modules(self):
        return sorted(p.stem for p in COLLECTOR.glob("*.py")
                      if p.name != "source_contract.py" and ("parse_feed_body" in p.read_text(encoding="utf-8")
                                                             or "fetch_feed(" in p.read_text(encoding="utf-8")))

    def test_every_module_that_parses_feeds_is_checked_source_by_source(self):
        self.assertEqual(self.feed_modules(), sorted(name for name, _, _ in MODULES))

    def test_feed_modules_fetch_through_the_shared_helper_only(self):
        for name in self.feed_modules():
            with self.subTest(module=name):
                text = (COLLECTOR / f"{name}.py").read_text(encoding="utf-8")
                self.assertIn("sc.fetch_feed(", text)
                self.assertNotIn("fetch_with_fallback(", text, "直接呼叫會漏掉 expect、狀態碼與備援備註")


class AdvisoryPagesAreNotFeedsTest(unittest.TestCase):
    def test_tvn_advisory_pages_are_requested_without_a_feed_expectation(self):
        src = twcert.SOURCES_BY_KEY["twcert"]
        page = "https://www.twcert.org.tw/tw/cp-132-1-x-1.html"
        posted = (NOW - timedelta(days=1)).strftime("%a, %d %b %Y %H:%M:%S GMT")
        feed = ('<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>t</title>'
                f"<item><title>TVN-202612001 漏洞</title><link>{page}</link><pubDate>{posted}</pubDate>"
                "<description>d</description></item></channel></rss>").encode()
        calls = []
        one_round(src, MODULES[0][2], recording(calls, lambda url: feed if url == src.url else b"<html></html>"))
        self.assertEqual([(url, kw.get("expect")) for url, kw in calls], [(src.url, "feed"), (page, None)])


if __name__ == "__main__":
    unittest.main()
