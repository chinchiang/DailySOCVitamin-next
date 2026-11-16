"""資料提交腳本 tools/commit_data.sh(第 24 張;SPEC §3.4「寫入 main」、§7.4「提交 job」、INV-45、INV-47、INV-54;AC-G06)。

假的 `gh` 依參數回固定資料並記下指令(見 test_merge_tools.FAKE_GH);git 操作在暫存目錄裡的真實裸庫上進行。
不碰 GitHub(INV-53)。各情境的預期取自 SPEC §7.4 提交 job 的第 3~5 點與票 24 的勾選項。
"""
import json
import os
import re
import subprocess
import unittest
from pathlib import Path

from test_merge_tools import ScriptCase, git

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "commit_data.sh"
REPO = "o/r"
TOKEN = "SENTINEL-TOKEN-9f3a"
BRANCH = "intel/collect-77-1"


class CommitCase(ScriptCase):
    def setUp(self):
        super().setUp()
        self.origin = self.base / "origin.git"
        self.work = self.base / "work"
        git(self.base, "init", "-q", "--bare", "-b", "main", str(self.origin))
        git(self.base, "clone", "-q", str(self.origin), str(self.work))
        self.write("docs/data/latest.json", {"generatedAt": "old"})
        self.write("state/source-freshness.json", {"lastKept": {}})
        self.write("README.md", "readme\n")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "base")
        git(self.work, "push", "-q", "origin", "main")

    def write(self, rel, content):
        p = self.work / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")

    def new_data(self):
        """模擬提交 job 把產物蓋到工作目錄上。"""
        self.write("docs/data/latest.json", {"generatedAt": "new"})
        self.write("state/source-freshness.json", {"lastKept": {"cisa_kev": "x"}})

    def rules(self, *, run_seq=("123",), run_codes=(0,), conclusion="", conclusion_code=0, final="success",
              watch_codes=(0,), merge_codes=(0,), dispatch_code=0):
        self.gh_rules([
            {"re": r"^pr create", "out": "https://github.com/o/r/pull/9"},
            {"re": r"^run list", "seq": list(run_seq), "codes": list(run_codes)},
            {"re": r"^api repos/o/r/actions/runs/123 --jq \.conclusion", "seq": [conclusion, final],
             "codes": [conclusion_code, 0]},
            {"re": r"^api -X POST repos/o/r/actions/runs/123/approve", "out": ""},
            {"re": r"^run watch 123", "codes": list(watch_codes)},
            {"re": r"^pr merge", "codes": list(merge_codes)},
            {"re": r"^api -X DELETE repos/o/r/git/refs/heads/", "out": ""},
            {"re": r"^workflow run deploy-pages\.yml --ref main", "code": dispatch_code},
        ])

    def run_script(self, **env):
        base = {"GH_REPO": REPO, "RUN_ID": "77", "RUN_ATTEMPT": "1", "GH_TOKEN": TOKEN, "GIT_TOKEN": TOKEN,
                "VALIDATION_POLLS": "3", "VALIDATION_POLL_SECONDS": "0", "RETRY_BACKOFF_SECONDS": "0"}
        base.update(env)
        full = self.isolated(**{k: v for k, v in base.items() if v is not None})
        for k in [k for k, v in base.items() if v is None]:
            full.pop(k, None)                                   # 本機環境若有同名變數也要拿掉
        r = subprocess.run(["bash", str(SCRIPT)], cwd=self.work, env=full, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def isolated(self, **extra):
        """隔離本機的全域與系統 git 設定:不得讀到開發機的真實憑證(credential helper)或使用者設定。"""
        return self.env(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0", **extra)

    def calls(self, prefix):
        return [c for c in self.gh_calls() if c.startswith("gh " + prefix)]

    def remote_branch_files(self):
        out = subprocess.run(["git", "ls-tree", "-r", "--name-only", f"refs/heads/{BRANCH}"], cwd=self.origin,
                             capture_output=True, text=True).stdout
        return sorted(out.split())


class SetupTest(CommitCase):
    def test_a_missing_environment_variable_is_a_setup_error(self):
        self.rules()
        self.new_data()
        for name in ("GH_REPO", "RUN_ID", "RUN_ATTEMPT", "GH_TOKEN", "GIT_TOKEN"):
            with self.subTest(name=name):
                code, out = self.run_script(**{name: None})
                self.assertEqual(code, 2, out)
        self.assertEqual(self.gh_calls(), [])

    def test_no_data_changes_ends_without_a_pr_or_a_deploy(self):
        self.rules()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertIn("沒有資料變更", out)
        self.assertEqual(self.gh_calls(), [])


class HappyPathTest(CommitCase):
    def test_commits_only_data_opens_a_pr_waits_merges_the_validated_head_and_deploys(self):
        self.rules()
        self.new_data()
        self.write("README.md", "changed by something else\n")                     # 不得一起提交
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        [create] = self.calls("pr create")
        self.assertIn(f"--head {BRANCH}", create)
        self.assertRegex(create, r"--title chore\(intel\): 排程收集 \d{4}-\d{2}-\d{2} \d{2}:\d{2} CST\(UTC\+8\)")
        self.assertEqual(self.remote_branch_files(), ["README.md", "docs/data/latest.json", "state/source-freshness.json"])
        head = subprocess.run(["git", "rev-parse", f"refs/heads/{BRANCH}"], cwd=self.origin,
                              capture_output=True, text=True).stdout.strip()
        readme = subprocess.run(["git", "show", f"{head}:README.md"], cwd=self.origin, capture_output=True, text=True).stdout
        self.assertEqual(readme, "readme\n")                                         # 只提交 docs/data/ 與 state/
        [merge] = self.calls("pr merge")
        self.assertIn(f"--squash --match-head-commit {head}", merge)                # 綁定已驗證的提交(INV-45)
        self.assertTrue(self.calls(f"api -X DELETE repos/o/r/git/refs/heads/{BRANCH}"))
        self.assertEqual(self.calls("workflow run"), ["gh workflow run deploy-pages.yml --ref main"])
        self.assertEqual(self.calls("api -X POST"), [])                              # 沒有 action_required 就不核准


class ValidationTest(CommitCase):
    def test_a_run_waiting_for_approval_is_approved_before_watching(self):
        self.rules(conclusion="action_required")
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls("api -X POST"), ["gh api -X POST repos/o/r/actions/runs/123/approve"])
        log = self.gh_calls()
        self.assertLess(log.index("gh api -X POST repos/o/r/actions/runs/123/approve"),
                        next(n for n, c in enumerate(log) if c.startswith("gh run watch")))

    def test_failed_validation_stops_and_leaves_the_pr_open(self):
        self.rules(watch_codes=(1,), final="failure")
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 1, out)
        self.assertIn("::error title=方法論驗證失敗::", out)
        self.assertIn("驗證結論是 failure,", out)                                    # 不是「未知」(PR #60 的訊息)
        self.assertEqual(self.calls("pr merge"), [])
        self.assertEqual(self.calls("workflow run"), [])
        self.assertEqual(self.calls("api -X DELETE"), [])                            # PR 與分支留著,資料不丟

    def test_a_failed_watch_does_not_merge_even_if_the_conclusion_reads_success(self):   # 兩道都要過
        self.rules(watch_codes=(1,), final="success")
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 1, out)
        self.assertIn("::error title=方法論驗證失敗::", out)
        self.assertEqual(self.calls("pr merge"), [])

    def test_a_validation_run_that_never_appears_stops_with_the_pr_open(self):
        self.rules(run_seq=("",))
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 1, out)
        self.assertIn("::error title=找不到驗證執行::", out)
        self.assertEqual(len(self.calls("run list")), 3)                             # VALIDATION_POLLS 次
        self.assertEqual(self.calls("pr merge"), [])


class RetryTest(CommitCase):
    def test_a_rejected_merge_is_retried_after_realigning_and_revalidating(self):   # AC-P09 同類情境
        self.rules(merge_codes=(1, 0))
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertIn("::warning title=合併被拒::第 1 次嘗試", out)
        self.assertEqual(len(self.calls("pr merge")), 2)
        self.assertEqual(len(self.calls("run watch")), 2)                            # 每次都重新驗證
        self.assertEqual(len(self.calls("pr create")), 1)                            # 同一個 PR
        self.assertEqual(len(self.calls("workflow run")), 1)

    def test_three_rejected_merges_fail_and_leave_the_pr_open(self):
        self.rules(merge_codes=(1, 1, 1))
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 1, out)
        self.assertEqual(len(self.calls("pr merge")), 3)
        self.assertIn("::error title=提交失敗::3 次嘗試都沒有合併;PR https://github.com/o/r/pull/9 留著", out)
        self.assertEqual(self.calls("workflow run"), [])

    def test_a_rebase_conflict_is_not_resolved_automatically(self):                # §7.4 提交 job 第 4 點
        other = self.base / "other"
        git(self.base, "clone", "-q", str(self.origin), str(other))
        (other / "state" / "source-freshness.json").write_text('{"lastKept": {"manual": "fix"}}', encoding="utf-8")
        git(other, "commit", "-q", "-am", "manual fix")
        git(other, "push", "-q", "origin", "main")
        self.rules()
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 1, out)
        self.assertIn("衝突檔案:state/source-freshness.json", out)
        self.assertEqual(self.calls("pr create"), [])
        self.assertFalse((self.work / ".git" / "rebase-merge").exists())              # rebase 已放棄,沒有卡在一半
        manual = subprocess.run(["git", "show", "main:state/source-freshness.json"], cwd=self.origin,
                                capture_output=True, text=True).stdout
        self.assertIn("manual", manual)                                              # 人工修正沒有被蓋掉
        saved = subprocess.run(["git", "show", f"refs/heads/{BRANCH}:docs/data/latest.json"], cwd=self.origin,
                               capture_output=True, text=True).stdout
        self.assertIn("new", saved)                                                  # 本輪資料留在分支上,沒有丟


class FailureDetectionTest(CommitCase):
    """不得把失敗當成成功:非 success 的驗證結論、提交失敗、查詢失敗都要看得見(§7.4 提交 job、INV-45)。"""

    def test_a_validation_that_is_not_success_does_not_merge(self):
        for final in ("neutral", "skipped", "cancelled"):
            with self.subTest(final=final):
                self.setUp()
                self.rules(final=final)
                self.new_data()
                code, out = self.run_script()
                self.assertEqual(code, 1, out)
                self.assertIn("::error title=方法論驗證失敗::", out)
                self.assertIn(f"驗證結論是 {final},", out)
                self.assertEqual(self.calls("pr merge"), [])

    def test_a_failed_commit_stops_before_pushing(self):
        hook = self.work / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        self.rules()
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 2, out)
        self.assertIn("::error title=提交失敗::", out)
        self.assertEqual(self.gh_calls(), [])

    def test_a_failed_conclusion_query_warns_and_still_waits_for_the_run(self):
        self.rules(conclusion_code=1)
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertIn("::warning title=查不到驗證狀態::", out)
        self.assertTrue(self.calls("run watch"))

    def test_a_failed_run_list_call_is_reported(self):
        self.rules(run_seq=("", "123"), run_codes=(1, 0))
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertIn("::warning title=查詢驗證執行失敗::", out)


class DeployTriggerTest(CommitCase):
    def test_a_failed_deploy_trigger_is_only_a_warning(self):                      # INV-54、AC-G06
        self.rules(dispatch_code=1)
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertIn("::warning title=觸發部署失敗::", out)


class TokenHygieneTest(CommitCase):
    def test_the_token_never_reaches_a_command_line_or_the_git_config(self):        # INV-47
        self.rules()
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        # 前提:credential helper 真的會交出 GIT_TOKEN(本機裸庫的推送不需要憑證,不直接問就驗不到)。
        # 另放一個會給假密碼的「誘餌」全域 helper:腳本先清空 helper 清單,才不會被執行環境既有的 helper 搶先
        decoy = self.base / "decoy.gitconfig"
        decoy.write_text("[credential]\n\thelper = \"!f() { echo username=decoy; echo password=DECOY; }; f\"\n",
                         encoding="utf-8")
        env = self.isolated(GIT_TOKEN=TOKEN)
        env["GIT_CONFIG_GLOBAL"] = str(decoy)
        filled = subprocess.run(["git", "credential", "fill"], cwd=self.work, input="protocol=https\nhost=github.com\n\n",
                                env=env, capture_output=True, text=True).stdout
        self.assertIn(f"password={TOKEN}", filled)
        self.assertIn("username=x-access-token", filled)
        self.assertNotIn(TOKEN, "\n".join(self.gh_calls()))
        self.assertNotIn(TOKEN, (self.work / ".git" / "config").read_text(encoding="utf-8"))
        self.assertNotIn(TOKEN, out)
        remotes = subprocess.run(["git", "remote", "-v"], cwd=self.work, capture_output=True, text=True).stdout
        self.assertNotIn(TOKEN, remotes)


if __name__ == "__main__":
    unittest.main()
