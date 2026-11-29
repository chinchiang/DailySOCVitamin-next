"""來源 `euvd`:ENISA 歐盟漏洞資料庫的「已遭利用」清單(SPEC §4.2 T1、AC-R 的 `R-EXPLOITED-AUTH`;M4 第 07 張)。

全部用固定資料,不連外網。`tests/fixtures/euvd/` 取自 2026-11-30 的真實回應:`search-slice.json` 是 search 端點第一頁(100 筆)
裁出的 12 筆,保留原順序(依更新日由新到舊)——遭利用日期在 21 天內的 8 筆(其中 4 筆是 2023～2026-10 發布的舊漏洞)、之外的 4 筆;
`exploited-fallback.json` 是舊端點的整份回應(4 筆,沒有產品)。
"""
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import confirmations as cf, dedupe, euvd, http_fetch, judge_chain, judgment as jd  # noqa: E402
from collector import rules_table as rt, source_contract as sc  # noqa: E402
from collector.ids import make_id  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

UTC = timezone.utc
FIXTURES = ROOT / "tests" / "fixtures" / "euvd"
SLICE = (FIXTURES / "search-slice.json").read_bytes()
FALLBACK = (FIXTURES / "exploited-fallback.json").read_bytes()
NOW = datetime(2026, 11, 29, 22, 0, tzinfo=UTC)


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status = body, status


def row(n, *, exploited="Nov 25, 2026, 12:00:00 AM", published="Nov 20, 2026, 1:00:00 AM", updated="Nov 26, 2026, 1:00:00 AM",
        score=9.8, aliases=None, products=(("Acme", "Widget"),), vendors=("Acme",), description="An exploited flaw."):
    """最小的合成紀錄(欄位位置與真實回應相同)。"""
    return {"id": f"EUVD-2026-{n:04d}", "description": description, "datePublished": published, "dateUpdated": updated,
            "exploitedSince": exploited, "baseScore": score, "aliases": f"GHSA-xxxx\nCVE-2026-{n:04d}\n" if aliases is None else aliases,
            "enisaIdProduct": [{"product": {"name": p, "vendor": {"name": v}}, "product_version": "1.0"} for v, p in products],
            "enisaIdVendor": [{"vendor": {"name": v}} for v in vendors]}


def page(rows, total=None):
    return json.dumps({"items": rows, "total": len(rows) if total is None else total}).encode("utf-8")


def serving(table, calls=None):
    def fetch(url, **kw):
        if calls is not None:
            calls.append((url, kw))
        v = table.get(url, http_fetch.FetchError("network", "連線失敗"))
        if isinstance(v, Exception):
            raise v
        return Resp(v)
    return fetch


def one_round(table, now=NOW, calls=None, mono=None):
    run = sc.Run(**({"monotonic": mono} if mono else {}))
    items = run.collect(euvd.SPEC, lambda ctx: euvd.collect(ctx, serving(table, calls), now))
    return run.health["euvd"], items


def first(body):
    return {euvd.page_url(0): body}


class SpecTest(unittest.TestCase):
    def test_the_window_comes_from_the_rules_table(self):
        self.assertEqual((rt.PARAMS["euvdWindowDays"], euvd.WINDOW_DAYS), (21, 21))
        self.assertEqual((euvd.PAGE_SIZE, euvd.MAX_PAGES), (100, 3))                             # SPEC §4.2

    def test_euvd_is_a_tier_one_source_that_is_not_critical(self):
        self.assertEqual((euvd.SPEC.key, euvd.SPEC.tier), ("euvd", 1))
        self.assertNotIn("euvd", sc.CRITICAL_SOURCES)
        self.assertEqual(sc.source_budget_sec("euvd"), 120)

    def test_the_query_asks_for_exploited_entries_without_a_date_filter(self):
        """擁有者 2026-11-30 裁示:視窗看遭利用日期。端點的日期參數篩的是發布日,所以不帶;結果依更新日由新到舊排。"""
        self.assertEqual(euvd.page_url(0), "https://euvdservices.enisa.europa.eu/api/search?exploited=true&size=100&page=0")
        self.assertTrue(euvd.page_url(2).endswith("&page=2"))


class RealSliceTest(unittest.TestCase):
    def test_entries_exploited_in_the_last_21_days_are_kept_whenever_they_were_published(self):
        health, items = one_round(first(SLICE))
        self.assertEqual((health.status, len(items), health.raw, health.notes, health.http), ("ok", 8, 8, [], 200))
        ids = [i["url"].rsplit("/", 1)[1] for i in items]
        self.assertIn("EUVD-2023-29803", ids)                                                   # 2023 年發布、2026-11-25 才列為遭利用
        self.assertNotIn("EUVD-2026-108169", ids)                                               # 10-27 遭利用:視窗外
        self.assertNotIn("EUVD-2020-0037", ids)

    def test_an_item_carries_the_legacy_id_the_product_the_cve_and_the_score(self):
        _, items = one_round(first(SLICE))
        item = next(i for i in items if i["url"].endswith("EUVD-2026-130376"))
        self.assertEqual(item["id"], make_id("euvd", "EUVD-2026-130376"))
        self.assertEqual(item["title"], "EUVD-2026-130376 — Mitel micollab · CVE-2026-133303 — EUVD 確認遭利用漏洞")
        self.assertEqual((item["url"], item["cve"], item["cvss"], item["assets"], item["tier"], item["sourceKey"], item["tags"]),
                         ("https://euvd.enisa.europa.eu/vulnerability/EUVD-2026-130376", "CVE-2026-133303", 9.0, "Mitel micollab", 1, "euvd",
                          ["vuln", "exploited"]))
        self.assertEqual(item["sources"], [{"name": "ENISA EUVD", "url": "https://euvd.enisa.europa.eu"}])
        self.assertEqual((item["date"], item["dateInferred"]), ("2026-11-25T00:00:00+00:00", False))   # 日期是遭利用日期
        self.assertTrue(item["summary"])

    def test_a_product_already_named_after_its_vendor_is_not_repeated(self):
        _, items = one_round(first(SLICE))
        drupal = next(i for i in items if i["url"].endswith("EUVD-2026-135954"))
        self.assertEqual(drupal["assets"], "drupal core")                                       # 三個版本列都是同一個產品

    def test_the_fallback_endpoint_gives_vendor_only_items(self):
        health, items = one_round({euvd.FALLBACK_URL: FALLBACK})
        self.assertEqual((health.status, len(items)), ("ok", 4))
        self.assertTrue(any("備援" in n and "最新數筆" in n for n in health.notes), health.notes)
        self.assertTrue(all(i["tags"] == ["vuln", "exploited"] and i["cve"] for i in items))


class WindowTest(unittest.TestCase):
    def test_the_boundary_is_21_days_before_now(self):
        rows = [row(1, exploited="Nov 8, 2026, 10:00:00 PM"), row(2, exploited="Nov 8, 2026, 9:59:59 PM")]
        _, items = one_round(first(page(rows)))
        self.assertEqual([i["cve"] for i in items], ["CVE-2026-0001"])

    def test_without_an_exploited_date_the_publication_date_decides(self):
        rows = [row(1, exploited=None, published="Nov 20, 2026, 1:00:00 AM"), row(2, exploited="", published="Oct 1, 2026, 1:00:00 AM")]
        _, items = one_round(first(page(rows)))
        self.assertEqual([(i["cve"], i["date"]) for i in items], [("CVE-2026-0001", "2026-11-20T01:00:00+00:00")])

    def test_items_are_newest_first_and_one_id_gives_one_item(self):
        rows = [row(1, exploited="Nov 20, 2026, 12:00:00 AM"), row(2, exploited="Nov 27, 2026, 12:00:00 AM"), row(1, exploited="Nov 20, 2026, 12:00:00 AM")]
        health, items = one_round(first(page(rows)))
        self.assertEqual(([i["cve"] for i in items], health.raw), (["CVE-2026-0002", "CVE-2026-0001"], 3))

    def test_an_exploited_date_that_is_given_but_unusable_skips_the_row_instead_of_falling_back(self):
        """審查發現:遭利用日期「有給但讀不懂或在未來」時,不得無聲改用發布日(日期會再變,或整筆無聲消失)——略過並備註。
        只有欄位沒給才看發布日。"""
        rows = [row(1, exploited="soon"), row(2, exploited="Dec 25, 2026, 12:00:00 AM"), row(3)]
        health, items = one_round(first(page(rows)))
        self.assertEqual([i["cve"] for i in items], ["CVE-2026-0003"])
        self.assertTrue(any("2 筆" in n and "日期" in n for n in health.notes), health.notes)
        health, items = one_round(first(page([row(1, exploited="soon"), row(2, exploited="later")])))   # 發布日可讀也沒用:全部不可用 → 失敗
        self.assertEqual((health.status, items), ("error", []))

    def test_rows_with_no_readable_date_at_all_fail_the_source(self):                           # AC-S04
        rows = [row(1, exploited="soon", published="later"), row(2, exploited=None, published=None)]
        health, items = one_round(first(page(rows)))
        self.assertEqual((health.status, items), ("error", []))

    def test_one_row_with_unreadable_dates_is_skipped_and_noted(self):
        rows = [row(1, exploited="soon", published="later"), row(2)]
        health, items = one_round(first(page(rows)))
        self.assertEqual(([i["cve"] for i in items], health.status), (["CVE-2026-0002"], "ok"))
        self.assertTrue(any("1 筆" in n and "日期" in n for n in health.notes), health.notes)


class FieldTest(unittest.TestCase):
    def only(self, **kw):
        _, items = one_round(first(page([row(1, **kw)])))
        return items[0]

    def test_the_first_cve_alias_is_taken_and_none_is_fine(self):
        self.assertEqual(self.only(aliases="GHSA-a\ncve-2026-12345\nCVE-2026-99999\n")["cve"], "CVE-2026-12345")
        item = self.only(aliases="GHSA-only\n")
        self.assertNotIn("cve", item)
        self.assertEqual(item["title"], "EUVD-2026-0001 — Acme Widget — EUVD 確認遭利用漏洞")

    def test_scores_outside_zero_to_ten_or_not_numbers_are_left_out(self):
        for score in (-1, 11, "9.8", True, None):
            self.assertNotIn("cvss", self.only(score=score), score)
        self.assertEqual(self.only(score=7)["cvss"], 7.0)

    def test_products_are_prefixed_with_their_own_vendor_deduplicated_and_capped_at_three(self):
        item = self.only(products=(("Acme", "Widget"), ("Acme", "Widget"), ("Acme", "Acme Gadget"), ("Beta", "Tool"), ("Beta", "Other")))
        self.assertEqual(item["assets"], "Acme Widget, Acme Gadget, Beta Tool")

    def test_without_products_the_vendors_are_used_and_placeholders_are_ignored(self):
        self.assertEqual(self.only(products=(), vendors=("n/a", "Acme", "Acme"))["assets"], "Acme")
        item = self.only(products=(), vendors=("n/a",))
        self.assertNotIn("assets", item)
        self.assertEqual(item["title"], "EUVD-2026-0001 — CVE-2026-0001 — EUVD 確認遭利用漏洞")

    def test_long_descriptions_are_cut_and_odd_shapes_do_not_raise(self):
        self.assertLessEqual(len(self.only(description="word " * 300)["summary"]), euvd.SUMMARY_MAX)
        odd = row(2)
        odd.update(enisaIdProduct=[None, {"product": "x"}, {"product": {"name": 7}}], enisaIdVendor="x", aliases=None, description=None)
        _, items = one_round(first(page([odd, None, "x"])))
        self.assertEqual([(i["title"], i["summary"]) for i in items], [("EUVD-2026-0002 — EUVD 確認遭利用漏洞", "")])

    def test_an_id_that_is_not_an_euvd_number_is_skipped(self):
        """網址由編號組出:編號不是 `EUVD-年-數字` 的不列(不把外部字串拼進網址)。"""
        bad = row(1)
        bad["id"] = "EUVD-2026-1/../../x?y=1"
        health, items = one_round(first(page([bad, row(2)])))
        self.assertEqual([i["cve"] for i in items], ["CVE-2026-0002"])
        self.assertTrue(any("1 筆" in n and "編號" in n for n in health.notes), health.notes)


class PagingTest(unittest.TestCase):
    """每頁 100、最多 3 頁;這裡把頁面大小縮成 2 來測分頁。"""

    def setUp(self):
        patcher = mock.patch.object(euvd, "PAGE_SIZE", 2)
        patcher.start()
        self.addCleanup(patcher.stop)

    def pages(self, counts, total, **kw):
        table, n = {}, 0
        for pg, count in enumerate(counts):
            table[euvd.page_url(pg)] = page([row(n + k, **kw) for k in range(count)], total=total)
            n += count
        return table

    def test_one_page_is_enough_when_it_holds_the_total(self):
        calls = []
        health, items = one_round(self.pages([2], total=2), calls=calls)
        self.assertEqual((len(calls), len(items), health.notes), (1, 2, []))

    def test_three_pages_are_read_even_when_a_page_reaches_old_updates(self):
        """審查發現:端點依更新日由新到舊排,但「列為遭利用」不一定會動到更新日(真實樣本 300 筆裡有 4 筆遭利用日期晚於更新日)。
        不能看到舊的更新日就停——固定讀滿 3 頁。"""
        table = self.pages([2, 2, 2], total=1827, exploited="Jan 1, 2026, 12:00:00 AM", updated="Nov 1, 2026, 1:00:00 AM")
        table[euvd.page_url(1)] = page([row(50, exploited="Nov 25, 2026, 12:00:00 AM", updated="Oct 22, 2026, 1:00:00 AM"),
                                        row(51, exploited="Jan 1, 2026, 12:00:00 AM", updated="Oct 21, 2026, 1:00:00 AM")], total=1827)
        calls = []
        health, items = one_round(table, calls=calls)
        self.assertEqual(([url for url, _ in calls], [i["cve"] for i in items]), ([euvd.page_url(n) for n in range(3)], ["CVE-2026-0050"]))
        self.assertEqual(health.notes, [], "第 3 頁最舊的更新日已在視窗之前:不算覆蓋率偏低")

    def test_a_third_page_that_reaches_past_the_window_is_full_coverage(self):
        table = self.pages([2, 2], total=1827)
        table[euvd.page_url(2)] = page([row(8), row(9, exploited="Jan 1, 2026, 12:00:00 AM", updated="Oct 1, 2026, 1:00:00 AM")], total=1827)
        health, items = one_round(table)
        self.assertEqual((len(items), health.notes), (5, []))                                   # 第 3 頁最舊的更新日在視窗之前

    def test_a_third_page_still_inside_the_window_flags_coverage(self):
        calls = []
        health, items = one_round(self.pages([2, 2, 2, 2], total=8), calls=calls)
        self.assertEqual(([url for url, _ in calls], len(items)), ([euvd.page_url(n) for n in range(3)], 6))
        self.assertIn("覆蓋率偏低", health.notes[0])
        self.assertIn("8 筆", health.notes[0])

    def test_a_short_or_empty_page_ends_the_paging(self):
        calls = []
        one_round({euvd.page_url(0): page([row(1), row(2)], total=50), euvd.page_url(1): page([], total=50)}, calls=calls)
        self.assertEqual(len(calls), 2)
        calls.clear()
        health, _ = one_round({euvd.page_url(0): page([row(1), row(2)], total=50), euvd.page_url(1): page([row(3)], total=50)}, calls=calls)
        self.assertEqual((len(calls), health.notes), (2, []))

    def test_an_unreadable_total_does_not_stop_a_full_page(self):
        for total in ("1827", None, True):
            calls = []
            table = {euvd.page_url(n): json.dumps({"items": [row(n * 2 + 1), row(n * 2 + 2)], "total": total}).encode() for n in range(2)}
            table[euvd.page_url(2)] = json.dumps({"items": [row(9)], "total": total}).encode()
            _, items = one_round(table, calls=calls)
            self.assertEqual((len(calls), len(items)), (3, 5), total)

    def test_a_later_page_that_fails_keeps_the_first_and_flags_coverage(self):
        health, items = one_round(self.pages([2], total=4))
        self.assertEqual((health.status, len(items)), ("ok", 2))
        self.assertIn("覆蓋率偏低", health.notes[0])

    def test_pages_stop_when_the_budget_is_gone(self):
        clock = {"t": 0.0}
        table = self.pages([2, 2, 2], total=6)

        def slow(url, **kw):
            clock["t"] += 130
            return Resp(table[url])
        run = sc.Run(monotonic=lambda: clock["t"])
        items = run.collect(euvd.SPEC, lambda ctx: euvd.collect(ctx, slow, NOW))
        self.assertEqual(len(items), 2)
        self.assertIn("覆蓋率偏低", run.health["euvd"].notes[0])

    def test_each_request_is_bounded_by_the_budget(self):
        calls = []
        one_round(first(SLICE), calls=calls)
        self.assertEqual(calls[0][1]["timeout"], 45)
        with mock.patch.dict(sc.SOURCE_BUDGET_SEC, {"euvd": 10}):
            calls.clear()
            one_round(first(SLICE), calls=calls)
        self.assertLessEqual(calls[0][1]["timeout"], 11)


class FailureTest(unittest.TestCase):
    def test_a_failing_search_falls_back_and_says_so(self):                                     # AC-S01
        for body in (http_fetch.FetchError("network", "x"), b"not json", b"<!DOCTYPE html><html></html>", json.dumps({"total": 3}).encode()):
            health, items = one_round({euvd.page_url(0): body, euvd.FALLBACK_URL: FALLBACK})
            self.assertEqual((health.status, len(items)), ("ok", 4), body)
            self.assertTrue(any("備援" in n for n in health.notes), health.notes)

    def test_both_endpoints_failing_is_an_error(self):                                          # AC-S02
        health, items = one_round({})
        self.assertEqual((health.status, items), ("error", []))
        health, items = one_round({euvd.FALLBACK_URL: b'{"oops": 1}'})
        self.assertEqual((health.status, items), ("error", []))

    def test_an_empty_fallback_is_a_failure_not_a_quiet_empty_round(self):
        for body in (b"[]", page([])):
            health, items = one_round({euvd.FALLBACK_URL: body})
            self.assertEqual((health.status, items), ("error", []), body)

    def test_the_fallback_may_be_a_bare_list_or_an_object_with_items(self):
        rows = [row(1)]
        for body in (json.dumps(rows).encode(), page(rows)):
            _, items = one_round({euvd.FALLBACK_URL: body})
            self.assertEqual([i["cve"] for i in items], ["CVE-2026-0001"])

    def test_nothing_in_the_window_is_a_normal_empty_round(self):
        health, items = one_round(first(page([row(1, exploited="Jan 1, 2026, 12:00:00 AM", updated="Nov 28, 2026, 1:00:00 AM")])))
        self.assertEqual((health.status, items, health.raw), ("ok", [], 0))
        health, items = one_round(first(page([])))
        self.assertEqual((health.status, items), ("ok", []))


CTX = jd.JudgmentContext(Watchlist.load(), Ledger({}))
BOOK = cf.ConfirmationBook(cf.parse_confirmations({"schemaVersion": cf.SCHEMA_VERSION, "confirmations": []}, NOW), CTX)


def judged(item, status=None):
    return judge_chain.judge_item({**item, "sourceTags": list(item["tags"]), "corroboration": 1}, CTX, status or {"euvd": "ok"}, BOOK)


class JudgmentTest(unittest.TestCase):
    def test_an_euvd_item_is_p1_by_authoritative_exploitation(self):                            # SPEC §6.5 #5
        _, items = one_round(first(SLICE))
        out = judged(items[0])
        self.assertEqual((out["priority"], out["priorityRule"], out["admiralty"][0]), ("P1", "R-EXPLOITED-AUTH", "A"))

    def test_the_same_cve_from_kev_absorbs_the_euvd_item(self):                                 # SPEC §6.10;票項「與 KEV 同 CVE 合併、欄位互補」
        _, items = one_round(first(SLICE))
        mine = judged(next(i for i in items if i["url"].endswith("EUVD-2026-130376")))
        kev = judged({"id": "kev-1", "title": "CVE-2026-133303 — Mitel MiCollab", "summary": "", "url": "https://www.cisa.gov/kev",
                      "date": "2026-11-26T00:00:00+00:00", "tier": 1, "sourceKey": "cisa_kev", "sources": [{"name": "CISA KEV", "url": "https://www.cisa.gov/kev"}],
                      "tags": ["kev", "vuln"], "cve": "CVE-2026-133303"}, {"cisa_kev": "ok", "euvd": "ok"})
        [card] = dedupe.dedupe([mine, kev], lambda it: it)
        self.assertEqual((card["sourceKey"], card["cvss"], card["assets"]), ("cisa_kev", 9.0, "Mitel micollab"))
        self.assertIn("exploited", card["tags"])
        self.assertIn(mine["id"], card["mergedIds"])


    def test_an_nvd_card_of_the_same_cve_is_absorbed_and_the_result_is_p1(self):               # 票項「與 NVD 同 CVE 合併」
        _, items = one_round(first(SLICE))
        mine = judged(next(i for i in items if i["url"].endswith("EUVD-2026-130376")))
        nvd = judged({"id": "nvd-1", "title": "CVE-2026-133303 — CVSS 9.0 重大漏洞", "summary": "Mitel flaw.", "url": "https://nvd.nist.gov/vuln/detail/CVE-2026-133303",
                      "date": "2026-11-20T00:00:00+00:00", "tier": 1, "sourceKey": "nvd", "sources": [{"name": "NVD", "url": "https://nvd.nist.gov/vuln/detail/CVE-2026-133303"}],
                      "tags": ["vuln"], "cve": "CVE-2026-133303", "cvss": 9.0}, {"nvd": "ok", "euvd": "ok"})
        [card] = dedupe.dedupe([nvd, mine], lambda it: judged({**it, "tags": list(it.get("sourceTags") or it["tags"])}, {"nvd": "ok", "euvd": "ok"}))
        self.assertEqual((card["sourceKey"], card["priority"], card["priorityRule"]), ("euvd", "P1", "R-EXPLOITED-AUTH"))
        self.assertIn("nvd-1", card["mergedIds"])


if __name__ == "__main__":
    unittest.main()
