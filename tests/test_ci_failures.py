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
