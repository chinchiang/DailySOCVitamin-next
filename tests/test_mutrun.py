"""變異驗證執行器 tools/mutrun.py 的檢查。

`unittest discover -s tests` 會把 `tests/` 放進匯入路徑,所以測試檔可以用裸名稱匯入同目錄的模組
(例:test_pipeline 的 `from test_committed_data import …`)。mutrun 改用 `-m unittest <模組>` 執行,
也要讓這種測試的基線通過。在暫存目錄的最小 git 庫裡實際執行腳本,不碰工作樹。
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MUTRUN = ROOT / "tools" / "mutrun.py"
TEST_USES_HELPER = (
    "import unittest\n"
    "from helper import f\n"
    "{extra_import}"
    "class T(unittest.TestCase):\n"
    "    def test_f(self):\n"
    "        self.assertEqual(f(), 2)\n"
    "{extra_test}"
)


class TempRepoCase(unittest.TestCase):
    """暫存 git 庫與執行 mutrun 的共用設定(本類別沒有測試)。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        (self.repo / "tests").mkdir(parents=True)
        (self.repo / "docs" / "data").mkdir(parents=True)
        (self.repo / "docs" / "data" / "latest.json").write_text("{}\n", encoding="utf-8")   # mutrun 啟動時備份它
        (self.repo / "tests" / "helper.py").write_text("def f():\n    return 2\n", encoding="utf-8")
        (self.repo / "spec.json").write_text(json.dumps([["ret3", "return 2", "return 3"]]), encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def write_test(self, extra_import="", extra_test=""):
        (self.repo / "tests" / "test_uses_helper.py").write_text(
            TEST_USES_HELPER.format(extra_import=extra_import, extra_test=extra_test), encoding="utf-8")

    def mutrun(self, pythonpath=None):
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        if pythonpath is not None:
            env["PYTHONPATH"] = pythonpath
        return subprocess.run([sys.executable, "-B", str(MUTRUN), "tests/helper.py", "tests.test_uses_helper", "spec.json"],
                              cwd=self.repo, env=env, capture_output=True, text=True)


class MutrunImportPathTest(TempRepoCase):
    def test_bare_import_of_a_sibling_test_module_passes_the_baseline(self):
        self.write_test()
        r = self.mutrun()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("殺死 1 存活 0", r.stdout)
        self.assertEqual((self.repo / "tests" / "helper.py").read_text(encoding="utf-8"), "def f():\n    return 2\n",
                         "跑完要還原被變異檔")

    def test_an_existing_pythonpath_is_kept_behind_tests(self):
        extra = Path(self.tmp.name) / "extra"
        extra.mkdir()
        (extra / "extra_mod.py").write_text("G = 5\n", encoding="utf-8")
        (extra / "helper.py").write_text("def f():\n    return 99\n", encoding="utf-8")   # 同名:tests/ 不在前面就會匯入到這份
        self.write_test("from extra_mod import G\n", "    def test_g(self):\n        self.assertEqual(G, 5)\n")
        r = self.mutrun(pythonpath=str(extra))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("殺死 1 存活 0", r.stdout)



class MutrunAnchorPreflightTest(TempRepoCase):
    """跑基線前預檢:每個原字串在被變異檔裡必須剛好出現一次(回顧改善 R1)。"""

    HELPER = "def f():\n    return 2\n\n\ndef g():\n    return 2\n"

    def test_an_anchor_missing_or_repeated_stops_the_batch_before_the_baseline(self):
        (self.repo / "tests" / "helper.py").write_text(self.HELPER, encoding="utf-8")       # "return 2" 出現兩次
        self.write_test(extra_test="    def test_baseline_fails(self):\n        self.fail('基線會失敗')\n")
        spec = [["twice", "return 2", "return 3"], ["absent", "return 9", "return 3"], ["ok", "def g", "def h"]]
        (self.repo / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
        r = self.mutrun()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        out = r.stdout + r.stderr
        self.assertNotIn("基線未通過", out, "預檢在基線之前")
        self.assertIn("錨點須剛好出現一次 twice:出現 2 次", out)
        self.assertIn("錨點須剛好出現一次 absent:出現 0 次", out)
        self.assertNotIn("ok:", out)
        self.assertEqual((self.repo / "tests" / "helper.py").read_text(encoding="utf-8"), self.HELPER, "不動被變異檔")


if __name__ == "__main__":
    unittest.main()
