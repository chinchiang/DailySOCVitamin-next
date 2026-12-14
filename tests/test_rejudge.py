"""封存重判與監控名單廠商漏洞的延續(SPEC §7.2、§6.11、INV-12、決議 N-7;M2 第 06 張)。

用真實名單與真實判定鏈(`judge_item`)。判定結果的預期值取自規格;測回寫口徑(`srcHealth`、`admiraltyBasis`)的幾個測試
以同一條判定鏈判出的紀錄為對照,驗的是「哪些欄位被換掉、哪些保留」,不是判定本身。
"""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import archive, confirmations as cf, judgment, rejudge  # noqa: E402
from collector.judge_chain import judge_item  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

UTC = timezone.utc
CTX = judgment.JudgmentContext(Watchlist.load(), Ledger({}))
NOW = datetime(2026, 11, 19, 4, 0, tzinfo=UTC)          # 臺北 2026-11-19 12:00
BOOK = cf.ConfirmationBook(cf.parse_confirmations({"schemaVersion": 1, "confirmations": []}, NOW), CTX)


def rejudge_stored(months):
    return archive.Loaded(months, set(), [])


def judge(item, keep_attribution=False):
    return judge_item(item, CTX, {}, BOOK, keep_attribution=keep_attribution)


def archived(title, summary="", **extra):
    """一筆已封存的新聞紀錄:用現行規則判過一次,再加上封存欄位。"""
    base = {"id": "n1", "title": title, "summary": summary, "url": "https://example.com/n1", "assets": "", "tags": [],
            "sourceTags": [], "sourceKey": "news_ithome", "tier": 4, "date": "2026-11-10T01:00:00+00:00", "corroboration": 1,
            "sources": [{"name": "iThome", "url": "https://example.com/n1"}]}
    return {**judge(base), "firstSeen": "2026-11-10T09:00:00+08:00", "lastSeen": "2026-11-10T09:00:00+08:00", **extra}


class RecordTest(unittest.TestCase):
    def test_a_stale_derived_tag_is_stripped_and_the_judgement_follows_current_rules(self):   # §7.2
        rec = archived("Quanta hit by ransomware attack")
        stale = {**rec, "tags": [*rec["tags"], "vuln"], "priority": "P3", "priorityRule": "R-RESEARCH"}   # 舊規則的結果
        out, changed = rejudge.record(stale, judge)
        self.assertTrue(changed)
        self.assertNotIn("vuln", out["tags"])
        self.assertEqual((out["priority"], out["priorityRule"]), ("P1", "R-WATCH-HIT"))   # 監控名單公司遭勒索(§6.5 #6)
        self.assertEqual((out["firstSeen"], out["lastSeen"]), (rec["firstSeen"], rec["lastSeen"]), "封存欄位不動")

    def test_legacy_keyword_notes_require_a_real_text_match(self):
        old = {"twNoteZh": "內文含臺灣關鍵字", "twNoteEn": "Content mentions Taiwan keywords"}
        rec = archived("Taiwan report")
        rec["assessment"].update(old)
        self.assertEqual(rejudge.record(rec, judge), (rec, False))
        stale = dict(rec, title="Neutral report", tags=["taiwan"], sourceTags=["taiwan"])
        out, changed = rejudge.record(stale, judge)
        self.assertTrue(changed)
        a = out["assessment"]
        self.assertEqual((a["twLevel"], a["twNoteZh"], a["twNoteEn"]),
                         ("中", "依據 taiwan 標籤", "Based on the taiwan tag"))
        self.assertEqual(rejudge.record(out, judge), (out, False))
        product = rejudge.record(dict(stale, assets="Taiwan"), judge)[0]
        self.assertEqual(product["assessment"]["twNoteZh"], "受影響產品含臺灣關鍵字")
        changed_note = dict(rec, assessment={**rec["assessment"], "twNoteEn": "stale"})
        self.assertEqual(rejudge.record(changed_note, judge)[0]["assessment"]["twNoteEn"],
                         "Taiwan keyword in the title")

    def test_the_assessment_is_refreshed_but_the_stored_source_health_is_kept(self):   # 決議 R3
        rec = archived("Quanta hit by ransomware attack")
        stale = {**rec, "assessment": {**rec["assessment"], "action": "舊動作", "srcHealth": "上次的健康狀態"}}
        out, changed = rejudge.record(stale, judge)
        self.assertTrue(changed)
        self.assertEqual(out["assessment"], {**rec["assessment"], "srcHealth": "上次的健康狀態"})

    def test_same_grade_changed_evidence_refreshes_both_languages_once(self):
        rec = archived("Neutral item")
        updated, changed = rejudge.record({**rec, "corroboration": 3}, judge)
        self.assertTrue(changed)
        self.assertEqual(updated["admiralty"], rec["admiralty"])
        self.assertIn("3 個來源", updated["admiraltyBasis"]["credZh"])
        self.assertIn("3 feeds", updated["admiraltyBasis"]["credEn"])
        self.assertEqual(rejudge.record(updated, judge), (updated, False))

    def test_refresh_stale_basis_even_with_same_grade(self):
        rec = archived("Quanta hit by ransomware attack")
        reworded = {**rec, "admiraltyBasis": {**rec["admiraltyBasis"], "relZh": "上次的理由文字"}}
        self.assertEqual(rejudge.record(reworded, judge), (rec, True))
        for axis, grade in (("rel", "F"), ("cred", 6)):
            with self.subTest(axis):
                regraded = {**rec, "admiraltyBasis": {**rec["admiraltyBasis"], axis: grade}}
                out, changed = rejudge.record(regraded, judge)
                self.assertTrue(changed)
                self.assertEqual(out["admiraltyBasis"], rec["admiraltyBasis"])

    def test_empty_values_and_tag_order_do_not_count_as_a_change(self):     # 決議 R3:舊紀錄只因缺欄位不得整月改寫
        rec = archived("Quanta hit by ransomware attack")
        legacy = {k: v for k, v in rec.items() if k not in ("claimGroup", "confirmationRetractions")}
        legacy["tags"] = list(reversed(rec["tags"]))
        out, changed = rejudge.record(legacy, judge)
        self.assertFalse(changed)
        self.assertIs(out, legacy, "沒變就回原物件")

    def test_an_archived_darkweb_record_keeps_its_stored_victims(self):        # §7.2 暗網例外、決議 N-7
        rec = {"id": "leak-1", "title": "[受害者 已遮蔽#abc123] — claimed by qilin", "summary": "", "assets": "",
               "url": "https://www.ransomware.live", "tags": ["darkweb", "ransom", "leak", "taiwan"],
               "sourceTags": ["darkweb", "ransom", "leak"], "sourceKey": "ransomware_live", "victimName": "[受害者 已遮蔽#abc123]",
               "group": "qilin", "date": "2026-11-10T01:00:00+00:00", "corroboration": 1, "sources": [],
               "matchedCompanies": [{"sector": "big5", "id": "inventec", "zh": "英業達", "en": "Inventec"}], "sectors": ["big5"]}
        out, _ = rejudge.record(rec, judge)
        self.assertEqual(([c["id"] for c in out["matchedCompanies"]], out["sectors"]), (["inventec"], ["big5"]))
        self.assertEqual((out["priority"], out["priorityRule"]), ("P1", "R-COMPANY-VERIFY"))

    def masked_claim(self, tags, **extra):
        masked = "[受害者 已遮蔽#f41b48]"
        return {"id": "leak-2", "title": f"{masked} — claimed by hyflock", "summary": "", "assets": "",
                "url": "https://www.ransomlook.io/recent", "tags": ["darkweb", "ransom", "leak", *tags],
                "sourceTags": ["darkweb", "ransom", "leak"], "sourceKey": "ransomlook", "victimName": masked, "group": "hyflock",
                "date": "2026-11-18T09:16:37+00:00", "corroboration": 1, "sources": [], "matchedCompanies": [], "sectors": [],
                **extra}

    def test_an_archived_darkweb_record_keeps_keyword_tags_judged_before_masking(self):   # §7.2 暗網例外;#110 發現
        # 不在監控名單、但收集當時由遮蔽前的受害者名稱判出 taiwan/msft/ot;遮罩後的文字已無從重算
        rec = self.masked_claim(["taiwan", "msft", "ot"])
        self.assertEqual(judge(judgment.strip_derived_tags(rec), True)["tags"], ["darkweb", "ransom", "leak"],
                         "前提:遮罩後的文字判不出這三個標籤")
        out, _ = rejudge.record(rec, judge)
        self.assertTrue({"taiwan", "msft", "ot"} <= set(out["tags"]))

    def test_keeping_the_keyword_tags_is_stable_across_rounds(self):
        first, _ = rejudge.record(self.masked_claim(["taiwan"]), judge)
        self.assertEqual(rejudge.record(first, judge), (first, False))

    def test_a_darkweb_record_without_those_tags_does_not_gain_them(self):
        out, _ = rejudge.record(self.masked_claim([]), judge)
        self.assertFalse({"taiwan", "msft", "ot"} & set(out["tags"]))

    def test_a_kept_tag_that_is_also_a_source_tag_is_not_duplicated(self):
        # 帶一個舊規則留下的 vuln,讓標籤集合真的改變、新判定的標籤整份寫回(集合相同時沿用原清單)
        rec = self.masked_claim(["taiwan", "vuln"], sourceTags=["darkweb", "ransom", "leak", "taiwan"])
        out, changed = rejudge.record(rec, judge)
        self.assertTrue(changed and "vuln" not in out["tags"], "前提:標籤由新判定寫回")
        self.assertEqual(out["tags"].count("taiwan"), 1)

    def test_a_stale_taiwan_tag_on_a_news_record_is_still_stripped(self):      # 只有暗網紀錄沿用 taiwan
        rec = archived("Acme Corp hit by ransomware attack")
        self.assertNotIn("taiwan", rec["tags"], "前提:現行規則判不出臺灣")
        out, changed = rejudge.record({**rec, "tags": [*rec["tags"], "taiwan"]}, judge)
        self.assertTrue(changed)
        self.assertNotIn("taiwan", out["tags"])

    def test_a_company_added_to_the_watchlist_is_attributed_on_rejudge(self):   # INV-12 延後部分
        rec = archived("Acme Chip Works hit by ransomware attack")
        self.assertEqual(rec["matchedCompanies"], [], "前提:原名單沒有這家公司")
        data = Watchlist.load().data
        semi = next(g for g in data["groups"] if g["id"] == "semiconductor")
        added = {**semi, "companies": [*semi["companies"], {"id": "acmechip", "zh": "艾克米晶片", "en": "Acme Chip Works",
                                                          "sub": "foundry", "aliases_zh": ["艾克米晶片"],
                                                          "aliases_en": ["acme chip works"], "domains": []}]}
        wl = Watchlist({**data, "groups": [added if g is semi else g for g in data["groups"]]})
        ctx = judgment.JudgmentContext(wl, Ledger({}))
        book = cf.ConfirmationBook(cf.parse_confirmations({"schemaVersion": 1, "confirmations": []}, NOW), ctx)
        out, changed = rejudge.record(rec, lambda it, keep: judge_item(it, ctx, {}, book, keep_attribution=keep))
        self.assertTrue(changed)
        self.assertEqual([c["id"] for c in out["matchedCompanies"]], ["acmechip"])
        self.assertEqual(out["sectors"], ["semiconductor"])



def stale(rec, **dates_):
    """一筆舊規則判出的紀錄:多了衍生標籤 vuln、優先序是 P3。"""
    return {**rec, "tags": [*rec["tags"], "vuln"], "priority": "P3", "priorityRule": "R-RESEARCH", **dates_}


class ArchiveTest(unittest.TestCase):
    """整份封存的重判(§7.2:120 天內重判並回寫;第 03 張決議 D6:沒變的月份不改寫)。"""

    def test_records_within_120_days_are_rejudged_and_only_changed_months_are_reported(self):
        rec = archived("Quanta hit by ransomware attack")
        months = {"2026-10": {"n1": stale(rec, date="2026-10-20T01:00:00+00:00")},
                  "2026-11": {"n2": {**rec, "id": "n2"}}}                          # 已是現行判定
        out, changed, _, _ = rejudge.archive(rejudge_stored(months), set(), judge, NOW)
        self.assertEqual(changed, {"2026-10"})
        self.assertEqual((out["2026-10"]["n1"]["priority"], out["2026-10"]["n1"]["priorityRule"]), ("P1", "R-WATCH-HIT"))
        self.assertIs(out["2026-11"]["n2"], months["2026-11"]["n2"])

    def test_records_past_120_days_and_this_rounds_items_are_left_alone(self):   # §7.2「120 天內」;本輪由合併覆寫
        rec = archived("Quanta hit by ransomware attack")
        # 臺北現在 2026-11-19 12:00 往回 120 天 = 2026-07-22 12:00(臺北)= 2026-07-22 04:00Z
        inside = stale(rec, id="in", date="2026-07-22T04:00:00+00:00")
        outside = stale(rec, id="out", date="2026-07-22T03:59:59+00:00")
        current = stale(rec, id="cur")
        months = {"2026-07": {"in": inside, "out": outside}, "2026-11": {"cur": current}}
        out, changed, _, _ = rejudge.archive(rejudge_stored(months), {"cur"}, judge, NOW)
        self.assertEqual(out["2026-07"]["in"]["priority"], "P1")
        self.assertIs(out["2026-07"]["out"], outside)
        self.assertIs(out["2026-11"]["cur"], current)
        self.assertEqual(changed, {"2026-07"})
        _, _, recent, _ = rejudge.archive(rejudge_stored(months), {"cur"}, judge, NOW)
        self.assertEqual([r["id"] for r in recent], ["in"], "交給歷史事件重驗的:120 天內、不在本輪、重判過的紀錄")

    def test_incomplete_records_are_not_rejudged(self):                      # 同舊系統:無從判斷,保留原樣
        rec = stale(archived("Quanta hit by ransomware attack"))
        broken = {"no-source": {**rec, "id": "no-source", "sourceKey": None},
                  "tags-not-list": {**rec, "id": "tags-not-list", "tags": "vuln"},
                  "no-title": {k: v for k, v in {**rec, "id": "no-title"}.items() if k != "title"}}
        out, changed, _, _ = rejudge.archive(rejudge_stored({"2026-11": broken}), set(), judge, NOW)
        self.assertEqual((changed, out["2026-11"]), (set(), broken))

    def test_an_undated_or_unreadable_date_is_left_alone(self):              # §5.2 型別容錯
        rec = archived("Quanta hit by ransomware attack")
        odd = {"2026-11": {"a": stale(rec, id="a", date="昨天"), "b": stale(rec, id="b", date=None)}}
        out, changed, _, _ = rejudge.archive(rejudge_stored(odd), set(), judge, NOW)
        self.assertEqual((changed, out["2026-11"]), (set(), odd["2026-11"]))



class FailureTest(unittest.TestCase):
    """INV-16:重判失敗時退回原判定並警示;一筆失敗不得讓整輪中止(M4 第 21 張)。"""

    @staticmethod
    def failing_on(bad_id):
        def judge_or_fail(item, keep_attribution=False):
            if item["id"] == bad_id:
                raise TypeError("boom")
            return judge(item, keep_attribution)
        return judge_or_fail

    def test_an_archived_record_that_fails_is_kept_as_is_and_not_handed_to_event_rejudge(self):
        rec = archived("Quanta hit by ransomware attack")
        bad, good = stale(rec, id="bad"), stale(rec, id="good")
        out, changed, recent, failed = rejudge.archive(rejudge_stored({"2026-11": {"bad": bad, "good": good}}), set(),
                                                       self.failing_on("bad"), NOW)
        self.assertIs(out["2026-11"]["bad"], bad)
        self.assertEqual(out["2026-11"]["good"]["priority"], "P1")
        self.assertEqual(([r["id"] for r in recent], changed, failed), (["good"], {"2026-11"}, [("bad", "TypeError")]))

    def test_a_month_whose_only_rejudged_record_fails_is_not_reported_as_changed(self):
        bad = stale(archived("Quanta hit by ransomware attack"), id="bad")
        _, changed, recent, failed = rejudge.archive(rejudge_stored({"2026-10": {"bad": bad}}), set(), self.failing_on("bad"), NOW)
        self.assertEqual((changed, recent, failed), (set(), [], [("bad", "TypeError")]))

    def test_a_record_of_the_wrong_shape_fails_in_the_real_judgment_chain_like_any_other_error(self):
        bad = stale(archived("Quanta hit by ransomware attack"), id="bad", summary=123)
        out, changed, recent, failed = rejudge.archive(rejudge_stored({"2026-11": {"bad": bad}}), set(), judge, NOW)
        self.assertIs(out["2026-11"]["bad"], bad)
        self.assertEqual((changed, recent, failed), (set(), [], [("bad", "TypeError")]))

    def test_a_carry_candidate_that_fails_is_not_carried(self):
        prev = {"v1": vuln("v1"), "v2": vuln("v2")}
        got, failed = rejudge.carried(prev, {}, set(), self.failing_on("v1"), NOW)
        self.assertEqual(([i["id"] for i in got], failed), (["v2"], [("v1", "TypeError")]))

    def test_a_carry_candidate_that_fails_the_probe_is_not_carried(self):
        prev = {"v1": vuln("v1"), "v2": vuln("v2")}
        got, failed = rejudge.carried(prev, {}, set(), judge, NOW, probe=self.failing_on("v1"))
        self.assertEqual(([i["id"] for i in got], failed), (["v2"], [("v1", "TypeError")]))


VULN = "Quanta server BMC vulnerability CVE-2026-1234 patched"


def vuln(iid="v1", date="2026-11-10T01:00:00+00:00", title=VULN):
    return {**archived(title), "id": iid, "date": date, "isNew": True}


class CarriedTest(unittest.TestCase):
    """§6.11:監控名單廠商的產品漏洞滾出來源視窗時,自上一輪與封存延續 30 天;延續前先以現行規則重判。"""

    def test_a_watchlist_vendor_vulnerability_missing_this_round_is_carried_and_not_new(self):
        prev = vuln()
        got, _ = rejudge.carried({"v1": prev}, {}, set(), judge, NOW)
        self.assertEqual([i["id"] for i in got], ["v1"])
        self.assertIs(got[0]["isNew"], False)                                   # 第 05 張延後的部分
        self.assertNotIn("firstSeen", got[0])
        self.assertTrue(prev["isNew"], "不改呼叫端的上一輪物件(它是升降級的比較基準)")

    def test_only_vendor_vulnerabilities_not_in_this_round_and_within_30_days_are_carried(self):   # §6.11
        # 臺北現在往回 30 天 = 2026-10-20 04:00Z
        prev = {"in": vuln("in", "2026-10-20T04:00:00+00:00"), "old": vuln("old", "2026-10-20T03:59:59+00:00"),
                "cur": vuln("cur"), "news": {**archived("Quanta hit by ransomware attack"), "id": "news"},
                "nodate": vuln("nodate", None), "other": {**archived("Generic router vulnerability CVE-2026-9999 patched"), "id": "other"}}
        self.assertIn("vuln", prev["other"]["tags"], "前提:是漏洞")
        self.assertEqual(prev["other"]["matchedCompanies"], [], "前提:不是監控名單廠商")
        got, _ = rejudge.carried(prev, {}, {"cur"}, judge, NOW)
        self.assertEqual([i["id"] for i in got], ["in"])

    def test_a_stale_vulnerability_tag_is_stripped_before_deciding_to_carry(self):   # §6.11「延續前先以現行規則重判」
        incident = {**archived("Quanta hit by ransomware attack"), "id": "x"}
        stale_ = {**incident, "tags": [*incident["tags"], "vuln"]}                 # 舊規則誤標為漏洞
        self.assertEqual(rejudge.carried({"x": stale_}, {}, set(), judge, NOW), ([], []))

    def test_archived_candidates_are_carried_too_and_last_round_wins(self):   # §6.11「自上一輪與封存」
        prev = {"both": {**vuln("both"), "summary": "上一輪的摘要"}}
        archived_ = {"both": {**vuln("both"), "summary": "封存的摘要"}, "arch": vuln("arch")}
        got = {i["id"]: i for i in rejudge.carried(prev, archived_, set(), judge, NOW)[0]}
        self.assertEqual(sorted(got), ["arch", "both"])
        self.assertEqual(got["both"]["summary"], "上一輪的摘要")

    def test_candidates_are_screened_with_the_probe_and_only_carried_ones_are_judged_for_real(self):   # §6.11
        calls = []

        def counted(item, keep=False):
            calls.append(item["id"])
            return judge(item, keep)
        prev = {"v1": vuln(), "news": {**archived("Quanta hit by ransomware attack"), "id": "news"}}
        got, _ = rejudge.carried(prev, {}, set(), counted, NOW, probe=judge)
        self.assertEqual(([i["id"] for i in got], calls), (["v1"], ["v1"]), "沒加回的候選不得經本輪的判定(確認命中不計入)")


if __name__ == "__main__":
    unittest.main()
