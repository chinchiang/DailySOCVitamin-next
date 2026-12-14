"""處置對映與評估欄位(SPEC §6.6、§6.7;決議 D-2、D-6、D-8、V-1;AC-N01~N08、AC-A17、AC-R21)。"""
import copy
import random
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import admiralty, assessment, judgment, priority, rules_table as rt, sop  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

CTX = judgment.JudgmentContext(Watchlist.load(), Ledger({}))
AT_DT = datetime(2026, 8, 11, 9, 0, tzinfo=timezone(timedelta(hours=8)))
APPENDIX_F_CODES = {"T-01", "T-02", "T-03", "T-04", "T-05", "T-05-VERIFY", "T-06", "HUNT"}
CSIRT, INFRA, L2 = "CSIRT", "SOC → IT 基礎架構", "SOC L2(Detection Queue)"


def base(**kw):
    item = {"id": "x1", "title": "A neutral headline", "summary": "A sufficiently long neutral summary",
            "url": "https://example.com/a", "assets": "", "tags": [], "sourceKey": "news_bleeping", "tier": 6,
            "date": AT_DT.astimezone(timezone.utc).isoformat()}
    item.update(kw)
    return item


def full(item, status=None):
    """完整流程到 `assessment`。"""
    j = judgment.judge_tags(item, CTX)
    j = admiralty.rate(j, CTX)
    j = priority.judge_priority(j, CTX)
    j = sop.assign(j, CTX)
    return assessment.assess(j, CTX, {} if status is None else status)


def ioc_card(source, stats="absent", **extra):
    item = base(title="ThreatFox IOC summary", summary="Daily summary of indicators", tags=["ioc", "summary"],
                sourceKey=source, tier=4)
    if stats != "absent":
        item["iocStats"] = stats
    item.update(extra)
    return item


class SopCasesTest(unittest.TestCase):
    def test_ac_n01_threatfox_with_high_confidence_c2_is_t06(self):
        out = full(ioc_card("threatfox", {"total": 10, "byType": {}, "c2HighConfidence": 3}))
        self.assertEqual((out["action"], out["owner"], out["sla"]), ("T-06", L2, "24h"))

    def test_ac_n02_threatfox_without_high_confidence_c2_is_t04(self):
        out = full(ioc_card("threatfox", {"total": 10, "byType": {}, "c2HighConfidence": 0}))
        self.assertEqual((out["action"], out["owner"], out["sla"]), ("T-04", INFRA, "24h"))

    def test_ac_n03_otx_summary_card_is_t04(self):
        out = full(ioc_card("otx"))
        self.assertEqual((out["action"], out["owner"], out["sla"]), ("T-04", INFRA, "24h"))

    def test_ac_n04_an_otx_pulse_naming_a_watchlist_company_is_t05_not_t04(self):
        out = full(ioc_card("otx", title="OTX pulse: campaign against Foxconn", summary="Indicators for Foxconn intrusions"))
        self.assertEqual([c["id"] for c in out["matchedCompanies"]], ["foxconn"])
        self.assertEqual((out["action"], out["owner"], out["sla"]), ("T-05", CSIRT, "24h"))

    def test_ac_n05_credential_tag_is_t03(self):
        out = full(base(tags=["credential"]))
        self.assertEqual((out["action"], out["owner"], out["sla"]), ("T-03", "SOC / IAM", "4h"))

    def test_ac_n07_old_threatfox_cards_without_ioc_stats_do_not_crash(self):
        for stats in ("absent", None, "x", 5, [], {}, {"c2HighConfidence": None}, {"c2HighConfidence": "5"},
                      {"c2HighConfidence": True}, {"c2HighConfidence": float("nan")}, {"c2HighConfidence": float("inf")},
                      {"c2HighConfidence": -1}, {"c2HighConfidence": 0.0}):
            with self.subTest(stats=stats):
                out = full(ioc_card("threatfox", stats))
                self.assertEqual(out["action"], "T-04")
        self.assertEqual(full(ioc_card("threatfox", {"c2HighConfidence": 1}))["action"], "T-06")
        self.assertEqual(full(ioc_card("threatfox", {"c2HighConfidence": 0.5}))["action"], "T-06")

    def test_t06_is_threatfox_only(self):
        out = full(ioc_card("otx", {"c2HighConfidence": 9}))
        self.assertEqual(out["action"], "T-04")

    def test_company_verify_comes_first(self):
        leak = base(title="Inventec — claimed by qilin", tags=["darkweb", "ransom", "leak", "kev", "credential"],
                    sourceKey="ransomware_live", victimName="Inventec", group="qilin", victimCountry="TW")
        out = full(leak)
        self.assertEqual(out["priorityRule"], "R-COMPANY-VERIFY")
        self.assertEqual((out["action"], out["owner"], out["sla"]), ("T-05-VERIFY", "CSIRT / CTI 分析師", "2h 複查"))

    def test_edge_keywords_are_read_from_title_and_assets_only(self):
        kev_ot = dict(tags=["kev", "ot"], tier=6, sourceKey="cisa_kev")
        out = full(base(title="Acme VPN gateway flaw", **kev_ot))
        self.assertEqual((out["action"], out["owner"], out["sla"]), ("T-01", INFRA, "24h"))      # 第 2 列先於 ot
        out = full(base(title="Acme gateway flaw", assets="Acme VPN appliance", **kev_ot))
        self.assertEqual(out["action"], "T-01")
        out = full(base(title="Acme gateway flaw", summary="Affects the VPN service", **kev_ot))
        self.assertEqual((out["action"], out["owner"], out["sla"]), ("T-02", "OT 據點資安窗口", "24h 評估 / 72h 落地"))

    def test_ot_rule_needs_kev_or_tier_1_or_4(self):
        for tags, tier, expected in ((["ot"], 1, "T-02"), (["ot"], 4, "T-02"), (["ot"], 2, "HUNT"), (["ot"], 3, "HUNT"),
                                     (["ot", "kev"], 6, "T-02"), (["ot"], True, "HUNT"), (["ot"], "4", "HUNT"),
                                     (["ot"], 4.0, "HUNT"), (["ot"], None, "HUNT"), ([], 1, "HUNT")):
            with self.subTest(tags=tags, tier=tier):
                out = full(base(tags=tags, tier=tier, title="Plant controller notes", summary="Notes about controllers"))
                self.assertEqual(out["action"], expected)

    def test_remaining_rows_in_order(self):
        self.assertEqual(full(base(tags=["kev"]))["action"], "T-01")
        out = full(base(title="Inventec hit by ransomware attack"))
        self.assertEqual((out["action"], out["owner"]), ("T-05", CSIRT))
        out = full(base(title="Ransomware group hits Taiwanese firm", sourceKey="news_therecord"))
        self.assertEqual((out["action"], out["owner"], out["sla"]), ("T-05", CSIRT, "24h"))
        out = full(base(tags=["darkweb"], sourceKey="ransomware_live", victimName="Acme Parts"))
        self.assertEqual((out["action"], out["owner"], out["sla"]), ("T-05", "CSIRT(人工複核)", "24h"))
        out = full(base())
        self.assertEqual((out["action"], out["owner"], out["sla"]), ("HUNT", L2, "本週"))

    def test_ransom_alone_or_taiwan_alone_is_not_t05(self):
        self.assertEqual(full(base(title="Ransomware group hits a firm in Ohio"))["action"], "HUNT")
        self.assertEqual(full(base(title="Taiwan weather update about data"))["action"], "HUNT")

    def test_assign_does_not_touch_the_input_and_adds_three_fields(self):
        item = priority.judge_priority(admiralty.rate(judgment.judge_tags(base(), CTX), CTX), CTX)
        snapshot = copy.deepcopy(item)
        out = sop.assign(item, CTX)
        self.assertEqual(item, snapshot)
        self.assertEqual(set(out) - set(item), {"action", "owner", "sla"})


def random_sop_facts(rng):
    tags = rng.sample(["kev", "ot", "credential", "ransom", "taiwan", "darkweb", "ioc", "vuln", "x"], rng.randint(0, 5))
    f = {"tags": rng.choice([tags, tags, tuple(tags), None, "kev", 5]),
         "matchedCompanies": rng.choice([[], ["c1"], None]), "sourceKey": rng.choice(["threatfox", "otx", "twcert", None]),
         "tier": rng.choice([1, 2, 3, 4, 5, 6, None, True, "4", 4.0]),
         "priorityRule": rng.choice(["R-COMPANY-VERIFY", "R-KEV", None]),
         "edgeKeywordHit": rng.choice([True, False, None, "true"]),
         "iocStats": rng.choice([None, {}, {"c2HighConfidence": 0}, {"c2HighConfidence": 3}, {"c2HighConfidence": "3"}, 7])}
    return f


class SopPropertyTest(unittest.TestCase):
    def test_ac_n06_every_input_gets_exactly_one_code_from_appendix_f_and_never_a_reserved_one(self):
        rng = random.Random(6)
        table = {(r["code"], r["owner"], r["sla"]) for r in rt.SOP}
        seen = set()
        for _ in range(8000):
            f = random_sop_facts(rng)
            before = copy.deepcopy(f)
            row = sop.sop_row(f)
            self.assertEqual(f, before)
            self.assertIn(row["code"], APPENDIX_F_CODES)
            self.assertNotIn(row["code"], ("T-07", "T-08"))
            self.assertIn((row["code"], row["owner"], row["sla"]), table)
            self.assertEqual(sop.sop_row(copy.deepcopy(f)), row)
            seen.add(row["order"])
        self.assertEqual(seen, set(range(1, 11)))                       # 隨機資料確實走過每一列

    def test_reserved_codes_are_nowhere_in_the_table(self):
        self.assertEqual(rt.RESERVED_SOP_CODES, ["T-07", "T-08"])
        self.assertTrue({r["code"] for r in rt.SOP}.isdisjoint(rt.RESERVED_SOP_CODES))
        self.assertEqual({r["code"] for r in rt.SOP}, APPENDIX_F_CODES)

    def test_the_dormant_rule_is_marked_and_still_testable(self):
        row = next(r for r in rt.SOP if r["code"] == "T-03")
        self.assertEqual(row.get("status"), "dormant")
        self.assertEqual(sop.sop_row({"tags": ["credential"]})["code"], "T-03")
        self.assertEqual(sop.sop_row({"tags": ["credential", "kev"], "edgeKeywordHit": True})["code"], "T-01")

    def test_odd_titles_and_assets_do_not_crash(self):
        for title, assets in ((None, None), (5, ["x"]), ("", ""), ({}, 3)):
            item = {"title": title, "assets": assets, "tags": ["kev"]}
            self.assertFalse(sop.sop_facts(item, CTX)["edgeKeywordHit"])
        self.assertTrue(sop.sop_facts({"title": "VPN", "assets": None}, CTX)["edgeKeywordHit"])
        self.assertTrue(sop.sop_facts({"title": None, "assets": "firewall"}, CTX)["edgeKeywordHit"])


class TwLevelTest(unittest.TestCase):
    def tw(self, item):
        out = full(item)
        a = out["assessment"]
        return a["twLevel"], a["twNoteZh"], a["twNoteEn"]

    def test_each_level_and_its_note(self):
        level, zh, en = self.tw(base(title="Inventec and Quanta Computer systems down"))
        self.assertEqual((level, zh, en), ("高", "命中監控名單:廣達電腦、英業達", "Watchlist hit: Quanta Computer, Inventec"))
        self.assertEqual(self.tw(base(sourceKey="twcert"))[:1], ("高",))
        self.assertEqual(self.tw(base(sourceKey="twcert"))[1:], ("臺灣官方(TWCERT/CC)通告", "Taiwan official (TWCERT/CC) advisory"))
        self.assertEqual(self.tw(base(victimCountry="TW")), ("高", "來源標記受害者位於臺灣", "Source tags victim located in Taiwan"))
        self.assertEqual(self.tw(base(summary="A Taiwanese manufacturer was probed")),
                         ("中", "摘要含臺灣關鍵字", "Taiwan keyword in the summary"))
        self.assertEqual(self.tw(base(sourceKey="twcert_news")),
                         ("低", "TWCERT/CC 轉載之國際資訊(內文未涉臺灣)",
                          "International news syndicated by TWCERT/CC (no Taiwan nexus in content)"))
        self.assertEqual(self.tw(base()), ("無", "", ""))

    def test_taiwan_tag_does_not_imply_keyword_or_country(self):
        tagged = base(sourceKey="ransomlook", tags=["darkweb", "taiwan"], victimCountry=None)
        self.assertFalse(judgment.taiwan_content(tagged, CTX))
        self.assertEqual(self.tw(tagged), ("中", "依據 taiwan 標籤", "Based on the taiwan tag"))
        for field, zh, en in (("title", "標題", "the title"), ("summary", "摘要", "the summary"),
                              ("assets", "受影響產品", "affected products")):
            with self.subTest(field=field):
                item = dict(tagged, **{field: "Taiwan"})
                self.assertTrue(judgment.taiwan_content(item, CTX))
                self.assertEqual(self.tw(item), ("中", zh + "含臺灣關鍵字", "Taiwan keyword in " + en))
        self.assertEqual(self.tw(dict(tagged, title="Taiwan", summary="Taiwan")),
                         ("中", "標題、摘要含臺灣關鍵字", "Taiwan keyword in the title and the summary"))
        self.assertEqual(self.tw(dict(tagged, victimCountry="TW", title="Taiwan")),
                         ("高", "來源標記受害者位於臺灣", "Source tags victim located in Taiwan"))

    def test_cross_field_keyword_is_not_attributed_to_one_field(self):
        data = copy.deepcopy(CTX.watchlist.data)
        data["keywords"]["taiwan"] = ["island nexus"]
        ctx = judgment.JudgmentContext(Watchlist(data), Ledger({}))
        item = base(title="island", summary="nexus")
        self.assertTrue(judgment.taiwan_content(item, ctx))
        a = assessment.assess(judgment.judge_tags(item, ctx), ctx, {})["assessment"]
        self.assertEqual((a["twLevel"], a["twNoteZh"], a["twNoteEn"]),
                         ("中", "合併文字含臺灣關鍵字", "Taiwan keyword in the combined text"))

    def test_the_taiwan_tag_and_sectors_rows(self):
        j = judgment.judge_tags(base(), CTX)
        self.assertEqual(assessment.tw_level(dict(j, tags=["taiwan"])), (6, "中"))
        self.assertEqual(assessment.tw_note(6, j), ("依據 taiwan 標籤", "Based on the taiwan tag"))
        self.assertEqual(assessment.tw_level(dict(j, sectors=["semiconductor"])), (7, "低"))
        self.assertEqual(assessment.tw_note(7, j), ("涉及監控中之臺灣產業別", "Touches monitored Taiwan industry sectors"))
        self.assertEqual(assessment.tw_level(dict(j, tags=["taiwan"], sectors=["semiconductor"]))[0], 6)
        self.assertEqual(assessment.tw_level(dict(j, sourceKey="twcert_news", tags=["taiwan"]))[0], 5)

    def test_row_order(self):
        j = {"matchedCompanies": [{"zh": "甲", "en": "A"}], "sourceKey": "twcert", "victimCountry": "TW", "tags": ["taiwan"],
             "sectors": ["g"]}
        self.assertEqual(assessment.tw_level(j, taiwan_content=True)[0], 1)
        self.assertEqual(assessment.tw_level(dict(j, matchedCompanies=[]), taiwan_content=True)[0], 2)
        self.assertEqual(assessment.tw_level(dict(j, matchedCompanies=[], sourceKey="x"), taiwan_content=True)[0], 3)
        self.assertEqual(assessment.tw_level(dict(j, matchedCompanies=[], sourceKey="x", victimCountry=None),
                                             taiwan_content=True)[0], 4)

    def test_ac_r21_reprinted_guidance_is_low(self):
        item = base(title="CISA更新Medusa勒索軟體安全防護指引", sourceKey="twcert_news", tags=["taiwan"], sourceTags=["taiwan"])
        out = full(item)
        self.assertEqual(out["priorityRule"], "R-RESEARCH")
        self.assertNotEqual(out["priorityRule"], "R-TW-RANSOM-CONTEXT")

    def test_country_conflict_no_longer_shows_high(self):                 # 決議 V-1
        item = base(title="Acme Parts — claimed by qilin", summary="Acme Parts operates plants in China.",
                    tags=["darkweb", "ransom", "leak"], sourceKey="ransomware_live", victimName="Acme Parts",
                    group="qilin", victimCountry="TW")
        self.assertEqual(self.tw(item), ("無", "", ""))
        ok = dict(item, summary="Acme Parts is a manufacturer.")
        self.assertEqual(self.tw(ok)[0], "高")
        both = dict(item, summary="Acme Parts has plants in China and Taiwan.")
        self.assertEqual(self.tw(both)[0], "高")                          # 內文有臺灣關鍵字就不算矛盾


class AssessmentFieldsTest(unittest.TestCase):
    def test_ac_a13_country_conflict_lands_on_p3_unverified(self):               # AC-A13 的優先序面向
        out = full(base(title="Acme Parts — claimed by qilin", summary="Acme Parts operates plants in China.",
                        tags=["darkweb", "ransom", "leak"], sourceKey="ransomware_live", victimName="Acme Parts",
                        group="qilin", victimCountry="TW"))
        self.assertEqual((out["admiralty"], out["confidence"]), ("D5", "unverified"))       # 前提:確實判為國別矛盾
        self.assertEqual((out["priority"], out["priorityRule"]), ("P3", "R-UNVERIFIED"))

    def test_ac_a14_watchlist_hit_follows_the_company_verify_rule(self):           # AC-A14:不適用國別矛盾
        out = full(base(title="Quanta Computer — claimed by qilin", summary="Quanta Computer also has plants in China.",
                        tags=["darkweb", "ransom", "leak"], sourceKey="ransomware_live", victimName="Quanta Computer",
                        group="qilin", victimCountry="TW"))
        self.assertTrue(out["matchedCompanies"])                                            # 前提:命中監控名單
        self.assertNotEqual(out["admiralty"], "D5")
        self.assertEqual(out["priorityRule"], "R-COMPANY-VERIFY")

    def test_ac_a17_country_conflict_assessment(self):
        item = base(title="Acme Parts — claimed by qilin", summary="Acme Parts operates plants in China.",
                    tags=["darkweb", "ransom", "leak"], sourceKey="ransomware_live", victimName="Acme Parts",
                    group="qilin", victimCountry="TW")
        out = full(item)
        a = out["assessment"]
        self.assertEqual(out["admiralty"], "D5")
        self.assertEqual((a["twLevel"], a["twNoteZh"], a["twNoteEn"]), ("無", "", ""))
        self.assertEqual((a["verify"], a["action"]), ("未核實", "需交叉驗證"))
        self.assertEqual(a["confLevel"], "低")
        self.assertEqual(out["priorityRule"], "R-UNVERIFIED")
        self.assertEqual(out["action"], "T-05")

    def test_ac_n08_ioc_cards_are_suggested_for_the_daily_report(self):   # 決議 V-1
        for card in (ioc_card("otx"), ioc_card("threatfox", {"c2HighConfidence": 0}), ioc_card("threatfox", {"c2HighConfidence": 3})):
            out = full(card)
            self.assertEqual((out["priority"], out["admiraltyBasis"]["cred"]), ("P3", 3))
            self.assertIn(out["action"], ("T-04", "T-06"))
            self.assertEqual(out["assessment"]["action"], "建議納入日報")
        # 其他 P3 可信度 3 的項目仍是「僅記錄」
        self.assertEqual(full(base())["assessment"]["action"], "僅記錄")

    def test_conf_level_and_verify(self):
        cases = [(1, "D", "高", "已核實"), (1, "A", "高", "已核實"), (2, "A", "高", "已核實"), (2, "B", "高", "已核實"),
                 (2, "C", "低", "已核實"), (3, "A", "中", "需人工覆核"), (3, "B", "中", "需人工覆核"),
                 (3, "C", "中", "需人工覆核"), (3, "D", "低", "需人工覆核"), (4, "B", "低", "未核實"),
                 (5, "A", "低", "未核實"), (6, "F", "低", "未核實")]
        for cred, rel, level, verdict in cases:
            with self.subTest(cred=cred, rel=rel):
                self.assertEqual(assessment.conf_level(cred, rel)[1], level)
                self.assertEqual(assessment.verify(cred)[1], verdict)

    def test_pipeline_conf_level(self):
        a = full(base(sourceKey="cisa_kev", tags=["kev"]))["assessment"]
        self.assertEqual((a["confLevel"], a["verify"]), ("高", "已核實"))
        a = full(base())["assessment"]
        self.assertEqual((a["confLevel"], a["verify"]), ("中", "需人工覆核"))

    def test_grade_of_reads_the_basis_then_the_string_then_defaults(self):
        self.assertEqual(assessment.grade_of({"admiraltyBasis": {"rel": "B", "cred": 2}, "admiralty": "D5"}), ("B", 2))
        self.assertEqual(assessment.grade_of({"admiralty": "D5"}), ("D", 5))
        self.assertEqual(assessment.grade_of({"admiralty": "F6"}), ("F", 6))
        self.assertEqual(assessment.grade_of({}), ("C", 3))
        self.assertEqual(assessment.grade_of({"admiralty": "Z9"}), ("C", 3))
        self.assertEqual(assessment.grade_of({"admiraltyBasis": {"rel": "Q", "cred": 9}, "admiralty": "A1"}), ("A", 1))
        self.assertEqual(assessment.grade_of({"admiraltyBasis": {"rel": "B", "cred": True}, "admiralty": "B4"}), ("B", 4))
        self.assertEqual(assessment.grade_of({"admiraltyBasis": "x", "admiralty": 5}), ("C", 3))
        self.assertEqual(assessment.grade_of({"admiraltyBasis": {"rel": "B", "cred": 0}}), ("B", 3))
        self.assertEqual(assessment.grade_of({"admiraltyBasis": {"rel": "B", "cred": 7}}), ("B", 3))
        self.assertEqual(assessment.grade_of({"admiraltyBasis": {"rel": "B", "cred": 6}}), ("B", 6))

    def test_action_text_by_priority(self):
        def act(**kw):
            return assessment.action_row({"cred": 3, "tags": [], **kw})[1]
        self.assertEqual(act(priorityRule="R-COMPANY-VERIFY", priority="P1"), "2h 內複查(不得宣告遭入侵)")
        self.assertEqual(act(priorityRule="R-COMPANY-VERIFY", priority="P0", sopCode="T-04"), "2h 內複查(不得宣告遭入侵)")
        self.assertEqual(act(priority="P0"), "建議立即告警")
        self.assertEqual(act(priority="P0", sopCode="T-04"), "建議納入日報")           # V-1 例外列先於優先序
        self.assertEqual(act(priority="P1"), "建議納入日報")
        self.assertEqual(act(priority="P2", twLevel="高"), "建議納入日報")
        self.assertEqual(act(priority="P2", twLevel="中"), "建議納入日報")
        self.assertEqual(act(priority="P2", twLevel="低", cred=3), "需交叉驗證")
        self.assertEqual(act(priority="P2", twLevel="無", cred=2), "僅記錄")
        self.assertEqual(act(priority="P2", twLevel="無", cred=2, tags=["kev"]), "建議納入日報")
        self.assertEqual(act(priority="P2", twLevel="無", cred=4), "需交叉驗證")
        self.assertEqual(act(priority="P3", cred=4), "需交叉驗證")
        self.assertEqual(act(priority="P3", cred=3), "僅記錄")
        self.assertEqual(act(priority="P3", cred=1), "僅記錄")
        self.assertEqual(act(priority="P3", cred=3, sopCode="T-06"), "建議納入日報")
        self.assertEqual(act(priority=None, cred=5), "僅記錄")
        self.assertEqual(act(priority="P9"), "僅記錄")
        self.assertEqual(assessment.action_row({"priority": "P3", "tags": None, "cred": "x"})[1], "僅記錄")
        self.assertEqual(assessment.action_row({"priority": "P2", "tags": "kev", "twLevel": "無", "cred": 3})[1], "需交叉驗證")

    def test_src_health(self):
        for status, expected in (("ok", "OK"), ("derived", "OK"), (None, "OK"), ("unconfigured", "Not configured"),
                                 ("error", "Error"), ("stale", "Error"), ("failed", "Error"), ("", "Error")):
            self.assertEqual(assessment.src_health(status)[1], expected, status)
        item = base(sourceKey="news_bleeping")
        self.assertEqual(full(item, {"news_bleeping": "error"})["assessment"]["srcHealth"], "Error")
        self.assertEqual(full(item, {"news_bleeping": "unconfigured"})["assessment"]["srcHealth"], "Not configured")
        self.assertEqual(full(item, {"news_bleeping": "ok"})["assessment"]["srcHealth"], "OK")
        self.assertEqual(full(item, {"other": "error"})["assessment"]["srcHealth"], "OK")
        self.assertEqual(full(base(sourceKey=None), {None: "error"})["assessment"]["srcHealth"], "OK")

    def test_source_status_is_required(self):
        item = priority.judge_priority(admiralty.rate(judgment.judge_tags(base(), CTX), CTX), CTX)
        with self.assertRaises(TypeError):
            assessment.assess(item, CTX)

    def test_assessment_fields_and_no_mutation(self):
        j = sop.assign(priority.judge_priority(admiralty.rate(judgment.judge_tags(base(), CTX), CTX), CTX), CTX)
        snapshot = copy.deepcopy(j)
        out = assessment.assess(j, CTX, {})
        self.assertEqual(j, snapshot)
        self.assertEqual(set(out["assessment"]), {"confLevel", "verify", "twLevel", "twNoteZh", "twNoteEn", "action", "srcHealth"})
        self.assertEqual(set(out) - set(j), {"assessment"})
        self.assertEqual(out["action"], j["action"])                       # 處置代號不被評估欄位覆蓋

    def test_decisions_are_deterministic_over_random_items(self):
        rng = random.Random(13)
        for _ in range(300):
            item = base(tags=rng.sample(["kev", "ot", "ransom", "darkweb", "vuln"], rng.randint(0, 3)),
                        sourceKey=rng.choice(["cisa_kev", "twcert", "twcert_news", "news_bleeping", "ransomware_live", "otx"]),
                        victimCountry=rng.choice(["TW", None]), tier=rng.choice([1, 3, 4, 6]),
                        title=rng.choice(["Inventec hit by ransomware", "VPN flaw", "Plain", "Taiwan firm breached"]))
            out = full(item)
            self.assertEqual(out, full(copy.deepcopy(item)))
            self.assertIn(out["action"], APPENDIX_F_CODES)
            self.assertIn(out["assessment"]["twLevel"], ("高", "中", "低", "無"))
            self.assertIn(out["assessment"]["action"], ("2h 內複查(不得宣告遭入侵)", "建議納入日報", "建議立即告警", "需交叉驗證", "僅記錄"))


class SopEdgeCaseTest(unittest.TestCase):
    def code(self, **facts):
        return sop.sop_row(facts)["code"]

    def test_tags_may_be_any_collection_of_strings(self):
        for tags in (["kev"], ("kev",), {"kev"}, frozenset({"kev"})):
            self.assertEqual(self.code(tags=tags), "T-01", tags)
        self.assertEqual(self.code(tags=("ioc",), sourceKey="otx"), "T-04")
        for tags in (None, "kev", 5, {"kev": 1}):
            self.assertEqual(self.code(tags=tags), "HUNT", tags)

    def test_unhashable_tag_entries_are_ignored(self):
        self.assertEqual(self.code(tags=[["kev"], {"a": 1}, "kev"]), "T-01")
        self.assertEqual(self.code(tags=[["kev"], {"a": 1}]), "HUNT")

    def test_the_edge_hit_must_be_exactly_true_and_needs_kev(self):
        ot = dict(tags=["kev", "ot"], tier=6)
        self.assertEqual(self.code(**ot, edgeKeywordHit=True), "T-01")
        for weird in ("true", 1, [1], None, False):
            self.assertEqual(self.code(**ot, edgeKeywordHit=weird), "T-02", weird)       # 落到第 3 列
        self.assertEqual(self.code(tags=["ot"], tier=1, edgeKeywordHit=True), "T-02")        # 沒有 kev,邊界命中無效
        self.assertEqual(self.code(matchedCompanies=["c1"], edgeKeywordHit=True), "T-05")
        self.assertEqual(self.code(tags=[], edgeKeywordHit=True), "HUNT")

    def test_t06_needs_the_ioc_tag_and_threatfox(self):
        stats = {"c2HighConfidence": 5}
        self.assertEqual(self.code(tags=["ioc"], sourceKey="threatfox", iocStats=stats), "T-06")
        self.assertEqual(self.code(tags=[], sourceKey="threatfox", iocStats=stats), "HUNT")
        self.assertEqual(self.code(tags=["ioc"], sourceKey="otx", iocStats=stats), "T-04")
        self.assertEqual(self.code(tags=["ioc"], sourceKey=None, iocStats=stats), "T-04")

    def test_non_string_titles_and_assets_never_count_as_keywords(self):
        for title, assets in ((["VPN gateway"], None), (None, ["firewall"]), ({"t": "vpn"}, 5)):
            item = {"title": title, "assets": assets, "tags": ["kev"]}
            self.assertFalse(sop.sop_facts(item, CTX)["edgeKeywordHit"], (title, assets))


class AssessmentWiringTest(unittest.TestCase):
    """`assess` 把 priority、priorityRule、處置代號、twLevel、標籤與可信度逐一接進建議行動。"""

    def action_of(self, item, status=None):
        return full(item, status)["assessment"]["action"]

    def test_p0_p1_and_company_verify_through_the_whole_pipeline(self):
        kev = base(sourceKey="cisa_kev", tags=["kev", "vuln"], kevRansom=True)
        out = full(kev)
        self.assertEqual((out["priority"], out["assessment"]["action"]), ("P0", "建議立即告警"))
        out = full(dict(kev, kevRansom=False))
        self.assertEqual((out["priority"], out["assessment"]["action"]), ("P1", "建議納入日報"))
        leak = base(title="Inventec — claimed by qilin", tags=["darkweb", "ransom", "leak"], sourceKey="ransomware_live",
                    victimName="Inventec", group="qilin")
        out = full(leak)
        self.assertEqual((out["priorityRule"], out["assessment"]["action"]), ("R-COMPANY-VERIFY", "2h 內複查(不得宣告遭入侵)"))

    def test_p2_uses_the_tw_level_it_just_computed(self):
        out = full(base(epss=0.9))                                    # P2 R-EPSS-HIGH,與臺灣無關
        self.assertEqual((out["priorityRule"], out["assessment"]["twLevel"], out["assessment"]["action"]),
                         ("R-EPSS-HIGH", "無", "需交叉驗證"))
        out = full(base(epss=0.9, title="Taiwanese vendor patch notes"))
        self.assertEqual((out["priorityRule"], out["assessment"]["twLevel"], out["assessment"]["action"]),
                         ("R-EPSS-HIGH", "中", "建議納入日報"))

    def test_p2_with_a_kev_tag_is_suggested_for_the_daily_report(self):
        j = sop.assign(priority.judge_priority(admiralty.rate(judgment.judge_tags(base(epss=0.9), CTX), CTX), CTX), CTX)
        j = dict(j, tags=list(j["tags"]) + ["kev"], priority="P2")
        self.assertEqual(assessment.assess(j, CTX, {})["assessment"]["action"], "建議納入日報")
        j = dict(j, tags=[t for t in j["tags"] if t != "kev"])
        self.assertEqual(assessment.assess(j, CTX, {})["assessment"]["action"], "需交叉驗證")

    def test_a_hand_built_item_with_taiwan_words_but_no_tag_is_medium(self):
        out = assessment.assess({"title": "Taiwan supplier update", "summary": "plain", "tags": [], "priority": "P3",
                                 "priorityRule": "R-RESEARCH", "admiralty": "B3"}, CTX, {})
        self.assertEqual(out["assessment"]["twLevel"], "中")
        out = assessment.assess({"title": "Plain update", "summary": "plain", "tags": [], "priority": "P3",
                                 "priorityRule": "R-RESEARCH", "admiralty": "B3"}, CTX, {})
        self.assertEqual(out["assessment"]["twLevel"], "無")

    def test_unhashable_tag_entries_do_not_crash_the_assessment(self):
        out = assessment.assess({"title": "x", "summary": "y", "tags": [["kev"], "ot"], "priority": "P2", "twLevel": "無",
                                 "admiralty": "B3"}, CTX, {})
        self.assertEqual(out["assessment"]["action"], "需交叉驗證")

    def test_company_entries_that_are_malformed_do_not_crash_the_note(self):
        item = {"matchedCompanies": [{"zh": "甲", "en": "A"}, {"en": "B"}, {"zh": 5, "en": None}, "x", None, 7]}
        self.assertEqual(assessment.tw_note(1, item), ("命中監控名單:甲", "Watchlist hit: A, B"))
        self.assertEqual(assessment.tw_note(1, {"matchedCompanies": None}), ("命中監控名單:", "Watchlist hit: "))

    def test_out_of_range_credibility_is_never_high(self):
        for cred in (0, -1, 7, 99):
            self.assertEqual(assessment.conf_level(cred, "A")[1], "低", cred)

    def test_boolean_credibility_falls_back_to_the_default(self):
        self.assertEqual(assessment.action_row({"priority": "P2", "twLevel": "無", "tags": [], "cred": True})[1], "需交叉驗證")
        self.assertEqual(assessment.action_row({"priority": "P3", "tags": [], "cred": False})[1], "僅記錄")

    def test_malformed_admiralty_strings_fall_back_to_the_default_credibility(self):
        for text in ("B45", "B4 ", "B", "", "B7", "B0", "BX"):
            self.assertEqual(assessment.grade_of({"admiralty": text})[1], 3, text)
        self.assertEqual(assessment.grade_of({"admiralty": "B4"}), ("B", 4))


if __name__ == "__main__":
    unittest.main()
