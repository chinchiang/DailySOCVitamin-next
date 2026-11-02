"""規則變更紀律:黃金檔版本檢查(SPEC §6.13、AC-C08、INV-71;M1 第 15 張)。

規則:相對基準分支,黃金檔內容(扣除 `rulesVersion`)有改動就必須遞增版本;反之遞增版本也必須有內容變更(空遞增)。
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import rule_discipline as rd  # noqa: E402


def golden(version="2026-11-02e", when="x", **extra):
    return json.dumps({"schemaVersion": 1, "rulesVersion": version,
                       "priorityRules": [{"key": "A", "when": when}], **extra}, ensure_ascii=False, indent=2) + "\n"


BASE = golden()


class VersionFormatParityTest(unittest.TestCase):
    """本檔刻意不匯入 rules_table(要在任何舊版樹上獨立執行),所以版本格式判斷要與它保持一致。"""

    def test_same_verdict_as_rules_table(self):
        from collector import rules_table as rt
        for text in ("2026-11-02", "2026-11-02a", "2026-11-02z", "2026-11-02aa", "2026-11-02A", "2026-13-01", "2026-02-30",
                     "2026-1-2", "26-11-02", "", " 2026-11-02", "2026-11-02\n", None, 20261102, ["2026-11-02"]):
            with self.subTest(text=text):
                self.assertEqual(rd.valid_version(text), rt.valid_version(text))


class VersionProblemsTest(unittest.TestCase):
    def check(self, head, base=BASE):
        return rd.version_problems(base, head)

    def test_identical_golden_files_pass(self):
        self.assertEqual(self.check(golden()), [])

    def test_content_change_without_a_bump_fails(self):
        got = self.check(golden(when="y"))
        self.assertEqual(len(got), 1)
        self.assertIn("未遞增", got[0])

    def test_content_change_with_a_letter_bump_passes(self):
        self.assertEqual(self.check(golden(version="2026-11-02f", when="y")), [])

    def test_content_change_with_a_new_date_passes_even_if_the_letter_is_lower(self):
        self.assertEqual(self.check(golden(version="2026-11-03", when="y")), [])

    def test_a_bump_without_any_content_change_is_an_empty_bump(self):
        got = self.check(golden(version="2026-11-02f"))
        self.assertEqual(len(got), 1)
        self.assertIn("空遞增", got[0])

    def test_a_version_that_goes_backwards_fails(self):
        for lower in ("2026-11-02d", "2026-11-01", "2026-11-02"):
            with self.subTest(lower=lower):
                got = self.check(golden(version=lower, when="y"))
                self.assertEqual(len(got), 1)
                self.assertIn("倒退", got[0])

    def test_a_deep_change_anywhere_counts_as_content_change(self):
        base = golden(params={"epssHigh": 0.5, "nested": {"a": [1, 2, 3]}})
        self.assertEqual(len(rd.version_problems(base, golden(params={"epssHigh": 0.5, "nested": {"a": [1, 2, 4]}}))), 1)
        self.assertEqual(len(rd.version_problems(base, golden(params={"epssHigh": 0.6, "nested": {"a": [1, 2, 3]}}))), 1)

    def test_formatting_only_changes_are_not_content_changes(self):
        reformatted = json.dumps(json.loads(BASE), ensure_ascii=False, separators=(",", ":")) + "\n"
        self.assertEqual(self.check(reformatted), [])
        reordered = json.dumps(dict(reversed(list(json.loads(BASE).items()))), ensure_ascii=False)
        self.assertEqual(self.check(reordered), [])

    def test_a_brand_new_golden_file_has_nothing_to_compare_with(self):
        self.assertEqual(rd.version_problems(None, golden()), [])

    def test_the_head_version_is_always_validated(self):
        for bad in ("2026-13-45", "v1", "", "2026-11-02E", None, 20261102):
            with self.subTest(version=bad):
                head = json.dumps({"rulesVersion": bad, "priorityRules": []})
                for base in (None, BASE):
                    got = rd.version_problems(base, head)
                    self.assertTrue(any("格式" in p for p in got), (base is None, got))

    def test_a_head_without_a_version_fails(self):
        got = rd.version_problems(BASE, json.dumps({"priorityRules": []}))
        self.assertTrue(any("rulesVersion" in p for p in got), got)

    def test_unparsable_files_fail_loudly_and_say_which_side_and_why(self):
        self.assertEqual([p.startswith("新版黃金檔不是合法的 JSON") for p in rd.version_problems(BASE, "{not json")], [True])
        self.assertEqual([p.startswith("基準黃金檔不是合法的 JSON") for p in rd.version_problems("{not json", golden())], [True])
        self.assertEqual(rd.version_problems(BASE, "[]"), ["新版黃金檔的頂層不是物件"])
        self.assertEqual(rd.version_problems("[]", golden()), ["基準黃金檔的頂層不是物件"])

    def test_an_invalid_base_version_cannot_be_compared(self):
        bad_base = json.dumps({"rulesVersion": "bad", "priorityRules": []})
        got = rd.version_problems(bad_base, golden())
        self.assertEqual(len(got), 1)
        self.assertIn("基準黃金檔的 rulesVersion", got[0])
        self.assertIn("無法比較", got[0])

    def test_a_problem_is_a_string_naming_the_versions(self):
        got = self.check(golden(version="2026-11-02f"))
        self.assertIn("2026-11-02e", got[0])
        self.assertIn("2026-11-02f", got[0])


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}).stdout.strip()


def cli(cwd, *args):
    return subprocess.run([sys.executable, "-B", str(ROOT / "collector" / "rule_discipline.py"), "golden", *args],
                          cwd=cwd, capture_output=True, text=True, encoding="utf-8")


class GoldenCliTest(unittest.TestCase):
    """暫存的真實 git 庫:基準提交有黃金檔(版本 e),工作樹的黃金檔是「新版」。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name)
        git(self.repo, "init", "-q", "-b", "main")
        self.golden = self.repo / "tests" / "golden" / "rules-table.json"
        self.golden.parent.mkdir(parents=True)
        self.golden.write_text(BASE, encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "基準")

    def run_cli(self, head, *extra):
        self.golden.write_text(head, encoding="utf-8")
        return cli(self.repo, "--base-ref", "HEAD", *extra)

    def test_unchanged_golden_passes(self):
        done = self.run_cli(BASE)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "黃金檔版本紀律檢查通過"))

    def test_content_change_without_a_bump_fails_with_exit_1(self):
        done = self.run_cli(golden(when="y"))
        self.assertEqual(done.returncode, 1)
        self.assertIn("未遞增", done.stdout)

    def test_empty_bump_fails_with_exit_1(self):
        done = self.run_cli(golden(version="2026-11-02f"))
        self.assertEqual(done.returncode, 1)
        self.assertIn("空遞增", done.stdout)

    def test_content_change_with_a_bump_passes(self):
        self.assertEqual(self.run_cli(golden(version="2026-11-02f", when="y")).returncode, 0)

    def test_an_unknown_ref_fails_loudly_instead_of_passing(self):
        self.golden.write_text(BASE, encoding="utf-8")
        done = cli(self.repo, "--base-ref", "no-such-ref")
        self.assertEqual(done.returncode, 2)
        self.assertIn("基準參照", done.stderr)

    def test_the_comparison_uses_the_given_ref_not_just_head(self):
        # 提交 B:內容改了且升到 f。工作樹再改一次內容但版本仍是 f。
        committed = golden(version="2026-11-02f", when="y")
        self.golden.write_text(committed, encoding="utf-8")
        git(self.repo, "commit", "-q", "-am", "B:內容改了且升到 f")
        self.golden.write_text(golden(version="2026-11-02f", when="z"), encoding="utf-8")
        older = cli(self.repo, "--base-ref", "HEAD~1")             # 相對 A(版本 e):內容有改、版本升了 → 通過
        newer = cli(self.repo, "--base-ref", "HEAD")               # 相對 B(版本 f):內容有改、版本沒升 → 失敗
        self.assertEqual((older.returncode, newer.returncode), (0, 1), (older.stdout, newer.stdout))
        self.assertIn("未遞增", newer.stdout)

    def test_a_ref_without_the_golden_file_means_brand_new(self):
        git(self.repo, "checkout", "-q", "--orphan", "other")
        git(self.repo, "rm", "-rfq", ".")
        (self.repo / "README").write_text("x", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "沒有黃金檔的基準")
        self.golden.parent.mkdir(parents=True, exist_ok=True)
        self.golden.write_text(golden(), encoding="utf-8")
        self.assertEqual(cli(self.repo, "--base-ref", "HEAD").returncode, 0)

    def test_a_missing_head_file_is_a_usage_error(self):
        self.golden.unlink()
        self.assertEqual(cli(self.repo, "--base-ref", "HEAD").returncode, 2)

    def test_base_ref_is_required(self):
        self.assertEqual(cli(self.repo).returncode, 2)


if __name__ == "__main__":
    unittest.main()
