"""KPI 事件分類、事件紀錄與計數(SPEC §6.8、§5.7、INV-04、INV-28;AC-K01～K09、AC-R03、R04、R24;M2 第 07 張)。

分類用真實名單與真實判定鏈(`judge_item`);預期值取自規格,不從程式算。
"""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import claims, confirmations as cf, events, judgment  # noqa: E402
from collector.judge_chain import judge_item  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

UTC = timezone.utc
CTX = judgment.JudgmentContext(Watchlist.load(), Ledger({}))
NOW = datetime(2026, 11, 19, 4, 0, tzinfo=UTC)          # 臺北 2026-11-19 12:00
WHEN = "2026-11-18T01:00:00+00:00"


def judged(item, *rows, corroboration=None):
    book = cf.ConfirmationBook(cf.parse_confirmations({"schemaVersion": 1, "confirmations": list(rows)}, NOW), CTX)
    if corroboration is not None:
        item = {**item, "corroboration": corroboration}
    return judge_item(item, CTX, {}, book)


def leak_claim(**extra):
    return {"id": "leak-1", "title": "Inventec — claimed by qilin", "summary": "", "url": "https://example.com/leak-1",
            "assets": "", "tags": ["darkweb", "ransom", "leak"], "sourceKey": "ransomware_live", "victimName": "Inventec",
            "group": "qilin", "date": WHEN, **extra}


def news(title, summary="", **extra):
    return {"id": "news-1", "title": title, "summary": summary, "url": "https://example.com/n", "assets": "",
            "tags": [], "sourceKey": "news_ithome", "tier": 4, "date": WHEN, **extra}


class EventKindsTest(unittest.TestCase):
    def test_a_single_aggregator_claim_on_a_watchlist_company_counts_only_as_unverified(self):   # AC-R03、INV-04
        item = judged(leak_claim())
        self.assertEqual((item["priority"], item["priorityRule"]), ("P1", "R-COMPANY-VERIFY"), "前提")
        self.assertEqual(events.event_kinds(item, CTX), ["unverified"])

    def test_a_dual_aggregator_claim_still_counts_only_as_unverified(self):     # AC-R04
        item = judged(leak_claim(), corroboration=2)
        self.assertEqual((item["admiralty"], item["priority"]), ("D3", "P1"), "前提:雙聚合器 D3,仍是 P1")
        self.assertEqual(events.event_kinds(item, CTX), ["unverified"])

    def test_a_confirmed_claim_counts_as_a_ransom_leak_of_its_group(self):     # §6.8 第 5、6 步
        row = {"match": {"company": "英業達", "group": "qilin"}, "status": "confirmed", "evidence_type": "VICTIM_STATEMENT",
               "evidence_urls": ["https://example.com/statement"], "confirmed_at": "2026-11-18T09:00:00+08:00",
               "confirmed_by": "CSIRT-A1"}
        item = judged(leak_claim(), row)
        self.assertEqual(item["priority"], "P0", "前提:獨立確認後 P0")
        self.assertEqual(events.event_kinds(item, CTX), ["big5", "ransomLeak"])

    def test_a_vpn_breach_of_a_watchlist_company_is_an_incident_not_a_vulnerability(self):   # AC-R24
        item = judged(news("仁寶遭駭客利用 VPN 漏洞入侵，客戶資料外洩"))
        self.assertNotIn("vuln", item["tags"])
        self.assertIn("big5", events.event_kinds(item, CTX))

    def test_a_big5_incident_with_only_an_electronics_keyword_is_not_counted_as_ems(self):   # AC-K05、§6.8 第 7 步
        item = judged(news("Quanta hit by ransomware attack",
                           "Taiwanese electronics manufacturer Quanta confirmed a ransomware attack"))
        self.assertEqual(events.event_kinds(item, CTX), ["big5", "ransomLeak"])

    def test_a_company_mentioned_only_in_the_summary_is_not_a_victim(self):    # INV-12:順帶提及者不算
        item = judged(news("Foxconn hit by ransomware", "The attack also affected supplier Quanta"))
        self.assertEqual(events.event_kinds(item, CTX), ["ems", "ransomLeak"])

    def test_vulnerabilities_and_mere_mentions_are_not_events(self):          # §6.8 第 1、4 步
        vuln = judged(news("Quanta server BMC vulnerability CVE-2026-1234 patched", tags=["vuln"]))
        mention = judged(news("Quanta announces new AI server lineup"))
        self.assertEqual((events.event_kinds(vuln, CTX), events.event_kinds(mention, CTX)), ([], []))

    def test_a_vulnerability_item_is_not_counted_even_with_breach_semantics(self):   # §6.8 第 1 步
        item = judged(news("Quanta hit by ransomware attack", tags=["vuln"]))
        self.assertTrue(events.facts_of(item, CTX)["isIncident"], "前提:有受害語意")
        self.assertEqual(events.event_kinds(item, CTX), [])

    def test_a_breach_outside_the_watched_sectors_is_not_counted(self):        # §6.8 第 2 步
        item = judged(news("Acme Corp hit by ransomware attack"))
        self.assertTrue(events.facts_of(item, CTX)["isIncident"], "前提:有受害語意")
        self.assertEqual(events.event_kinds(item, CTX), [])

    def test_a_taiwan_sector_keyword_alone_brings_in_its_group(self):          # §6.8 第 6 步:產業關鍵字(臺灣語境)
        item = judged(news("Chipmaker hit by ransomware in Taiwan"))
        self.assertEqual(events.facts_of(item, CTX)["victimGroups"], [], "前提:沒有受害公司")
        self.assertEqual(events.event_kinds(item, CTX), ["ransomLeak", "semi"])

    def test_a_structural_taiwan_victim_brings_in_the_sector_without_taiwan_in_the_text(self):   # §6.8 第 6 步
        # leak-site 受害者國別為 TW:臺灣關聯由結構化欄位確立,文字不必出現 Taiwan(`sector_match(tw=True)`)
        item = leak_claim(id=claims.claim_id("qilin", "Acme Chip Works"), title="Acme Chip Works — claimed by qilin",
                          victimName="Acme Chip Works", victimCountry="TW", summary="Leading chipmaker; data published")
        row = {"match": {"id": item["id"]}, "status": "confirmed", "evidence_type": "VICTIM_STATEMENT",
               "evidence_urls": ["https://example.com/s"], "confirmed_at": "2026-11-18T09:00:00+08:00",
               "confirmed_by": "CSIRT-A1"}
        confirmed = judged(item, row)
        self.assertNotIn("taiwan", judgment.item_text(confirmed).lower(), "前提:文字沒有 Taiwan")
        self.assertEqual(events.event_kinds(confirmed, CTX), ["ransomLeak", "semi"])


class ClassifyTest(unittest.TestCase):
    """真實名單做不出來的組合,直接餵衍生量(附錄 E 探針的同一個介面)。"""

    BASE = {"tags": [], "sectors": ["big5"], "confidence": "confirmed", "isIncident": True}

    def test_a_leak_tag_alone_counts_as_ransom_leak(self):                     # §6.8 第 5 步「ransom 或 leak」
        got = events.classify({**self.BASE, "tags": ["leak"], "victimGroups": ["big5"]}, CTX.watchlist)
        self.assertEqual(got, ["big5", "ransomLeak"])

    def test_suppression_needs_a_victim_company_of_the_suppressing_group(self):   # §6.8 第 7 步「受害公司中有 A 的公司」
        got = events.classify({**self.BASE, "keywordSectors": ["big5", "electronics"]}, CTX.watchlist)
        self.assertEqual(got, ["big5", "ems"])


def custom_watchlist(*groups):
    """只有指定群組的名單(群組 id、`kpiKey` 刻意與預設資料集不同,證明分類讀名單而非寫死)。"""
    keywords = {"sector": {}, "msft": [], "taiwan": [], "ransom": [], "ot": [], "edge": []}
    return Watchlist({"schemaVersion": 1, "keywords": keywords, "groups": [
        {"id": gid, "kpiKey": kpi, "zh": gid, "en": gid, "companies": [{"id": f"{gid}-co", "zh": gid, "en": gid}],
         **({"suppressKeywordOnly": list(suppress)} if suppress else {})} for gid, kpi, suppress in groups]})


BANK_GROUP = {"id": "bank", "kpiKey": "bank", "zh": "銀行業", "en": "Banking",
              "subsectors": [{"id": "retail", "zh": "零售銀行", "en": "Retail banking"}],
              "companies": [{"id": "acmebank", "zh": "甲乙銀行", "en": "Acme Bank", "aliases_en": ["Acme Bank"]}]}


def bank_watchlist():
    """AC-W01 的名單:只有 bank 一個群組;關鍵字表沿用預設名單(勒索等標籤才判得出來),不帶產業關鍵字。"""
    return Watchlist({"schemaVersion": 1, "keywords": {**CTX.watchlist.data["keywords"], "sector": {}},
                      "groups": [BANK_GROUP]})


class CustomGroupsTest(unittest.TestCase):
    """AC-W03:群組 A 宣告 `suppressKeywordOnly: [B]`(§5.8、§6.8 第 7 步;M2 第 09 張)。"""

    WL = custom_watchlist(("bankA", "kpiA", ["insB"]), ("insB", "kpiB", []), ("telC", "kpiC", []))
    BASE = {"tags": [], "sectors": ["bankA"], "confidence": "confirmed", "isIncident": True}

    def kinds(self, victims, keyword_sectors):
        return events.classify({**self.BASE, "victimGroups": victims, "keywordSectors": keyword_sectors}, self.WL)

    def test_b_brought_in_only_by_keyword_is_dropped_when_the_victims_are_only_in_a(self):
        self.assertEqual(self.kinds(["bankA"], ["insB"]), ["kpiA"])

    def test_b_counts_when_a_victim_company_of_b_is_also_hit(self):
        self.assertEqual(self.kinds(["bankA", "insB"], ["insB"]), ["kpiA", "kpiB"])

    def test_a_group_that_a_does_not_suppress_is_still_counted(self):
        self.assertEqual(self.kinds(["bankA"], ["insB", "telC"]), ["kpiA", "kpiC"])

    def test_suppression_is_one_way_b_victims_do_not_drop_a_keyword(self):
        self.assertEqual(self.kinds(["insB"], ["bankA"]), ["kpiA", "kpiB"])

    def test_a_single_group_list_counts_its_own_kpi_key(self):                 # AC-W01 的分類部分
        got = events.classify({**self.BASE, "tags": ["ransom"], "victimGroups": ["bank"]}, bank_watchlist())
        self.assertEqual(got, ["bank", "ransomLeak"])


class UpdateTest(unittest.TestCase):
    """`history.events` 的更新(§5.7、INV-28、AC-K08)。"""

    def test_an_event_is_recorded_with_the_taipei_date_kinds_title_priority_and_victims(self):   # §5.7
        item = judged(news("Quanta hit by ransomware attack " + "x" * 200, date="2026-11-17T20:00:00+00:00"))
        got = events.update({}, [item], CTX, NOW)
        self.assertEqual(got, {"news-1": {"date": "2026-11-18", "kinds": ["big5", "ransomLeak"],     # 20:00Z = 臺北隔天
                                          "title": item["title"][:120], "priority": item["priority"],
                                          "companies": ["quanta"]}})

    def test_an_item_that_is_no_longer_an_event_is_removed_and_others_are_kept(self):   # AC-K08、INV-28
        stale = {"date": "2026-11-10", "kinds": ["big5"], "title": "舊判定", "priority": "P1", "companies": ["quanta"]}
        other = dict(stale, title="本輪沒出現的事件")
        mention = judged(news("Quanta announces new AI server lineup"))
        got = events.update({"news-1": stale, "old-1": other}, [mention], CTX, NOW)
        self.assertEqual(got, {"old-1": other})

    def test_events_of_ids_merged_into_a_card_are_dropped_so_the_fact_counts_once(self):   # M2 第 12 張決議 E5③
        absorbed = {"date": "2026-11-10", "kinds": ["big5"], "title": "被併入的卡", "priority": "P1", "companies": []}
        card = judged(news("Quanta hit by ransomware attack"))
        got = events.update({"news-0": absorbed, "keep": absorbed}, [{**card, "mergedIds": ["news-0"]}], CTX, NOW)
        self.assertEqual(sorted(got), ["keep", "news-1"])

    def test_events_past_the_retention_are_dropped(self):                      # §5.1、eventRetentionDays = 120
        def ev(day):
            return {"date": day, "kinds": ["big5"], "title": day, "priority": "P1", "companies": ["quanta"]}
        # 同封存與舊系統:臺北現在往回 120 天的那一天(2026-07-22)還在保留期內,再早一天刪
        got = events.update({"keep": ev("2026-07-22"), "drop": ev("2026-07-21")}, [], CTX, NOW)
        self.assertEqual(list(got), ["keep"])

    def test_only_victim_companies_are_recorded_not_those_mentioned_in_passing(self):   # INV-12
        item = judged(news("Foxconn hit by ransomware", "The attack also affected supplier Quanta"))
        self.assertEqual(len(item["matchedCompanies"]), 2, "前提:摘要另提到廣達")
        self.assertEqual(events.update({}, [item], CTX, NOW)["news-1"]["companies"], ["foxconn"])

    def test_an_unverified_claim_records_its_normalised_group_and_others_do_not(self):   # §5.7 `group`
        claim = judged(leak_claim(group="Qilin"))
        confirmed = judged(news("Quanta hit by ransomware attack"))
        got = events.update({}, [claim, confirmed], CTX, NOW)
        self.assertEqual(got["leak-1"]["group"], "qilin")
        self.assertNotIn("group", got["news-1"])

    def test_a_darkweb_event_is_masked_before_it_is_recorded(self):           # 決議 K1、§10.3;承接第 02 張第 1 項
        item = judged(leak_claim(title="Inventec — claimed by qilin, contact ops@inventec.com"))
        title = events.update({}, [item], CTX, NOW)["leak-1"]["title"]
        self.assertNotIn("Inventec", title)
        self.assertNotIn("ops@inventec.com", title)
        self.assertRegex(title, r"\[受害者 已遮蔽#[0-9a-f]{6}\]")



KEYS = ["ransomLeak", "unverified", "big5", "semi", "ems"]


def ev(day, kinds=("big5",), companies=("quanta",), **extra):
    return {"date": day, "kinds": list(kinds), "title": "t", "priority": "P1", "companies": list(companies), **extra}


def count(*evs):
    return events.count({f"e{n}": e for n, e in enumerate(evs)}, KEYS, NOW)


class CountTest(unittest.TestCase):
    """KPI 以件計(§6.8 計數;臺北今天 2026-11-19,窗口 2026-10-21～11-19)。"""

    def test_three_reports_of_one_incident_within_seven_days_count_once(self):   # AC-K01
        self.assertEqual(count(ev("2026-11-10"), ev("2026-11-12"), ev("2026-11-15")),
                         {"ransomLeak": 0, "unverified": 0, "big5": 1, "semi": 0, "ems": 0})

    def test_merging_is_measured_from_the_first_report_seven_days_merge_eight_do_not(self):   # AC-K02、K09
        self.assertEqual(count(ev("2026-11-01"), ev("2026-11-08"))["big5"], 1)      # 相隔 7 個曆日:併件
        self.assertEqual(count(ev("2026-11-01"), ev("2026-11-09"))["big5"], 2)      # 相隔 8 個曆日:另一件
        # 從首則起算,不是從上一則:11-01、11-06、11-10 → 11-10 距首則 9 天,另計
        self.assertEqual(count(ev("2026-11-01"), ev("2026-11-06"), ev("2026-11-10"))["big5"], 2)

    def test_sector_only_events_without_a_company_each_count(self):           # §6.8「無監控公司者各自計件」
        self.assertEqual(count(ev("2026-11-10", ["semi"], []), ev("2026-11-11", ["semi"], []))["semi"], 2)

    def test_kinds_outside_the_kpi_keys_are_ignored(self):                   # 名單改了群組後的舊事件(第 09 張)
        got = count(ev("2026-11-10", ["gone"], []), ev("2026-11-10", ["gone"], ["quanta"]))
        self.assertEqual(got, dict.fromkeys(KEYS, 0))

    def test_the_window_is_thirty_taipei_days_old_reports_do_not_absorb_new_ones_and_future_is_excluded(self):   # AC-K06
        self.assertEqual(count(ev("2026-10-21"))["big5"], 1)                         # 今天往回 29 天:窗口第一天
        self.assertEqual(count(ev("2026-10-20"))["big5"], 0)                         # 窗口外
        self.assertEqual(count(ev("2026-11-20"))["big5"], 0)                         # 未來日期不計
        # 窗口外 10-18 的首則不得吃掉窗口內 10-22 的報導(相隔 4 天,若先分群會併掉)
        self.assertEqual(count(ev("2026-10-18"), ev("2026-10-22"))["big5"], 1)

    def test_today_is_the_taipei_date(self):                                  # 臺北 11-19 01:00 = UTC 11-18 17:00
        late = datetime(2026, 11, 18, 17, 0, tzinfo=UTC)
        self.assertEqual(events.count({"e": ev("2026-11-19")}, KEYS, late)["big5"], 1)

    def test_reports_are_grouped_in_date_order_whatever_the_stored_order(self):
        # 由首則 11-01 起算:11-06 併入,11-09 距首則 8 天另計 → 2 件;照存放順序先看 11-09 會變成 1 件
        self.assertEqual(count(ev("2026-11-09"), ev("2026-11-01"), ev("2026-11-06"))["big5"], 2)

    def test_an_unknown_group_takes_the_first_named_group_so_a_second_group_is_a_new_claim(self):   # §6.8
        story = ev("2026-11-10", ["unverified"], group="")
        self.assertEqual(count(story, ev("2026-11-11", ["unverified"], group="qilin"),
                               ev("2026-11-12", ["unverified"], group="akira"))["unverified"], 2)

    def test_the_leak_card_and_news_card_of_one_claim_count_once(self):        # AC-K03
        leak = ev("2026-11-10", ["unverified"], group="qilin")
        story = ev("2026-11-12", ["unverified"], group="")                   # 新聞認不出集團:可與窗內任一集團合併
        self.assertEqual(count(leak, story)["unverified"], 1)

    def test_one_company_claimed_by_two_groups_counts_twice(self):            # AC-K04
        self.assertEqual(count(ev("2026-11-10", ["unverified"], group="qilin"),
                               ev("2026-11-11", ["unverified"], group="akira"))["unverified"], 2)

    def test_legacy_claims_without_a_group_each_count_and_the_claim_window_is_seven_days(self):   # §6.8
        self.assertEqual(count(ev("2026-11-10", ["unverified"]), ev("2026-11-11", ["unverified"]))["unverified"], 2)
        self.assertEqual(count(ev("2026-11-01", ["unverified"], group="qilin"),
                               ev("2026-11-08", ["unverified"], group="qilin"))["unverified"], 1)
        self.assertEqual(count(ev("2026-11-01", ["unverified"], group="qilin"),
                               ev("2026-11-09", ["unverified"], group="qilin"))["unverified"], 2)


class TrendTest(unittest.TestCase):
    """KPI 走勢(§5.3、§6.8「每件記在其首則報導日」、AC-K07;M2 第 08 張)。臺北今天 2026-11-19。"""

    def trend(self, *evs, now=NOW):
        return events.trend({f"e{n}": e for n, e in enumerate(evs)}, KEYS, now)

    def test_the_days_are_the_thirty_taipei_days_of_the_kpi_window_oldest_first(self):
        got = self.trend()
        self.assertEqual(len(got["days"]), 30)
        self.assertEqual((got["days"][0], got["days"][-1]), ("2026-10-21", "2026-11-19"))
        self.assertEqual(got["series"], {k: [0] * 30 for k in KEYS})

    def test_today_is_the_taipei_date(self):                                  # 臺北 11-19 01:00 = UTC 11-18 17:00
        got = self.trend(now=datetime(2026, 11, 18, 17, 0, tzinfo=UTC))
        self.assertEqual(got["days"][-1], "2026-11-19")

    def test_each_incident_is_on_its_first_report_day_and_merged_reports_are_not_counted_again(self):   # §6.8
        got = self.trend(ev("2026-11-10"), ev("2026-11-12"), ev("2026-11-15"),            # 一件(AC-K01)
                         ev("2026-11-19", ["semi"], []))                                   # 沒有公司:各自計件
        day = got["days"].index
        self.assertEqual([n for n in got["series"]["big5"] if n], [1])
        self.assertEqual(got["series"]["big5"][day("2026-11-10")], 1)
        self.assertEqual(got["series"]["semi"][day("2026-11-19")], 1)

    def test_each_series_sums_to_its_kpi_and_days_outside_the_window_are_left_out(self):   # AC-K07、AC-K06
        evs = [ev("2026-10-20"), ev("2026-10-21"), ev("2026-11-01"), ev("2026-11-20"),      # 窗口外、首日、另一件、未來
               ev("2026-11-05", ["unverified"], group="qilin"), ev("2026-11-06", ["unverified"], group=""),
               ev("2026-11-18", ["gone"], [])]                                              # 名單外的類別
        got = self.trend(*evs)
        sums = {k: sum(v) for k, v in got["series"].items()}
        self.assertEqual(sums, {"ransomLeak": 0, "unverified": 1, "big5": 2, "semi": 0, "ems": 0})
        self.assertEqual(sums, count(*evs))


if __name__ == "__main__":
    unittest.main()


class StatisticsOrderTest(unittest.TestCase):
    def test_absorbed_archive_item_cannot_return_after_its_owner(self):
        card = judged(news("Quanta hit by ransomware attack"))
        owner = dict(card, mergedIds=["alias"])
        alias = dict(card, id="alias", mergedIds=["older"])
        older = dict(card, id="older")
        for rows in ([owner, alias, older], [older, alias, owner]):
            self.assertEqual(list(events.update({}, rows, CTX, NOW)), [card["id"]])

    def test_reversed_archive_merge_keeps_one_owner_and_current_card_wins(self):
        a = dict(judged(news("Quanta hit by ransomware attack")), id="a", mergedIds=["b"])
        b = dict(a, id="b", mergedIds=["a"])
        for rows in ([a, b], [b, a]):
            self.assertEqual(list(events.update({}, rows, CTX, NOW)), ["a"])
            self.assertEqual(list(events.update({}, rows, CTX, NOW, current_ids={"b"})), ["b"])

    def test_company_and_kind_sets(self):
        self.assertEqual(count(ev("2026-11-01", companies=["a", "b"]),
                               ev("2026-11-02", companies=["b", "a", "a"]),
                               ev("2026-11-03", ["big5", "big5"], []))["big5"], 2)

    def test_same_day_ties_do_not_depend_on_history_order(self):
        def claim(day, group):
            return ev("2026-11-" + day, ["unverified"], group=group)
        first, a, b, last = claim("01", ""), claim("02", "a"), claim("02", "b"), claim("09", "a")
        for rows in ([first, a, b, last], [first, b, a, last]):
            self.assertEqual(count(*rows)["unverified"], 3)

    def test_non_string_group_is_legacy_even_on_a_tied_day(self):
        self.assertEqual(count(ev("2026-11-01", ["unverified"], group=1),
                               ev("2026-11-01", ["unverified"], group="qilin"))["unverified"], 2)
