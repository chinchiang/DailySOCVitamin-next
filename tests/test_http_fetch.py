"""HTTP 抓取元件(SPEC §3.3、S-4/S-7/S-8、INV-47、INV-70;AC-S01、AC-S07、AC-S09)。全部用本機假伺服器。"""
import ast
import io
import json
import logging
import os
import socket
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import http_fetch as hf  # noqa: E402

FAKE_KEY = "sk-FAKE-0123456789abcdef"
SERVED_BYTES = {"n": 0}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    flaky = {}
    peer = None  # 另一台伺服器的 base url
    dead = None  # 沒有人在聽的 base url
    seen_agents = []

    def log_message(self, *a):
        pass

    def send(self, code, body=b"", ctype="text/plain", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        path = self.path.split("?")[0]
        Handler.seen_agents.append(self.headers.get("User-Agent", ""))
        if path == "/ok":
            self.send(200, b"<rss></rss>", "application/rss+xml")
        elif path == "/flaky":
            n = Handler.flaky.get(self.server.server_port, 0)
            Handler.flaky[self.server.server_port] = n + 1
            if n < 2:
                self.send(503, b"busy")
            else:
                self.send(200, b"fine")
        elif path == "/always503":
            self.send(503, b"busy")
        elif path == "/notfound":
            self.send(404, b"no")
        elif path == "/slow":
            threading.Event().wait(1.5)
            try:
                self.send(200, b"late")
            except OSError:
                pass
        elif path == "/ua-gate":  # 預設 User-Agent 被擋,瀏覽器標頭才放行
            if "Mozilla" in self.headers.get("User-Agent", ""):
                self.send(200, b"<rss></rss>")
            else:
                self.send(403, b"blocked")
        elif path == "/html-gate":  # 預設標頭拿到 200 的挑戰頁,瀏覽器標頭才回 feed(M4 第 16 張)
            if "Mozilla" in self.headers.get("User-Agent", ""):
                self.send(200, b"<rss></rss>", "application/rss+xml")
            else:
                self.send(200, b"<!DOCTYPE html><html><title>One moment, please...</title></html>", "text/html")
        elif path == "/html-gate-cookies":  # 兩組標頭都拿到挑戰頁,帶兩個 Set-Cookie 與 Cloudflare 標頭(M4 第 17 張)
            body = b"<!DOCTYPE html><html><head><title>Just a\n  moment...</title></head></html>"
            self.send_response(200)
            for k, v in (("Content-Type", "text/html; charset=UTF-8"), ("Content-Length", str(len(body))),
                         ("Server", "cloudflare"), ("CF-Ray", "8f0a-IAD"), ("CF-Mitigated", "challenge"),
                         ("Set-Cookie", "__cf_bm=abc; path=/; HttpOnly"), ("Set-Cookie", "cf_chl_rc=1; path=/")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
        elif path == "/html-huge-headers":  # 惡意伺服器塞很長的標頭與大量 cookie
            body = b"<html><title>x</title></html>"
            self.send_response(200)
            for k, v in (("Content-Type", "text/html; x=" + "t" * 5000), ("Content-Length", str(len(body))), ("Server", "S" * 5000),
                         ("CF-Mitigated", "m" * 5000), *(("Set-Cookie", f"{'c' * 300}{n}=v") for n in range(40))):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
        elif path == "/html-echo-key":  # 挑戰頁把請求帶的金鑰回顯在標題裡
            self.send(200, f"<html><title>key={self.headers.get('apiKey', '')}</title></html>".encode(), "text/html")
        elif path == "/html-long-title":
            self.send(200, b"<html><title>" + "長".encode() * 100 + b"</title></html>", "text/html")
        elif path == "/captcha":
            self.send(200, b"<!DOCTYPE html><html><body>captcha</body></html>", "text/html")
        elif path == "/xhtml-captcha":
            self.send(200, b'<?xml version="1.0"?>\n<!DOCTYPE html PUBLIC "x"><html></html>', "text/html")
        elif path == "/html-served-feed":  # Content-Type 寫 text/html 但內容是真的 feed
            self.send(200, b'<?xml version="1.0"?><rss version="2.0"></rss>', "text/html")
        elif path == "/json":
            self.send(200, b'{"a": 1}', "application/json")
        elif path == "/big":
            # 宣稱很大,實際一直送;用來證明用戶端不會讀完
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.end_headers()
            chunk = b"x" * 65536
            try:
                for _ in range(1600):  # 100 MB
                    self.wfile.write(chunk)
                    SERVED_BYTES["n"] += len(chunk)
            except OSError:
                pass
            self.close_connection = True
        elif path == "/exact":      # 有 Content-Length,長度由查詢字串 n 指定
            n = int(self.path.split("n=")[1])
            self.send(200, b"y" * n)
        elif path == "/exact-stream":  # 無 Content-Length,送完就關閉連線
            n = int(self.path.split("n=")[1])
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"y" * n)
            self.close_connection = True
        elif path == "/big-declared":
            self.send_response(200)
            self.send_header("Content-Length", str(50 * 1024 * 1024))
            self.end_headers()
            self.close_connection = True
        elif path == "/echo":
            body = json.dumps({k.lower(): v for k, v in self.headers.items()}).encode()
            self.send(200, body, "application/json")
        elif path == "/redir-same":
            self.send(302, b"", extra={"Location": "/echo"})
        elif path == "/redir-cross":
            self.send(302, b"", extra={"Location": Handler.peer + "/echo"})
        elif path == "/redir-loop":
            self.send(302, b"", extra={"Location": "/redir-loop"})
        elif path == "/redir-dead":      # 導向沒有人在聽的埠
            self.send(302, b"", extra={"Location": Handler.dead + "/x"})
        elif path == "/redir-404":
            self.send(302, b"", extra={"Location": "/missing"})
        elif path == "/redir-file":
            self.send(302, b"", extra={"Location": "file:///etc/passwd"})
        else:
            self.send(404)


class QuietServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):  # 用戶端主動中止是測試的一部分
        pass


def start():
    srv = QuietServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


class FetchTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv_a, cls.a = start()
        cls.srv_b, cls.b = start()
        Handler.peer = cls.b

    @classmethod
    def tearDownClass(cls):
        for s in (cls.srv_a, cls.srv_b):
            s.shutdown()
            s.server_close()

    def setUp(self):
        Handler.flaky.clear()
        Handler.seen_agents.clear()
        self.sleeps = []

    def fetch(self, path, **kw):
        kw.setdefault("sleep", self.sleeps.append)
        return hf.fetch(self.a + path, **kw)


class BasicsTest(FetchTestBase):
    def test_ok(self):
        r = self.fetch("/ok")
        self.assertEqual((r.status, r.body, r.via), (200, b"<rss></rss>", "default"))

    def test_limit_constant_is_10mb(self):
        self.assertEqual(hf.MAX_RESPONSE_BYTES, 10 * 1024 * 1024)
        self.assertEqual(hf.DEFAULT_TIMEOUT, 30)

    def test_rejects_non_http_scheme(self):
        for url in ("file:///etc/passwd", "ftp://example.com/x", "gopher://x/"):
            with self.assertRaises(hf.FetchError) as cm:
                hf.fetch(url)
            self.assertEqual(cm.exception.kind, "config")


class RetryTest(FetchTestBase):
    def test_retries_transient_5xx_with_exponential_backoff(self):
        r = self.fetch("/flaky", retries=2, backoff=0.5)
        self.assertEqual(r.body, b"fine")
        self.assertEqual(self.sleeps, [0.5, 1.0])

    def test_gives_up_after_retries(self):
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/always503", retries=2, browser_retry=False)
        self.assertEqual((cm.exception.kind, cm.exception.status), ("http", 503))
        self.assertEqual(len(Handler.seen_agents), 3)

    def test_permanent_4xx_not_retried(self):
        with self.assertRaises(hf.FetchError):
            self.fetch("/notfound", retries=3, browser_retry=False)
        self.assertEqual(len(Handler.seen_agents), 1)
        self.assertEqual(self.sleeps, [])

    def test_timeout_is_reported_as_timeout(self):
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/slow", timeout=0.2, retries=1, browser_retry=False)
        self.assertEqual(cm.exception.kind, "timeout")
        self.assertEqual(len(self.sleeps), 1)

    def test_connection_refused_is_network_error(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        with self.assertRaises(hf.FetchError) as cm:
            hf.fetch(f"http://127.0.0.1:{port}/", retries=0, browser_retry=False)
        self.assertEqual(cm.exception.kind, "network")


class BrowserHeaderTest(FetchTestBase):
    def test_browser_headers_used_when_default_blocked(self):
        r = self.fetch("/ua-gate", retries=0)
        self.assertEqual(r.via, "browser")
        self.assertIn("改用瀏覽器標頭備援", r.notes[0])

    def test_browser_retry_can_be_disabled(self):
        with self.assertRaises(hf.FetchError):
            self.fetch("/ua-gate", retries=0, browser_retry=False)


class HtmlFingerprintTest(FetchTestBase):
    """回 HTML 時每次嘗試留一份指紋(M4 第 17 張;擁有者 2026-12-03 裁示)。"""

    def test_both_header_sets_leave_a_fingerprint_on_the_error(self):
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/html-gate-cookies?token=s3cret", expect="feed")
        seen = cm.exception.html_seen
        self.assertEqual([s["via"] for s in seen], ["default", "browser"])
        first = dict(seen[0])
        self.assertIsInstance(first.pop("ms"), int)
        self.assertEqual(first, {
            "url": self.a + "/html-gate-cookies", "via": "default", "status": 200,
            "bytes": len(b"<!DOCTYPE html><html><head><title>Just a\n  moment...</title></head></html>"),
            "server": "cloudflare", "contentType": "text/html; charset=UTF-8", "cfRay": True,
            "cfMitigated": "challenge", "cookieNames": ["__cf_bm", "cf_chl_rc"], "title": "Just a moment..."})

    def test_a_rescue_by_browser_headers_keeps_the_default_attempts_fingerprint(self):
        r = self.fetch("/html-gate", expect="feed")
        self.assertEqual([(s["via"], s["status"], s["title"], s["cfRay"], s["cfMitigated"]) for s in r.html_seen],
                         [("default", 200, "One moment, please...", False, None)])

    def test_a_plain_success_has_no_fingerprints(self):
        self.assertEqual(self.fetch("/ok", expect="feed").html_seen, [])

    def test_each_fingerprint_times_its_own_attempt(self):
        ticks = iter([10.0, 10.25, 11.0, 11.75])
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/captcha", expect="feed", monotonic=lambda: next(ticks))
        self.assertEqual([s["ms"] for s in cm.exception.html_seen], [250, 750])

    def test_the_title_is_cut_to_80_characters_and_a_missing_title_is_empty(self):
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/html-long-title", expect="feed", browser_retry=False)
        self.assertEqual(cm.exception.html_seen[0]["title"], "長" * 80)
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/captcha", expect="feed", browser_retry=False)
        self.assertEqual(cm.exception.html_seen[0]["title"], "")

    def test_header_values_and_cookie_names_are_capped(self):
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/html-huge-headers", expect="feed", browser_retry=False)
        mark = cm.exception.html_seen[0]
        self.assertEqual((mark["server"], mark["cfMitigated"]), ("S" * hf.HEADER_VALUE_MAX, "m" * hf.HEADER_VALUE_MAX))
        self.assertEqual(mark["contentType"], ("text/html; x=" + "t" * 5000)[:hf.HEADER_VALUE_MAX])
        self.assertEqual(len(mark["cookieNames"]), hf.COOKIE_NAMES_MAX)
        self.assertEqual({len(name) for name in mark["cookieNames"]}, {hf.HEADER_VALUE_MAX})

    def test_a_key_echoed_in_the_title_is_scrubbed_at_the_fetch_layer(self):
        """直接呼叫 `fetch` 的(例如看門狗)不經 `sc.tracked`:抓取層自己就要清掉金鑰。"""
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/html-echo-key", expect="json", browser_retry=False, auth_headers={"apiKey": "k-SECRET-42"})
        self.assertEqual(cm.exception.html_seen[0]["title"], "key=***")

    def test_a_budget_stop_after_an_html_attempt_keeps_its_fingerprint(self):
        left = iter([5.0, 0.0])
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/captcha", expect="feed", time_left=lambda: next(left, 0))
        self.assertEqual((cm.exception.kind, [s["via"] for s in cm.exception.html_seen]), ("budget", ["default"]))

    def test_other_failures_carry_no_fingerprints(self):
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/notfound", retries=0, browser_retry=False)
        self.assertEqual(cm.exception.html_seen, [])


class SizeLimitTest(FetchTestBase):
    def test_exact_limit_accepted_over_limit_rejected(self):
        self.assertEqual(len(self.fetch("/echo", max_bytes=10_000).body) > 0, True)
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/echo", max_bytes=10)
        self.assertEqual(cm.exception.kind, "too_large")

    def test_boundary_exactly_at_limit_ok_one_over_rejected(self):
        for path in ("/exact", "/exact-stream"):
            with self.subTest(path=path, n="limit"):
                self.assertEqual(len(self.fetch(f"{path}?n=1000", max_bytes=1000).body), 1000)
            with self.subTest(path=path, n="limit+1"), self.assertRaises(hf.FetchError) as cm:
                self.fetch(f"{path}?n=1001", max_bytes=1000)
            self.assertEqual(cm.exception.kind, "too_large")
        # 跨多個分段(64 KB)的邊界
        n = 64 * 1024 * 2
        self.assertEqual(len(self.fetch(f"/exact-stream?n={n}", max_bytes=n).body), n)
        with self.assertRaises(hf.FetchError):
            self.fetch(f"/exact-stream?n={n + 1}", max_bytes=n)

    def test_streaming_body_aborted_without_reading_everything(self):
        SERVED_BYTES["n"] = 0
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/big", max_bytes=128 * 1024, browser_retry=True)
        self.assertEqual(cm.exception.kind, "too_large")
        threading.Event().wait(0.3)
        # 伺服器想送 100 MB;用戶端中止後最多只會被緩衝區吸收一小部分
        self.assertLess(SERVED_BYTES["n"], 20 * 1024 * 1024)

    def test_declared_length_over_limit_rejected_before_body(self):
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/big-declared")
        self.assertEqual(cm.exception.kind, "too_large")

    def test_too_large_is_not_retried(self):
        with self.assertRaises(hf.FetchError):
            self.fetch("/big-declared", retries=3)
        self.assertEqual(self.sleeps, [])


class HtmlDetectionTest(FetchTestBase):
    def test_captcha_html_is_failure_when_feed_expected(self):
        for path in ("/captcha", "/xhtml-captcha"):
            with self.subTest(path=path), self.assertRaises(hf.FetchError) as cm:
                self.fetch(path, expect="feed", retries=0)
            self.assertEqual(cm.exception.kind, "html")

    def test_captcha_html_is_failure_when_json_expected(self):
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/captcha", expect="json", retries=0)
        self.assertEqual(cm.exception.kind, "html")

    def test_html_from_the_default_headers_is_retried_with_browser_headers(self):     # M4 第 16 張
        r = self.fetch("/html-gate", expect="feed")
        self.assertEqual((r.body, r.via, r.attempts), (b"<rss></rss>", "browser", 2))
        self.assertIn("改用瀏覽器標頭備援", r.notes[0])
        self.assertEqual(self.sleeps, [], "HTML 不是暫時性錯誤:同一組標頭不重試、不等待")

    def test_html_under_both_header_sets_fails_as_html_after_two_attempts(self):
        Handler.seen_agents.clear()
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/captcha", expect="feed")
        self.assertEqual((cm.exception.kind, cm.exception.status), ("html", 200))
        self.assertEqual(len(Handler.seen_agents), 2)
        self.assertIn("Mozilla", Handler.seen_agents[1])

    def test_html_accepted_when_nothing_expected(self):
        self.assertEqual(self.fetch("/captcha").status, 200)

    def test_feed_with_html_content_type_is_not_html(self):
        self.assertEqual(self.fetch("/html-served-feed", expect="feed").status, 200)

    def test_real_json_and_feed_pass(self):
        self.assertEqual(self.fetch("/json", expect="json").body, b'{"a": 1}')
        self.assertEqual(self.fetch("/ok", expect="feed").status, 200)

    def test_looks_like_html_unit(self):
        yes = [b"<!DOCTYPE html><html>", b"\xef\xbb\xbf  <HTML lang=en>", b"<!-- c --><html>",
               b'<?xml version="1.0"?><!DOCTYPE html><html>']
        no = [b"<rss version='2'>", b'{"a":1}', b"[1]", b"<feed xmlns=...>", b"<rdf:RDF>",
              b"", b"plain text", b"<rss><channel><description>&lt;html&gt;</description>"]
        for b in yes:
            self.assertTrue(hf.looks_like_html(b), b)
        for b in no:
            self.assertFalse(hf.looks_like_html(b), b)


class AuthRedirectTest(FetchTestBase):
    AUTH = {"Authorization": f"Bearer {FAKE_KEY}", "X-API-KEY": FAKE_KEY}

    def headers_seen(self, path):
        return json.loads(self.fetch(path, auth_headers=self.AUTH).body)

    def test_auth_sent_on_direct_request(self):
        h = self.headers_seen("/echo")
        self.assertEqual(h["x-api-key"], FAKE_KEY)
        self.assertEqual(h["authorization"], f"Bearer {FAKE_KEY}")

    def test_auth_kept_on_same_origin_redirect(self):
        h = self.headers_seen("/redir-same")
        self.assertEqual(h["x-api-key"], FAKE_KEY)
        self.assertEqual(h["authorization"], f"Bearer {FAKE_KEY}")

    def test_auth_dropped_on_cross_origin_redirect(self):
        h = self.headers_seen("/redir-cross")
        self.assertNotIn("x-api-key", h)
        self.assertNotIn("authorization", h)
        self.assertNotIn(FAKE_KEY, json.dumps(h))

    def test_cookie_also_dropped_cross_origin(self):
        r = self.fetch("/redir-cross", headers={"Cookie": "s=1"}, auth_headers=self.AUTH)
        self.assertNotIn("cookie", json.loads(r.body))

    def test_non_auth_headers_survive_cross_origin(self):
        r = self.fetch("/redir-cross", headers={"X-Trace": "t"}, auth_headers=self.AUTH)
        self.assertEqual(json.loads(r.body)["x-trace"], "t")

    def test_redirect_loop_and_foreign_scheme_rejected(self):
        for path in ("/redir-loop", "/redir-file"):
            with self.subTest(path=path), self.assertRaises(hf.FetchError) as cm:
                self.fetch(path, retries=0, browser_retry=False)
            self.assertEqual(cm.exception.kind, "redirect")


class FetchRoutesTest(FetchTestBase):
    """真的走本機伺服器:測試伺服器在 127.0.0.1,所以每一跳的位址類別都是 loopback。"""

    def test_direct_fetch_reports_the_peer_class(self):
        r = self.fetch("/json?k=1")
        self.assertEqual(r.routes, [{"url": self.a + "/json", "final": self.a + "/json", "via": "default",
                                     "redirects": 0, "hosts": ["127.0.0.1"], "downgraded": False,
                                     "peers": ["loopback"]}])

    def test_redirect_is_reported_with_every_hop(self):
        r = self.fetch("/redir-cross")
        self.assertEqual(r.routes, [{"url": self.a + "/redir-cross", "final": self.b + "/echo", "via": "default",
                                     "redirects": 1, "hosts": ["127.0.0.1"], "downgraded": False,
                                     "peers": ["loopback", "loopback"]}])

    def test_failed_fetch_carries_its_routes(self):
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/redir-loop", retries=0, browser_retry=False)
        (mark,) = cm.exception.routes
        self.assertEqual(mark["redirects"], hf.MAX_REDIRECTS)
        self.assertEqual(mark["peers"], ["loopback"] * (hf.MAX_REDIRECTS + 1))

    def test_http_error_after_a_redirect_carries_the_route(self):
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/redir-404", retries=0, browser_retry=False)
        (mark,) = cm.exception.routes
        self.assertEqual((mark["redirects"], mark["final"]), (1, self.a + "/missing"))

    def test_identical_routes_from_retries_are_kept_once(self):
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/always503", retries=2, browser_retry=False)
        self.assertEqual(len(cm.exception.routes), 1)

    def test_each_strategy_that_took_a_different_route_is_kept(self):
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/always503", retries=0, browser_retry=True)
        self.assertEqual([m["via"] for m in cm.exception.routes], ["default", "browser"])

    def test_connection_refused_leaves_no_route(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        with self.assertRaises(hf.FetchError) as cm:
            hf.fetch(f"http://127.0.0.1:{port}/", retries=0, browser_retry=False)
        self.assertEqual(cm.exception.routes, [])

    def test_redirect_to_a_host_that_does_not_answer_still_shows_the_redirect(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        Handler.dead = f"http://127.0.0.1:{s.getsockname()[1]}"
        s.close()
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/redir-dead", retries=0, browser_retry=False)
        (mark,) = cm.exception.routes
        self.assertEqual((mark["redirects"], mark["final"], mark["peers"]),
                         (1, Handler.dead + "/x", ["loopback", "unknown"]))

    def test_redirect_to_an_unsupported_address_is_recorded(self):
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/redir-file", retries=0, browser_retry=False)
        self.assertEqual(cm.exception.kind, "redirect")
        (mark,) = cm.exception.routes
        self.assertEqual((mark["redirects"], mark["final"], mark["hosts"], mark["peers"]),
                         (1, "file:///etc/passwd", ["127.0.0.1", ""], ["loopback", "unknown"]))

    def test_a_broken_record_never_breaks_the_fetch(self):
        with mock.patch.object(hf, "route_mark", side_effect=RuntimeError("boom")):
            r = self.fetch("/redir-same")
        self.assertEqual((r.status, r.routes), (200, []))
        with mock.patch.object(hf, "route_mark", side_effect=RuntimeError("boom")), \
                self.assertRaises(hf.FetchError) as cm:
            self.fetch("/always503", retries=0, browser_retry=False)
        self.assertEqual((cm.exception.kind, cm.exception.routes), ("http", []))

    def test_running_out_of_budget_keeps_the_routes_seen_so_far(self):
        left = iter([10, 10])      # 第一次嘗試前、退避時各問一次;之後就是用完
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch("/always503", retries=1, browser_retry=False, time_left=lambda: next(left, 0))
        self.assertEqual(cm.exception.kind, "budget")
        self.assertEqual([m["final"] for m in cm.exception.routes], [self.a + "/always503"])

    def test_fake_opener_without_hops_gives_no_routes(self):
        with mock.patch.object(hf, "_open_once", lambda *a: (200, {}, b"{}", a[0])):
            self.assertEqual(hf.fetch("https://a.example/x").routes, [])


class SecretHygieneTest(FetchTestBase):
    def test_auth_from_env(self):
        self.assertEqual(hf.auth_from_env("X-API-KEY", "K", environ={"K": f" {FAKE_KEY} "}),
                         {"X-API-KEY": FAKE_KEY})
        self.assertEqual(hf.auth_from_env("Authorization", "K", prefix="Bearer ", environ={"K": "v"}),
                         {"Authorization": "Bearer v"})
        for env in ({}, {"K": ""}, {"K": "  "}):
            with self.assertRaises(hf.MissingSecret) as cm:
                hf.auth_from_env("X", "K", environ=env)
            self.assertEqual(cm.exception.env_var, "K")

    def test_safe_url_strips_userinfo_query_fragment(self):
        u = hf.safe_url(f"https://user:{FAKE_KEY}@example.com:8443/p/a?api_key={FAKE_KEY}#f")
        self.assertEqual(u, "https://example.com:8443/p/a")
        self.assertEqual(hf.safe_url("http://[::1]:80/x?y=1"), "http://[::1]:80/x")

    def test_errors_and_logs_never_contain_secrets_or_credentialed_urls(self):
        log_stream = io.StringIO()
        handler = logging.StreamHandler(log_stream)
        hf.log.addHandler(handler)
        old = hf.log.level
        hf.log.setLevel(logging.DEBUG)
        self.addCleanup(hf.log.removeHandler, handler)
        self.addCleanup(hf.log.setLevel, old)
        auth = {"X-API-KEY": FAKE_KEY}
        cases = [
            f"/always503?api_key={FAKE_KEY}", f"/notfound?token={FAKE_KEY}",
            f"/big-declared?k={FAKE_KEY}", f"/redir-loop?k={FAKE_KEY}",
            f"/slow?k={FAKE_KEY}",
        ]
        for path in cases:
            with self.subTest(path=path):
                with self.assertRaises(hf.FetchError) as cm:
                    hf.fetch(self.a + path, auth_headers=auth, retries=0, timeout=0.2, sleep=lambda s: None)
                text = f"{cm.exception} {cm.exception!r} {cm.exception.args}"
                self.assertNotIn(FAKE_KEY, text)
                self.assertNotIn("api_key", text)
        refused = socket.socket()
        refused.bind(("127.0.0.1", 0))
        port = refused.getsockname()[1]
        refused.close()
        with self.assertRaises(hf.FetchError) as cm:
            hf.fetch(f"http://u:{FAKE_KEY}@127.0.0.1:{port}/x?k={FAKE_KEY}", retries=0)
        self.assertNotIn(FAKE_KEY, f"{cm.exception!r}")
        self.assertNotIn(FAKE_KEY, log_stream.getvalue())
        self.assertIn("fetch", log_stream.getvalue())  # 確認日誌真的有收到東西

    def test_invalid_header_name_or_url_becomes_config_error_with_fixed_message(self):
        for kw in ({"auth_headers": {"": "v"}}, {"auth_headers": {"A:B": "v"}}):
            with self.subTest(kw=kw), self.assertRaises(hf.FetchError) as cm:
                hf.fetch(self.a + "/ok", retries=0, **kw)
            self.assertEqual(cm.exception.kind, "config")
            self.assertEqual(str(cm.exception), f"請求參數不合法:{self.a}/ok")
        with self.assertRaises(hf.FetchError) as cm:   # 埠號超出範圍:底層丟 ValueError
            hf.fetch(f"http://u:{FAKE_KEY}@127.0.0.1:99999/x?k={FAKE_KEY}", retries=0)
        self.assertEqual((cm.exception.kind, str(cm.exception)), ("config", "請求參數不合法:<invalid-url>"))

    def test_scrub_masks_known_secret_in_messages(self):
        self.assertEqual(hf._scrub(f"x {FAKE_KEY} y", [FAKE_KEY, ""]), "x *** y")


class FakeProc:
    def __init__(self, out=b"hello200", rc=0):
        self.stdin = io.BytesIO()
        self._in = self.stdin
        self.stdout = io.BytesIO(out)
        self.stderr = io.BytesIO()
        self.returncode = rc
        self.killed = False

    def wait(self, timeout=None):
        return self.returncode

    def kill(self):
        self.killed = True


class SubprocessFallbackTest(unittest.TestCase):
    def run_fetch(self, proc, auth=None, **kw):
        calls = []

        def runner(argv, **k):
            calls.append(argv)
            # 關閉 stdin 前先保存內容
            orig_close = proc.stdin.close
            proc.stdin.close = lambda: setattr(proc, "sent", proc.stdin.getvalue())
            proc._orig = orig_close
            return proc
        kw.setdefault("sleep", lambda s: None)
        # 用不可連線的埠讓前兩個策略失敗,逼到子程序備援
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        resp = hf.fetch(f"http://127.0.0.1:{port}/feed", auth_headers=auth, retries=0,
                        subprocess_fallback=True, subprocess_runner=runner, **kw)
        return resp, calls[0]

    def test_used_as_last_resort_and_secret_stays_off_argv(self):
        proc = FakeProc()
        resp, argv = self.run_fetch(proc, auth={"X-API-KEY": FAKE_KEY})
        self.assertEqual((resp.body, resp.status, resp.via), (b"hello", 200, "subprocess"))
        self.assertEqual(argv[0], "curl")
        self.assertNotIn(FAKE_KEY, " ".join(argv))
        self.assertIn(FAKE_KEY, proc.sent.decode())      # 金鑰只走標準輸入
        self.assertNotIn("--location", argv)              # 帶認證不追蹤重新導向
        self.assertIn("改用外部子程序備援", resp.notes[0])

    def test_bad_header_rejected_up_front_without_echoing_value(self):
        secret = FAKE_KEY + "\noutput = /tmp/pwn"
        for kw in ({"auth_headers": {"X-API-KEY": secret}}, {"headers": {"X-A": secret}},
                   {"auth_headers": {"X\nBad": "v"}}, {"auth_headers": {"": "v"}},
                   {"auth_headers": {"A:B": "v"}}, {"auth_headers": {"X": "a\0b"}}):
            with self.subTest(kw=kw), self.assertRaises(hf.FetchError) as cm:
                hf.fetch("http://127.0.0.1:9/", subprocess_fallback=True, **kw)
            self.assertEqual(cm.exception.kind, "config")
            self.assertNotIn(FAKE_KEY, f"{cm.exception!r}")

    def test_curl_config_escaping_blocks_line_injection(self):
        proc = FakeProc()
        hf._fetch_subprocess("http://h/x", {}, {"X-API-KEY": 'a"\noutput = "/tmp/pwn'}, 5, 100,
                             lambda argv, **k: setattr(proc.stdin, "close", lambda: setattr(
                                 proc, "sent", proc.stdin.getvalue())) or proc)
        lines = proc.sent.decode().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(l.startswith(("url = ", "header = ")) for l in lines))
        self.assertIn('a\\" output', lines[1])

    def test_curl_does_not_inherit_the_source_keys(self):                                       # M4 第 20 張
        """收集步驟綁了來源金鑰(collect.yml);curl 子程序拿到的環境去掉它們,其餘(例如 PATH)照留。"""
        seen = {}

        def runner(argv, **kw):
            seen.update(kw)
            return FakeProc()
        keys = {name: f"value-of-{name}" for name in hf.SOURCE_KEY_ENVS}
        with mock.patch.dict(os.environ, {**keys, "NVD_API_KEY": "nvd-value", "PATH": "/usr/bin:/bin"}):
            hf._fetch_subprocess("http://h/x", {}, {}, 5, 100, runner)
        self.assertIn("env", seen, "Popen 沒拿到 env=,會繼承全部環境變數")
        self.assertEqual(set(seen["env"]) & set(hf.SOURCE_KEY_ENVS), set())
        self.assertNotIn("NVD_API_KEY", seen["env"])                              # 寫死名稱:常數被清空時也擋得到
        self.assertEqual(seen["env"]["PATH"], "/usr/bin:/bin")

    def test_follows_redirects_only_without_auth(self):
        _, argv = self.run_fetch(FakeProc())
        self.assertIn("--location", argv)

    def test_disabled_by_default(self):
        with mock.patch("subprocess.Popen") as popen:
            s = socket.socket()
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
            s.close()
            with self.assertRaises(hf.FetchError):
                hf.fetch(f"http://127.0.0.1:{port}/", retries=0)
            popen.assert_not_called()

    def test_failure_modes(self):
        for out, rc, kind in ((b"", 28, "timeout"), (b"", 7, "network"), (b"nope404", 0, "http")):
            with self.subTest(kind=kind), self.assertRaises(hf.FetchError) as cm:
                self.run_fetch(FakeProc(out, rc))
            self.assertEqual(cm.exception.kind, kind)

    def test_oversize_killed(self):
        proc = FakeProc(b"x" * 100)
        with self.assertRaises(hf.FetchError) as cm:
            self.run_fetch(proc, max_bytes=10)
        self.assertEqual(cm.exception.kind, "too_large")
        self.assertTrue(proc.killed)

    def test_missing_curl_binary(self):
        def runner(*a, **k):
            raise FileNotFoundError("curl")
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        with self.assertRaises(hf.FetchError) as cm:
            hf.fetch(f"http://127.0.0.1:{port}/", retries=0, subprocess_fallback=True,
                     subprocess_runner=runner)
        self.assertEqual(cm.exception.kind, "network")


class TimeBudgetTest(unittest.TestCase):
    """M3 第 03 張(M2 報告 L2-08):`time_left` 給了就由底層強制——每次嘗試前看剩餘時間,用完就不再連線。

    不連網:底層連線 `_open_once` 換成假的,時鐘由測試推進。每次「逾時」的嘗試耗掉它拿到的逾時秒數。
    最短逾時 5 秒取自 `source_contract.Budget.timeout` 的下限(預算快用完時不給更短的逾時,以免製造假失敗)。
    """

    URL = "https://example.test/feed"

    def setUp(self):
        self.clock = 0.0
        self.timeouts = []
        self.sleeps = []

    def left(self, budget):
        return lambda: budget - self.clock

    def hang(self, url, headers, timeout, max_bytes, strip_names):
        self.timeouts.append(timeout)
        self.clock += timeout
        raise TimeoutError("timed out")

    def ok(self, url, headers, timeout, max_bytes, strip_names):
        self.timeouts.append(timeout)
        return 200, {"Content-Type": "application/json"}, b"{}", url

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.clock += seconds

    def fetch(self, opener, **kwargs):
        with mock.patch.object(hf, "_open_once", opener):
            return hf.fetch(self.URL, sleep=self.sleep, **kwargs)

    def test_without_a_budget_nothing_changes(self):
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch(self.hang, timeout=30, retries=2, browser_retry=True)
        self.assertEqual(cm.exception.kind, "timeout")
        self.assertEqual(self.timeouts, [30] * 6)                    # 兩種標頭各 3 次:一個不回應的網址耗 183 秒
        self.assertEqual(self.sleeps, [0.5, 1.0, 0.5, 1.0])

    def test_the_timeout_of_an_attempt_never_exceeds_what_is_left(self):
        self.fetch(self.ok, timeout=30, time_left=self.left(12))
        self.assertEqual(self.timeouts, [12])

    def test_a_shorter_timeout_asked_by_the_caller_is_kept(self):
        self.fetch(self.ok, timeout=8, time_left=self.left(100))
        self.assertEqual(self.timeouts, [8])

    def test_the_floor_never_raises_a_timeout_the_caller_set_lower(self):
        self.fetch(self.ok, timeout=2, time_left=self.left(100))
        self.fetch(self.ok, timeout=2, time_left=self.left(1))
        self.assertEqual(self.timeouts, [2, 2])

    def test_what_is_left_is_read_again_before_every_attempt(self):
        with self.assertRaises(hf.FetchError):
            self.fetch(self.hang, timeout=30, retries=2, browser_retry=False, time_left=self.left(70))
        # 70 秒:第一次 30;退避 0.5 後剩 39.5 → 30;退避 1 後剩 8.5 → 8.5
        self.assertEqual(self.timeouts, [30, 30, 8.5])

    def test_close_to_the_end_the_timeout_does_not_go_below_five_seconds(self):
        self.fetch(self.ok, timeout=30, time_left=self.left(1.5))
        self.assertEqual(self.timeouts, [5])

    def test_once_nothing_is_left_no_connection_is_made(self):
        for remaining in (0, -3):
            with self.subTest(remaining=remaining):
                self.timeouts.clear()
                with self.assertRaises(hf.FetchError) as cm:
                    self.fetch(self.ok, timeout=30, time_left=self.left(remaining))
                self.assertEqual(cm.exception.kind, "budget")
                self.assertIn("時間額度用盡", str(cm.exception))
                self.assertEqual(self.timeouts, [])

    def test_a_hanging_url_stops_within_the_budget_plus_the_floor(self):
        """整張票的重點:120 秒的預算,不回應的網址不得再耗 183 秒。"""
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch(self.hang, timeout=30, retries=2, browser_retry=True, time_left=self.left(120))
        self.assertEqual(cm.exception.kind, "budget")
        self.assertLessEqual(self.clock, 120 + 5)
        self.assertIn("逾時:", str(cm.exception))                # 說得出用盡之前最後一次失敗的原因

    def test_the_backoff_wait_is_cut_to_what_is_left(self):
        def fail_fast(url, headers, timeout, max_bytes, strip_names):
            self.timeouts.append(timeout)
            self.clock += 10
            raise TimeoutError("timed out")

        with self.assertRaises(hf.FetchError):
            self.fetch(fail_fast, timeout=30, retries=2, backoff=8, browser_retry=False, time_left=self.left(13))
        self.assertEqual(self.sleeps, [3])                           # 剩 3 秒,不等滿 8 秒

    def test_running_out_does_not_move_on_to_the_browser_headers(self):
        with self.assertRaises(hf.FetchError) as cm:
            self.fetch(self.hang, timeout=30, retries=0, browser_retry=True, time_left=self.left(30))
        self.assertEqual(cm.exception.kind, "budget")
        self.assertEqual(len(self.timeouts), 1)

    def test_the_subprocess_fallback_gets_the_same_bounded_timeout(self):
        seen = []

        def refuse(url, headers, timeout, max_bytes, strip_names):
            raise hf.FetchError("http", "blocked", status=403)

        def via_curl(url, headers, auth, timeout, max_bytes, runner):
            seen.append(timeout)
            return 200, {}, b"{}", url

        with mock.patch.object(hf, "_open_once", refuse), mock.patch.object(hf, "_fetch_subprocess", via_curl):
            hf.fetch(self.URL, timeout=30, retries=0, subprocess_fallback=True, time_left=self.left(9))
        self.assertEqual(seen, [9])

    def test_the_budget_message_never_carries_the_query_string(self):
        with self.assertRaises(hf.FetchError) as cm:
            with mock.patch.object(hf, "_open_once", self.ok):
                hf.fetch(self.URL + "?token=SECRET123", time_left=lambda: 0)
        self.assertNotIn("SECRET123", str(cm.exception))


class StdlibOnlyTest(unittest.TestCase):
    """AC-Z01、INV-70:後端與測試只 import 標準函式庫;沒有相依宣告檔。"""

    def test_imports_are_stdlib_or_local(self):
        # 本地模組:頂層套件,加上 tests/、tools/ 同層實際存在的 .py(測試之間會互相 import)
        local = {"collector", "publisher", "tools", "tests"}
        local |= {p.stem for d in ("tests", "tools") for p in (ROOT / d).glob("*.py")}
        bad = []
        for d in ("collector", "publisher", "tools", "tests"):
            for f in (ROOT / d).glob("*.py"):
                for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                    names = []
                    if isinstance(node, ast.Import):
                        names = [a.name for a in node.names]
                    elif isinstance(node, ast.ImportFrom) and node.level == 0:
                        names = [node.module]
                    for n in names:
                        top = n.split(".")[0]
                        if top not in sys.stdlib_module_names and top not in local:
                            bad.append(f"{f.name}: {n}")
        self.assertEqual(bad, [])

    def test_no_dependency_manifests(self):
        names = ("requirements*.txt", "pyproject.toml", "Pipfile", "Pipfile.lock", "setup.py",
                 "setup.cfg", "poetry.lock", "package.json", "environment.yml")
        found = [p.name for pat in names for p in ROOT.rglob(pat)
                 if ".git" not in p.parts and "node_modules" not in p.parts]
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
