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
PR_URL = "https://github.com/o/r/pull/9"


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

    def rules(self, *, run_seq=("123",), run_codes=(0,), conclusion="", conclusion_code=0, final="success", later=(),
              watch_codes=(0,), merge_codes=(0,), dispatch_code=0, create_code=0, approve_code=0,
              stale_prs="", stale_prs_code=0, stale_refs="", stale_refs_code=0, close_code=0, others=None):
        # others:同一個 sha 較新的驗證執行(被取消後改盯的那幾輪),{執行 id: {"conclusion"、"final"、"later"、"watch_codes"}};
        # 各鍵的意思與上面 123 的同名參數相同
        extra = []
        for run, spec in (others or {}).items():
            extra += [
                {"re": rf"^api repos/o/r/actions/runs/{run} --jq \.conclusion",
                 "seq": [spec.get("conclusion", ""), spec.get("final", "success"), *spec.get("later", ())]},
                {"re": rf"^api -X POST repos/o/r/actions/runs/{run}/approve", "out": ""},
                {"re": rf"^run watch {run}", "codes": list(spec.get("watch_codes", (0,)))},
            ]
        self.gh_rules(extra + [
            {"re": r"^pr create", "out": "" if create_code else PR_URL, "code": create_code},
            {"re": r"^run list", "seq": list(run_seq), "codes": list(run_codes)},
            # 依序回:找到執行後第一次查的結論、等待結束後的結論、(補核准後)再等一次之後的結論…
            {"re": r"^api repos/o/r/actions/runs/123 --jq \.conclusion", "seq": [conclusion, final, *later],
             "codes": [conclusion_code, 0]},
            {"re": r"^api -X POST repos/o/r/actions/runs/123/approve", "out": "", "code": approve_code},
            {"re": r"^run watch 123", "codes": list(watch_codes)},
            {"re": r"^pr merge", "codes": list(merge_codes)},
            {"re": r"^api -X DELETE repos/o/r/git/refs/heads/", "out": ""},
            {"re": r"^pr list", "out": stale_prs, "code": stale_prs_code},
            {"re": r"^api repos/o/r/git/matching-refs/heads/intel/collect-", "out": stale_refs, "code": stale_refs_code},
            {"re": r"^pr close", "out": "", "code": close_code},
            {"re": r"^workflow run deploy-pages\.yml --ref main", "code": dispatch_code},
        ])

    def run_script(self, **env):
        base = {"GH_REPO": REPO, "RUN_ID": "77", "RUN_ATTEMPT": "1", "GH_TOKEN": TOKEN, "GIT_TOKEN": TOKEN,
                "VALIDATION_POLLS": "3", "VALIDATION_POLL_SECONDS": "0", "RETRY_BACKOFF_SECONDS": "0",
                "VALIDATION_SETTLE_POLLS": "2"}
        base.update(env)
        full = self.isolated(**{k: v for k, v in base.items() if v is not None})
        for k in [k for k, v in base.items() if v is None]:
            full.pop(k, None)                                   # 本機環境若有同名變數也要拿掉
        r = subprocess.run(["bash", str(SCRIPT)], cwd=self.work, env=full, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def run_with_outputs(self, **env):
        """像在 Actions 裡一樣給 GITHUB_OUTPUT;回傳 (結束碼, 腳本寫出的鍵值)。同一個鍵寫多次時以最後一次為準(與 Actions 相同)。"""
        target = self.base / "github_output"
        target.write_text("", encoding="utf-8")
        code, out = self.run_script(GITHUB_OUTPUT=str(target), **env)
        lines = target.read_text(encoding="utf-8").splitlines()
        self.assertTrue(all("=" in line for line in lines), lines)
        return code, dict(line.split("=", 1) for line in lines), out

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


class ManualLedgerTest(CommitCase):
    """來源帳的人工檔只由分析師經 PR 改(SPEC §5.9):資料提交永不帶它,就算工作目錄裡的版本與 main 不同(M3 第 10 張)。"""
    MANUAL = "state/source-ledger-manual.json"

    def setUp(self):
        super().setUp()
        self.write(self.MANUAL, {"schemaVersion": 1, "sources": {"s": {"manual_reliability": "B", "manual_basis": "main 上的版本"}}})
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", "analyst edit")
        git(self.work, "push", "-q", "origin", "main")
        self.on_main = (self.work / self.MANUAL).read_text(encoding="utf-8")

    def show(self, rel):
        return subprocess.run(["git", "show", f"refs/heads/{BRANCH}:{rel}"], cwd=self.origin, capture_output=True, text=True).stdout

    def test_a_stale_manual_file_in_the_working_tree_is_not_committed(self):
        self.rules()
        self.new_data()
        self.write(self.MANUAL, {"schemaVersion": 1, "sources": {}})              # 舊產物蓋回來的樣子
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.show(self.MANUAL), self.on_main)
        self.assertEqual(json.loads(self.show("docs/data/latest.json")), {"generatedAt": "new"})   # 其餘資料照常提交

    def test_a_deleted_manual_file_is_not_committed_as_a_deletion(self):
        self.rules()
        self.new_data()
        (self.work / self.MANUAL).unlink()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.show(self.MANUAL), self.on_main)

    def test_a_manual_file_that_main_does_not_have_is_not_added(self):
        git(self.work, "rm", "-q", self.MANUAL)
        git(self.work, "commit", "-q", "-m", "drop")
        git(self.work, "push", "-q", "origin", "main")
        self.rules()
        self.new_data()
        self.write(self.MANUAL, {"schemaVersion": 1, "sources": {}})
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertNotIn(self.MANUAL, self.remote_branch_files())

    def test_a_change_to_the_manual_file_alone_is_no_change(self):
        self.rules()
        self.write(self.MANUAL, {"schemaVersion": 1, "sources": {}})
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertIn("沒有資料變更", out)
        self.assertEqual(self.calls("pr create"), [])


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


class RunIdTest(CommitCase):
    def test_output_that_is_not_a_run_id_is_not_taken_as_the_validation_run(self):
        # run list 回的不是執行 id(例如 gh 把提示印到標準輸出):不得拿它去盯,繼續查(第 26 張起 find_run 只收數字 id)
        self.rules(run_seq=("not-a-run-id", "123"))
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.calls("run list")), 2)
        self.assertEqual(self.calls("run watch"), ["gh run watch 123 --exit-status --interval 0"])
        self.assertEqual(len(self.calls("pr merge")), 1)


class LateApprovalTest(CommitCase):
    """機器開的資料 PR,驗證會停在 action_required,要核准才會跑。腳本只在找到執行後查一次結論:那一刻執行若還沒進入
    等待核准(結論是空的)就不會核准。等待後發現停在 action_required 而還沒核准過時,要補核准、再等一次。
    預防性的情境:線上沒有觀察到這個順序(第 36、37 次執行的事故是另一種,見 SettleAfterApprovalTest)。"""

    APPROVE = "gh api -X POST repos/o/r/actions/runs/123/approve"

    def test_a_run_that_reaches_action_required_only_after_the_first_look_is_approved_then_merged(self):
        self.rules(conclusion="", final="action_required", later=("success",), watch_codes=(1, 0))
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls("api -X POST"), [self.APPROVE])
        self.assertEqual(len(self.calls("run watch")), 2)                              # 核准後再等一次
        self.assertEqual(len(self.calls("pr merge")), 1)
        self.assertEqual(len(self.calls("workflow run")), 1)
        log = self.gh_calls()
        self.assertLess(log.index(self.APPROVE), max(n for n, c in enumerate(log) if c.startswith("gh run watch")))

    def test_a_run_still_waiting_after_a_late_approval_fails_after_the_limit(self):
        self.rules(conclusion="", final="action_required", later=("action_required",), watch_codes=(1, 1))
        self.new_data()
        code, outputs, out = self.run_with_outputs()
        self.assertEqual(code, 1, out)
        self.assertEqual(self.calls("api -X POST"), [self.APPROVE])                    # 一個執行只核准一次
        self.assertEqual(len(self.calls("run watch")), 4)                              # 補核准前 1 次;之後 1 + VALIDATION_SETTLE_POLLS 次
        self.assertEqual(self.calls("pr merge"), [])
        self.assertEqual(outputs, {"reason": "awaiting-approval", "pr": PR_URL, "branch": BRANCH})
        self.assertIn("::error title=驗證停在等待核准::", out)

    def test_a_late_approval_that_fails_is_reported_as_such(self):
        self.rules(conclusion="", final="action_required", watch_codes=(1,), approve_code=1)
        self.new_data()
        code, outputs, out = self.run_with_outputs()
        self.assertEqual(code, 1, out)
        self.assertEqual(outputs["reason"], "approve-failed")
        self.assertEqual(len(self.calls("run watch")), 1)
        self.assertEqual(self.calls("pr merge"), [])

    def test_a_validation_that_really_failed_is_not_approved(self):
        self.rules(conclusion="", final="failure", watch_codes=(1,))
        self.new_data()
        code, outputs, out = self.run_with_outputs()
        self.assertEqual(code, 1, out)
        self.assertEqual(self.calls("api -X POST"), [])
        self.assertEqual(outputs["reason"], "validation-failed")

    def test_after_a_late_approval_a_failed_validation_is_still_a_failure(self):
        self.rules(conclusion="", final="action_required", later=("failure",), watch_codes=(1, 1))
        self.new_data()
        code, outputs, out = self.run_with_outputs()
        self.assertEqual(code, 1, out)
        self.assertEqual(outputs["reason"], "validation-failed")
        self.assertIn("驗證結論是 failure,", out)

    def test_each_retry_gets_its_own_approval(self):
        """合併被拒後重新對齊、重新驗證:新的一次驗證同樣可能晚一步才等待核准。"""
        self.rules(conclusion="", final="action_required", later=("success", "", "action_required", "success"),
                   watch_codes=(1, 0, 1, 0), merge_codes=(1, 0))
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.calls("api -X POST")), 2)
        self.assertEqual(len(self.calls("pr merge")), 2)


class SettleAfterApprovalTest(CommitCase):
    """2026-11-24 19:23 與 11-25 08:23 兩輪的事故(collect.yml 第 36、37 次執行)。腳本有核准、核准也生效(驗證的第 2 次嘗試
    在核准後 1～2 秒開始、之後成功),但核准後立刻 `gh run watch` 時,執行在 API 上還是核准前「已結束、action_required」的樣子
    (第 36 次),或剛被重新排入、還沒有結論(第 37 次);watch 馬上返回,腳本就當成驗證失敗。
    核准後要等到執行真的結束(有結論、且不是核准前的 action_required)才下判斷;等待有上限(VALIDATION_SETTLE_POLLS,測試設 2)。"""

    APPROVE = "gh api -X POST repos/o/r/actions/runs/123/approve"

    def assert_merged_after_one_approval(self, watches):
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls("api -X POST"), [self.APPROVE])
        self.assertEqual(len(self.calls("run watch")), watches)
        self.assertEqual(len(self.calls("pr merge")), 1)
        self.assertEqual(len(self.calls("workflow run")), 1)

    def test_run_36_the_approved_run_still_reads_action_required_right_after_approval(self):
        self.rules(conclusion="action_required", final="action_required", later=("success",), watch_codes=(1, 0))
        self.new_data()
        self.assert_merged_after_one_approval(watches=2)

    def test_run_37_the_approved_run_has_no_conclusion_yet_when_the_watch_returns(self):
        for first_watch in (1, 0):                                                    # 當時 watch 的結束碼沒有留下紀錄,兩種都要撐得住
            with self.subTest(first_watch=first_watch):
                self.log.unlink(missing_ok=True)
                for state in self.base.glob("gh.log.seq*"):
                    state.unlink()
                git(self.work, "reset", "-q", "--hard", "origin/main")
                self.rules(conclusion="action_required", final="", later=("success",), watch_codes=(first_watch, 0))
                self.new_data()
                self.assert_merged_after_one_approval(watches=2)

    def test_a_run_that_takes_two_looks_to_settle_is_still_merged(self):
        self.rules(conclusion="action_required", final="action_required", later=("", "success"), watch_codes=(1, 1, 0))
        self.new_data()
        self.assert_merged_after_one_approval(watches=3)

    def test_a_run_without_approval_that_has_no_conclusion_yet_is_waited_for_too(self):
        self.rules(conclusion="", final="", later=("success",), watch_codes=(0, 0))
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls("api -X POST"), [])
        self.assertEqual(len(self.calls("run watch")), 2)
        self.assertEqual(len(self.calls("pr merge")), 1)

    def test_an_approved_run_that_never_leaves_action_required_fails_after_the_limit(self):
        self.rules(conclusion="action_required", final="action_required", watch_codes=(1,))
        self.new_data()
        code, outputs, out = self.run_with_outputs()
        self.assertEqual(code, 1, out)
        self.assertEqual(self.calls("api -X POST"), [self.APPROVE])                    # 一個執行只核准一次
        self.assertEqual(len(self.calls("run watch")), 3)                              # 第一次 + VALIDATION_SETTLE_POLLS 次
        self.assertEqual(self.calls("pr merge"), [])
        self.assertEqual(outputs, {"reason": "awaiting-approval", "pr": PR_URL, "branch": BRANCH})
        self.assertIn("::error title=驗證停在等待核准::", out)

    def test_a_run_that_never_gets_a_conclusion_fails_after_the_limit(self):
        self.rules(conclusion="action_required", final="", watch_codes=(1,))
        self.new_data()
        code, outputs, out = self.run_with_outputs()
        self.assertEqual(code, 1, out)
        self.assertEqual(len(self.calls("run watch")), 3)
        self.assertEqual(self.calls("pr merge"), [])
        self.assertEqual(outputs["reason"], "validation-unfinished")                   # 沒有失敗,只是沒等到;說法要分得開
        self.assertIn("::error title=驗證沒有在時限內結束::", out)
        self.assertNotIn("方法論驗證失敗", out)

    def test_a_watch_that_failed_on_a_run_that_succeeded_is_looked_at_again(self):
        """watch 自己出錯(暫時性的 API 錯誤)回非 0、結論卻是 success:再看一次,已結束的 success 會讓 watch 回 0。"""
        self.rules(conclusion="action_required", final="success", later=("success",), watch_codes=(1, 0))
        self.new_data()
        self.assert_merged_after_one_approval(watches=2)

    def test_a_watch_that_keeps_failing_on_a_successful_run_does_not_merge_and_says_so(self):
        self.rules(final="success", watch_codes=(1,))
        self.new_data()
        code, outputs, out = self.run_with_outputs()
        self.assertEqual(code, 1, out)
        self.assertEqual(len(self.calls("run watch")), 3)
        self.assertEqual(self.calls("pr merge"), [])                                   # 兩道都要過
        self.assertEqual(outputs["reason"], "validation-failed")
        self.assertIn("結論是 success,但 gh run watch 回報失敗", out)
        self.assertNotIn("success,不是 success", out)

    def test_a_limit_that_is_not_a_number_is_a_setup_error(self):
        for bad in ("abc", "-1", ""):
            with self.subTest(bad=bad):
                self.rules()
                code, outputs, out = self.run_with_outputs(VALIDATION_SETTLE_POLLS=bad)
                self.assertEqual((code, outputs), (2, {"reason": "config"}) if bad else (0, {}), out)

    def test_the_limit_is_configurable_and_zero_means_one_look_only(self):
        self.rules(conclusion="action_required", final="action_required", later=("success",), watch_codes=(1, 0))
        self.new_data()
        code, outputs, out = self.run_with_outputs(VALIDATION_SETTLE_POLLS="0")
        self.assertEqual(code, 1, out)
        self.assertEqual(len(self.calls("run watch")), 1)
        self.assertEqual(outputs["reason"], "awaiting-approval")

    def test_a_validation_that_really_failed_after_approval_is_not_waited_for(self):
        for final in ("failure", "timed_out", "neutral", "skipped"):            # cancelled 改盯較新的那輪(CancelledValidationTest)
            with self.subTest(final=final):
                self.log.unlink(missing_ok=True)
                for state in self.base.glob("gh.log.seq*"):
                    state.unlink()
                git(self.work, "reset", "-q", "--hard", "origin/main")
                self.rules(conclusion="action_required", final=final, later=("success",), watch_codes=(1, 0))
                self.new_data()
                code, outputs, out = self.run_with_outputs()
                self.assertEqual(code, 1, out)
                self.assertEqual(len(self.calls("run watch")), 1)
                self.assertEqual(self.calls("pr merge"), [])
                self.assertEqual(outputs["reason"], "validation-failed")
                self.assertIn(f"驗證結論是 {final},", out)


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


class CancelledValidationTest(CommitCase):
    """驗證被較新的事件取消(例如有人改了資料 PR 的說明內文,`edited` 觸發新一輪、取消正在跑的那輪;
    validate-methodology.yml 的 concurrency 是 cancel-in-progress):改盯同一個 sha 較新的那輪,最多 2 輪(第 26 張,擁有者裁示 C+B)。"""

    def test_a_cancelled_run_with_a_newer_run_that_passes_is_merged(self):
        self.rules(run_seq=("123", "456"), final="cancelled", others={"456": {}})
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.calls("run watch 123")), 1)
        self.assertEqual(len(self.calls("run watch 456")), 1)                           # 改盯較新的那輪
        self.assertEqual(len(self.calls("pr merge")), 1)
        self.assertEqual(len(self.calls("workflow run")), 1)
        self.assertNotIn("方法論驗證失敗", out)

    def test_a_newer_run_waiting_for_approval_is_approved_once_and_so_was_the_cancelled_one(self):
        self.rules(run_seq=("123", "456"), conclusion="action_required", final="cancelled",
                   others={"456": {"conclusion": "action_required", "final": "success"}})
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls("api -X POST"), ["gh api -X POST repos/o/r/actions/runs/123/approve",
                                                     "gh api -X POST repos/o/r/actions/runs/456/approve"])
        self.assertEqual(len(self.calls("pr merge")), 1)

    def test_a_newer_run_that_reaches_action_required_late_still_gets_its_own_approval(self):
        # 123 核准過;456 第一次看還沒有結論,等待後才停在 action_required:要補核准 456(核准紀錄不能沿用 123 的)
        self.rules(run_seq=("123", "456"), conclusion="action_required", final="cancelled",
                   others={"456": {"conclusion": "", "final": "action_required", "later": ("success",),
                                   "watch_codes": (1, 0)}})
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls("api -X POST"), ["gh api -X POST repos/o/r/actions/runs/123/approve",
                                                     "gh api -X POST repos/o/r/actions/runs/456/approve"])
        self.assertEqual(len(self.calls("pr merge")), 1)

    def test_a_cancelled_run_without_a_newer_run_stops_as_cancelled_with_the_pr_open(self):
        # 重查只回同一個 123、更舊的 100,或什麼都沒有:都不是較新的那輪,不得改盯
        # (123 的結論之後排成 success:若重盯同一輪就會誤合併)
        for again in ("123", "100", ""):
            with self.subTest(again=again):
                self.setUp()
                self.rules(run_seq=("123", again), final="cancelled", later=("success",),
                           others={"100": {"final": "success"}})
                self.new_data()
                code, outputs, out = self.run_with_outputs()
                self.assertEqual(code, 1, out)
                self.assertEqual((outputs["reason"], outputs["pr"]), ("validation-cancelled", PR_URL))
                self.assertEqual(self.calls("run watch"), ["gh run watch 123 --exit-status --interval 0"])
                self.assertEqual(self.calls("pr merge"), [])
                self.assertEqual(self.calls("workflow run"), [])
                self.assertIn("::error title=驗證被取消::run 123 被較新的事件取消", out)     # 「找不到較新那輪」這個出口
                self.assertNotIn("方法論驗證失敗", out)

    def test_two_newer_runs_are_followed_and_the_second_one_can_still_merge(self):
        self.rules(run_seq=("123", "456", "789"), final="cancelled",
                   others={"456": {"final": "cancelled"}, "789": {}})
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual([c.split()[3] for c in self.calls("run watch")], ["123", "456", "789"])
        self.assertEqual(len(self.calls("pr merge")), 1)

    def test_after_following_two_newer_runs_a_third_cancellation_stops_without_looking_again(self):
        # 跟滿 2 輪(擁有者裁示):789 也被取消就停,不再查第 3 輪較新的 999(多半是有人在反覆改 PR)
        self.rules(run_seq=("123", "456", "789", "999"), final="cancelled",
                   others={"456": {"final": "cancelled"}, "789": {"final": "cancelled"}, "999": {}})
        self.new_data()
        code, outputs, out = self.run_with_outputs()
        self.assertEqual(code, 1, out)
        self.assertEqual((outputs["reason"], outputs["pr"]), ("validation-cancelled", PR_URL))
        self.assertEqual([c.split()[3] for c in self.calls("run watch")], ["123", "456", "789"])
        self.assertEqual(len(self.calls("run list")), 3)                               # 第一次找 + 跟 2 輪
        self.assertEqual(self.calls("pr merge"), [])
        self.assertIn("::error title=驗證被取消::run 789", out)
        self.assertNotIn("方法論驗證失敗", out)

    def test_a_newer_run_that_really_fails_is_still_a_validation_failure(self):
        # 跟過一輪不會放寬:較新那輪不是 success 就照常失敗,也不再往下跟(只有 cancelled 會跟)
        for final in ("failure", "timed_out", "neutral", "skipped"):
            with self.subTest(final=final):
                self.setUp()
                self.rules(run_seq=("123", "456", "789"), final="cancelled",
                           others={"456": {"final": final}, "789": {}})
                self.new_data()
                code, outputs, out = self.run_with_outputs()
                self.assertEqual(code, 1, out)
                self.assertEqual(outputs["reason"], "validation-failed")
                self.assertIn(f"驗證結論是 {final},", out)
                self.assertEqual([c.split()[3] for c in self.calls("run watch")], ["123", "456"])
                self.assertEqual(len(self.calls("run list")), 2)
                self.assertEqual(self.calls("pr merge"), [])

    def test_a_newer_run_that_passes_while_its_watch_fails_is_not_merged(self):            # 兩道都要過,跟過一輪也一樣
        self.rules(run_seq=("123", "456"), final="cancelled",
                   others={"456": {"final": "success", "watch_codes": (1,)}})
        self.new_data()
        code, outputs, out = self.run_with_outputs()
        self.assertEqual(code, 1, out)
        self.assertEqual(outputs["reason"], "validation-failed")
        self.assertIn("gh run watch 回報失敗", out)
        self.assertEqual(self.calls("pr merge"), [])

    def test_a_failing_run_list_while_following_warns_and_stops_as_cancelled(self):
        # 第一次找成功;跟的時候每次查詢都失敗(VALIDATION_POLLS=3):警示每一次,最後當成跟不到
        self.rules(run_seq=("123", ""), run_codes=(0, 1), final="cancelled")
        self.new_data()
        code, outputs, out = self.run_with_outputs()
        self.assertEqual(code, 1, out)
        self.assertEqual((outputs["reason"], outputs["pr"]), ("validation-cancelled", PR_URL))
        self.assertEqual(out.count("::warning title=查詢驗證執行失敗::"), 3)
        self.assertEqual(len(self.calls("run list")), 4)
        self.assertEqual(self.calls("pr merge"), [])
        self.assertNotIn("方法論驗證失敗", out)

    def test_a_run_list_that_fails_once_while_following_is_asked_again(self):
        self.rules(run_seq=("123", "", "456"), run_codes=(0, 1, 0), final="cancelled", others={"456": {}})
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("::warning title=查詢驗證執行失敗::"), 1)
        self.assertEqual([c.split()[3] for c in self.calls("run watch")], ["123", "456"])
        self.assertEqual(len(self.calls("pr merge")), 1)

    def test_only_a_cancelled_first_run_is_followed(self):
        # 第一輪就是別的非 success 結論:照常失敗,不重查 run list(就算有通過的較新那輪也不跟)
        for final in ("failure", "timed_out", "neutral", "skipped"):
            with self.subTest(final=final):
                self.setUp()
                self.rules(run_seq=("123", "456"), final=final, others={"456": {}})
                self.new_data()
                code, outputs, out = self.run_with_outputs()
                self.assertEqual(code, 1, out)
                self.assertEqual(outputs["reason"], "validation-failed")
                self.assertEqual(len(self.calls("run list")), 1)
                self.assertEqual(self.calls("run watch"), ["gh run watch 123 --exit-status --interval 0"])
                self.assertEqual(self.calls("pr merge"), [])


class FailureDetectionTest(CommitCase):
    """不得把失敗當成成功:非 success 的驗證結論、提交失敗、查詢失敗都要看得見(§7.4 提交 job、INV-45)。"""

    def test_a_validation_that_is_not_success_does_not_merge(self):
        for final in ("neutral", "skipped"):                   # cancelled 改盯較新的那輪(CancelledValidationTest)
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


class ReasonOutputTest(CommitCase):
    """M3 第 01 張(AC-O04):每個失敗出口把原因代碼、保留資料的 PR 與分支寫到 job 輸出,告警單才說得出卡在哪、資料在哪。

    原因代碼的清單就是 collector.alert_state.COMMIT_REASONS 的鍵:腳本寫得出來的每一個都要有說明,反之亦然。
    """

    def outputs(self, expected_code, **env):
        code, outputs, out = self.run_with_outputs(**env)
        self.assertEqual(code, expected_code, out)
        return outputs

    def test_a_merged_round_writes_no_reason(self):
        self.rules()
        self.new_data()
        self.assertNotIn("reason", self.outputs(0))

    def test_a_round_with_no_changes_writes_nothing(self):
        self.rules()
        self.assertEqual(self.outputs(0), {})

    def test_a_missing_environment_variable_is_a_config_reason(self):
        self.rules()
        self.new_data()
        self.assertEqual(self.outputs(2, RUN_ID=None), {"reason": "config"})

    def test_a_failed_commit_is_a_config_reason_and_names_no_branch(self):
        hook = self.work / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        self.rules()
        self.new_data()
        self.assertEqual(self.outputs(2), {"reason": "config"})

    def test_failed_validation_names_the_pr_and_branch_holding_the_data(self):
        self.rules(watch_codes=(1,), final="failure")
        self.new_data()
        self.assertEqual(self.outputs(1), {"reason": "validation-failed", "pr": PR_URL, "branch": BRANCH})

    def test_a_validation_run_that_never_appears(self):
        self.rules(run_seq=("",))
        self.new_data()
        self.assertEqual(self.outputs(1), {"reason": "no-validation-run", "pr": PR_URL, "branch": BRANCH})

    def test_a_validation_run_that_cannot_be_approved(self):
        self.rules(conclusion="action_required", approve_code=1)
        self.new_data()
        self.assertEqual(self.outputs(1), {"reason": "approve-failed", "pr": PR_URL, "branch": BRANCH})

    def test_retries_used_up_on_rejected_merges(self):
        self.rules(merge_codes=(1, 1, 1))
        self.new_data()
        self.assertEqual(self.outputs(1), {"reason": "exhausted:merge-rejected", "pr": PR_URL, "branch": BRANCH})

    def test_retries_used_up_on_opening_the_pr_names_only_the_branch(self):
        self.rules(create_code=1)
        self.new_data()
        self.assertEqual(self.outputs(1), {"reason": "exhausted:pr-create", "branch": BRANCH})

    def test_retries_used_up_on_a_rebase_conflict(self):
        other = self.base / "other"
        git(self.base, "clone", "-q", str(self.origin), str(other))
        (other / "state" / "source-freshness.json").write_text('{"lastKept": {"manual": "fix"}}', encoding="utf-8")
        git(other, "commit", "-q", "-am", "manual fix")
        git(other, "push", "-q", "origin", "main")
        self.rules()
        self.new_data()
        self.assertEqual(self.outputs(1), {"reason": "exhausted:rebase", "branch": BRANCH})

    def test_retries_used_up_on_pushing_the_branch_claims_no_branch(self):
        """分支從頭到尾沒推上去時,不得宣稱資料保留在分支上。"""
        hook = self.origin / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        self.rules()
        self.new_data()
        self.assertEqual(self.outputs(1), {"reason": "exhausted:push"})

    def test_a_branch_that_only_got_pushed_on_a_later_try_is_still_named(self):
        """一開始的保存推送失敗、迴圈裡的推送成功:資料確實在分支上,要說得出來。"""
        hook = self.origin / "hooks" / "pre-receive"
        marker = self.base / "first-push-seen"
        hook.write_text(f'#!/bin/sh\nif [ -e "{marker}" ]; then exit 0; fi\ntouch "{marker}"\nexit 1\n', encoding="utf-8")
        hook.chmod(0o755)
        self.rules(watch_codes=(1,), final="failure")
        self.new_data()
        code, outputs, out = self.run_with_outputs()
        self.assertIn("保存分支失敗", out)
        self.assertEqual((code, outputs), (1, {"reason": "validation-failed", "pr": PR_URL, "branch": BRANCH}))

    def test_every_reason_the_script_can_write_is_explained_and_nothing_else_is(self):
        from collector import alert_state
        written = set(re.findall(r'^\s*(?:\|\| )?(?:\{ )?fail \d "?(exhausted:\$last|[a-z-]+)"?', SCRIPT.read_text(encoding="utf-8"), re.M))
        lasts = set(re.findall(r'^\s*last=([a-z-]+)', SCRIPT.read_text(encoding="utf-8"), re.M))
        self.assertIn("exhausted:$last", written)
        codes = (written - {"exhausted:$last"}) | {f"exhausted:{name}" for name in lasts}
        self.assertEqual(codes, set(alert_state.COMMIT_REASONS))

    def test_without_github_output_the_script_behaves_as_before(self):
        self.rules(watch_codes=(1,), final="failure")
        self.new_data()
        code, out = self.run_script(GITHUB_OUTPUT=None)
        self.assertEqual(code, 1, out)


class StaleCleanupTest(CommitCase):
    """M3 第 01 張(M2 報告 L2-13):成功合併後,先前失敗留下的資料 PR 與分支不再需要(本輪已含完整的樹),一併清掉。"""

    def test_after_a_merge_older_data_prs_are_closed_and_their_branches_deleted(self):
        self.rules(stale_prs="4 intel/collect-70-1\n6 intel/collect-71-2",
                   stale_refs=f"refs/heads/intel/collect-70-1\nrefs/heads/{BRANCH}\nrefs/heads/intel/collect-71-2")
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        closes = self.calls("pr close")
        self.assertEqual([c.split()[3] for c in closes], ["4", "6"])
        self.assertTrue(all("--comment" in c for c in closes))
        self.assertEqual(self.calls("api -X DELETE")[1:], ["gh api -X DELETE repos/o/r/git/refs/heads/intel/collect-70-1",
                                                          "gh api -X DELETE repos/o/r/git/refs/heads/intel/collect-71-2"])

    def test_only_open_prs_are_listed(self):
        self.rules()
        self.new_data()
        self.run_script()
        [listing] = self.calls("pr list")
        self.assertIn("--state open", listing)

    def test_a_pr_from_any_other_branch_is_left_alone(self):
        """人開的 PR 就算分支名稱以 intel/collect- 開頭也不關:只認 intel/collect-<數字>-<數字>。"""
        self.rules(stale_prs="3 feature/x\n4 intel/collect-70-1\n5 intel/collect-fix-parser\n7 intel/collect-70-1-extra\n8 x/intel/collect-70-1")
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual([c.split()[3] for c in self.calls("pr close")], ["4"])

    def test_a_ref_outside_the_data_branches_is_never_deleted(self):
        self.rules(stale_refs="refs/heads/main\nrefs/heads/intel/collect-70-1\nrefs/heads/intel/collect-70-1/../../main\n"
                              "intel/collect-70-2\nrefs/tags/intel/collect-70-3")
        self.new_data()
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls("api -X DELETE")[1:], ["gh api -X DELETE repos/o/r/git/refs/heads/intel/collect-70-1"])

    def test_cleanup_happens_after_the_merge_and_the_deploy_trigger(self):
        self.rules(stale_prs="4 intel/collect-70-1")
        self.new_data()
        self.run_script()
        log = self.gh_calls()

        def first(prefix):
            return next(n for n, c in enumerate(log) if c.startswith("gh " + prefix))

        self.assertLess(first("pr merge"), first("workflow run"))
        self.assertLess(first("workflow run"), first("pr list"))

    def test_cleanup_failures_are_only_warnings(self):
        for broken in ({"stale_prs_code": 1}, {"stale_refs_code": 1}, {"stale_prs": "4 intel/collect-70-1", "close_code": 1}):
            with self.subTest(broken=broken):
                self.setUp()
                self.rules(**broken)
                self.new_data()
                code, out = self.run_script()
                self.assertEqual(code, 0, out)
                self.assertIn("::warning title=清理", out)
                self.assertIn("已合併", out)

    def test_nothing_is_cleaned_when_the_round_did_not_merge(self):
        self.rules(watch_codes=(1,), final="failure", stale_prs="4", stale_refs="refs/heads/intel/collect-70-1")
        self.new_data()
        self.run_script()
        self.assertEqual(self.calls("pr list") + self.calls("pr close") + self.calls("api -X DELETE"), [])

