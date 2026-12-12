"""雙聚合器交叉(SPEC §7.3、§6.3;INV-05、INV-13;AC-S11~S13;票 18)。

項目一律由兩個來源的 `build_item` 產生,與真實收集結果同形。全部用固定資料,不連外網。
"""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import darkweb_cross as dc, pii, ransomlook, ransomware_live as rlive  # noqa: E402

UTC = timezone.utc
POSTED = datetime(2026, 10, 30, 10, 0, tzinfo=UTC)
COVERED = {"ransomware_live": datetime(2026, 10, 25, tzinfo=UTC), "ransomlook": datetime(2026, 10, 25, tzinfo=UTC)}


def live(victim, group, posted=POSTED):
    return rlive.build_item({"victim": victim, "group": group}, posted)


def look(victim, group, posted=POSTED):
    return ransomlook.build_item({"post_title": victim, "group_name": group}, posted)


class SameClaimTest(unittest.TestCase):
    def test_same_claim_spelled_differently_becomes_one_card_with_corroboration_two(self):   # AC-S11
        out = dc.cross([live("Acme Widgets", "Storm")], [look("acme widgets", "storm")],
                       coverage=COVERED, prior={})
        self.assertEqual(len(out.items), 1)
        card = out.items[0]
        self.assertEqual(card["corroboration"], 2)
        self.assertEqual(card["id"], live("Acme Widgets", "Storm")["id"])
        self.assertEqual([s["name"] for s in card["sources"]], ["Ransomware.live", "RansomLook"])

    def test_posts_up_to_two_days_apart_are_the_same_claim(self):
        out = dc.cross([live("Acme Widgets", "storm", POSTED)],
                       [look("Acme Widgets", "storm", POSTED + timedelta(days=2))], coverage=COVERED, prior={})
        self.assertEqual([c["corroboration"] for c in out.items], [2])

    def test_posts_more_than_two_days_apart_do_not_corroborate_and_keep_one_card(self):
        out = dc.cross([live("Acme Widgets", "storm", POSTED)],
                       [look("Acme Widgets", "storm", POSTED - timedelta(days=2, seconds=1))],
                       coverage=COVERED, prior={})
        self.assertEqual([(c["sourceKey"], c["corroboration"]) for c in out.items], [("ransomware_live", 1)])
        self.assertEqual([s["name"] for s in out.items[0]["sources"]], ["Ransomware.live"])

    def test_ransomlook_posting_more_than_two_days_later_does_not_corroborate(self):
        out = dc.cross([live("Acme Widgets", "storm", POSTED)],
                       [look("Acme Widgets", "storm", POSTED + timedelta(days=2, seconds=1))],
                       coverage=COVERED, prior={})
        self.assertEqual([c["corroboration"] for c in out.items], [1])

    def test_partial_name_match_keeps_the_ransomware_live_id_and_records_the_other(self):
        a, b = live("Acmeco", "storm"), look("Acmeco Inc", "storm")
        self.assertNotEqual(a["id"], b["id"])
        out = dc.cross([a], [b], coverage=COVERED, prior={})
        self.assertEqual([(c["id"], c["corroboration"], c.get("mergedIds")) for c in out.items],
                         [(a["id"], 2, [b["id"]])])

    def test_partial_match_needs_six_characters_on_both_sides(self):
        out = dc.cross([live("Acmec", "storm")], [look("Acmec Inc", "storm")], coverage=COVERED, prior={})
        self.assertEqual([(c["victimName"], c["corroboration"]) for c in out.items],
                         [("Acmec", 1), ("Acmec Inc", 1)])
        out = dc.cross([live("Acmec Inc", "storm")], [look("Acmec", "storm")], coverage=COVERED, prior={})
        self.assertEqual([c["corroboration"] for c in out.items], [1, 1])

    def test_ransomlook_name_may_be_the_shorter_one(self):
        a, b = live("Acmeco Inc", "storm"), look("Acmeco", "storm")
        out = dc.cross([a], [b], coverage=COVERED, prior={})
        self.assertEqual([(c["id"], c["corroboration"], c.get("mergedIds")) for c in out.items],
                         [(a["id"], 2, [b["id"]])])

    def test_partial_match_still_needs_dates_close_together(self):
        out = dc.cross([live("Acmeco", "storm")], [look("Acmeco Inc", "storm", POSTED + timedelta(days=3))],
                       coverage=COVERED, prior={})
        self.assertEqual([c["corroboration"] for c in out.items], [1, 1])

    def test_partial_match_with_an_unrecognisable_name_on_either_side_does_not_corroborate(self):
        for a, b in (("******", "****** Acme"), ("****** Acme", "******")):
            with self.subTest(live=a, look=b):
                out = dc.cross([live(a, "storm")], [look(b, "storm")], coverage=COVERED, prior={})
                self.assertEqual([c["corroboration"] for c in out.items], [1, 1])

    def test_partial_match_still_needs_the_same_group(self):
        out = dc.cross([live("Acmeco", "storm")], [look("Acmeco Inc", "akira")], coverage=COVERED, prior={})
        self.assertEqual([c["corroboration"] for c in out.items], [1, 1])

    def test_unrecognisable_victim_names_never_corroborate_each_other(self):
        out = dc.cross([live("**********", "storm")], [look("**********", "storm")], coverage=COVERED, prior={})
        self.assertEqual([(c["sourceKey"], c["corroboration"]) for c in out.items], [("ransomware_live", 1)])

    def test_exact_match_records_no_merged_ids(self):
        out = dc.cross([live("Acme Widgets", "Storm")], [look("acme widgets", "storm")], coverage=COVERED, prior={})
        self.assertNotIn("mergedIds", out.items[0])

    def test_claim_seen_by_only_one_aggregator_is_kept_single_source(self):
        out = dc.cross([live("Only Live", "akira")], [look("Only Look", "qilin")], coverage=COVERED, prior={})
        self.assertEqual([(c["victimName"], c["sourceKey"], c["corroboration"]) for c in out.items],
                         [("Only Live", "ransomware_live", 1), ("Only Look", "ransomlook", 1)])



class NoInflationTest(unittest.TestCase):
    """INV-13:同一宣稱被重複收錄不是獨立佐證;合併與沿用都不增加佐證數。"""

    def test_ransomlook_listing_a_claim_twice_still_gives_one_card_with_corroboration_two(self):
        out = dc.cross([live("Acme Widgets", "storm")], [look("Acme Widgets", "storm"), look("ACME widgets", "Storm")],
                       coverage=COVERED, prior={})
        self.assertEqual([c["corroboration"] for c in out.items], [2])
        self.assertEqual([s["name"] for s in out.items[0]["sources"]], ["Ransomware.live", "RansomLook"])

    def test_claim_listed_twice_by_ransomlook_alone_is_one_single_source_card(self):
        out = dc.cross([], [look("Acme Widgets", "storm"), look("ACME widgets", "Storm")], coverage=COVERED, prior={})
        self.assertEqual([(c["sourceKey"], c["corroboration"]) for c in out.items], [("ransomlook", 1)])
        self.assertEqual([s["name"] for s in out.items[0]["sources"]], ["RansomLook"])

    def test_one_ransomlook_post_cannot_corroborate_two_cards(self):
        out = dc.cross([live("Acmeco", "storm"), live("Acmeco Inc", "storm")], [look("acmeco", "storm")],
                       coverage=COVERED, prior={})
        self.assertEqual([(c["victimName"], c["corroboration"]) for c in out.items], [("Acmeco", 2), ("Acmeco Inc", 1)])

    def test_a_ransomlook_post_that_matches_exactly_is_not_lent_to_a_partial_match(self):   # INV-13;M4 第 21 張
        # 「Acme Corp」與 RansomLook 那筆只是部分相符;「Acme Corporation Ltd」才是同一宣稱。清單順序不得改變結果
        exact, partial = live("Acme Corporation Ltd", "storm"), live("Acme Corp", "storm")
        for order in ([partial, exact], [exact, partial]):
            with self.subTest(first=order[0]["victimName"]):
                out = dc.cross(order, [look("Acme Corporation Ltd", "storm")], coverage=COVERED, prior={})
                cards = {c["victimName"]: (c["corroboration"], c.get("mergedIds")) for c in out.items}
                self.assertEqual(cards, {"Acme Corp": (1, None), "Acme Corporation Ltd": (2, None)})

    def test_an_exact_match_that_cannot_corroborate_is_not_lent_to_a_partial_match_either(self):   # INV-13;M4 第 21 張
        # 宣稱 id 不含日期:日期差超過容差的完全相符仍是同一宣稱,只是不能互相佐證;它也不得被部分相符借走
        exact = live("Acme Corporation Ltd", "storm", POSTED + timedelta(days=3))
        partial = live("Acme Corp", "storm")
        for order in ([partial, exact], [exact, partial]):
            with self.subTest(first=order[0]["victimName"]):
                out = dc.cross(order, [look("Acme Corporation Ltd", "storm")], coverage=COVERED, prior={})
                cards = {c["victimName"]: (c["corroboration"], c.get("mergedIds")) for c in out.items}
                self.assertEqual(cards, {"Acme Corp": (1, None), "Acme Corporation Ltd": (1, None)})

    def test_partial_matches_competing_for_one_post_go_to_the_first_listed(self):   # §6.3;M4 第 22 張(擁有者裁示 A)
        # 沒有完全相符、兩筆都只是部分相符時:依 Ransomware.live 清單順序先到先得,一則貼文仍只佐證一張卡(INV-13)
        inc, ltd = live("Acme Corporation Inc", "storm"), live("Acme Corporation Ltd", "storm")
        post = look("Acme Corporation", "storm")
        for first, second in ((inc, ltd), (ltd, inc)):
            with self.subTest(first=first["victimName"]):
                out = dc.cross([first, second], [post], coverage=COVERED, prior={})
                cards = [(c["victimName"], c["corroboration"], c.get("mergedIds")) for c in out.items]
                self.assertEqual(cards, [(first["victimName"], 2, [post["id"]]), (second["victimName"], 1, None)])

    def test_one_card_partially_matching_several_posts_takes_the_first_listed_post(self):   # §6.3;M4 第 22 張
        # 先到先得的另一半:一筆 Ransomware.live 同時部分相符多則 RansomLook 時,取 RansomLook 清單裡的第一則
        card = live("Acme Corporation Ltd", "storm")
        short, tail = look("Acme Corporation", "storm"), look("Corporation Ltd", "storm")
        for first, second in ((short, tail), (tail, short)):
            with self.subTest(first=first["victimName"]):
                out = dc.cross([card], [first, second], coverage=COVERED, prior={})
                cards = [(c["sourceKey"], c["corroboration"], c.get("mergedIds")) for c in out.items]
                self.assertEqual(cards, [("ransomware_live", 2, [first["id"]]), ("ransomlook", 1, None)])
                self.assertEqual(out.items[1]["id"], second["id"])

    def test_no_card_lists_another_card_of_the_same_round_as_merged(self):   # INV-13:一則貼文只佐證一張卡
        out = dc.cross([live("Acme Corp", "storm"), live("Acme Corporation Ltd", "storm"), live("Globex Holdings", "storm")],
                       [look("Acme Corporation Ltd", "storm"), look("Globex Holdings Group", "storm")],
                       coverage=COVERED, prior={})
        ids = {c["id"] for c in out.items}
        self.assertEqual([m for c in out.items for m in c.get("mergedIds") or [] if m in ids], [])
        self.assertEqual(sorted((c["victimName"], c["corroboration"]) for c in out.items),
                         [("Acme Corp", 1), ("Acme Corporation Ltd", 2), ("Globex Holdings", 2)])

    def test_carried_and_crossed_in_the_same_round_is_still_two(self):
        prior = dc.prior_corroboration(LAST_ROUND + LAST_ROUND)
        out = dc.cross([live("Acme Widgets", "storm")], [look("Acme Widgets", "storm")],
                       coverage={"ransomware_live": None, "ransomlook": None}, prior=prior)
        self.assertEqual([c["corroboration"] for c in out.items], [2])
        self.assertEqual([s["name"] for s in out.items[0]["sources"]], ["Ransomware.live", "RansomLook"])

    def test_prior_takes_the_maximum_instead_of_adding_up(self):
        prior = dc.prior_corroboration(LAST_ROUND + LAST_ROUND)
        self.assertEqual([v["corroboration"] for v in prior.values()], [2])
        self.assertEqual([s["name"] for s in next(iter(prior.values()))["sources"]], ["Ransomware.live", "RansomLook"])


class BadRowTest(unittest.TestCase):
    """單一聚合器的任一敗筆只影響單筆,不使整批失敗(§7.3)。"""

    def test_broken_rows_are_skipped_and_counted_while_the_rest_cross_normally(self):
        broken = [{**look("Bad Date", "storm"), "date": "not-a-date"}, {**look("No Name", "storm"), "victimName": None},
                  {**live("Naive", "storm"), "date": "2026-10-30T10:00:00"}, "not-a-dict",
                  {**look("Other Source", "storm"), "sourceKey": "news_bleeping"},
                  {**live("No Sources", "storm"), "sources": None}]
        out = dc.cross([live("Acme Widgets", "storm"), broken[2], broken[3], broken[5]],
                       [broken[0], look("Acme Widgets", "storm"), broken[1], broken[4]],
                       coverage={"ransomware_live": None, "ransomlook": None}, prior={})
        self.assertEqual([(c["victimName"], c["corroboration"]) for c in out.items], [("Acme Widgets", 2)])
        self.assertEqual(len(out.notes), 1)
        self.assertIn("6 筆", out.notes[0])


def landed(cards):
    """上一輪寫進 `latest.json` 的樣子:經寫檔出口遮蔽(受害者名稱只剩遮罩)。"""
    return [pii.mask_item(c) for c in cards]


# 上一輪兩邊都看得到 → 佐證數 2
LAST_ROUND = landed(dc.cross([live("Acme Widgets", "storm")], [look("Acme Widgets", "storm")],
                             coverage=COVERED, prior={}).items)
AFTER = POSTED + timedelta(days=3)                       # 宣稱日期之後 3 天:超過容差,已確實涵蓋
BEFORE = POSTED - timedelta(days=3)


class ListRotationTest(unittest.TestCase):
    """AC-S13:宣稱日期早於某聚合器本輪清單涵蓋期時,其缺席視為未知,佐證數沿用上一輪的最大值。"""

    def setUp(self):
        self.prior = dc.prior_corroboration(LAST_ROUND)

    def test_absence_from_a_list_that_no_longer_reaches_the_claim_keeps_corroboration(self):
        out = dc.cross([live("Acme Widgets", "storm")], [],
                       coverage={"ransomware_live": BEFORE, "ransomlook": AFTER}, prior=self.prior)
        self.assertEqual([c["corroboration"] for c in out.items], [2])
        self.assertEqual([s["name"] for s in out.items[0]["sources"]], ["Ransomware.live", "RansomLook"])

    def test_absence_from_a_list_that_still_covers_the_claim_counts_as_absence(self):
        out = dc.cross([live("Acme Widgets", "storm")], [],
                       coverage={"ransomware_live": BEFORE, "ransomlook": BEFORE}, prior=self.prior)
        self.assertEqual([c["corroboration"] for c in out.items], [1])
        self.assertEqual([s["name"] for s in out.items[0]["sources"]], ["Ransomware.live"])

    def test_list_reaching_back_less_than_the_tolerance_is_still_unknown(self):
        reach = POSTED - timedelta(days=2) + timedelta(seconds=1)   # 涵蓋期起點 + 容差仍晚於宣稱日期
        out = dc.cross([live("Acme Widgets", "storm")], [],
                       coverage={"ransomware_live": BEFORE, "ransomlook": reach}, prior=self.prior)
        self.assertEqual([c["corroboration"] for c in out.items], [2])

    def test_failed_aggregator_has_no_coverage_so_its_absence_is_unknown(self):
        out = dc.cross([live("Acme Widgets", "storm")], [],
                       coverage={"ransomware_live": BEFORE, "ransomlook": None}, prior=self.prior)
        self.assertEqual([c["corroboration"] for c in out.items], [2])

    def test_works_the_other_way_round_for_claims_only_ransomlook_still_lists(self):
        out = dc.cross([], [look("Acme Widgets", "storm")],
                       coverage={"ransomware_live": None, "ransomlook": BEFORE}, prior=self.prior)
        self.assertEqual([(c["sourceKey"], c["corroboration"]) for c in out.items], [("ransomlook", 2)])
        self.assertEqual(sorted(s["name"] for s in out.items[0]["sources"]), ["RansomLook", "Ransomware.live"])

    def test_without_prior_corroboration_nothing_is_carried(self):
        out = dc.cross([live("Acme Widgets", "storm")], [],
                       coverage={"ransomware_live": BEFORE, "ransomlook": None}, prior={})
        self.assertEqual([c["corroboration"] for c in out.items], [1])


    def test_list_reaching_exactly_the_tolerance_counts_as_covering_the_claim(self):
        out = dc.cross([live("Acme Widgets", "storm")], [],
                       coverage={"ransomware_live": BEFORE, "ransomlook": POSTED - timedelta(days=2)}, prior=self.prior)
        self.assertEqual([c["corroboration"] for c in out.items], [1])

    def test_last_round_partial_match_is_found_by_the_ransomlook_id(self):
        prior = dc.prior_corroboration(landed(dc.cross([live("Acmeco", "storm")], [look("Acmeco Inc", "storm")],
                                                       coverage=COVERED, prior={}).items))
        out = dc.cross([], [look("Acmeco Inc", "storm")],
                       coverage={"ransomware_live": None, "ransomlook": BEFORE}, prior=prior)
        self.assertEqual([c["corroboration"] for c in out.items], [2])

    def test_last_round_record_under_a_legacy_id_is_found_by_its_claim_identity(self):
        prior = dc.prior_corroboration([{**LAST_ROUND[0], "id": "0123456789abcdef"}])
        out = dc.cross([live("Acme Widgets", "storm")], [],
                       coverage={"ransomware_live": BEFORE, "ransomlook": None}, prior=prior)
        self.assertEqual([c["corroboration"] for c in out.items], [2])

    def test_single_source_last_round_lends_nothing(self):
        prior = dc.prior_corroboration(landed(dc.cross([], [look("Acme Widgets", "storm")],
                                                       coverage=COVERED, prior={}).items))
        out = dc.cross([live("Acme Widgets", "storm")], [],
                       coverage={"ransomware_live": BEFORE, "ransomlook": None}, prior=prior)
        self.assertEqual([(c["corroboration"], [x["name"] for x in c["sources"]]) for c in out.items],
                         [(1, ["Ransomware.live"])])

    def test_last_round_records_that_are_not_leak_site_claims_are_ignored(self):
        news = {"id": LAST_ROUND[0]["id"], "tags": ["ransom"], "corroboration": 2, "title": "LockBit claims Acme",
                "sources": [{"name": "BleepingComputer", "url": "https://example.test/a"}]}
        self.assertEqual(dc.prior_corroboration([news, "not-a-dict"]), {})


# 封存裡的同一宣稱(§7.2:佐證取歷史最大值):與 `archive.merge` 寫出的形狀相同,落地遮蔽、帶首見與末見
ARCHIVED = [{**LAST_ROUND[0], "firstSeen": "2026-10-30T18:00:00+08:00", "lastSeen": "2026-10-31T06:00:00+08:00"}]


class ArchiveCarryTest(unittest.TestCase):
    """§7.3 第 3 點、AC-S13:佐證沿用上一輪**與封存**的歷史最大值(M4 第 27 張)。
    卡被暗網顯示上限擠出顯示清單時,上一輪 `latest.json` 沒有它,佐證只留在封存。"""

    def test_a_claim_missing_from_the_last_round_keeps_the_corroboration_held_in_the_archive(self):
        out = dc.cross([live("Acme Widgets", "storm")], [],
                       coverage={"ransomware_live": BEFORE, "ransomlook": None},
                       prior=dc.prior_corroboration([], ARCHIVED))
        self.assertEqual([c["corroboration"] for c in out.items], [2])
        self.assertEqual([s["name"] for s in out.items[0]["sources"]], ["Ransomware.live", "RansomLook"])

    def test_the_archive_does_not_prop_up_a_claim_the_other_list_still_covers_but_no_longer_lists(self):
        out = dc.cross([live("Acme Widgets", "storm")], [],
                       coverage={"ransomware_live": BEFORE, "ransomlook": BEFORE},
                       prior=dc.prior_corroboration([], ARCHIVED))
        self.assertEqual([(c["corroboration"], [s["name"] for s in c["sources"]]) for c in out.items],
                         [(1, ["Ransomware.live"])])

    def test_a_single_source_last_round_does_not_hide_the_archived_maximum(self):
        single = landed(dc.cross([], [look("Acme Widgets", "storm")], coverage=COVERED, prior={}).items)
        out = dc.cross([live("Acme Widgets", "storm")], [],
                       coverage={"ransomware_live": BEFORE, "ransomlook": None},
                       prior=dc.prior_corroboration(single, ARCHIVED))
        self.assertEqual([c["corroboration"] for c in out.items], [2])

    def test_the_last_round_still_counts_when_the_archive_holds_other_claims_but_not_this_one(self):
        # 例:這筆所在的封存月份讀不了,其他月份照常讀得到
        other = landed(dc.cross([live("Globex", "storm")], [look("Globex", "storm")], coverage=COVERED, prior={}).items)
        out = dc.cross([live("Acme Widgets", "storm")], [],
                       coverage={"ransomware_live": BEFORE, "ransomlook": None},
                       prior=dc.prior_corroboration(LAST_ROUND, other))
        self.assertEqual([c["corroboration"] for c in out.items], [2])

    def test_a_lower_archived_value_does_not_overwrite_the_last_rounds_maximum(self):
        # 例:被併入的 RansomLook 那筆在封存裡另有自己的單源紀錄(佐證 1),上一輪的主卡是 2
        single = landed(dc.cross([], [look("Acme Widgets", "storm")], coverage=COVERED, prior={}).items)
        out = dc.cross([live("Acme Widgets", "storm")], [],
                       coverage={"ransomware_live": BEFORE, "ransomlook": None},
                       prior=dc.prior_corroboration(LAST_ROUND, single))
        self.assertEqual([c["corroboration"] for c in out.items], [2])


if __name__ == "__main__":
    unittest.main()
