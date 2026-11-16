"""全球優先序:P0 與 P1 路徑(SPEC §6.5 #1~#6;INV-01~04、INV-06、INV-09;AC-R01~R14、R26、R27、R29、R30)。"""
import copy
import random
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import admiralty, claims, confirmations as cf, judgment, priority, rules_table as rt  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

UTC = timezone.utc
TPE = timezone(timedelta(hours=8))
NOW = datetime(2026, 11, 2, 12, 0, tzinfo=UTC)
AT = "2026-08-11T09:00:00+08:00"
AT_DT = datetime(2026, 8, 11, 9, 0, tzinfo=TPE)
URL = "https://example.com/statement"
CTX = judgment.JudgmentContext(Watchlist.load(), Ledger({}))


def conf_row(**kw):
    base = {"match": {"company": "英業達", "group": "qilin"}, "status": "confirmed", "evidence_type": "VICTIM_STATEMENT",
            "evidence_urls": [URL], "confirmed_at": AT, "confirmed_by": "CSIRT-A1"}
    base.update(kw)
    return {k: v for k, v in base.items() if v is not cf}


def book(*rows):
    return cf.ConfirmationBook(cf.parse_confirmations({"schemaVersion": 1, "confirmations": list(rows)}, NOW), CTX)


def run(item, *rows):
    """完整流程:標籤與歸屬 → 確認清單 → Admiralty → 優先序。"""
    judged = judgment.judge_tags(item, CTX)
    confirmed = book(*rows).apply(judged)
    return priority.judge_priority(admiralty.rate(confirmed, CTX), CTX)


def dated(day_offset=0):
    return (AT_DT + timedelta(days=day_offset)).astimezone(UTC).isoformat()


def kev_item(ransom):
    return {"id": "k1", "title": "CVE-2024-0001 Acme flaw", "summary": "Exploited in the wild", "url": "https://x.example/a",
            "assets": "", "tags": ["kev", "vuln"], "sourceKey": "cisa_kev", "tier": 1, "kevRansom": ransom,
            "date": dated()}


def leak_item(victim="Inventec", group="qilin", day_offset=0, **extra):
    base = {"id": "leak-1", "title": f"{victim} — claimed by {group}", "summary": "", "url": "https://r.example/p",
            "assets": "", "tags": ["darkweb", "ransom", "leak"], "sourceKey": "ransomware_live", "tier": 5,
            "victimName": victim, "group": group, "date": dated(day_offset)}
    base.update(extra)
    return base


def news_item(title, sourceKey="news_reuters", summary=None, day_offset=0, **extra):
    base = {"id": "n1", "title": title, "summary": title if summary is None else summary, "url": "https://n.example/a",
            "assets": "", "tags": [], "sourceKey": sourceKey, "tier": 6, "date": dated(day_offset)}
    base.update(extra)
    return base


class KevTest(unittest.TestCase):
    def test_ac_r01_kev_with_ransom_flag_is_p0(self):
        out = run(kev_item(True))
        self.assertEqual((out["priority"], out["priorityRule"]), ("P0", "R-KEV-RANSOM"))
        self.assertEqual(out["admiralty"], "A1")

    def test_ac_r02_kev_without_ransom_flag_is_p1(self):
        out = run(kev_item(False))
        self.assertEqual((out["priority"], out["priorityRule"]), ("P1", "R-KEV"))

    def test_the_flag_without_the_kev_tag_is_nothing(self):
        item = kev_item(True)
        item["tags"] = ["vuln"]
        self.assertEqual(run(item)["priorityRule"], "R-RESEARCH")

    def test_exploited_is_p1_and_kev_wins_over_it(self):  # AC-R27
        out = run({"id": "e1", "title": "Acme flaw", "summary": "exploited per EUVD", "url": "https://x.example",
                   "assets": "", "tags": ["exploited", "vuln"], "sourceKey": "euvd", "tier": 1})
        self.assertEqual((out["priority"], out["priorityRule"], out["admiralty"]), ("P1", "R-EXPLOITED-AUTH", "A1"))
        item = kev_item(False)
        item["tags"].append("exploited")
        self.assertEqual(run(item)["priorityRule"], "R-KEV")


class LeakSiteClaimTest(unittest.TestCase):
    def test_ac_r03_watchlist_company_single_tracker_is_company_verify(self):
        out = run(leak_item())
        self.assertEqual((out["priority"], out["priorityRule"]), ("P1", "R-COMPANY-VERIFY"))
        self.assertEqual(out["admiralty"], "D4")
        self.assertEqual(out["claimStatus"], "Unverified-CompanySpecific")
        self.assertIn("company-verify", out["tags"])
        self.assertTrue(out["unverifiedClaim"])
        self.assertIs(out["independentConfirmation"], False)

    def test_ac_r04_two_trackers_still_p1_never_p0(self):
        out = run(leak_item(corroboration=2))
        self.assertEqual((out["priority"], out["priorityRule"], out["admiralty"]), ("P1", "R-COMPANY-VERIFY", "D3"))
        self.assertTrue(out["unverifiedClaim"])

    def test_ac_r05_a_valid_confirmation_lifts_it_to_p0(self):
        out = run(leak_item(), conf_row())
        self.assertEqual((out["priority"], out["priorityRule"]), ("P0", "R-WATCH-RANSOM-CONFIRMED"))
        self.assertEqual(out["admiralty"], "D1")
        self.assertEqual(out["admiraltyBasis"]["cred"], 1)
        self.assertEqual(out["claimStatus"], "Confirmed-CompanyCompromise")
        self.assertIs(out["independentConfirmation"], True)
        self.assertEqual(out["confirmationSources"], [{"type": "VICTIM_STATEMENT", "urls": [URL], "confirmedAt": AT,
                                                      "confirmedBy": "CSIRT-A1", "status": "confirmed"}])
        self.assertFalse(out["unverifiedClaim"])
        self.assertNotIn("company-verify", out["tags"])

    def test_ac_r06_r07_invalid_rows_are_not_applied(self):
        for bad in (conf_row(evidence_urls=cf), conf_row(evidence_urls=[]), conf_row(confirmed_at=cf),
                    conf_row(confirmed_at="not a date"), conf_row(match={"company": "英業達"}, confirmed_at=cf)):
            with self.subTest(bad=bad):
                out = run(leak_item(), bad)
                self.assertEqual((out["priority"], out["priorityRule"]), ("P1", "R-COMPANY-VERIFY"))
                self.assertIs(out["independentConfirmation"], False)

    def test_ac_r08_time_window(self):
        company_only = conf_row(match={"company": "英業達"})
        with_group = conf_row()
        self.assertEqual(run(leak_item(day_offset=14), company_only)["priorityRule"], "R-WATCH-RANSOM-CONFIRMED")
        self.assertEqual(run(leak_item(day_offset=15), company_only)["priorityRule"], "R-COMPANY-VERIFY")
        self.assertEqual(run(leak_item(day_offset=-31), company_only)["priorityRule"], "R-COMPANY-VERIFY")
        self.assertEqual(run(leak_item(day_offset=45), with_group)["priorityRule"], "R-WATCH-RANSOM-CONFIRMED")
        self.assertEqual(run(leak_item(day_offset=46), with_group)["priorityRule"], "R-COMPANY-VERIFY")

    def test_ac_r10_retraction_returns_to_company_verify(self):
        retracted = conf_row(status="retracted", retracted_reason="誤植", retracted_at="2026-08-20T10:00:00+08:00")
        out = run(leak_item(), retracted)
        self.assertEqual((out["priority"], out["priorityRule"]), ("P1", "R-COMPANY-VERIFY"))
        self.assertEqual(out["confirmationSources"], [])
        self.assertEqual(out["claimStatus"], "Unverified-CompanySpecific")
        self.assertEqual(len(out["confirmationRetractions"]), 1)

    def test_a_retraction_does_not_reinforce_itself_through_a_stale_claim_status(self):
        # 上一輪留下 Confirmed 狀態的項目:確認清單套用會先清空,撤回後不能因舊狀態繼續停在 P0
        stale = leak_item(claimStatus="Confirmed-CompanyCompromise", independentConfirmation=True)
        retracted = conf_row(status="retracted", retracted_reason="誤植", retracted_at="2026-08-20T10:00:00+08:00")
        out = run(stale, retracted)
        self.assertEqual(out["priorityRule"], "R-COMPANY-VERIFY")

    def test_ac_r14_a_victim_profile_listing_customers_is_not_a_watchlist_hit(self):
        out = run(leak_item("Acme Parts", summary="Acme Parts serves Foxconn and Quanta Computer."))
        self.assertEqual(out["matchedCompanies"], [])
        self.assertEqual(out["priorityRule"], "R-UNVERIFIED")             # D4 未核實 → P3,不是公司具名宣稱
        self.assertTrue(out["unverifiedClaim"])                           # 仍是 leak-site 宣稱
        self.assertNotIn("company-verify", out["tags"])
        self.assertIsNone(out["claimStatus"])

    def test_a_vuln_tag_takes_a_leak_claim_off_the_company_verify_path(self):
        out = run(leak_item(tags=["darkweb", "ransom", "leak", "vuln"]), conf_row())
        self.assertNotIn(out["priorityRule"], ("R-COMPANY-VERIFY", "R-WATCH-RANSOM-CONFIRMED", "R-WATCH-HIT"))


class MediaAndOfficialTest(unittest.TestCase):
    CLAIM = "Qilin ransomware gang claims attack on Quanta Computer"

    def test_ac_r11_a_media_claim_without_confirmation_is_company_verify(self):
        out = run(news_item(self.CLAIM))
        self.assertEqual((out["priority"], out["priorityRule"]), ("P1", "R-COMPANY-VERIFY"))
        self.assertTrue(out["unverifiedClaim"])
        self.assertEqual(out["claimStatus"], "Unverified-CompanySpecific")

    def test_ac_r30_a_media_claim_with_a_confirmation_is_p0(self):
        out = run(news_item(self.CLAIM), conf_row(match={"company": "廣達"}))
        self.assertEqual((out["priority"], out["priorityRule"]), ("P0", "R-WATCH-RANSOM-CONFIRMED"))
        self.assertEqual(out["admiraltyBasis"]["cred"], 1)
        self.assertFalse(out["unverifiedClaim"])

    def test_ac_r12_an_official_advisory_alone_is_never_a_confirmation(self):
        out = run(news_item("Inventec hit by ransomware attack", sourceKey="twcert"))
        self.assertEqual(out["confidence"], "confirmed")
        self.assertEqual(out["admiraltyBasis"]["rel"], "A")
        self.assertEqual((out["priority"], out["priorityRule"]), ("P1", "R-WATCH-HIT"))
        self.assertIs(out["independentConfirmation"], False)

    def test_ac_r29_an_official_advisory_with_a_confirmation_is_p0(self):
        out = run(news_item("Inventec hit by ransomware attack", sourceKey="twcert"), conf_row(match={"company": "英業達"}))
        self.assertEqual((out["priority"], out["priorityRule"]), ("P0", "R-WATCH-RANSOM-CONFIRMED"))
        self.assertEqual(out["admiraltyBasis"]["cred"], 1)
        self.assertEqual(out["claimStatus"], "Confirmed-CompanyCompromise")

    def test_ac_r09_product_news_never_takes_the_confirmation_path(self):
        item = news_item("Inventec unveils new ransomware protection server", sourceKey="news_bleeping")
        out = run(item, conf_row(match={"company": "英業達"}))
        self.assertIs(out["independentConfirmation"], False)
        self.assertEqual((out["priority"], out["priorityRule"]), ("P2", "R-TW-RANSOM-CONTEXT"))   # 只是臺灣廠商的勒索脈絡

    def test_ac_r13_only_the_named_victim_counts(self):
        item = news_item("Foxconn hit by ransomware", sourceKey="news_bleeping",
                         summary="The attack at Foxconn also affected suppliers; Quanta Computer was not affected.")
        out = run(item)
        self.assertEqual([c["id"] for c in judgment.victim_companies(out, CTX)], ["foxconn"])
        self.assertEqual((out["priority"], out["priorityRule"]), ("P1", "R-WATCH-HIT"))

    def test_a_vulnerability_advisory_never_triggers_watch_hit(self):   # INV-09
        item = news_item("Inventec server vulnerability CVE-2025-1234 patched", sourceKey="news_bleeping")
        out = run(item, conf_row(match={"company": "英業達"}))
        self.assertIn("vuln", out["tags"])
        self.assertNotIn(out["priorityRule"], ("R-WATCH-HIT", "R-WATCH-RANSOM-CONFIRMED", "R-COMPANY-VERIFY"))

    def test_watch_hit_needs_a_credible_enough_item(self):
        out = run(news_item("Inventec hit by ransomware attack", sourceKey="news_bleeping"))
        self.assertEqual((out["confidence"], out["priorityRule"]), ("credible", "R-WATCH-HIT"))
        item = news_item("Inventec hit by ransomware attack", sourceKey="news_bleeping", url="", summary="short")
        self.assertEqual(run(item)["priorityRule"], "R-UNVERIFIED")      # F6、unverified:不升 P1


FACT_KEYS = ("leakClaim", "isVuln", "isIncident", "independentConfirmation", "kevRansom")


def facts(**kw):
    base = {"tags": [], "matchedCompanies": ["c1"], "confidence": "confirmed"}
    base.update(kw)
    return base


class RuleOrderTest(unittest.TestCase):
    def key(self, **kw):
        return rt.evaluate_priority(facts(**kw))["key"]

    def test_each_rule_and_what_beats_it(self):
        cases = [
            ("P0-KEV-RANSOM", dict(tags=["kev", "ransom"], kevRansom=True, leakClaim=True)),
            ("P0-CONFIRMED-LEAKSITE", dict(tags=["darkweb"], leakClaim=True, independentConfirmation=True, isIncident=True)),
            ("P1-COMPANY-VERIFY", dict(tags=["darkweb", "kev"], leakClaim=True)),
            ("P0-CONFIRMED-INCIDENT", dict(tags=["ransom", "kev"], independentConfirmation=True, isIncident=True)),
            ("P1-KEV", dict(tags=["kev", "exploited"], isIncident=True)),
            ("P1-EXPLOITED", dict(tags=["exploited"], isIncident=True)),
            ("P1-WATCH-HIT", dict(isIncident=True)),
            ("P3-RESEARCH", dict()),
        ]
        for expected, kw in cases:
            with self.subTest(expected=expected):
                self.assertEqual(self.key(**kw), expected)

    def test_a_leak_claim_beats_kev_but_kev_ransom_beats_a_confirmed_claim(self):
        self.assertEqual(self.key(tags=["kev"], kevRansom=False, leakClaim=True), "P1-COMPANY-VERIFY")
        self.assertEqual(self.key(tags=["kev"], kevRansom=True, leakClaim=True, independentConfirmation=True),
                         "P0-KEV-RANSOM")

    def test_confirmation_by_claim_status_alone_counts(self):
        self.assertEqual(self.key(leakClaim=True, claimStatus="Confirmed-CompanyCompromise"), "P0-CONFIRMED-LEAKSITE")
        self.assertEqual(self.key(leakClaim=True, claimStatus="Unverified-CompanySpecific"), "P1-COMPANY-VERIFY")
        self.assertEqual(self.key(tags=["ransom"], isIncident=True, claimStatus="Confirmed-CompanyCompromise"),
                         "P0-CONFIRMED-INCIDENT")

    def test_flags_must_be_exactly_true(self):
        for weird in ("true", 1, "yes", [1], None, "false"):
            with self.subTest(weird=weird):
                self.assertEqual(self.key(tags=["ransom"], isIncident=weird, independentConfirmation=True), "P3-RESEARCH")
                self.assertEqual(self.key(leakClaim=weird), "P3-RESEARCH")
                self.assertEqual(self.key(leakClaim=True, independentConfirmation=weird), "P1-COMPANY-VERIFY")
                self.assertEqual(self.key(tags=["kev"], kevRansom=weird), "P1-KEV")
                self.assertEqual(self.key(isVuln=weird, isIncident=True), "P1-WATCH-HIT")

    def test_watch_hit_is_matched_companies_non_empty(self):
        for matched in ([], None, 0, ""):
            self.assertEqual(self.key(matchedCompanies=matched, isIncident=True), "P3-RESEARCH", matched)
            self.assertEqual(self.key(matchedCompanies=matched, tags=["ransom"], independentConfirmation=True,
                                      isIncident=True), "P3-RESEARCH")

    def test_ransomish_means_ransom_or_leak(self):
        for tag, expected in (("ransom", "P0-CONFIRMED-INCIDENT"), ("leak", "P0-CONFIRMED-INCIDENT"),
                              ("darkweb", "P1-WATCH-HIT"), ("vuln", "P1-WATCH-HIT")):
            self.assertEqual(self.key(tags=[tag], independentConfirmation=True, isIncident=True), expected, tag)

    def test_confidence_must_be_confirmed_or_credible(self):
        for conf, expected in (("confirmed", "P1-WATCH-HIT"), ("credible", "P1-WATCH-HIT"), ("unverified", "P3-UNVERIFIED"),
                               (None, "P3-RESEARCH"), (["confirmed"], "P3-RESEARCH"), ("Unverified", "P3-RESEARCH")):
            self.assertEqual(self.key(confidence=conf, isIncident=True), expected, conf)

    def test_odd_tags_values(self):
        for tags in (None, "kev", 5, {"a": 1}):
            self.assertEqual(self.key(tags=tags), "P3-RESEARCH", tags)
        self.assertEqual(self.key(tags=("kev",), kevRansom=True), "P0-KEV-RANSOM")
        self.assertEqual(self.key(tags={"exploited"}), "P1-EXPLOITED")


class DerivedFactsTest(unittest.TestCase):
    def test_derived_values_override_what_the_item_claims_about_itself(self):
        item = judgment.judge_tags(news_item("Inventec hit by ransomware attack", sourceKey="news_bleeping"), CTX)
        forged = dict(item, leakClaim=True, isVuln=True, isIncident=False, independentConfirmation="yes")
        f = priority.priority_facts(forged, CTX)
        self.assertEqual((f["leakClaim"], f["isVuln"], f["isIncident"]), (False, False, True))

    def test_facts_do_not_touch_the_input(self):
        item = judgment.judge_tags(leak_item(), CTX)
        snapshot = copy.deepcopy(item)
        priority.priority_facts(item, CTX)
        priority.judge_priority(admiralty.rate(item, CTX), CTX)
        self.assertEqual(item, snapshot)

    def test_judge_priority_adds_only_the_expected_fields(self):
        item = admiralty.rate(judgment.judge_tags(leak_item(), CTX), CTX)
        out = priority.judge_priority(item, CTX)
        self.assertEqual(set(out) - set(item), {"priority", "priorityRule", "claimStatus", "unverifiedClaim"})
        self.assertEqual({k for k in item if out[k] != item[k]}, {"tags"})
        for derived in ("leakClaim", "isVuln", "isIncident"):
            self.assertNotIn(derived, out)

    def test_company_verify_tag_is_not_duplicated(self):
        item = admiralty.rate(judgment.judge_tags(leak_item(), CTX), CTX)
        once = priority.judge_priority(item, CTX)
        twice = priority.judge_priority(once, CTX)
        self.assertEqual(twice["tags"].count("company-verify"), 1)

    def test_claim_status_is_left_alone_by_other_rules(self):
        item = admiralty.rate(judgment.judge_tags(news_item("Inventec unveils ransomware protection", sourceKey="news_bleeping"), CTX), CTX)
        self.assertEqual(priority.judge_priority(dict(item, claimStatus=None), CTX)["claimStatus"], None)
        self.assertNotIn("claimStatus", priority.judge_priority(item, CTX))

    def test_unverified_claim_flag(self):
        match = CTX.watchlist.match
        self.assertTrue(claims.is_unverified_claim({"tags": ["darkweb"]}, match))
        self.assertFalse(claims.is_unverified_claim({"tags": ["darkweb"], "independentConfirmation": True}, match))
        self.assertTrue(claims.is_unverified_claim({"tags": ["darkweb"], "independentConfirmation": "true"}, match))
        self.assertFalse(claims.is_unverified_claim({"tags": [], "title": "Reuters"}, match))
        self.assertFalse(claims.is_unverified_claim({"tags": None}, match))
        news = judgment.judge_tags(news_item(MediaAndOfficialTest.CLAIM), CTX)
        self.assertTrue(claims.is_unverified_claim(news, match))
        self.assertFalse(claims.is_unverified_claim(dict(news, independentConfirmation=True), match))
        # 帶 vuln 標籤的媒體轉述宣稱也是未核實宣稱
        self.assertTrue(claims.is_unverified_claim(dict(news, tags=news["tags"] + ["vuln"]), match))


def random_facts(rng):
    f = {"tags": rng.sample(["kev", "exploited", "ransom", "leak", "darkweb", "vuln", "ot", "x"], rng.randint(0, 5)),
         "matchedCompanies": rng.choice([[], ["c1"]]), "confidence": rng.choice(["confirmed", "credible", "unverified", None])}
    for key in ("leakClaim", "isVuln", "isIncident", "independentConfirmation", "kevRansom", "edgeKeywordHit",
                "taiwanContent"):
        if rng.random() < 0.7:
            f[key] = rng.choice([True, False, False, None, "true", 1])
    for key, pool in (("epss", [0.1, 0.5, 0.49, 0.9, "0.9", None, True, float("nan")]),
                      ("cvss", [3.0, 8.9, 9.0, 10.0, "9.5", None, False, float("inf")]),
                      ("tier", [1, 2, 3, 4, 5, None, True]), ("sourceKey", ["twcert", "cisa_ics", "news_bleeping", None]),
                      ("sectors", [[], ["g1"], None])):
        if rng.random() < 0.6:
            f[key] = rng.choice(pool)
    if rng.random() < 0.2:
        f["claimStatus"] = rng.choice(["Confirmed-CompanyCompromise", "Unverified-CompanySpecific", None])
    return f


class InvariantTest(unittest.TestCase):
    def test_inv_01_every_item_gets_exactly_one_rule_from_the_table(self):  # AC-R26
        ids = {r["id"] for r in rt.PRIORITY_RULES}
        rng = random.Random(1)
        seen = set()
        for _ in range(20000):
            f = random_facts(rng)
            before = copy.deepcopy(f)
            hit = rt.evaluate_priority(f)
            self.assertEqual(f, before)
            self.assertIn(hit["priorityRule"], ids)
            self.assertIn(hit["priority"], ("P0", "P1", "P2", "P3"))
            self.assertEqual(hit, rt.evaluate_priority(copy.deepcopy(f)))
            seen.add(hit["key"])
        self.assertEqual(seen, {r["key"] for r in rt.PRIORITY_RULES})          # 隨機資料確實走過每一列

    def test_inv_02_p0_has_only_two_entrances(self):
        rng = random.Random(2)
        p0 = 0
        for _ in range(4000):
            f = random_facts(rng)
            hit = rt.evaluate_priority(f)
            if hit["priority"] != "P0":
                continue
            p0 += 1
            kev_ransom = "kev" in f["tags"] and f.get("kevRansom") is True
            confirmed = f.get("independentConfirmation") is True or f.get("claimStatus") == "Confirmed-CompanyCompromise"
            self.assertTrue(kev_ransom or (confirmed and hit["priorityRule"] == "R-WATCH-RANSOM-CONFIRMED"), f)
        self.assertGreater(p0, 100)

    def test_inv_04_and_06_unconfirmed_claims_and_incidents_are_never_p0(self):
        rng = random.Random(4)
        checked = 0
        for _ in range(4000):
            f = random_facts(rng)
            if f.get("independentConfirmation") is True or f.get("claimStatus") == "Confirmed-CompanyCompromise":
                continue
            if "kev" in f["tags"] and f.get("kevRansom") is True:
                continue
            checked += 1
            self.assertNotEqual(rt.evaluate_priority(f)["priority"], "P0", f)
        self.assertGreater(checked, 1500)

    def test_inv_09_vulnerability_advisories_never_take_the_incident_paths(self):
        rng = random.Random(9)
        for _ in range(3000):
            f = random_facts(rng)
            f["isVuln"] = True
            self.assertNotIn(rt.evaluate_priority(f)["priorityRule"],
                             ("R-WATCH-HIT", "R-COMPANY-VERIFY", "R-WATCH-RANSOM-CONFIRMED"))

    def test_unverified_leak_claims_are_at_most_p1_through_the_whole_pipeline(self):
        rng = random.Random(41)
        for _ in range(300):
            item = leak_item(victim=rng.choice(["Inventec", "Quanta Computer", "Foxconn", "Acme Parts"]),
                             corroboration=rng.choice([1, 2]), day_offset=rng.choice([0, 5, 40, 100]))
            out = run(item)
            self.assertIn(out["priority"], ("P1", "P3"))
            self.assertNotEqual(out["priority"], "P0")

    def test_priority_module_never_sets_the_confirmation_fields(self):
        import ast
        tree = ast.parse((ROOT / "collector" / "priority.py").read_text(encoding="utf-8"))
        names = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        self.assertNotIn("independentConfirmation", names)
        self.assertNotIn("confirmationSources", names)


class RulesVersionTest(unittest.TestCase):
    def test_priority_table_shape(self):
        self.assertEqual([r["order"] for r in rt.PRIORITY_RULES], list(range(1, 16)))
        self.assertEqual([r["id"] for r in rt.PRIORITY_RULES],
                         ["R-KEV-RANSOM", "R-WATCH-RANSOM-CONFIRMED", "R-COMPANY-VERIFY", "R-WATCH-RANSOM-CONFIRMED",
                          "R-KEV", "R-EXPLOITED-AUTH", "R-WATCH-HIT", "R-WATCH-VULN", "R-UNVERIFIED", "R-EPSS-HIGH",
                          "R-CVSS-EDGE", "R-TVN-CRITICAL", "R-OT-ADVISORY", "R-TW-RANSOM-CONTEXT", "R-RESEARCH"])
        self.assertEqual([r["priority"] for r in rt.PRIORITY_RULES],
                         ["P0", "P0", "P1", "P0", "P1", "P1", "P1", "P2", "P3", "P2", "P2", "P2", "P2", "P2", "P3"])
        # 優先序規則用的兩個門檻(`PARAMS` 的完整 9 項由 test_rules_golden.ParamsTest 保護)
        self.assertEqual({k: rt.PARAMS[k] for k in ("epssHigh", "cvssCritical")}, {"epssHigh": 0.5, "cvssCritical": 9.0})


def vuln_item(title, sourceKey="news_bleeping", **extra):
    return news_item(title, sourceKey=sourceKey, **extra)


class VulnerabilityAndResearchTest(unittest.TestCase):
    """§6.5 #7~#14 與保底(AC-R15~R25、R28、R31~R34;決議 D-1。R27 屬 §6.5 #5,在 KevTest)。"""

    def test_ac_r15_and_r31_epss_boundary(self):
        for epss, expected in ((0.6, "R-EPSS-HIGH"), (0.5, "R-EPSS-HIGH"), (0.49, "R-RESEARCH"), (1.0, "R-EPSS-HIGH"),
                               (0, "R-RESEARCH"), (None, "R-RESEARCH")):
            with self.subTest(epss=epss):
                out = run(vuln_item("Some product update", epss=epss))
                self.assertEqual(out["confidence"], "credible")
                self.assertEqual(out["priorityRule"], expected)
        self.assertEqual(run(vuln_item("Some product update", epss=0.6))["priority"], "P2")

    def test_ac_r16_unverified_comes_before_epss(self):                    # 決議 D-1
        out = run(vuln_item("Some product update", url="", summary="short", epss=0.9))
        self.assertEqual((out["confidence"], out["priority"], out["priorityRule"]), ("unverified", "P3", "R-UNVERIFIED"))
        out = run(leak_item("Acme Parts", epss=0.9))
        self.assertEqual(out["priorityRule"], "R-UNVERIFIED")

    def test_ac_r17_and_r32_cvss_edge_boundary(self):
        edge = "SSL VPN flaw CVE-2025-1001"
        for cvss, title, expected in ((9.5, edge, "R-CVSS-EDGE"), (9.0, edge, "R-CVSS-EDGE"), (8.9, edge, "R-RESEARCH"),
                                      (9.0, "Printer driver flaw CVE-2025-1002", "R-RESEARCH"),
                                      (10, "Firewall flaw CVE-2025-1003", "R-CVSS-EDGE")):
            with self.subTest(cvss=cvss, title=title):
                out = run(vuln_item(title, cvss=cvss))
                self.assertEqual(out["priorityRule"], expected)
        self.assertEqual(run(vuln_item(edge, cvss=9.5))["priority"], "P2")

    def test_the_edge_keywords_are_read_from_title_summary_and_assets(self):
        for field in ("title", "summary", "assets"):
            item = vuln_item("Printer driver flaw CVE-2025-1004", cvss=9.5)
            item[field] = item[field] + " SSL VPN"
            self.assertEqual(run(item)["priorityRule"], "R-CVSS-EDGE", field)
        item = vuln_item("Printer driver flaw CVE-2025-1004", cvss=9.5)
        item["url"] = "https://vpn.example/a"
        self.assertEqual(run(item)["priorityRule"], "R-RESEARCH")           # 網址不算內文

    def test_ac_r18_r19_and_r33_tvn_critical(self):
        zh = "某廠牌設備存在重大漏洞 CVE-2025-2001"
        for cvss, expected in ((9.1, "R-TVN-CRITICAL"), (9.0, "R-TVN-CRITICAL"), (8.9, "R-RESEARCH"), (7.0, "R-RESEARCH")):
            with self.subTest(cvss=cvss):
                out = run(vuln_item(zh, sourceKey="twcert", cvss=cvss))
                self.assertEqual(out["priorityRule"], expected)
                self.assertEqual(out["confidence"], "confirmed")
        self.assertEqual(run(vuln_item(zh, sourceKey="twcert", cvss=9.1))["priority"], "P2")
        # 非 twcert 來源、或非漏洞公告都不是
        self.assertEqual(run(vuln_item(zh, sourceKey="cisa_ics", cvss=9.5))["priorityRule"], "R-RESEARCH")
        self.assertEqual(run(vuln_item("某公司發表年報", sourceKey="twcert", cvss=9.5))["priorityRule"], "R-RESEARCH")

    def test_ac_r20_and_r34_ot_advisory(self):
        ics = "SCADA controller advisory for several vendors"
        for tier, expected in ((1, "R-OT-ADVISORY"), (2, "R-OT-ADVISORY"), (3, "R-RESEARCH"), (4, "R-OT-ADVISORY"),
                               (5, "R-RESEARCH"), (6, "R-RESEARCH"), (True, "R-RESEARCH"), ("4", "R-RESEARCH"),
                               (None, "R-RESEARCH")):
            with self.subTest(tier=tier):
                out = run(vuln_item(ics, sourceKey="cisa_ics", tier=tier))
                self.assertEqual(out["confidence"], "confirmed")
                self.assertIn("ot", out["tags"])
                self.assertEqual(out["priorityRule"], expected)
        out = run(vuln_item(ics, sourceKey="research_dragos", tier=4))
        self.assertEqual((out["confidence"], out["priority"], out["priorityRule"]), ("credible", "P3", "R-RESEARCH"))
        self.assertEqual(run(vuln_item("Windows update notes", sourceKey="cisa_ics", tier=1))["priorityRule"], "R-RESEARCH")

    def test_ac_r21_reprinted_guidance_is_not_taiwan_content(self):
        item = vuln_item("CISA更新Medusa勒索軟體安全防護指引", sourceKey="twcert_news", tags=["taiwan"], sourceTags=["taiwan"])
        out = run(item)
        self.assertIn("ransom", out["tags"])
        self.assertFalse(judgment.taiwan_content(out, CTX))
        self.assertEqual((out["priority"], out["priorityRule"]), ("P3", "R-RESEARCH"))

    def test_ac_r22_and_r23_watchlist_vendor_product_vulnerabilities(self):
        out = run(vuln_item("ASUS router vulnerability CVE-2025-3001 lets attackers take over devices"))
        self.assertEqual([c["id"] for c in out["matchedCompanies"]], ["asus"])
        self.assertEqual((out["priority"], out["priorityRule"]), ("P2", "R-WATCH-VULN"))
        out = run(vuln_item("Thousands of ASUS routers hacked", summary="Attackers compromised thousands of ASUS routers."))
        self.assertIn("vuln", out["tags"])                                 # 產品層級,不算公司遭駭
        self.assertEqual(out["priorityRule"], "R-WATCH-VULN")

    def test_ac_r24_a_named_victim_is_not_downgraded_to_a_vulnerability(self):
        title = "仁寶遭駭客利用 VPN 漏洞入侵,客戶資料外洩"
        out = run(vuln_item(title))
        self.assertNotIn("vuln", out["tags"])
        self.assertEqual((out["priority"], out["priorityRule"]), ("P1", "R-WATCH-HIT"))
        again = run(judgment.strip_derived_tags(out))                      # 重判封存副本後仍成立
        self.assertEqual((again["priority"], again["priorityRule"]), ("P1", "R-WATCH-HIT"))
        self.assertNotIn("vuln", again["tags"])

    def test_ac_r25_other_research_articles(self):
        out = run(vuln_item("A deep dive into packer internals", sourceKey="research_unit42"))
        self.assertEqual((out["priority"], out["priorityRule"]), ("P3", "R-RESEARCH"))

    def test_ac_r28_taiwan_ransomware_news_without_a_watchlist_hit(self):
        out = run(vuln_item("Ransomware gang hits Taiwanese logistics firm", sourceKey="news_therecord"))
        self.assertEqual(out["matchedCompanies"], [])
        self.assertEqual((out["confidence"], out["priority"], out["priorityRule"]), ("credible", "P2", "R-TW-RANSOM-CONTEXT"))
        out = run(vuln_item("Ransomware gang hits a logistics firm in Ohio", sourceKey="news_therecord"))
        self.assertEqual(out["priorityRule"], "R-RESEARCH")

    def test_unverified_comes_after_the_watchlist_vulnerability_rule(self):
        item = vuln_item("ASUS router vulnerability CVE-2025-3002", url="", summary="short")
        out = run(item)
        self.assertEqual((out["confidence"], out["priorityRule"]), ("unverified", "R-WATCH-VULN"))


class NewRuleOrderTest(unittest.TestCase):
    def key(self, **kw):
        return rt.evaluate_priority(facts(**kw))["key"]

    def test_each_new_rule_and_what_beats_it(self):
        cases = [
            ("P2-WATCH-VULN", dict(isVuln=True, tags=["vuln"], confidence="unverified", epss=0.9, isIncident=True)),
            ("P3-UNVERIFIED", dict(confidence="unverified", epss=0.9, cvss=9.5, edgeKeywordHit=True, matchedCompanies=[])),
            ("P2-EPSS-HIGH", dict(confidence="credible", epss=0.5, cvss=9.5, edgeKeywordHit=True, matchedCompanies=[])),
            ("P2-CVSS-EDGE", dict(confidence="credible", cvss=9.0, edgeKeywordHit=True, matchedCompanies=[],
                                  sourceKey="twcert", isVuln=True, tags=["ot", "ransom"], tier=1)),
            ("P2-TVN-CRITICAL", dict(confidence="confirmed", sourceKey="twcert", isVuln=True, cvss=9.0, matchedCompanies=[],
                                     tags=["ot", "ransom"], tier=1, taiwanContent=True)),
            ("P2-OT-ADVISORY", dict(confidence="confirmed", tags=["ot", "ransom"], tier=2, matchedCompanies=[],
                                    taiwanContent=True)),
            ("P2-TW-RANSOM", dict(confidence="credible", tags=["ransom"], taiwanContent=True, matchedCompanies=[])),
            ("P3-RESEARCH", dict(confidence="credible", matchedCompanies=[])),
        ]
        for expected, kw in cases:
            with self.subTest(expected=expected):
                self.assertEqual(self.key(**kw), expected)

    def test_the_p1_rules_still_come_first(self):
        self.assertEqual(self.key(isIncident=True, epss=0.9, cvss=9.5, edgeKeywordHit=True), "P1-WATCH-HIT")
        self.assertEqual(self.key(tags=["kev"], kevRansom=False, isVuln=True, epss=0.9), "P1-KEV")
        self.assertEqual(self.key(tags=["exploited"], confidence="unverified"), "P1-EXPLOITED")

    def test_thresholds_come_from_params(self):
        item = facts(confidence="credible", matchedCompanies=[], epss=0.3, cvss=7.0, edgeKeywordHit=True)
        self.assertEqual(rt.evaluate_priority(item)["key"], "P3-RESEARCH")
        loose = {"epssHigh": 0.3, "cvssCritical": 7.0}
        self.assertEqual(rt.evaluate_priority(item, params=loose)["key"], "P2-EPSS-HIGH")
        item["epss"] = 0.1
        self.assertEqual(rt.evaluate_priority(item, params=loose)["key"], "P2-CVSS-EDGE")

    def test_numbers_must_be_real_numbers(self):
        for weird in ("0.9", "9.5", True, None, float("nan"), float("inf"), [0.9], {"v": 1}):
            with self.subTest(weird=weird):
                self.assertEqual(self.key(confidence="credible", matchedCompanies=[], epss=weird), "P3-RESEARCH")
                self.assertEqual(self.key(confidence="credible", matchedCompanies=[], cvss=weird, edgeKeywordHit=True,
                                          sourceKey="twcert", isVuln=True), "P3-RESEARCH")
        self.assertEqual(self.key(confidence="credible", matchedCompanies=[], epss=1), "P2-EPSS-HIGH")

    def test_an_invalid_number_never_meets_any_threshold(self):
        zero = {"epssHigh": 0, "cvssCritical": 0}
        for weird in ("0.9", "9.5", True, False, None, float("nan"), float("inf"), float("-inf"), [0], {}):
            with self.subTest(weird=weird):
                item = facts(confidence="credible", matchedCompanies=[], epss=weird, cvss=weird, edgeKeywordHit=True,
                             sourceKey="twcert", isVuln=True)
                self.assertEqual(rt.evaluate_priority(item, params=zero)["key"], "P3-RESEARCH")
        good = facts(confidence="credible", matchedCompanies=[], epss=0)
        self.assertEqual(rt.evaluate_priority(good, params=zero)["key"], "P2-EPSS-HIGH")      # 0 是真的數字,達到門檻 0

    def test_tier_must_be_an_integer(self):
        for tier in (4.0, 2.0, 1.0, "4", True, None, [4], (4,)):
            self.assertEqual(self.key(confidence="confirmed", tags=["ot"], matchedCompanies=[], tier=tier),
                             "P3-RESEARCH", tier)

    def test_the_tw_ransom_rule_accepts_sectors_or_taiwan_content_and_needs_ransomish(self):
        base_kw = dict(confidence="credible", matchedCompanies=[])
        self.assertEqual(self.key(**base_kw, tags=["leak"], sectors=["g1"]), "P2-TW-RANSOM")
        self.assertEqual(self.key(**base_kw, tags=["ransom"], sectors=["g1"]), "P2-TW-RANSOM")
        self.assertEqual(self.key(**base_kw, tags=[], sectors=["g1"], taiwanContent=True), "P3-RESEARCH")
        self.assertEqual(self.key(**base_kw, tags=["ransom"], sectors=[]), "P3-RESEARCH")
        self.assertEqual(self.key(**base_kw, tags=["ransom"], sectors=None), "P3-RESEARCH")


if __name__ == "__main__":
    unittest.main()
