"""TWCERT/CC 兩個來源:`twcert`(TVN 漏洞公告,A)與 `twcert_news`(轉載新聞,C)(SPEC §4.2、S-11;票 16)。

全部用固定資料,不連外網。真實公告頁取自 2026-11-10 的 TVN-202611002,只保留標題與欄位表格。
"""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import confirmations as cf, http_fetch, judge_chain, judgment as jd  # noqa: E402
from collector import source_contract as sc, twcert  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402
from collector.ids import make_id  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "twcert"
REAL_PAGE = (FIXTURES / "tvn-page-real.html").read_text(encoding="utf-8")


class ParseRealPageTest(unittest.TestCase):
    """真實頁面是 `<th>標籤</th><td>值</td>` 的表格;CVSS 一格以 `<BR/>` 分兩行(4.0 與 3.1)。"""

    def test_all_fields_are_extracted_from_the_real_page(self):
        page = twcert.parse_tvn_page(REAL_PAGE)
        self.assertEqual(page.tvn_id, "TVN-202611002")
        self.assertEqual(page.cves, ["CVE-2026-121817"])
        self.assertEqual(page.cvss, 8.7)
        self.assertEqual(page.vectors, ["CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:N/VA:N/SC:N/SI:N/SA:N",
                                        "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:N/A:N"])
        self.assertEqual(page.products, ["Herowatch Go App 所有版本"])
        self.assertTrue(page.description.startswith("關於時間科技開發之Herowatch Go Server存在"))
        self.assertEqual(page.solution, "該產品已停止維護，建議更換為仍受支援之設備")
        self.assertEqual(page.published, "2026-11-04")


# 舊系統測試用的版面:每格一個 <div>,標籤改名(「TVN 編號」「CVE 編號」「CVSS 分數」「影響範圍」「漏洞描述」)
RELABELLED = """<html><body><div>TVN 編號</div><div>TVN-202610001</div>
<div>CVE 編號</div><div>CVE-2026-11111、CVE-2026-11112、CVE-2026-11111</div><div>CVSS 分數</div>
<p>9.8 (Critical) CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H</p>
<div>影響範圍：</div><p>Foo CMS 1.0</p><p>Foo CMS 2.0</p><div>漏洞描述</div><p>任意檔案上傳</p>
<div>建議措施</div><p>更新至 2.1 版</p><div>發布日期</div><p>2026-10-30</p></body></html>"""


class ParseOtherLayoutsTest(unittest.TestCase):
    def test_relabelled_div_layout_still_parses(self):
        page = twcert.parse_tvn_page(RELABELLED)
        self.assertEqual((page.tvn_id, page.cves, page.cvss, page.products),
                         ("TVN-202610001", ["CVE-2026-11111", "CVE-2026-11112"], 9.8, ["Foo CMS 1.0", "Foo CMS 2.0"]))
        self.assertEqual((page.description, page.solution, page.published), ("任意檔案上傳", "更新至 2.1 版", "2026-10-30"))

    def test_real_page_minified_onto_one_line_still_parses(self):
        import re
        minified = re.sub(r">\s+<", "><", REAL_PAGE).replace("\n", "")
        self.assertEqual(twcert.parse_tvn_page(minified), twcert.parse_tvn_page(REAL_PAGE))
        self.assertEqual(twcert.parse_tvn_page(minified).products, ["Herowatch Go App 所有版本"])

    def test_table_with_labels_in_td_cells_parses_when_minified(self):
        markup = ("<table><tr><td>TVN ID</td><td>TVN-202611009</td></tr>"
                  "<tr><td>CVE ID</td><td>CVE-2026-1003</td></tr></table>")
        page = twcert.parse_tvn_page(markup)
        self.assertEqual((page.tvn_id, page.cves), ("TVN-202611009", ["CVE-2026-1003"]))

    def test_cvss_label_variant_closes_the_previous_section(self):
        markup = ("<div>影響範圍</div><p>Foo CMS 1.0</p><div>CVSS 分數</div>"
                  "<p>9.8 (Critical) CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H</p>")
        page = twcert.parse_tvn_page(markup)
        self.assertEqual((page.products, page.cvss), (["Foo CMS 1.0"], 9.8))

    def test_repeated_label_rows_are_merged(self):
        markup = ("<table><tr><th>CVE ID</th><td>CVE-2026-1001</td></tr>"
                  "<tr><th>CVE ID</th><td>CVE-2026-1002</td></tr></table>")
        self.assertEqual(twcert.parse_tvn_page(markup).cves, ["CVE-2026-1001", "CVE-2026-1002"])

    def test_cvss_lines_are_recognised_even_when_the_label_is_unrecognisable(self):
        page = twcert.parse_tvn_page(REAL_PAGE.replace(">CVSS<", ">風險評分<"))
        self.assertEqual((page.cvss, len(page.vectors)), (8.7, 2))

    def test_highest_score_wins_across_versions_and_cves(self):
        markup = ("<table><tr><th>CVSS</th><td>7.5 (High) CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:N/A:N<br>"
                  "9.3 (Critical) CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N</td></tr></table>")
        self.assertEqual(twcert.parse_tvn_page(markup).cvss, 9.3)


class ParseMalformedTest(unittest.TestCase):
    """畸形頁面不拋例外;抽不到的欄位一律為空值。"""

    EMPTY = twcert.TvnPage()

    def test_hostile_or_broken_inputs_give_an_empty_page(self):
        for markup in ("", None, b"<table><tr><th>CVSS</th>", 12345, "<html><p>\u6539\u7248</p></html>",
                       "<table><tr><th>TVN ID<td><td>CVE ID</th>", "<" * 10000, "<div>" * 5000,
                       "<script>TVN ID TVN-202611002</script>"):
            with self.subTest(markup=repr(markup)[:40]):
                self.assertEqual(twcert.parse_tvn_page(markup), self.EMPTY)

    def test_truncated_real_page_keeps_what_it_has(self):
        cut = REAL_PAGE[:REAL_PAGE.index("影響產品")]
        page = twcert.parse_tvn_page(cut)
        self.assertEqual((page.tvn_id, page.cves, page.cvss, page.products, page.solution),
                         ("TVN-202611002", ["CVE-2026-121817"], 8.7, [], ""))

    def test_label_without_a_value_is_empty_not_the_next_label(self):
        page = twcert.parse_tvn_page("<table><tr><th>TVN ID</th><td></td></tr><tr><th>CVE ID</th><td>無</td></tr></table>")
        self.assertEqual((page.tvn_id, page.cves), ("", []))



UTC = timezone.utc
NOW = datetime(2026, 11, 10, 12, 0, tzinfo=UTC)
TVN_TITLE = "關於時間科技｜Herowatch Go Server - Insecure Direct Object Reference"


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status = body, status


def serving(table, log=None):
    """`table`:{網址: bytes/str 或例外};未列的網址視為連不上。`log` 記下每次請求的網址。"""
    def fetch(url, **kw):
        if log is not None:
            log.append(url)
        v = table.get(url, http_fetch.FetchError("network", "連線失敗"))
        if isinstance(v, Exception):
            raise v
        return Resp(v.encode("utf-8") if isinstance(v, str) else v)
    return fetch


def rss(*entries):
    rows = []
    for e in entries:
        parts = [f"<title>{escape(e['title'])}</title>", f"<link>{escape(e['link'])}</link>"]
        if e.get("date"):
            parts.append(f"<pubDate>{e['date'].strftime('%a, %d %b %Y %H:%M:%S GMT')}</pubDate>")
        parts.append(f"<description>{escape(e.get('summary', e['title']))}</description>")
        rows.append("<item>" + "".join(parts) + "</item>")
    return ('<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>t</title>'
            + "".join(rows) + "</channel></rss>").encode()


def tvn(n=0, age=timedelta(days=1), title=TVN_TITLE, **kw):
    return {"title": title, "link": f"https://www.twcert.org.tw/tw/cp-132-{n}-x-1.html", "date": NOW - age, **kw}


def collected_run(key, table, log=None, monotonic=None, fetch=None):
    src = twcert.SOURCES_BY_KEY[key]
    run = sc.Run() if monotonic is None else sc.Run(monotonic=monotonic)
    fetch = fetch or serving(table, log)
    items = run.collect(src.spec, lambda ctx: twcert.collect(src, ctx, fetch, NOW))
    return run, items


def collected(key, table, log=None, monotonic=None, fetch=None):
    run, items = collected_run(key, table, log, monotonic, fetch)
    return run.health[key], items


class Clock:
    """假時鐘:每抓一篇公告頁前進 `step` 秒。"""

    def __init__(self, step):
        self.t, self.step = 0.0, step

    def __call__(self):
        return self.t

    def fetching(self, table, log):
        inner = serving(table, log)

        def fetch(url, **kw):
            if url not in FEED.values():
                self.t += self.step
            return inner(url, **kw)
        return fetch


FEED = {key: src.url for key, src in twcert.SOURCES_BY_KEY.items()}


RSS_NEWS = "https://www.twcert.org.tw/tw/rss-104-1.xml"
MIRROR_NEWS = ("https://news.google.com/rss/search?q=site:twcert.org.tw/tw/cp-104%20when:7d"
               "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant")


class NewsMirrorConfigTest(unittest.TestCase):
    """M4 第 16 張(擁有者 2026-12-03 裁示):`twcert_news` 以 Google News 鏡像當備援;TVN 不加。"""

    def test_news_has_the_official_feed_then_the_mirror_and_tvn_only_its_feed(self):
        self.assertEqual(twcert.SOURCES_BY_KEY["twcert_news"].urls, (RSS_NEWS, MIRROR_NEWS))
        self.assertEqual(twcert.SOURCES_BY_KEY["twcert"].urls, ("https://www.twcert.org.tw/tw/rss-132-1.xml",))
        self.assertEqual(twcert.SOURCES_BY_KEY["twcert_news"].url, RSS_NEWS, "url 是原站網址(主網址)")


def mirror_rss(*entries):
    """Google News 鏡像的 feed:標題結尾是「 - 站名」、帶 `<source>`、description 只是指回同一連結的 HTML。"""
    rows = []
    for e in entries:
        rows.append(f"<item><title>{escape(e['title'])} - 資安電子報</title><link>{escape(e['link'])}</link>"
                    f"<pubDate>{e['date'].strftime('%a, %d %b %Y %H:%M:%S GMT')}</pubDate>"
                    f"<description>{escape('<a href=' + chr(34) + e['link'] + chr(34) + '>' + e['title'] + '</a>')}</description>"
                    f"<source url=\"https://www.twcert.org.tw\">資安電子報</source></item>")
    return ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>t</title>'
            + "".join(rows) + "</channel></rss>").encode()


NEWS_TITLE = "冒名短劇APP誘導開啟無障礙權限,籲Android使用者僅從官方商店下載"
OFFICIAL = {"title": NEWS_TITLE, "link": "https://www.twcert.org.tw/tw/cp-104-11426-ea310-1.html",
            "date": NOW - timedelta(days=1), "summary": "冒名短劇 APP 的手法"}
MIRRORED = {"title": NEWS_TITLE, "link": "https://news.google.com/rss/articles/CBMiZEFVX3lxTE1sQmJB",
            "date": NOW - timedelta(days=1)}
HTML_PAGE = http_fetch.FetchError("html", "預期 feed 卻收到 HTML 頁面", 200)


class NewsMirrorFallbackTest(unittest.TestCase):
    def test_a_working_official_feed_never_touches_the_mirror_and_items_are_unchanged(self):     # 第 2 條
        log = []
        health, items = collected("twcert_news", {RSS_NEWS: rss(OFFICIAL), MIRROR_NEWS: mirror_rss(MIRRORED)}, log)
        self.assertEqual(log, [RSS_NEWS])
        self.assertEqual((health.status, health.notes), ("ok", []))
        self.assertEqual([(i["id"], i["title"], i["url"], i["summary"]) for i in items],
                         [(make_id("twcert", OFFICIAL["link"], NEWS_TITLE), NEWS_TITLE, OFFICIAL["link"], "冒名短劇 APP 的手法")])

    def test_an_html_official_feed_falls_back_to_the_mirror_and_says_so(self):                   # 第 3 條
        log = []
        health, items = collected("twcert_news", {RSS_NEWS: HTML_PAGE, MIRROR_NEWS: mirror_rss(MIRRORED)}, log)
        self.assertEqual(log, [RSS_NEWS, MIRROR_NEWS])
        self.assertEqual((health.status, health.items), ("ok", 1))
        self.assertEqual(health.notes, ["改用備援網址 #1:主網址失敗,原因:回應是 HTML 頁面而非預期格式"])

    def test_mirror_items_drop_the_site_suffix_and_the_link_only_summary(self):                  # 第 4 條
        health, items = collected("twcert_news", {RSS_NEWS: HTML_PAGE, MIRROR_NEWS: mirror_rss(MIRRORED)})
        self.assertEqual(items[0]["title"], NEWS_TITLE)
        self.assertEqual(items[0]["summary"], "")
        self.assertEqual((items[0]["url"], items[0]["sources"]),
                         (MIRRORED["link"], [{"name": "TWCERT/CC 資安新聞", "url": MIRRORED["link"]}]))
        self.assertEqual((items[0]["sourceKey"], items[0]["id"]),
                         ("twcert_news", make_id("twcert", MIRRORED["link"], NEWS_TITLE)))

    def test_the_window_applies_to_mirror_items_too(self):                                       # 第 5 條
        old = {**MIRRORED, "link": "https://news.google.com/rss/articles/OLD", "title": "舊的一則",
               "date": NOW - timedelta(days=twcert.WINDOW_DAYS + 1)}
        health, items = collected("twcert_news", {RSS_NEWS: HTML_PAGE, MIRROR_NEWS: mirror_rss(MIRRORED, old)})
        self.assertEqual([i["url"] for i in items], [MIRRORED["link"]])

    def test_both_failing_lists_both_reasons(self):                                              # 第 6 條
        timeout = http_fetch.FetchError("timeout", "逾時")
        health, items = collected("twcert_news", {RSS_NEWS: HTML_PAGE, MIRROR_NEWS: timeout})
        self.assertEqual((health.status, items), ("error", []))
        self.assertEqual(health.error, "AllUrlsFailed: 所有網址皆失敗:回應是 HTML 頁面而非預期格式、連線逾時")

    def test_an_empty_mirror_is_an_error_not_a_normal_empty_round(self):                         # M4 第 23 張:2026-12-09 起的線上情況
        health, items = collected("twcert_news", {RSS_NEWS: HTML_PAGE, MIRROR_NEWS: mirror_rss()})
        self.assertEqual((health.status, items), ("error", []))
        self.assertEqual(health.error, "AllUrlsFailed: 所有網址皆失敗:回應是 HTML 頁面而非預期格式、備援回空的 feed")

    def test_a_backup_that_is_not_a_mirror_keeps_its_title_and_summary(self):                    # 審查:判斷看網址,不看序號
        news = twcert.SOURCES_BY_KEY["twcert_news"]
        other = twcert.TwcertSource(news.spec, news.label, (RSS_NEWS, "https://backup.example/rss.xml"), news.tags, False)
        run = sc.Run()
        entry = {**OFFICIAL, "title": f"{NEWS_TITLE} - 資安電子報"}
        items = run.collect(other.spec, lambda ctx: twcert.collect(
            other, ctx, serving({RSS_NEWS: HTML_PAGE, "https://backup.example/rss.xml": rss(entry)}), NOW))
        self.assertEqual((items[0]["title"], items[0]["summary"]), (f"{NEWS_TITLE} - 資安電子報", "冒名短劇 APP 的手法"))

    def test_the_mirror_window_follows_the_channel_window(self):
        self.assertIn(f"%20when:{twcert.WINDOW_DAYS}d&", twcert.SOURCES_BY_KEY["twcert_news"].urls[1])


class HtmlThenBudgetTest(unittest.TestCase):
    """第 6 條(M4 第 16 張,12-03 19:35 那輪):預設標頭回 200 的錯誤頁、換標頭後時間額度用盡。"""

    def test_the_health_row_keeps_the_error_pages_status(self):
        page = {"url": FEED["twcert_news"], "via": "default", "status": 200, "ms": 1382, "bytes": 730, "server": "",
                "contentType": "text/html; charset=UTF-8", "cfRay": False, "cfMitigated": None, "cookieNames": [],
                "title": "Error"}

        def fetch(url, **kw):
            # 主網址:錯誤頁之後時間額度用盡(12-03 19:35 線上那樣);鏡像(#212 起的備援)也因時間不夠失敗,沒有指紋
            raise http_fetch.FetchError("budget", "這次抓取的時間額度用盡,停止抓取",
                                        html_seen=[page] if url == FEED["twcert_news"] else [])
        health, items = collected("twcert_news", {}, fetch=fetch)
        self.assertEqual((health.status, health.http, items), ("error", 200, []), "鏡像沒有回應,不會蓋掉錯誤頁的狀態碼")
        self.assertEqual(health.error, "AllUrlsFailed: 所有網址皆失敗:抓取的時間額度用盡、抓取的時間額度用盡")


class CollectTvnTest(unittest.TestCase):
    def test_feed_entry_is_enriched_from_its_advisory_page(self):
        e = tvn()
        health, items = collected("twcert", {FEED["twcert"]: rss(e), e["link"]: REAL_PAGE})
        self.assertEqual((health.status, health.items, health.raw, health.notes, health.http), ("ok", 1, 1, [], 200))
        item = items[0]
        self.assertEqual(item["id"], make_id("twcert", e["link"], TVN_TITLE))
        self.assertEqual((item["cve"], item["cvss"], item["assets"]), ("CVE-2026-121817", 8.7, "Herowatch Go App 所有版本"))
        self.assertEqual(item["summary"].split(" | "), [
            "TVN-202611002", "CVE:CVE-2026-121817",
            "CVSS 最高 8.7(CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:N/VA:N/SC:N/SI:N/SA:N、"
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:N/A:N)",
            "關於時間科技開發之Herowatch Go Server存在Insecure Direct Object Reference漏洞，"
            "已通過身分鑑別之遠端攻擊者可修改特定參數，存取或操作其他使用者資料與功能。",
            "解決方法:該產品已停止維護，建議更換為仍受支援之設備"])
        self.assertEqual((item["title"], item["url"], item["date"], item["dateInferred"]),
                         (TVN_TITLE, e["link"], e["date"].isoformat(), False))
        self.assertEqual((item["tier"], item["sourceKey"], item["tags"]), (1, "twcert", ["taiwan", "vuln"]))
        self.assertEqual(item["sources"], [{"name": "TWCERT/CC TVN 漏洞公告", "url": e["link"]}])


    def test_a_failing_page_keeps_the_feed_fields_and_leaves_a_note(self):
        good, bad = tvn(0), tvn(1, title="某廠商｜某產品 - Path Traversal")
        health, items = collected("twcert", {FEED["twcert"]: rss(good, bad), good["link"]: REAL_PAGE})
        self.assertEqual((health.status, len(items)), ("ok", 2))
        by_url = {i["url"]: i for i in items}
        self.assertEqual(by_url[good["link"]]["cvss"], 8.7)
        self.assertNotIn("cvss", by_url[bad["link"]])
        self.assertEqual(by_url[bad["link"]]["summary"], "某廠商｜某產品 - Path Traversal")      # feed 的 description
        self.assertEqual(len(health.notes), 1)
        self.assertIn("1/2 篇公告頁抓取失敗", health.notes[0])


    def test_pages_that_all_yield_no_cve_or_cvss_are_flagged_as_a_layout_change(self):
        a, b = tvn(0), tvn(1)
        changed = "<html><body><p>網站改版</p></body></html>"
        health, items = collected("twcert", {FEED["twcert"]: rss(a, b), a["link"]: changed, b["link"]: changed})
        self.assertEqual((health.status, len(items)), ("ok", 2))
        self.assertEqual(len(health.notes), 1)
        self.assertIn("2 篇公告頁皆未抽出 CVE / CVSS,頁面結構可能已改版", health.notes[0])

    def test_one_page_with_cve_is_enough_to_not_flag_a_layout_change(self):
        a, b = tvn(0), tvn(1)
        health, _ = collected("twcert", {FEED["twcert"]: rss(a, b), a["link"]: REAL_PAGE, b["link"]: "<p>x</p>"})
        self.assertEqual(health.notes, [])


    def test_pages_past_the_120_second_budget_are_skipped_and_flagged(self):
        entries = [tvn(i, age=timedelta(hours=1 + i)) for i in range(4)]
        table = {FEED["twcert"]: rss(*entries), **{e["link"]: REAL_PAGE for e in entries}}
        clock, log = Clock(step=50), []
        health, items = collected("twcert", table, monotonic=clock, fetch=clock.fetching(table, log))
        self.assertEqual(log[1:], [e["link"] for e in entries[:3]])          # 50、100、150 秒:第 4 篇不抓
        self.assertEqual((health.status, len(items)), ("ok", 4))             # 未豐富化者仍保留 feed 欄位
        self.assertEqual([("cvss" in i) for i in items], [True, True, True, False])
        self.assertEqual(health.notes, ["超過時間預算,1 篇公告頁未豐富化"])

    def test_page_requests_get_a_timeout_bounded_by_the_budget(self):
        seen = []
        e = tvn()

        def fetch(url, **kw):
            seen.append(kw.get("timeout"))
            return serving({FEED["twcert"]: rss(e), e["link"]: REAL_PAGE})(url)
        collected("twcert", {}, fetch=fetch)
        self.assertEqual(seen, [20, 20])                                     # 單篇 20 秒,仍受預算收斂


    def test_first_cve_and_at_most_six_products(self):
        e = tvn()
        products = "".join(f"<p>產品 {i}</p>" for i in range(8))
        page = RELABELLED.replace("<p>Foo CMS 1.0</p><p>Foo CMS 2.0</p>", products)
        _, items = collected("twcert", {FEED["twcert"]: rss(e), e["link"]: page})
        self.assertEqual(items[0]["cve"], "CVE-2026-11111")
        self.assertEqual(items[0]["assets"], "產品 0; 產品 1; 產品 2; 產品 3; 產品 4; 產品 5")

    def test_summaries_are_capped(self):
        e = tvn(0)
        long_page = REAL_PAGE.replace("該產品已停止維護", "x" * 1000)
        _, items = collected("twcert", {FEED["twcert"]: rss(e), e["link"]: long_page})
        self.assertEqual(len(items[0]["summary"]), 600)
        _, news = collected("twcert_news", {FEED["twcert_news"]: rss({**tvn(1), "summary": "y" * 1000})})
        self.assertEqual(news[0]["summary"], "y" * 400)

    def test_a_page_with_only_a_cve_or_only_a_cvss_is_not_a_layout_change(self):
        only_cve = "<table><tr><th>CVE ID</th><td>CVE-2026-1001</td></tr></table>"
        only_cvss = "<table><tr><th>CVSS</th><td>9.8 (Critical) CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H</td></tr></table>"
        for page in (only_cve, only_cvss):
            with self.subTest(page=page[:40]):
                e = tvn()
                health, _ = collected("twcert", {FEED["twcert"]: rss(e), e["link"]: page})
                self.assertEqual(health.notes, [])

    def test_window_is_seven_days_and_cap_twenty_without_a_degraded_note(self):            # S-5
        self.assertEqual((twcert.WINDOW_DAYS, twcert.CAP), (7, 20))
        fresh = [tvn(i, age=timedelta(hours=1 + i)) for i in range(22)]
        edge, old = tvn(100, age=timedelta(days=7)), tvn(101, age=timedelta(days=7, seconds=1))
        entries = fresh + [edge, old]
        health, items = collected("twcert", {FEED["twcert"]: rss(*entries), **{e["link"]: REAL_PAGE for e in entries}})
        self.assertEqual([i["url"] for i in items], [e["link"] for e in fresh[:20]])
        self.assertEqual((health.raw, health.items, health.truncated, health.notes), (24, 20, 3, []))
        edge_only, _ = collected("twcert", {FEED["twcert"]: rss(edge, old), edge["link"]: REAL_PAGE})
        self.assertEqual(edge_only.items, 1)                                 # 7 天整:含

    def test_undated_feed_entry_takes_the_advisory_publication_date(self):
        e = tvn(date=None)
        _, items = collected("twcert", {FEED["twcert"]: rss({**e, "date": None}), e["link"]: REAL_PAGE})
        # 公開日期只有日期,以臺北時間 00:00 解讀
        self.assertEqual((items[0]["date"], items[0]["dateInferred"]), ("2026-11-03T16:00:00+00:00", False))

    def test_undated_entry_without_a_usable_page_date_is_stamped_now(self):
        e = tvn(date=None)
        page = REAL_PAGE.replace("2026-11-04", "不詳")
        _, items = collected("twcert", {FEED["twcert"]: rss({**e, "date": None}), e["link"]: page})
        self.assertEqual((items[0]["date"], items[0]["dateInferred"]), (NOW.isoformat(), True))


class ForeignAdvisoryLinkTest(unittest.TestCase):
    """公告頁的網址取自 feed 的 `<link>`:不在原站的先記下來(M4 第 42 張第一階段:只記錄,照樣抓)。"""

    def run_with(self, *links):
        entries = [tvn(n, link=link) for n, link in enumerate(links)]
        log = []
        table = {FEED["twcert"]: rss(*entries), **{e["link"]: REAL_PAGE for e in entries}}
        run, items = collected_run("twcert", table, log)
        return run, items, log

    def test_links_on_the_original_site_are_not_recorded(self):
        run, items, _ = self.run_with("https://www.twcert.org.tw/tw/cp-132-1-x-1.html")
        self.assertEqual((run.foreign_links, len(items)), ([], 1))

    def test_a_link_on_another_host_is_recorded_and_still_fetched(self):
        link = "https://evil.example/tw/cp-132-1-x-1.html?k=SECRET"
        run, items, log = self.run_with(link)
        self.assertEqual(run.foreign_links, [{"source": "twcert", "scheme": "https", "host": "evil.example", "port": None}])
        self.assertIn(link, log)
        self.assertEqual((run.health["twcert"].notes, items[0]["cve"]), ([], "CVE-2026-121817"))

    def test_plain_http_on_the_original_host_is_recorded(self):
        run, _, _ = self.run_with("http://www.twcert.org.tw/tw/cp-132-1-x-1.html")
        self.assertEqual(run.foreign_links, [{"source": "twcert", "scheme": "http", "host": "www.twcert.org.tw", "port": None}])

    def test_another_port_on_the_original_host_is_recorded(self):
        run, _, _ = self.run_with("https://www.twcert.org.tw:8443/tw/cp-132-1-x-1.html")
        self.assertEqual(run.foreign_links, [{"source": "twcert", "scheme": "https", "host": "www.twcert.org.tw", "port": 8443}])

    def test_the_default_port_written_out_is_fine(self):
        run, _, _ = self.run_with("https://www.twcert.org.tw:443/tw/cp-132-1-x-1.html")
        self.assertEqual(run.foreign_links, [])

    def test_an_unreadable_port_is_recorded_without_failing(self):
        run, items, _ = self.run_with("https://www.twcert.org.tw:99999999/x")
        self.assertEqual((run.foreign_links, len(items)), ([{"source": "twcert", "scheme": "", "host": "", "port": None}], 1))

    def test_a_look_alike_host_is_recorded(self):
        for host in ("twcert.org.tw", "www.twcert.org.tw.evil.example", "evilwww.twcert.org.tw", "WWW.TWCERT.ORG.TW."):
            with self.subTest(host=host):
                run, _, _ = self.run_with(f"https://{host}/tw/cp-132-1-x-1.html")
                self.assertEqual([r["host"] for r in run.foreign_links], [host.lower()])

    def test_upper_case_host_of_the_original_site_is_fine(self):
        run, _, _ = self.run_with("https://WWW.TWCERT.ORG.TW/tw/cp-132-1-x-1.html")
        self.assertEqual(run.foreign_links, [])

    def test_the_same_host_is_recorded_once(self):
        run, _, _ = self.run_with("https://evil.example/a", "https://evil.example/b", "https://other.example/c")
        self.assertEqual([r["host"] for r in run.foreign_links], ["evil.example", "other.example"])

    def test_the_news_channel_fetches_no_pages_and_records_nothing(self):
        run, _ = collected_run("twcert_news", {FEED["twcert_news"]: rss({**NEWS, "link": "https://evil.example/n"})})
        self.assertEqual(run.foreign_links, [])


class CollectNewsTest(unittest.TestCase):
    def test_news_channel_never_fetches_pages_and_strips_html_from_the_summary(self):
        e = {"title": "CISA更新Medusa勒索軟體安全防護指引", "link": "https://www.twcert.org.tw/tw/cp-104-1-x-1.html",
             "date": NOW - timedelta(days=1), "summary": "<p>CISA 與 FBI <b>更新</b>指引。</p><p>第二段</p>"}
        log = []
        health, items = collected("twcert_news", {FEED["twcert_news"]: rss(e)}, log=log)
        self.assertEqual(log, [FEED["twcert_news"]])
        self.assertEqual((health.status, health.notes), ("ok", []))
        item = items[0]
        self.assertEqual(item["summary"], "CISA 與 FBI 更新指引。\n第二段")
        self.assertEqual((item["tier"], item["sourceKey"], item["tags"]), (6, "twcert_news", ["taiwan"]))
        self.assertEqual(item["sources"], [{"name": "TWCERT/CC 資安新聞", "url": e["link"]}])
        self.assertEqual(item["id"], make_id("twcert", e["link"], e["title"]))
        self.assertNotIn("cvss", item)



def one_round(now, table, state):
    """兩個來源同一輪走 `Run`,回傳 `(run, items_by_key, summary)`。"""
    run = sc.Run()
    items = {src.spec.key: run.collect(src.spec, lambda ctx, src=src: twcert.collect(src, ctx, serving(table), now))
             for src in twcert.SOURCES}
    stale = sc.update_stale(state, list(run.health.values()), now)
    return run, items, sc.summarize(run, stale)


NEWS = {"title": "CISA更新Medusa勒索軟體安全防護指引", "link": "https://www.twcert.org.tw/tw/cp-104-9-x-1.html",
        "date": NOW - timedelta(days=1), "summary": "<p>CISA 與 FBI 發布 Medusa 勒索軟體防護指引。</p>"}


def both(tvn_entries=(), news_entries=(NEWS,), pages=None):
    table = {FEED["twcert"]: rss(*tvn_entries), FEED["twcert_news"]: rss(*news_entries)}
    table.update(pages or {})
    return table


class RoundTest(unittest.TestCase):
    """兩個獨立來源與健康列(§4.2);`twcert` 是關鍵來源,`twcert_news` 不是(S-11)。"""

    def test_two_separate_health_rows_and_independent_failure(self):
        e = tvn()
        run, items, summary = one_round(NOW, {FEED["twcert_news"]: rss(NEWS)}, {})
        self.assertEqual({k: (h.status, h.tier) for k, h in run.health.items()},
                         {"twcert": ("error", 1), "twcert_news": ("ok", 6)})
        self.assertEqual(summary["criticalErrors"], ["twcert"])
        run, _, summary = one_round(NOW, {FEED["twcert"]: rss(e), e["link"]: REAL_PAGE}, {})
        self.assertEqual({k: h.status for k, h in run.health.items()}, {"twcert": "ok", "twcert_news": "error"})
        self.assertEqual(summary["criticalErrors"], [])                       # twcert_news 不是關鍵來源

    def test_twcert_going_quiet_beyond_thirty_days_is_critical_stale(self):
        state = {}
        e = tvn()
        one_round(NOW, both([e], pages={e["link"]: REAL_PAGE}), state)
        quiet = both([], [])
        _, _, day30 = one_round(NOW + timedelta(days=30, hours=23), quiet, state)
        self.assertEqual(day30["criticalStale"], [])
        run, _, day31 = one_round(NOW + timedelta(days=31), quiet, state)
        self.assertEqual(day31["criticalStale"], ["twcert"])
        self.assertEqual(run.health["twcert_news"].stale_days, 31)            # 逾期,但不列入關鍵來源彙總


CTX = jd.JudgmentContext(Watchlist.load(), Ledger({}))
BOOK = cf.ConfirmationBook(cf.parse_confirmations({"schemaVersion": cf.SCHEMA_VERSION, "confirmations": []}, NOW), CTX)
OK = {"twcert": "ok", "twcert_news": "ok"}


class JudgedTest(unittest.TestCase):
    """用實際建出的項目走整串判定(judge_chain)。"""

    def test_critical_tvn_from_the_page_lands_on_r_tvn_critical(self):                  # AC-R18、AC-A03
        e = tvn()
        page = REAL_PAGE.replace("8.7 (High)", "9.1 (Critical)")
        _, items, _ = one_round(NOW, both([e], [], {e["link"]: page}), {})
        judged = judge_chain.judge_item(items["twcert"][0], CTX, OK, BOOK)
        self.assertEqual((judged["priority"], judged["priorityRule"]), ("P2", "R-TVN-CRITICAL"))
        self.assertEqual((judged["admiralty"][0], judged["confidence"]), ("A", "confirmed"))

    def test_tvn_below_nine_is_not_r_tvn_critical(self):                                  # AC-R19
        e = tvn()
        _, items, _ = one_round(NOW, both([e], [], {e["link"]: REAL_PAGE}), {})                 # 8.7
        self.assertNotEqual(judge_chain.judge_item(items["twcert"][0], CTX, OK, BOOK)["priorityRule"], "R-TVN-CRITICAL")

    def test_syndicated_cisa_ransomware_guidance_is_not_escalated(self):                  # AC-R21、AC-A04
        _, items, _ = one_round(NOW, both(), {})
        judged = judge_chain.judge_item(items["twcert_news"][0], CTX, OK, BOOK)
        self.assertNotEqual(judged["priorityRule"], "R-TW-RANSOM-CONTEXT")
        self.assertIn(judged["priority"], ("P2", "P3"))
        self.assertEqual((judged["admiralty"][0], judged["assessment"]["twLevel"]), ("C", "低"))
        self.assertNotEqual(judged["confidence"], "confirmed")


if __name__ == "__main__":
    unittest.main()
