"""規則表黃金檔與驅動測試框架(SPEC §6.13、附錄 E;AC-C03、AC-C05、AC-C06、AC-C07、AC-C04;INV-01、INV-71)。

`golden_problems()` 與 `probe_problems()` 是可重用的檢查函式(吃資料、回傳問題清單),
正式測試用真實的規則表與黃金檔呼叫;「檢查本身會抓錯」的測試則餵入被動過手腳的資料。
"""
import copy
import json
import random
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import rules_table as rt  # noqa: E402

GOLDEN_PATH = ROOT / "tests" / "golden" / "rules-table.json"


def load_golden():
    return json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))


def golden_problems(code, golden):
    """程式內規則表(序列化後)與黃金檔的差異:結構(AC-C07)、版本與內容(AC-C03)。"""
    problems = []
    if not isinstance(golden, dict):
        return ["黃金檔頂層不是物件"]
    for name in rt.SECTIONS:
        if not isinstance(golden.get(name), list):
            problems.append(f"黃金檔缺少 {name} 一節(或不是清單)")
    if not rt.valid_version(golden.get("rulesVersion")):
        problems.append("黃金檔的 rulesVersion 格式不合法")
    if code.get("rulesVersion") != golden.get("rulesVersion"):
        problems.append("程式內 rulesVersion 不等於黃金檔")

    def body(d):
        return {k: v for k, v in d.items() if k != "rulesVersion"}
    if body(code) != body(golden):
        problems.append("程式內規則表序列化後與黃金檔內容不同")
    return problems


def probe_problems(golden, evaluate):
    """逐列執行 probe(AC-C05、AC-C06)。`evaluate(item)` 回傳 `{"key","priority","priorityRule"}`。"""
    problems = []
    for name in rt.SECTIONS:
        rows = golden.get(name) or []
        if name != "priorityRules" and rows:
            problems.append(f"{name} 有規則列但框架尚無對應的評估函式")
    for row in golden.get("priorityRules") or []:
        key = row.get("key", "?")
        probe = row.get("probe")
        if not isinstance(probe, dict):
            problems.append(f"{key} 缺 probe")
        else:
            out = evaluate(copy.deepcopy(probe))
            if out["key"] != key:
                problems.append(f"{key} 的 probe 落在 {out['key']}")
            elif (out["priority"], out["priorityRule"]) != (row.get("priority"), row.get("id")):
                problems.append(f"{key} 的 probe 輸出與該列的優先序或代號不符")
        for i, neg in enumerate(row.get("negativeProbes") or []):
            out = evaluate(copy.deepcopy(neg.get("probe", {})))
            if out["key"] != neg.get("expectKey"):
                problems.append(f"{key} 的反例 {i} 落在 {out['key']},預期 {neg.get('expectKey')}")
    return problems


def real_evaluate(item):
    return rt.evaluate_priority(item)


class GoldenFileTest(unittest.TestCase):
    def setUp(self):
        self.golden = load_golden()
        self.code = rt.serialize()

    def test_code_table_matches_golden_file(self):
        self.assertEqual(golden_problems(self.code, self.golden), [])

    def test_golden_file_text_is_canonical(self):
        # 黃金檔必須是 `python -m collector.rules_table` 的原樣輸出,避免手改格式造成雜訊差異
        self.assertEqual(GOLDEN_PATH.read_text(encoding="utf-8"), rt.golden_text())

    def test_rules_version_matches_and_is_valid(self):
        self.assertEqual(rt.RULES_VERSION, self.golden["rulesVersion"])
        self.assertTrue(rt.valid_version(rt.RULES_VERSION))

    def test_golden_has_all_seven_sections_and_top_level_keys(self):
        sections = {"priorityRules", "admiralty", "assessment", "sop", "kpiClassification", "transition", "confirmation"}
        self.assertEqual(set(rt.SECTIONS), sections)       # AC-C07 的七節,與規格 §6.5/6.4/6.7/6.6/6.8/6.9/5.6 對應
        self.assertEqual(set(self.golden), {"schemaVersion", "rulesVersion", "probeNote", "params", *sections})
        self.assertEqual(self.golden["schemaVersion"], 1)

    def test_serialization_is_plain_data(self):
        text = json.dumps(self.code)       # 含函式會在這裡拋例外
        self.assertEqual(json.loads(text), self.code)
        self.assertNotIn("<function", text)

    def test_priority_row_shape(self):
        rows = self.golden["priorityRules"]
        self.assertEqual([r["order"] for r in rows], list(range(1, len(rows) + 1)))
        self.assertEqual(len({r["key"] for r in rows}), len(rows))
        for r in rows:
            for field in ("order", "key", "id", "priority", "when", "specRef", "probe"):
                self.assertIn(field, r, r.get("key"))
            self.assertRegex(r["id"], r"^R-[A-Z0-9-]+$")
            self.assertIn(r["priority"], ("P0", "P1", "P2", "P3"))
        self.assertEqual(rt.validate_table(), [])


class SerializeAndCliTest(unittest.TestCase):
    def test_serialize_arguments(self):
        self.assertEqual(rt.serialize(version="2030-01-01")["rulesVersion"], "2030-01-01")
        only = rt.serialize(tables={"priorityRules": [{"key": "K"}]})
        self.assertEqual(only["priorityRules"], [{"key": "K"}])
        self.assertEqual(only["sop"], [])                       # 沒給的節補空清單
        copy_of = rt.serialize()
        copy_of["priorityRules"][0]["priority"] = "P9"           # 序列化結果是深拷貝,不影響程式內資料表
        self.assertEqual(rt.PRIORITY_RULES[0]["priority"], "P0")

    def test_cli_prints_golden_text(self):
        import subprocess
        out = subprocess.run([sys.executable, "-B", "-m", "collector.rules_table"], cwd=ROOT, capture_output=True,
                             text=True, encoding="utf-8", check=True).stdout
        self.assertEqual(out, GOLDEN_PATH.read_text(encoding="utf-8"))


class ProbeDrivenTest(unittest.TestCase):
    def test_every_row_probe_lands_on_its_own_row(self):
        self.assertEqual(probe_problems(load_golden(), real_evaluate), [])

    def test_every_row_has_probe_and_negative_probes_cover_masking(self):
        for row in load_golden()["priorityRules"]:
            self.assertIsInstance(row.get("probe"), dict, row["key"])
        # 最後一列(保底)與被前列遮蔽風險最高的 P1 列都要有反例
        by_key = {r["key"]: r for r in load_golden()["priorityRules"]}
        self.assertTrue(by_key["P1-KEV"]["negativeProbes"])
        self.assertTrue(by_key["P3-RESEARCH"]["negativeProbes"])


class CheckersCatchDriftTest(unittest.TestCase):
    """檢查本身必須會抓錯:餵入被動過手腳的資料,應該回報問題。"""

    def setUp(self):
        self.golden = load_golden()
        self.code = rt.serialize()

    def problems_for(self, mutate):
        g = copy.deepcopy(self.golden)
        mutate(g)
        return golden_problems(self.code, g)

    def test_content_drift_detected(self):
        for name, fn in {
            "改優先序": lambda g: g["priorityRules"][0].__setitem__("priority", "P1"),
            "改代號": lambda g: g["priorityRules"][1].__setitem__("id", "R-OTHER"),
            "改順序": lambda g: g["priorityRules"].reverse(),
            "少一列": lambda g: g["priorityRules"].pop(),
            "多一列": lambda g: g["priorityRules"].append(dict(g["priorityRules"][0], key="X", order=9)),
            "改說明": lambda g: g["priorityRules"][0].__setitem__("when", "kev"),
            "改探針": lambda g: g["priorityRules"][0]["probe"].__setitem__("kevRansom", False),
            "改參數": lambda g: g["params"].__setitem__("x", 1),
            "改schema": lambda g: g.__setitem__("schemaVersion", 2),
            "改附註": lambda g: g.__setitem__("probeNote", "x"),
            "其他節多一列": lambda g: g["sop"].append({"key": "x"}),
        }.items():
            with self.subTest(name):
                self.assertIn("程式內規則表序列化後與黃金檔內容不同", self.problems_for(fn))

    def test_version_mismatch_detected_even_if_content_same(self):
        out = self.problems_for(lambda g: g.__setitem__("rulesVersion", "2026-11-02a"))
        self.assertIn("程式內 rulesVersion 不等於黃金檔", out)
        self.assertNotIn("程式內規則表序列化後與黃金檔內容不同", out)

    def test_bad_version_format_detected(self):
        for bad in ("2026-11", "2026-13-01", "2026-11-02ab", "v1", "", None, 5, "2026-11-02A"):
            with self.subTest(bad=bad):
                self.assertIn("黃金檔的 rulesVersion 格式不合法", self.problems_for(lambda g: g.__setitem__("rulesVersion", bad)))

    def test_missing_top_level_section_detected(self):
        for name in rt.SECTIONS:
            with self.subTest(name):
                out = self.problems_for(lambda g: g.pop(name))
                self.assertIn(f"黃金檔缺少 {name} 一節(或不是清單)", out)

    def test_non_dict_golden(self):
        for bad in ([], None, "x", 3):
            self.assertEqual(golden_problems(self.code, bad), ["黃金檔頂層不是物件"])

    def test_missing_probe_fails(self):
        g = copy.deepcopy(self.golden)
        del g["priorityRules"][1]["probe"]
        self.assertEqual(probe_problems(g, real_evaluate), ["P1-KEV 缺 probe"])
        g["priorityRules"][1]["probe"] = "not a dict"
        self.assertEqual(probe_problems(g, real_evaluate), ["P1-KEV 缺 probe"])

    def test_probe_output_on_another_row_fails(self):
        g = copy.deepcopy(self.golden)
        g["priorityRules"][1]["probe"] = {"tags": ["kev"], "kevRansom": True}   # 實際會落在第 1 列
        self.assertEqual(probe_problems(g, real_evaluate), ["P1-KEV 的 probe 落在 P0-KEV-RANSOM"])

    def test_negative_probe_wrong_expectation_fails(self):
        g = copy.deepcopy(self.golden)
        g["priorityRules"][1]["negativeProbes"][0]["expectKey"] = "P3-RESEARCH"
        self.assertEqual(len(probe_problems(g, real_evaluate)), 1)

    def test_row_priority_or_id_mismatch_fails(self):
        for field, value in (("priority", "P2"), ("id", "R-X")):
            g = copy.deepcopy(self.golden)
            g["priorityRules"][0][field] = value
            self.assertEqual(probe_problems(g, real_evaluate),
                             ["P0-KEV-RANSOM 的 probe 輸出與該列的優先序或代號不符"])

    def test_rows_in_unevaluable_sections_fail(self):
        g = copy.deepcopy(self.golden)
        g["sop"].append({"key": "T-01", "probe": {}})
        self.assertEqual(probe_problems(g, real_evaluate), ["sop 有規則列但框架尚無對應的評估函式"])

    def test_too_broad_earlier_condition_masks_later_rows(self):
        conds = dict(rt.CONDITIONS, **{"P0-KEV-RANSOM": lambda item, params: True})
        evaluate = lambda item: rt.evaluate_priority(item, conditions=conds)   # noqa: E731
        out = probe_problems(self.golden, evaluate)
        self.assertIn("P1-KEV 的 probe 落在 P0-KEV-RANSOM", out)
        self.assertIn("P3-RESEARCH 的 probe 落在 P0-KEV-RANSOM", out)

    def test_reordered_table_is_caught_by_probes(self):
        table = copy.deepcopy(rt.PRIORITY_RULES)
        table[0]["order"], table[1]["order"] = 2, 1                      # P1-KEV 排到 P0 前面
        evaluate = lambda item: rt.evaluate_priority(item, table=table)  # noqa: E731
        self.assertTrue(probe_problems(self.golden, evaluate))


class EvaluationOrderTest(unittest.TestCase):
    def test_order_comes_from_data_not_list_position(self):
        item = {"tags": ["kev"], "kevRansom": True}
        self.assertEqual(rt.evaluate_priority(item)["key"], "P0-KEV-RANSOM")
        table = copy.deepcopy(rt.PRIORITY_RULES)
        table[0]["order"], table[1]["order"] = 2, 1
        self.assertEqual(rt.evaluate_priority(item, table=table)["key"], "P1-KEV")
        table.reverse()                                                  # 清單位置顛倒,order 不變
        self.assertEqual(rt.evaluate_priority(item, table=table)["key"], "P1-KEV")

    def test_first_hit_wins_with_multiple_matches(self):
        hit = rt.evaluate_priority({"tags": ["kev"], "kevRansom": True})
        self.assertEqual(hit, {"key": "P0-KEV-RANSOM", "priority": "P0", "priorityRule": "R-KEV-RANSOM"})

    def test_no_catch_all_raises(self):
        with self.assertRaises(LookupError):
            rt.evaluate_priority({"tags": []}, table=rt.PRIORITY_RULES[:2])

    def test_condition_receives_params(self):
        seen = {}
        table = [{"order": 1, "key": "A", "id": "R-A", "priority": "P3"}]
        rt.evaluate_priority({}, table=table, conditions={"A": lambda i, p: seen.setdefault("p", p) is not None},
                             params={"x": 1})
        self.assertEqual(seen["p"], {"x": 1})


class Inv01PropertyTest(unittest.TestCase):
    """INV-01:每個項目恆有且僅有一個 `priority` 與一個屬於規則表的 `priorityRule`。"""

    def test_every_item_gets_one_priority_rule_from_table(self):
        ids = {r["id"] for r in rt.PRIORITY_RULES}
        rng = random.Random(11)
        tag_pool = ["kev", "vuln", "ransom", "ot", "darkweb", "x", ""]
        for _ in range(500):
            item = {"id": str(rng.random())}
            if rng.random() < 0.8:
                item["tags"] = rng.sample(tag_pool, rng.randint(0, 4))
            if rng.random() < 0.6:
                item["kevRansom"] = rng.choice([True, False, None, "yes", 1, 0])
            before = json.dumps(item, sort_keys=True)
            out = rt.apply_priority(item)
            self.assertEqual(json.dumps(item, sort_keys=True), before)               # 不改動輸入
            self.assertIn(out["priorityRule"], ids)
            self.assertIn(out["priority"], ("P0", "P1", "P2", "P3"))
            expected = ("R-KEV-RANSOM" if "kev" in item.get("tags", []) and item.get("kevRansom") is True
                        else "R-KEV" if "kev" in item.get("tags", []) else "R-RESEARCH")
            self.assertEqual(out["priorityRule"], expected)
            self.assertEqual(rt.apply_priority(item), out)                            # 決定性

    def test_odd_inputs_still_get_a_rule(self):
        for item in ({}, {"tags": None}, {"tags": "kev"}, {"tags": 5}, {"tags": ["kev"], "kevRansom": "true"}):
            with self.subTest(item=item):
                self.assertIn(rt.apply_priority(item)["priorityRule"], {"R-KEV", "R-RESEARCH"})
        self.assertEqual(rt.apply_priority({"tags": "kev"})["priorityRule"], "R-RESEARCH")

    def test_apply_priority_forwards_table_arguments(self):
        table = [{"order": 1, "key": "Z", "id": "R-Z", "priority": "P2"}]
        out = rt.apply_priority({"a": 1}, table=table, conditions={"Z": lambda i, p: True})
        self.assertEqual((out["priority"], out["priorityRule"], out["a"]), ("P2", "R-Z", 1))


class TableValidationTest(unittest.TestCase):
    def test_detects_inconsistencies(self):
        rows = copy.deepcopy(rt.PRIORITY_RULES)
        self.assertEqual(rt.validate_table({"priorityRules": rows}), [])
        dup_key = rows + [dict(rows[0], order=9)]
        self.assertIn("priorityRules 的 key 重複", rt.validate_table({"priorityRules": dup_key}))
        dup_order = rows + [dict(rows[0], key="N", order=1)]
        self.assertIn("priorityRules 的 order 重複", rt.validate_table({"priorityRules": dup_order}))
        self.assertIn("N 沒有條件函式", rt.validate_table({"priorityRules": dup_order}))
        self.assertIn("條件函式 P3-RESEARCH 沒有對應的規則列", rt.validate_table({"priorityRules": rows[:2]}))


class LatestJsonVersionTest(unittest.TestCase):
    """AC-C04:`latest.json` 頂層帶 `rulesVersion`,且等於程式內常數。"""

    def test_with_rules_version(self):
        base = {"schemaVersion": 1, "items": []}
        out = rt.with_rules_version(base)
        self.assertEqual(out["rulesVersion"], rt.RULES_VERSION)
        self.assertEqual(out["items"], [])
        self.assertNotIn("rulesVersion", base)

    def test_version_format_rules(self):
        for ok in ("2026-11-02", "2026-11-02a", "2024-02-29"):
            self.assertTrue(rt.valid_version(ok), ok)
        for bad in ("2026-02-30", "2026-11-2", "2026-11-02aa", "2026-11-02 ", "20261102"):
            self.assertFalse(rt.valid_version(bad), bad)


if __name__ == "__main__":
    unittest.main()
