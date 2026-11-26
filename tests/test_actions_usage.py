"""Actions 用量實測與提醒(M3 第 14 張;SPEC §11、決議 N-4;AC-O09)。

擁有者 2026-11-26 裁示:各 job 的執行時間無條件進位到整分鐘再加總;只算本庫;放在看門狗的 repo job;門檻在 rules_table.PARAMS。
門檻另外寫死(與 PARAMS 不一致時測試變紅)。取資料以假的 gh 替身驗證,不連網。
"""
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import actions_usage as au  # noqa: E402
from collector import rules_table as rt  # noqa: E402

NOW = datetime(2026, 11, 26, 12, 0, 0, tzinfo=timezone.utc)
SPEC_BUDGET, SPEC_ALERT, SPEC_DAYS = 3000, 2400, 30


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def job(seconds=30, *, ago_hours=1, workflow="Watchdog", run_id=1, conclusion="success", **extra):
    """一個完成的 job:`ago_hours` 小時前完成、跑了 `seconds` 秒。"""
    done = NOW - timedelta(hours=ago_hours)
    base = {"run_id": run_id, "workflow_name": workflow, "status": "completed", "conclusion": conclusion,
            "started_at": iso(done - timedelta(seconds=seconds)), "completed_at": iso(done)}
    base.update(extra)
    return base


class ParamsTest(unittest.TestCase):
    def test_thresholds_come_from_the_rules_table_and_match_the_spec(self):
        self.assertEqual((rt.PARAMS["actionsBudgetMinutes"], rt.PARAMS["actionsAlertMinutes"], rt.PARAMS["actionsWindowDays"]),
                         (SPEC_BUDGET, SPEC_ALERT, SPEC_DAYS))
        self.assertEqual((au.BUDGET, au.ALERT_AT, au.WINDOW_DAYS), (SPEC_BUDGET, SPEC_ALERT, SPEC_DAYS))


class BillableMinutesTest(unittest.TestCase):
    """每個 job 各自計費,不足一分鐘算一分鐘(私有庫;Linux 執行機倍率 1)。"""

    def test_a_job_is_rounded_up_to_whole_minutes(self):
        for seconds, minutes in ((1, 1), (59, 1), (60, 1), (61, 2), (120, 2), (121, 3), (3600, 60)):
            with self.subTest(seconds=seconds):
                self.assertEqual(au.billable_minutes(job(seconds)), minutes)

    def test_a_job_that_ran_for_zero_seconds_still_costs_a_minute(self):
        self.assertEqual(au.billable_minutes(job(0)), 1)

    def test_a_skipped_job_costs_nothing(self):
        self.assertEqual(au.billable_minutes(job(0, conclusion="skipped")), 0)
        self.assertEqual(au.billable_minutes(job(45, conclusion="skipped")), 0)

    def test_a_job_that_has_not_finished_costs_nothing_yet(self):
        for extra in ({"completed_at": None, "status": "in_progress", "conclusion": None},
                      {"started_at": None, "completed_at": None, "status": "queued", "conclusion": None}):
            with self.subTest(extra=extra):
                self.assertEqual(au.billable_minutes(job(30, **extra)), 0)

    def test_fractional_seconds_and_offsets_are_read(self):
        j = job(30, started_at="2026-11-26T10:00:00.250Z", completed_at="2026-11-26T10:01:00.750Z")
        self.assertEqual(au.billable_minutes(j), 2)
        j = job(30, started_at="2026-11-26T18:00:00+08:00", completed_at="2026-11-26T10:00:30Z")
        self.assertEqual(au.billable_minutes(j), 1)

    def test_times_that_cannot_be_trusted_are_refused_not_counted_as_zero(self):
        """起訖顛倒、看不懂的時間、不是物件:少算會漏報,所以整體算無法判定(拋 UsageError),不默默當 0。"""
        bad = [job(30, started_at="2026-11-26T11:00:00Z", completed_at="2026-11-26T10:00:00Z"),
               job(30, started_at="yesterday"), job(30, completed_at=12345), job(30, started_at=None), "job", None, [],
               job(30, started_at="2026-11-26T10:00:00", completed_at="2026-11-26T10:00:30")]          # 沒有時區
        for j in bad:
            with self.subTest(job=j):
                with self.assertRaises(au.UsageError):
                    au.billable_minutes(j)


class SummarizeTest(unittest.TestCase):
    def test_minutes_are_added_up_per_workflow_with_distinct_run_counts(self):
        jobs = [job(30, workflow="Watchdog", run_id=1), job(30, workflow="Watchdog", run_id=1),
                job(30, workflow="Watchdog", run_id=2), job(130, workflow="Collect", run_id=3),
                job(30, workflow="Alpha", run_id=4), job(200, workflow="Zeta", run_id=5), job(130, workflow="Deploy", run_id=6)]
        total, rows = au.summarize(jobs, NOW)
        self.assertEqual(total, 14)
        # (工作流程, 執行次數, 分鐘);分鐘多的在前,同分依名稱
        self.assertEqual(rows, [("Zeta", 1, 4), ("Collect", 1, 3), ("Deploy", 1, 3), ("Watchdog", 2, 3), ("Alpha", 1, 1)])

    def test_only_jobs_that_finished_inside_the_window_count(self):
        edge = 30 * 24
        jobs = [job(30, ago_hours=edge - 1), job(30, ago_hours=edge), job(30, ago_hours=edge + 1), job(30, ago_hours=-1)]
        total, _ = au.summarize(jobs, NOW)
        self.assertEqual(total, 2, "剛好 30 天前完成的算在內;更早的、完成時間在未來的不算")
        self.assertEqual(au.summarize(jobs, NOW, days=31)[0], 3)

    def test_jobs_that_cost_nothing_do_not_add_a_row(self):
        total, rows = au.summarize([job(0, conclusion="skipped", workflow="Deploy")], NOW)
        self.assertEqual((total, rows), (0, []))

    def test_a_missing_workflow_name_is_grouped_not_fatal(self):
        total, rows = au.summarize([job(30, workflow=None), job(30, workflow="")], NOW)
        self.assertEqual((total, rows), (2, [("(未命名)", 1, 2)]))

    def test_one_untrustworthy_job_refuses_the_whole_total(self):
        with self.assertRaises(au.UsageError):
            au.summarize([job(30), job(30, started_at="?")], NOW)


class DecideTest(unittest.TestCase):                                   # AC-O09
    ROWS = [("Collect", 60, 1500), ("Deploy", 90, 700), ("Watchdog", 120, 240), ("Validate", 80, 100)]

    def test_at_the_threshold_is_healthy_and_one_over_is_failing(self):
        self.assertEqual(au.decide(SPEC_ALERT, self.ROWS, None)[0], "healthy")
        self.assertEqual(au.decide(SPEC_ALERT + 1, self.ROWS, None)[0], "failing")
        self.assertEqual(au.decide(0, [], None)[0], "healthy")

    def test_the_detail_states_the_total_both_thresholds_and_the_biggest_workflows(self):
        state, detail = au.decide(2540, self.ROWS, None)
        self.assertEqual(state, "failing")
        for part in ("2540", "2400", "3000", "30", "Collect 1500", "Deploy 700", "Watchdog 240"):
            self.assertIn(part, detail)
        self.assertNotIn("Validate", detail, "只列前三名")
        self.assertNotIn("\n", detail)
        self.assertNotIn("超過預算", detail)

    def test_over_the_budget_says_so(self):
        self.assertIn("超過預算", au.decide(SPEC_BUDGET + 1, self.ROWS, None)[1])
        self.assertNotIn("超過預算", au.decide(SPEC_BUDGET, self.ROWS, None)[1])

    def test_the_healthy_detail_also_states_the_total(self):
        state, detail = au.decide(1260, self.ROWS, None)
        self.assertEqual(state, "healthy")
        self.assertIn("1260", detail)
        self.assertIn("2400", detail)

    def test_data_that_could_not_be_read_is_noop_never_failing_or_healthy(self):
        """取不到用量資料 → 只警示,不開單、也不關掉既有的單。"""
        for total in (None, 0, 9999):
            state, detail = au.decide(total, [], "gh api 逾時")
            self.assertEqual(state, "noop")
            self.assertIn("gh api 逾時", detail)
        self.assertEqual(au.decide(None, [], None)[0], "noop")


class FakeGh:
    """`gh api <path>` 的替身:依路徑回固定資料;記下每個請求。"""

    def __init__(self, runs_by_day=None, jobs_by_run=None, errors=None):
        self.runs_by_day, self.jobs_by_run, self.errors = runs_by_day or {}, jobs_by_run or {}, errors or {}
        self.calls = []

    def __call__(self, path):
        self.calls.append(path)
        for needle, error in self.errors.items():
            if needle in path:
                return (None, error) if isinstance(error, str) else (error, None)
        page = int(path.split("&page=")[1].split("&")[0]) if "&page=" in path else 1
        if "/actions/runs?" in path:
            day = path.split("created=")[1].split("..")[0]
            runs = self.runs_by_day.get(day, [])
            return {"total_count": len(runs), "workflow_runs": runs[(page - 1) * 100: page * 100]}, None
        run_id = int(path.split("/actions/runs/")[1].split("/")[0])
        jobs = self.jobs_by_run.get(run_id, [])
        return {"total_count": len(jobs), "jobs": jobs[(page - 1) * 100: page * 100]}, None


class FetchJobsTest(unittest.TestCase):
    def fetch(self, gh, **kw):
        return au.fetch_jobs(gh, "o/r", NOW, **kw)

    def test_every_day_of_the_window_is_listed_and_every_run_is_asked_for_its_jobs(self):
        gh = FakeGh({"2026-11-26": [{"id": 1}, {"id": 2}], "2026-10-27": [{"id": 3}]},
                    {1: [job(run_id=1)], 2: [job(run_id=2), job(run_id=2)], 3: [job(run_id=3)]})
        jobs, error = self.fetch(gh)
        self.assertIsNone(error)
        self.assertEqual(sorted(j["run_id"] for j in jobs), [1, 2, 2, 3])
        days = sorted({c.split("created=")[1].split("..")[0] for c in gh.calls if "/actions/runs?" in c})
        self.assertEqual((days[0], days[-1], len(days)), ("2026-10-26", "2026-11-26", 32),
                         "視窗 30 天,往前多列一天:執行在視窗前建立、job 在視窗內完成的也要算到")
        self.assertTrue(all(c.startswith("repos/o/r/actions/") for c in gh.calls))
        self.assertTrue(all("filter=all" in c for c in gh.calls if "/jobs" in c), "重跑的各次嘗試都要算")

    def test_long_lists_are_paged(self):
        runs = [{"id": n} for n in range(1, 251)]
        gh = FakeGh({"2026-11-25": runs}, {1: [job(run_id=1) for _ in range(130)]})
        jobs, error = self.fetch(gh)
        self.assertIsNone(error)
        self.assertEqual(len(jobs), 130)
        self.assertEqual(len([c for c in gh.calls if "created=2026-11-25" in c]), 3)
        self.assertEqual(len([c for c in gh.calls if "/actions/runs/1/jobs" in c]), 2)
        self.assertEqual(len({c.split("/actions/runs/")[1].split("/")[0] for c in gh.calls if "/jobs" in c}), 250)

    def test_any_failed_request_refuses_the_whole_result(self):
        """少一頁就會少算、漏報:任何一個請求失敗都不以部分資料下判斷。"""
        runs = {"2026-11-26": [{"id": 1}, {"id": 2}]}
        for needle in ("created=2026-11-20", "/actions/runs/2/jobs"):
            with self.subTest(needle=needle):
                jobs, error = self.fetch(FakeGh(runs, {1: [job()]}, errors={needle: "HTTP 403: rate limit"}))
                self.assertIsNone(jobs)
                self.assertIn("rate limit", error)

    def test_replies_of_the_wrong_shape_refuse_the_whole_result(self):
        runs = {"2026-11-26": [{"id": 1}]}
        bad = [("created=2026-11-26", []), ("created=2026-11-26", {"total_count": 1}), ("created=2026-11-26", {"workflow_runs": [{}], "total_count": 1}),
               ("created=2026-11-26", {"workflow_runs": [{"id": "x"}], "total_count": 1}), ("created=2026-11-26", {"workflow_runs": [], "total_count": "many"}),
               ("/jobs", {"jobs": "none", "total_count": 0}), ("/jobs", None), ("/jobs", {"jobs": [], "total_count": 5})]
        for needle, reply in bad:
            with self.subTest(needle=needle, reply=reply):
                jobs, error = self.fetch(FakeGh(runs, {1: [job()]}, errors={needle: reply}))
                self.assertIsNone(jobs)
                self.assertTrue(error)

    def test_a_day_with_more_runs_than_the_api_returns_is_refused(self):
        """列表查詢最多回 1,000 筆:某一天超過就拿不全,不下判斷。"""
        gh = FakeGh(errors={"created=2026-11-26": {"total_count": 1001, "workflow_runs": [{"id": n} for n in range(100)]}})
        jobs, error = self.fetch(gh)
        self.assertIsNone(jobs)
        self.assertIn("1000", error)

    def test_a_day_with_exactly_as_many_runs_as_the_api_returns_is_accepted(self):
        gh = FakeGh({"2026-11-26": [{"id": n} for n in range(1, 1001)]}, {})
        jobs, error = self.fetch(gh)
        self.assertEqual((jobs, error), ([], None))
        self.assertEqual(len([c for c in gh.calls if "created=2026-11-26" in c]), 10)

    def test_running_out_of_time_refuses_the_whole_result(self):
        ticks = iter(range(0, 100000, 40))
        gh = FakeGh({"2026-11-26": [{"id": n} for n in range(1, 30)]}, {})
        jobs, error = self.fetch(gh, clock=lambda: next(ticks))
        self.assertIsNone(jobs)
        self.assertIn("時限", error)

    def test_the_same_run_listed_twice_is_fetched_once(self):
        gh = FakeGh({"2026-11-26": [{"id": 1}], "2026-11-25": [{"id": 1}]}, {1: [job()]})
        jobs, _ = self.fetch(gh)
        self.assertEqual(len(jobs), 1)


class MainTest(unittest.TestCase):
    def run_main(self, gh, env=None, argv=()):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = au.main(list(argv), env={"GH_REPO": "o/r"} if env is None else env, gh=gh, now=NOW)
        return code, out.getvalue(), err.getvalue()

    def test_a_normal_round_prints_state_and_detail_and_logs_the_breakdown(self):
        gh = FakeGh({"2026-11-26": [{"id": 1}, {"id": 2}]},
                    {1: [job(130, workflow="Collect", run_id=1)], 2: [job(30, workflow="Watchdog", run_id=2)]})
        code, out, err = self.run_main(gh)
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertEqual(lines[0], "state=healthy")
        self.assertTrue(lines[1].startswith("detail=") and "4" in lines[1])
        self.assertEqual(len(lines), 2)
        self.assertIn("Collect", err)                    # 各工作流程的次數與分鐘數寫到日誌(基準)
        self.assertIn("Watchdog", err)
        self.assertNotIn("::warning", err)

    def test_over_the_threshold_is_failing(self):
        gh = FakeGh({"2026-11-26": [{"id": 1}]}, {1: [job(60 * 2401, workflow="Collect", run_id=1, ago_hours=0)]})
        code, out, _ = self.run_main(gh)
        self.assertEqual((code, out.splitlines()[0]), (0, "state=failing"))

    def test_unreadable_data_is_noop_with_a_warning_and_exit_0(self):
        code, out, err = self.run_main(FakeGh(errors={"/actions/runs?": "HTTP 502"}))
        self.assertEqual((code, out.splitlines()[0]), (0, "state=noop"))
        self.assertIn("::warning", err)
        self.assertIn("HTTP 502", out)

    def test_an_untrustworthy_job_is_noop(self):
        gh = FakeGh({"2026-11-26": [{"id": 1}]}, {1: [job(30, started_at="?")]})
        code, out, err = self.run_main(gh)
        self.assertEqual((code, out.splitlines()[0]), (0, "state=noop"))
        self.assertIn("::warning", err)

    def test_an_internal_error_is_noop_not_a_crash(self):
        def boom(path):
            raise RuntimeError("x")
        code, out, _ = self.run_main(boom)
        self.assertEqual((code, out.splitlines()[0]), (0, "state=noop"))
        self.assertIn("RuntimeError", out)

    def test_a_missing_repo_or_stray_argument_is_a_usage_error(self):
        self.assertEqual(self.run_main(FakeGh(), env={})[0], 2)
        self.assertEqual(self.run_main(FakeGh(), argv=["extra"])[0], 2)

    def test_the_detail_is_a_single_line(self):
        code, out, _ = self.run_main(FakeGh(errors={"/actions/runs?": "line1\nline2"}))
        self.assertEqual(len(out.splitlines()), 2)


if __name__ == "__main__":
    unittest.main()
