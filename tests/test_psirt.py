"""來源 `psirt_msrc`、`psirt_fortinet`:廠商產品安全通告(SPEC §4.2 T2;M4 第 04 張)。

全部用固定資料,不連外網。`tests/fixtures/psirt/` 取自 2026-11-29 的真實回應:
`msrc-slice.xml` 是 MSRC feed(5,460 則)裁出的 37 則,保留原順序(不依日期)——含 2026-11-10 Patch Tuesday 的各種影響類型、
資訊性修訂、Chrome 指派的 CVE、只有「Information published.」的第三方 CVE、同一個 CVE 的兩則、一則 ADV 通告;
`fortinet.xml` 是 Fortinet feed 的整份回應(50 則,2026-11-10 單日 46 則)。
"""
import email.utils
import re
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import confirmations as cf, http_fetch, judge_chain, judgment as jd, psirt  # noqa: E402
from collector import rules_table as rt, source_contract as sc  # noqa: E402
from collector.ids import make_id  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

UTC = timezone.utc
FIXTURES = ROOT / "tests" / "fixtures" / "psirt"
MSRC_FEED = (FIXTURES / "msrc-slice.xml").read_bytes()
FORTINET_FEED = (FIXTURES / "fortinet.xml").read_bytes()
NOW = datetime(2026, 11, 12, 4, 0, tzinfo=UTC)                 # Patch Tuesday(11-10)之後兩天
QUIET = datetime(2026, 11, 29, 4, 0, tzinfo=UTC)               # 平常的一週
WATCHLIST = Watchlist.load()
MSRC, FORTINET = psirt.SOURCES_BY_KEY["psirt_msrc"], psirt.SOURCES_BY_KEY["psirt_fortinet"]


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status = body, status


def serving(table, calls=None):
    def fetch(url, **kw):
        if calls is not None:
            calls.append(url)
        v = table.get(url, http_fetch.FetchError("network", "連線失敗"))
        if isinstance(v, Exception):
            raise v
        return Resp(v)
    return fetch


def one_round(source, table, now=NOW, calls=None):
    run = sc.Run()
    items = run.collect(source.spec, lambda ctx: psirt.collect(source, ctx, serving(table, calls), now, WATCHLIST))
    return run.health[source.spec.key], items


def upto(feed, now):
    """固定了時間點的測試,輸入也要固定:拿掉 feed 裡晚於 `now` 的項目(真實回應取自 11-29,比測試的「現在」晚)。"""
    def keep(match):
        when = email.utils.parsedate_to_datetime(re.search(r"<pubDate>(.*?)</pubDate>", match.group(0)).group(1))
        return match.group(0) if when <= now else ""
    return re.sub(r"<item\b.*?</item>", keep, feed.decode("utf-8"), flags=re.S).encode("utf-8")


def msrc(now=NOW, feed=None):
    return one_round(MSRC, {MSRC.urls[0]: upto(MSRC_FEED, now) if feed is None else feed}, now)


def fortinet(now=NOW, feed=None):
    return one_round(FORTINET, {FORTINET.urls[0]: upto(FORTINET_FEED, now) if feed is None else feed}, now)


def rss(*entries):
    """最小的合成 feed;`entries` 是 `(標題, 連結, 說明, pubDate)`。"""
    body = "".join(f"<item><title>{t}</title><link>{link}</link><description>{d}</description><pubDate>{p}</pubDate></item>"
                   for t, link, d, p in entries)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>{body}</channel></rss>'.encode("utf-8")


def cards(items):
    return [i for i in items if "summary" not in i["tags"]]


def summary_of(items):
    [card] = [i for i in items if "summary" in i["tags"]]
    return card


class SpecTest(unittest.TestCase):
    def test_window_and_cap_come_from_the_rules_table(self):
        self.assertEqual((rt.PARAMS["psirtWindowDays"], rt.PARAMS["psirtCap"]), (7, 15))
        self.assertEqual((psirt.WINDOW_DAYS, psirt.CAP), (7, 15))

    def test_both_sources_are_tier_two_vendor_advisories(self):
        self.assertEqual([(s.spec.key, s.spec.tier) for s in psirt.SOURCES], [("psirt_msrc", 2), ("psirt_fortinet", 2)])
        self.assertEqual(len(MSRC.urls), 1, "MSRC 沒有第二個網址")
        self.assertEqual(len(FORTINET.urls), 2, "Fortinet 以 feed 自己宣告的網址當備援")


class MsrcTest(unittest.TestCase):
    def test_a_patch_tuesday_lists_fifteen_and_one_summary_card(self):
        health, items = msrc()
        self.assertEqual((health.status, len(cards(items)), health.raw, health.truncated), ("ok", 15, 28, 8))
        summary_of(items)                                                                       # 恰好一張

    def test_the_fifteen_are_ranked_by_impact_type(self):
        """SPEC §4.2:RCE > 權限提升 > 安全功能繞過 > 資訊洩漏／偽冒／竄改 > 阻斷服務。固定資料:RCE 6、權限提升 6、繞過 3。"""
        _, items = msrc()
        impact = ["rce" if "Remote Code Execution" in i["title"] else "eop" if "Elevation of Privilege" in i["title"]
                  else "sfb" if "Security Feature Bypass" in i["title"] else "other" for i in cards(items)]
        self.assertEqual(impact, ["rce"] * 6 + ["eop"] * 6 + ["sfb"] * 3)

    def test_within_one_impact_type_edge_device_keywords_come_first_then_newer(self):
        day = "Tue, 10 Nov 2026 08:00:00 -0800"
        entries = [(f"CVE-2026-{n:04d} Thing {n} Remote Code Execution Vulnerability", f"https://m.example/{n}", "plain", day) for n in range(1, 17)]
        entries.append(("CVE-2026-0099 Windows VPN Remote Code Execution Vulnerability", "https://m.example/99", "plain",
                        "Mon, 09 Nov 2026 08:00:00 -0800"))
        entries.append(("CVE-2026-0098 Late Remote Code Execution Vulnerability", "https://m.example/98", "plain", "Wed, 11 Nov 2026 08:00:00 -0800"))
        _, items = msrc(feed=rss(*entries))
        self.assertEqual([i["cve"] for i in cards(items)][:2], ["CVE-2026-0099", "CVE-2026-0098"])

    def test_the_summary_card_gives_the_total_and_the_impact_breakdown(self):
        health, items = msrc()
        card = summary_of(items)
        self.assertEqual(card["title"], "Microsoft MSRC:近 7 日 23 筆產品安全通告(個別列出 15 筆)")
        self.assertIn("遠端程式碼執行 6、權限提升 6、安全功能繞過 3、資訊洩漏/偽冒/竄改 4、阻斷服務 3、其他 1", card["summary"])
        self.assertEqual((card["url"], card["tier"], card["sourceKey"], card["tags"]),
                         ("https://msrc.microsoft.com/update-guide/", 2, "psirt_msrc", ["vuln", "summary"]))
        self.assertEqual(card["sources"], [{"name": "Microsoft MSRC", "url": "https://msrc.microsoft.com/update-guide/"}])
        self.assertIn("資訊性修訂與非微軟產品的 CVE 已排除。", card["summary"])
        self.assertTrue(any("23 筆" in n and "15 筆" in n and "彙總卡" in n for n in health.notes), health.notes)

    def test_one_release_has_one_summary_card_however_many_days_it_stays_in_the_window(self):
        """擁有者 2026-11-29 裁示:同一批只有一張。id 與日期都以該批最大的發布日為準(舊系統每天一張新的)。"""
        first, later = summary_of(msrc()[1]), summary_of(msrc(now=datetime(2026, 11, 14, 4, 0, tzinfo=UTC))[1])
        self.assertEqual(first["id"], later["id"])
        self.assertEqual(first["id"], make_id("psirt-summary", "msrc", "2026-11-10"))
        self.assertEqual((first["date"], first["dateInferred"]), ("2026-11-10T16:00:00+00:00", False))

    def test_informational_revisions_are_dropped_and_counted(self):
        health, items = msrc()
        self.assertFalse(any("ASP.NET Core Information Disclosure" in i["title"] for i in items))   # 11-11 的資訊性修訂
        self.assertTrue(any("3 則" in n and "資訊性修訂" in n for n in health.notes), health.notes)

    def test_cves_of_other_vendors_are_dropped_and_counted(self):
        """擁有者 2026-11-29 裁示:Chrome 指派的 CVE、說明只有「Information published.」的(Chromium、Linux 核心、第三方元件)不列。"""
        health, items = msrc()
        self.assertFalse(any("Chromium" in i["title"] or "Linux Kernel" in i["title"] or "MessagePack" in i["title"] for i in items))
        self.assertTrue(any("1 則" in n and "非微軟" in n for n in health.notes), health.notes)

    def test_a_description_that_only_starts_with_information_published_is_kept(self):
        day = "Tue, 10 Nov 2026 08:00:00 -0800"
        _, items = msrc(feed=rss(("CVE-2026-0001 Word Remote Code Execution Vulnerability", "https://m.example/1",
                                  "Information published. Customers should install the update.", day),
                                 ("CVE-2026-2 Lib Denial of Service Vulnerability", "https://m.example/2", " Information published. ", day)))
        self.assertEqual([i["cve"] for i in items], ["CVE-2026-0001"])

    def test_one_cve_appearing_twice_gives_one_card(self):
        """真實情形:CVE-2026-119990 在視窗內有兩則(初次發布與一次修訂)。舊系統會產生兩筆 id 相同的項目。"""
        _, items = msrc()
        ids = [i["id"] for i in items]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(sum("CVE-2026-119990" in i["title"] for i in items), 1)

    def test_the_newest_entry_of_a_cve_is_the_one_kept(self):
        link = "https://m.example/1"
        title = "CVE-2026-1 Word Remote Code Execution Vulnerability"
        _, items = msrc(feed=rss((title, link, "Original description.", "Mon, 09 Nov 2026 08:00:00 -0800"),
                                 (title, link, "Added affected products.", "Wed, 11 Nov 2026 08:00:00 -0800"),
                                 (title, link, "Updated FAQ. This is an informational change only.", "Wed, 11 Nov 2026 09:00:00 -0800")))
        self.assertEqual([(i["summary"], i["date"]) for i in items], [("Added affected products.", "2026-11-11T16:00:00+00:00")])

    def test_an_item_carries_the_legacy_id_the_cve_and_plain_text(self):
        _, items = msrc()
        item = next(i for i in items if "CVE-2026-109463" in i["title"])
        link = "https://msrc.microsoft.com/update-guide/vulnerability/CVE-2026-109463"
        self.assertEqual(item["id"], make_id("psirt", "msrc", link, item["title"]))
        self.assertEqual((item["url"], item["cve"], item["tier"], item["sourceKey"], item["tags"], item["dateInferred"]),
                         (link, "CVE-2026-109463", 2, "psirt_msrc", ["vuln"], False))
        self.assertEqual(item["sources"], [{"name": "Microsoft MSRC", "url": link}])
        self.assertEqual(item["date"], "2026-11-10T16:00:00+00:00")
        self.assertTrue(item["summary"].startswith("Deserialization of untrusted data in"), item["summary"])
        self.assertNotIn("<", item["summary"])
        self.assertNotIn("cvss", item)                                                          # MSRC 的 feed 沒有分數

    def test_an_advisory_without_a_cve_has_no_cve_field(self):
        day = "Tue, 10 Nov 2026 08:00:00 -0800"
        _, items = msrc(feed=rss(("ADV990001 Latest Servicing Stack Updates", "https://m.example/adv", "Advisory updated.", day)))
        self.assertEqual([("cve" in i, i["title"]) for i in items], [(False, "ADV990001 Latest Servicing Stack Updates")])

    def test_a_quiet_week_of_only_revisions_is_ok_with_no_items(self):
        health, items = msrc(now=QUIET)
        self.assertEqual((health.status, items, health.raw, health.truncated), ("ok", [], 4, None))

    def test_at_most_the_cap_is_listed_without_a_summary_card(self):
        day = "Tue, 10 Nov 2026 08:00:00 -0800"
        entries = [(f"CVE-2026-{n} Thing Remote Code Execution Vulnerability", f"https://m.example/{n}", "plain", day) for n in range(1, 16)]
        health, items = msrc(feed=rss(*entries))
        self.assertEqual((len(items), health.truncated, any("summary" in i["tags"] for i in items)), (15, None, False))

    def test_one_more_than_the_cap_lists_fifteen_and_a_summary_card_that_omits_empty_types(self):
        day = "Tue, 10 Nov 2026 08:00:00 -0800"
        entries = [(f"CVE-2026-{n:04d} Thing Remote Code Execution Vulnerability", f"https://m.example/{n}", "plain", day) for n in range(1, 17)]
        health, items = msrc(feed=rss(*entries))
        self.assertEqual((len(cards(items)), health.truncated), (15, 1))
        self.assertIn("影響類型分布:遠端程式碼執行 16。", summary_of(items)["summary"])

    def test_the_summary_card_follows_the_day_with_the_most_advisories(self):
        def day(d, n):
            return [(f"CVE-2026-{d}{k:02d} Thing Remote Code Execution Vulnerability", f"https://m.example/{d}-{k}", "plain",
                     f"{d} Nov 2026 08:00:00 -0800") for k in range(n)]
        _, items = msrc(feed=rss(*(day("09", 3) + day("10", 10) + day("11", 5))))
        card = summary_of(items)
        self.assertEqual((card["id"], card["date"][:10]), (make_id("psirt-summary", "msrc", "2026-11-10"), "2026-11-10"))
        _, tied = msrc(feed=rss(*(day("09", 8) + day("10", 8))))                               # 同數取較新的一天
        self.assertEqual(summary_of(tied)["id"], make_id("psirt-summary", "msrc", "2026-11-10"))

    def test_a_newer_day_that_alone_exceeds_the_cap_gets_its_own_summary_card(self):
        """審查發現:只看筆數最多的一天,後來的加發要等大批滑出視窗才有卡。以「單日就超過上限的最新一天」為準,沒有才看筆數最多的一天。"""
        def day(d, n):
            return [(f"CVE-2026-{d}{k:02d} Thing Remote Code Execution Vulnerability", f"https://m.example/{d}-{k}", "plain",
                     f"{d} Nov 2026 08:00:00 -0800") for k in range(n)]
        _, items = msrc(feed=rss(*(day("09", 20) + day("11", 16))))
        self.assertEqual(summary_of(items)["id"], make_id("psirt-summary", "msrc", "2026-11-11"))
        _, items = msrc(feed=rss(*(day("09", 20) + day("11", 15))))                            # 11 日沒有超過上限
        self.assertEqual(summary_of(items)["id"], make_id("psirt-summary", "msrc", "2026-11-09"))

    def test_the_summary_card_is_dated_by_the_last_advisory_of_its_day(self):
        entries = [(f"CVE-2026-{n:04d} Thing Remote Code Execution Vulnerability", f"https://m.example/{n}", "plain",
                    f"Tue, 10 Nov 2026 {8 + n % 3:02d}:00:00 -0800") for n in range(16)]
        _, items = msrc(feed=rss(*entries))
        self.assertEqual(summary_of(items)["date"], "2026-11-10T18:00:00+00:00")

    def test_a_chrome_assigned_cve_is_not_listed(self):
        day = "Tue, 10 Nov 2026 08:00:00 -0800"
        _, items = msrc(feed=rss(("Chromium CVE-2026-125342: Uninitialized resource", "https://m.example/c",
                                  "This CVE was assigned by Chrome. Microsoft Edge (Chromium-based) ingests Chromium.", day),
                                 ("CVE-2026-123 Short number Remote Code Execution Vulnerability", "https://m.example/s", "plain", day)))
        self.assertEqual([(i["title"][:14], "cve" in i) for i in items], [("CVE-2026-123 S", False)])       # 編號至少四位數才算 CVE

    def test_entries_whose_date_cannot_be_trusted_are_skipped_and_noted(self):
        """個別項目的日期讀不到或在未來:略過那一則並備註(不當成「現在」收進來;feed 保留 90 天,這種項目不會自己滑出視窗)。"""
        health, items = msrc(feed=rss(("CVE-2026-0001 A Remote Code Execution Vulnerability", "https://m.example/1", "x", "Tue, 10 Nov 2026 08:00:00 -0800"),
                                      ("CVE-2026-0002 B Remote Code Execution Vulnerability", "https://m.example/2", "x", "soon"),
                                      ("CVE-2026-0003 C Remote Code Execution Vulnerability", "https://m.example/3", "x", "Fri, 20 Nov 2026 08:00:00 -0800")))
        self.assertEqual((health.status, [i["cve"] for i in items], [i["dateInferred"] for i in items]), ("ok", ["CVE-2026-0001"], [False]))
        self.assertTrue(any("2 則" in n and "日期" in n for n in health.notes), health.notes)

    def test_a_cve_excluded_in_any_of_its_entries_is_excluded_altogether(self):
        """真實情形:CVE-2026-111497(Google 的 Brotli)初次發布是「Information published.」,之後一則修訂寫的是別的說明。"""
        link = "https://m.example/brotli"
        health, items = msrc(feed=rss(("CVE-2026-1114 Google: Brotli decoder", link, "INFORMATION PUBLISHED.", "Sat, 31 Oct 2026 08:00:00 -0700"),
                                      ("CVE-2026-1114 Google: Brotli decoder", link, "Updated the Security Updates table.", "Wed, 11 Nov 2026 08:00:00 -0800"),
                                      ("CVE-2026-0002 Word Remote Code Execution Vulnerability", "https://m.example/2",
                                       "Related to an issue where This CVE was assigned by Chrome appears mid-sentence.", "Tue, 10 Nov 2026 08:00:00 -0800")))
        self.assertEqual([i["cve"] for i in items], ["CVE-2026-0002"])
        self.assertTrue(any("1 則" in n and "非微軟" in n for n in health.notes), health.notes)

    def test_a_score_written_in_an_msrc_description_is_not_taken(self):
        day = "Tue, 10 Nov 2026 08:00:00 -0800"
        _, items = msrc(feed=rss(("CVE-2026-0001 A Remote Code Execution Vulnerability", "https://m.example/1", "CVSSv3 Score: 9.8 as rated by a third party.", day)))
        self.assertNotIn("cvss", items[0])

    def test_old_entries_are_outside_the_seven_day_window(self):
        _, items = msrc(feed=rss(("CVE-2026-1 A Remote Code Execution Vulnerability", "https://m.example/1", "x", "Thu, 05 Nov 2026 03:59:00 +0000"),
                                 ("CVE-2026-0002 B Remote Code Execution Vulnerability", "https://m.example/2", "x", "Thu, 05 Nov 2026 04:00:00 +0000")))
        self.assertEqual([i["cve"] for i in items], ["CVE-2026-0002"])

    def test_entries_without_a_title_or_a_link_are_not_items(self):
        day = "Tue, 10 Nov 2026 08:00:00 -0800"
        health, items = msrc(feed=rss(("", "https://m.example/1", "x", day), ("CVE-2026-2 B", "", "x", day), ("CVE-2026-3 C", "https://m.example/3", "x", day)))
        self.assertEqual(([i["title"] for i in items], health.raw), (["CVE-2026-3 C"], 3))

    def test_long_text_is_cut(self):
        day = "Tue, 10 Nov 2026 08:00:00 -0800"
        _, items = msrc(feed=rss(("CVE-2026-1 A", "https://m.example/1", "word " * 200, day)))
        self.assertLessEqual(len(items[0]["summary"]), psirt.SUMMARY_MAX)

    def test_a_feed_that_cannot_be_fetched_or_read_fails_the_source(self):
        for body in (http_fetch.FetchError("network", "x"), b"<!DOCTYPE html><html><body>blocked</body></html>", b"not a feed"):
            health, items = one_round(MSRC, {MSRC.urls[0]: body})
            self.assertEqual((health.status, items), ("error", []), body)

    def test_entries_with_no_readable_date_fail_the_source(self):                              # AC-S04
        health, items = msrc(feed=rss(("CVE-2026-1 A", "https://m.example/1", "x", "soon"), ("CVE-2026-2 B", "https://m.example/2", "x", "")))
        self.assertEqual((health.status, items), ("error", []))


class FortinetTest(unittest.TestCase):
    def test_every_real_advisory_carries_its_cvss_score(self):
        """擁有者 2026-11-29 裁示:取 CVSS。真實回應 50 則的說明都以「CVSSv3 Score: N」開頭。"""
        scores = [psirt.fortinet_cvss(e["summary"]) for e in sc.parse_feed_body(FORTINET_FEED).items]
        self.assertEqual((len(scores), sum(s is None for s in scores)), (50, 0))
        self.assertTrue(all(isinstance(s, float) and 0 <= s <= 10 for s in scores))

    def test_a_big_release_lists_the_fifteen_highest_scores_and_one_summary_card(self):
        health, items = fortinet()
        listed = cards(items)
        self.assertEqual((health.status, len(listed), health.raw, health.truncated), ("ok", 15, 46, 31))
        scores = [i["cvss"] for i in listed]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(scores[0], 9.8)
        self.assertEqual(min(scores), 8.3)                                                      # 9 分以上只有 9 則,其餘依分數往下補

    def test_the_summary_card_gives_the_severity_breakdown(self):
        _, items = fortinet()
        card = summary_of(items)
        self.assertEqual(card["title"], "Fortinet PSIRT:近 7 日 46 筆產品安全通告(個別列出 15 筆)")
        self.assertIn("重大(CVSS ≥ 9) 9、高(7–8.9) 36、其他 1", card["summary"])
        self.assertEqual((card["url"], card["id"]), ("https://www.fortiguard.com/psirt", make_id("psirt-summary", "fortinet", "2026-11-10")))
        self.assertIn("查詢。資訊性修訂已排除。", card["summary"])

    def test_an_item_carries_the_legacy_id_the_score_and_the_cve_when_named(self):
        _, items = fortinet(now=datetime(2026, 11, 22, 4, 0, tzinfo=UTC))                      # 視窗內只有 11-18、11-20 兩則
        self.assertEqual([i["title"] for i in items], ["NGINX vulnerabilities (FG-IR-26-279)", "Java4Shell Vulnerability - CVE-2026-114938 (FG-IR-26-278)"])
        java = items[1]
        link = "https://fortiguard.fortinet.com/psirt/FG-IR-26-278"
        self.assertEqual(java["id"], make_id("psirt", "fortinet", link, "Java4Shell Vulnerability - CVE-2026-114938"))   # id 用原標題
        self.assertEqual((java["url"], java["cve"], java["cvss"], java["tier"], java["sourceKey"], java["tags"]),
                         (link, "CVE-2026-114938", 8.1, 2, "psirt_fortinet", ["vuln"]))
        self.assertEqual(java["date"], "2026-11-18T07:00:00+00:00")
        self.assertNotIn("<", java["summary"])

    def test_advisories_sharing_a_title_are_not_merged_by_the_dedupe(self):
        """真實回應裡有 6 組同標題的不同通告(例:「Heap-based buffer overflow」);去重以「同來源、同標題、7 天內」併卡。"""
        from collector import dedupe
        _, items = fortinet()
        titles = [i["title"] for i in items]
        self.assertEqual(len(titles), len(set(titles)))
        merged = dedupe.dedupe([{**i, "corroboration": 1, "sourceTags": []} for i in items], lambda it: it)
        self.assertEqual(len(merged), len(items))

    def test_a_score_outside_zero_to_ten_or_missing_is_left_out(self):
        day = "Tue, 10 Nov 2026 00:00:00 -0700"
        _, items = fortinet(feed=rss(("A", "https://f.example/1", "&lt;p&gt;&lt;strong&gt;CVSSv3 Score:&lt;/strong&gt; 11.2&lt;/p&gt; text", day),
                                     ("B", "https://f.example/2", "no score here", day),
                                     ("C", "https://f.example/3", "&lt;p&gt;&lt;strong&gt;CVSSv3 Score:&lt;/strong&gt; 7.5&lt;/p&gt; text", day)))
        self.assertEqual(sorted((i["title"], i.get("cvss")) for i in items), [("A", None), ("B", None), ("C", 7.5)])

    def test_the_other_vendor_filter_is_only_for_msrc(self):
        day = "Tue, 10 Nov 2026 00:00:00 -0700"
        _, items = fortinet(feed=rss(("A", "https://f.example/1", "Information published.", day),
                                     ("B", "https://f.example/2", "This CVE was assigned by Chrome. Fixed in FortiClient.", day)))
        self.assertEqual(sorted(i["title"] for i in items), ["A", "B"])

    def test_a_cve_named_only_in_the_description_is_taken(self):
        day = "Tue, 10 Nov 2026 00:00:00 -0700"
        _, items = fortinet(feed=rss(("Heap overflow", "https://f.example/1", "Tracked as CVE-2026-12345 by the vendor.", day)))
        self.assertEqual(items[0]["cve"], "CVE-2026-12345")

    def test_exactly_seven_is_high_and_exactly_nine_is_critical(self):
        day = "Tue, 10 Nov 2026 00:00:00 -0700"
        entries = [(f"T{n}", f"https://f.example/{n}", f"CVSSv3 Score: {'9.0' if n < 3 else '7.0' if n < 10 else '6.9'} text", day) for n in range(16)]
        _, items = fortinet(feed=rss(*entries))
        self.assertIn("重大(CVSS ≥ 9) 3、高(7–8.9) 7、其他 6", summary_of(items)["summary"])

    def test_a_cve_number_run_into_the_next_word_is_still_read(self):
        """真實說明去掉標籤後是「CVE-2026-114938Vulnerability in the Oracle Java SE…」。"""
        day = "Tue, 10 Nov 2026 00:00:00 -0700"
        _, items = fortinet(feed=rss(("Java issue", "https://f.example/1", "&lt;p&gt;cve-2026-114938Vulnerability in Java&lt;/p&gt;", day)))
        self.assertEqual(items[0]["cve"], "CVE-2026-114938")

    def test_advisories_without_a_score_rank_last_and_are_noted(self):
        day = "Tue, 10 Nov 2026 00:00:00 -0700"
        entries = [(f"T{n}", f"https://f.example/{n}", "CVSSv3 Score: 5.0 text", day) for n in range(15)]
        entries.insert(0, ("NoScore", "https://f.example/x", "CVSSv4 Score: 9.9 text", day))
        health, items = fortinet(feed=rss(*entries))
        self.assertNotIn("NoScore", [i["title"] for i in cards(items)])
        self.assertTrue(any("1 則" in n and "CVSS" in n for n in health.notes), health.notes)

    def test_equal_scores_put_edge_devices_first_then_newer(self):
        entries = [(f"T{n}", f"https://f.example/{n}", "CVSSv3 Score: 8.0 text", "Mon, 09 Nov 2026 00:00:00 -0700") for n in range(15)]
        entries.append(("Newer", "https://f.example/new", "CVSSv3 Score: 8.0 text", "Tue, 10 Nov 2026 00:00:00 -0700"))
        entries.append(("Edge", "https://f.example/edge", "CVSSv3 Score: 8.0 in the SSL VPN firewall", "Sun, 08 Nov 2026 00:00:00 -0700"))
        _, items = fortinet(feed=rss(*entries))
        self.assertEqual([i["title"] for i in cards(items)][:2], ["Edge", "Newer"])

    def test_the_advisory_number_is_read_from_links_with_a_query_or_a_slash(self):
        day = "Tue, 10 Nov 2026 00:00:00 -0700"
        _, items = fortinet(feed=rss(("A", "https://fortiguard.fortinet.com/psirt/fg-ir-26-001?x=1", "t", day),
                                     ("B", "https://fortiguard.fortinet.com/psirt/FG-IR-26-002/", "t", day),
                                     ("C", "https://f.example/other", "t", day)))
        self.assertEqual(sorted(i["title"] for i in items), ["A (FG-IR-26-001)", "B (FG-IR-26-002)", "C"])

    def test_the_declared_feed_address_is_the_fallback(self):                                   # AC-S01
        calls = []
        health, items = one_round(FORTINET, {FORTINET.urls[0]: http_fetch.FetchError("network", "x"),
                                             FORTINET.urls[1]: upto(FORTINET_FEED, NOW)}, calls=calls)
        self.assertEqual((health.status, len(cards(items)), calls), ("ok", 15, list(FORTINET.urls)))
        self.assertTrue(any("備援" in n for n in health.notes), health.notes)

    def test_both_addresses_failing_is_an_error(self):                                          # AC-S02
        health, items = one_round(FORTINET, {})
        self.assertEqual((health.status, items), ("error", []))

    def test_informational_revisions_are_dropped(self):                                         # SPEC §4.2
        day = "Tue, 10 Nov 2026 00:00:00 -0700"
        _, items = fortinet(feed=rss(("A", "https://f.example/1", "Fixed a typo. This is an informational update only.", day),
                                     ("B", "https://f.example/2", "A real advisory.", day)))
        self.assertEqual([i["title"] for i in items], ["B"])


CTX = jd.JudgmentContext(WATCHLIST, Ledger({}))
BOOK = cf.ConfirmationBook(cf.parse_confirmations({"schemaVersion": cf.SCHEMA_VERSION, "confirmations": []}, NOW), CTX)


def judged(item, key):
    return judge_chain.judge_item({**item, "sourceTags": list(item["tags"]), "corroboration": 1}, CTX, {key: "ok"}, BOOK)


class JudgmentTest(unittest.TestCase):
    def test_an_msrc_item_is_tagged_microsoft_and_vulnerability(self):
        _, items = msrc()
        out = judged(next(i for i in items if "CVE-2026-109463" in i["title"]), "psirt_msrc")
        self.assertTrue({"msft", "vuln"} <= set(out["tags"]), out["tags"])
        self.assertEqual(out["admiralty"][0], "B")

    def test_a_fortinet_advisory_naming_a_watched_company_is_a_watchlist_vulnerability(self):
        """審查發現:Fortinet 的標題多半是弱點類型名稱,判定層從標題導不出 `vuln`;來源要像舊系統一樣固定帶上。"""
        day = "Tue, 10 Nov 2026 00:00:00 -0700"
        _, items = fortinet(feed=rss(("Stack-based overflow in ASUS integration connector", "https://f.example/1", "CVSSv3 Score: 7.5 text", day)))
        out = judged(items[0], "psirt_fortinet")
        self.assertIn("vuln", out["tags"])
        self.assertEqual((out["priority"], out["priorityRule"]), ("P2", "R-WATCH-VULN"))

    def test_a_critical_fortinet_edge_advisory_is_p2(self):
        """帶了 CVSS 之後:CVSS ≥ 9 且命中邊界設備關鍵字 → `R-CVSS-EDGE`(真實回應 50 則中 3 則)。"""
        _, items = fortinet()
        results = [judged(i, "psirt_fortinet") for i in cards(items)]
        edge = [r for r in results if r["priorityRule"] == "R-CVSS-EDGE"]
        self.assertEqual((len(edge), {r["priority"] for r in edge}), (3, {"P2"}))


if __name__ == "__main__":
    unittest.main()
