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


OLD = "0" * 40


def rules(head_seq, run="111 completed success", mergeable="clean", base="probe/base", log="", merge=None):
    """假 gh 的固定資料:PR 頭端依序回 head_seq(模擬 API 尚未反映推送);其餘查詢回固定值。"""
    out = [
        {"re": r"^repo view", "out": "o/r"},
        {"re": r"pulls/84 --jq \.head\.sha$", "seq": list(head_seq)},
        {"re": r"^run list .*validate-methodology\.yml", "seq": run if isinstance(run, list) else [run]},
        {"re": r"pulls/84 --jq \.mergeable_state$", "out": mergeable},
        {"re": r"pulls/84 --jq \.base\.ref$", "out": base},
        {"re": r"^run view 111 .*--log-failed", "out": log},
    ]
    if merge is not None:
        out.insert(0, {"re": r"-X PUT repos/o/r/pulls/84/merge", "out": merge[0], "code": merge[1]})
    return out


class WaitForHeadTest(ProbeCase):
    """P1:等 API 的 PR 頭端等於本機 HEAD 才往下;等不到就結束碼 1,不查執行、不合併。"""

    def test_it_waits_until_the_api_reports_the_pushed_head(self):
        self.gh_rules(rules([OLD, OLD, self.head]))
        code, out, err = self.probe("84", "C")
        self.assertEqual(code, 0, out + err)
        self.assertIn(f"head {self.head}", out)
        self.assertEqual(sum(".head.sha" in c for c in self.gh_calls()), 3)
        self.assertNotIn(OLD, out)

    def test_a_head_that_never_arrives_stops_without_looking_at_runs(self):
        self.gh_rules(rules([OLD]))
        code, out, err = self.probe("84", "C", "try-merge")
        self.assertEqual(code, 1, out + err)
        self.assertIn("尚未反映", err)
        self.assertFalse(any(c.startswith("gh run ") or "-X PUT" in c for c in self.gh_calls()), self.gh_calls())


class WaitForRunTest(ProbeCase):
    """P2:等該頭端的 pull_request 驗證跑完;輸出執行編號、結論與合併狀態。"""

    def test_it_waits_for_the_run_to_complete_and_reports_it(self):
        self.gh_rules(rules([self.head], run=["", "111 in_progress null", "111 completed failure"], mergeable="blocked"))
        code, out, err = self.probe("84", "B")
        self.assertEqual(code, 0, out + err)
        self.assertIn("run 111 completed failure", out)
        self.assertIn("mergeable_state blocked", out)
        runs = [c for c in self.gh_calls() if c.startswith("gh run list")]
        self.assertEqual(len(runs), 3)
        self.assertTrue(all(f"--commit {self.head}" in c and "--event pull_request" in c for c in runs), runs)

    def test_a_run_that_never_completes_stops_with_1(self):
        self.gh_rules(rules([self.head], run="111 in_progress null"))
        code, out, err = self.probe("84", "B", "try-merge")
        self.assertEqual(code, 1, out + err)
        self.assertIn("驗證尚未跑完", err)
        self.assertFalse(any("-X PUT" in c for c in self.gh_calls()))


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
