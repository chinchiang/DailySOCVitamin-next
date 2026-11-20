"""規則變更的拉取請求說明內文檢查(SPEC §6.13、AC-C01、AC-C09;M1 第 15 張,第 2 個 PR)。

改動判定層檔案的 PR,說明內文必須有「變更內容」「還原方式」「連帶影響的項目」三節,並附一行
`回放差異筆數:N`(N 等於回放工具實際輸出;基準版無法比對時寫「無法比對」)。沒改判定層檔案則不適用。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import rule_discipline as rd  # noqa: E402

SECTIONS = ("變更內容", "還原方式", "連帶影響的項目")
JUDGMENT_FILES = [
    "collector/rules_table.py", "collector/admiralty.py", "collector/priority.py", "collector/sop.py",
    "collector/assessment.py", "collector/confirmations.py", "collector/judgment.py", "collector/claims.py",
    "collector/judge_chain.py", "collector/transition.py", "collector/events.py",   # M2 第 05 張 T2、第 07 張
    "collector/watchlist.json", "collector/watchlist.py",                           # M2 第 09 張(決議 M2-Q5)
    "collector/kev_flags.py",                                                       # M2 第 11 張(決議 F2)
    "collector/dedupe.py",                                                          # M2 第 12 張(決議 E3)
    "tests/golden/rules-table.json",
]
NEIGHBOURS = ["collector/replay.py", "collector/rule_discipline.py", "collector/rules_table.py.bak", "docs/data/latest.json",
              "tests/test_priority.py", "tools/mutrun.py", "AGENTS.md", "collector/judgment.json",
              "tests/test_watchlist.py", "collector/watchlist.json.bak"]


def make_body(*, omit=(), empty=(), count="1", level="##", extra=""):
    parts = ["## 摘要\n\n一些說明\n"]
    for name in SECTIONS:
        if name in omit:
            continue
        content = "" if name in empty else f"{name}的內容\n"
        parts.append(f"{level} {name}\n{content}")
    if count is not None:
        parts.append(f"回放差異筆數:{count}\n")
    return "\n".join(parts) + extra


def replay_of(count):
    return {"count": count, "diffs": []}


UNAVAILABLE = {"unavailable": {"base": "沒有可用的 collector.judge_chain.judge_batch"}}


def problems(body, changed=("collector/rules_table.py",), result=None):
    return rd.body_problems(body, list(changed), lambda: result if result is not None else replay_of(1))


class ApplicabilityTest(unittest.TestCase):
    def test_no_judgment_file_changed_means_not_applicable_and_replay_is_never_run(self):
        called = []
        got = rd.body_problems("", ["docs/data/latest.json", "collector/replay.py"], lambda: called.append(1))
        self.assertEqual((got, called), ([], []))

    def test_every_judgment_file_makes_the_check_apply(self):
        for path in JUDGMENT_FILES:
            with self.subTest(path=path):
                self.assertTrue(problems("", changed=[path]), path)

    def test_neighbouring_files_do_not(self):
        for path in NEIGHBOURS:
            with self.subTest(path=path):
                self.assertEqual(problems("", changed=[path]), [], path)

    def test_the_changed_judgment_files_are_listed_sorted(self):
        # 用全部檔案、逆序輸入:集合的雜湊順序碰巧排好的機率近乎零
        got = rd.changed_judgment_files(["z.txt", *reversed(JUDGMENT_FILES)])
        self.assertEqual(got, sorted(JUDGMENT_FILES))

    def test_replay_runs_once_when_applicable(self):
        called = []

        def get():
            called.append(1)
            return replay_of(1)
        rd.body_problems(make_body(), ["collector/sop.py"], get)
        self.assertEqual(called, [1])


class SectionsTest(unittest.TestCase):
    def test_a_complete_body_passes(self):
        self.assertEqual(problems(make_body()), [])

    def test_each_missing_section_is_named(self):
        for name in SECTIONS:
            with self.subTest(section=name):
                got = problems(make_body(omit=[name]))
                self.assertEqual(len(got), 1, got)
                self.assertIn(f"缺少「{name}」", got[0])

    def test_an_empty_section_is_a_problem(self):
        for name in SECTIONS:
            with self.subTest(section=name):
                got = problems(make_body(empty=[name]))
                self.assertEqual(len(got), 1, got)
                self.assertIn(f"「{name}」一節沒有內容", got[0])

    def test_any_heading_level_counts(self):
        for level in ("#", "##", "###", "######"):
            with self.subTest(level=level):
                self.assertEqual(problems(make_body(level=level)), [])

    def test_plain_text_or_extra_words_are_not_headings(self):
        body = make_body(omit=["還原方式"], extra="\n還原方式\n文字\n## 還原方式說明\n文字\n")
        self.assertIn("缺少「還原方式」", problems(body)[0])

    def test_a_hash_without_a_space_is_not_a_heading(self):
        got = problems(make_body(omit=["還原方式"], extra="\n##還原方式\n內容\n"))
        self.assertIn("缺少「還原方式」", got[0])

    def test_a_repeated_heading_adds_to_the_same_section(self):
        body = ("## 變更內容\n有內容\n## 還原方式\n還原\n## 連帶影響的項目\n無\n## 還原方式\n\n回放差異筆數:1\n")
        self.assertEqual(problems(body), [])

    def test_headings_inside_a_code_fence_do_not_count(self):
        body = make_body(omit=["還原方式"], extra="\n```text\n## 還原方式\n內容\n```\n")
        got = problems(body)
        self.assertEqual(len(got), 1, got)
        self.assertIn("缺少「還原方式」", got[0])

    def test_hash_lines_inside_a_fence_do_not_end_a_section(self):
        body = ("## 變更內容\n```bash\n# 這是 shell 註解\ngit revert HEAD\n```\n"
                "## 還原方式\n還原\n## 連帶影響的項目\n無\n回放差異筆數:1\n")
        self.assertEqual(problems(body), [])

    def test_a_section_ends_at_the_next_heading(self):
        body = "## 變更內容\n## 還原方式\n還原\n## 連帶影響的項目\n無\n回放差異筆數:1\n"
        got = problems(body)
        self.assertEqual(len(got), 1, got)
        self.assertIn("「變更內容」一節沒有內容", got[0])

    def test_none_and_empty_bodies_report_every_problem(self):
        for body in (None, ""):
            with self.subTest(body=body):
                self.assertEqual(len(problems(body)), 4)               # 三節 + 回放差異筆數


class CountLineTest(unittest.TestCase):
    def test_matching_count_passes_including_zero(self):
        self.assertEqual(problems(make_body(count="3"), result=replay_of(3)), [])
        self.assertEqual(problems(make_body(count="0"), result=replay_of(0)), [])

    def test_mismatch_names_both_numbers(self):
        got = problems(make_body(count="0"), result=replay_of(2))
        self.assertEqual(len(got), 1, got)
        self.assertIn("宣告的回放差異筆數是 0", got[0])
        self.assertIn("實際輸出 2", got[0])

    def test_missing_line_is_a_problem(self):
        got = problems(make_body(count=None))
        self.assertEqual(len(got), 1, got)
        self.assertIn("缺少 `回放差異筆數:N`", got[0])

    def test_two_lines_are_a_problem_even_if_both_are_right(self):
        got = problems(make_body(extra="\n回放差異筆數:1\n"))
        self.assertEqual(len(got), 1, got)
        self.assertIn("出現 2 行", got[0])

    def test_malformed_line_is_a_problem(self):
        for bad in ("abc", "", "-1", "1.5", "一"):
            with self.subTest(bad=bad):
                got = problems(make_body(count=bad))
                self.assertEqual(len(got), 1, got)
                self.assertIn("格式不合法", got[0])

    def test_fullwidth_colon_and_spaces_are_accepted(self):
        self.assertEqual(problems(make_body(count=None, extra="\n回放差異筆數: 1  \n")), [])
        self.assertEqual(problems(make_body(count=None, extra="\n回放差異筆數：1\n")), [])        # 全形冒號

    def test_the_line_counts_even_inside_a_code_fence(self):
        body = make_body(count=None, extra="\n```text\n回放差異筆數:1\n- id: priority P2 → P3\n```\n")
        self.assertEqual(problems(body), [])

    def test_the_line_must_start_at_the_beginning_of_a_line(self):
        got = problems(make_body(count=None, extra="\n> 回放差異筆數:1\n"))
        self.assertIn("缺少 `回放差異筆數:N`", got[0])

    def test_unavailable_must_be_declared_as_such(self):
        self.assertEqual(problems(make_body(count="無法比對"), result=UNAVAILABLE), [])
        got = problems(make_body(count="0"), result=UNAVAILABLE)
        self.assertEqual(len(got), 1, got)
        self.assertIn("實際輸出 無法比對", got[0])

    def test_declaring_unavailable_when_comparable_is_a_problem(self):
        got = problems(make_body(count="無法比對"), result=replay_of(1))
        self.assertEqual(len(got), 1, got)
        self.assertIn("宣告的回放差異筆數是 無法比對", got[0])


# ───── 縫 2:命令列(暫存的真實 git 庫＋合成的事件檔) ─────

FIXTURE = ROOT / "tests" / "fixtures" / "replay_inputs.json"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}).stdout.strip()


def edit(repo, name, old, new):
    path = repo / "collector" / name
    text = path.read_text(encoding="utf-8")
    assert old in text, f"測試前提不成立:{name} 裡找不到 {old!r}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


class BodyCliTest(unittest.TestCase):
    """基準提交是 `collector/` 的複本;各測試再加一個提交代表「這個 PR 的變更」,以 `--base-ref HEAD~1` 比對。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name) / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        shutil.copytree(ROOT / "collector", self.repo / "collector", ignore=shutil.ignore_patterns("__pycache__"))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "基準")
        self.event = Path(self._tmp.name) / "event.json"

    def commit_rule_change(self):
        edit(self.repo, "rules_table.py", '"epssHigh": 0.5', '"epssHigh": 0.9')          # 恰 1 筆回放差異
        git(self.repo, "commit", "-qam", "改一條規則")

    def run_cli(self, body, *extra, ref="HEAD~1", event=None):
        self.event.write_text(json.dumps({"pull_request": {"body": body}} if event is None else event), encoding="utf-8")
        return subprocess.run([sys.executable, "-B", "-m", "collector.rule_discipline", "body", "--event", str(self.event),
                               "--base-ref", ref, "--inputs", str(FIXTURE), *extra], cwd=self.repo, capture_output=True,
                              text=True, encoding="utf-8")

    def test_a_rule_change_with_a_complete_body_and_the_right_count_passes(self):
        self.commit_rule_change()
        done = self.run_cli(make_body(count="1"))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("說明內文檢查通過", done.stdout)
        self.assertIn("回放差異筆數:1", done.stdout)

    def test_a_wrong_count_fails_and_says_what_the_tool_found(self):
        self.commit_rule_change()
        done = self.run_cli(make_body(count="0"))
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("說明內文檢查失敗", done.stdout)
        self.assertIn("實際輸出 1", done.stdout)

    def test_a_missing_section_fails(self):
        self.commit_rule_change()
        done = self.run_cli(make_body(omit=["還原方式"]))
        self.assertEqual(done.returncode, 1)
        self.assertIn("缺少「還原方式」", done.stdout)

    def test_a_null_body_fails_every_requirement_when_applicable(self):
        self.commit_rule_change()
        done = self.run_cli(None)
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stdout.count("\n- "), 4)

    def test_changes_outside_the_judgment_layer_are_not_applicable_even_with_a_null_body(self):
        edit(self.repo, "replay.py", "REPLAY_FIELDS = (", "# 只是註解,不影響判定\nREPLAY_FIELDS = (")
        git(self.repo, "commit", "-qam", "只改回放工具")
        done = self.run_cli(None)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("不適用", done.stdout)

    def test_when_the_base_cannot_be_compared_the_body_must_say_so(self):
        shutil.rmtree(self.repo / "collector")                                  # 重做基準:還沒有 judge_chain
        shutil.copytree(ROOT / "collector", self.repo / "collector", ignore=shutil.ignore_patterns("__pycache__"))
        (self.repo / "collector" / "judge_chain.py").unlink()
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "基準:還沒有 judge_chain")
        shutil.copy(ROOT / "collector" / "judge_chain.py", self.repo / "collector" / "judge_chain.py")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "加入 judge_chain(判定層檔案)")
        ok = self.run_cli(make_body(count="無法比對"))
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        bad = self.run_cli(make_body(count="0"))
        self.assertEqual(bad.returncode, 1)
        self.assertIn("實際輸出 無法比對", bad.stdout)

    def test_an_event_without_pull_request_fails_loudly_instead_of_passing(self):
        self.commit_rule_change()
        done = self.run_cli("x", event={"ref": "refs/heads/main"})
        self.assertEqual(done.returncode, 2)
        self.assertIn("pull_request", done.stderr)
        self.assertEqual(done.stdout, "")

    def test_a_missing_or_broken_event_file_is_a_usage_error(self):
        self.commit_rule_change()
        base = [sys.executable, "-B", "-m", "collector.rule_discipline", "body", "--base-ref", "HEAD~1"]
        missing = subprocess.run([*base, "--event", str(self.event) + ".nope"], cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(missing.returncode, 2)
        self.event.write_text("{not json", encoding="utf-8")
        broken = subprocess.run([*base, "--event", str(self.event)], cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(broken.returncode, 2)

    def test_an_unknown_base_ref_fails_loudly(self):
        self.commit_rule_change()
        done = self.run_cli(make_body(), ref="no-such-ref")
        self.assertEqual(done.returncode, 2)
        self.assertIn("基準參照", done.stderr)

    def test_base_ref_and_event_are_required(self):
        done = subprocess.run([sys.executable, "-B", "-m", "collector.rule_discipline", "body"], cwd=self.repo,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 2)

    def run_file(self, body, *flags):
        path = Path(self._tmp.name) / "body.md"
        path.write_text(body, encoding="utf-8")
        return subprocess.run([sys.executable, "-B", "-m", "collector.rule_discipline", "body", "--body-file", str(path),
                               "--base-ref", "HEAD~1", "--inputs", str(FIXTURE), *flags], cwd=self.repo, capture_output=True,
                              text=True, encoding="utf-8")

    def test_a_body_file_is_checked_against_the_real_replay(self):              # 回顧改善 R2:本機與 CI 同一條路徑
        self.commit_rule_change()                                                 # 實際回放差異 1 筆
        ok = self.run_file(make_body(count="1"))
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertIn("說明內文檢查通過", ok.stdout)
        wrong = self.run_file(make_body(count="0"))
        self.assertEqual(wrong.returncode, 1, "寫 0 但實際 1:證明跑的是真實回放")
        self.assertIn("1", wrong.stdout)

    def test_a_missing_body_file_is_a_usage_error(self):
        self.commit_rule_change()
        done = subprocess.run([sys.executable, "-B", "-m", "collector.rule_discipline", "body", "--body-file",
                               str(Path(self._tmp.name) / "nope.md"), "--base-ref", "HEAD~1"], cwd=self.repo,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 2)
        self.assertIn("nope.md", done.stderr)

    def test_exactly_one_of_event_and_body_file_is_required(self):
        path = Path(self._tmp.name) / "body.md"
        path.write_text("x", encoding="utf-8")
        self.event.write_text("{}", encoding="utf-8")
        both = subprocess.run([sys.executable, "-B", "-m", "collector.rule_discipline", "body", "--event", str(self.event),
                               "--body-file", str(path), "--base-ref", "HEAD"], cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(both.returncode, 2)
        self.assertIn("not allowed with", both.stderr)
        neither = subprocess.run([sys.executable, "-B", "-m", "collector.rule_discipline", "body", "--base-ref", "HEAD"],
                                 cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(neither.returncode, 2)
        self.assertIn("one of the arguments --event --body-file is required", neither.stderr)

    def test_changes_that_landed_on_the_base_meanwhile_are_not_counted_as_this_prs(self):
        git(self.repo, "checkout", "-q", "-b", "pr")
        edit(self.repo, "replay.py", "REPLAY_FIELDS = (", "# 只是註解\\nREPLAY_FIELDS = (")
        git(self.repo, "commit", "-qam", "PR:只改回放工具")
        git(self.repo, "checkout", "-q", "main")
        edit(self.repo, "rules_table.py", '"epssHigh": 0.5', '"epssHigh": 0.9')
        git(self.repo, "commit", "-qam", "主線前進:別人合併了一個規則變更")
        git(self.repo, "checkout", "-q", "pr")
        done = self.run_cli(None, ref="main")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("不適用", done.stdout)

    def test_a_base_with_no_common_ancestor_fails_loudly_instead_of_passing(self):
        git(self.repo, "checkout", "-q", "--orphan", "unrelated")
        git(self.repo, "commit", "-q", "-m", "與基準沒有共同祖先", "--allow-empty")
        done = self.run_cli(make_body(), ref="main")
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("無法列出", done.stderr)

    def test_inputs_default_to_the_committed_fixture(self):
        self.commit_rule_change()
        (self.repo / "tests" / "fixtures").mkdir(parents=True)
        shutil.copy(FIXTURE, self.repo / "tests" / "fixtures" / "replay_inputs.json")
        self.event.write_text(json.dumps({"pull_request": {"body": make_body(count="1")}}), encoding="utf-8")
        done = subprocess.run([sys.executable, "-B", "-m", "collector.rule_discipline", "body", "--event", str(self.event),
                               "--base-ref", "HEAD~1"], cwd=self.repo, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_non_ascii_file_names_are_read_correctly(self):
        (self.repo / "說明.txt").write_text("x", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "中文檔名")
        done = self.run_cli(None)
        self.assertEqual((done.returncode, "不適用" in done.stdout), (0, True), done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
