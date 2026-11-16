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
        {"re": r"pulls/84 --jq \.mergeable_state$", "seq": mergeable if isinstance(mergeable, list) else [mergeable]},
        {"re": r"pulls/84 --jq \.base\.ref$", "out": base},
        {"re": r"^run view 111 .*--log-failed", "out": log},
        {"re": r"pulls/84 --jq \{state,merged\}$", "out": '{"merged":false,"state":"open"}'},
        {"re": rf"git/ref/heads/{base} --jq \.object\.sha$", "out": "b" * 40},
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

    def test_mergeable_state_is_polled_past_unknown(self):
        """執行剛跑完時 GitHub 常回 unknown(舊的手工腳本因此先 sleep 5 再讀)。"""
        self.gh_rules(rules([self.head], run="111 completed failure", mergeable=["unknown", "unknown", "blocked"]))
        code, out, err = self.probe("84", "B")
        self.assertEqual(code, 0, out + err)
        self.assertIn("mergeable_state blocked", out)
        self.assertNotIn("mergeable_state unknown", out)

    def test_a_run_that_never_completes_stops_with_1(self):
        self.gh_rules(rules([self.head], run="111 in_progress null"))
        code, out, err = self.probe("84", "B", "try-merge")
        self.assertEqual(code, 1, out + err)
        self.assertIn("驗證尚未跑完", err)
        self.assertFalse(any("-X PUT" in c for c in self.gh_calls()))


# gh run view --log-failed 的實際格式:工作名稱、步驟名稱、時間戳與內容,以 tab 分隔(取自 M1 探針 run 43800471014)
LOG = "\n".join(f"test\tRun tests\t2026-11-16T03:51:{i:02d}.1234567Z {line}" for i, line in enumerate([
    "test_allowed_paths_pass (test_public_gate.G1PathTest.test_allowed_paths_pass) ... ok",
    "======================================================================",
    "FAIL: test_current_tree_has_no_secrets (test_secret_patterns.RepoIsCleanTest.test_current_tree_has_no_secrets)",
    "Traceback (most recent call last):",
    "AssertionError: Lists differ: [] != ['probe-leak.txt:2: github-token (ghp_…共 40 字元)']",
    "ERROR: test_x (test_y.Z.test_x)",
    "Ran 1360 tests in 37.332s",
    "FAILED (failures=1, errors=1)",
    "##[error]Process completed with exit code 1.",
]))


class FailureLinesTest(ProbeCase):
    """P3:結論 failure 時只抽 FAIL:/ERROR:/AssertionError/Ran/FAILED 行並去掉日誌前綴;success 時不抽。"""

    def test_only_the_failure_summary_lines_are_kept_without_the_log_prefix(self):
        self.gh_rules(rules([self.head], run="111 completed failure", log=LOG))
        code, out, err = self.probe("84", "B")
        self.assertEqual(code, 0, out + err)
        kept = out.split("-- 失敗摘要\n", 1)[1].splitlines()
        self.assertEqual(kept, [
            "FAIL: test_current_tree_has_no_secrets (test_secret_patterns.RepoIsCleanTest.test_current_tree_has_no_secrets)",
            "AssertionError: Lists differ: [] != ['probe-leak.txt:2: github-token (ghp_…共 40 字元)']",
            "ERROR: test_x (test_y.Z.test_x)",
            "Ran 1360 tests in 37.332s",
            "FAILED (failures=1, errors=1)",
        ])
        self.assertIn("gh run view 111 -R o/r --log-failed", self.gh_calls())

    def test_a_green_run_has_no_failure_summary(self):
        self.gh_rules(rules([self.head], run="111 completed success", log=LOG))
        code, out, err = self.probe("84", "A")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("失敗摘要", out)
        self.assertFalse(any(c.startswith("gh run view") for c in self.gh_calls()))


BLOCKED = ('HTTP/2.0 405 Method Not Allowed\nContent-Type: application/json\n\n'
           '{"message":"Repository rule violations found\\n\\nRequired status check \\"test\\" is failing.\\n\\n","status":"405"}')


class TryMergeTest(ProbeCase):
    """P4:try-merge 以 squash 並綁定頭端嘗試合併,印出 HTTP 狀態與訊息、合併後狀態與基底分支 SHA。"""

    def test_it_tries_a_head_bound_squash_merge_and_reports_the_refusal(self):
        self.gh_rules(rules([self.head], run="111 completed failure", mergeable="blocked", merge=(BLOCKED, 1)))
        code, out, err = self.probe("84", "B", "try-merge")
        self.assertEqual(code, 0, out + err)
        puts = [c for c in self.gh_calls() if "-X PUT" in c]
        self.assertEqual(len(puts), 1, self.gh_calls())
        self.assertIn("repos/o/r/pulls/84/merge", puts[0])
        self.assertIn("merge_method=squash", puts[0])
        self.assertIn(f"sha={self.head}", puts[0])
        self.assertIn("HTTP/2.0 405 Method Not Allowed", out)
        self.assertIn('Required status check \\"test\\" is failing', out)
        self.assertNotIn("Content-Type", out)
        self.assertIn('{"merged":false,"state":"open"}', out)
        self.assertIn(f"probe/base {'b' * 40}", out)

    def test_a_merge_request_without_an_http_response_is_an_error(self):
        self.gh_rules(rules([self.head], run="111 completed failure", merge=("", 1)))
        code, out, err = self.probe("84", "B", "try-merge")
        self.assertEqual(code, 1, out + err)
        self.assertIn("合併請求沒有回應", out + err)

    def test_without_try_merge_nothing_is_merged(self):
        self.gh_rules(rules([self.head], run="111 completed failure", merge=(BLOCKED, 1)))
        code, out, err = self.probe("84", "B")
        self.assertEqual(code, 0, out + err)
        self.assertFalse(any("-X PUT" in c for c in self.gh_calls()))


class MergeGuardTest(ProbeCase):
    """P5:try-merge 只用在基底為 probe/* 的拉取請求;否則結束碼 2,完全不送合併(綠燈時會真的合進 main)。"""

    def test_try_merge_refuses_a_pull_request_whose_base_is_not_a_probe_branch(self):
        for base in ("main", "feature/probe", "probe", "probe/"):
            with self.subTest(base=base):
                self.setUp()
                self.gh_rules(rules([self.head], run="111 completed success", base=base, merge=('HTTP/2.0 200 OK', 0)))
                code, out, err = self.probe("84", "A", "try-merge")
                self.assertEqual(code, 2, out + err)
                self.assertIn("probe/", err)
                self.assertFalse(any("-X PUT" in c for c in self.gh_calls()), self.gh_calls())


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
