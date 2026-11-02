"""回放差異工具(SPEC §6.13、決議 V-2;AC-C02 的最小版;M1 第 15 張)。

一「筆」差異＝一個至少有一個判定欄位不同的項目(與 §13.11 的「258 筆」同義);細節逐欄位列出。
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import judge_chain, replay  # noqa: E402


def out_item(**kw):
    item = {"id": "a", "title": "t", "priority": "P2", "priorityRule": "R-EPSS-HIGH", "admiralty": "B3",
            "confidence": "credible", "action": "HUNT", "owner": "SOC L2(Detection Queue)", "sla": "本週",
            "assessment": {"confLevel": "中", "verify": "需人工覆核", "twLevel": "無", "twNoteZh": "", "twNoteEn": "",
                           "action": "需交叉驗證", "srcHealth": "OK"}}
    item.update(kw)
    return item


class DiffItemsTest(unittest.TestCase):
    def test_identical_outputs_have_no_differences(self):
        side = {"a": out_item()}
        self.assertEqual(replay.diff_items(side, copy.deepcopy(side)), [])

    def test_changed_fields_are_listed_per_field_with_before_and_after(self):
        before = {"a": out_item()}
        after = {"a": out_item(priority="P3", priorityRule="R-RESEARCH")}
        after["a"]["assessment"]["action"] = "僅記錄"
        self.assertEqual(replay.diff_items(before, after), [
            {"id": "a", "changes": {"priority": ["P2", "P3"], "priorityRule": ["R-EPSS-HIGH", "R-RESEARCH"],
                                    "assessment.action": ["需交叉驗證", "僅記錄"]}}])

    def test_every_replayed_field_is_compared(self):
        flat_fields = ["priority", "priorityRule", "admiralty", "confidence", "action", "owner", "sla"]
        for field in flat_fields:
            after = {"a": out_item(**{field: "X"})}
            got = replay.diff_items({"a": out_item()}, after)
            self.assertEqual([list(d["changes"]) for d in got], [[field]], field)
        for key in ["confLevel", "verify", "twLevel", "twNoteZh", "twNoteEn", "action", "srcHealth"]:
            after = {"a": out_item()}
            after["a"]["assessment"][key] = "X"
            got = replay.diff_items({"a": out_item()}, after)
            self.assertEqual([list(d["changes"]) for d in got], [[f"assessment.{key}"]], key)

    def test_a_new_assessment_key_is_compared_too(self):
        after = {"a": out_item()}
        after["a"]["assessment"]["brandNew"] = "v"
        self.assertEqual(replay.diff_items({"a": out_item()}, after),
                         [{"id": "a", "changes": {"assessment.brandNew": [None, "v"]}}])

    def test_fields_outside_the_judgment_layer_are_ignored(self):
        self.assertEqual(replay.diff_items({"a": out_item()}, {"a": out_item(title="changed")}), [])

    def test_items_present_on_one_side_only_are_reported(self):
        got = replay.diff_items({"a": out_item(), "b": out_item(id="b")}, {"a": out_item(), "c": out_item(id="c")})
        self.assertEqual(got, [{"id": "b", "changes": {"(項目)": ["有", "無"]}},
                               {"id": "c", "changes": {"(項目)": ["無", "有"]}}])

    def test_results_are_sorted_by_id(self):
        before = {k: out_item(id=k) for k in ("b", "a", "c")}
        after = {k: out_item(id=k, priority="P3") for k in ("b", "a", "c")}
        self.assertEqual([d["id"] for d in replay.diff_items(before, after)], ["a", "b", "c"])


FIXTURE = ROOT / "tests" / "fixtures" / "replay_inputs.json"


def load_inputs():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class ReplayInputsTest(unittest.TestCase):
    """固定輸入必須涵蓋全部規則,否則「兩版相同差異為 0」可能只是空轉。"""

    @classmethod
    def setUpClass(cls):
        cls.outputs = judge_chain.judge_batch(load_inputs())
        cls.golden = json.loads((ROOT / "tests" / "golden" / "rules-table.json").read_text(encoding="utf-8"))

    def test_inputs_are_plain_fixed_data_with_unique_ids(self):
        data = load_inputs()
        self.assertEqual(set(data), {"confirmations", "sourceStatus", "items"})
        ids = [i["id"] for i in data["items"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_priority_rule_is_hit_by_some_input(self):
        wanted = {row["id"] for row in self.golden["priorityRules"]}
        self.assertEqual({o["priorityRule"] for o in self.outputs.values()}, wanted)

    def test_every_assignable_sop_code_is_hit_by_some_input(self):
        wanted = {row["code"] for row in self.golden["sop"]}
        self.assertEqual({o["action"] for o in self.outputs.values()}, wanted)

    def test_inputs_spread_over_every_priority_and_confidence_level(self):
        self.assertEqual({o["priority"] for o in self.outputs.values()}, {"P0", "P1", "P2", "P3"})
        self.assertEqual({o["confidence"] for o in self.outputs.values()}, {"confirmed", "credible", "unverified"})

    def test_a_health_failure_is_present_so_the_status_column_is_exercised(self):
        self.assertIn("Error", {o["assessment"]["srcHealth"] for o in self.outputs.values()})
        self.assertIn("OK", {o["assessment"]["srcHealth"] for o in self.outputs.values()})


class FieldCoverageTest(unittest.TestCase):
    """判定層日後新增輸出欄位卻忘了納入回放,測試要失敗(SPEC §6.13:欄位涵蓋判定層全部輸出)。"""

    @classmethod
    def setUpClass(cls):
        inputs = load_inputs()
        out = judge_chain.judge_batch(inputs)
        cls.touched = set()                       # 判定層新增或改動的頂層欄位
        for item in inputs["items"]:
            judged = out[item["id"]]
            cls.touched |= set(judged) - set(item)
            cls.touched |= {k for k in item if k in judged and judged[k] != item[k]}

    def test_every_touched_field_is_replayed_or_explicitly_excluded(self):
        covered = set(replay.REPLAY_FIELDS) | {replay.ASSESSMENT} | set(replay.NOT_REPLAYED)
        self.assertEqual(sorted(self.touched - covered), [])

    def test_the_exclusion_list_is_honest(self):
        self.assertEqual(set(replay.NOT_REPLAYED) & (set(replay.REPLAY_FIELDS) | {replay.ASSESSMENT}), set())
        self.assertEqual(sorted(set(replay.NOT_REPLAYED) - self.touched), [])         # 沒有過期的排除項
        for field, reason in replay.NOT_REPLAYED.items():
            self.assertTrue(reason.strip(), field)

    def test_confirmation_evidence_is_never_part_of_the_report(self):
        for private in ("confirmationSources", "confirmationRetractions"):
            self.assertIn(private, replay.NOT_REPLAYED)


def copy_tree(dest, edit=None, drop=()):
    """把 `collector/` 複製成一個獨立的程式碼樹(當作「舊」或「新」一版);可改一個檔案或拿掉某些檔案。"""
    shutil.copytree(ROOT / "collector", dest / "collector", ignore=shutil.ignore_patterns("__pycache__"))
    for name in drop:
        (dest / "collector" / name).unlink()
    if edit:
        name, old, new = edit
        path = dest / "collector" / name
        text = path.read_text(encoding="utf-8")
        assert old in text, f"測試前提不成立:{name} 裡找不到 {old!r}"
        path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return dest


class ReplayTwoVersionsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_two_identical_versions_have_zero_differences(self):
        self.assertEqual(replay.replay(FIXTURE, ROOT, copy_tree(self.tmp / "same")), {"count": 0, "diffs": []})

    def test_deliberately_changing_one_rule_gives_exactly_the_expected_difference(self):
        # epssHigh 0.5 → 0.9:只有 epss = 0.6 的 `epss-high` 掉出規則 9(P2 → P3,保底規則);
        # 評估欄位隨之:P2 ∧ cred 3 → 「需交叉驗證」;P3 ∧ cred 3 → 「僅記錄」(附錄 E assessment.action 第 6、9 列)
        head = copy_tree(self.tmp / "head", edit=("rules_table.py", '"epssHigh": 0.5', '"epssHigh": 0.9'))
        self.assertEqual(replay.replay(FIXTURE, ROOT, head), {"count": 1, "diffs": [
            {"id": "epss-high", "changes": {"priority": ["P2", "P3"], "priorityRule": ["R-EPSS-HIGH", "R-RESEARCH"],
                                            "assessment.action": ["需交叉驗證", "僅記錄"]}}]})

    def test_one_change_that_touches_two_items_gives_exactly_two_entries(self):
        # cvssCritical 9.0 → 9.6:`cvss-edge`(9.5)與 `tvn-critical`(9.1)都掉出規則
        head = copy_tree(self.tmp / "head", edit=("rules_table.py", '"cvssCritical": 9.0', '"cvssCritical": 9.6'))
        got = replay.replay(FIXTURE, ROOT, head)
        self.assertEqual(got["count"], 2)
        self.assertEqual(got["diffs"], [
            {"id": "cvss-edge", "changes": {"priority": ["P2", "P3"], "priorityRule": ["R-CVSS-EDGE", "R-RESEARCH"],
                                            "assessment.action": ["需交叉驗證", "僅記錄"]}},
            {"id": "tvn-critical", "changes": {"priority": ["P2", "P3"], "priorityRule": ["R-TVN-CRITICAL", "R-RESEARCH"],
                                               "assessment.action": ["建議納入日報", "僅記錄"]}}])

    def test_a_version_without_the_judge_chain_cannot_be_compared(self):
        # 這張自己的 PR 就是這種情況:基準分支還沒有 judge_chain
        base = copy_tree(self.tmp / "base", drop=("judge_chain.py",))
        got = replay.replay(FIXTURE, base, ROOT)
        self.assertEqual(list(got), ["unavailable"])
        self.assertEqual(list(got["unavailable"]), ["base"])
        self.assertIn("judge_chain", got["unavailable"]["base"])

    def test_a_crash_while_judging_is_reported_as_unavailable_not_as_a_traceback(self):
        head = copy_tree(self.tmp / "head", edit=("judge_chain.py", "    status = inputs.get(\"sourceStatus\", {})\n",
                                                   "    raise RuntimeError(\"boom\")\n    status = {}\n"))
        got = replay.replay(FIXTURE, ROOT, head)
        self.assertEqual(list(got), ["unavailable"])
        self.assertEqual(list(got["unavailable"]), ["head"])
        self.assertIn("判定執行失敗", got["unavailable"]["head"])
        self.assertIn("boom", got["unavailable"]["head"])

    def test_either_side_can_be_the_unavailable_one(self):
        head = copy_tree(self.tmp / "head", drop=("judge_chain.py",))
        got = replay.replay(FIXTURE, ROOT, head)
        self.assertEqual(list(got["unavailable"]), ["head"])
        both = replay.replay(FIXTURE, head, head)
        self.assertEqual(sorted(both["unavailable"]), ["base", "head"])


class FormatReportTest(unittest.TestCase):
    def test_count_line_comes_first_and_each_item_has_one_line(self):
        result = {"count": 2, "diffs": [
            {"id": "a", "changes": {"priority": ["P2", "P3"], "assessment.action": ["需交叉驗證", "僅記錄"]}},
            {"id": "b", "changes": {"(項目)": ["有", "無"], "sla": [None, "24h"]}}]}
        self.assertEqual(replay.format_report(result),
                         "回放差異筆數:2\n"
                         "- a: assessment.action 需交叉驗證 → 僅記錄; priority P2 → P3\n"
                         "- b: (項目) 有 → 無; sla (無) → 24h\n")

    def test_zero_differences_is_a_single_line(self):
        self.assertEqual(replay.format_report({"count": 0, "diffs": []}), "回放差異筆數:0\n")

    def test_unavailable_says_why_per_side(self):
        text = replay.format_report({"unavailable": {"base": "沒有 judge_chain"}})
        self.assertEqual(text, "回放差異筆數:無法比對\n- 基準版:沒有 judge_chain\n")


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}).stdout.strip()


def cli(cwd, *args):
    return subprocess.run([sys.executable, "-B", "-m", "collector.replay", *args], cwd=cwd, capture_output=True,
                          text=True, encoding="utf-8")


class ReplayCliTest(unittest.TestCase):
    """用暫存的真實 git 庫驗證 `--base-ref`:第一個提交是舊版,第二個提交把 epssHigh 改成 0.9。"""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.repo = Path(cls._tmp.name)
        git(cls.repo, "init", "-q", "-b", "main")
        copy_tree(cls.repo)
        git(cls.repo, "add", "-A")
        git(cls.repo, "commit", "-q", "-m", "舊版")
        rules = cls.repo / "collector" / "rules_table.py"
        rules.write_text(rules.read_text(encoding="utf-8").replace('"epssHigh": 0.5', '"epssHigh": 0.9', 1), encoding="utf-8")
        git(cls.repo, "commit", "-q", "-am", "新版:epssHigh 0.9")
        cls.inputs = str(FIXTURE)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_base_ref_prints_the_expected_report(self):
        done = cli(self.repo, "--inputs", self.inputs, "--base-ref", "HEAD~1")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "回放差異筆數:1\n"
                                      "- epss-high: assessment.action 需交叉驗證 → 僅記錄; "
                                      "priority P2 → P3; priorityRule R-EPSS-HIGH → R-RESEARCH\n")

    def test_same_ref_means_zero_differences(self):
        done = cli(self.repo, "--inputs", self.inputs, "--base-ref", "HEAD")
        self.assertEqual((done.returncode, done.stdout), (0, "回放差異筆數:0\n"))

    def test_base_root_works_without_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = copy_tree(Path(tmp) / "base")
            done = cli(self.repo, "--inputs", self.inputs, "--base-root", str(base))
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertTrue(done.stdout.startswith("回放差異筆數:1\n"))

    def test_an_unknown_ref_fails_loudly_instead_of_passing(self):
        done = cli(self.repo, "--inputs", self.inputs, "--base-ref", "no-such-ref")
        self.assertEqual(done.returncode, 2)
        self.assertIn("基準參照", done.stderr)
        self.assertEqual(done.stdout, "")

    def test_a_base_without_the_judge_chain_is_reported_as_not_comparable(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            git(repo, "init", "-q", "-b", "main")
            copy_tree(repo, drop=("judge_chain.py",))
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", "還沒有 judge_chain 的舊版")
            shutil.copy(ROOT / "collector" / "judge_chain.py", repo / "collector" / "judge_chain.py")
            done = cli(repo, "--inputs", self.inputs, "--base-ref", "HEAD")
            self.assertEqual(done.returncode, 3, done.stderr)
            self.assertTrue(done.stdout.startswith("回放差異筆數:無法比對\n- 基準版:"), done.stdout)
            self.assertIn("judge_chain", done.stdout)

    def test_a_ref_that_has_no_collector_directory_at_all_is_not_comparable(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            git(repo, "init", "-q", "-b", "main")
            (repo / "README").write_text("還沒有 collector", encoding="utf-8")
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", "最早的基準:沒有 collector")
            copy_tree(repo)
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", "加入 collector")
            done = cli(repo, "--inputs", self.inputs, "--base-ref", "HEAD~1")
            self.assertEqual(done.returncode, 3, done.stderr)
            self.assertTrue(done.stdout.startswith("回放差異筆數:無法比對\n- 基準版:"), done.stdout)

    def test_inputs_default_to_the_committed_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = copy_tree(Path(tmp) / "base")
            done = cli(ROOT, "--base-root", str(base))
            self.assertEqual((done.returncode, done.stdout), (0, "回放差異筆數:0\n"), done.stderr)

    def test_usage_errors_exit_with_2(self):
        self.assertEqual(cli(self.repo, "--inputs", self.inputs).returncode, 2)                      # 沒給基準
        both = cli(self.repo, "--inputs", self.inputs, "--base-ref", "HEAD", "--base-root", str(self.repo))
        self.assertEqual(both.returncode, 2)                                                          # 兩個都給


if __name__ == "__main__":
    unittest.main()
