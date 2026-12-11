"""收集失敗告警的判定 collector/alert_state.py(M3 第 01 張;SPEC §11 `collector-failure`;AC-O04、AC-O06、AC-O07)。

判定是純函式:輸入是告警 job 從 `needs.*` 拿到的兩個 job 結果、各步驟的結果,以及提交腳本寫出的原因代碼、PR、分支。
不連網、不讀檔(INV-53)。預期取自 SPEC §11 的表與 §7.4 提交 job 的失敗出口,不是照實作抄的。
步驟代號與 collect.yml 的對應由 tests/test_collect_workflow.py 鎖住。
"""
import io
import unittest
from contextlib import redirect_stdout

from collector import alert_state

RUN = "https://github.com/o/r/actions/runs/77"
PR = "https://github.com/o/r/pull/9"
BRANCH = "intel/collect-77-1"
OK = {"tests": "success", "collect": "success", "upload": "success", "gate": "success", "guard": "success",
      "commit": "success"}


def decide(collect_job="success", commit_job="success", reason="", pr="", branch="", **steps):
    """`collect_job`、`commit_job` 是兩個 job 的結果;其餘關鍵字是步驟代號 → 步驟結果(沒給的都是 success)。"""
    return alert_state.decide(collect_job, commit_job, {**OK, **steps}, reason=reason, pr=pr, branch=branch, run_url=RUN)


class HealthyTest(unittest.TestCase):
    def test_both_jobs_succeeding_closes_the_alert(self):
        """AC-O07:恢復正常 → healthy(告警單由它關閉)。"""
        state, detail = decide()
        self.assertEqual(state, "healthy")
        self.assertIn(RUN, detail)

    def test_a_round_with_no_data_change_is_still_healthy(self):
        """沒有資料變更時提交腳本以 0 結束、不寫原因:仍是成功的一輪。"""
        self.assertEqual(decide(reason="", pr="", branch="")[0], "healthy")


class CollectFailureTest(unittest.TestCase):
    """AC-O04:收集 job 失敗 → 開單,註明失敗步驟與資料有沒有採到。"""

    def failing(self, **kw):
        state, detail = decide(collect_job="failure", commit_job="skipped", **kw)
        self.assertEqual(state, "failing")
        self.assertIn(RUN, detail)
        return detail

    def test_tests_failing_means_collection_never_started(self):
        detail = self.failing(tests="failure", collect="skipped", upload="skipped")
        self.assertIn("測試", detail)
        self.assertIn("沒有採到資料", detail)

    def test_collection_or_gate_failing_means_nothing_was_uploaded(self):
        detail = self.failing(collect="failure", upload="skipped")
        self.assertIn("收集中止或公開守門失敗", detail)
        self.assertIn("沒有採到資料", detail)

    def test_upload_failing_says_the_data_was_collected_but_lost(self):
        detail = self.failing(upload="failure")
        self.assertIn("上傳產物失敗", detail)
        self.assertNotIn("沒有採到資料", detail)

    def test_the_first_failed_step_is_the_one_named(self):
        detail = self.failing(tests="failure", collect="failure", upload="failure")
        self.assertIn("測試", detail)
        self.assertNotIn("上傳產物失敗", detail)

    def test_a_timed_out_job_is_a_failure_not_a_superseded_run(self):
        """AC-O06 的另一面:逾時的 job 結果是 cancelled,已在 runner 上跑過,要開單。"""
        state, detail = decide(collect_job="cancelled", commit_job="skipped", collect="cancelled", upload="skipped")
        self.assertEqual(state, "failing")
        self.assertIn("逾時或被取消", detail)
        self.assertIn("收集中止或公開守門失敗", detail)        # 被取消的那一步也要點名

    def test_a_failed_job_with_no_failed_step_still_alerts(self):
        detail = self.failing()
        self.assertIn("收集", detail)


class CommitFailureTest(unittest.TestCase):
    """AC-O04:提交 job 失敗 → 開單,註明原因與保留資料的 PR 或分支。"""

    def failing(self, **kw):
        state, detail = decide(commit_job=kw.pop("job", "failure"), **kw)
        self.assertEqual(state, "failing")
        self.assertIn(RUN, detail)
        return detail

    def test_the_gate_before_commit_failing_leaves_the_data_in_the_artifact(self):
        detail = self.failing(gate="failure", commit="skipped")
        self.assertIn("提交前的公開守門失敗", detail)
        self.assertIn("產物", detail)

    def test_the_archive_guard_stopping_the_commit_says_so(self):
        """M3 第 04 張:封存下限保護擋下時,告警單要說得出是這一步(不是「公開守門失敗」)。"""
        detail = self.failing(guard="failure", commit="skipped")
        self.assertIn("封存下限保護", detail)
        self.assertIn("產物", detail)
        self.assertNotIn("公開守門失敗", detail)

    def test_the_commit_steps_are_named_in_the_order_they_run(self):
        self.assertEqual(list(alert_state.COMMIT_STEPS), ["gate", "guard", "commit"])
        self.assertIn("公開守門失敗", self.failing(gate="failure", guard="skipped", commit="skipped"))

    def test_every_reason_the_script_writes_has_its_own_explanation(self):
        expected = {
            "config": "設定",
            "no-validation-run": "驗證執行沒有出現",
            "approve-failed": "無法核准",
            "validation-failed": "方法論驗證失敗",
            "validation-cancelled": "被較新的事件取消",
            "validation-unfinished": "沒有在時限內結束",
            "awaiting-approval": "等待核准",
            "exhausted:rebase": "對齊 main",
            "exhausted:push": "推送分支",
            "exhausted:pr-create": "開立 PR",
            "exhausted:merge-rejected": "合併被拒",
        }
        self.assertEqual(set(expected), set(alert_state.COMMIT_REASONS))
        seen = set()
        for reason, words in expected.items():
            with self.subTest(reason=reason):
                detail = self.failing(commit="failure", reason=reason, pr=PR, branch=BRANCH)
                self.assertIn(words, detail)
                seen.add(alert_state.COMMIT_REASONS[reason])
        self.assertEqual(len(seen), len(expected), "每個原因的說明都不同")

    def test_the_pr_and_branch_holding_the_data_are_named_with_the_merge_command(self):
        detail = self.failing(commit="failure", reason="validation-failed", pr=PR, branch=BRANCH)
        self.assertIn(PR, detail)
        self.assertIn(BRANCH, detail)
        self.assertIn(f"gh pr merge {PR} --squash", detail)

    def test_without_a_pr_only_the_branch_is_named(self):
        detail = self.failing(commit="failure", reason="exhausted:pr-create", pr="", branch=BRANCH)
        self.assertIn(BRANCH, detail)
        self.assertNotIn("gh pr merge", detail)

    def test_without_a_branch_nothing_is_claimed_to_be_kept(self):
        detail = self.failing(commit="failure", reason="config")
        self.assertNotIn("保留在", detail)

    def test_an_unknown_reason_is_shown_as_is(self):
        self.assertIn("something-new", self.failing(commit="failure", reason="something-new"))

    def test_a_failure_before_any_named_step_still_says_something(self):
        """簽出或下載產物失敗時,沒有步驟結果也沒有原因代碼:說明不得是空的。"""
        detail = self.failing(gate="skipped", commit="skipped")
        self.assertIn("前置步驟", detail)
        self.assertIn("產物", detail)

    def test_a_timed_out_commit_job_alerts(self):
        detail = self.failing(job="cancelled", commit="cancelled", branch=BRANCH)
        self.assertIn("逾時或被取消", detail)
        self.assertIn(BRANCH, detail)


class UnexpectedResultTest(unittest.TestCase):
    def test_collection_skipped_is_not_a_reason_to_open_or_close(self):
        """收集 job 只在 main 執行;被略過(其他分支手動觸發)時不開也不關。AC-O06:沒有真的跑的一輪不開失敗單。"""
        self.assertEqual(decide(collect_job="skipped", commit_job="skipped"), ("noop", ""))

    def test_commit_skipped_after_a_successful_collection_is_not_silently_healthy(self):
        state, detail = decide(commit_job="skipped", gate="skipped", commit="skipped")
        self.assertEqual(state, "failing")
        self.assertIn("「skipped」", detail)

    def test_a_result_value_never_seen_before_alerts(self):
        state, detail = decide(collect_job="neutral")
        self.assertEqual(state, "failing")
        self.assertIn("「neutral」", detail)
        state, detail = decide(commit_job="neutral")
        self.assertEqual(state, "failing")
        self.assertIn("「neutral」", detail)
        self.assertEqual(decide(commit_job="")[0], "failing")


class MainTest(unittest.TestCase):
    def run_main(self, env):
        out = io.StringIO()
        with redirect_stdout(out):
            code = alert_state.main(env)
        return code, dict(line.split("=", 1) for line in out.getvalue().splitlines())

    def test_output_is_two_single_lines_for_github_output(self):
        code, out = self.run_main({"COLLECT_RESULT": "success", "COMMIT_RESULT": "failure", "STEP_GATE": "success",
                                   "STEP_COMMIT": "failure", "REASON": "validation-failed\n", "PR": PR,
                                   "BRANCH": BRANCH, "RUN_URL": RUN})
        self.assertEqual(code, 0)
        self.assertEqual(out["state"], "failing")
        self.assertIn(PR, out["detail"])
        self.assertIn(RUN, out["detail"])
        self.assertIn("方法論驗證失敗", out["detail"])          # 值尾的換行不影響原因代碼的比對

    def test_the_step_results_are_read_from_the_environment(self):
        _, out = self.run_main({"COLLECT_RESULT": "success", "COMMIT_RESULT": "failure", "STEP_GATE": "failure",
                                "STEP_COMMIT": "skipped", "RUN_URL": RUN})
        self.assertIn("提交前的公開守門失敗", out["detail"])
        _, out = self.run_main({"COLLECT_RESULT": "failure", "COMMIT_RESULT": "skipped", "STEP_TESTS": "success",
                                "STEP_COLLECT": "success", "STEP_UPLOAD": "failure", "RUN_URL": RUN})
        self.assertIn("上傳產物失敗", out["detail"])
        self.assertEqual(set(out), {"state", "detail"})

    def test_a_newline_smuggled_in_a_value_cannot_add_an_output_line(self):
        _, out = self.run_main({"COLLECT_RESULT": "success", "COMMIT_RESULT": "failure", "STEP_COMMIT": "failure",
                                "REASON": "x\nstate=healthy", "RUN_URL": RUN})
        self.assertEqual(out["state"], "failing")
        self.assertEqual(set(out), {"state", "detail"})

    def test_missing_environment_alerts_rather_than_crashing(self):
        code, out = self.run_main({})
        self.assertEqual((code, out["state"]), (0, "failing"))


if __name__ == "__main__":
    unittest.main()
