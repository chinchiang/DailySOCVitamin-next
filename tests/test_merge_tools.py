"""合併輔助腳本(tools/verify_merge.sh、tools/merge.sh)的檢查。

用假的 `gh` 實際執行腳本:它依參數比對固定資料回應,並把收到的指令記下來;git 操作則在暫存目錄裡的
真實裸庫上進行(含 `refs/pull/N/head`)。不碰 GitHub(INV-53:測試只用固定資料)。
"""
import json
import os
import re
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERIFY = ROOT / "tools" / "verify_merge.sh"
MERGE = ROOT / "tools" / "merge.sh"
REPO = "o/r"
# 中文介面的 UTF-8 locale 下,bash 的 [A-Za-z] 也會比對到 ö、é;壞參數測試固定在這種 locale 下跑
UTF8_LOCALE = "en_US.UTF-8"

# 假 gh:依序比對 GH_FIXTURE 的 [正規表示式, 輸出, 結束碼];第一個命中者生效。指令一律記進 LOG。
# 有 "seq" 的規則每次命中回傳下一個輸出(用來模擬輪詢);有 "codes" 的規則每次命中回傳下一個結束碼。
FAKE_GH = r'''#!/usr/bin/env python3
import json, os, re, sys
args = " ".join(sys.argv[1:])
with open(os.environ["LOG"], "a", encoding="utf-8") as f:
    f.write("gh " + args + "\n")
rules = json.load(open(os.environ["GH_FIXTURE"], encoding="utf-8"))
for i, rule in enumerate(rules):
    if re.search(rule["re"], args):
        out, code = rule.get("out", ""), rule.get("code", 0)
        if "seq" in rule or "codes" in rule:
            state = os.environ["LOG"] + f".seq{i}"
            n = int(open(state).read()) if os.path.exists(state) else 0
            open(state, "w").write(str(n + 1))
            if "seq" in rule:
                out = rule["seq"][min(n, len(rule["seq"]) - 1)]
            if "codes" in rule:
                code = rule["codes"][min(n, len(rule["codes"]) - 1)]
        sys.stdout.write(out + ("\n" if out else ""))
        if rule.get("err"):
            sys.stderr.write(rule["err"] + "\n")
        sys.exit(code)
sys.stderr.write("假 gh 沒有對應的固定資料:" + args + "\n")
sys.exit(9)
'''

DEPLOY_WORKFLOW = """name: deploy
on:
  push:
    branches: [main]
    paths:
      - "docs/**"
      - "publisher/**"
      - ".github/workflows/deploy-pages.yml"
  workflow_dispatch:
jobs: {}
"""


def git(cwd, *args):
    # 明確帶提交者身分:持續整合（CI）的執行環境沒有全域 git 設定
    ident = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    return subprocess.run(["git", *ident, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class ScriptCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.bin = self.base / "bin"
        self.bin.mkdir()
        gh = self.bin / "gh"
        gh.write_text(FAKE_GH, encoding="utf-8")
        gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
        self.log = self.base / "gh.log"
        self.fixture = self.base / "gh.json"

    def env(self, **extra):
        env = {**os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}", "LOG": str(self.log),
               "GH_FIXTURE": str(self.fixture), "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
        env.update(extra)
        return env

    def gh_rules(self, rules):
        self.fixture.write_text(json.dumps(rules, ensure_ascii=False), encoding="utf-8")

    def gh_calls(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []


class DeployRepoMixin:
    """裸庫與假 gh 的設置:main 上有部署工作流程、PR #5 以 squash 合併。`CURRENT_REPO` 是 `gh repo view` 的假回應。"""

    CURRENT_REPO = REPO

    PR = 5

    def make_repo(self, changed, work=None):
        """origin 裸庫:main 上有部署工作流程;PR 頭端改了 `changed`;main 再以 squash 合併該 PR。回傳(工作目錄, 合併提交)。"""
        origin = self.base / "origin.git"
        work = work or self.base / "work"
        work.parent.mkdir(parents=True, exist_ok=True)
        git(self.base, "init", "-q", "--bare", "-b", "main", str(origin))
        git(self.base, "clone", "-q", str(origin), str(work))
        env_dir = work / ".github" / "workflows"
        env_dir.mkdir(parents=True)
        if DEPLOY_WORKFLOW is not None:
            (env_dir / "deploy-pages.yml").write_text(DEPLOY_WORKFLOW, encoding="utf-8")
        (work / "README.md").write_text("x\n", encoding="utf-8")
        git(work, "add", "-A")
        git(work, "commit", "-q", "-m", "base")
        git(work, "push", "-q", "origin", "main")
        git(work, "switch", "-q", "-c", "feature")
        for rel in changed:
            p = work / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("changed\n", encoding="utf-8")
        git(work, "add", "-A")
        git(work, "commit", "-q", "-m", "feature")
        git(work, "push", "-q", "origin", f"HEAD:refs/pull/{self.PR}/head")
        git(work, "switch", "-q", "main")
        git(work, "merge", "-q", "--squash", "feature")
        git(work, "commit", "-q", "-m", "squash")
        git(work, "push", "-q", "origin", "main")
        return work, git(work, "rev-parse", "HEAD")

    def run_verify(self, changed, deploy_runs, merged=True, args=(), work=None, cwd=None, script=VERIFY):
        work, sha = self.make_repo(changed, work)
        self.gh_rules([
            {"re": r"^repo view", "out": self.CURRENT_REPO},
            {"re": rf"pulls/{self.PR} --jq \.merged$", "out": "true" if merged else "false"},
            {"re": rf"pulls/{self.PR} --jq \.merge_commit_sha", "out": sha if merged else ""},
            {"re": rf"pulls/{self.PR} --jq \{{", "out": json.dumps({"merged": merged})},
            {"re": rf"pulls/{self.PR}/files", "out": "\n".join(changed)},
            {"re": rf"deploy-pages\.yml/runs\?head_sha={sha}", "out": str(deploy_runs)},
            {"re": r"actions/runs\?per_page", "out": "最近的執行"},
        ])
        r = subprocess.run(["bash", str(script), str(self.PR), *args], cwd=cwd or work, env=self.env(), capture_output=True,
                           text=True)
        return r.returncode, r.stdout + r.stderr


class VerifyMergeDeployTest(DeployRepoMixin, ScriptCase):
    """部署檢查:看合併提交實際觸發了幾筆部署,跟「PR 是否動到部署工作流程的觸發路徑」比對(不靠寫死的基準)。"""

    def test_not_merged_exits_1(self):
        code, out = self.run_verify(["README.md"], 0, merged=False)
        self.assertEqual(code, 1, out)

    def test_no_deploy_path_and_no_deploy_passes(self):
        code, out = self.run_verify(["collector/x.py", "tests/test_x.py"], 0)
        self.assertEqual(code, 0, out)
        self.assertIn("部署符合預期", out)
        self.assertNotIn("基準", out)

    def test_deploy_path_and_a_deploy_passes(self):
        for changed in (["docs/data/latest.json"], ["publisher/tree.py"], [".github/workflows/deploy-pages.yml"]):
            with self.subTest(changed=changed):
                self.setUp()
                code, out = self.run_verify(changed, 1)
                self.assertEqual(code, 0, out)
                self.assertIn("部署符合預期", out)

    def test_missing_or_unexpected_deploy_fails(self):
        for changed, runs in ((["docs/index.html"], 0), (["collector/x.py"], 1)):
            with self.subTest(changed=changed, runs=runs):
                self.setUp()
                code, out = self.run_verify(changed, runs)
                self.assertEqual(code, 1, out)
                self.assertIn("!! 部署不符預期", out)

    def test_trigger_paths_come_from_the_repos_own_workflow(self):
        """舊庫的觸發路徑不同(如 collector/watchlist.json):腳本必須讀 origin/main 的工作流程,不得寫死。"""
        global DEPLOY_WORKFLOW
        saved = DEPLOY_WORKFLOW
        DEPLOY_WORKFLOW = saved.replace('      - "publisher/**"\n', '      - "collector/watchlist.json"\n')
        try:
            code, out = self.run_verify(["collector/watchlist.json"], 1)
        finally:
            DEPLOY_WORKFLOW = saved
        self.assertEqual(code, 0, out)


    def with_workflow(self, text):
        global DEPLOY_WORKFLOW
        saved, DEPLOY_WORKFLOW = DEPLOY_WORKFLOW, text
        self.addCleanup(lambda: globals().__setitem__("DEPLOY_WORKFLOW", saved))

    def test_a_workflow_without_paths_expects_every_merge_to_deploy(self):
        self.with_workflow("name: deploy\non:\n  push:\n    branches: [main]\njobs: {}\n")
        code, out = self.run_verify(["collector/x.py"], 0)
        self.assertEqual(code, 1, out)
        self.assertIn("任何合併都應觸發部署", out)

    def test_a_repo_without_a_deploy_workflow_skips_the_check(self):
        self.with_workflow(None)
        code, out = self.run_verify(["docs/index.html"], 0)
        self.assertEqual(code, 0, out)
        self.assertIn("略過部署核對", out)


class VerifyMergeRepoArgTest(DeployRepoMixin, ScriptCase):
    """tools/verify_merge.sh <PR> [owner/repo]:指定 repo 時,到「與本庫同一層、名稱等於 repo 名」的本機目錄核對(同 merge.sh)。"""

    CURRENT_REPO = "o/next"                               # 指定 o/r 時不得用到目前所在的庫

    def setUp(self):
        super().setUp()
        ws = self.base / "ws"
        self.here = ws / "next"                         # 放 verify_merge.sh 的庫(模擬新庫)
        self.sibling = ws / "r"                          # 同一層的另一個庫(模擬舊庫,庫名 o/r)
        (self.here / "tools").mkdir(parents=True)
        git(self.here, "init", "-q")
        self.script = self.here / "tools" / "verify_merge.sh"
        self.script.write_text(VERIFY.read_text(encoding="utf-8"), encoding="utf-8")

    def run_in_sibling(self, cwd):
        """從 `cwd` 執行本庫的 verify_merge.sh 5 o/r;目標庫建在同一層的 r/。"""
        return self.run_verify(["collector/x.py"], 0, args=("o/r",), work=self.sibling, cwd=cwd, script=self.script)

    def test_a_named_repo_is_verified_in_its_sibling_directory(self):
        code, out = self.run_in_sibling(self.here)
        self.assertEqual(code, 0, out)
        self.assertIn("兩棵樹相同", out)
        self.assertIn("=== 儲存庫 o/r  PR #5", out)
        calls = self.gh_calls()
        self.assertFalse(any(c.startswith("gh repo view") for c in calls), calls)
        self.assertTrue(any("repos/o/r/pulls/5" in c for c in calls), calls)
        self.assertFalse(any("repos/o/next/" in c for c in calls), calls)

    def test_a_repo_name_with_dots_underscores_and_dashes_is_accepted(self):
        code, out = self.run_verify(["collector/x.py"], 0, args=("my-org/a.b_c-d",), work=self.sibling.parent / "a.b_c-d",
                                    cwd=self.here, script=self.script)
        self.assertEqual(code, 0, out)
        self.assertIn("=== 儲存庫 my-org/a.b_c-d  PR #5", out)

    def test_the_sibling_is_found_from_the_scripts_location_not_the_current_directory(self):
        code, out = self.run_in_sibling(self.base)
        self.assertEqual(code, 0, out)
        self.assertIn("兩棵樹相同", out)

    def test_a_bad_repo_or_a_missing_directory_is_a_usage_error_before_any_gh_call(self):
        self.gh_rules([])
        (self.sibling / "x").mkdir(parents=True)              # 前提:r/、r/x、é/ 存在,才測得到「格式不對」本身會擋
        (self.sibling.parent / "é").mkdir()
        # 格式不對(含剛好等於同層目錄名的 r、會讓目錄跑出同一層的 o/ 與 o/..);同一層沒有 nope/
        for repo in ("not-a-repo", "r", "o/", "/r", "o/r/x", "o/..", "o/.", "-o/r", "ö/r", "o/é", "o/nope"):
            with self.subTest(repo=repo):
                r = subprocess.run(["bash", str(self.script), "5", repo], cwd=self.here, env=self.env(LC_ALL=UTF8_LOCALE),
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertIn(repo, r.stderr)
        self.assertEqual(self.gh_calls(), [])


FAKE_VERIFY = """#!/usr/bin/env bash
echo "$PWD $*" >> "$VERIFY_LOG"
exit "${VERIFY_CODE:-0}"
"""


class MergeScriptTest(ScriptCase):
    """tools/merge.sh <PR> [owner/repo]:合併 → 輪詢到 merged=true → 到該庫的本機目錄跑核對。不刪任何分支。"""

    def setUp(self):
        super().setUp()
        ws = self.base / "ws"
        self.here = ws / "next"                         # 放 merge.sh 的庫(模擬新庫)
        self.sibling = ws / "r"                          # 同一層的另一個庫(模擬舊庫,庫名 o/r)
        (self.here / "tools").mkdir(parents=True)
        self.sibling.mkdir()
        git(self.here, "init", "-q")
        self.script = self.here / "tools" / "merge.sh"
        self.script.write_text(MERGE.read_text(encoding="utf-8"), encoding="utf-8")
        verify = self.here / "tools" / "verify_merge.sh"
        verify.write_text(FAKE_VERIFY, encoding="utf-8")
        self.verify_log = self.base / "verify.log"

    PASS = '[{"name":"test","bucket":"pass","link":"https://x/1"}]'

    HEAD = "0123abcd"

    def run_merge(self, *args, merged_seq=("true",), merge_code=0, verify_code=0, state="OPEN",
                  view_code=0, watch_code=0, checks=None, **env_extra):
        """`checks`:`pr checks --json` 的規則(`out`/`seq`/`code`/`codes`/`err`);預設必要檢查全綠。"""
        self.gh_rules([
            {"re": r"^pr merge", "code": merge_code},
            {"re": r"^repo view", "out": "o/next"},
            {"re": r"pulls/7 --jq \.merged", "seq": list(merged_seq)},
            {"re": r"^pr view 7 .*--json state,headRefOid", "out": f"{state} {self.HEAD}" if state else "",
             "code": view_code, "err": "HTTP 401: Bad credentials" if view_code else ""},
            {"re": r"^pr checks 7 .*--watch", "code": watch_code},
            {"re": r"^pr checks 7 .*--json", **(checks or {"out": self.PASS})},
        ])
        env = self.env(**{"VERIFY_LOG": str(self.verify_log), "VERIFY_CODE": str(verify_code),
                          "MERGE_POLL_SECONDS": "0", "MERGE_POLL_TRIES": "3", "MERGE_CHECKS_INTERVAL": "0",
                          "MERGE_NO_CHECKS_GRACE": "0", **env_extra})
        r = subprocess.run(["bash", str(self.script), "7", *args], cwd=self.here, env=env, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def verify_calls(self):
        return self.verify_log.read_text(encoding="utf-8").splitlines() if self.verify_log.exists() else []

    def test_merges_waits_and_verifies_in_the_named_repos_directory(self):
        code, out = self.run_merge("o/r", merged_seq=("false", "false", "true"))
        self.assertEqual(code, 0, out)
        self.assertIn("gh pr merge 7 -R o/r --squash --match-head-commit 0123abcd", self.gh_calls())
        self.assertEqual(self.verify_calls(), [f"{self.sibling} 7"])

    def kinds(self):
        """假 gh 的呼叫,只留合併流程相關的種類,依序。"""
        out = []
        for call in self.gh_calls():
            for kind, pattern in (("view", r"^gh pr view 7 "), ("watch", r"^gh pr checks 7 .*--watch"),
                                  ("json", r"^gh pr checks 7 .*--json"), ("merge", r"^gh pr merge 7 ")):
                if re.search(pattern, call):
                    out.append(kind)
        return out

    def test_green_required_checks_are_awaited_then_merged_and_verified(self):           # M4 第 18 張
        code, out = self.run_merge("o/r")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.kinds(), ["view", "watch", "json", "merge"])
        self.assertIn('gh pr view 7 -R o/r --json state,headRefOid --jq .state + " " + .headRefOid', self.gh_calls())
        self.assertIn("gh pr checks 7 -R o/r --required --json name,bucket,link", self.gh_calls())
        self.assertEqual(self.verify_calls(), [f"{self.sibling} 7"])

    def test_skipped_required_checks_count_as_satisfied(self):
        code, out = self.run_merge("o/r", checks={"out": '[{"name":"test","bucket":"pass","link":"https://x/1"},'
                                                         '{"name":"lint","bucket":"skipping","link":"https://x/2"}]'})
        self.assertEqual(code, 0, out)
        self.assertEqual(self.kinds(), ["view", "watch", "json", "merge"])
        self.assertEqual(self.verify_calls(), [f"{self.sibling} 7"])

    def test_a_failed_required_check_stops_with_3_before_merging(self):
        code, out = self.run_merge("o/r", checks={"out": '[{"name":"test","bucket":"fail","link":"https://x/run/9"},'
                                                         '{"name":"lint","bucket":"pass","link":"https://x/2"}]'})
        self.assertEqual(code, 3, out)
        self.assertNotIn("merge", self.kinds())
        self.assertEqual(self.verify_calls(), [])
        self.assertIn("  test(fail):https://x/run/9\n", out)
        self.assertNotIn("https://x/2", out, "只列失敗的檢查")

    def test_a_cancelled_required_check_stops_with_3_before_merging(self):
        code, out = self.run_merge("o/r", checks={"out": '[{"name":"test","bucket":"cancel","link":"https://x/run/8"}]'})
        self.assertEqual(code, 3, out)
        self.assertNotIn("merge", self.kinds())
        self.assertIn("  test(cancel):https://x/run/8\n", out)

    def test_still_pending_after_the_wait_stops_with_4_before_merging(self):
        code, out = self.run_merge("o/r", watch_code=124,
                                   checks={"out": '[{"name":"test","bucket":"pending","link":"https://x/run/7"}]'})
        self.assertEqual(code, 4, out)
        self.assertNotIn("merge", self.kinds())
        self.assertEqual(self.verify_calls(), [])
        self.assertIn("  test(pending):https://x/run/7\n", out)

    def test_unreadable_check_results_stop_with_3_before_merging(self):                  # 第 13 條
        code, out = self.run_merge("o/r", checks={"out": '[{"name": "test", "bucket"'})
        self.assertEqual(code, 3, out)
        self.assertNotIn("merge", self.kinds())
        self.assertIn('!! 讀不懂必要檢查的結果,不合併:[{"name": "test", "bucket"\n', out)

    NO_REQUIRED = "no required checks reported on the 'feature' branch"

    def json_calls(self):
        return [k for k in self.kinds() if k == "json"]

    def test_no_required_checks_after_the_grace_period_stops_with_5_before_merging(self):
        code, out = self.run_merge("o/r", checks={"out": "", "code": 1, "err": self.NO_REQUIRED})
        self.assertEqual(self.json_calls(), ["json"], "前提:確實查過必要檢查")
        self.assertEqual(code, 5, out)
        self.assertNotIn("merge", self.kinds())
        self.assertEqual(self.verify_calls(), [])
        self.assertIn("!! 這個 PR 沒有必要檢查,不合併:兩個庫都要求必要檢查,沒有就表示這個庫的規則集可能被改了。\n", out)
        self.assertIn(f"   gh 的回報:{self.NO_REQUIRED}\n", out)

    def test_required_checks_that_appear_within_the_grace_period_are_awaited_then_merged(self):
        code, out = self.run_merge("o/r", checks={"seq": ["", self.PASS], "codes": [1, 0]}, MERGE_NO_CHECKS_GRACE="30")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.json_calls(), ["json", "json"])
        self.assertEqual(self.kinds()[-1], "merge")
        self.assertEqual(self.verify_calls(), [f"{self.sibling} 7"])

    def test_a_pr_that_is_not_open_stops_with_2_before_checking(self):
        for state in ("MERGED", "CLOSED"):
            with self.subTest(state=state):
                self.log.unlink(missing_ok=True)
                code, out = self.run_merge("o/r", state=state)
                self.assertEqual(code, 2, out)
                self.assertEqual(self.kinds(), ["view"])
                self.assertIn(f"!! PR #7 不是開著的(state={state}),不合併\n", out)
                self.assertEqual(self.verify_calls(), [])

    def test_the_watch_exit_code_is_only_a_hint(self):
        code, out = self.run_merge("o/r", watch_code=1)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.kinds(), ["view", "watch", "json", "merge"])

    def fake_timeout(self):
        """PATH 上放一個假的 `timeout`:記下收到的參數,再照常執行後面的指令。回傳記錄檔。"""
        log = self.base / "timeout.log"
        fake = self.bin / "timeout"
        fake.write_text(f'#!/usr/bin/env bash\necho "$*" >> "{log}"\nshift\nexec "$@"\n', encoding="utf-8")
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        return log

    def test_the_wait_is_bounded_by_timeout_with_the_configured_seconds(self):
        log = self.fake_timeout()
        code, out = self.run_merge("o/r", MERGE_CHECKS_TIMEOUT="7", MERGE_CHECKS_INTERVAL="2")
        self.assertEqual(code, 0, out)
        self.assertEqual(log.read_text(encoding="utf-8").splitlines(),
                         ["7 gh pr checks 7 -R o/r --required --watch --fail-fast --interval 2"])

    def test_the_default_wait_is_900_seconds(self):
        log = self.fake_timeout()
        code, out = self.run_merge("o/r")
        self.assertEqual(code, 0, out)
        self.assertEqual([line.split()[0] for line in log.read_text(encoding="utf-8").splitlines()], ["900"])

    def test_a_failure_outranks_checks_still_running(self):
        code, out = self.run_merge("o/r", checks={"out": '[{"name":"build","bucket":"pending","link":"https://x/p"},'
                                                         '{"name":"test","bucket":"fail","link":"https://x/f"}]'})
        self.assertEqual(code, 3, out)
        self.assertIn("https://x/f", out)
        self.assertNotIn("https://x/p", out)

    def test_every_pr_call_names_the_repo(self):
        self.run_merge("o/r")
        pr_calls = [c for c in self.gh_calls() if c.startswith("gh pr ")]
        self.assertEqual(len(pr_calls), 4)
        self.assertTrue(all(" -R o/r " in f"{c} " for c in pr_calls), pr_calls)

    def test_an_unknown_bucket_stops_with_3_before_merging(self):                         # 審查:判斷不得放行
        code, out = self.run_merge("o/r", checks={"out": '[{"name":"test","bucket":"pass","link":"https://x/1"},'
                                                         '{"name":"new","bucket":"weird","link":"https://x/w"}]'})
        self.assertEqual(code, 3, out)
        self.assertNotIn("merge", self.kinds())
        self.assertIn("  new(weird):https://x/w\n", out)

    def test_an_empty_list_of_required_checks_counts_as_none(self):
        code, out = self.run_merge("o/r", checks={"out": "[]"})
        self.assertEqual(code, 5, out)
        self.assertNotIn("merge", self.kinds())

    def test_other_gh_errors_while_querying_checks_stop_with_3_not_blaming_the_ruleset(self):
        code, out = self.run_merge("o/r", checks={"out": "", "code": 1, "err": "HTTP 502: Bad Gateway"})
        self.assertEqual(code, 3, out)
        self.assertNotIn("merge", self.kinds())
        self.assertNotIn("規則集", out)
        self.assertIn("!! 查不到必要檢查的結果,不合併:HTTP 502: Bad Gateway\n", out)

    def test_a_failing_pr_view_is_reported_as_such(self):
        code, out = self.run_merge("o/r", state="", view_code=1)
        self.assertEqual(code, 2, out)
        self.assertEqual(self.kinds(), ["view"])
        self.assertIn("!! 查不到 PR #7 的狀態,不合併\n", out)
        self.assertNotIn("不是開著的", out)

    def test_the_merge_is_pinned_to_the_commit_whose_checks_were_read(self):
        self.run_merge("o/r")
        self.assertIn("gh pr merge 7 -R o/r --squash --match-head-commit 0123abcd", self.gh_calls())

    def test_bad_wait_settings_are_usage_errors_before_any_gh_call(self):
        for name, value in (("MERGE_CHECKS_TIMEOUT", "0"), ("MERGE_CHECKS_TIMEOUT", "abc"),
                            ("MERGE_CHECKS_INTERVAL", "-1"), ("MERGE_NO_CHECKS_GRACE", "1.5")):
            with self.subTest(name=name, value=value):
                self.log.unlink(missing_ok=True)
                code, out = self.run_merge("o/r", **{name: value})
                self.assertEqual(code, 2, out)
                self.assertEqual(self.gh_calls(), [])
                self.assertIn(f"{name} 須為", out)

    def test_the_wait_announces_its_cap(self):
        code, out = self.run_merge("o/r", MERGE_CHECKS_TIMEOUT="7")
        self.assertIn("=== 等 o/r PR #7 的必要檢查(最多 7 秒)\n", out)

    def test_a_repo_name_with_dots_underscores_and_dashes_is_accepted(self):
        (self.sibling.parent / "a.b_c-d").mkdir()
        code, out = self.run_merge("my-org/a.b_c-d")
        self.assertEqual(code, 0, out)
        self.assertIn("gh pr merge 7 -R my-org/a.b_c-d --squash --match-head-commit 0123abcd", self.gh_calls())

    def test_without_a_repo_it_uses_the_current_one(self):
        code, out = self.run_merge()
        self.assertEqual(code, 0, out)
        self.assertIn("gh pr merge 7 -R o/next --squash --match-head-commit 0123abcd", self.gh_calls())
        self.assertEqual(self.verify_calls(), [f"{self.here} 7"])

    def test_a_failed_merge_stops_before_verifying(self):
        code, out = self.run_merge("o/r", merge_code=1)
        self.assertNotEqual(code, 0, out)
        self.assertEqual(self.verify_calls(), [])

    def test_a_failed_merge_passes_gh_exit_code_through_and_says_so(self):
        code, out = self.run_merge("o/r", merge_code=7)
        self.assertEqual(code, 7, out)
        self.assertIn("!! 合併指令失敗(結束碼 7),不核對\n", out)

    def test_not_merged_in_time_exits_1_without_verifying(self):
        code, out = self.run_merge("o/r", merged_seq=("false",))
        self.assertEqual(code, 1, out)
        self.assertIn("尚未合併", out)
        self.assertEqual(self.verify_calls(), [])

    def test_the_verify_exit_code_is_passed_through(self):
        code, out = self.run_merge("o/r", verify_code=1)
        self.assertEqual(code, 1, out)

    def test_bad_arguments_are_usage_errors(self):
        (self.sibling / "x").mkdir()                      # 前提:r/x、é/ 存在,o/r/x、o/é 才測得到格式檢查本身會擋
        (self.sibling.parent / "é").mkdir()
        for args in ([], ["x"], ["7", "not-a-repo"], ["7", "o/"], ["7", "/r"], ["7", "o/r/x"], ["7", "o/.."], ["7", "o/."],
                     ["7", "-o/r"], ["7", "ö/r"], ["7", "o/é"]):
            with self.subTest(args=args):
                r = subprocess.run(["bash", str(self.script), *args], cwd=self.here, env=self.env(LC_ALL=UTF8_LOCALE),
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                if len(args) == 2:
                    self.assertIn(args[1], r.stderr)
        self.assertEqual(self.gh_calls(), [])

    def test_a_repo_without_a_local_directory_is_refused_before_merging(self):
        code, out = self.run_merge("o/nope")
        self.assertEqual(code, 2, out)
        self.assertFalse(any(c.startswith("gh pr merge") for c in self.gh_calls()))

    def test_it_never_deletes_branches(self):
        self.run_merge("o/r")
        self.assertFalse(any("delete" in c for c in self.gh_calls()))
        text = MERGE.read_text(encoding="utf-8")
        self.assertNotIn("branch -D", text)
        self.assertNotIn("--delete-branch", text)

if __name__ == "__main__":
    unittest.main()
