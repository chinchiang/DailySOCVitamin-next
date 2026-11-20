"""升降級與 NEW(SPEC §6.9、INV-25、AC-T01～T04;M2 第 05 張)。

純函式測試,不碰檔案。預期值取自規格(§6.9、附錄 E `transition`),不從程式算。
"""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import transition  # noqa: E402

NOW = datetime(2026, 11, 19, 1, 2, 3, 456789, tzinfo=timezone.utc)
NOW_TAIPEI = "2026-11-19T09:02:03+08:00"          # 本輪時間:臺北到秒(同 generatedAt,第 04 張決議 H4)


def item(iid="a", priority="P1", confidence="credible", **extra):
    return {"id": iid, "priority": priority, "confidence": confidence, **extra}


class ApplyTest(unittest.TestCase):
    def test_a_card_found_only_through_its_merged_ids_is_compared_with_that_baseline(self):   # 決議 E5②
        prev = {"b": item("b", priority="P2")}
        [got] = transition.apply([item("a", priority="P1", mergedIds=["x", "b"])], prev, {}, NOW)
        self.assertEqual((got["transitionStatus"], got["transition"]["fromPriority"]), ("ESCALATED", "P2"))
        [arch] = transition.apply([item("a", mergedIds=["b"])], {}, {"b": item("b")}, NOW)
        self.assertEqual(arch["transitionStatus"], "ONGOING", "上一輪沒有就看封存")
        [own] = transition.apply([item("a", priority="P1", mergedIds=["b"])], {"a": item("a", priority="P1")},
                                 {"b": item("b", priority="P3")}, NOW)
        self.assertEqual(own["transitionStatus"], "ONGOING", "自己的 id 優先")
        [both] = transition.apply([item("a", priority="P1", mergedIds=["b"])],
                                  {"b": item("b", priority="P3"), "a": item("a", priority="P1")}, {}, NOW)
        self.assertEqual(both["transitionStatus"], "ONGOING", "上一輪兩個 id 都在時用自己的")

    def test_a_card_whose_merged_id_is_known_is_not_new(self):
        got = transition.mark_new([item("a", mergedIds=["b"]), item("c")], {"b", "z"})
        self.assertEqual([i["isNew"] for i in got], [False, True])

    def test_a_higher_priority_than_last_round_is_escalated(self):           # AC-T01
        [got] = transition.apply([item(priority="P1")], {"a": item(priority="P2")}, {}, NOW)
        self.assertEqual(got["transitionStatus"], "ESCALATED")
        self.assertEqual(got["transition"], {"fromPriority": "P2", "toPriority": "P1", "fromConfidence": "credible",
                                             "toConfidence": "credible", "changedAt": NOW_TAIPEI})

    def test_priority_is_compared_before_confidence(self):                    # §6.9 元組比較:優先序在前
        [got] = transition.apply([item(priority="P1", confidence="unverified")],
                                 {"a": item(priority="P2", confidence="confirmed")}, {}, NOW)
        self.assertEqual(got["transitionStatus"], "ESCALATED")

    def test_a_change_takes_this_round_time_even_when_the_baseline_has_one(self):   # §6.9「變化時為本輪時間」
        before = item(priority="P2", transition={"changedAt": "2026-10-02T09:08:24+08:00"})
        [got] = transition.apply([item(priority="P1")], {"a": before}, {}, NOW)
        self.assertEqual(got["transition"]["changedAt"], NOW_TAIPEI)

    def test_unchanged_priority_and_confidence_is_ongoing_and_keeps_the_earlier_change_time(self):   # AC-T03
        before = item(transition={"changedAt": "2026-10-02T09:08:24.713074+08:00"})
        [got] = transition.apply([item()], {"a": before}, {}, NOW)
        self.assertEqual(got["transitionStatus"], "ONGOING")
        self.assertEqual(got["transition"]["changedAt"], "2026-10-02T09:08:24.713074+08:00")

    def test_ongoing_without_a_usable_earlier_change_time_starts_from_this_round(self):   # §6.9「缺則以本輪立基」
        for label, before in {"沒有 transition": item(), "transition 不是物件": item(transition="x"),
                              "changedAt 缺少": item(transition={}), "changedAt 不是字串": item(transition={"changedAt": 5})}.items():
            with self.subTest(label):
                [got] = transition.apply([item()], {"a": before}, {}, NOW)
                self.assertEqual(got["transition"]["changedAt"], NOW_TAIPEI)

    def test_an_item_missing_from_last_round_is_compared_with_its_archived_judgement_not_new(self):   # AC-T04、INV-25
        archived = item(priority="P1", confidence="confirmed")
        [got] = transition.apply([item(priority="P1", confidence="credible")], {}, {"a": archived}, NOW)
        self.assertEqual(got["transitionStatus"], "DE-ESCALATED")
        self.assertEqual(got["transition"]["fromConfidence"], "confirmed")

    def test_last_round_wins_over_the_archive(self):
        [got] = transition.apply([item(priority="P1")], {"a": item(priority="P1")}, {"a": item(priority="P0")}, NOW)
        self.assertEqual(got["transitionStatus"], "ONGOING")

    def test_an_item_neither_last_round_nor_the_archive_knows_is_new(self):
        [got] = transition.apply([item(priority="P3")], {"b": item("b")}, {"c": item("c")}, NOW)
        self.assertEqual(got["transitionStatus"], "NEW")
        self.assertEqual(got["transition"], {"fromPriority": None, "toPriority": "P3", "fromConfidence": None,
                                             "toConfidence": "credible", "changedAt": NOW_TAIPEI})

    def test_an_invalid_baseline_value_ranks_lowest_and_is_not_carried_into_the_output(self):   # 決議預設第 5 點、§5.2
        for label, before in {"不是列舉值": {"id": "a", "priority": "P9", "confidence": "rumour"},
                              "型別錯誤": {"id": "a", "priority": 1, "confidence": ["x"]},
                              "缺欄位": {"id": "a"}}.items():
            with self.subTest(label):
                [got] = transition.apply([item(priority="P3", confidence="credible")], {"a": before}, {}, NOW)
                self.assertEqual(got["transitionStatus"], "ESCALATED")     # 怪值當最低順位 (P3, unverified)
                self.assertEqual((got["transition"]["fromPriority"], got["transition"]["fromConfidence"]), (None, None))



class MarkNewTest(unittest.TestCase):
    """§6.9 `isNew`(流量,非存量)、INV-25。"""

    def test_with_nothing_known_yet_no_item_is_new(self):        # 第一輪:已知集合為空
        got = transition.mark_new([item("a"), item("b")], set())
        self.assertEqual([i["isNew"] for i in got], [False, False])


    def test_only_ids_outside_the_known_set_are_new(self):       # INV-25:來源失敗一輪或被上限截掉後回來的不是 NEW
        got = transition.mark_new([item("seen"), item("fresh")], {"seen", "other"})
        self.assertEqual([i["isNew"] for i in got], [False, True])


if __name__ == "__main__":
    unittest.main()
