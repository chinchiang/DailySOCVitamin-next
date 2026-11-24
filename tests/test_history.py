"""歷史檔與來源新鮮度遷移(SPEC §5.1、§5.7、S-10、INV-22、INV-29;M2 第 04 張)。

全部用固定資料與暫存目錄,不連外網、不動 `docs/`。
"""
import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import history  # noqa: E402

# 舊系統格式(舊庫 docs/data/history.json 的形狀;沒有 schemaVersion)
LEGACY = {
    "runs": [{"ts": "2026-11-18T08:44:48.409065+08:00", "kpis": {"ransomLeak": 1, "unverified": 0},
              "newCounts": {"P0": 0, "P1": 1, "total": 89}, "prioCounts": {"P0": 0, "P1": 66, "P2": 30, "P3": 145},
              "confCounts": {"confirmed": 131, "credible": 94, "unverified": 16}, "ok": 33, "total": 38}],
    "events": {"e1": {"date": "2026-11-17", "kinds": ["semi"], "title": "事件標題", "priority": "P1",
                      "companies": ["tsmc"], "group": ""}},
    "sourceLastKept": {"cisa_kev": "2026-11-18T08:44:48.409065+08:00"},
    "sourceFirstSeen": {"cisa_kev": "2026-05-01T08:00:00+08:00"},
}
EMPTY = {"schemaVersion": 1, "runs": [], "events": {}, "sourceLastKept": {}, "sourceFirstSeen": {}}


class ReadHistoryTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.path = self.dir / "history.json"

    def test_a_missing_file_reads_as_an_empty_history(self):   # 第一輪
        self.assertEqual(history.read_history(self.path), (EMPTY, []))

    def test_a_legacy_history_reads_back_unchanged_with_a_schema_version_added(self):   # 決議 H5
        self.path.write_text(json.dumps(LEGACY, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(history.read_history(self.path), ({**LEGACY, "schemaVersion": 1}, []))

    def test_content_that_cannot_be_read_is_corrupt_too(self):   # AC-O02、INV-29;M3 第 05 張(L2-09)
        import unreadable
        for kind in unreadable.KINDS:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(history.HistoryCorrupt) as cm:
                    history.read_history(unreadable.make(Path(tmp) / "private-dir" / "history.json", kind))
                self.assertNotIn("private-dir", str(cm.exception))

    def test_a_damaged_history_raises_and_the_round_must_abort(self):   # AC-O02、INV-29、決議 H6:不得靜默重置
        cases = (("不是 JSON", "{broken"),
                 ("頂層不是字典", "[]"),
                 ("runs 不是清單", json.dumps({**LEGACY, "runs": {}})),
                 ("events 不是字典", json.dumps({**LEGACY, "events": []})))
        for name, text in cases:
            with self.subTest(damage=name):
                self.path.write_text(text, encoding="utf-8")
                with self.assertRaises(history.HistoryCorrupt):
                    history.read_history(self.path)

    def test_events_the_kpi_count_cannot_read_are_dropped_with_one_warning(self):   # §5.2、M2 第 07 張
        good = {"date": "2026-11-17", "kinds": ["semi"], "title": "t", "priority": "P1", "companies": ["tsmc"], "group": ""}
        bad = {"不是物件": "x", "日期不是字串": {**good, "date": 20261117}, "日期無法解析": {**good, "date": "昨天"},
               "日期帶時間": {**good, "date": "2026-11-17T08:00:00+08:00"}, "日期是基本格式": {**good, "date": "20261117"},
               "kinds 不是清單": {**good, "kinds": "semi"},
               "kinds 有非字串": {**good, "kinds": ["semi", 1]}, "companies 不是清單": {**good, "companies": "tsmc"},
               "companies 有非字串": {**good, "companies": [None]}}
        self.path.write_text(json.dumps({**LEGACY, "events": {"ok": good, **bad}}), encoding="utf-8")
        data, warnings = history.read_history(self.path)
        self.assertEqual(data["events"], {"ok": good})
        self.assertEqual(len(warnings), 1)
        self.assertIn(f"{len(bad)} 筆", warnings[0])

    def test_run_entries_that_are_not_objects_are_dropped_with_a_warning(self):   # INV-29:型別錯誤不中止
        good = LEGACY["runs"][0]
        self.path.write_text(json.dumps({**LEGACY, "runs": [good, "x", None, 3, good]}), encoding="utf-8")
        data, warnings = history.read_history(self.path)
        self.assertEqual(data["runs"], [good, good])
        self.assertEqual(len(warnings), 1)
        self.assertIn("3 筆", warnings[0])

    def test_run_entries_without_a_string_ts_are_dropped_in_the_same_warning(self):   # §5.2 型別容錯;審查後補
        good = LEGACY["runs"][0]
        runs = [good, "x", {**good, "ts": 1}, {k: v for k, v in good.items() if k != "ts"}, good]
        self.path.write_text(json.dumps({**LEGACY, "runs": runs}), encoding="utf-8")
        data, warnings = history.read_history(self.path)
        self.assertEqual(data["runs"], [good, good])
        self.assertEqual(len(warnings), 1)
        self.assertIn("3 筆", warnings[0])

    def test_freshness_maps_that_are_missing_or_not_objects_read_as_empty(self):   # INV-29、決議 H6
        for key in ("sourceLastKept", "sourceFirstSeen"):
            with self.subTest(key=key, damage="缺少"):
                self.path.write_text(json.dumps({k: v for k, v in LEGACY.items() if k != key}), encoding="utf-8")
                data, warnings = history.read_history(self.path)
                self.assertEqual((data[key], warnings), ({}, []))
            with self.subTest(key=key, damage="不是物件"):
                self.path.write_text(json.dumps({**LEGACY, key: ["cisa_kev"]}), encoding="utf-8")
                data, warnings = history.read_history(self.path)
                self.assertEqual(data[key], {})
                self.assertEqual(len(warnings), 1)
                self.assertIn(key, warnings[0])

    def test_freshness_values_that_are_not_strings_are_dropped_with_a_warning_per_map(self):   # INV-29
        stamp = "2026-11-18T00:45:34+00:00"
        self.path.write_text(json.dumps({**LEGACY, "sourceLastKept": {"a": stamp, "b": 1, "c": None},
                                         "sourceFirstSeen": {"a": stamp, "d": []}}), encoding="utf-8")
        data, warnings = history.read_history(self.path)
        self.assertEqual((data["sourceLastKept"], data["sourceFirstSeen"]), ({"a": stamp}, {"a": stamp}))
        self.assertEqual(len(warnings), 2)
        self.assertTrue("sourceLastKept" in warnings[0] and "2 筆" in warnings[0], warnings)
        self.assertTrue("sourceFirstSeen" in warnings[1] and "1 筆" in warnings[1], warnings)

    def test_id_aliases_read_back_and_entries_that_are_not_string_pairs_are_dropped(self):   # §5.7;M2 第 13 張
        self.path.write_text(json.dumps({**LEGACY, "idAliases": {"old": "new", "a": 1, "b": None, "c": ["x"]}}),
                             encoding="utf-8")
        data, warnings = history.read_history(self.path)
        self.assertEqual(data["idAliases"], {"old": "new"})
        self.assertEqual(warnings, ["history.json 的 idAliases 有 3 筆不是「舊 id → 新 id」字串,已略過"])

    def test_id_aliases_that_are_not_an_object_are_dropped_with_a_warning(self):
        self.path.write_text(json.dumps({**LEGACY, "idAliases": ["old"]}), encoding="utf-8")
        data, warnings = history.read_history(self.path)
        self.assertNotIn("idAliases", data)
        self.assertEqual(warnings, ["history.json 的 idAliases 不是物件,本輪當成沒有別名"])



class ScrubEventsTest(unittest.TestCase):
    """讀回的事件標題重新清理(M2 第 15 張;§10.3、AC-P02)。"""

    def test_titles_are_cleaned_with_the_title_rule_and_other_fields_are_untouched(self):
        events = {"a": {"date": "2026-11-01", "kinds": ["ransomLeak"], "companies": ["quanta"], "priority": "P1",
                        "title": "[受害者 已遮蔽#a1b2c3] mail it@acme.corp from 10.1.2.3, build 2026 11 05"},
                  "b": {"date": "2026-11-02", "kinds": ["vulnExploited"], "companies": [], "title": "CVE-2026-0001 bug"},
                  "c": {"date": "2026-11-03", "kinds": ["vulnExploited"], "companies": [], "title": None},
                  "d": {"date": "2026-11-04", "kinds": ["vulnExploited"], "companies": []}}      # 讀回時不要求有標題
        snapshot = copy.deepcopy(events)
        out = history.scrub_events(events)
        self.assertRegex(out["a"]["title"], r"^\[受害者 已遮蔽#a1b2c3\] mail \[email 已遮蔽#[0-9a-f]{6}\] "
                                            r"from \[內部 IP 已遮蔽#[0-9a-f]{6}\], build 2026 11 05$")   # 手寫的完整預期
        self.assertNotIn("it@acme.corp", out["a"]["title"])
        self.assertNotIn("10.1.2.3", out["a"]["title"])
        self.assertIn("[受害者 已遮蔽#a1b2c3]", out["a"]["title"])     # 既有遮罩不再被雜湊
        self.assertIn("2026 11 05", out["a"]["title"])                 # 標題不遮電話樣式(同寫檔出口對 title 的規則)
        self.assertEqual({k: v for k, v in out["a"].items() if k != "title"},
                         {k: v for k, v in events["a"].items() if k != "title"})
        self.assertEqual((out["b"], out["c"], out["d"]), (events["b"], events["c"], events["d"]))
        self.assertEqual(events, snapshot)                              # 不改呼叫端的物件
        self.assertEqual(history.scrub_events(out), out)                # 冪等


class RecordRunTest(unittest.TestCase):
    def test_a_round_adds_one_run_and_leaves_the_caller_history_untouched(self):
        before = {**LEGACY, "schemaVersion": 1}
        snapshot = copy.deepcopy(before)
        entry = {"ts": "2026-11-18T19:23:00+08:00", "ok": 9, "total": 10}
        after = history.record_run(before, entry)
        self.assertEqual(after["runs"], [LEGACY["runs"][0], entry])
        self.assertEqual({k: v for k, v in after.items() if k != "runs"}, {k: v for k, v in snapshot.items() if k != "runs"})
        self.assertEqual(before, snapshot)

    def test_only_the_newest_180_runs_are_kept(self):   # §5.1:輪次 180 筆
        runs = lambda n: [{"ts": f"run-{i:03d}"} for i in range(n)]   # noqa: E731
        kept = history.record_run({**EMPTY, "runs": runs(179)}, {"ts": "new"})["runs"]
        self.assertEqual((len(kept), kept[0]["ts"], kept[-1]["ts"]), (180, "run-000", "new"))
        kept = history.record_run({**EMPTY, "runs": runs(180)}, {"ts": "new"})["runs"]
        self.assertEqual((len(kept), kept[0]["ts"], kept[-1]["ts"]), (180, "run-001", "new"))

    def test_the_summary_is_the_latest_12_runs_oldest_first(self):   # §5.3 runsSummary、附錄 B
        runs = [{"ts": f"run-{i:03d}"} for i in range(20)]
        self.assertEqual([r["ts"] for r in history.runs_summary({**EMPTY, "runs": runs})],
                         [f"run-{i:03d}" for i in range(8, 20)])
        self.assertEqual(history.runs_summary({**EMPTY, "runs": runs[:3]}), runs[:3])   # 不足 12 輪時全給


class MigrateFreshnessTest(unittest.TestCase):
    """M1 暫存在 `state/source-freshness.json` 的新鮮度遷入歷史檔(決議 H2)。"""

    LEGACY_STATE = {"lastKept": {"cisa_kev": "2026-11-18T00:45:34.789955+00:00"},
                    "firstSeen": {"cisa_kev": "2026-11-11T07:38:01.742391+00:00",
                                  "twcert": "2026-11-11T07:38:01.742391+00:00"}}

    def test_the_first_time_the_legacy_state_moves_into_the_history(self):
        migrated = history.migrate_freshness(EMPTY, self.LEGACY_STATE)
        self.assertEqual((migrated["sourceLastKept"], migrated["sourceFirstSeen"]),
                         (self.LEGACY_STATE["lastKept"], self.LEGACY_STATE["firstSeen"]))
        self.assertEqual(EMPTY["sourceLastKept"], {})                  # 不改動傳入的物件

    def test_once_the_history_has_freshness_the_legacy_state_is_ignored(self):   # 舊檔刪不掉時不得蓋掉新值
        stamp = "2026-11-19T00:23:00+00:00"
        for key in ("sourceLastKept", "sourceFirstSeen"):
            with self.subTest(only=key):
                hist = {**EMPTY, key: {"cisa_kev": stamp}}
                self.assertEqual(history.migrate_freshness(hist, self.LEGACY_STATE), hist)

    def test_broken_parts_of_the_legacy_state_are_dropped(self):   # 決議:不發警示(舊檔遷移後即刪)
        stamp = "2026-11-11T07:38:01+00:00"
        first = {"cisa_kev": stamp}
        cases = (("空物件", {}, {}, {}),
                 ("缺 lastKept", {"firstSeen": first}, {}, first),
                 ("lastKept 不是物件", {"lastKept": ["cisa_kev"], "firstSeen": first}, {}, first),
                 ("值不是字串", {"lastKept": {"a": 1, "b": stamp, "c": None}, "firstSeen": {"d": [], **first}},
                  {"b": stamp}, first))
        for name, legacy, last_kept, first_seen in cases:
            with self.subTest(case=name):
                migrated = history.migrate_freshness(EMPTY, legacy)
                self.assertEqual((migrated["sourceLastKept"], migrated["sourceFirstSeen"]), (last_kept, first_seen))

if __name__ == "__main__":
    unittest.main()
