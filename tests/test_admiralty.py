"""Admiralty 評鑑兩軸(SPEC §6.4;INV-05、INV-10、INV-11;AC-A01~A16、AC-R27。AC-A17 屬 `assessment`,在第 13 張)。"""
import inspect
import json
import random
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import admiralty, judgment as jd, rules_table  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

WL = Watchlist.load()
CTX = jd.JudgmentContext(WL, Ledger({}))
CJK = re.compile(r"[一-鿿]")


def ledger_of(manual=None, auto=None):
    return Ledger.from_data({"schemaVersion": 1, "sources": manual or {}}, {"schemaVersion": 1, "sources": auto or {}})


def base(**kw):
    item = {"id": "x1", "title": "A neutral headline", "summary": "A sufficiently long neutral summary",
            "url": "https://example.com/a", "assets": "", "tags": [], "sourceKey": "news_bleeping", "tier": 6}
    item.update(kw)
    return item


def rated(item, ledger=None):
    """依流程:先判標籤與歸屬,再評鑑。"""
    ctx = CTX if ledger is None else jd.JudgmentContext(WL, ledger)
    return admiralty.rate(jd.judge_tags(item, ctx), ctx)


def leak(victim="Acme Parts", summary="Acme Parts operates plants in China.", **kw):
    item = base(title=f"{victim} — claimed by qilin", summary=summary, tags=["darkweb", "ransom", "leak"],
                sourceKey="ransomware_live", tier=5, victimName=victim, group="qilin", victimCountry="TW")
    item.update(kw)
    return item


# 書面理由全文(輸出契約:前端與稽核直接顯示)。任何字樣變動都必須同步改這裡。
REL_REASONS = {
    1: ('官方政府/CERT/國家級漏洞資料庫',
        'Official government / CERT / national vuln database'),
    2: ('原廠官方通告(商業利益已權衡)',
        'Vendor official advisory (commercial interest weighed)'),
    3: ('具方法論與長期準確紀錄之研究機構',
        'Researcher / org with methodology and multi-year track record'),
    4: ('編輯標準完善之資安專業媒體',
        'Security media with strong editorial standards'),
    5: ('一般媒體或經聚合器之二手轉載',
        'General media / second-hand via aggregator'),
    6: ('機器/平台來源:方法透明可重現(authenticity)、已知誤報率(competency)、變更有公告(trustworthiness)',
        'Machine/platform source: reproducible method (authenticity), known FP rate (competency), changes announced (trustworthiness)'),
    7: ('聚合犯罪集團 leak site 宣稱——主張源頭本質不可靠',
        'Aggregates criminal leak-site claims — origin inherently unreliable'),
    8: ('來源類型未分級,依 OSINT 紀律保守起評',
        'Ungraded source type; conservative default per OSINT discipline'),
}
CRED_REASONS = {
    1: ('已由受害者聲明、主管/執法機關公告或非同溯源之獨立報導確認(人工確認清單,附證據連結)',
        'Independently confirmed by victim statement, regulator/law-enforcement notice or non-circular independent reporting (analyst confirmation ledger, evidence linked)'),
    2: ('國別矛盾:來源標示受害者在臺灣,內文卻明寫中國企業,無臺灣關鍵字、未命中監控名單、亦無獨立確認——與既有資訊矛盾,逕行排除;雙聚合器佐證亦不改變',
        'Country conflict: the source tags the victim as Taiwan but the text names a China-based company, with no Taiwan keyword, no watchlist match and no independent confirmation — contradicts known information and is excluded; corroboration by two trackers does not change this'),
    3: ('KEV 收錄門檻即要求原廠確認+多方獨立遙測證實在野利用(非循環轉載)',
        'KEV listing requires vendor confirmation plus independent telemetry — truly independent, not circular'),
    4: ('ENISA EUVD 依獨立證據確認遭利用',
        'ENISA EUVD confirmed exploited on independent evidence'),
    5: ('未經獨立證實,但為第一手官方文件:自洽且與既有資訊一致(2 不需佐證)',
        'Unconfirmed but primary official document: self-consistent and consistent with known info (2 needs no corroboration)'),
    6: ('leak-site 宣稱已由受害者聲明或其他獨立來源確認;非同源鏡像或循環轉載',
        'Leak-site claim independently confirmed by victim statement or another independent source; not a mirror or circular report'),
    7: ('雙聚合器僅證實「確有此貼文」,兩者同溯源自集團原始貼文——有佐證但未達獨立確認,落 3',
        "Two trackers only confirm the post exists; both trace to the gang's original post — corroborated but not independently confirmed, hence 3"),
    8: ('未經證實之單一宣稱;犯罪來源具欺騙動機(MISP g 值風險),且無其他資訊可供比對——存疑',
        "Unconfirmed single claim; criminal source has deception incentive (MISP 'g' risk) and nothing else to compare against — doubtful"),
    9: ('機器來源:採集方法透明但誤報率非零;僅供偵測比對,不代表特定組織已遭入侵;對指標之「解讀」屬另一則資訊須另評',
        'Machine source: transparent collection but non-zero FP rate; for detection matching only, does not imply compromise; any interpretation is a separate info item'),
    10: ('2 個來源出現,惟自動化無法排除循環報導(同源轉載),未達獨立確認——落 3 不得評 1',
        'Seen in 2 feeds, but automation cannot rule out circular reporting — not independent confirmation, capped at 3'),
    11: ('未經獨立證實;內容合理且與主題既有資訊部分相符——評分屬暫時性,待升降級',
        'Not independently confirmed; plausible and partially consistent with known info — provisional rating'),
}


class ReasonTextTest(unittest.TestCase):
    REL_KEYS = {1: "cisa_kev", 2: "psirt_msrc", 3: "research_x", 4: "news_bleeping", 5: "news_csn", 6: "threatfox",
                7: "ransomlook", 8: "unlisted"}

    def test_source_reliability_reasons_are_exact(self):
        for order, key in self.REL_KEYS.items():
            self.assertEqual(admiralty.source_reliability(key, Ledger({}))[1:], REL_REASONS[order], order)

    def test_credibility_reasons_are_exact(self):
        items = {1: base(independentConfirmation=True), 2: base(victimCountry="TW", summary="in china"),
                 3: base(tags=["kev"]), 4: base(tags=["exploited"]), 5: base(sourceKey="nvd"),
                 6: base(tags=["darkweb"], independentConfirmation=True), 7: base(tags=["darkweb"], corroboration=2),
                 8: base(tags=["darkweb"]), 9: base(sourceKey="otx"), 10: base(corroboration=2), 11: base()}
        for order, item in items.items():
            basis = admiralty.rate(item, CTX)["admiraltyBasis"]
            self.assertEqual((basis["credZh"], basis["credEn"]), CRED_REASONS[order], order)


class ShortCircuitTest(unittest.TestCase):
    def test_ac_a01_no_url_and_short_summary_is_f6(self):
        out = rated(base(url="", summary="short"))
        self.assertEqual((out["admiralty"], out["confidence"]), ("F6", "unverified"))
        self.assertEqual(out["admiraltyBasis"], {
            "rel": "F", "relZh": "無法取得來源紀錄或來歷", "relEn": "Source origin/history cannot be established",
            "cred": 6, "credZh": "資料不足,無任何可驗證要素——依規則不推論、標 F6",
            "credEn": "Insufficient data, no verifiable element — rated F6 per rules, no inference made"})

    def test_boundaries(self):
        self.assertEqual(rated(base(url="", summary="123456789"))["admiralty"], "F6")           # 9 字
        self.assertNotEqual(rated(base(url="", summary="1234567890"))["admiralty"], "F6")       # 10 字
        self.assertNotEqual(rated(base(url="https://x.example/a", summary=""))["admiralty"], "F6")
        self.assertEqual(rated(base(url="   ", summary=" " * 20))["admiralty"], "F6")           # 只有空白
        self.assertEqual(rated(base(url="  ", summary="  123456789  "))["admiralty"], "F6")      # 去頭尾空白後 9 字
        self.assertNotEqual(rated(base(url="  ", summary="  1234567890  "))["admiralty"], "F6")

    def test_odd_types_count_as_missing(self):
        for url, summary in ((None, None), (123, ["x" * 50]), ({}, 5), (True, False)):
            with self.subTest(url=url, summary=summary):
                item = base()
                item["url"], item["summary"] = url, summary
                self.assertEqual(admiralty.rate(item, CTX)["admiralty"], "F6")

    def test_f6_ignores_kev_and_the_ledger(self):
        led = ledger_of({"cisa_kev": {"manual_reliability": "B", "manual_basis": "x"}})
        out = rated(base(url="", summary="", tags=["kev"], sourceKey="cisa_kev"), led)
        self.assertEqual((out["admiralty"], out["admiraltyBasis"]["rel"]), ("F6", "F"))

    def test_the_short_circuit_helper(self):
        self.assertTrue(admiralty.is_short_circuit({}))
        self.assertFalse(admiralty.is_short_circuit({"url": "https://x"}))
        self.assertFalse(admiralty.is_short_circuit({"summary": "x" * 10}))


EXPECTED_REL = {
    "A": ["cisa_kev", "twcert", "cisa_ics", "cert_jpcert", "cert_certeu", "cert_enisa", "cert_nukib", "nvd", "euvd"],
    "B": ["psirt_msrc", "psirt_anything", "research_unit42", "research_x", "news_bleeping", "news_therecord",
          "news_securityweek", "news_hackernews", "news_databreaches", "ot_securityweek", "ot_darkreading",
          "threatfox", "otx"],
    "C": ["news_csn", "news_reuters", "ot_industrialcyber", "twcert_news", "brand_new_source", "", "NEWS_BLEEPING",
          "psirt", "xpsirt_a", "research", "xresearch_a", "osv", "epss"],
    "D": ["ransomware_live", "ransomlook"],
}


class SourceReliabilityTest(unittest.TestCase):
    def test_every_source_gets_the_spec_grade(self):
        for grade, keys in EXPECTED_REL.items():
            for key in keys:
                with self.subTest(key=key):
                    self.assertEqual(admiralty.source_reliability(key, Ledger({}))[0], grade)

    def test_non_string_keys_are_ungraded(self):
        for key in (None, 5, ["cisa_kev"], {"a": 1}, True):
            with self.subTest(key=key):
                self.assertEqual(admiralty.source_reliability(key, Ledger({}))[0], "C")
        self.assertEqual(admiralty.rate(base(sourceKey=None), CTX)["admiraltyBasis"]["rel"], "C")
        self.assertEqual(admiralty.rate(base(sourceKey=["cisa_kev"]), CTX)["admiraltyBasis"]["rel"], "C")

    def test_each_row_has_its_own_distinct_written_reason(self):
        reps = {1: "cisa_kev", 2: "psirt_msrc", 3: "research_x", 4: "news_bleeping", 5: "news_csn", 6: "threatfox",
                7: "ransomlook", 8: "unlisted"}
        phrases = {1: ("官方政府", "Official government"), 2: ("原廠官方通告", "Vendor official advisory"),
                   3: ("研究機構", "Researcher"), 4: ("專業媒體", "Security media"), 5: ("二手轉載", "second-hand"),
                   6: ("機器/平台來源", "Machine/platform source"), 7: ("本質不可靠", "inherently unreliable"),
                   8: ("保守起評", "conservative default")}
        seen = set()
        for order, key in reps.items():
            zh, en = admiralty.source_reliability(key, Ledger({}))[1:]
            self.assertIn(phrases[order][0], zh, order)
            self.assertIn(phrases[order][1], en, order)
            seen.add((zh, en))
        self.assertEqual(len(seen), 8)

    def test_the_row_order_decides_overlaps(self):
        self.assertEqual(admiralty.reliability_row("cisa_kev"), (1, "A"))
        self.assertEqual(admiralty.reliability_row("twcert_news"), (5, "C"))      # 與 twcert 分列(AC-A04)
        self.assertEqual(admiralty.reliability_row("psirt_x")[0], 2)
        self.assertEqual(admiralty.reliability_row("research_x")[0], 3)
        self.assertEqual(admiralty.reliability_row("anything")[0], 8)
        self.assertEqual(admiralty.reliability_row(None), (8, "C"))

    def test_reliability_is_independent_of_the_content(self):
        rng = random.Random(3)
        for key in ("cisa_kev", "news_csn", "ransomware_live", "unlisted", "psirt_x"):
            expected = admiralty.reliability_row(key)
            for _ in range(60):
                item = base(sourceKey=key, tags=rng.sample(["kev", "darkweb", "exploited", "vuln", "ransom"], rng.randint(0, 4)),
                            corroboration=rng.choice([1, 2, 3]), title=rng.choice(["x", "in China Taiwan", "KEV"]),
                            victimCountry=rng.choice(["TW", None]), matchedCompanies=rng.choice([[], [{"id": "c"}]]),
                            independentConfirmation=rng.choice([True, False]))
                out = admiralty.rate(item, CTX)
                self.assertEqual(out["admiraltyBasis"]["rel"], expected[1])


class SpecCasesTest(unittest.TestCase):
    def test_ac_a02_kev(self):
        out = rated(base(sourceKey="cisa_kev", tags=["kev", "vuln"]))
        self.assertEqual((out["admiralty"], out["confidence"]), ("A1", "confirmed"))

    def test_ac_a03_twcert_advisory(self):
        out = rated(base(sourceKey="twcert", tags=["vuln"]))
        self.assertEqual((out["admiralty"], out["confidence"]), ("A2", "confirmed"))

    def test_ac_a04_twcert_news_is_graded_apart(self):
        out = rated(base(sourceKey="twcert_news"))
        self.assertEqual((out["admiraltyBasis"]["rel"], out["admiralty"]), ("C", "C3"))

    def test_ac_a05_trade_media_single_source(self):
        out = rated(base(sourceKey="news_bleeping"))
        self.assertEqual((out["admiralty"], out["confidence"]), ("B3", "credible"))

    def test_ac_a06_second_hand_reprint(self):
        self.assertEqual(rated(base(sourceKey="news_reuters"))["admiraltyBasis"]["rel"], "C")

    def test_ac_a07_two_outlets_still_three(self):
        out = rated(base(corroboration=2))
        self.assertEqual((out["admiralty"], out["admiraltyBasis"]["cred"]), ("B3", 3))
        self.assertIn("2 個來源", out["admiraltyBasis"]["credZh"])
        self.assertIn("Seen in 2 feeds", out["admiraltyBasis"]["credEn"])
        self.assertIn("3 個來源", rated(base(corroboration=3))["admiraltyBasis"]["credZh"])
        self.assertIn("Seen in 3 feeds", rated(base(corroboration=3))["admiraltyBasis"]["credEn"])
        self.assertNotIn("個來源", rated(base(corroboration=1))["admiraltyBasis"]["credZh"])

    def test_ac_a08_machine_feeds(self):
        for key in ("threatfox", "otx"):
            out = rated(base(sourceKey=key, tags=["ioc"]))
            self.assertEqual((out["admiralty"], out["confidence"]), ("B3", "credible"), key)

    def test_exploited_euvd(self):  # AC-R27
        out = rated(base(sourceKey="euvd", tags=["exploited", "vuln"]))
        self.assertEqual((out["admiralty"], out["confidence"]), ("A1", "confirmed"))

    def test_psirt_needs_the_underscore(self):
        self.assertEqual(rated(base(sourceKey="psirt_x"))["admiraltyBasis"]["cred"], 2)
        for key in ("psirtx", "psirt", "xpsirt_x"):
            self.assertEqual(rated(base(sourceKey=key))["admiraltyBasis"]["cred"], 3, key)

    def test_unhashable_tag_entries_are_ignored_not_fatal(self):
        out = admiralty.rate(base(tags=[["kev"], {"a": 1}, "kev"], sourceKey="cisa_kev"), CTX)
        self.assertEqual(out["admiralty"], "A1")
        out = admiralty.rate(base(tags=[["kev"], {"a": 1}]), CTX)
        self.assertEqual(out["admiraltyBasis"]["cred"], 3)

    def test_psirt_and_official_without_kev_are_two(self):
        for key in ("psirt_msrc", "cert_jpcert", "nvd", "cisa_ics"):
            self.assertEqual(rated(base(sourceKey=key))["admiraltyBasis"]["cred"], 2, key)
        self.assertEqual(rated(base(sourceKey="research_x"))["admiraltyBasis"]["cred"], 3)   # research_ 不是第一手官方

    def test_leak_site_grades(self):
        single = rated(leak(victimCountry=None))
        self.assertEqual((single["admiralty"], single["confidence"]), ("D4", "unverified"))
        self.assertEqual(rated(leak(victimCountry=None, corroboration=2))["admiralty"], "D3")
        self.assertEqual(rated(leak(victimCountry=None, sourceKey="ransomlook"))["admiralty"], "D4")
        self.assertEqual(rated(leak(victimCountry=None, independentConfirmation=True))["admiralty"], "D1")

    def test_independent_confirmation_lifts_non_darkweb_items(self):
        out = rated(base(independentConfirmation=True))
        self.assertEqual((out["admiralty"], out["confidence"]), ("B1", "confirmed"))
        self.assertIn("人工確認清單", out["admiraltyBasis"]["credZh"])
        for flag in (False, None, "true", 1, "yes"):
            self.assertEqual(rated(base(independentConfirmation=flag))["admiraltyBasis"]["cred"], 3, flag)


class LedgerTest(unittest.TestCase):
    def test_ac_a09_manual_override_with_basis(self):
        led = ledger_of({"news_csn": {"manual_reliability": "B", "manual_basis": "三年來無誤報"}})
        out = rated(base(sourceKey="news_csn"), led)
        basis = out["admiraltyBasis"]
        self.assertEqual((out["admiralty"], basis["rel"]), ("B3", "B"))
        self.assertEqual(basis["relZh"], "經人工覆核調整(依據保存在私有的來源帳)")
        self.assertEqual(basis["relEn"], "Adjusted after analyst review (basis kept in the private source ledger)")
        self.assertNotIn("三年來無誤報", json.dumps(out, ensure_ascii=False), "分析師填的依據不進公開輸出(R-6)")

    def test_manual_override_needs_grade_and_basis_and_never_touches_grade_a(self):
        for entry in ({"manual_reliability": "B"}, {"manual_basis": "x"}, {"manual_reliability": "B", "manual_basis": "  "},
                      {"manual_reliability": "Z", "manual_basis": "x"}):
            with self.subTest(entry=entry):
                out = rated(base(sourceKey="news_csn"), ledger_of({"news_csn": entry}))
                self.assertEqual(out["admiraltyBasis"]["rel"], "C")
        out = rated(base(sourceKey="cisa_kev", tags=["kev"]), ledger_of({"cisa_kev": {"manual_reliability": "F", "manual_basis": "x"}}))
        self.assertEqual(out["admiralty"], "A1")
        self.assertNotIn("歷史帳", out["admiraltyBasis"]["relZh"])

    def test_ac_a10_high_availability_never_changes_the_grade(self):
        led = ledger_of(auto={"news_csn": {"runs_observed": 99999, "confirmed_claims": 500}})
        out = rated(base(sourceKey="news_csn"), led)
        basis = out["admiraltyBasis"]
        self.assertEqual(basis["rel"], "C")
        plain = rated(base(sourceKey="news_csn"))["admiraltyBasis"]
        self.assertEqual(basis, plain, "有帳沒有人工覆蓋:公開的理由與沒有帳時完全相同(R-6:帳的數值不公開)")
        text = json.dumps(out, ensure_ascii=False)
        for leaked in ("99999", "500", "歷史帳", "ledger"):
            self.assertNotIn(leaked, text)

    def test_ac_a12_effective_confirmations_combine_both_files(self):
        led = ledger_of({"news_csn": {"confirmed_claims_adjustment": -1, "contradicted_claims": 2}},
                        {"news_csn": {"runs_observed": 7, "confirmed_claims": 5}})
        record = led.get("news_csn")
        self.assertEqual((record.runs_observed, record.effective_confirmed, record.contradicted_claims), (7, 4, 2))
        plain = rated(base(sourceKey="news_csn"))["admiraltyBasis"]
        self.assertEqual(rated(base(sourceKey="news_csn"), led)["admiraltyBasis"], plain, "帳的數值不進公開的理由(R-6)")
        # 欄位歸屬嚴格:自動檔裡的人工欄位、手動檔裡的自動欄位都不生效
        led = ledger_of({"news_csn": {"runs_observed": 50, "confirmed_claims": 50}},
                        {"news_csn": {"manual_reliability": "A", "manual_basis": "x"}})
        record = led.get("news_csn")
        self.assertEqual((record.runs_observed, record.confirmed_claims, record.has_manual_override), (0, 0, False))
        self.assertEqual(rated(base(sourceKey="news_csn"), led)["admiraltyBasis"], plain)

    def test_the_ledger_changes_only_the_reliability_axis(self):
        item = base(sourceKey="news_csn", corroboration=2)
        plain = rated(item)["admiraltyBasis"]
        led = ledger_of({"news_csn": {"manual_reliability": "A", "manual_basis": "x"}})
        manual = rated(item, led)["admiraltyBasis"]
        self.assertEqual((plain["cred"], plain["credZh"], plain["credEn"]), (manual["cred"], manual["credZh"], manual["credEn"]))
        self.assertNotEqual(plain["rel"], manual["rel"])


class CountryConflictTest(unittest.TestCase):
    def test_ac_a13_country_conflict_is_five(self):
        out = rated(leak())
        self.assertEqual((out["admiralty"], out["confidence"]), ("D5", "unverified"))
        self.assertNotIn("taiwan", out["tags"])
        self.assertEqual(out["matchedCompanies"], [])
        basis = out["admiraltyBasis"]
        self.assertIn("國別矛盾", basis["credZh"])
        self.assertIn("Country conflict", basis["credEn"])
        self.assertEqual(basis["cred"], 5)

    def test_every_china_marker_triggers_it(self):
        for marker in jd.CHINA_MARKERS:
            with self.subTest(marker=marker):
                self.assertEqual(rated(leak(summary=f"The firm is {marker.upper()} operator."))["admiralty"], "D5")

    def test_the_marker_may_sit_in_any_text_field(self):
        self.assertEqual(rated(leak(summary="plain", assets="HQ in China"))["admiralty"], "D5")
        self.assertEqual(rated(leak(summary="plain", title="Acme Parts in China — claimed by qilin"))["admiralty"], "D5")

    def test_ac_a14_watchlist_hit_is_not_a_conflict(self):
        out = rated(leak("Quanta Computer", "Quanta Computer also has plants in China."))
        self.assertTrue(out["matchedCompanies"])
        self.assertEqual(out["admiralty"], "D4")
        self.assertIn("taiwan", out["tags"])

    def test_ac_a15_independent_confirmation_wins(self):
        out = rated(leak(independentConfirmation=True))
        self.assertEqual((out["admiralty"], out["confidence"]), ("D1", "confirmed"))
        out = rated(base(victimCountry="TW", summary="Plant in China, no other", independentConfirmation=True))
        self.assertEqual(out["admiraltyBasis"]["cred"], 1)

    def test_ac_a16_two_trackers_do_not_rescue_it(self):
        self.assertEqual(rated(leak(corroboration=2))["admiralty"], "D5")

    def test_each_missing_condition_removes_the_conflict(self):
        self.assertEqual(rated(leak(victimCountry="US"))["admiralty"], "D4")
        self.assertEqual(rated(leak(victimCountry=None))["admiralty"], "D4")
        self.assertEqual(rated(leak(victimCountry="tw"))["admiralty"], "D4")                       # 大小寫敏感
        self.assertEqual(rated(leak(summary="Acme Parts is a maker."))["admiralty"], "D4")        # 沒有中國字樣
        self.assertEqual(rated(leak(summary="Acme Parts has plants in China and Taiwan."))["admiralty"], "D4")
        self.assertEqual(rated(leak(summary="Acme Parts has plants in China, 台灣廠"))["admiralty"], "D4")

    def test_it_beats_kev_and_exploited(self):
        for tags in (["kev"], ["exploited"], ["darkweb", "kev"]):
            item = base(tags=tags, victimCountry="TW", summary="A vendor based in China selling widgets")
            self.assertEqual(rated(item)["admiraltyBasis"]["cred"], 5, tags)

    def test_a_precomputed_match_disables_it(self):
        item = base(victimCountry="TW", summary="Firm in China", matchedCompanies=[{"id": "x"}])
        self.assertEqual(admiralty.rate(item, CTX)["admiraltyBasis"]["cred"], 3)
        item["matchedCompanies"] = []
        self.assertEqual(admiralty.rate(item, CTX)["admiraltyBasis"]["cred"], 5)

    def test_taiwan_relevance_uses_the_same_conflict_definition(self):
        self.assertFalse(jd.country_conflict("US", True, False))
        self.assertFalse(jd.country_conflict("TW", False, False))
        self.assertFalse(jd.country_conflict("TW", True, True))
        self.assertTrue(jd.country_conflict("TW", True, False))
        self.assertTrue(jd.country_conflict("TW", 1, 0))
        self.assertFalse(jd.country_tw(leak(), jd.item_text(leak()), CTX))
        self.assertTrue(jd.country_tw(leak(summary="plain"), "plain", CTX))


class CredibilityOrderTest(unittest.TestCase):
    def cred(self, item, china=False, tw=False):
        return admiralty.credibility_row(item, china, tw)

    def test_each_row_and_its_neighbour(self):
        cases = [
            (1, 1, base(independentConfirmation=True)),
            (2, 5, base(victimCountry="TW"), True, False),
            (3, 1, base(tags=["kev"])),
            (4, 1, base(tags=["exploited"])),
            (5, 2, base(sourceKey="cert_enisa")),
            (6, 1, base(tags=["darkweb"], independentConfirmation=True)),
            (7, 3, base(tags=["darkweb"], corroboration=2)),
            (8, 4, base(tags=["darkweb"])),
            (9, 3, base(sourceKey="otx")),
            (10, 3, base(corroboration=2)),
            (11, 3, base()),
        ]
        for order, cred, item, *flags in cases:
            with self.subTest(order=order):
                self.assertEqual(self.cred(item, *flags), (order, cred))

    def test_precedence(self):
        both = base(tags=["kev", "exploited", "darkweb"], sourceKey="cisa_kev", corroboration=2)
        self.assertEqual(self.cred(both)[0], 3)                                       # kev 先於 exploited、darkweb
        self.assertEqual(self.cred(base(tags=["exploited", "darkweb"]))[0], 4)
        self.assertEqual(self.cred(base(tags=["darkweb"], sourceKey="cisa_kev"))[0], 5)    # 官方來源先於 darkweb 列
        self.assertEqual(self.cred(base(tags=["darkweb"], sourceKey="threatfox", corroboration=2))[0], 7)
        self.assertEqual(self.cred(base(sourceKey="threatfox", corroboration=2))[0], 9)
        self.assertEqual(self.cred(base(independentConfirmation=True, tags=["kev"]))[0], 1)
        self.assertEqual(self.cred(base(tags=["darkweb", "kev"], independentConfirmation=True))[0], 3)

    def test_conflict_needs_every_condition(self):
        item = base(victimCountry="TW")
        self.assertEqual(self.cred(item, True, False)[0], 2)
        self.assertEqual(self.cred(item, False, False)[0], 11)
        self.assertEqual(self.cred(item, True, True)[0], 11)
        self.assertEqual(self.cred(dict(item, victimCountry="CN"), True, False)[0], 11)
        self.assertEqual(self.cred(dict(item, matchedCompanies=[{"id": "x"}]), True, False)[0], 11)
        self.assertEqual(self.cred(dict(item, independentConfirmation=True), True, False)[0], 1)

    def test_odd_inputs_never_crash(self):
        for corr in (None, "2", True, False, 0, -3, 2.0, [2], 2, 10**9):
            for tags in (None, "kev", 5, ["kev", 3, None], ("darkweb",), {"exploited"}):
                with self.subTest(corr=corr, tags=tags):
                    out = admiralty.rate(base(corroboration=corr, tags=tags, matchedCompanies=None, victimCountry=[1]), CTX)
                    self.assertIn(out["admiraltyBasis"]["cred"], range(1, 7))
        self.assertEqual(admiralty.credibility_row(base(corroboration="2", tags=["darkweb"]))[1], 4)
        self.assertEqual(admiralty.credibility_row(base(corroboration=True))[0], 11)
        self.assertEqual(admiralty.credibility_row(base(corroboration=2.0))[0], 11)
        self.assertEqual(admiralty.credibility_row(base(tags=("darkweb",), corroboration=2))[0], 7)
        self.assertEqual(admiralty.credibility_row(base(tags={"kev"}))[0], 3)

    def test_each_row_has_its_own_distinct_written_reason(self):
        phrases = {1: ("人工確認清單", "analyst confirmation"), 2: ("國別矛盾", "Country conflict"),
                   3: ("KEV 收錄門檻", "KEV listing"), 4: ("ENISA EUVD", "ENISA EUVD"),
                   5: ("第一手官方文件", "primary official document"), 6: ("受害者聲明", "Leak-site claim independently"),
                   7: ("雙聚合器", "Two trackers"), 8: ("單一宣稱", "single claim"), 9: ("機器來源", "Machine source"),
                   10: ("循環報導", "circular reporting"), 11: ("暫時性", "provisional")}
        items = {1: base(independentConfirmation=True), 2: base(victimCountry="TW", summary="in china"),
                 3: base(tags=["kev"]), 4: base(tags=["exploited"]), 5: base(sourceKey="nvd"),
                 6: base(tags=["darkweb"], independentConfirmation=True), 7: base(tags=["darkweb"], corroboration=2),
                 8: base(tags=["darkweb"]), 9: base(sourceKey="otx"), 10: base(corroboration=2), 11: base()}
        seen = set()
        for order, item in items.items():
            basis = admiralty.rate(item, CTX)["admiraltyBasis"]
            self.assertIn(phrases[order][0], basis["credZh"], order)
            self.assertIn(phrases[order][1], basis["credEn"], order)
            seen.add((basis["credZh"], basis["credEn"]))
        self.assertEqual(len(seen), 11)

    def test_credibility_is_independent_of_the_source_grade(self):
        # INV-10:換成不同可靠度的來源或加上人工覆蓋,資訊可信度與其理由都不變
        item = base()
        results = set()
        for key in ("news_bleeping", "news_csn", "twcert_news", "research_x", "unlisted", "ransomlook_x"):
            for led in (Ledger({}), ledger_of({key: {"manual_reliability": "A", "manual_basis": "x"}})):
                b = rated(dict(item, sourceKey=key), led)["admiraltyBasis"]
                results.add((b["cred"], b["credZh"], b["credEn"]))
        self.assertEqual(len(results), 1)

    def test_the_two_axes_take_separate_inputs(self):
        self.assertEqual(list(inspect.signature(admiralty.reliability_row).parameters), ["source_key"])
        self.assertEqual(list(inspect.signature(admiralty.credibility_row).parameters),
                         ["item", "text_china", "taiwan_keyword"])


def random_item(rng):
    keys = ["cisa_kev", "twcert", "twcert_news", "psirt_msrc", "research_x", "news_bleeping", "news_csn", "threatfox",
            "otx", "ransomware_live", "ransomlook", "euvd", "unlisted", "", None]
    item = base(sourceKey=rng.choice(keys), tags=rng.sample(["kev", "exploited", "darkweb", "vuln", "ransom", "ot"], rng.randint(0, 4)),
                corroboration=rng.choice([None, 1, 2, 3, "2", 0]), victimCountry=rng.choice(["TW", "US", None]),
                summary=rng.choice(["Plant in China", "plain summary text", "Taiwan and in China", "short", ""]),
                url=rng.choice(["https://e.example/a", "", None]))
    if rng.random() < 0.3:
        item["independentConfirmation"] = rng.choice([True, False])
    return item


class InvariantTest(unittest.TestCase):
    def test_inv_11_confidence_always_follows_the_credibility(self):
        rng = random.Random(11)
        seen = set()
        for _ in range(3000):
            out = admiralty.rate(jd.judge_tags(random_item(rng), CTX), CTX)
            cred = out["admiraltyBasis"]["cred"]
            seen.add(cred)
            expected = "confirmed" if cred <= 2 else "credible" if cred == 3 else "unverified"
            self.assertEqual(out["confidence"], expected)
            self.assertEqual(out["admiralty"], f"{out['admiraltyBasis']['rel']}{cred}")
        self.assertEqual(seen, {1, 2, 3, 4, 5, 6})                              # 隨機資料確實涵蓋每個等級

    def test_confidence_function_boundaries(self):
        self.assertEqual([admiralty.confidence_of(n) for n in range(1, 7)],
                         ["confirmed", "confirmed", "credible", "unverified", "unverified", "unverified"])

    def test_inv_05_corroboration_alone_never_reaches_one(self):
        rng = random.Random(5)
        checked = 0
        for _ in range(3000):
            item = random_item(rng)
            item["corroboration"] = rng.choice([2, 3, 4])
            key = item.get("sourceKey")
            raised = {"kev", "exploited"} & set(item["tags"]) or item.get("independentConfirmation") is True
            official = isinstance(key, str) and (key in admiralty.OFFICIAL or key.startswith("psirt_"))
            if raised or official or is_f6(item):
                continue
            checked += 1
            self.assertGreaterEqual(admiralty.rate(jd.judge_tags(item, CTX), CTX)["admiraltyBasis"]["cred"], 3)
        self.assertGreater(checked, 300)
        # 雙聚合器、無獨立確認、無矛盾:剛好 3
        self.assertEqual(rated(leak(victimCountry=None, corroboration=2))["admiraltyBasis"]["cred"], 3)

    def test_every_item_carries_written_reasons_for_both_axes_in_both_languages(self):
        rng = random.Random(7)
        for _ in range(500):
            out = admiralty.rate(jd.judge_tags(random_item(rng), CTX), CTX)
            basis = out["admiraltyBasis"]
            self.assertEqual(set(basis), {"rel", "relZh", "relEn", "cred", "credZh", "credEn"})
            for zh in (basis["relZh"], basis["credZh"]):
                self.assertTrue(CJK.search(zh), zh)
            for en in (basis["relEn"], basis["credEn"]):
                self.assertTrue(en.strip() and not CJK.search(en), en)           # AC-A11:英文理由不含中文

    def test_rate_does_not_mutate_the_input_and_is_deterministic(self):
        item = base(tags=["kev"], sourceKey="cisa_kev", matchedCompanies=[])
        snapshot = repr(sorted(item.items()))
        out = admiralty.rate(item, CTX)
        self.assertEqual(repr(sorted(item.items())), snapshot)
        self.assertNotIn("admiralty", item)
        self.assertEqual(admiralty.rate(item, CTX), out)
        self.assertEqual(out["tags"], ["kev"])
        self.assertEqual(out["id"], "x1")

    def test_a_missing_ledger_is_not_silently_an_empty_one(self):
        with self.assertRaises(TypeError):
            jd.JudgmentContext(WL)


def is_f6(item):
    url, summary = item.get("url"), item.get("summary")
    return not (url.strip() if isinstance(url, str) else "") and len((summary or "").strip()) < 10


class RulesTableWiringTest(unittest.TestCase):
    def test_the_table_carries_the_spec_results(self):
        # 規則表上的結果與附錄 E 一致(評鑑的結果就是讀這些列)
        table = rules_table.ADMIRALTY
        self.assertEqual({r["order"]: r["result"] for r in table["infoCredibility"]},
                         {1: 1, 2: 5, 3: 1, 4: 1, 5: 2, 6: 1, 7: 3, 8: 4, 9: 3, 10: 3, 11: 3})
        self.assertEqual({r["order"]: r["result"] for r in table["sourceReliability"]},
                         {1: "A", 2: "B", 3: "B", 4: "B", 5: "C", 6: "B", 7: "D", 8: "C"})
        self.assertEqual(table["shortCircuit"]["result"], {"admiralty": "F6", "confidence": "unverified"})
        self.assertEqual(table["confidenceMap"], {"1-2": "confirmed", "3": "credible", "4-6": "unverified"})


if __name__ == "__main__":
    unittest.main()
