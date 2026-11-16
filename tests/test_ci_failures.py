"""CI 失敗摘要工具 tools/ci_failures.sh(第 28 張回顧第 6 項)。用假的 `gh`(見 test_merge_tools.FAKE_GH)實際執行。"""
import subprocess
import unittest
from pathlib import Path

from test_merge_tools import ScriptCase

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "ci_failures.sh"


class FailuresCase(ScriptCase):
    def run_script(self, *args):
        r = subprocess.run(["bash", str(SCRIPT), *args], cwd=self.base, env=self.env(), capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr


# gh run view --log-failed 的實際格式:工作名稱、步驟名稱、時間戳與內容,以 tab 分隔(取自 M1 探針 run 43800471014)
def log(*lines):
    return "\n".join(f"test\tPython tests (fixed data only)\t2026-11-16T03:51:{i:02d}.1234567Z {line}"
                     for i, line in enumerate(lines))


LOG = log(
    "test_allowed_paths_pass (test_public_gate.G1PathTest.test_allowed_paths_pass) ... ok",
    "======================================================================",
    "FAIL: test_current_tree_has_no_secrets (test_secret_patterns.RepoIsCleanTest.test_current_tree_has_no_secrets)",
    "Traceback (most recent call last):",
    "AssertionError: Lists differ: [] != ['probe-leak.txt:2: github-token (ghp_…共 40 字元)']",
    "ERROR: test_x (test_y.Z.test_x)",
    "Ran 1360 tests in 37.332s",
    "FAILED (failures=1, errors=1)",
    "##[error]Process completed with exit code 1.",
)
SUMMARY = [
    "FAIL: test_current_tree_has_no_secrets (test_secret_patterns.RepoIsCleanTest.test_current_tree_has_no_secrets)",
    "AssertionError: Lists differ: [] != ['probe-leak.txt:2: github-token (ghp_…共 40 字元)']",
    "ERROR: test_x (test_y.Z.test_x)",
    "Ran 1360 tests in 37.332s",
    "FAILED (failures=1, errors=1)",
]


class ExtractTest(FailuresCase):
    """C1:只留 FAIL:/ERROR:/AssertionError/Ran/FAILED 行並去掉日誌前綴;repo 有給才帶 -R。"""

    def test_only_the_summary_lines_are_kept_without_the_log_prefix(self):
        self.gh_rules([{"re": r"^run view 111", "out": LOG}])
        code, out, err = self.run_script("111", "o/r")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(out.splitlines(), SUMMARY)
        self.assertEqual(self.gh_calls(), ["gh run view 111 -R o/r --log-failed"])

    def test_without_a_repo_gh_uses_its_default(self):
        self.gh_rules([{"re": r"^run view 111", "out": LOG}])
        code, out, err = self.run_script("111")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.gh_calls(), ["gh run view 111 --log-failed"])


class BomTest(FailuresCase):
    """C2:真實日誌的第一行在第三欄(時間戳)前帶 BOM(run 43800471014 以 od 核對);只跑 1 個測試時印單數的 `Ran 1 test`。"""

    def test_a_summary_line_right_after_the_bom_is_kept(self):
        first, rest = log("FAIL: test_a (m.C.test_a)", "Ran 1 test in 0.1s").split("\n", 1)
        job, step, text = first.split("\t", 2)
        self.gh_rules([{"re": r"^run view 111", "out": f"{job}\t{step}\t\ufeff{text}\n{rest}"}])
        code, out, err = self.run_script("111")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(out.splitlines(), ["FAIL: test_a (m.C.test_a)", "Ran 1 test in 0.1s"])


class NoSummaryTest(FailuresCase):
    """C3:日誌裡沒有可辨識的摘要行(例如失敗在安裝步驟)→ 結束碼 1,提示看全文。"""

    def test_no_summary_lines_is_exit_1_with_a_hint(self):
        self.gh_rules([{"re": r"^run view 111", "out": log("pip: command not found", "##[error]Process completed with exit code 127.")}])
        code, out, err = self.run_script("111", "o/r")
        self.assertEqual(code, 1, out + err)
        self.assertEqual(out, "")
        self.assertIn("gh run view 111 -R o/r --log-failed", err)


class SuccessfulRunTest(FailuresCase):
    """C3 的特例:成功的執行 --log-failed 是空的;提示要寫明「沒有失敗的步驟」,不要看起來像失敗。"""

    def test_an_empty_failed_log_says_there_was_no_failed_step(self):
        self.gh_rules([{"re": r"^run view 111", "out": ""}])
        code, out, err = self.run_script("111", "o/r")
        self.assertEqual(code, 1, out + err)
        self.assertIn("沒有失敗的步驟", err)
        self.assertNotIn("失敗摘要行", err)


class ErrorsTest(FailuresCase):
    """C4:用法錯誤不呼叫 gh;gh 查詢失敗。兩者都是結束碼 2。"""

    def test_bad_arguments_are_usage_errors_before_any_gh_call(self):
        self.gh_rules([])
        for args in ([], ["x"], ["12a"], ["111", "o/r", "extra"]):
            with self.subTest(args=args):
                code, out, err = self.run_script(*args)
                self.assertEqual(code, 2, out + err)
                self.assertIn("用法", err)
        self.assertEqual(self.gh_calls(), [])

    def test_a_failing_gh_query_is_exit_2_with_the_reason(self):
        self.gh_rules([{"re": r"^run view 111", "out": "", "code": 1}])
        code, out, err = self.run_script("111", "o/r")
        self.assertEqual(code, 2, out + err)
        self.assertIn("讀不到執行 111 的失敗日誌", err)


if __name__ == "__main__":
    unittest.main()
