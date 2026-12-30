"""抓取的去向紀錄(M4 第 42 張,第一階段:只記錄、不拒絕)。

- `address_class`:位址分類(擁有者 2026-12-30 裁示的 D3 範圍;第二階段的拒絕規則用同一個函式)。
- `route_mark`:一次嘗試經過的每一跳 → 一筆紀錄;不值得看的(沒有重新導向、連到的都是公開位址)不留。
"""
import types
import unittest

from collector import http_fetch as hf
from collector import source_contract as sc


class AddressClassTest(unittest.TestCase):
    CASES = (
        ("8.8.8.8", "public"),
        ("140.112.2.2", "public"),
        ("2606:4700:4700::1111", "public"),
        ("127.0.0.1", "loopback"),
        ("127.255.255.254", "loopback"),
        ("::1", "loopback"),
        ("10.0.0.1", "private"),
        ("172.16.0.1", "private"),
        ("172.31.255.255", "private"),
        ("192.168.1.1", "private"),
        ("fc00::1", "private"),
        ("fdff:ffff::1", "private"),
        ("169.254.169.254", "link_local"),
        ("169.254.0.1", "link_local"),
        ("fe80::1", "link_local"),
        ("100.64.0.1", "cgnat"),
        ("100.127.255.255", "cgnat"),
        ("0.0.0.0", "unspecified"),
        ("0.1.2.3", "unspecified"),
        ("::", "unspecified"),
        ("224.0.0.1", "multicast"),
        ("ff02::1", "multicast"),
        ("240.0.0.1", "reserved"),
        ("255.255.255.255", "reserved"),
        ("192.0.2.1", "reserved"),          # 文件用位址(TEST-NET-1)
        ("198.18.0.1", "reserved"),         # 基準測試用
        ("2001:db8::1", "reserved"),        # 文件用位址
    )

    def test_each_range(self):
        for text, expected in self.CASES:
            with self.subTest(address=text):
                self.assertEqual(hf.address_class(text), expected)

    def test_boundaries_just_outside_each_range_are_public(self):
        for text in ("9.255.255.255", "11.0.0.0", "172.15.255.255", "172.32.0.0", "192.167.255.255", "192.169.0.0",
                     "169.253.255.255", "169.255.0.0", "100.63.255.255", "100.128.0.0", "126.255.255.255", "128.0.0.0",
                     "1.0.0.0", "223.255.255.255"):
            with self.subTest(address=text):
                self.assertEqual(hf.address_class(text), "public")

    def test_ipv4_mapped_ipv6_is_judged_by_the_inner_address(self):
        self.assertEqual(hf.address_class("::ffff:127.0.0.1"), "loopback")
        self.assertEqual(hf.address_class("::ffff:10.1.2.3"), "private")
        self.assertEqual(hf.address_class("::ffff:169.254.169.254"), "link_local")
        self.assertEqual(hf.address_class("::ffff:8.8.8.8"), "public")

    def test_ipv6_forms_that_embed_an_ipv4_address_are_judged_by_it(self):
        cases = (("64:ff9b::7f00:1", "loopback"),          # NAT64 → 127.0.0.1
                 ("64:ff9b::a00:1", "private"),            # NAT64 → 10.0.0.1
                 ("64:ff9b::a9fe:a9fe", "link_local"),     # NAT64 → 169.254.169.254
                 ("64:ff9b::808:808", "public"),           # NAT64 → 8.8.8.8
                 ("2002:7f00:1::", "loopback"),            # 6to4 → 127.0.0.1
                 ("2002:c0a8:101::1", "private"),          # 6to4 → 192.168.1.1
                 ("2002:808:808::1", "public"),            # 6to4 → 8.8.8.8
                 ("::7f00:1", "loopback"),                 # IPv4-compatible → 127.0.0.1
                 ("::a9fe:a9fe", "link_local"),            # IPv4-compatible → 169.254.169.254
                 ("64:ff9b:1::7f00:1", "reserved"))        # 區域用的 NAT64 前綴:本身就不是全域位址
        for text, expected in cases:
            with self.subTest(address=text):
                self.assertEqual(hf.address_class(text), expected)

    def test_scoped_ipv6_and_brackets(self):
        self.assertEqual(hf.address_class("fe80::1%eth0"), "link_local")
        self.assertEqual(hf.address_class("[::1]"), "loopback")

    def test_not_an_address(self):
        for text in ("", "example.com", "999.1.1.1", "0x7f.0.0.1", "0177.0.0.1", "2130706433", None):
            with self.subTest(address=text):
                self.assertEqual(hf.address_class(text), "invalid")


class RouteMarkTest(unittest.TestCase):
    def test_direct_fetch_to_a_public_address_leaves_no_mark(self):
        self.assertIsNone(hf.route_mark("default", [("https://a.example/feed", "public")]))

    def test_direct_fetch_whose_peer_is_unknown_leaves_no_mark(self):
        self.assertIsNone(hf.route_mark("default", [("https://a.example/feed", None)]))
        self.assertIsNone(hf.route_mark("default", []))

    def test_direct_fetch_to_a_non_public_address_is_marked(self):
        self.assertEqual(hf.route_mark("browser", [("https://a.example/feed", "private")]),
                         {"url": "https://a.example/feed", "final": "https://a.example/feed", "via": "browser",
                          "redirects": 0, "hosts": ["a.example"], "downgraded": False, "peers": ["private"]})

    def test_redirect_within_the_same_host(self):
        mark = hf.route_mark("default", [("https://a.example/old", "public"), ("https://a.example/new", "public")])
        self.assertEqual(mark, {"url": "https://a.example/old", "final": "https://a.example/new", "via": "default",
                                "redirects": 1, "hosts": ["a.example"], "downgraded": False,
                                "peers": ["public", "public"]})

    def test_hosts_are_listed_once_each_in_order_of_first_visit(self):
        mark = hf.route_mark("default", [("https://A.example/1", "public"), ("https://b.example/2", "public"),
                                         ("https://a.example/3", "public"), ("https://c.example/4", None)])
        self.assertEqual(mark["hosts"], ["a.example", "b.example", "c.example"])
        self.assertEqual(mark["redirects"], 3)
        self.assertEqual(mark["peers"], ["public", "public", "public", "unknown"])

    def test_downgrade_is_https_followed_by_http(self):
        down = hf.route_mark("default", [("https://a.example/", "public"), ("http://a.example/", "public")])
        self.assertTrue(down["downgraded"])
        up = hf.route_mark("default", [("http://a.example/", "public"), ("https://a.example/", "public")])
        self.assertFalse(up["downgraded"])
        late = hf.route_mark("default", [("https://a.example/", "public"), ("https://b.example/", "public"),
                                         ("http://c.example/", "public")])
        self.assertTrue(late["downgraded"])
        plain = hf.route_mark("default", [("http://a.example/", "public"), ("http://b.example/", "public")])
        self.assertFalse(plain["downgraded"])

    def test_urls_lose_credentials_and_query_strings(self):
        mark = hf.route_mark("default", [("https://u:SECRET@a.example/x?key=SECRET", "public"),
                                         ("https://b.example/y?token=SECRET#frag", "public")])
        self.assertEqual((mark["url"], mark["final"]), ("https://a.example/x", "https://b.example/y"))
        self.assertNotIn("SECRET", repr(mark))

MARK = {"url": "https://a.example/x/SECRET", "final": "https://b.example/SECRET/y", "via": "default", "redirects": 1,
        "hosts": ["a.example", "b.example"], "downgraded": False, "peers": ["public", "public"]}
KEPT = {**MARK, "source": "t", "url": "https://a.example/x/***", "final": "https://b.example/***/y"}


def reply(routes=None):
    return types.SimpleNamespace(body=b"{}", status=200, routes=list(routes or []))


class BudgetedCollectsRoutesTest(unittest.TestCase):
    """每個來源的抓取都經 `sc.budgeted`(`pipeline.collect_round`),所以去向紀錄在這裡收。"""

    def setUp(self):
        self.ctx = sc.SourceContext(sc.SourceSpec("t", 1, "測試", "test"), sc.Budget("t", seconds=100), ["SECRET"])

    def test_routes_of_a_success_are_kept_with_the_source_key_and_scrubbed(self):
        got = sc.budgeted(lambda url, **kw: reply([MARK]), self.ctx)("https://a.example/x")
        self.assertEqual(got.status, 200)
        self.assertEqual(self.ctx.destinations, [KEPT])

    def test_routes_of_a_failure_are_kept_and_the_error_still_raises(self):
        def fail(url, **kw):
            raise hf.FetchError("http", "x", 503, routes=[MARK])
        with self.assertRaises(hf.FetchError):
            sc.budgeted(fail, self.ctx)("https://a.example/x")
        self.assertEqual(self.ctx.destinations, [KEPT])

    def test_every_call_is_counted_whether_or_not_it_left_a_route(self):
        fetch = sc.budgeted(lambda url, **kw: reply(), self.ctx)
        fetch("https://a.example/1")
        fetch("https://a.example/2")
        self.assertEqual((self.ctx.fetches, self.ctx.destinations), (2, []))

    def test_a_failed_call_is_counted_too(self):
        def fail(url, **kw):
            raise OSError("boom")
        with self.assertRaises(OSError):
            sc.budgeted(fail, self.ctx)("https://a.example/x")
        self.assertEqual((self.ctx.fetches, self.ctx.destinations), (1, []))

    def test_a_malformed_route_is_dropped_and_the_reply_still_comes_back(self):
        got = sc.budgeted(lambda url, **kw: reply([{"via": "default"}, MARK, "x"]), self.ctx)("https://a.example/x")
        self.assertEqual((got.status, self.ctx.destinations), (200, [KEPT]))

    def test_a_malformed_route_on_a_failure_does_not_hide_the_error(self):
        def fail(url, **kw):
            raise hf.FetchError("http", "x", 503, routes=[{"via": "default"}])
        with self.assertRaises(hf.FetchError) as cm:
            sc.budgeted(fail, self.ctx)("https://a.example/x")
        self.assertEqual((cm.exception.status, self.ctx.destinations), (503, []))

    def test_replies_without_routes_are_fine(self):
        self.assertEqual(sc.budgeted(lambda url, **kw: "reply", self.ctx)("https://a.example/x"), "reply")
        self.assertEqual(self.ctx.destinations, [])

    def test_the_same_route_twice_is_kept_once_per_source(self):
        fetch = sc.budgeted(lambda url, **kw: reply([MARK]), self.ctx)
        fetch("https://a.example/x")
        fetch("https://a.example/x")
        self.assertEqual((self.ctx.fetches, self.ctx.destinations), (2, [KEPT]))


class RunGathersRoutesTest(unittest.TestCase):
    def test_routes_and_counts_from_every_source_in_order_including_failed_ones(self):
        run = sc.Run()

        def good(ctx):
            sc.budgeted(lambda url, **kw: reply([MARK]), ctx)("https://a.example/x")
            sc.budgeted(lambda url, **kw: reply(), ctx)("https://a.example/z")
            return []

        def bad(ctx):
            def fail(url, **kw):
                raise hf.FetchError("http", "x", 503, routes=[MARK])
            sc.budgeted(fail, ctx)("https://a.example/x")

        run.collect(sc.SourceSpec("one", 1, "一", "one"), good, secrets=["SECRET"])
        run.collect(sc.SourceSpec("two", 1, "二", "two"), bad, secrets=["SECRET"])
        self.assertEqual(run.health["two"].status, "error")
        self.assertEqual(run.destinations, [{**KEPT, "source": "one"}, {**KEPT, "source": "two"}])
        self.assertEqual(run.fetches, 3)

    def test_a_run_without_fetches(self):
        run = sc.Run()
        self.assertEqual((run.destinations, run.fetches), ([], 0))


if __name__ == "__main__":
    unittest.main()
