"""來源 `greynoise`:正確回報「未設定」(SPEC §4.2 T3、§4.3;M4 第 11 張)。非關鍵來源。

擁有者 2026-11-29 決定不訂付費方案,富化不實作:沒有金鑰記 `unconfigured` 並說明原因;有金鑰時只打一次金絲雀查詢,
分辨「金鑰無效」(401 → `error`)與「方案不含 CVE 端點」(402/403/404 → `unconfigured`)。全部用假的 fetch,不連外網。
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import greynoise, http_fetch, source_contract as sc  # noqa: E402

KEY = "gn-secret-key-123"


def one_round(fetch, environ):
    run = sc.Run()
    items = run.collect(greynoise.SPEC, lambda ctx: greynoise.collect(ctx, fetch, environ=environ),
                        secrets=greynoise.secrets(environ))
    return run.health["greynoise"], items


def no_fetch(calls):
    def fetch(url, **kw):
        calls.append(url)
        raise AssertionError("不該發出請求")
    return fetch


def fetch_failing_with(status, calls):
    """假的 fetch:記下 `(網址, 參數)`;`status` 是 HTTP 錯誤碼時照 `http_fetch` 的樣子丟 `FetchError`。"""
    def fetch(url, **kw):
        calls.append((url, kw))
        raise http_fetch.FetchError("http", f"HTTP {status}:{http_fetch.safe_url(url)}", status=status)
    return fetch


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status = body, status


def fetch_ok(calls):
    def fetch(url, **kw):
        calls.append((url, kw))
        return Resp(b'{"cve_id": "CVE-2024-3400"}')
    return fetch


class NoKeyTest(unittest.TestCase):
    def test_missing_or_blank_key_is_unconfigured_with_the_reason_and_no_request(self):
        for environ in ({}, {"GREYNOISE_API_KEY": "  "}):
            with self.subTest(environ=environ):
                calls = []
                health, items = one_round(no_fetch(calls), environ)
                self.assertEqual((health.status, items, calls), ("unconfigured", [], []))
                self.assertEqual(health.error, "未設定 GREYNOISE_API_KEY;擁有者 2026-11-29 決定不訂付費方案"
                                               "(社群方案沒有 CVE 端點),富化未實作")


class CanaryTest(unittest.TestCase):
    def test_401_is_an_error_asking_to_renew_the_key(self):
        calls = []
        health, items = one_round(fetch_failing_with(401, calls), {"GREYNOISE_API_KEY": f" {KEY} "})
        self.assertEqual((health.status, items), ("error", []))
        self.assertEqual(health.error, "KeyRejected: 金鑰無效或已過期,請更新 GREYNOISE_API_KEY(金絲雀查詢 HTTP 401)")
        self.assertNotIn(KEY, health.error)
        [(url, kw)] = calls
        self.assertEqual(url, "https://api.greynoise.io/v3/cves/CVE-2024-3400")
        self.assertEqual(kw["auth_headers"], {"key": KEY})
        self.assertEqual(kw["timeout"], greynoise.REQUEST_TIMEOUT_SEC)     # 經 ctx.budget.timeout,剩餘預算足夠時就是上限
        self.assertEqual(kw["expect"], "json")              # 回 HTML 時抓取層才會算失敗、改用瀏覽器標頭重試

    def test_402_403_404_mean_a_community_plan_without_the_cve_endpoint(self):
        for status in (402, 403, 404):
            with self.subTest(status=status):
                health, items = one_round(fetch_failing_with(status, []), {"GREYNOISE_API_KEY": KEY})
                self.assertEqual((health.status, items), ("unconfigured", []))
                self.assertEqual(health.error, "金鑰有效但為社群方案,沒有 CVE 端點;富化需付費方案"
                                               f"(擁有者 2026-11-29 決定不訂),未實作(金絲雀查詢 HTTP {status})")

    def test_200_means_the_plan_has_the_cve_endpoint_but_enrichment_is_not_built(self):
        calls = []
        health, items = one_round(fetch_ok(calls), {"GREYNOISE_API_KEY": KEY})
        self.assertEqual((health.status, items, len(calls)), ("unconfigured", [], 1))
        self.assertEqual(health.error, "金鑰可用 CVE 端點,但富化未實作")

    def test_other_failures_are_errors(self):
        """鎖住現有行為:401 與社群方案以外的抓取失敗照原樣往上丟,由 `Run.collect` 記 `error`。"""
        failures = (http_fetch.FetchError("http", "HTTP 500:https://api.greynoise.io/v3/cves/CVE-2024-3400", status=500),
                    http_fetch.FetchError("network", "連線失敗:https://api.greynoise.io/v3/cves/CVE-2024-3400"))
        for exc in failures:
            with self.subTest(kind=exc.kind):
                def fetch(url, **kw):
                    raise exc
                health, items = one_round(fetch, {"GREYNOISE_API_KEY": KEY})
                self.assertEqual((health.status, items), ("error", []))
                self.assertEqual(health.error, f"FetchError: {exc}")

    def test_the_key_is_masked_even_if_a_failure_message_carries_it(self):
        def fetch(url, **kw):
            raise RuntimeError(f"意外的失敗,帶著 {kw['auth_headers']['key']}")
        health, _ = one_round(fetch, {"GREYNOISE_API_KEY": KEY})
        self.assertEqual(health.status, "error")
        self.assertNotIn(KEY, health.error)
        self.assertIn("***", health.error)


if __name__ == "__main__":
    unittest.main()
