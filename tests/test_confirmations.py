"""確認清單(SPEC §5.6、§10.4;INV-03、INV-07、INV-08、INV-50、INV-52;AC-G01)。"""
import ast
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import confirmations as cf, judgment, public_gate, write_gate  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

UTC = timezone.utc
TPE = timezone(timedelta(hours=8))
NOW = datetime(2026, 11, 2, 12, 0, tzinfo=UTC)
CTX = judgment.JudgmentContext(Watchlist.load(), Ledger({}))
AT = "2026-08-11T09:00:00+08:00"
AT_DT = datetime(2026, 8, 11, 9, 0, tzinfo=TPE)
URL = "https://example.com/statement"
NOTE = "PRIVATE-NOTE-SENTINEL-4711"
REASON = "PRIVATE-RETRACTION-REASON-9021"


def row(**kw):
    base = {"match": {"company": "英業達", "group": "qilin"}, "status": "confirmed", "evidence_type": "VICTIM_STATEMENT",
            "evidence_urls": [URL], "confirmed_at": AT, "confirmed_by": "CSIRT-A1", "note": NOTE}
    base.update(kw)
    return {k: v for k, v in base.items() if v is not cf}          # 傳 cf 代表「拿掉這個欄位」


def doc(*rows):
    return {"schemaVersion": 1, "confirmations": list(rows)}


def parse(*rows, now=NOW):
    return cf.parse_confirmations(doc(*rows), now)


def item(title="Qilin claims attack on Inventec", day_offset=0, **extra):
    base = {"id": "item-1", "title": title, "summary": title, "assets": "", "tags": [], "sourceKey": "news_reuters",
            "date": (AT_DT + timedelta(days=day_offset)).astimezone(UTC).isoformat()}
    base.update(extra)
    return judgment.judge_tags(base, CTX)


def leak(victim="Inventec", group="qilin", day_offset=0, **extra):
    base = {"id": "leak-1", "title": f"{victim} — claimed by {group}", "summary": "", "assets": "",
            "tags": ["darkweb", "ransom", "leak"], "sourceKey": "ransomware_live", "victimName": victim, "group": group,
            "date": (AT_DT + timedelta(days=day_offset)).astimezone(UTC).isoformat()}
    base.update(extra)
    return judgment.judge_tags(base, CTX)


def book(*rows, aliases=None):
    return cf.ConfirmationBook(parse(*rows), CTX, aliases)


class CommittedFileTest(unittest.TestCase):
    def test_the_repo_ships_a_valid_list(self):
        """只驗結構與讀得進來。**不斷言清單是空的**:分析師經 PR 填入確認之後,資料 PR 的驗證會跑這個測試,
        斷言空清單會讓之後每一輪收集都合併不了(M3 第 10 張)。"""
        self.assertEqual(cf.CONFIRMATIONS_PATH, ROOT / "confirmations" / "confirmed_incidents.json")
        data = json.loads(cf.CONFIRMATIONS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(data["schemaVersion"], 1)
        self.assertIsInstance(data["confirmations"], list)
        cf.load_confirmations(now=NOW)                    # 讀得進來、不拋

    def test_the_documented_template_is_a_valid_row_once_filled_in(self):
        template = json.loads(cf.CONFIRMATIONS_PATH.read_text(encoding="utf-8"))["_TEMPLATE"]
        template = dict(template, match={"company": "英業達"}, evidence_type="REGULATOR", evidence_urls=[URL])
        s = parse(template)
        self.assertEqual(len(s.confirmed), 1)
        self.assertEqual(s.warnings, [])
        retraction = json.loads(cf.CONFIRMATIONS_PATH.read_text(encoding="utf-8"))["_RETRACTION_TEMPLATE"]
        self.assertEqual(retraction["status"], "retracted")
        self.assertIn("retracted_reason", retraction)
        self.assertIn("retracted_at", retraction)


class FailClosedTest(unittest.TestCase):
    """INV-50。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "confirmed_incidents.json"

    def aborts(self, text=None, fragment=None):
        if text is not None:
            self.path.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")
        with self.assertRaises(cf.ConfirmationError) as cm:
            cf.load_confirmations(self.path, NOW)
        if fragment:
            self.assertIn(fragment, str(cm.exception))
        return cm.exception

    def test_missing_file(self):  # AC-G01
        err = self.aborts(fragment="確認清單不存在")
        self.assertIn("confirmed_incidents.json", str(err))
        self.assertNotIn(self.tmp.name, str(err))
        self.assertNotIn("/", str(err))

    def test_not_json(self):  # AC-G01
        for bad in ("", "  ", "{", '{"confirmations": [', "garbage", "{'a': 1}", "\x00", "<html></html>"):
            with self.subTest(bad=bad[:10]):
                self.aborts(bad, "不是合法 JSON")

    def test_deep_nesting(self):
        self.aborts("[" * 200000, "不是合法 JSON")

    def test_wrong_top_level(self):
        for bad in ([], None, 5, "x", True, {}, {"confirmations": None}, {"confirmations": {}}, {"confirmations": "x"},
                    {"Confirmations": []}):
            with self.subTest(bad=bad):
                self.aborts(bad)

    def test_schema_version(self):
        for v in (2, 0, "1", True, None, [1]):
            with self.subTest(v=v):
                self.aborts({"schemaVersion": v, "confirmations": []}, "schemaVersion")
        self.path.write_text(json.dumps({"confirmations": []}), encoding="utf-8")
        self.assertEqual(cf.load_confirmations(self.path, NOW).confirmed, [])

    def test_unreadable(self):
        self.path.mkdir()
        self.aborts(fragment="讀不到")
        self.path.rmdir()
        self.path.write_bytes(b"\xff\xfe bad \xc3\x28")
        self.aborts(fragment="讀不到")

    def test_bom_is_accepted(self):
        self.path.write_bytes(b"\xef\xbb\xbf" + json.dumps(doc()).encode())
        self.assertEqual(cf.load_confirmations(self.path, NOW).confirmed, [])

    def test_error_messages_do_not_leak_content_or_directory(self):
        err = self.aborts('{"confirmations": [{"note": "%s"' % NOTE)
        self.assertNotIn(NOTE, str(err))
        self.assertNotIn(self.tmp.name, str(err))
        self.assertIn("confirmed_incidents.json", str(err))

    def test_a_bad_row_never_aborts_the_round(self):
        s = parse(5, None, "x", [], row(evidence_type=cf), row())
        self.assertEqual(len(s.confirmed), 1)
        self.assertEqual(len(s.warnings), 5)


class RowValidationTest(unittest.TestCase):
    """INV-07:缺證據的列拒絕套用並警示。"""

    def rejected(self, **kw):
        s = parse(row(**kw))
        self.assertEqual(s.confirmed, [], kw)
        self.assertEqual(len([w for w in s.warnings if "無法辨識的鍵" not in w]), 1, kw)   # 未知鍵另有警示
        self.assertNotIn(NOTE, " ".join(s.warnings))
        return s

    def test_evidence_type_is_required_and_must_be_known(self):
        for bad in (cf, "", "  ", "RUMOR", "VICTIM", 5, None, ["REGULATOR"]):
            with self.subTest(bad=bad):
                self.rejected(evidence_type=bad)

    def test_evidence_type_is_case_insensitive_and_all_four_types_work(self):
        for t in ("VICTIM_STATEMENT", "REGULATOR", "LAW_ENFORCEMENT", "INDEPENDENT_REPORTING", "victim_statement", " regulator "):
            s = parse(row(evidence_type=t))
            self.assertEqual(len(s.confirmed), 1, t)
            self.assertEqual(s.confirmed[0].evidence_type, t.strip().upper())
        self.assertEqual(cf.VALID_EVIDENCE_TYPES, {"VICTIM_STATEMENT", "REGULATOR", "LAW_ENFORCEMENT", "INDEPENDENT_REPORTING"})

    def test_evidence_urls_are_required_http_urls(self):
        for bad in (cf, [], None, "https://example.com/a", ["ftp://example.com"], ["example.com"], [""], ["javascript:alert(1)"],
                    [5], [None], {"a": "https://x.example"}, ["https://"], ["http:// space"]):
            with self.subTest(bad=bad):
                self.rejected(evidence_urls=bad)

    def test_valid_urls_are_kept_and_junk_entries_dropped(self):
        s = parse(row(evidence_urls=[" https://a.example/x ", "bogus", 5, "http://b.example/y"]))
        self.assertEqual(s.confirmed[0].evidence_urls, ("https://a.example/x", "http://b.example/y"))

    def test_match_must_identify_the_victim(self):
        for bad in (cf, None, "x", [], {}, {"group": "qilin"}, {"group": "qilin", "foo": "bar"}, {"company": ""}, {"company": "  "},
                    {"company": None}, {"id": ""}):
            with self.subTest(bad=bad):
                self.rejected(match=None if bad is cf else bad)
        for ok in ({"id": "abc"}, {"cve": "CVE-2026-1"}, {"company": "英業達"}, {"company": "Inventec", "group": "x"}):
            self.assertEqual(len(parse(row(match=ok)).confirmed), 1, ok)

    def test_company_without_a_valid_confirmed_at_is_rejected_even_with_a_group(self):
        for bad in (cf, None, "", "garbage", 5, "2026-13-45", "yesterday", ["2026-08-11"], True):
            with self.subTest(bad=bad):
                self.rejected(confirmed_at=None if bad is cf else bad)
        self.rejected(match={"company": "英業達"}, confirmed_at="garbage")

    def test_id_or_cve_matches_do_not_need_confirmed_at(self):
        for match in ({"id": "abc"}, {"cve": "CVE-2026-1"}):
            s = parse(row(match=match, confirmed_at=None))
            self.assertEqual(len(s.confirmed), 1)
            self.assertIsNone(s.confirmed[0].confirmed_at)
        s = parse(row(match={"id": "abc", "company": "英業達"}, confirmed_at="garbage"))     # 同時有 id:不要求時間
        self.assertEqual(len(s.confirmed), 1)

    def test_a_confirmed_at_in_the_future_is_invalid(self):
        self.rejected(confirmed_at=(NOW + timedelta(days=30)).isoformat())
        self.assertEqual(len(parse(row(confirmed_at=(NOW + timedelta(minutes=30)).isoformat())).confirmed), 1)

    def test_naive_confirmed_at_is_taipei_time(self):
        s = parse(row(confirmed_at="2026-08-11T09:00:00"))
        self.assertEqual(s.confirmed[0].at, AT_DT)
        s = parse(row(confirmed_at="2026-08-11T01:00:00Z"))
        self.assertEqual(s.confirmed[0].at, AT_DT)

    def test_status_handling(self):
        self.assertEqual(len(parse(row(status="Confirmed")).confirmed), 1)
        self.assertEqual(len(parse(row(status=cf)).confirmed), 1)                # 缺 status 視為 confirmed
        quiet = parse(row(status="pending"), row(status=" PENDING "))
        self.assertEqual((quiet.confirmed, quiet.retractions, quiet.warnings), ([], [], []))
        for bad in ("maybe", "", "approved", 5, None, ["confirmed"], True):
            s = parse(row(status=bad))
            self.assertEqual((s.confirmed, s.retractions), ([], []), bad)
            self.assertEqual(len(s.warnings), 1, bad)

    def test_confirmed_by_must_be_a_unit_code_not_contact_info(self):
        for good in ("CSIRT-A1", "SOC-L2", "資安處", "A1"):
            s = parse(row(confirmed_by=good))
            self.assertEqual((s.confirmed[0].confirmed_by, s.warnings), (good, []), good)
        for bad in ("wang@example.com", "0912-345-678", "+886 2 2345 6789", "https://x.example/me", "a" * 65, 5, ["x"], {"a": 1}):
            s = parse(row(confirmed_by=bad))
            self.assertEqual(len(s.confirmed), 1, bad)                            # 確認仍成立
            self.assertIsNone(s.confirmed[0].confirmed_by, bad)
            self.assertEqual(len(s.warnings), 1, bad)
        for empty in (None, "", cf):
            self.assertEqual(parse(row(confirmed_by=empty)).warnings, [])
        for blank in ("   ", "\t", "　"):
            s = parse(row(confirmed_by=blank))
            self.assertIsNone(s.confirmed[0].confirmed_by, repr(blank))                   # 只有空白不算單位代號
            self.assertEqual(len(s.warnings), 1, repr(blank))

    def test_match_values_are_normalised_to_strings(self):
        s = parse(row(match={"id": 12345, "company": " 英業達 ", "cve": True, "junk": [1], "flag": None}))
        self.assertEqual(s.confirmed[0].match_dict, {"id": "12345", "company": "英業達"})


class UnknownMatchKeyTest(unittest.TestCase):
    """`match` 只有 id、company、group、cve 參與比對;其他鍵載入時警示(列鍵名、不列值),套用結果不變。"""

    def unknown(self, warnings):
        return [w for w in warnings if "無法辨識的鍵" in w]

    def test_unknown_keys_are_named_in_one_warning_with_the_row_number(self):
        s = parse(row(), row(match={"company": "英業達", "Company": "Inventec", "period": "PRIVATE-PERIOD-77"}))
        [w] = self.unknown(s.warnings)
        self.assertIn("確認 #1", w)
        self.assertIn("Company", w)
        self.assertIn("period", w)
        self.assertNotIn("PRIVATE-PERIOD-77", w)
        self.assertNotIn("Inventec", w)

    def test_only_known_keys_give_no_warning(self):
        s = parse(row(match={"id": "x1", "company": "英業達", "group": "qilin", "cve": "CVE-2026-0001"}))
        self.assertEqual(self.unknown(s.warnings), [])

    def test_the_row_is_still_applied_when_it_can_identify_the_victim(self):
        s = parse(row(match={"company": "英業達", "備註": NOTE}))
        self.assertEqual(len(s.confirmed), 1)
        self.assertEqual(len(self.unknown(s.warnings)), 1)
        self.assertNotIn(NOTE, " ".join(s.warnings))

    def test_retraction_rows_are_warned_too(self):
        s = parse(row(status="retracted", retracted_reason=REASON, retracted_at=AT, match={"company": "英業達", "when": "x"}))
        self.assertEqual(len(s.retractions), 1)
        self.assertEqual(len(self.unknown(s.warnings)), 1)

    def test_long_or_unprintable_key_names_are_only_counted(self):
        long_key = "k" * 33
        s = parse(row(match={"company": "英業達", long_key: "v", "bad\nkey": "v"}))
        [w] = self.unknown(s.warnings)
        self.assertNotIn(long_key, w)
        self.assertNotIn("bad\nkey", w)
        self.assertIn("無法辨識的鍵:2 個過長或含控制字元的鍵。", w)


class RetractionTest(unittest.TestCase):
    def retraction(self, **kw):
        base = {"status": "retracted", "retracted_reason": REASON, "retracted_at": "2026-08-20T10:00:00+08:00"}
        base.update(kw)
        return row(**base)

    def test_retractions_are_kept_but_never_confirm(self):
        s = parse(self.retraction())
        self.assertEqual((len(s.confirmed), len(s.retractions), s.warnings), (0, 1, []))
        b = cf.ConfirmationBook(s, CTX)
        out = b.apply(item())
        self.assertFalse(out["independentConfirmation"])
        self.assertEqual(out["confirmationSources"], [])
        self.assertEqual(out["confirmationRetractions"],
                         [{"status": "retracted", "retractedAt": "2026-08-20T10:00:00+08:00", "auditIncomplete": False}])

    def test_missing_audit_fields_mark_audit_incomplete_and_warn(self):
        for kw in ({"retracted_reason": cf}, {"retracted_reason": ""}, {"retracted_reason": "  "}, {"retracted_reason": 5},
                   {"retracted_at": cf}, {"retracted_at": "garbage"}, {"retracted_at": ""}):
            with self.subTest(kw=kw):
                s = parse(self.retraction(**kw))
                self.assertEqual(len(s.retractions), 1)
                self.assertTrue(s.retractions[0].audit_incomplete)
                self.assertEqual(len(s.warnings), 1)
                out = cf.ConfirmationBook(s, CTX).apply(item())
                self.assertTrue(out["confirmationRetractions"][0]["auditIncomplete"])
                self.assertFalse(out["independentConfirmation"])

    def test_invalid_retracted_at_is_not_published(self):
        s = parse(self.retraction(retracted_at="garbage"))
        self.assertIsNone(s.retractions[0].retracted_at)
        out = cf.ConfirmationBook(s, CTX).apply(item())
        self.assertIsNone(out["confirmationRetractions"][0]["retractedAt"])

    def test_a_retraction_that_cannot_locate_its_target_is_dropped_with_a_warning(self):
        for match in ({"group": "qilin"}, {}, None):
            s = parse(self.retraction(match=match))
            self.assertEqual((s.retractions, len(s.warnings)), ([], 1), match)
        s = parse(self.retraction(match={"company": "英業達"}, confirmed_at=None))               # company 沒有期間
        self.assertEqual((s.retractions, len(s.warnings)), ([], 1))
        self.assertEqual(len(parse(self.retraction(match={"id": "abc"}, confirmed_at=None)).retractions), 1)

    def test_retraction_and_original_confirmation_can_coexist_for_one_item(self):
        b = book(row(), self.retraction(match={"company": "Inventec", "group": "qilin"}))
        out = b.apply(item())
        self.assertTrue(out["independentConfirmation"])
        self.assertEqual(len(out["confirmationRetractions"]), 1)

    def test_retraction_reason_never_reaches_the_item(self):
        out = cf.ConfirmationBook(parse(self.retraction()), CTX).apply(item())
        self.assertNotIn(REASON, json.dumps(out, ensure_ascii=False))
        self.assertNotIn(NOTE, json.dumps(out, ensure_ascii=False))


class MatchingTest(unittest.TestCase):
    def confirmed(self, it, *rows):
        return book(*rows).apply(it)["independentConfirmation"]

    def test_company_by_chinese_name_english_name_alias_and_id(self):
        for company in ("英業達", "Inventec", "inventec", "INVENTEC"):
            with self.subTest(company=company):
                self.assertTrue(self.confirmed(item(), row(match={"company": company, "group": "qilin"})))
        self.assertFalse(self.confirmed(item(), row(match={"company": "廣達", "group": "qilin"})))

    def test_company_aliases_resolve_through_the_watchlist(self):
        it = leak("Quanta Computer", day_offset=0)
        for company in ("廣達電腦", "廣達", "Quanta Computer", "quanta", "QUANTA"):
            with self.subTest(company=company):
                self.assertTrue(self.confirmed(it, row(match={"company": company, "group": "qilin"})), company)

    def test_group_is_compared_in_normalised_form(self):
        it = leak(group="INC Ransom")
        for g in ("incransom", "inc ransom", "INC RANSOM", "Inc Ransom"):
            self.assertTrue(self.confirmed(it, row(match={"company": "英業達", "group": g})), g)
        self.assertFalse(self.confirmed(it, row(match={"company": "英業達", "group": "akira"})))
        self.assertFalse(self.confirmed(it, row(match={"company": "英業達", "group": "medusa"})))

    def test_a_news_claim_matches_by_the_group_named_in_its_title(self):
        it = item("Qilin claims attack on Inventec")
        self.assertEqual(it["claimGroup"], "qilin")
        self.assertTrue(self.confirmed(it, row(match={"company": "英業達", "group": "qilin"})))
        self.assertFalse(self.confirmed(it, row(match={"company": "英業達", "group": "akira"})))

    def test_conditions_are_anded(self):
        it = leak("Inventec", group="qilin")
        it["cve"] = "CVE-2026-1"
        self.assertTrue(self.confirmed(it, row(match={"company": "英業達", "group": "qilin", "cve": "cve-2026-1"})))
        self.assertFalse(self.confirmed(it, row(match={"company": "英業達", "group": "qilin", "cve": "CVE-2026-2"})))
        self.assertFalse(self.confirmed(it, row(match={"company": "廣達", "group": "qilin"})))
        self.assertFalse(self.confirmed(it, row(match={"company": "英業達", "group": "akira"})))

    def test_cve_match_alone(self):
        it = {"id": "x", "cve": "CVE-2026-77", "date": AT_DT.isoformat(), "title": "t", "tags": []}
        self.assertTrue(self.confirmed(it, row(match={"cve": "CVE-2026-77"}, confirmed_at=None)))
        self.assertTrue(self.confirmed(it, row(match={"cve": "cve-2026-77"}, confirmed_at=None)))
        self.assertFalse(self.confirmed(it, row(match={"cve": "CVE-2026-78"}, confirmed_at=None)))
        self.assertFalse(self.confirmed(dict(it, cve=None), row(match={"cve": "CVE-2026-77"}, confirmed_at=None)))

    def test_time_window_is_30_days_before_and_14_days_after(self):
        company_only = row(match={"company": "英業達"})
        for offset, want in ((-30, True), (-30.01, False), (-31, False), (0, True), (14, True), (14.01, False), (15, False), (100, False)):
            with self.subTest(offset=offset):
                it = leak(day_offset=offset)
                self.assertEqual(self.confirmed(it, company_only), want, offset)

    def test_window_edges_to_the_second_ac_r35(self):                         # AC-R35:兩端含端點,多 1 秒就不命中
        sec = 1 / 86400
        company_only = row(match={"company": "英業達"})
        for offset, want in ((-30, True), (-30 - sec, False), (14, True), (14 + sec, False)):
            with self.subTest(offset=offset):
                self.assertEqual(self.confirmed(leak(day_offset=offset), company_only), want, offset)
        with_group = row(match={"company": "英業達", "group": "qilin"})
        for offset, want in ((45, True), (45 + sec, False), (-30, True), (-30 - sec, False)):
            with self.subTest(group=True, offset=offset):
                self.assertEqual(self.confirmed(leak(day_offset=offset), with_group), want, offset)

    def test_group_widens_the_after_window_to_45_days(self):
        with_group = row(match={"company": "英業達", "group": "qilin"})
        for offset, want in ((14.01, True), (30, True), (45, True), (45.01, False), (46, False), (-30, True), (-31, False)):
            with self.subTest(offset=offset):
                self.assertEqual(self.confirmed(leak(day_offset=offset), with_group), want, offset)

    def test_a_current_id_always_hits_even_if_it_is_also_an_old_alias_key(self):
        b = book(row(match={"id": "leak-1"}, confirmed_at=None), aliases={"leak-1": "somewhere-else"})
        self.assertTrue(b.apply(leak())["independentConfirmation"])
        self.assertEqual(b.hits, {0: None})

    def test_an_id_match_also_skips_the_incident_check_when_a_company_is_given(self):
        news = item("Inventec unveils ransomware-resilient firmware for servers")
        self.assertFalse(judgment.is_incident(news, CTX))
        self.assertTrue(self.confirmed(news, row(match={"id": news["id"], "company": "Inventec"}, confirmed_at=None)))
        self.assertFalse(self.confirmed(news, row(match={"company": "Inventec"})))

    def test_id_match_ignores_the_window(self):
        it = leak(day_offset=400)
        self.assertTrue(self.confirmed(it, row(match={"id": "leak-1"}, confirmed_at=AT)))
        self.assertFalse(self.confirmed(it, row(match={"id": "other"}, confirmed_at=AT)))
        self.assertTrue(self.confirmed(it, row(match={"id": "leak-1", "company": "英業達"})))

    def test_an_item_without_a_usable_date_is_not_confirmed_by_company(self):
        """無從證明是同一起事件,寧可停在 P1,也不憑猜測升 P0。"""
        for date in (None, "", "garbage", 5, []):
            with self.subTest(date=date):
                self.assertFalse(self.confirmed(leak(date=date), row(match={"company": "英業達", "group": "qilin"})))
        self.assertTrue(self.confirmed(leak(date=None), row(match={"id": "leak-1"})))        # 以 id 指認不看日期

    def test_item_dates_may_be_datetimes(self):
        naive = leak(date=datetime(2026, 8, 11, 1, 0))                                      # 無時區:視為 UTC = 09:00 臺北
        aware = leak(date=AT_DT)
        for it in (naive, aware):
            self.assertTrue(self.confirmed(it, row(match={"company": "英業達"})))

    def test_product_news_about_the_company_is_not_an_incident(self):
        news = item("Inventec unveils ransomware-resilient firmware for servers")
        self.assertTrue(news["matchedCompanies"])
        self.assertFalse(judgment.is_incident(news, CTX))
        self.assertFalse(self.confirmed(news, row(match={"company": "Inventec"})))
        self.assertTrue(self.confirmed(item("Inventec hit by ransomware"), row(match={"company": "Inventec"})))
        # 以 id 指認不受事件語意限制
        self.assertTrue(self.confirmed(news, row(match={"id": news["id"]})))

    def test_only_the_victim_company_is_confirmed_not_one_mentioned_in_passing(self):
        it = item("Foxconn hit by ransomware", day_offset=0)
        it["summary"] = "Foxconn hit by ransomware. Servers are assembled by Inventec."
        it = judgment.judge_tags(it, CTX)
        self.assertEqual(sorted(c["id"] for c in it["matchedCompanies"]), ["foxconn", "inventec"])
        self.assertTrue(self.confirmed(it, row(match={"company": "Foxconn"})))
        self.assertFalse(self.confirmed(it, row(match={"company": "Inventec"})))

    def test_a_group_only_row_never_matches(self):
        self.assertFalse(self.confirmed(leak(), row(match={"group": "qilin"})))
        s = parse(row(match={"group": "qilin"}))
        self.assertEqual(s.confirmed, [])

    def test_company_names_unknown_to_the_watchlist_never_match(self):
        self.assertFalse(self.confirmed(leak(), row(match={"company": "不存在的公司"})))
        self.assertFalse(self.confirmed(leak("Unrelated Co"), row(match={"company": "Unrelated Co"})))

    def test_multiple_matching_confirmations_all_contribute_sources_in_order(self):
        second = row(match={"company": "Inventec"}, evidence_type="REGULATOR", evidence_urls=["https://gov.example/n"],
                     confirmed_by="TWCERT")
        out = book(row(), second).apply(leak())
        self.assertTrue(out["independentConfirmation"])
        self.assertEqual([s["type"] for s in out["confirmationSources"]], ["VICTIM_STATEMENT", "REGULATOR"])


class IdAliasTest(unittest.TestCase):
    def test_old_ids_still_hit_through_the_alias_table_and_prompt_a_warning(self):
        b = book(row(match={"id": "old-id"}, confirmed_at=None), aliases={"old-id": "leak-1"})
        out = b.apply(leak())
        self.assertTrue(out["independentConfirmation"])
        self.assertEqual(b.hits, {0: "leak-1"})
        warnings = b.warnings()
        self.assertEqual(len(warnings), 1)
        self.assertIn("舊 id", warnings[0])
        self.assertIn("leak-1", warnings[0])

    def test_current_id_hits_without_a_warning(self):
        b = book(row(match={"id": "leak-1"}, confirmed_at=None))
        b.apply(leak())
        self.assertEqual((b.hits, b.warnings()), ({0: None}, []))

    def test_an_id_absorbed_by_dedupe_hits_the_card_it_was_merged_into(self):   # §6.10;M2 第 12 張決議 E5①
        b = book(row(match={"id": "leak-merged"}, confirmed_at=None))
        out = b.apply(leak(mergedIds=["leak-merged"]))
        self.assertTrue(out["independentConfirmation"])
        self.assertEqual(b.hits, {0: "leak-1"})
        self.assertIn("leak-1", b.warnings()[0], "提醒分析師改用現行 id")

    def test_alias_chains_are_followed_but_bounded(self):
        chain = {f"id{i}": f"id{i + 1}" for i in range(5)}
        chain["id5"] = "leak-1"
        self.assertEqual(cf.resolve_alias("id0", chain), "leak-1")
        self.assertEqual(cf.resolve_alias("leak-1", chain), "leak-1")
        loop = {"a": "b", "b": "a"}
        self.assertIn(cf.resolve_alias("a", loop), ("a", "b"))                              # 迴圈不會無限迴圈
        long_chain = {f"n{i}": f"n{i + 1}" for i in range(20)}
        self.assertEqual(cf.MAX_ALIAS_HOPS, 8)
        self.assertEqual(cf.resolve_alias("n0", long_chain), "n8")                          # 最多追 8 跳,不多不少

    def test_unknown_ids_do_not_hit(self):
        b = book(row(match={"id": "old-id"}, confirmed_at=None), aliases={"other": "leak-1"})
        self.assertFalse(b.apply(leak())["independentConfirmation"])

    def test_the_alias_table_is_copied(self):
        aliases = {"old-id": "leak-1"}
        b = book(row(match={"id": "old-id"}, confirmed_at=None), aliases=aliases)
        aliases.clear()
        self.assertTrue(b.apply(leak())["independentConfirmation"])


class FrontendContractTest(unittest.TestCase):
    """收集端寫出的 confirmationSources 與前端測試固定資料同形(第 30 張 S6):任一邊改鍵名,這裡先紅。"""

    FIXTURE = ROOT / "tests" / "frontend" / "fixtures" / "latest.fixture.json"

    def test_each_entry_has_exactly_the_keys_the_frontend_fixture_uses(self):
        out = book(row()).apply(item())["confirmationSources"]
        self.assertEqual(len(out), 1, "前提:確認有命中")
        items = json.loads(self.FIXTURE.read_text(encoding="utf-8"))["items"]
        fixture = [s for it in items for s in it.get("confirmationSources", [])]
        self.assertTrue(fixture, "前端固定資料至少要有一筆 confirmationSources")
        for entry in fixture:
            self.assertEqual(set(entry), set(out[0]))
            self.assertEqual(entry["status"], out[0]["status"])
            self.assertIsInstance(entry["urls"], list)


class RederiveEveryRoundTest(unittest.TestCase):
    """INV-08:確認狀態每輪自清單重新導出,撤回後不得殘留。"""

    def test_stale_confirmation_fields_are_cleared_before_deriving(self):
        stale = leak(independentConfirmation=True, confirmationSources=[{"type": "OLD"}], claimStatus="Confirmed-CompanyCompromise",
                     confirmationRetractions=[{"status": "retracted"}])
        out = book().apply(stale)
        self.assertEqual((out["independentConfirmation"], out["confirmationSources"], out["claimStatus"],
                          out["confirmationRetractions"]), (False, [], None, []))

    def test_retracting_a_confirmation_removes_it_next_round(self):
        confirmed = row()
        round1 = book(confirmed).apply(leak())
        self.assertTrue(round1["independentConfirmation"])
        retracted = dict(confirmed, status="retracted", retracted_reason=REASON, retracted_at="2026-08-20T10:00:00+08:00")
        round2 = book(retracted).apply(round1)                 # 把上一輪的結果當輸入:不得自我增強
        self.assertFalse(round2["independentConfirmation"])
        self.assertEqual(round2["confirmationSources"], [])
        self.assertEqual(len(round2["confirmationRetractions"]), 1)

    def test_removing_a_row_clears_the_confirmation(self):
        out = book().apply(book(row()).apply(leak()))
        self.assertFalse(out["independentConfirmation"])

    def test_the_input_item_is_not_modified(self):
        original = leak()
        snapshot = json.dumps(original, sort_keys=True, ensure_ascii=False)
        out = book(row()).apply(original)
        self.assertEqual(json.dumps(original, sort_keys=True, ensure_ascii=False), snapshot)
        self.assertIsNot(out, original)
        self.assertIsNot(out["confirmationSources"], original.get("confirmationSources"))

    def test_applying_twice_gives_the_same_result(self):
        b = book(row())
        once = b.apply(leak())
        self.assertEqual(b.apply(once), once)


class UnmatchedTest(unittest.TestCase):
    def test_a_confirmation_that_hit_nothing_is_reported(self):
        b = book(row(), row(match={"company": "廣達"}, confirmed_at=AT))
        b.apply(leak())
        self.assertEqual([r.index for r in b.unmatched()], [1])
        warnings = b.warnings()
        self.assertEqual(len(warnings), 1)
        self.assertIn("#1", warnings[0])
        self.assertIn("未命中", warnings[0])

    def test_nothing_unmatched_when_there_are_no_confirmations(self):
        b = book()
        b.apply(leak())
        self.assertEqual((b.unmatched(), b.warnings()), ([], []))

    def test_parse_warnings_are_carried_into_the_run_warnings(self):
        b = book(row(evidence_type=cf))
        self.assertEqual(len(b.warnings()), 1)

    def test_hits_accumulate_across_items(self):
        b = book(row(), row(match={"company": "廣達"}))
        b.apply(leak())
        self.assertEqual([r.index for r in b.unmatched()], [1])
        b.apply(leak("Quanta Computer", id="leak-2"))
        self.assertEqual(b.unmatched(), [])


class DiagnosticsTest(unittest.TestCase):
    def test_payload_has_no_private_fields(self):
        b = book(row(match={"company": "廣達"}))
        b.apply(leak())
        payload = b.diagnostics("2026-11-02T20:00:00+08:00")
        self.assertEqual(payload["unmatched"], [{"index": 0, "match": {"company": "廣達"}, "evidenceType": "VICTIM_STATEMENT",
                                                 "confirmedAt": AT}])
        text = json.dumps(payload, ensure_ascii=False)
        for forbidden in (NOTE, URL, "evidence_urls", "note", "retracted_reason"):
            self.assertNotIn(forbidden, text)
        self.assertEqual(b.diagnostics("t")["unmatched"][0]["index"], 0)
        self.assertEqual((payload["schemaVersion"], payload["generatedAt"]), (1, "2026-11-02T20:00:00+08:00"))
        self.assertEqual(set(payload), {"schemaVersion", "generatedAt", "unmatched", "auditIncomplete", "legacyIds"})
        self.assertEqual((payload["auditIncomplete"], payload["legacyIds"]), ([], []))

    def test_a_retraction_without_its_audit_fields_is_reported(self):                   # §7.1 第 22 步;M3 第 09 張
        """撤回缺 retracted_reason 或有效的 retracted_at:稽核軌跡不完整。連 match 指認不了對象的撤回列也要報(它不會出現在卡片上)。"""
        complete = row(status="retracted", retracted_reason=REASON, retracted_at="2026-08-20T10:00:00+08:00")
        no_reason = row(status="retracted", retracted_reason=cf, retracted_at="2026-08-20T10:00:00+08:00", match={"company": "廣達"})
        no_time = row(status="retracted", retracted_reason=REASON, retracted_at="not a date", match={"id": "leak-9"}, confirmed_at=None)
        nobody = row(status="retracted", retracted_reason=cf, retracted_at=cf, match={"nonsense": "x"})
        payload = book(complete, no_reason, no_time, nobody).diagnostics("t")
        self.assertEqual(payload["auditIncomplete"], [
            {"index": 1, "match": {"company": "廣達"}, "retractedAt": "2026-08-20T10:00:00+08:00"},
            {"index": 2, "match": {"id": "leak-9"}, "retractedAt": None},
            {"index": 3, "match": {"nonsense": "x"}, "retractedAt": None}])
        text = json.dumps(payload, ensure_ascii=False)
        for forbidden in (NOTE, URL, REASON, "retracted_reason", "not a date"):
            self.assertNotIn(forbidden, text)

    def test_a_confirmation_still_registered_under_an_old_id_is_reported(self):         # §7.1 第 22 步;M3 第 09 張
        """以遷移前的舊 id 登錄、經別名表命中的有效確認:仍已套用,但該改用現行 id。直接以現行 id 命中的不報。"""
        old = row(match={"id": "old-id"}, confirmed_at=None)
        current = row(match={"id": "leak-2"}, confirmed_at=None)
        b = book(old, current, aliases={"old-id": "leak-1"})
        b.apply(leak())
        b.apply(leak("Quanta Computer", id="leak-2"))
        payload = b.diagnostics("t")
        self.assertEqual(payload["legacyIds"], [{"index": 0, "match": {"id": "old-id"}, "currentId": "leak-1"}])
        self.assertEqual((payload["unmatched"], payload["auditIncomplete"]), ([], []))

    def test_default_path_is_private_and_outside_docs(self):
        self.assertEqual(cf.DIAGNOSTICS_PATH, ROOT / "state" / "confirmation-diagnostics.json")
        self.assertNotIn(ROOT / "docs", cf.DIAGNOSTICS_PATH.parents)

    def test_written_through_the_single_write_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "diag.json"
            with mock.patch.object(write_gate, "write_public_json", wraps=write_gate.write_public_json) as spy:
                cf.write_diagnostics({"schemaVersion": 1, "unmatched": []}, target)
            spy.assert_called_once()
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"schemaVersion": 1, "unmatched": []})

    def test_relative_paths_and_symlinks_into_docs_are_refused_too(self):
        import os
        old_cwd = os.getcwd()
        try:
            os.chdir(ROOT)
            with mock.patch.object(write_gate, "write_public_json") as fake:
                for rel in ("docs/x.json", "./docs/data/x.json", "state/../docs/x.json"):
                    with self.subTest(rel=rel), self.assertRaises(ValueError):
                        cf.write_diagnostics({"x": 1}, rel)
                fake.assert_not_called()
        finally:
            os.chdir(old_cwd)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(write_gate, "write_public_json") as fake:
            link = Path(tmp) / "link"
            link.symlink_to(ROOT / "docs", target_is_directory=True)
            with self.assertRaises(ValueError):
                cf.write_diagnostics({"x": 1}, link / "x.json")
            fake.assert_not_called()

    def test_refuses_to_write_inside_docs(self):
        # 用假的寫檔出口攔住:就算守門被拿掉,測試也不會真的寫進發布目錄
        for p in (ROOT / "docs" / "diag.json", ROOT / "docs" / "data" / "diag.json", ROOT / "docs",
                  ROOT / "docs" / ".." / "docs" / "x.json", ROOT / "docs" / "new-dir" / "deep" / "x.json"):
            with self.subTest(path=str(p)), mock.patch.object(write_gate, "write_public_json") as fake:
                with self.assertRaises(ValueError):
                    cf.write_diagnostics({"x": 1}, p)
                fake.assert_not_called()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(write_gate, "write_public_json") as fake:
            cf.write_diagnostics({"x": 1}, Path(tmp) / "docs" / "ok.json")                  # 別處叫 docs 的目錄沒問題
            fake.assert_called_once()


class PublicWhitelistTest(unittest.TestCase):
    """INV-52、§10.4、決議 N-3:只有白名單欄位進入公開輸出,`note`、撤回原因與比對細節不得出現。"""

    def test_derived_fields_have_exactly_the_whitelisted_keys(self):
        retraction = row(status="retracted", retracted_reason=REASON, retracted_at="2026-08-20T10:00:00+08:00",
                         match={"company": "Inventec", "group": "qilin"})
        out = book(row(), retraction).apply(leak())
        self.assertEqual(set(out["confirmationSources"][0]), {"type", "urls", "confirmedAt", "confirmedBy", "status"})
        self.assertEqual(set(out["confirmationRetractions"][0]), {"status", "retractedAt", "auditIncomplete"})
        self.assertEqual(out["confirmationSources"][0], {"type": "VICTIM_STATEMENT", "urls": [URL], "confirmedAt": AT,
                                                         "confirmedBy": "CSIRT-A1", "status": "confirmed"})

    def test_private_values_never_reach_the_item(self):
        retraction = row(status="retracted", retracted_reason=REASON, retracted_at="2026-08-20T10:00:00+08:00")
        out = book(row(), retraction).apply(leak())
        derived = json.dumps({k: out[k] for k in ("independentConfirmation", "confirmationSources", "confirmationRetractions",
                                                  "claimStatus")}, ensure_ascii=False)
        for private in (NOTE, REASON, "retracted_reason", '"note"', '"match"', "company", "英業達"):
            self.assertNotIn(private, derived)                  # 導出欄位不含任何比對細節(項目本身另有 matchedCompanies)
        text = json.dumps(out, ensure_ascii=False)
        self.assertNotIn(NOTE, text)
        self.assertNotIn(REASON, text)

    def test_the_public_gate_catches_a_leaked_note_in_docs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs" / "data").mkdir(parents=True)
            (root / "confirmations").mkdir()
            (root / "confirmations" / "confirmed_incidents.json").write_text(
                json.dumps(doc(row(note=NOTE + "-LONG-ENOUGH-TO-MATCH-THE-GATE"))), encoding="utf-8")
            (root / "docs" / "index.html").write_text("<p>ok</p>", encoding="utf-8")
            clean = public_gate.check_public_tree(root / "docs", [root / "confirmations"])
            self.assertEqual([str(f) for f in clean], [])
            (root / "docs" / "data" / "latest.json").write_text(
                json.dumps({"schemaVersion": 1, "items": [{"title": "x", "summary": NOTE + "-LONG-ENOUGH-TO-MATCH-THE-GATE"}]}),
                encoding="utf-8")
            leaked = public_gate.check_public_tree(root / "docs", [root / "confirmations"])
            self.assertEqual([f.check for f in leaked], ["G4"])
            self.assertIn("確認清單非白名單欄位", str(leaked[0]))
            self.assertNotIn(NOTE, str(leaked[0]))                                          # 守門訊息本身不印出私有內容


class SingleSourceOfConfirmationTest(unittest.TestCase):
    """INV-03:`independentConfirmation` 只能由確認清單設定;項目、來源或其他模組都不得直接設定。"""

    GUARDED = {"independentConfirmation", "confirmationSources", "confirmationRetractions"}

    # 規則表的探針(probe)是資料字典,不是對項目的寫入;只放行字面值,其餘寫法照擋
    DATA_LITERAL_MODULES = frozenset({"rules_table.py"})

    def writes(self, source, name):
        found = []
        literals_are_data = name in self.DATA_LITERAL_MODULES
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store) \
                    and isinstance(node.slice, ast.Constant) and node.slice.value in self.GUARDED:
                found.append(f"{name}:{node.lineno} 以下標寫入 {node.slice.value}")
            elif isinstance(node, ast.Dict) and not literals_are_data:
                for k in node.keys:
                    if isinstance(k, ast.Constant) and k.value in self.GUARDED:
                        found.append(f"{name}:{k.lineno} 字典寫入 {k.value}")
            elif isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg in self.GUARDED:
                        found.append(f"{name}:{node.lineno} 關鍵字參數 {kw.arg}")
                if isinstance(node.func, ast.Attribute) and node.func.attr in ("setdefault", "update") and node.args \
                        and isinstance(node.args[0], ast.Constant) and node.args[0].value in self.GUARDED:
                    found.append(f"{name}:{node.lineno} {node.func.attr} {node.args[0].value}")
        return found

    def test_no_other_module_writes_the_confirmation_fields(self):
        found = []
        for py in sorted((ROOT / "collector").glob("*.py")):
            if py.name != "confirmations.py":
                found += self.writes(py.read_text(encoding="utf-8"), py.name)
        self.assertEqual(found, [])

    def test_data_literal_exemption_is_limited_to_the_rules_table_and_to_literals(self):
        literal = 'x = {"independentConfirmation": True}'
        self.assertEqual(self.writes(literal, "rules_table.py"), [])
        self.assertTrue(self.writes(literal, "admiralty.py"))
        for src in ('it["independentConfirmation"] = True', 'dict(independentConfirmation=True)',
                    'it.setdefault("confirmationSources", [])', 'it.update("confirmationRetractions", 1)'):
            with self.subTest(src=src):
                self.assertTrue(self.writes(src, "rules_table.py"), src)

    def test_the_scanner_catches_each_way_of_writing_the_field(self):
        for src in ('it["independentConfirmation"] = True', 'x = {"independentConfirmation": True}',
                    'dict(independentConfirmation=True)', 'it.setdefault("confirmationSources", [])',
                    'it.update("confirmationRetractions", 1)',
                    'it["confirmationRetractions"] = []'):
            with self.subTest(src=src):
                self.assertTrue(self.writes(src, "t.py"), src)
        for src in ('x = it["independentConfirmation"]', 'it.get("independentConfirmation")', 'it["claimStatus"] = None'):
            self.assertEqual(self.writes(src, "t.py"), [], src)

    def test_the_judgment_layer_never_sets_confirmation_fields(self):
        item = judgment.judge_tags({"id": "x", "title": "Qilin claims attack on Inventec", "summary": "", "tags": [],
                                    "sourceKey": "news_reuters"}, CTX)
        for name in self.GUARDED | {"claimStatus"}:
            self.assertNotIn(name, item)

    def test_a_media_claim_without_a_list_entry_is_never_confirmed(self):
        out = book().apply(item("Qilin claims attack on Inventec"))
        self.assertFalse(out["independentConfirmation"])


if __name__ == "__main__":
    unittest.main()
