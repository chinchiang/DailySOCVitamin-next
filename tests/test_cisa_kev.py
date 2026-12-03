"""來源 cisa_kev(SPEC §4.2、§6.5 #1 #4;AC-R01、AC-R02、AC-S01、AC-S02、AC-S04)。全部用固定資料,不連外網。"""
import hashlib
import json
import re
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import cisa_kev as kev, confirmations as cf, http_fetch, judge_chain, judgment as jd  # noqa: E402
from collector import kev_flags, rules_table, source_contract as sc  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402
from collector.ids import make_id  # noqa: E402

UTC = timezone.utc
NOW = datetime(2026, 10, 31, 12, 0, tzinfo=UTC)
REAL = (ROOT / "tests" / "fixtures" / "kev_real_slice.json").read_bytes()


def day(n):
    return (NOW + timedelta(days=n)).strftime("%Y-%m-%d")


def row(cve="CVE-2026-1", added=None, ransom="Unknown", **extra):
    base = {"cveID": cve, "vendorProject": "Acme", "product": "Widget", "vulnerabilityName": f"{cve} bug",
            "dateAdded": added or day(-1), "shortDescription": "desc", "requiredAction": "patch",
            "dueDate": day(10), "knownRansomwareCampaignUse": ransom, "notes": "n", "cwes": []}
    base.update(extra)
    return base


def catalog(*rows):
    return json.dumps({"title": "t", "catalogVersion": "v", "count": len(rows), "vulnerabilities": list(rows)}).encode()


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status = body, status


def fetcher(table):
    calls = []

    def fetch(url, **kw):
        calls.append(url)
        v = table[url]
        if isinstance(v, Exception):
            raise v
        return v if hasattr(v, "body") else Resp(v)
    fetch.calls = calls
    return fetch


_CTX = jd.JudgmentContext(Watchlist.load(), Ledger({}))
_BOOK = cf.ConfirmationBook(cf.parse_confirmations({"schemaVersion": cf.SCHEMA_VERSION, "confirmations": []}, NOW), _CTX)


def judged(item):
    """收集來的項目走整串判定(判定只在判定層做,收集器不設優先序)。"""
    return judge_chain.judge_item(item, _CTX, {"cisa_kev": "ok"}, _BOOK)


def run_collect(fetch, now=NOW):
    run = sc.Run()
    items = run.collect(kev.SPEC, lambda ctx: kev.collect(ctx, fetch, now))
    return run, items


OFFICIAL, MIRROR = kev.KEV_URL, kev.KEV_MIRROR_URL
GOOD = catalog(row("CVE-2026-1", day(-1)), row("CVE-2026-2", day(-5), "Known"))
HTML = b"<!DOCTYPE html><html><body>captcha</body></html>"


class ConstantsTest(unittest.TestCase):
    def test_urls_window_and_spec(self):
        self.assertEqual(kev.KEV_URL, "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json")
        self.assertEqual(kev.KEV_MIRROR_URL,
                         "https://raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json")
        self.assertEqual(kev.KEV_WINDOW_DAYS, 60)
        self.assertEqual((kev.SPEC.key, kev.SPEC.tier, kev.SPEC.critical), ("cisa_kev", 1, True))

    def test_make_id_is_compatible_with_the_legacy_hash(self):
        self.assertEqual(make_id("kev", "CVE-2021-44228"), hashlib.sha1(b"kev||CVE-2021-44228").hexdigest()[:16])
        self.assertEqual(make_id("kev", "CVE-2021-44228"), "d07368897e28edad")      # 與舊系統 collect.make_id 的實際輸出逐字相同(已對照舊庫)
        self.assertEqual(len(make_id("a", "b", 3)), 16)
        self.assertNotEqual(make_id("a", "b"), make_id("b", "a"))


class FallbackTest(unittest.TestCase):
    def test_official_ok_mirror_untouched(self):
        fetch = fetcher({OFFICIAL: GOOD, MIRROR: GOOD})
        run, items = run_collect(fetch)
        self.assertEqual(fetch.calls, [OFFICIAL])
        h = run.health["cisa_kev"]
        self.assertEqual((h.status, h.items, h.raw, h.http, h.notes, h.truncated), ("ok", 2, 2, 200, [], None))
        self.assertEqual(len(items), 2)

    def test_every_official_failure_switches_to_mirror_with_a_note_ac_s01(self):
        failures = {
            "HTML 頁面(CAPTCHA)": (HTML, "html"),
            "HTTP 錯誤": (http_fetch.FetchError("http", "HTTP 503", status=503), "http"),
            "逾時": (http_fetch.FetchError("timeout", "t"), "timeout"),
            "超過 10 MB": (http_fetch.FetchError("too_large", "big"), "too_large"),
            "JSON 壞掉": (b"{not json", "bad_json"),
            "缺 vulnerabilities": (b'{"title": "x"}', "bad_shape"),
            "vulnerabilities 不是清單": (b'{"vulnerabilities": {"a": 1}}', "bad_shape"),
            "目錄為空": (catalog(), "bad_shape"),
            "整份是空物件": (b"{}", "bad_shape"),
            "整份是清單": (b"[]", "bad_shape"),
            "整份是字串": (b'"x"', "bad_shape"),
            "沒有任何可解析日期": (catalog(row(added="garbage"), row("CVE-2", added="n/a")), "no_parseable_dates"),
            "全是非物件": (b'{"vulnerabilities": [1, "a", null]}', "bad_shape"),
        }
        for name, (bad, label) in failures.items():
            with self.subTest(name):
                fetch = fetcher({OFFICIAL: bad, MIRROR: GOOD})
                run, items = run_collect(fetch)
                h = run.health["cisa_kev"]
                self.assertEqual((h.status, len(items)), ("ok", 2), name)
                self.assertEqual(fetch.calls, [OFFICIAL, MIRROR])
                self.assertEqual(len(h.notes), 1)
                self.assertIn("改用備援", h.notes[0])
                self.assertIn(f"原因:{sc.REASON_LABELS[label]}", h.notes[0])

    def test_error_only_when_both_fail_ac_s02(self):
        fetch = fetcher({OFFICIAL: HTML, MIRROR: http_fetch.FetchError("timeout", "t")})
        run, items = run_collect(fetch)
        h = run.health["cisa_kev"]
        self.assertEqual((h.status, items), ("error", []))
        self.assertIn("所有網址皆失敗", h.error)
        self.assertIn("HTML 頁面", h.error)
        self.assertIn("逾時", h.error)

    def test_no_parseable_dates_is_a_failure_not_a_silent_empty_ac_s04(self):
        bad = catalog(*[row(f"CVE-{i}", added="garbage") for i in range(200)])
        run, items = run_collect(fetcher({OFFICIAL: bad, MIRROR: bad}))
        self.assertEqual(run.health["cisa_kev"].status, "error")
        self.assertIn("沒有任何可解析的日期", run.health["cisa_kev"].error)

    def test_status_code_comes_from_the_response_actually_used(self):
        fetch = fetcher({OFFICIAL: Resp(HTML, 200), MIRROR: Resp(GOOD, 203)})
        run, _ = run_collect(fetch)
        self.assertEqual(run.health["cisa_kev"].http, 203)
        run, _ = run_collect(fetcher({OFFICIAL: type("R", (), {"body": GOOD})(), MIRROR: GOOD}))
        self.assertIsNone(run.health["cisa_kev"].http)

    def test_non_dict_rows_are_ignored_when_others_are_fine(self):
        body = json.dumps({"vulnerabilities": [1, None, row("CVE-2026-9")]}).encode()
        run, items = run_collect(fetcher({OFFICIAL: body}))
        self.assertEqual([i["cve"] for i in items], ["CVE-2026-9"])
        self.assertEqual(run.health["cisa_kev"].raw, 1)


class WindowTest(unittest.TestCase):
    def test_sixty_day_window_boundary(self):
        body = catalog(row("A", day(-60)), row("B", day(-61)), row("C", day(-59)), row("D", day(0)))
        # NOW 是 12:00;dateAdded 只有日期(UTC 00:00),所以 -60 天當日的 00:00 早於 cutoff(-60 天 12:00)
        run, items = run_collect(fetcher({OFFICIAL: body}))
        self.assertEqual(sorted(i["cve"] for i in items), ["C", "D"])
        self.assertEqual(run.health["cisa_kev"].raw, 4)                    # raw 是目錄總筆數
        self.assertEqual(run.health["cisa_kev"].items, 2)

    def test_boundary_with_midnight_now(self):
        midnight = datetime(2026, 10, 31, 0, 0, tzinfo=UTC)
        body = catalog(row("A", day(-60)), row("B", day(-61)))
        _, items = run_collect(fetcher({OFFICIAL: body}), now=midnight)
        self.assertEqual([i["cve"] for i in items], ["A"])                  # 恰好 60 天算在內

    def test_future_and_undated_rows_are_not_trusted(self):
        none_row = dict(row("NONE"), dateAdded=None)
        body = catalog(row("FUT", day(30)), row("BAD", "garbage"), none_row, row("OK", day(-2)))
        run, items = run_collect(fetcher({OFFICIAL: body}))
        self.assertEqual([i["cve"] for i in items], ["OK"])
        self.assertEqual(run.health["cisa_kev"].raw, 4)

    def test_old_entries_do_not_count_as_stale_failure(self):
        body = catalog(row("OLD", day(-400)))
        run, items = run_collect(fetcher({OFFICIAL: body}))
        self.assertEqual((run.health["cisa_kev"].status, items, run.health["cisa_kev"].raw), ("ok", [], 1))


class RansomFlagTest(unittest.TestCase):
    def item(self, ransom, **extra):
        body = catalog(row("CVE-2026-5", day(-1), ransom, **extra))
        return judged(run_collect(fetcher({OFFICIAL: body}))[1][0])

    def test_known_goes_to_p0_ransom_rule_ac_r01(self):
        it = self.item("Known")
        self.assertEqual((it["kevRansom"], it["priority"], it["priorityRule"]), (True, "P0", "R-KEV-RANSOM"))

    def test_unknown_is_not_treated_as_not_used_ac_r02(self):
        it = self.item("Unknown")
        self.assertEqual((it["kevRansom"], it["priority"], it["priorityRule"]), (False, "P1", "R-KEV"))

    def test_other_values_never_count_as_known(self):
        for value in ("", None, "known", "KNOWN", "Yes", "Likely", 1, True, ["Known"], {"a": 1}):
            with self.subTest(value=value):
                self.assertEqual(self.item(value)["priorityRule"], "R-KEV")
        body = catalog({k: v for k, v in row("CVE-2026-6", day(-1)).items() if k != "knownRansomwareCampaignUse"})
        self.assertEqual(judged(run_collect(fetcher({OFFICIAL: body}))[1][0])["priorityRule"], "R-KEV")

    def test_surrounding_whitespace_is_tolerated(self):
        self.assertEqual(self.item(" Known\n")["priorityRule"], "R-KEV-RANSOM")


class ItemShapeTest(unittest.TestCase):
    def one(self, **kw):
        return run_collect(fetcher({OFFICIAL: catalog(row("CVE-2026-7", day(-3), **kw))}))[1][0]

    def test_fields(self):
        it = self.one(vendorProject="Ivanti", product="Connect Secure", vulnerabilityName="RCE", dueDate="2026-11-13",
                      requiredAction="Apply", shortDescription="text")
        self.assertEqual(it, {
            "id": make_id("kev", "CVE-2026-7"), "date": "2026-10-28T00:00:00+00:00", "dateInferred": False,
            "title": "CVE-2026-7 — RCE", "summary": "text", "url": "https://www.cve.org/CVERecord?id=CVE-2026-7",
            "tier": 1, "sourceKey": "cisa_kev",
            "sources": [{"name": "CISA KEV", "url": "https://www.cisa.gov/known-exploited-vulnerabilities-catalog"}],
            "tags": ["kev", "vuln"], "assets": "Ivanti Connect Secure", "cve": "CVE-2026-7",
            "kevDueDate": "2026-11-13", "kevRequiredAction": "Apply", "kevRansom": False})

    def test_unimplemented_fields_are_absent_not_faked(self):
        it = self.one()
        for name in kev.PENDING_FIELDS:
            self.assertNotIn(name, it, name)
        self.assertEqual(len(set(kev.PENDING_FIELDS)), len(kev.PENDING_FIELDS))
        spec_text = (ROOT / "SPEC.md").read_text(encoding="utf-8")
        section = spec_text[spec_text.index("### 5.2 項目"):spec_text.index("### 5.3")]
        for name in kev.PENDING_FIELDS:                          # 清單裡的名稱確實是規格 §5.2 的欄位
            self.assertIn(f"`{name}`", section, name)

    def test_pending_fields_are_exactly_the_spec_fields_not_yet_implemented(self):
        spec_text = (ROOT / "SPEC.md").read_text(encoding="utf-8")
        section = spec_text[spec_text.index("### 5.2 項目"):spec_text.index("### 5.3")]
        spec_fields = set()
        for line in section.splitlines():
            if line.startswith("| ") and not line.startswith("| 欄位") and not line.startswith("|---"):
                first_column = line.split("|")[1]
                spec_fields |= set(re.findall(r"`([A-Za-z]+)`", first_column))
        implemented = set(self.one())
        not_applicable = {"iocStats", "victimName", "victimCountry", "group", "claimGroup"}     # 別的來源才有
        not_applicable.add("kevRansomFlip")                          # 只有翻轉補進的項目才有(RansomFlipTest;M2 第 11 張)
        self.assertIn("`sourceTags`", section)                       # 這個欄位寫在 tags 那一列的說明欄,不在欄位欄
        spec_fields.add("sourceTags")
        self.assertTrue({"mergedIds", "epssMeta", "isNew", "assessment"} <= spec_fields)       # 解析確實讀到規格表
        self.assertEqual(spec_fields - implemented - not_applicable, set(kev.PENDING_FIELDS))
        self.assertTrue(implemented <= spec_fields)

    def test_lengths_are_capped(self):
        it = self.one(shortDescription="x" * 1000, requiredAction="y" * 1000)
        self.assertEqual((len(it["summary"]), len(it["kevRequiredAction"])), (400, 300))

    def test_third_party_fields_of_any_type_do_not_crash_or_print_none(self):
        weird = {"vulnerabilityName": None, "shortDescription": 12345, "requiredAction": ["a"], "dueDate": 20261113,
                 "vendorProject": None, "product": {"k": "v"}}
        it = self.one(**weird)
        self.assertNotIn("None", it["title"])
        self.assertEqual(it["title"], "CVE-2026-7 — ")
        self.assertEqual(it["summary"], "12345")
        self.assertEqual(it["kevDueDate"], "20261113")
        self.assertNotIn("None", it["assets"])
        self.assertIsInstance(it["kevRequiredAction"], str)

    def test_assets_have_no_stray_spaces_and_empty_cve_is_none(self):
        self.assertEqual(self.one(product="")["assets"], "Acme")
        self.assertEqual(self.one(vendorProject="")["assets"], "Widget")
        self.assertEqual(self.one(vendorProject=None, product=None)["assets"], "")
        body = catalog(dict(row("X", day(-1)), cveID=""))
        it = run_collect(fetcher({OFFICIAL: body}))[1][0]
        self.assertIsNone(it["cve"])
        body = catalog({k: v for k, v in row("X", day(-1)).items() if k != "cveID"})
        self.assertIsNone(run_collect(fetcher({OFFICIAL: body}))[1][0]["cve"])

    def test_missing_due_date_is_none(self):
        body = catalog({k: v for k, v in row("CVE-2026-8", day(-1)).items() if k != "dueDate"})
        self.assertIsNone(run_collect(fetcher({OFFICIAL: body}))[1][0]["kevDueDate"])

    def test_whitespace_in_cve_id_is_stripped_but_id_hash_uses_raw_value(self):
        it = run_collect(fetcher({OFFICIAL: catalog(row(" CVE-2026-3 ", day(-1)))}))[1][0]
        self.assertEqual((it["cve"], it["url"]), ("CVE-2026-3", "https://www.cve.org/CVERecord?id=CVE-2026-3"))
        self.assertEqual(it["id"], make_id("kev", " CVE-2026-3 "))     # 與舊系統一致:id 取原始欄位值

    def test_every_item_priority_rule_belongs_to_the_table(self):
        ids = {r["id"] for r in rules_table.PRIORITY_RULES}
        body = catalog(*[row(f"CVE-{i}", day(-1), "Known" if i % 2 else "Unknown") for i in range(10)])
        for it in run_collect(fetcher({OFFICIAL: body}))[1]:
            self.assertIn(judged(it)["priorityRule"], ids)


class RealShapeTest(unittest.TestCase):
    """真實目錄的一小段(欄位、日期、Known/Unknown 都是官方實際長相)。"""

    def test_recent_window_has_only_unknown_entries(self):
        run, items = run_collect(fetcher({OFFICIAL: REAL}), now=NOW)
        self.assertEqual(sorted(i["cve"] for i in items),
                         ["CVE-2026-111357", "CVE-2026-118527", "CVE-2026-76418", "CVE-2026-97229"])
        self.assertEqual({judged(i)["priorityRule"] for i in items}, {"R-KEV"})
        self.assertEqual((run.health["cisa_kev"].raw, run.health["cisa_kev"].status), (7, "ok"))

    def test_earlier_window_picks_up_known_entries_and_ignores_the_future(self):
        now = datetime(2026, 9, 30, 12, 0, tzinfo=UTC)
        run, items = run_collect(fetcher({OFFICIAL: REAL}), now=now)
        items = [judged(i) for i in items]
        self.assertEqual(sorted((i["cve"], i["priorityRule"]) for i in items),
                         [("CVE-2026-59310", "R-KEV-RANSOM"), ("CVE-2026-63077", "R-KEV-RANSOM")])
        self.assertTrue(all(i["priority"] == "P0" for i in items))


if __name__ == "__main__":
    unittest.main()


# ── 勒索旗標翻轉(§6.5.1;AC-V01、V05、V06;M2 第 11 張決議 F1、F3、F5)────────────────────────
FILLER = [row(f"CVE-2020-{i:04d}", day(-300)) for i in range(30)]       # 讓目錄夠大,不碰到「缺欄位過半」
FILLER_FLAGS = {r["cveID"]: "Unknown" for r in FILLER}


def snapshot(flags, flips=None):
    return kev_flags.Snapshot("2026-10-30T12:00:00+00:00", {**FILLER_FLAGS, **flags}, dict(flips or {}))


def collect_with(rows, previous=None, *, problem=None, archived=None, fetch=None):
    flags = kev.KevFlagRound(previous, problem, archived or {})
    run = sc.Run()
    fetch = fetch or fetcher({OFFICIAL: catalog(*FILLER, *rows)})
    items = run.collect(kev.SPEC, lambda ctx: kev.collect(ctx, fetch, NOW, flags=flags))
    return items, run.health["cisa_kev"], flags


class RansomFlipTest(unittest.TestCase):
    OLD = "CVE-2025-0100"

    def by_cve(self, items):
        return {i["cve"]: i for i in items}

    def test_an_old_entry_flipped_to_known_is_rebuilt_from_the_catalog_with_its_own_id(self):   # AC-V01、決議 F1
        items, health, flags = collect_with([row(self.OLD, day(-200), "Known")], snapshot({self.OLD: "Unknown"}))
        it = self.by_cve(items)[self.OLD]
        self.assertEqual(it["id"], make_id("kev", self.OLD))
        self.assertEqual((it["date"], it["kevRansom"]), (NOW.isoformat(), True))
        self.assertEqual(it["kevRansomFlip"], {"detectedAt": NOW.isoformat(), "dateAdded": day(-200)})
        self.assertEqual(it["summary"], f"【KEV 勒索旗標翻轉】CISA 已將此漏洞改標為「已知遭勒索活動利用」"
                                        f"(偵測於 2026-10-31;原收錄 {day(-200)})。desc")
        self.assertEqual((judged(it)["priority"], judged(it)["priorityRule"]), ("P0", "R-KEV-RANSOM"))
        self.assertEqual(flags.snapshot.flips, {self.OLD: NOW.isoformat()})
        self.assertEqual(health.items, len(items), "補進的項目計入健康列")

    def test_an_archived_original_is_the_base_and_only_kev_fields_come_from_the_catalog(self):   # 決議 F1
        rec = {**kev.build_item(row(self.OLD, day(-100)), NOW - timedelta(days=100)), "title": "封存的標題", "corroboration": 2,
               "sourceTags": ["kev", "vuln"], "tags": ["kev", "vuln", "taiwan"], "priority": "P1", "kevDueDate": "2026-01-01",
               "firstSeen": "2026-07-23T12:00:00+08:00", "lastSeen": "2026-08-01T12:00:00+08:00"}
        items, _, _ = collect_with([row(self.OLD, day(-100), "Known", dueDate="2026-12-31")], snapshot({self.OLD: "Unknown"}),
                                   archived={rec["id"]: rec})
        it = self.by_cve(items)[self.OLD]
        self.assertEqual((it["title"], it["corroboration"], it["kevDueDate"]), ("封存的標題", 2, "2026-12-31"))
        self.assertEqual((it["date"], it["kevRansom"]), (NOW.isoformat(), True))
        self.assertNotIn("firstSeen", it)
        self.assertNotIn("lastSeen", it)
        self.assertNotIn("taiwan", it["tags"], "衍生標籤先剝除,判定時再重算")
        self.assertTrue(it["summary"].startswith("【KEV 勒索旗標翻轉】"))

    def test_a_flip_inside_the_window_only_gets_the_flip_record(self):
        items, _, _ = collect_with([row("CVE-2026-0200", day(-5), "Known")], snapshot({"CVE-2026-0200": "Unknown"}))
        [it] = [i for i in items if i["cve"] == "CVE-2026-0200"]
        self.assertNotEqual(it["date"], NOW.isoformat(), "窗內條目的日期仍是收錄日")
        self.assertEqual(it["kevRansomFlip"], {"detectedAt": NOW.isoformat(), "dateAdded": day(-5)})
        self.assertFalse(it["summary"].startswith("【"), "窗內條目照原樣,只多翻轉紀錄")
        self.assertEqual(len(items), 1)

    def test_a_flip_detected_earlier_keeps_being_added_with_its_detection_time(self):
        at = (NOW - timedelta(days=10)).isoformat()
        items, _, _ = collect_with([row(self.OLD, day(-200), "Known")], snapshot({self.OLD: "Known"}, {self.OLD: at}))
        it = self.by_cve(items)[self.OLD]
        self.assertEqual((it["date"], it["kevRansomFlip"]["detectedAt"]), (at, at))

    def test_a_structural_anomaly_keeps_last_round_s_known_flags_for_window_entries(self):   # AC-V06
        prev = snapshot({"CVE-2026-0300": "Known", "CVE-2026-0301": "Unknown"})
        rows = [row("CVE-2026-0300", day(-3), "Unknown"), row("CVE-2026-0301", day(-3), "Unknown")]   # 本輪 Known 為 0
        items, health, flags = collect_with(rows, prev)
        got = {c: self.by_cve(items)[c]["kevRansom"] for c in ("CVE-2026-0300", "CVE-2026-0301")}
        self.assertEqual(got, {"CVE-2026-0300": True, "CVE-2026-0301": False})
        self.assertEqual(flags.snapshot.flags, prev.flags)
        self.assertIn("KEV 勒索旗標結構異常", health.to_dict()["degraded"])

    def test_too_many_flips_add_nothing_and_are_noted(self):                                 # AC-V03
        olds = [row(f"CVE-2024-{i:04d}", day(-200), "Known") for i in range(21)]
        items, health, flags = collect_with(olds, snapshot({r["cveID"]: "Unknown" for r in olds}))
        self.assertEqual(items, [])
        self.assertIn("單輪翻轉 21 筆", health.to_dict()["degraded"])
        self.assertEqual(flags.snapshot.flips, {})

    def test_too_many_flips_do_not_raise_window_entries_either(self):                        # AC-V03「不補進 P0」
        news = [row(f"CVE-2026-{i:04d}", day(-3), "Known") for i in range(21)]
        items, _, _ = collect_with(news, snapshot({r["cveID"]: "Unknown" for r in news}))
        self.assertEqual({i["kevRansom"] for i in items}, {False})

    def test_a_damaged_snapshot_is_noted_and_only_a_new_basis_is_built(self):              # 決議 F3
        items, health, flags = collect_with([row(self.OLD, day(-200), "Known")], None, problem="KEV 勒索旗標快照無法解析")
        self.assertEqual(items, [])
        self.assertIn("KEV 勒索旗標快照無法解析", health.to_dict()["degraded"])
        self.assertEqual(flags.snapshot.flags[self.OLD], "Known")

    def test_a_failed_catalog_leaves_no_new_snapshot(self):                                  # AC-V02
        fail = fetcher({OFFICIAL: http_fetch.FetchError("network", "x"), MIRROR: http_fetch.FetchError("network", "y")})
        _, health, flags = collect_with([], snapshot({}), fetch=fail)
        self.assertEqual((health.status, flags.snapshot), ("error", None))

    def test_a_failed_round_carries_known_flips_from_the_previous_round_or_the_archive(self):   # §6.5.1「自偵測起補回」
        at, old = (NOW - timedelta(days=10)).isoformat(), (NOW - timedelta(days=70)).isoformat()
        prev = snapshot({self.OLD: "Known", "CVE-2025-0101": "Known", "CVE-2025-0102": "Known", "CVE-2025-0103": "Known"},
                        {self.OLD: at, "CVE-2025-0101": at, "CVE-2025-0102": old, "CVE-2025-0103": at})
        last = {make_id("kev", self.OLD): {"id": make_id("kev", self.OLD), "cve": self.OLD, "tags": ["kev", "vuln", "taiwan"],
                                            "sourceTags": ["kev", "vuln"], "priority": "P0"}}
        archived = {make_id("kev", c): {"id": make_id("kev", c), "cve": c, "tags": ["kev"], "firstSeen": "x", "lastSeen": "y"}
                    for c in ("CVE-2025-0101", "CVE-2025-0102")}                # 0102 有原項目但翻轉紀錄已過期
        got = kev.KevFlagRound(prev, None, archived).carried(last, NOW)
        self.assertEqual([i["cve"] for i in got], [self.OLD, "CVE-2025-0101"], "過期的與找不到原項目的不帶")
        self.assertNotIn("taiwan", got[0]["tags"])
        self.assertNotIn("firstSeen", got[1])
        self.assertEqual(kev.KevFlagRound(None, None, archived).carried(last, NOW), [])

    def test_without_a_flag_round_nothing_changes(self):
        run, items = run_collect(fetcher({OFFICIAL: GOOD}))
        self.assertTrue(all("kevRansomFlip" not in i for i in items))
