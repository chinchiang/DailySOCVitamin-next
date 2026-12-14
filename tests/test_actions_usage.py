"""Actions 用量實測與提醒(M3 第 14 張;SPEC §11、決議 N-4;AC-O09)。

擁有者 2026-11-26 裁示:各 job 的執行時間無條件進位到整分鐘再加總;只算本庫;放在看門狗的 repo job;門檻在 rules_table.PARAMS。
門檻另外寫死(與 PARAMS 不一致時測試變紅)。取資料以假的 gh 替身驗證,不連網。
"""
import io
import re
import itertools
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


JOB_IDS = itertools.count(1000)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def job(seconds=30, *, ago_hours=1, workflow="Watchdog", run_id=1, conclusion="success", **extra):
    """一個完成的 job:`ago_hours` 小時前完成、跑了 `seconds` 秒。"""
    done = NOW - timedelta(hours=ago_hours)
    base = {"id": next(JOB_IDS), "run_id": run_id, "workflow_name": workflow, "status": "completed", "conclusion": conclusion,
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

    def test_a_finished_job_that_never_ran_costs_nothing(self):
        """排隊中就被併發取消的 job 沒分到執行機:沒有開始時間,或開始時間晚於完成時間。不計費,也**不得**當成資料壞掉——
        本庫的 PR 驗證會取消進行中的執行,這種 job 是常態,拋錯會讓量測連續 31 天無法判定(獨立審查)。"""
        for j in (job(30, started_at=None, conclusion="cancelled"),
                  job(30, started_at="2026-11-26T11:00:00Z", completed_at="2026-11-26T10:00:00Z", conclusion="cancelled")):
            with self.subTest(job=j):
                self.assertEqual(au.billable_minutes(j), 0)
                self.assertTrue(au.never_ran(j))
        self.assertFalse(au.never_ran(job(30)))
        self.assertFalse(au.never_ran(job(0)), "跑了 0 秒的仍算有跑(收一分鐘)")
        self.assertFalse(au.never_ran(job(30, conclusion="skipped")))
        self.assertFalse(au.never_ran(job(30, conclusion="skipped", started_at=None)), "被略過的另算,不列入「沒有實際執行」")
        self.assertFalse(au.never_ran(job(30, completed_at=None)))

    def test_data_that_cannot_be_read_is_refused_not_counted_as_zero(self):
        """看不懂的時間、不是物件:少算會漏報,所以整體算無法判定(拋 UsageError),不默默當 0。"""
        bad = [job(30, started_at="yesterday"), job(30, completed_at=12345), job(30, started_at=7), "job", None, [],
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
        total, rows, idle = au.summarize(jobs, NOW)
        self.assertEqual((total, idle), (14, 0))
        # (工作流程, 執行次數, 分鐘);分鐘多的在前,同分依名稱
        self.assertEqual(rows, [("Zeta", 1, 4), ("Collect", 1, 3), ("Deploy", 1, 3), ("Watchdog", 2, 3), ("Alpha", 1, 1)])

    def test_only_jobs_that_finished_inside_the_window_count(self):
        edge = 30 * 24
        jobs = [job(30, ago_hours=edge - 1), job(30, ago_hours=edge), job(30, ago_hours=edge + 1), job(30, ago_hours=-1)]
        total, _, _ = au.summarize(jobs, NOW)
        self.assertEqual(total, 2, "剛好 30 天前完成的算在內;更早的、完成時間在未來的不算")
        self.assertEqual(au.summarize(jobs, NOW, days=31)[0], 3)

    def test_jobs_that_cost_nothing_do_not_add_a_row(self):
        total, rows, idle = au.summarize([job(0, conclusion="skipped", workflow="Deploy")], NOW)
        self.assertEqual((total, rows, idle), (0, [], 0))

    def test_a_missing_workflow_name_is_grouped_not_fatal(self):
        total, rows, _ = au.summarize([job(30, workflow=None), job(30, workflow="")], NOW)
        self.assertEqual((total, rows), (2, [("(未命名)", 1, 2)]))

    def test_one_unreadable_job_refuses_the_whole_total_and_names_it(self):
        with self.assertRaises(au.UsageError) as caught:
            au.summarize([job(30), job(30, started_at="?", id=4242, run_id=77)], NOW)
        self.assertIn("4242", str(caught.exception))
        self.assertIn("77", str(caught.exception))

    def test_jobs_that_never_ran_are_counted_apart_and_cost_nothing(self):
        jobs = [job(30), job(30, started_at=None, conclusion="cancelled"), job(30, started_at=None, conclusion="cancelled", ago_hours=24 * 40)]
        self.assertEqual(au.summarize(jobs, NOW), (1, [("Watchdog", 1, 1)], 1), "視窗外的不算進計數")

    def test_the_same_job_listed_twice_counts_once(self):
        """重跑時「所有嘗試」的列表可能把沒重跑的 job 再列一次:以 job 的 id 去重。沒有 id 的不去重。"""
        twice = job(130, id=5)
        self.assertEqual(au.summarize([twice, dict(twice), job(30, id=6)], NOW)[0], 4)
        no_id = job(30, id=None)
        self.assertEqual(au.summarize([no_id, dict(no_id)], NOW)[0], 2)


class DecideTest(unittest.TestCase):                                   # AC-O09
    ROWS = [("Collect", 60, 1500), ("Deploy", 90, 700), ("Watchdog", 120, 240), ("Validate", 80, 100)]

    def test_at_the_threshold_is_healthy_and_one_over_is_failing(self):
        self.assertEqual(au.decide(SPEC_ALERT, self.ROWS, None)[0], "healthy")
        self.assertEqual(au.decide(SPEC_ALERT + 1, self.ROWS, None)[0], "failing")
        self.assertEqual(au.decide(0, [], None)[0], "healthy")

    def test_the_detail_states_the_total_both_thresholds_and_the_biggest_workflows(self):
        state, detail = au.decide(2540, self.ROWS, None)
        self.assertEqual(state, "failing")
        for part in ("用量 2540 分鐘", "提醒門檻 2400", "預算 3000", "近 30 天", "Collect 1500", "Deploy 700", "Watchdog 240"):
            self.assertIn(part, detail)
        self.assertNotIn("Validate", detail, "只列前三名")
        self.assertNotIn("\n", detail)
        self.assertNotIn("超過預算", detail)

    def test_the_level_tells_near_budget_from_over_budget(self):
        """級別給開單腳本當指紋:級別改變才留言,數字平常的漲跌不留言(擁有者 2026-11-26 裁示)。"""
        self.assertEqual([au.level(n) for n in (0, SPEC_ALERT, SPEC_ALERT + 1, SPEC_BUDGET, SPEC_BUDGET + 1)],
                         ["", "", "near-budget", "near-budget", "over-budget"])
        self.assertEqual(au.level(None), "")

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

    def __init__(self, runs_by_day=None, jobs_by_run=None, errors=None, remaining=1000, limit=1000):
        self.runs_by_day, self.jobs_by_run, self.errors = runs_by_day or {}, jobs_by_run or {}, errors or {}
        self.remaining, self.limit = remaining, limit
        self.calls = []

    def __call__(self, path):
        self.calls.append(path)
        for needle, error in self.errors.items():
            if needle in path:
                return (None, error) if isinstance(error, str) else (error, None)
        if path == "rate_limit":
            return {"resources": {"core": {"limit": self.limit, "remaining": self.remaining}}}, None
        page = int(path.split("&page=")[1].split("&")[0]) if "&page=" in path else 1
        if "/actions/runs?" in path:
            day = path.split("created=")[1].split("..")[0]
            runs = self.runs_by_day.get(day, [])
            return {"total_count": len(runs), "workflow_runs": runs[(page - 1) * 100: page * 100]}, None
        run_id = int(path.split("/actions/runs/")[1].split("/")[0])
        jobs = self.jobs_by_run.get(run_id, [])
        return {"total_count": len(jobs), "jobs": jobs[(page - 1) * 100: page * 100]}, None


class CapacityTest(unittest.TestCase):
    """M4 第 02 張(M3 報告 L3-03):量一次的請求數約等於視窗內的執行次數(基準 487 個、60 秒)。
    時限與並行數放寬,並在快到時限時先提醒;算法與數字不變。"""

    def test_the_deadline_and_the_worker_count_leave_room_for_a_few_thousand_runs(self):
        self.assertEqual((au.DEADLINE_SEC, au.WORKERS), (180, 16))

    def test_the_deadline_fits_inside_the_job_timeout_of_the_watchdog(self):
        workflow = (ROOT / ".github" / "workflows" / "watchdog.yml").read_text(encoding="utf-8")
        repo_job = workflow.split("\n  repo:\n")[1]
        minutes = int(re.search(r"^    timeout-minutes: (\d+)\s*$", repo_job, re.M).group(1))
        self.assertLessEqual(au.DEADLINE_SEC + 60, minutes * 60, "量測之前還有四組判定與簽出,至少留一分鐘")

    def test_slow_is_more_than_half_the_deadline(self):
        self.assertFalse(au.slow(0))
        self.assertFalse(au.slow(90))
        self.assertTrue(au.slow(90.5))
        self.assertTrue(au.slow(179))

    def test_the_time_limit_is_exclusive(self):
        """剛好用掉時限不算超時;超過才算。"""
        for last, timed_out in ((180, False), (181, True)):
            gh = FakeGh({"2026-11-26": [{"id": 1}]}, {1: [job(run_id=1)]})

            def clock(gh=gh, last=last):                                 # 32 天的執行列完之前時間是 0;之後(查 job 時)是 last
                return last if len([c for c in gh.calls if "/actions/runs?" in c]) >= 32 else 0
            jobs, error = au.fetch_jobs(gh, "o/r", NOW, clock=clock)
            self.assertEqual(error is not None, timed_out, last)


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

    def test_running_out_of_time_while_asking_for_jobs_refuses_the_whole_result(self):
        ticks = iter([0] * 40 + list(range(100, 100000, 100)))          # 列執行的階段沒超時,查 job 的階段才超時
        gh = FakeGh({"2026-11-26": [{"id": n} for n in range(1, 30)]}, {})
        jobs, error = self.fetch(gh, clock=lambda: next(ticks))
        self.assertIsNone(jobs)
        self.assertIn("時限", error)

    def test_first_error_limits_requests_to_the_initial_worker_window(self):
        gh = FakeGh({"2026-11-26": [{"id": n} for n in range(1, 400)]}, {}, errors={"/actions/runs/1/jobs": "HTTP 500"})
        self.assertEqual(self.fetch(gh), (None, "HTTP 500"))
        asked = {int(c.split("/runs/")[1].split("/")[0]) for c in gh.calls if "/jobs" in c}
        self.assertIn(1, asked)
        self.assertTrue(asked <= set(range(1, au.WORKERS + 1)), len(asked))

    def test_a_failure_while_asking_for_jobs_stops_the_remaining_requests(self):
        gh = FakeGh({"2026-11-26": [{"id": n} for n in range(1, 400)]}, {}, errors={"/actions/runs/1/jobs": "HTTP 500"})
        jobs, error = self.fetch(gh)
        self.assertIsNone(jobs)
        # 保留原本的大量請求回歸案例，另有測試限制首筆失敗時可送出的範圍。
        self.assertLess(len([c for c in gh.calls if "/jobs" in c]), 250, "第一個就失敗,不必把其餘幾百個查完")

    def test_the_current_run_must_be_among_the_listed_runs(self):
        """防「日期範圍的查詢其實沒涵蓋到」而靜默算成 0:本次執行自己一定在今天的列表裡,不在就不下判斷。"""
        gh = FakeGh({"2026-11-26": [{"id": 1}, {"id": 2}]}, {1: [job(run_id=1)]})
        self.assertIsNone(self.fetch(gh, must_include=2)[1])
        jobs, error = self.fetch(gh, must_include=99)
        self.assertIsNone(jobs)
        self.assertIn("99", error)

    def test_the_same_run_listed_twice_is_fetched_once(self):
        gh = FakeGh({"2026-11-26": [{"id": 1}], "2026-11-25": [{"id": 1}]}, {1: [job()]})
        jobs, _ = self.fetch(gh)
        self.assertEqual(len(jobs), 1)


class MainTest(unittest.TestCase):
    def run_main(self, gh, env=None, argv=(), now=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = au.main(list(argv), env={"GH_REPO": "o/r"} if env is None else env, gh=gh, now=now or NOW)
        return code, out.getvalue(), err.getvalue()

    def test_a_normal_round_prints_state_and_detail_and_logs_the_breakdown(self):
        gh = FakeGh({"2026-11-26": [{"id": 1}, {"id": 2}]},
                    {1: [job(130, workflow="Collect", run_id=1)], 2: [job(30, workflow="Watchdog", run_id=2)]})
        code, out, err = self.run_main(gh)
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertEqual(lines[0], "state=healthy")
        self.assertTrue(lines[1].startswith("detail=") and "用量 4 分鐘" in lines[1], lines[1])
        self.assertEqual(lines[2:], ["level="])
        self.assertIn("請求", err)                        # 本輪發了幾個請求、剩餘額度
        self.assertIn("Collect", err)                    # 各工作流程的次數與分鐘數寫到日誌(基準)
        self.assertIn("Watchdog", err)
        self.assertNotIn("::warning", err)

    def test_a_slow_measurement_still_reports_but_warns_that_it_is_near_the_time_limit(self):
        """M4 第 02 張:量得出來、但耗時超過時限的一半 → 照常判定,另留一則警示(執行次數再長下去會量不出來)。"""
        gh = FakeGh({"2026-11-26": [{"id": 1}]}, {1: [job(130, workflow="Collect", run_id=1)]})
        for took, warned in ((90, False), (90.4, True), (91, True)):       # 90.4 秒:日誌四捨五入成 90,仍要提醒
            asked = []

            def clock(took=took, asked=asked):                           # 第一次問(開始計時)是 0,之後都是 took
                asked.append(1)
                return 0 if len(asked) == 1 else took
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = au.main([], env={"GH_REPO": "o/r"}, gh=gh, now=NOW, clock=clock)
            self.assertEqual((code, out.getvalue().splitlines()[0]), (0, "state=healthy"), took)
            self.assertIn(f"耗時 {round(took)} 秒", err.getvalue())
            self.assertEqual("::warning title=Actions 用量量測接近時限::" in err.getvalue(), warned, took)
            if warned:
                self.assertIn("時限 180 秒", err.getvalue())

    def test_a_measurement_that_runs_out_of_time_is_noop_and_only_warns_once(self):
        """主流程的時鐘一路傳到查詢:超過時限 → 無法判定(不開不關單);只留「無法取得」那一則警示,不再疊一則「接近時限」。"""
        gh = FakeGh({"2026-11-26": [{"id": 1}]}, {1: [job(130, workflow="Collect", run_id=1)]})

        def clock():                                                     # 32 天的執行列完之前是 0;之後(查 job 時)是 500
            return 500 if len([c for c in gh.calls if "/actions/runs?" in c]) >= 32 else 0
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = au.main([], env={"GH_REPO": "o/r"}, gh=gh, now=NOW, clock=clock)
        self.assertEqual((code, out.getvalue().splitlines()[0]), (0, "state=noop"))
        self.assertIn("超過時限 180 秒", out.getvalue())
        self.assertEqual(err.getvalue().count("::warning"), 1)
        self.assertIn("::warning title=無法取得 Actions 用量::", err.getvalue())

    def test_over_the_threshold_is_failing(self):
        gh = FakeGh({"2026-11-26": [{"id": 1}]}, {1: [job(60 * 2401, workflow="Collect", run_id=1, ago_hours=0)]})
        code, out, _ = self.run_main(gh)
        self.assertEqual((code, out.splitlines()[0], out.splitlines()[2]), (0, "state=failing", "level=near-budget"))
        gh = FakeGh({"2026-11-26": [{"id": 1}]}, {1: [job(60 * 3001, workflow="Collect", run_id=1, ago_hours=0)]})
        self.assertEqual(self.run_main(gh)[1].splitlines()[2], "level=over-budget")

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
        self.assertEqual(len(out.splitlines()), 3)

    def test_scheduled_rounds_measure_only_once_a_day_away_from_the_collections(self):
        """擁有者 2026-11-26 裁示:一天量一次、避開收集時段。排程的看門狗每 6 小時跑(00、06、12、18 點 41 分 UTC,常延遲幾分鐘),
        只有 18 點那一輪量;其他輪次回 noop、**不留警示**(不是異常)、一個請求都不發。"""
        env = {"GH_REPO": "o/r", "GITHUB_EVENT_NAME": "schedule"}
        for hour, measures in ((0, False), (6, False), (12, False), (17, False), (18, True), (19, True), (23, True)):
            with self.subTest(hour=hour):
                gh = FakeGh({"2026-11-26": [{"id": 1}]}, {1: [job(run_id=1)]})
                code, out, err = self.run_main(gh, env=env, now=NOW.replace(hour=hour, minute=45))
                self.assertEqual(code, 0)
                self.assertEqual(out.splitlines()[0] != "state=noop", measures)
                if not measures:
                    self.assertEqual((gh.calls, err), ([], ""))

    def test_manual_runs_always_measure_and_other_triggers_never_do(self):
        """手動觸發是人選的時間,一律量(本機執行沒有事件名稱,同樣量)。規則集定義檔變更的 push 與用量無關,
        而且可能落在收集時段,不量(獨立審查)。"""
        for event, measures in (("workflow_dispatch", True), ("", True), ("push", False), ("pull_request", False)):
            for hour in (6, 20):
                with self.subTest(event=event, hour=hour):
                    gh = FakeGh({"2026-11-26": [{"id": 1}]}, {1: [job(run_id=1)]})
                    _, out, err = self.run_main(gh, env={"GH_REPO": "o/r", "GITHUB_EVENT_NAME": event}, now=NOW.replace(hour=hour))
                    self.assertEqual(out.splitlines()[0], "state=healthy" if measures else "state=noop")
                    if not measures:
                        self.assertEqual((gh.calls, err), ([], ""))

    def test_it_does_not_start_when_the_quota_cannot_even_cover_the_listing(self):
        """權杖的額度全庫共用:量完至少要留 200 個給收集與告警。連列執行(32 個請求)都不夠就一個也不發。"""
        for remaining, starts in ((1000, True), (232, True), (231, False), (0, False)):
            with self.subTest(remaining=remaining):
                gh = FakeGh({"2026-11-26": [{"id": 1}]}, {1: [job(run_id=1)]}, remaining=remaining)
                _, out, err = self.run_main(gh)
                self.assertEqual(gh.calls != ["rate_limit"], starts)
                if not starts:
                    self.assertEqual(out.splitlines()[0], "state=noop")
                    self.assertIn("::warning", err)

    def test_it_stops_after_the_listing_when_the_jobs_would_eat_into_the_reserve(self):
        """列完執行就知道還要幾個請求(每個執行至少一個):不夠就不展開,不把額度燒到一半才失敗。訊息寫明需要與剩餘的數量。"""
        runs = {"2026-11-26": [{"id": n} for n in range(1, 301)]}          # 列表 32 天 + 當天多 2 頁 = 34 個請求;還要 300 個
        for remaining, measures in ((534, True), (533, False)):
            with self.subTest(remaining=remaining):
                gh = FakeGh(runs, {}, remaining=remaining)
                _, out, err = self.run_main(gh)
                self.assertEqual(out.splitlines()[0], "state=healthy" if measures else "state=noop")
                self.assertEqual(any("/jobs" in c for c in gh.calls), measures)
                if not measures:
                    self.assertIn("300", out)
                    self.assertIn("::warning", err)

    def test_an_unreadable_quota_is_noop(self):
        for reply in ("HTTP 500", {"resources": {}}, {"resources": {"core": {"limit": "x", "remaining": 5}}}, [],
                      {"resources": {"core": {"limit": 1000, "remaining": "many"}}}, {"resources": {"core": {"limit": 1000}}},
                      {"resources": {"core": {"limit": 0, "remaining": 0}}}, {"resources": {"core": {"limit": True, "remaining": True}}}):
            with self.subTest(reply=reply):
                gh = FakeGh({"2026-11-26": [{"id": 1}]}, {1: [job(run_id=1)]}, errors={"rate_limit": reply})
                _, out, err = self.run_main(gh)
                self.assertEqual(out.splitlines()[0], "state=noop")
                self.assertIn("::warning", err)
                self.assertNotIn("內部錯誤", out, "看不懂的回應要明確說看不懂,不是靠例外兜住")
                if isinstance(reply, str):
                    self.assertIn(reply, out, "查詢失敗的原因要帶出來")

    def test_the_current_run_id_from_the_environment_is_checked(self):
        gh = FakeGh({"2026-11-26": [{"id": 1}]}, {1: [job(run_id=1)]})
        self.assertEqual(self.run_main(gh, env={"GH_REPO": "o/r", "GITHUB_RUN_ID": "1"})[1].splitlines()[0], "state=healthy")
        self.assertEqual(self.run_main(gh, env={"GH_REPO": "o/r", "GITHUB_RUN_ID": "99"})[1].splitlines()[0], "state=noop")
        self.assertEqual(self.run_main(gh, env={"GH_REPO": "o/r", "GITHUB_RUN_ID": "abc"})[1].splitlines()[0], "state=healthy",
                         "不是數字(本機執行)就不檢查")

    def test_jobs_that_never_ran_are_reported_in_the_log_not_as_an_error(self):
        gh = FakeGh({"2026-11-26": [{"id": 1}]}, {1: [job(run_id=1), job(run_id=1, started_at=None, conclusion="cancelled")]})
        _, out, err = self.run_main(gh)
        self.assertEqual(out.splitlines()[0], "state=healthy")
        self.assertIn("沒有實際執行", err)
        self.assertNotIn("::warning", err)


if __name__ == "__main__":
    unittest.main()
