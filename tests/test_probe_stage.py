"""線上探針的單一階段記錄工具 tools/probe_stage.sh(第 28 張回顧第 5 項)。

用假的 `gh`(見 test_merge_tools.FAKE_GH)實際執行腳本;git 用暫存目錄裡的真實庫取本機 HEAD。不碰 GitHub。
"""
import subprocess
import unittest
from pathlib import Path

from test_merge_tools import ScriptCase, git

ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "tools" / "probe_stage.sh"


class ProbeCase(ScriptCase):
    def setUp(self):
        super().setUp()
        self.work = self.base / "work"
        self.work.mkdir()
        git(self.work, "init", "-q")
        git(self.work, "commit", "-q", "--allow-empty", "-m", "stage")
        self.head = git(self.work, "rev-parse", "HEAD")

    def probe(self, *args, **env):
        env = self.env(PROBE_POLL_SECONDS="0", PROBE_POLL_TRIES="3", **env)
        r = subprocess.run(["bash", str(PROBE), *args], cwd=self.work, env=env, capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr


class UsageTest(ProbeCase):
    """P6:缺參數、PR 編號不是數字、第三個參數不是 try-merge → 結束碼 2,不呼叫 gh。"""

    def test_bad_arguments_are_usage_errors_before_any_gh_call(self):
        self.gh_rules([])
        for args in ([], ["84"], ["x", "A"], ["84", "A", "merge"], ["84", "A", "try-merge", "extra"]):
            with self.subTest(args=args):
                code, out, err = self.probe(*args)
                self.assertEqual(code, 2, out + err)
                self.assertIn("用法", err)
        self.assertEqual(self.gh_calls(), [])


if __name__ == "__main__":
    unittest.main()
