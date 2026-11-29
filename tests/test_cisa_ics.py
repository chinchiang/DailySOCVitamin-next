"""來源 `cisa_ics`:CISA ICS 通告(CSAF)(SPEC §4.2 T4、AC-R20;M4 第 03 張)。

全部用固定資料,不連外網。`tests/fixtures/cisa_ics/` 取自 2026-11-29 的 `cisagov/CSAF`(TLP:WHITE):
`changes-slice.csv` 是 `changes.csv` 的 20 列;四份通告是原檔——一般通告(一個 CVE)、多個 CVE、醫療器材(ICSMA)、
以及 2026-09 被撤銷的通告(CVE 遭駁回;狀態仍是 final,靠摘要與修訂紀錄的文字才認得出來)。
"""
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import cisa_ics, confirmations as cf, http_fetch, judge_chain, judgment as jd  # noqa: E402
from collector import rules_table as rt, source_contract as sc  # noqa: E402
from collector.ids import make_id  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

UTC = timezone.utc
FIXTURES = ROOT / "tests" / "fixtures" / "cisa_ics"
SLICE = (FIXTURES / "changes-slice.csv").read_text(encoding="utf-8")
NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)
BASE = cisa_ics.BASE_URL


def real(code):
    return (FIXTURES / f"{code}.json").read_bytes()


def advisory(code, *, title="Vendor Product", released="2026-11-24T06:00:00.000000Z", cves=("CVE-2026-0001",), scores=(7.5,),
             summary="Successful exploitation could allow code execution.", status="final", products=(("Vendor", "Product"),)):
    """最小的合成通告(欄位位置與真實通告相同)。"""
    doc = {"document": {"title": title, "notes": [{"category": "summary", "text": summary}],
                        "references": [{"category": "self", "url": f"https://www.cisa.gov/news-events/ics-advisories/{code}"}],
                        "tracking": {"id": code.upper(), "status": status, "current_release_date": released,
                                     "revision_history": [{"number": "1", "date": released, "summary": "Initial Publication"}]}},
           "product_tree": {"branches": [{"category": "vendor", "name": v, "branches": [{"category": "product_name", "name": p}]}
                                         for v, p in products]},
           "vulnerabilities": [{"cve": c, "scores": [{"cvss_v3": {"baseScore": s}}]} for c, s in zip(cves, scores)]}
    return json.dumps(doc).encode("utf-8")


def changes(*rows):
    return "".join(f'"{when[:4]}/{code}.json","{when}"\n' for code, when in rows).encode("utf-8")


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status = body, status


def serving(table, calls=None):
    """`fetch(url, **kw)`:依網址回應;值是例外就拋出;沒列的網址當連線失敗。"""
    def fetch(url, **kw):
        if calls is not None:
            calls.append(url)
        v = table.get(url, http_fetch.FetchError("network", "連線失敗"))
        if isinstance(v, Exception):
            raise v
        return Resp(v)
    return fetch


def one_round(table, now=NOW, mono=None, calls=None):
    run = sc.Run(**({"monotonic": mono} if mono else {}))
    items = run.collect(cisa_ics.SPEC, lambda ctx: cisa_ics.collect(ctx, serving(table, calls), now))
    return run.health["cisa_ics"], items


def world(*codes, extra=None):
    """變更清單是真實的 20 列;`codes` 的通告用真實檔案,其餘視窗內的通告用合成的。"""
    table = {BASE + "changes.csv": SLICE.encode("utf-8")}
    for line in SLICE.splitlines():
        path, when = [x.strip('"') for x in line.split(",")]
        code = path.split("/")[1][:-5]
        table[BASE + path] = real(code) if code in codes else advisory(code, released=when)
    table.update(extra or {})
    return table


class ParamsTest(unittest.TestCase):
    def test_window_and_cap_come_from_the_rules_table(self):
        """擁有者 2026-11-29 裁示:7 天、上限 40(舊系統是 14 天;發布集中的週會截斷)。"""
        self.assertEqual((rt.PARAMS["cisaIcsWindowDays"], rt.PARAMS["cisaIcsCap"]), (7, 40))
        self.assertEqual((cisa_ics.WINDOW_DAYS, cisa_ics.CAP), (7, 40))

    def test_the_source_is_tier_4_and_keeps_its_listed_budget(self):
        self.assertEqual((cisa_ics.SPEC.key, cisa_ics.SPEC.tier, cisa_ics.SPEC.critical), ("cisa_ics", 4, False))
        self.assertEqual(sc.source_budget_sec("cisa_ics"), 120)


class ParseChangesTest(unittest.TestCase):
    def test_every_row_of_the_real_slice_is_recognised(self):
        rows = cisa_ics.parse_changes(SLICE)
        self.assertEqual(len(rows), 20)
        self.assertEqual(rows[0], ("2026/icsa-26-328-03.json", "icsa-26-328-03", "2026-11-24T06:00:00.000000Z"))
        self.assertIn("icsma-26-295-01", [code for _, code, _ in rows])

    def test_an_advisory_listed_twice_keeps_only_its_newest_row(self):
        text = ('"2026/icsa-26-001-01.json","2026-11-01T06:00:00.000000Z"\n'
                '"2026/ICSA-26-001-01.json","2026-11-20T06:00:00.000000Z"\n'
                '"2026/icsa-26-002-01.json","2026-11-10T06:00:00.000000Z"\n')
        rows = cisa_ics.parse_changes(text)
        self.assertEqual([(code, when[:10]) for _, code, when in rows], [("icsa-26-001-01", "2026-11-20"), ("icsa-26-002-01", "2026-11-10")])

    def test_other_lines_are_ignored_but_a_file_with_no_advisory_row_is_a_failure(self):
        """格式改版時不得以「0 筆、ok」呈現(AC-S04)。"""
        mixed = 'path,date\n"2026/readme.txt","2026-11-01"\n"2026/icsa-26-001-01.json","2026-11-01T06:00:00.000000Z"\n\n'
        self.assertEqual(len(cisa_ics.parse_changes(mixed)), 1)
        for text in ("", "path,date\n", "<html><body>Not Found</body></html>", '"2026/readme.txt","2026-11-01"\n'):
            with self.assertRaises(sc.SourceFailure, msg=text):
                cisa_ics.parse_changes(text)


class ParseAdvisoryTest(unittest.TestCase):
    def parsed(self, code):
        return cisa_ics.parse_advisory(json.loads(real(code)), code)

    def test_a_real_advisory_gives_title_summary_date_url_cve_cvss_and_products(self):
        adv = self.parsed("icsa-26-328-03")
        self.assertEqual(adv.title, "Danfoss AK-SM 8xxA Series (ICSA-26-328-03)")
        self.assertTrue(adv.summary.startswith("Successful exploitation of this vulnerability could allow an attacker to execute arbitrary"))
        self.assertEqual(adv.released, "2026-11-24T06:00:00.000000Z")
        self.assertEqual(adv.url, "https://www.cisa.gov/news-events/ics-advisories/icsa-26-328-03")
        self.assertEqual((adv.cves, adv.cvss), (["CVE-2026-129713"], 9.8))
        self.assertEqual(adv.products, ["Danfoss AK-SM8xxA"])
        self.assertFalse(adv.revoked)

    def test_several_vulnerabilities_keep_every_cve_in_order_and_the_highest_score(self):
        adv = self.parsed("icsa-26-281-02")
        self.assertEqual(adv.cves, ["CVE-2026-100730", "CVE-2026-105281", "CVE-2026-85479", "CVE-2026-101022", "CVE-2026-105278",
                                    "CVE-2026-104629"])
        self.assertEqual(adv.cvss, 9.8)
        self.assertEqual(adv.products, ["Grid Protection Alliance openPDC", "Grid Protection Alliance openPDC (Docker image)",
                                        "Grid Protection Alliance openHistorian"])
        self.assertEqual(adv.summary, "")                         # 這則真實通告沒有摘要文字

    def test_a_vendor_named_like_its_product_is_not_repeated(self):
        """真實通告有廠商與產品同名的(例:libumqtt);不要寫成「libumqtt libumqtt」。"""
        doc = json.loads(advisory("icsa-26-001-01", products=(("libumqtt", "libumqtt"), ("Acme", "Acme Gateway"), ("", "Solo"))))
        self.assertEqual(cisa_ics.parse_advisory(doc, "icsa-26-001-01").products, ["libumqtt", "Acme Gateway", "Solo"])

    def test_a_medical_advisory_links_to_the_medical_advisories_page(self):
        adv = self.parsed("icsma-26-295-01")
        self.assertEqual(adv.url, "https://www.cisa.gov/news-events/ics-medical-advisories/icsma-26-295-01")
        self.assertEqual((adv.cves, adv.cvss), (["CVE-2026-111594"], 8.1))

    def test_the_real_revoked_advisory_is_recognised(self):
        """2026-09 的實例:狀態仍是 final;摘要寫「This advisory is revoked」、修訂紀錄寫「Revoked advisory as the CVE is rejected」。"""
        self.assertTrue(self.parsed("icsa-26-209-02").revoked)

    def test_revocation_is_read_from_the_summary_the_latest_revision_or_the_status(self):
        base = json.loads(advisory("icsa-26-001-01"))
        self.assertFalse(cisa_ics.parse_advisory(base, "icsa-26-001-01").revoked)
        by_summary = json.loads(advisory("icsa-26-001-01", summary="This advisory has been withdrawn."))
        by_revision = json.loads(advisory("icsa-26-001-01"))
        by_revision["document"]["tracking"]["revision_history"].append({"number": "2", "date": "2026-11-25", "summary": "Revoked advisory"})
        for doc in (by_summary, by_revision):
            self.assertTrue(cisa_ics.parse_advisory(doc, "icsa-26-001-01").revoked)

    def test_words_like_rejects_in_a_mitigation_do_not_revoke_an_advisory(self):
        """真實通告 ICSA-26-246-02 的緩解措施寫「cloud rejects connections」;早期修訂寫過撤銷、之後又恢復的也不算。"""
        for summary in ("The cloud rejects connections from old clients.", "The device accepts a revoked certificate.",
                        "A withdrawn firmware image can still be installed. This advisory describes the fix."):
            doc = json.loads(advisory("icsa-26-001-01", summary=summary))
            self.assertFalse(cisa_ics.parse_advisory(doc, "icsa-26-001-01").revoked, summary)
        product = json.loads(advisory("icsa-26-001-01"))
        product["document"]["tracking"]["revision_history"].append({"number": "2", "summary": "Update A - Withdrawn product X from the affected list"})
        self.assertFalse(cisa_ics.parse_advisory(product, "icsa-26-001-01").revoked, "撤掉的是產品,不是通告")
        restored = json.loads(advisory("icsa-26-001-01"))
        restored["document"]["tracking"]["revision_history"] = [{"number": "1", "summary": "Revoked advisory"},
                                                                 {"number": "2", "summary": "Republished with corrected data"}]
        self.assertFalse(cisa_ics.parse_advisory(restored, "icsa-26-001-01").revoked)

    def test_missing_or_odd_fields_fall_back_instead_of_raising(self):
        adv = cisa_ics.parse_advisory({"document": {}}, "icsa-26-001-01")
        self.assertEqual((adv.title, adv.summary, adv.released, adv.cves, adv.cvss, adv.products, adv.cosmetic),
                         ("ICSA-26-001-01", "", None, [], None, [], False))
        self.assertEqual(adv.url, "https://www.cisa.gov/news-events/ics-advisories/icsa-26-001-01")
        odd = {"document": {"title": 7, "notes": "x", "references": [None, {"category": "self", "url": 5}], "tracking": []},
               "product_tree": {"branches": "x"}, "vulnerabilities": [None, {"cve": 9, "scores": "x"}, {"scores": [{"cvss_v3": {"baseScore": "9"}}]}]}
        adv = cisa_ics.parse_advisory(odd, "icsma-26-001-01")
        self.assertEqual((adv.title, adv.cves, adv.cvss, adv.products), ("ICSMA-26-001-01", [], None, []))
        self.assertEqual(adv.url, "https://www.cisa.gov/news-events/ics-medical-advisories/icsma-26-001-01")
        for bad in (None, [], {"document": "x"}, {}):
            with self.assertRaises(sc.SourceFailure):
                cisa_ics.parse_advisory(bad, "icsa-26-001-01")

    def test_the_link_is_built_from_the_advisory_number_whatever_the_document_says(self):
        """不採信通告自帶的連結:網址一律由編號組出。"""
        for url in ("https://evil.example/ics-advisories/icsa-26-001-01", "https://www.cisa.gov/news-events/ics-advisories/icsa-25-999-01",
                    "http://www.cisa.gov/news-events/ics-advisories/icsa-26-001-01"):
            doc = json.loads(advisory("icsa-26-001-01"))
            doc["document"]["references"] = [{"category": "self", "url": url}]
            self.assertEqual(cisa_ics.parse_advisory(doc, "icsa-26-001-01").url,
                             "https://www.cisa.gov/news-events/ics-advisories/icsa-26-001-01", url)

    def test_scores_from_cvss_v4_count_and_only_numbers_in_range_are_scores(self):
        doc = json.loads(advisory("icsa-26-001-01"))
        doc["vulnerabilities"] = [{"cve": "CVE-2026-1", "scores": [{"cvss_v3": {"baseScore": 6.1}}, {"cvss_v4": {"baseScore": 9.3}}]},
                                  {"cve": "CVE-2026-2", "scores": [{"cvss_v3": {"baseScore": 99}}, {"cvss_v3": {"baseScore": True}}]}]
        self.assertEqual(cisa_ics.parse_advisory(doc, "icsa-26-001-01").cvss, 9.3)
        doc["vulnerabilities"] = [{"cve": "CVE-2026-1", "scores": [{"cvss_v3": {"baseScore": True}}]}]
        self.assertIsNone(cisa_ics.parse_advisory(doc, "icsa-26-001-01").cvss, "布林不是分數")

    def test_a_product_listed_twice_appears_once(self):
        doc = json.loads(advisory("icsa-26-001-01", products=(("Acme", "Gateway"), ("Acme", "Gateway"), ("Acme", "Router"))))
        self.assertEqual(cisa_ics.parse_advisory(doc, "icsa-26-001-01").products, ["Acme Gateway", "Acme Router"])


class CollectTest(unittest.TestCase):
    def test_the_seven_day_window_keeps_the_recent_advisories_newest_first(self):
        health, items = one_round(world("icsa-26-328-03"))
        self.assertEqual((health.status, health.raw, health.truncated), ("ok", 6, None))       # 原始筆數是視窗內的通告數,不是整份歷史清單(20 列)
        self.assertEqual([i["title"] for i in items][:1], ["Vendor Product (ICSA-26-328-02)"])                  # 328-02(07:00)比 328-03(06:00)新
        codes = [i["url"].rsplit("/", 1)[1] for i in items]
        self.assertEqual(codes, ["icsa-26-328-02", "icsa-26-328-03", "icsa-26-328-01", "icsa-26-323-03", "icsa-26-323-02", "icsa-26-323-01"])

    def test_an_item_carries_the_advisory_fields_and_the_legacy_id(self):
        _, items = one_round(world("icsa-26-328-03"))
        item = next(i for i in items if i["url"].endswith("icsa-26-328-03"))
        self.assertEqual(item["id"], make_id("ics", "https://www.cisa.gov/news-events/ics-advisories/icsa-26-328-03"))
        self.assertEqual((item["title"], item["tier"], item["sourceKey"], item["tags"]), ("Danfoss AK-SM 8xxA Series (ICSA-26-328-03)", 4, "cisa_ics", ["ot"]))
        self.assertEqual((item["date"], item["dateInferred"]), ("2026-11-24T06:00:00+00:00", False))
        self.assertEqual((item["cve"], item["cvss"], item["assets"]), ("CVE-2026-129713", 9.8, "Danfoss AK-SM8xxA"))
        self.assertEqual(item["sources"], [{"name": "CISA ICS Advisory", "url": item["url"]}])
        self.assertTrue(item["summary"].startswith("CVE:CVE-2026-129713 | Successful exploitation of this vulnerability"), item["summary"][:80])
        self.assertLessEqual(len(item["summary"]), cisa_ics.SUMMARY_MAX)
        self.assertNotIn("confidence", item)                     # 信心與 Admiralty 由判定層給
        self.assertNotIn("admiralty", item)

    def test_optional_fields_are_left_out_when_the_advisory_has_none(self):
        table = world(extra={BASE + "2026/icsa-26-328-02.json": advisory("icsa-26-328-02", cves=(), scores=(), products=())})
        _, items = one_round(table)
        item = next(i for i in items if i["url"].endswith("icsa-26-328-02"))
        for key in ("cve", "cvss", "assets"):
            self.assertNotIn(key, item)

    def test_several_cves_list_them_all_in_the_summary_and_the_first_one_is_the_cve(self):
        _, items = one_round(world(extra={BASE + "2026/icsa-26-328-02.json": real("icsa-26-281-02")}))
        item = next(i for i in items if i["url"].endswith("icsa-26-328-02"))
        self.assertEqual((item["cve"], item["cvss"]), ("CVE-2026-100730", 9.8))
        self.assertTrue(item["summary"].startswith("CVE:CVE-2026-100730, CVE-2026-105281, CVE-2026-85479"), item["summary"])
        self.assertFalse(item["summary"].endswith("|"), "沒有摘要文字時不留尾巴")

    def test_long_text_is_cut_and_the_asset_list_is_capped(self):
        many = tuple(("Acme", f"Model {n}") for n in range(8))
        table = world(extra={BASE + "2026/icsa-26-328-02.json": advisory("icsa-26-328-02", summary="x" * 900, products=many)})
        _, items = one_round(table)
        item = next(i for i in items if i["url"].endswith("icsa-26-328-02"))
        self.assertEqual(len(item["summary"]), cisa_ics.SUMMARY_MAX)
        self.assertEqual(item["assets"], "; ".join(f"Acme Model {n}" for n in range(6)))

    def test_a_row_whose_time_cannot_be_read_is_not_counted_or_fetched(self):
        calls = []
        table = {BASE + "changes.csv": changes(("icsa-26-320-01", "2026-11-24T06:00:00.000000Z")) + b'"2026/icsa-26-320-02.json","sometime"\n',
                 BASE + "2026/icsa-26-320-01.json": advisory("icsa-26-320-01"), BASE + "2026/icsa-26-320-02.json": advisory("icsa-26-320-02")}
        health, items = one_round(table, calls=calls)
        self.assertEqual((health.status, len(items), health.raw), ("ok", 1, 1))
        self.assertNotIn(BASE + "2026/icsa-26-320-02.json", calls)

    def test_a_changes_file_with_rows_but_no_readable_time_at_all_fails_the_source(self):
        """有通告列卻沒有任何一列的時間讀得懂:多半是格式改版,不得以「0 筆、ok」呈現(AC-S04)。"""
        body = b'"2026/icsa-26-320-01.json","sometime"\n"2026/icsa-26-320-02.json","later"\n'
        health, items = one_round({BASE + "changes.csv": body})
        self.assertEqual((health.status, items), ("error", []))

    def test_the_timeout_of_each_fetch_shrinks_with_the_budget_that_is_left(self):
        clock = {"t": 0.0}
        timeouts = []
        table = world()

        def fetch(url, timeout=None, **kw):
            timeouts.append(timeout)
            clock["t"] += 55                                      # 清單後剩 65 秒、第 1 則後剩 10 秒
            return Resp(table[url])
        run = sc.Run(monotonic=lambda: clock["t"])
        run.collect(cisa_ics.SPEC, lambda ctx: cisa_ics.collect(ctx, fetch, NOW))
        self.assertEqual(timeouts, [30, 30, 11])

    def test_more_than_the_cap_keeps_the_newest_forty_and_says_so(self):
        rows = [(f"icsa-26-320-{n:02d}", f"2026-11-2{n % 5}T06:00:{n:02d}.000000Z") for n in range(1, 46)]
        table = {BASE + "changes.csv": changes(*rows)}
        for code, when in rows:
            table[BASE + f"2026/{code}.json"] = advisory(code, released=when)
        health, items = one_round(table)
        self.assertEqual((len(items), health.raw, health.truncated), (40, 45, 5))
        self.assertTrue(all(a["date"] >= b["date"] for a, b in zip(items, items[1:])), "留下的是最新的 40 則")
        self.assertTrue(any("上限 40" in n and "5 則" in n for n in health.notes), health.notes)

    def test_reissued_and_revoked_advisories_do_not_use_up_the_cap(self):
        """真實情形(2026-11-18):25 則只有格式修訂的舊通告排在最前面;上限若先套,會擠掉 10 則真正的新通告。"""
        rows = [(f"icsa-26-320-{n:02d}", f"2026-11-2{n % 5}T06:00:{n:02d}.000000Z") for n in range(1, 46)]
        table = {BASE + "changes.csv": changes(*rows)}
        for code, when in rows:
            table[BASE + f"2026/{code}.json"] = advisory(code, released=when)
        newest = sorted(rows, key=lambda r: r[1], reverse=True)[:6]
        for code, when in newest[:5]:
            doc = json.loads(advisory(code, released=when))
            doc["document"]["tracking"]["revision_history"] = [{"number": "1", "date": "2020-01-01T06:00:00Z", "summary": "Initial Publication"},
                                                                {"number": "2", "date": when, "summary": "Revision - Correcting encoding conversions"}]
            table[BASE + f"2026/{code}.json"] = json.dumps(doc).encode()
        table[BASE + f"2026/{newest[5][0]}.json"] = advisory(newest[5][0], released=newest[5][1], summary="This advisory is revoked.")
        health, items = one_round(table)
        self.assertEqual((len(items), health.raw, health.truncated), (39, 45, None))          # 45 − 5 − 1,不到上限,沒有截斷

    def test_the_cap_counts_listed_advisories_and_the_rest_are_reported_unread(self):
        rows = [(f"icsa-26-320-{n:02d}", f"2026-11-2{n % 5}T06:00:{n:02d}.000000Z") for n in range(1, 46)]
        table = {BASE + "changes.csv": changes(*rows)}
        for code, when in rows:
            table[BASE + f"2026/{code}.json"] = advisory(code, released=when)
        code, when = max(rows, key=lambda r: r[1])
        table[BASE + f"2026/{code}.json"] = advisory(code, released=when, summary="This advisory is revoked.")
        calls = []
        health, items = one_round(table, calls=calls)
        self.assertEqual((len(items), health.truncated), (40, 4))                              # 讀了 41 則(1 則撤銷),剩 4 則沒讀
        self.assertEqual(len(calls), 1 + 41)

    def test_the_failure_note_counts_only_the_advisories_that_were_read(self):
        rows = [(f"icsa-26-320-{n:02d}", f"2026-11-2{n % 5}T06:00:{n:02d}.000000Z") for n in range(1, 46)]
        table = {BASE + "changes.csv": changes(*rows)}
        for code, when in rows:
            table[BASE + f"2026/{code}.json"] = advisory(code, released=when)
        table[BASE + f"2026/{max(rows, key=lambda r: r[1])[0]}.json"] = b"{broken"
        health, items = one_round(table)
        self.assertEqual((len(items), health.truncated), (40, 4))
        self.assertTrue(any("1/41 則" in n for n in health.notes), health.notes)             # 分母是讀過的 41 則,不含沒讀的 4 則

    def test_a_revoked_advisory_is_not_listed_and_is_noted_by_its_number(self):
        table = world(extra={BASE + "2026/icsa-26-328-01.json": real("icsa-26-209-02")})
        health, items = one_round(table)
        self.assertEqual(len(items), 5)
        self.assertFalse(any(i["url"].endswith("icsa-26-328-01") for i in items))
        self.assertTrue(any("撤銷" in n and "icsa-26-328-01" in n for n in health.notes), health.notes)

    def test_an_old_advisory_whose_latest_revision_is_only_cosmetic_is_not_new(self):
        """擁有者 2026-11-29 裁示。真實情形:2026-11-18 有 24 則 2017～2025 年的舊通告被重新標上當天的時間,
        修訂說明是「Revision - Correcting encoding conversions」(固定資料 icsma-21-007-01 是其中一則)。"""
        table = world(extra={BASE + "2026/icsa-26-328-01.json": real("icsma-21-007-01")})
        health, items = one_round(table)
        self.assertEqual(len(items), 5)
        self.assertFalse(any(i["url"].endswith("icsa-26-328-01") for i in items))
        self.assertTrue(any("格式修訂" in n and "icsa-26-328-01" in n for n in health.notes), health.notes)

    def test_a_recent_advisory_with_a_cosmetic_revision_is_still_listed_with_its_real_date(self):
        doc = json.loads(advisory("icsa-26-328-01", released="2026-11-24T09:00:00Z"))
        doc["document"]["tracking"]["revision_history"] = [{"number": "1", "date": "2026-11-20T06:00:00Z", "summary": "Initial Publication"},
                                                            {"number": "2", "date": "2026-11-24T09:00:00Z", "summary": "Revision - Fixed typo in URL"}]
        _, items = one_round(world(extra={BASE + "2026/icsa-26-328-01.json": json.dumps(doc).encode()}))
        item = next(i for i in items if i["url"].endswith("icsa-26-328-01"))
        self.assertEqual(item["date"], "2026-11-20T06:00:00+00:00")                            # 日期是最後一次實質修訂

    def test_a_cosmetic_revision_after_a_recent_update_uses_the_update_not_the_first_release(self):
        doc = json.loads(advisory("icsa-26-328-01", released="2026-11-24T09:00:00Z"))
        doc["document"]["tracking"]["revision_history"] = [{"number": "1", "date": "2025-03-01T06:00:00Z", "summary": "Initial Publication"},
                                                            {"number": "2", "date": "2026-11-21T06:00:00Z", "summary": "Update A - Added products"},
                                                            {"number": "3", "date": "2026-11-24T09:00:00Z", "summary": "Revision - Fixed typo"}]
        _, items = one_round(world(extra={BASE + "2026/icsa-26-328-01.json": json.dumps(doc).encode()}))
        item = next(i for i in items if i["url"].endswith("icsa-26-328-01"))
        self.assertEqual(item["date"], "2026-11-21T06:00:00+00:00")

    def test_a_real_update_to_an_old_advisory_is_listed(self):
        doc = json.loads(advisory("icsa-26-328-01", released="2026-11-24T09:00:00Z"))
        doc["document"]["tracking"]["revision_history"] = [{"number": "1", "date": "2025-03-01T06:00:00Z", "summary": "Initial Publication"},
                                                            {"number": "2", "date": "2026-11-24T09:00:00Z", "summary": "Update B - Updated CVE information"}]
        _, items = one_round(world(extra={BASE + "2026/icsa-26-328-01.json": json.dumps(doc).encode()}))
        item = next(i for i in items if i["url"].endswith("icsa-26-328-01"))
        self.assertEqual(item["date"], "2026-11-24T09:00:00+00:00")

    def test_two_advisories_with_one_title_keep_different_titles(self):
        """真實情形:ICSA-26-274-04 與 -05 標題相同、同日發布、CVE 不同;去重以「同來源、同標題、7 天內」併卡,不區分會掉一則的 CVE。"""
        table = world(extra={BASE + "2026/icsa-26-328-01.json": advisory("icsa-26-328-01", title="Same Product", cves=("CVE-2026-1",)),
                             BASE + "2026/icsa-26-328-02.json": advisory("icsa-26-328-02", title="Same Product", cves=("CVE-2026-2",))})
        _, items = one_round(table)
        titles = sorted(i["title"] for i in items if i["title"].startswith("Same Product"))
        self.assertEqual(titles, ["Same Product (ICSA-26-328-01)", "Same Product (ICSA-26-328-02)"])
        from collector import dedupe
        merged = dedupe.dedupe([{**i, "corroboration": 1, "sourceTags": ["ot"]} for i in items], lambda it: it)
        self.assertEqual(len(merged), len(items), "同標題的兩則通告不得被併成一張")

    def test_one_advisory_that_cannot_be_read_is_skipped_and_the_rest_are_kept(self):
        for bad in (http_fetch.FetchError("http", "HTTP 502"), b"<html>error</html>", b"{not json", b'{"document": "x"}'):
            table = world(extra={BASE + "2026/icsa-26-328-02.json": bad})
            health, items = one_round(table)
            self.assertEqual((health.status, len(items)), ("ok", 5), bad)
            self.assertTrue(any("1/6" in n and "icsa-26-328-02" in n for n in health.notes), health.notes)

    def test_every_advisory_failing_fails_the_source(self):
        table = {BASE + "changes.csv": SLICE.encode("utf-8")}
        health, items = one_round(table)
        self.assertEqual((health.status, items), ("error", []))
        self.assertIn("6 則", health.error)

    def test_a_changes_file_that_cannot_be_fetched_or_read_fails_the_source(self):
        for body in (http_fetch.FetchError("http", "HTTP 403"), b"<html>blocked</html>", b"path,date\n"):
            health, items = one_round({BASE + "changes.csv": body})
            self.assertEqual((health.status, items), ("error", []), body)

    def test_nothing_in_the_window_is_ok_with_no_items(self):
        """7 天內沒有新通告是正常的(實際資料有過一整週只有 3 則);不算失敗。"""
        health, items = one_round(world(), now=NOW + timedelta(days=30))
        self.assertEqual((health.status, items, health.raw), ("ok", [], 0))

    def test_an_exhausted_budget_stops_fetching_and_reports_how_many_were_left(self):
        clock = {"t": 0.0}
        calls = []
        table = world()

        def fetch_and_tick(url, **kw):
            calls.append(url)
            clock["t"] += 50                                      # 每抓一次耗 50 秒:清單、第 1、2 則之後預算(120 秒)用完
            return Resp(table[url])
        run = sc.Run(monotonic=lambda: clock["t"])
        items = run.collect(cisa_ics.SPEC, lambda ctx: cisa_ics.collect(ctx, fetch_and_tick, NOW))
        health = run.health["cisa_ics"]
        self.assertEqual((health.status, len(items), len(calls)), ("ok", 2, 3))
        self.assertTrue(any("4 則" in n and "預算" in n for n in health.notes), health.notes)

    def test_a_budget_gone_before_any_advisory_is_read_fails_the_source(self):
        """清單抓完預算就用完:一則通告都沒讀到,不得以「0 筆、ok」呈現。"""
        clock = {"t": 0.0}
        table = world()

        def slow_list(url, **kw):
            clock["t"] += 500
            return Resp(table[url])
        run = sc.Run(budget_sec=10000, monotonic=lambda: clock["t"])
        items = run.collect(cisa_ics.SPEC, lambda ctx: cisa_ics.collect(ctx, slow_list, NOW))
        health = run.health["cisa_ics"]
        self.assertEqual((health.status, items), ("error", []))
        self.assertIn("預算", health.error)

    def test_only_the_csaf_repository_is_fetched_with_a_bounded_timeout(self):
        """擁有者 2026-11-29 裁示:不做 cisa.gov feed 與 Google News 的備援。"""
        calls, timeouts = [], []
        table = world()

        def fetch(url, timeout=None, **kw):
            calls.append(url)
            timeouts.append(timeout)
            return Resp(table[url])
        run = sc.Run()
        run.collect(cisa_ics.SPEC, lambda ctx: cisa_ics.collect(ctx, fetch, NOW))
        self.assertEqual(len(calls), 7)
        self.assertTrue(all(u.startswith("https://raw.githubusercontent.com/cisagov/CSAF/develop/csaf_files/OT/white/") for u in calls))
        self.assertTrue(all(isinstance(t, int) and 0 < t <= cisa_ics.PAGE_TIMEOUT_SEC for t in timeouts), timeouts)

    def test_the_release_date_of_the_advisory_wins_over_the_row_and_a_bad_one_falls_back(self):
        table = world(extra={BASE + "2026/icsa-26-328-02.json": advisory("icsa-26-328-02", released="2026-11-23T01:02:03Z"),
                             BASE + "2026/icsa-26-328-01.json": advisory("icsa-26-328-01", released="not a date")})
        _, items = one_round(table)
        by = {i["url"].rsplit("/", 1)[1]: i for i in items}
        self.assertEqual(by["icsa-26-328-02"]["date"], "2026-11-23T01:02:03+00:00")
        self.assertEqual(by["icsa-26-328-01"]["date"], "2026-11-24T06:00:00+00:00")           # 清單那一列的時間


CTX = jd.JudgmentContext(Watchlist.load(), Ledger({}))
BOOK = cf.ConfirmationBook(cf.parse_confirmations({"schemaVersion": cf.SCHEMA_VERSION, "confirmations": []}, NOW), CTX)


class JudgedTest(unittest.TestCase):
    def test_a_cisa_ics_advisory_is_p2_by_r_ot_advisory(self):                                 # AC-R20
        _, items = one_round(world("icsa-26-328-03"))
        item = next(i for i in items if i["url"].endswith("icsa-26-328-03"))
        judged = judge_chain.judge_item({**item, "sourceTags": list(item["tags"]), "corroboration": 1}, CTX, {"cisa_ics": "ok"}, BOOK)
        self.assertEqual((judged["priority"], judged["priorityRule"]), ("P2", "R-OT-ADVISORY"))
        self.assertEqual((judged["admiralty"][0], judged["confidence"]), ("A", "confirmed"))
        self.assertIn("ot", judged["tags"])

    def test_a_critical_edge_device_advisory_is_still_p2_under_the_edge_rule(self):
        """帶了 CVSS 之後,命中邊界設備關鍵字且 CVSS ≥ 9 的通告會先落到 R-CVSS-EDGE(排在 R-OT-ADVISORY 前);優先序同為 P2。
        真實樣本 73 則裡有 1 則(ICSA-26-246-02,IXON VPN Client,9.6)。舊系統不帶 CVSS,一律是 R-OT-ADVISORY。"""
        table = world(extra={BASE + "2026/icsa-26-328-02.json": advisory("icsa-26-328-02", title="Acme VPN Client", scores=(9.6,))})
        _, items = one_round(table)
        item = next(i for i in items if i["url"].endswith("icsa-26-328-02"))
        judged = judge_chain.judge_item({**item, "sourceTags": list(item["tags"]), "corroboration": 1}, CTX, {"cisa_ics": "ok"}, BOOK)
        self.assertEqual((judged["priority"], judged["priorityRule"]), ("P2", "R-CVSS-EDGE"))


if __name__ == "__main__":
    unittest.main()
