"""跨來源去重(SPEC §6.10;AC-D01～D03;M2 第 12 張決議 E1～E4)。

S1 以注入的重判函式(只標記「被重判過」)驗證合併規則;S2 用真實判定鏈驗證 AC-D03。預期值取自規格與決議。
"""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import confirmations as cf, dedupe, judge_chain, judgment  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

NOW = datetime(2026, 11, 20, 4, 0, tzinfo=timezone.utc)


def item(iid, source, url=None, title=None, **extra):
    return {"id": iid, "sourceKey": source, "url": url or f"https://example.com/{iid}", "title": title or f"標題 {iid}",
            "sources": [{"name": source, "url": url or f"https://example.com/{iid}"}], "tags": [], "sourceTags": [],
            "corroboration": 1, **extra}


def rejudged(it):
    return {**it, "rejudged": True}


def run(*items):
    return dedupe.dedupe(list(items), rejudged)


class CveTest(unittest.TestCase):
    def test_ac_d01_kev_and_euvd_on_one_cve_keep_only_the_kev_card(self):
        euvd = item("e1", "euvd", cve="CVE-2026-1000", tags=["vuln"], sourceTags=["vuln"], cvss=9.8, corroboration=1)
        kev = item("k1", "cisa_kev", cve="CVE-2026-1000", tags=["kev", "vuln"], sourceTags=["kev", "vuln"], corroboration=1)
        [card] = run(euvd, kev)                                  # EUVD 排在前面也一樣留 KEV(優先序)
        self.assertEqual(card["id"], "k1")
        self.assertEqual([s["url"] for s in card["sources"]], ["https://example.com/k1", "https://example.com/e1"])
        self.assertEqual(card["corroboration"], 1, "同一事實被多方收錄 ≠ 獨立佐證")
        self.assertEqual(card["mergedIds"], ["e1"])
        self.assertEqual(card["cvss"], 9.8, "缺漏欄位從被併入者補入")
        self.assertIs(card["rejudged"], True)

    def test_the_cve_key_is_only_for_kev_euvd_and_nvd(self):
        a = item("n1", "nvd", cve="CVE-2026-1001")
        b = item("t1", "twcert", cve="CVE-2026-1001")
        c = item("r1", "news_bleeping", cve="CVE-2026-1001")
        self.assertEqual([i["id"] for i in run(a, b, c)], ["n1", "t1", "r1"])

    def test_precedence_runs_kev_euvd_nvd_and_the_rest_keep_their_order(self):
        self.assertEqual(dedupe.SOURCE_PRECEDENCE,
                         ("cisa_kev", "euvd", "nvd", "twcert", "psirt_msrc", "psirt_fortinet", "cisa_ics"))
        nvd, euvd = item("n1", "nvd", cve="CVE-2026-1002"), item("e1", "euvd", cve="CVE-2026-1002")
        self.assertEqual([i["id"] for i in run(nvd, euvd)], ["e1"])
        url = "https://example.com/same"
        first, second = item("x1", "news_bleeping", url=url), item("x2", "news_hackernews", url=url)
        self.assertEqual([i["id"] for i in run(first, second)], ["x1"], "沒有在優先序裡的來源同級,先出現的留下")
        tw, ics = item("tw", "twcert", url=url), item("ics", "cisa_ics", url=url)
        self.assertEqual([i["id"] for i in run(ics, tw)], ["tw"])


class UrlTest(unittest.TestCase):
    def test_ac_d02_ninety_nine_cards_on_the_generic_recent_url_stay_ninety_nine(self):
        cards = [item(f"rl{n}", "ransomlook", url="https://www.ransomlook.io/recent", title=f"受害者 {n}") for n in range(99)]
        self.assertEqual(len(run(*cards)), 99)
        lives = [item(f"lv{n}", "ransomware_live", url="https://www.ransomware.live/", title=f"受害者 {n}") for n in range(3)]
        self.assertEqual(len(run(*lives)), 3)

    def test_scheme_www_host_case_trailing_slash_and_fragment_do_not_matter(self):
        base = "https://example.com/a/b"
        for other in ("http://example.com/a/b", "https://www.example.com/a/b", "https://EXAMPLE.com/a/b",
                      "https://example.com/a/b/", "https://example.com/a/b#top"):
            with self.subTest(other):
                self.assertEqual(len(run(item("p", "news_bleeping", url=base), item("q", "news_hackernews", url=other))), 1)

    def test_a_different_query_or_path_case_is_a_different_article(self):
        for a, b in (("https://example.com/p?id=1", "https://example.com/p?id=2"),
                     ("https://example.com/Path", "https://example.com/path")):
            with self.subTest(a):
                self.assertEqual(len(run(item("p", "news_bleeping", url=a), item("q", "news_hackernews", url=b))), 2)

    def test_tracking_parameters_do_not_make_a_different_article(self):
        """M3 第 15 張(L2-17;擁有者 2026-11-27 裁示,改決議 E2):同一篇文章帶不同的追蹤參數仍是同一篇。只去掉清單內的參數。"""
        base = "https://example.com/p?id=7"
        for other in ("https://example.com/p?id=7&utm_source=rss", "https://example.com/p?utm_medium=feed&id=7&utm_campaign=x",
                      "https://example.com/p?id=7&fbclid=abc", "https://example.com/p?gclid=1&id=7", "https://example.com/p?id=7&mc_cid=1&mc_eid=2",
                      "https://example.com/p?id=7&UTM_Source=RSS", "https://example.com/p?id=7&utm_whatever_new=1"):
            with self.subTest(other):
                self.assertEqual(len(run(item("p", "news_bleeping", url=base), item("q", "news_hackernews", url=other))), 1)
        plain = "https://example.com/story"
        for other in ("https://example.com/story?utm_source=rss", "https://example.com/story/?utm_source=a&fbclid=b"):
            with self.subTest(other):
                self.assertEqual(len(run(item("p", "news_bleeping", url=plain), item("q", "news_hackernews", url=other))), 1)

    def test_other_query_parameters_still_matter(self):
        for a, b in (("https://example.com/p?id=1&utm_source=x", "https://example.com/p?id=2&utm_source=x"),
                     ("https://example.com/p?page=1", "https://example.com/p"),
                     ("https://example.com/p?ref=a", "https://example.com/p?ref=b"),
                     ("https://example.com/p?utm=1", "https://example.com/p"),                # 只認 utm_ 開頭,不是任何含 utm 的名稱
                     ("https://example.com/p?id=1&id=2", "https://example.com/p?id=1"),
                     ("https://example.com/p?a=1&b=2", "https://example.com/p?b=2&a=1")):      # 其餘參數照原樣比,不重排
            with self.subTest(a):
                self.assertEqual(len(run(item("p", "news_bleeping", url=a), item("q", "news_hackernews", url=b))), 2)

    def test_the_key_keeps_the_remaining_query_as_written(self):
        from collector import dedupe
        self.assertEqual(dedupe.url_key("https://Example.com/p?b=2&utm_source=x&a=%E4%B8%AD&flag"), "example.com/p?b=2&a=%E4%B8%AD&flag")
        self.assertEqual(dedupe.url_key("https://example.com/p?utm_source=x"), "example.com/p")
        self.assertEqual(dedupe.url_key("https://example.com/p?&&utm_source=x&"), "example.com/p")

    def test_missing_or_non_string_urls_are_not_keys(self):
        cards = [item(f"u{n}", f"news_{n}", url="x") for n in range(2)]
        for c, v in zip(cards, ("", None)):
            c["url"] = v
        self.assertEqual(len(run(*cards)), 2)
        hostless = [item(f"h{n}", f"news_{n}", url="not a url") for n in range(2)]
        self.assertEqual(len(run(*hostless)), 2, "沒有主機的網址不當鍵")


DAY = "2026-11-10T08:00:00+00:00"


class TitleTest(unittest.TestCase):
    def test_the_same_title_merges_within_one_source_only(self):
        a = item("a", "news_bleeping", title="Acme hit by ransomware!", date=DAY)
        b = item("b", "news_bleeping", title="  acme HIT by — ransomware ", date=DAY)
        c = item("c", "news_hackernews", title="Acme hit by ransomware", date=DAY)
        self.assertEqual([i["id"] for i in run(a, b, c)], ["a", "c"])

    def test_an_empty_title_is_not_a_key(self):
        self.assertEqual(len(run(item("a", "news_bleeping", title="!!", date=DAY), item("b", "news_bleeping", title="  ", date=DAY))), 2)

    def test_the_title_key_only_joins_cards_within_seven_days(self):            # 決議 E6、PARAMS.incidentMergeDays
        self.assertEqual(dedupe.TITLE_WINDOW.days, 7)
        weekly = lambda iid, day: item(iid, "news_bleeping", title="Week in review", date=f"2026-11-{day:02d}T08:00:00+00:00")
        self.assertEqual([i["id"] for i in run(weekly("a", 1), weekly("b", 8), weekly("c", 9))], ["a", "c"],
                         "7 天整的併、8 天的另起一張")
        self.assertEqual(len(run(weekly("a", 1), item("u", "news_bleeping", title="Week in review"))), 2, "日期讀不到不用標題鍵")


class MergeTest(unittest.TestCase):
    def test_fields_are_filled_only_when_missing_and_never_overwritten(self):
        kev = item("k", "cisa_kev", cve="CVE-2026-2000", assets="Acme Widget", cvss=None, epss="")
        nvd = item("n", "nvd", cve="CVE-2026-2000", assets="Other", cvss=7.5, epss=0.4, epssMeta={"date": "x"},
                   kevDueDate="2026-12-01", kevRequiredAction="patch")
        [card] = run(kev, nvd)
        self.assertEqual((card["assets"], card["cvss"], card["epss"], card["epssMeta"]), ("Acme Widget", 7.5, 0.4, {"date": "x"}))
        self.assertEqual((card["kevDueDate"], card["kevRequiredAction"]), ("2026-12-01", "patch"))

    def test_sources_are_merged_once_per_name_and_url(self):
        url = "https://example.com/same"
        a = item("a", "news_bleeping", url=url)
        b = item("b", "news_hackernews", url=url, sources=[{"name": "news_bleeping", "url": url}, {"name": "X", "url": url},
                                                           {"name": "X", "url": "https://x.example/"}])
        [card] = run(a, b)
        self.assertEqual([(s["name"], s["url"]) for s in card["sources"]],
                         [("news_bleeping", url), ("X", url), ("X", "https://x.example/")], "同名同網址只留一筆;同網址不同名是兩個來源")

    def test_tags_and_source_tags_are_unions_and_merged_non_derived_tags_become_source_tags(self):
        url = "https://example.com/same"
        a = item("a", "news_bleeping", url=url, tags=["vuln"], sourceTags=[])
        b = item("b", "ot_securityweek", url=url, tags=["ot", "exploited", "taiwan"], sourceTags=["ot"])
        [card] = run(a, b)
        self.assertEqual(sorted(card["tags"]), ["exploited", "ot"], "聯集後剝衍生標籤(vuln、taiwan 由判定重算)")
        self.assertEqual(card["sourceTags"], ["exploited", "ot"], "被併入者的來源標籤與非衍生標籤;衍生標籤由重判重算")

    def test_merged_ids_append_to_existing_ones_and_bring_the_merged_card_s_own(self):
        url = "https://example.com/same"
        a = item("a", "ransomware_live", url=url, mergedIds=["old"])
        b = item("b", "ransomlook", url=url, mergedIds=["b0", "old"])
        c = item("c", "news_bleeping", url=url)
        [card] = run(a, b, c)
        self.assertEqual(card["mergedIds"], ["old", "b", "b0", "c"])

    def test_keys_carry_over_so_a_third_card_matching_only_the_merged_one_joins_too(self):
        kev = item("k", "cisa_kev", cve="CVE-2026-3000", url="https://kev.example/k")
        euvd = item("e", "euvd", cve="CVE-2026-3000", url="https://news.example/story")
        news = item("n", "news_bleeping", url="https://news.example/story")
        self.assertEqual([i["id"] for i in run(news, euvd, kev)], ["k"])

    def test_only_cards_that_absorbed_something_are_rejudged_and_the_order_is_kept(self):
        url = "https://example.com/same"
        out = run(item("z", "news_bleeping"), item("a", "news_hackernews", url=url), item("b", "news_bleeping", url=url),
                  item("y", "news_hackernews"))
        self.assertEqual([(i["id"], i.get("rejudged", False)) for i in out], [("z", False), ("a", True), ("y", False)])

    def test_the_output_keeps_the_input_order_even_when_a_later_card_has_precedence(self):
        self.assertEqual([i["id"] for i in run(item("z", "news_bleeping"), item("n", "nvd"))], ["z", "n"])

    def test_the_input_is_not_changed(self):
        url = "https://example.com/same"
        a, b = item("a", "news_bleeping", url=url), item("b", "news_hackernews", url=url, cvss=5.0)
        before = repr((a, b))
        run(a, b)
        self.assertEqual(repr((a, b)), before)


class StripTest(unittest.TestCase):
    def test_the_judge_gets_the_merged_card_without_derived_tags(self):          # 決議 E7:呼叫端不必自己剝
        seen = []
        url = "https://example.com/same"
        a = item("a", "news_bleeping", url=url, tags=["taiwan", "exploited"], sourceTags=["exploited"])
        b = item("b", "news_hackernews", url=url, tags=["ransom"], sourceTags=[])
        dedupe.dedupe([a, b], lambda it: seen.append(sorted(it["tags"])) or it)
        self.assertEqual(seen, [["exploited"]], "衍生標籤(taiwan、ransom)交給判定重算")


class RejudgeTest(unittest.TestCase):
    """AC-D03:用真實判定鏈。"""

    def setUp(self):
        self.ctx = judgment.JudgmentContext(Watchlist.load(), Ledger({}))
        book = cf.ConfirmationBook(cf.parse_confirmations({"schemaVersion": cf.SCHEMA_VERSION, "confirmations": []}, NOW), self.ctx)
        status = {"euvd": "ok", "nvd": "ok"}
        self.judge = lambda it: judge_chain.judge_item(it, self.ctx, status, book)

    def raw(self, iid, source, tags):
        return {"id": iid, "sourceKey": source, "tier": 2, "date": "2026-11-19T00:00:00+00:00", "title": "CVE-2026-4000 in Acme Widget",
                "summary": "A flaw in Acme Widget.", "url": f"https://{source}.example/{iid}",
                "sources": [{"name": source, "url": f"https://{source}.example/{iid}"}], "tags": list(tags), "sourceTags": list(tags),
                "cve": "CVE-2026-4000", "corroboration": 1}

    def test_ac_d03_a_merged_exploited_tag_updates_the_priority_as_if_judged_merged(self):
        euvd, nvd = self.raw("e", "euvd", ["vuln"]), self.raw("n", "nvd", ["vuln", "exploited"])
        before = self.judge(euvd)
        self.assertNotEqual(before["priorityRule"], "R-EXPLOITED-AUTH", "前提:EUVD 卡單獨判定時不是遭利用")
        [card] = dedupe.dedupe([before, self.judge(nvd)], self.judge)
        self.assertEqual((card["priority"], card["priorityRule"]), ("P1", "R-EXPLOITED-AUTH"))
        merged_raw = {**euvd, "tags": ["vuln", "exploited"], "sourceTags": ["exploited", "vuln"],
                      "sources": euvd["sources"] + nvd["sources"], "mergedIds": ["n"]}
        direct = self.judge(merged_raw)
        self.assertEqual(sorted(card["tags"]), sorted(direct["tags"]))
        for key in ("priority", "priorityRule", "confidence", "admiralty", "action", "owner", "sla", "assessment"):
            self.assertEqual(card[key], direct[key], key)

    def test_ac_d01_kev_and_euvd_on_one_cve_count_as_one_p1(self):
        euvd = self.judge(self.raw("e", "euvd", ["vuln", "exploited"]))       # EUVD 標了已遭利用(舊系統 2026-09 的灌水情境)
        kev = self.judge({**self.raw("k", "cisa_kev", ["kev", "vuln"]), "kevRansom": False})
        self.assertEqual(euvd["priority"], "P1", "前提:EUVD 卡單獨判定也是 P1,不去重就會算兩張")
        self.assertEqual(kev["priority"], "P1", "前提:KEV 卡是 P1")
        out = dedupe.dedupe([euvd, kev], self.judge)
        self.assertEqual([i["priority"] for i in out].count("P1"), 1, "P1 計數不灌水")


if __name__ == "__main__":
    unittest.main()
