"""M4-34 以離線整輪輸出破壞單一欄位或多份相同副本。"""
import unittest
from unittest.mock import patch

from test_pipeline import Repo
from collector import pipeline, statistics_check


class StatisticsCheckTest(unittest.TestCase):
    def setUp(self):
        repo = Repo()
        self.addCleanup(repo.close)
        repo.run()
        self.latest, self.hist, self.status = (repo.read("docs/data/" + name + ".json")
                                               for name in ("latest", "history", "run-status"))

    def problems(self):
        return statistics_check.violations(self.latest, self.hist, self.status)

    def test_matching_mirrors_cannot_hide_bad_card_counts(self):
        for data in (self.latest, self.hist["runs"][-1], self.latest["runsSummary"][-1]):
            data["confCounts"]["confirmed"] += 1
            data["prioCounts"]["P0"] += 1
            data["newCounts"]["total"] += 1
        self.assertEqual(set(self.problems()), {"confCounts", "prioCounts", "newCounts"})

    def test_boolean_and_duplicate_cards(self):
        self.latest["items"].append(self.latest["items"][0])
        self.latest["items"][0]["isNew"] = 1
        self.assertIn("items", self.problems())

    def test_last_run_and_summary_and_status(self):
        self.hist["runs"][-1]["kpis"]["unverified"] += 1
        self.status["sourcesOk"] += 1
        self.assertEqual(set(self.problems()), {"runsSummary", "runs.kpis", "sourcesOk"})

    def test_shift_day_without_changing_total(self):
        key = "ransomLeak"
        self.hist["events"] = {"x": {"date": self.latest["trend"]["days"][0], "kinds": [key], "companies": []}}
        for data in (self.latest, self.hist["runs"][-1], self.latest["runsSummary"][-1]):
            data["kpis"] = dict.fromkeys(data["kpis"], 0)
            data["kpis"][key] = 1
        for series in self.latest["trend"]["series"].values():
            series[:] = [0] * len(series)
        self.latest["trend"]["series"][key][1] = 1
        self.assertEqual(self.problems(), ["trend"])
        self.latest["trend"]["series"][key][:2] = [1, 0]
        self.assertEqual(self.problems(), [])
        self.latest["kpis"][key] = True
        self.assertIn("kpis", self.problems())
        self.latest["kpis"][key] = 2
        self.assertIn("kpis", self.problems())

    def test_window_and_dynamic_key(self):
        self.latest["watchlistMeta"][0]["kpiKey"] = "custom"
        self.latest["kpiWindowDays"] += 1
        self.assertEqual(set(self.problems()), {"kpiWindowDays", "trend", "kpis"})

    def test_abort_before_any_write_on_inconsistent_statistics(self):
        repo = Repo()
        self.addCleanup(repo.close)
        with patch.object(pipeline.events, "count", return_value={}):
            with self.assertRaisesRegex(pipeline.Abort, "kpis"):
                repo.run()
        self.assertEqual(repo.writes, [])

    def test_older_runs_checked_even_outside_summary(self):
        from copy import deepcopy
        last = self.hist["runs"][-1]
        self.hist["runs"] = [deepcopy(last) for _ in range(13)]
        self.latest["runsSummary"] = self.hist["runs"][-12:]
        self.assertEqual(self.problems(), [])
        old = self.hist["runs"][0]
        for key, field, value in (("confCounts", "credible", 100000), ("newCounts", "P0", 100000),
                                  ("newCounts", "total", -1), ("kpis", "unverified", False)):
            with self.subTest(field=field):
                self.hist["runs"][0] = deepcopy(old)
                self.hist["runs"][0][key][field] = value
                self.assertIn("runs[0]", self.problems())

        # 新增總筆數在合理範圍內，但新增 P0 或 P1 比當輪同級卡片還多。
        for priority in ("P0", "P1"):
            self.hist["runs"][0] = prior = deepcopy(old)
            prior["prioCounts"] = {"P0": 0, "P1": 0, "P2": 1, "P3": 0}
            prior["confCounts"] = {"confirmed": 1, "credible": 0, "unverified": 0}
            prior["newCounts"] = {"P0": 0, "P1": 0, "total": 1, priority: 1}
            self.assertIn("runs[0]", self.problems())

    def test_a_fault_in_the_trend_builder_is_not_its_own_oracle(self):
        repo = Repo()
        self.addCleanup(repo.close)
        wrong = self.latest["trend"]
        wrong["days"].reverse()
        with patch.object(pipeline.events, "trend", return_value=wrong):
            with self.assertRaisesRegex(pipeline.Abort, "trend"):
                repo.run()
        self.assertEqual(repo.writes, [])
