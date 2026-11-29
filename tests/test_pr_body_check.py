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
sys.path.insert(0, str(ROOT / "tests"))

from collector import rule_discipline as rd  # noqa: E402
from test_replay import archived_records  # noqa: E402

SECTIONS = ("變更內容", "還原方式", "連帶影響的項目")
JUDGMENT_FILES = [
    "collector/rules_table.py", "collector/admiralty.py", "collector/priority.py", "collector/sop.py",
    "collector/assessment.py", "collector/confirmations.py", "collector/judgment.py", "collector/claims.py",
    "collector/judge_chain.py", "collector/transition.py", "collector/events.py",   # M2 第 05 張 T2、第 07 張
    "collector/watchlist.json", "collector/watchlist.py",                           # M2 第 09 張(決議 M2-Q5)
    "collector/kev_flags.py",                                                       # M2 第 11 張(決議 F2)
    "collector/dedupe.py",                                                          # M2 第 12 張(決議 E3)
    "collector/rejudge.py", "collector/pii.py", "collector/dates.py", "collector/ids.py",   # M2 第 23 張:回放會載入
    "collector/source_ledger.py",
    "collector/darkweb_cross.py",                                                   # M2 第 23 張:決定佐證數,性質同 dedupe
    "collector/epss.py",                                                            # M4 第 06 張:決定 R-EPSS-HIGH 的輸入
    "tests/golden/rules-table.json",
]
NEIGHBOURS = ["collector/replay.py", "collector/rule_discipline.py", "collector/rules_table.py.bak", "docs/data/latest.json",
              "tests/test_priority.py", "tools/mutrun.py", "AGENTS.md", "collector/judgment.json",
              "tests/test_watchlist.py", "collector/watchlist.json.bak",
              # M2 第 23 張決議不列入:不是判定規則,回放也量不到(理由見 SPEC §6.13)
              "collector/id_migration.py", "collector/news_rss.py", "collector/pipeline.py", "collector/archive.py",
              "collector/source_contract.py", "collector/write_gate.py", "collector/public_gate.py"]


def make_body(*, omit=(), empty=(), count="1", kpi="0", level="##", extra=""):
    parts = ["## 摘要\n\n一些說明\n"]
    for name in SECTIONS:
        if name in omit:
            continue
        content = "" if name in empty else f"{name}的內容\n"
        parts.append(f"{level} {name}\n{content}")
    if count is not None:
        parts.append(f"回放差異筆數:{count}\n")
    if kpi is not None:
        parts.append(f"KPI 差異:{kpi}\n")
    return "\n".join(parts) + extra


def replay_of(count):
    return {"count": count, "diffs": []}


def archive_of(kpi_count):
    """封存回放的結果:`kpi_count` 個 KPI 鍵有差異(項目差異筆數不影響 KPI 核對)。"""
    return {"count": 7, "diffs": [], "kpis": [{"key": f"k{i}", "before": 0, "after": 1} for i in range(kpi_count)]}


UNAVAILABLE = {"unavailable": {"base": "沒有可用的 collector.judge_chain.judge_batch"}}


def problems(body, changed=("collector/rules_table.py",), result=None, kpis=None):
    return rd.body_problems(body, list(changed), lambda: result if result is not None else replay_of(1),
                            lambda: kpis if kpis is not None else archive_of(0))


class ApplicabilityTest(unittest.TestCase):
    def test_no_judgment_file_changed_means_not_applicable_and_replay_is_never_run(self):
        called = []
        got = rd.body_problems("", ["docs/data/latest.json", "collector/replay.py"], lambda: called.append("固定"),
                               lambda: called.append("封存"))
        self.assertEqual((got, called), ([], []))

    def test_every_judgment_file_makes_the_check_apply(self):
        for path in JUDGMENT_FILES:
            with self.subTest(path=path):
                self.assertTrue(problems("", changed=[path]), path)

    def test_the_list_in_the_code_is_exactly_the_one_written_here(self):   # 少列或多列一個都變紅(M2 第 23 張)
        self.assertEqual(sorted(rd.JUDGMENT_FILES), sorted(JUDGMENT_FILES))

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
            called.append("固定")
            return replay_of(1)

        def get_kpis():
            called.append("封存")
            return archive_of(0)
        rd.body_problems(make_body(), ["collector/sop.py"], get, get_kpis)
        self.assertEqual(sorted(called), ["固定", "封存"])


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
        body = ("## 變更內容\n有內容\n## 還原方式\n還原\n## 連帶影響的項目\n無\n## 還原方式\n\n回放差異筆數:1\nKPI 差異:0\n")
        self.assertEqual(problems(body), [])

    def test_headings_inside_a_code_fence_do_not_count(self):
        body = make_body(omit=["還原方式"], extra="\n```text\n## 還原方式\n內容\n```\n")
        got = problems(body)
        self.assertEqual(len(got), 1, got)
        self.assertIn("缺少「還原方式」", got[0])

    def test_hash_lines_inside_a_fence_do_not_end_a_section(self):
        body = ("## 變更內容\n```bash\n# 這是 shell 註解\ngit revert HEAD\n```\n"
                "## 還原方式\n還原\n## 連帶影響的項目\n無\n回放差異筆數:1\nKPI 差異:0\n")
        self.assertEqual(problems(body), [])

    def test_a_section_ends_at_the_next_heading(self):
        body = "## 變更內容\n## 還原方式\n還原\n## 連帶影響的項目\n無\n回放差異筆數:1\nKPI 差異:0\n"
        got = problems(body)
        self.assertEqual(len(got), 1, got)
        self.assertIn("「變更內容」一節沒有內容", got[0])

    def test_none_and_empty_bodies_report_every_problem(self):
        for body in (None, ""):
            with self.subTest(body=body):
                self.assertEqual(len(problems(body)), 5)               # 三節 + 回放差異筆數 + KPI 差異


class KpiLineTest(unittest.TestCase):
    """`KPI 差異:N`:N 等於封存回放的 KPI 差異鍵數(M2 第 20 張;§6.13、AC-C09)。"""

    def test_matching_kpi_count_passes_including_zero(self):
        self.assertEqual(problems(make_body(kpi="2"), kpis=archive_of(2)), [])
        self.assertEqual(problems(make_body(kpi="0"), kpis=archive_of(0)), [])

    def test_kpi_mismatch_names_both_numbers(self):
        got = problems(make_body(kpi="0"), kpis=archive_of(10))
        # 封存取自基準參照(決議 Q1):本機要先跟上 origin/main
        self.assertEqual(got, ["說明內文宣告的 KPI 差異是 0,工具實際輸出 10(封存取自基準參照:本機先 git fetch、分支跟上 origin/main 再重跑)"])

    def test_missing_kpi_line_names_the_command_that_prints_it(self):
        got = problems(make_body(kpi=None))
        self.assertEqual(got, ["說明內文缺少 `KPI 差異:N` 這一行(工具實際輸出 0;也可貼上 "
                               "`python3 -B -m collector.replay --archive docs/data/archive --base-ref origin/main` 輸出的那一行)"])

    def test_two_kpi_lines_are_a_problem(self):
        got = problems(make_body(extra="\nKPI 差異:0\n"))
        self.assertEqual(len(got), 1, got)
        self.assertIn("`KPI 差異` 出現 2 行", got[0])

    def test_malformed_kpi_line_is_a_problem(self):
        for bad in ("abc", "", "-1", "一"):
            with self.subTest(bad=bad):
                got = problems(make_body(kpi=bad))
                self.assertEqual(len(got), 1, got)
                self.assertIn("`KPI 差異` 這一行格式不合法", got[0])

    def test_fullwidth_colon_is_accepted(self):
        self.assertEqual(problems(make_body(kpi=None, extra="\nKPI 差異：0\n")), [])

    def test_per_key_lines_of_the_replay_report_are_not_the_kpi_line(self):    # 貼整段報告也可以
        body = make_body(kpi=None, extra="\n```text\nKPI 差異:1\n- big5: 0 → 2\n```\n")
        self.assertEqual(problems(body, kpis=archive_of(1)), [])

    def test_unavailable_archive_replay_must_be_declared_as_such(self):
        self.assertEqual(problems(make_body(kpi="無法比對"), kpis=UNAVAILABLE), [])
        got = problems(make_body(kpi="0"), kpis=UNAVAILABLE)
        self.assertEqual(len(got), 1, got)
        self.assertIn("實際輸出 無法比對", got[0])
        got = problems(make_body(kpi="無法比對"), kpis=archive_of(0))
        self.assertEqual(len(got), 1, got)
        self.assertIn("宣告的 KPI 差異是 無法比對", got[0])

    def test_the_item_count_line_still_comes_from_the_fixed_inputs(self):     # 封存回放的項目筆數不算
        self.assertEqual(problems(make_body(count="1", kpi="0"), result=replay_of(1), kpis=archive_of(0)), [])


class CountLineTest(unittest.TestCase):
    def test_matching_count_passes_including_zero(self):
        self.assertEqual(problems(make_body(count="3"), result=replay_of(3)), [])
        self.assertEqual(problems(make_body(count="0"), result=replay_of(0)), [])

    def test_mismatch_names_both_numbers(self):
        got = problems(make_body(count="0"), result=replay_of(2))
        self.assertEqual(len(got), 1, got)
        self.assertIn("宣告的回放差異筆數是 0", got[0])
        self.assertIn("實際輸出 2", got[0])

    def test_missing_line_is_a_problem_and_names_the_actual_count(self):
        got = problems(make_body(count=None))
        self.assertEqual(got, ["說明內文缺少 `回放差異筆數:N` 這一行(工具實際輸出 1;也可貼上 "
                               "`python3 -B -m collector.replay --base-ref origin/main` 輸出的那一行)"])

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


def legacy_archive():
    """封存回放的輸入(M2 第 20 張):固定輸入判過一次的紀錄,加一筆「受害者是五哥、電子業只靠產業關鍵字帶入」的新聞。
    預設名單的 big5 宣告 `suppressKeywordOnly: [electronics]`,所以這筆不算 ems;拿掉抑制就多算一件 ems(KPI 差異 1 鍵)。"""
    records = archived_records()
    quanta = next(r for r in records if r["id"] == "quanta-hit")
    records.append({**quanta, "id": "quanta-ems", "url": "https://example.com/q2",
                    "title": "Taiwanese electronics manufacturer Quanta hit by ransomware attack"})
    return {"items": {r["id"]: r for r in records}}


SUPPRESSION = ('"suppressKeywordOnly": [\n        "electronics"\n      ]', '"suppressKeywordOnly": []')


class BodyCliTest(unittest.TestCase):
    """基準提交是 `collector/` 的複本加一份封存(`docs/data/archive/`);各測試再加一個提交代表「這個 PR 的變更」,
    以 `--base-ref HEAD~1` 比對。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name) / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        shutil.copytree(ROOT / "collector", self.repo / "collector", ignore=shutil.ignore_patterns("__pycache__"))
        self.archive = self.repo / "docs" / "data" / "archive"
        self.archive.mkdir(parents=True)
        (self.archive / "2026-08.json").write_text(json.dumps(legacy_archive(), ensure_ascii=False), encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "基準")
        self.event = Path(self._tmp.name) / "event.json"

    def commit_suppression_change(self):
        edit(self.repo, "watchlist.json", *SUPPRESSION)                                  # 名單:只改抑制,KPI 差異 1 鍵
        git(self.repo, "commit", "-qam", "big5 不再抑制 electronics")

    def test_a_watchlist_change_that_moves_a_kpi_fails_when_the_body_says_no_kpi_difference(self):   # 票第 2 項
        self.commit_suppression_change()
        bad = self.run_cli(make_body(count="0", kpi="0"))
        self.assertEqual(bad.returncode, 1, bad.stdout + bad.stderr)
        self.assertIn("\n- 說明內文宣告的 KPI 差異是 0,工具實際輸出 1(封存取自基準參照:本機先 git fetch、分支跟上 origin/main 再重跑)\n", bad.stdout)
        ok = self.run_cli(make_body(count="0", kpi="1"))
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertIn("KPI 差異:1", ok.stdout)

    def test_the_archive_is_read_from_the_base_ref_not_the_pr_branch(self):        # 決議 Q1
        (self.archive / "2026-08.json").write_text(json.dumps({"items": {}}), encoding="utf-8")   # PR 清空封存
        self.commit_suppression_change()
        done = self.run_cli(make_body(count="0", kpi="1"))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_base_ref_without_an_archive_is_a_usage_error(self):
        git(self.repo, "rm", "-rq", "docs")
        git(self.repo, "commit", "-qm", "基準:沒有封存")
        self.commit_suppression_change()
        done = self.run_cli(make_body(count="0", kpi="1"))
        self.assertEqual((done.returncode, done.stdout), (2, ""), done.stderr)
        self.assertEqual(done.stderr, "基準參照 HEAD~1 沒有封存 docs/data/archive(先 fetch 再重跑,或檢查基準參照)\n")

    def test_a_corrupt_archive_on_the_base_ref_is_a_usage_error(self):
        (self.archive / "2026-09.json").write_text("{", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "基準:封存損毀")
        self.commit_suppression_change()
        done = self.run_cli(make_body(count="0", kpi="1"))
        self.assertEqual((done.returncode, done.stdout), (2, ""), done.stderr)
        self.assertEqual(done.stderr, "基準參照 HEAD~1 的封存讀不了:封存 2026-09 無法讀取(JSONDecodeError)\n")

    def test_a_base_archive_without_any_dated_item_is_a_usage_error(self):     # 審查後:不能以 traceback 結束
        (self.archive / "2026-08.json").write_text(json.dumps({"items": {}}), encoding="utf-8")
        git(self.repo, "commit", "-qam", "基準:封存是空的")
        self.commit_suppression_change()
        done = self.run_cli(make_body(count="0", kpi="0"))
        self.assertEqual((done.returncode, done.stdout), (2, ""), done.stderr)
        self.assertEqual(done.stderr, "基準參照 HEAD~1 的封存沒有讀得到的項目日期,無法決定 KPI 窗口\n")

    def test_when_only_the_archive_replay_cannot_compare_the_kpi_line_must_say_so(self):   # 票第 3 項
        (self.repo / "collector" / "rejudge.py").unlink()                    # 基準版還沒有封存驅動要用的 rejudge
        git(self.repo, "commit", "-qam", "基準:還沒有 rejudge")
        shutil.copy(ROOT / "collector" / "rejudge.py", self.repo / "collector" / "rejudge.py")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "加入 rejudge")
        self.commit_rule_change()
        ok = self.run_cli(make_body(count="1", kpi="無法比對"), ref="HEAD~2")
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        bad = self.run_cli(make_body(count="1", kpi="0"), ref="HEAD~2")
        self.assertEqual(bad.returncode, 1)
        self.assertIn("宣告的 KPI 差異是 0,工具實際輸出 無法比對", bad.stdout)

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
        self.assertEqual(done.stdout.count("\n- "), 5)                      # 三節 + 回放差異筆數 + KPI 差異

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
        ok = self.run_cli(make_body(count="無法比對", kpi="無法比對"))
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        bad = self.run_cli(make_body(count="0", kpi="無法比對"))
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

    def body_cmd(self, *args):
        return subprocess.run([sys.executable, "-B", "-m", "collector.rule_discipline", "body", *args], cwd=self.repo,
                              capture_output=True, text=True, encoding="utf-8")

    def run_file(self, body):
        path = Path(self._tmp.name) / "body.md"
        path.write_text(body, encoding="utf-8")
        return self.body_cmd("--body-file", str(path), "--base-ref", "HEAD~1", "--inputs", str(FIXTURE))

    def test_a_body_file_is_checked_against_the_real_replay(self):              # 回顧改善 R2:本機與 CI 同一條路徑
        self.commit_rule_change()                                                 # 實際回放差異 1 筆
        ok = self.run_file(make_body(count="1"))
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertIn("說明內文檢查通過", ok.stdout)
        wrong = self.run_file(make_body(count="0"))
        self.assertEqual(wrong.returncode, 1, "寫 0 但實際 1:證明跑的是真實回放")
        self.assertIn("說明內文宣告的回放差異筆數是 0,工具實際輸出 1", wrong.stdout)

    def test_a_missing_body_file_is_a_usage_error(self):
        self.commit_rule_change()
        done = self.body_cmd("--body-file", str(Path(self._tmp.name) / "nope.md"), "--base-ref", "HEAD~1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("nope.md", done.stderr)

    def test_exactly_one_of_event_and_body_file_is_required(self):
        path = Path(self._tmp.name) / "body.md"
        path.write_text("x", encoding="utf-8")
        self.event.write_text("{}", encoding="utf-8")
        both = self.body_cmd("--event", str(self.event), "--body-file", str(path), "--base-ref", "HEAD")
        neither = self.body_cmd("--base-ref", "HEAD")
        for done in (both, neither):                     # 只看結束碼與旗標名稱:argparse 的英文措辭會隨 Python 版本變
            self.assertEqual(done.returncode, 2)
            self.assertIn("--event", done.stderr)
            self.assertIn("--body-file", done.stderr)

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


_TAIL = '\nprint("@@" + json.dumps(sorted(m for m in sys.modules if m.startswith("collector."))))\n'


def replay_loaded_files():
    """回放的兩個驅動程式(固定輸入、封存)在目前這棵程式碼樹實際載入的 `collector` 模組,換成檔案路徑。
    直接執行 `collector/replay.py` 裡的驅動程式碼(尾端加一行印出 sys.modules),不另抄一份匯入清單。"""
    from collector import replay
    payload = json.dumps({"watchlist": None, "records": [], "now": "2026-11-10T00:00:00+00:00"})
    loaded = set()
    for driver, args, stdin in ((replay._DRIVER, [str(FIXTURE)], None), (replay._ARCHIVE_DRIVER, [], payload)):
        done = subprocess.run([sys.executable, "-I", "-B", "-c", driver + _TAIL, str(ROOT), *args], input=stdin,
                              capture_output=True, text=True, encoding="utf-8", timeout=120, check=True)
        loaded |= set(json.loads(done.stdout.rsplit("@@", 1)[1]))
    return {"collector/" + name.split(".", 1)[1] + ".py" for name in loaded}


class ReplayLoadedModulesTest(unittest.TestCase):
    """M2 第 23 張:回放會載入的模組,改了就可能改變回放結果,所以都要在 `JUDGMENT_FILES`,或在豁免表寫明理由。
    清單原本靠人維護,`rejudge.py`、`pii.py`、`dates.py`、`ids.py`、`source_ledger.py` 就是這樣漏掉的。"""

    def test_every_module_the_replay_loads_is_a_judgment_file_or_exempt(self):
        loaded = replay_loaded_files()
        self.assertGreater(len(loaded), 10, "前提:兩個驅動程式確實跑了、載入了判定層")
        self.assertIn("collector/judge_chain.py", loaded)
        missing = sorted(loaded - rd.JUDGMENT_FILES - set(rd.REPLAY_LOADED_EXEMPT))
        self.assertEqual(missing, [], "回放會載入這些模組,卻不在 JUDGMENT_FILES,也不在 REPLAY_LOADED_EXEMPT")

    def test_exemptions_are_still_loaded_and_carry_a_reason(self):
        loaded = replay_loaded_files()
        self.assertEqual(sorted(set(rd.REPLAY_LOADED_EXEMPT) - loaded), [], "豁免表有回放已不再載入的模組,請移除")
        self.assertEqual(sorted(set(rd.REPLAY_LOADED_EXEMPT) & rd.JUDGMENT_FILES), [], "同時在清單與豁免表")
        for path, reason in rd.REPLAY_LOADED_EXEMPT.items():
            self.assertGreater(len(reason), 10, path)


if __name__ == "__main__":
    unittest.main()
