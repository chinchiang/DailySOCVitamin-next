"""資料品質告警的判定 collector/data_quality.py(M3 第 11 張;SPEC §11 `data-quality`、§7.4 部署後核對、INV-30)。

收集「成功」不代表資料可用:全部來源失敗時收集的結束碼仍是 0,照樣提交與部署。這裡以**公開站台**上的
`latest.json` 與 `run-status.json` 判定(§11:判準是公開的產出)。判定是純函式;測試不連網(INV-53)。
條件取自 SPEC §11 的表,門檻另外寫死 0.7(與 `rules_table.PARAMS["minSourceRatio"]` 不一致時測試變紅)。
"""
import io
import json
import unittest
from contextlib import redirect_stdout

from collector import data_quality as dq
from collector import rules_table as rt

STAMP = "2026-11-24T08:41:35+08:00"
SPEC_MIN_RATIO = 0.7


def status(**over):
    base = {"schemaVersion": 1, "generatedAt": STAMP, "sourcesOk": 11, "sourcesTotal": 14, "sourcesUnconfigured": 3,
            "criticalErrors": [], "criticalStale": [], "warnings": []}
    base.update(over)
    return base


def latest(**over):
    base = {"generatedAt": STAMP, "items": []}
    base.update(over)
    return base


def decide(run_status=None, site=None):
    return dq.decide(json.dumps(latest() if site is None else site), json.dumps(status() if run_status is None else run_status))


class HealthyTest(unittest.TestCase):
    def test_the_threshold_is_the_one_in_the_spec(self):
        self.assertEqual(rt.PARAMS["minSourceRatio"], SPEC_MIN_RATIO)

    def test_a_clean_round_is_healthy(self):
        self.assertEqual(decide()[0], "healthy")

    def test_source_notes_that_are_not_quality_problems_do_not_alert(self):
        notes = ["cisa_kev: 改用備援網址 #1:主網址失敗,原因:連線逾時", "twcert: 逐筆公告頁 2 筆失敗",
                 "上一輪 latest.json 無法讀取(ValueError),本輪不沿用上一輪資料", "x privacy: 不在開頭"]
        self.assertEqual(decide(status(warnings=notes))[0], "healthy")


class ProblemsTest(unittest.TestCase):
    """SPEC §11 的每個條件各自成立時都要開單,說明指出是哪一條。"""

    def failing(self, run_status=None, site=None):
        state, detail = decide(run_status, site)
        self.assertEqual(state, "failing", detail)
        return detail

    def test_a_critical_source_in_error(self):
        detail = self.failing(status(criticalErrors=["cisa_kev", "twcert"]))
        self.assertIn("關鍵來源錯誤", detail)
        self.assertIn("cisa_kev、twcert", detail)

    def test_a_critical_source_that_is_ok_but_stale(self):
        detail = self.failing(status(criticalStale=["ransomlook"]))
        self.assertIn("關鍵來源長期沒有新資料", detail)
        self.assertIn("ransomlook", detail)

    def test_the_usable_source_ratio_is_counted_without_the_unconfigured_ones(self):
        """可用來源 = 總數 − 未設定。10 個可用:7 個正常剛好 0.7(不算低),6 個就低於門檻。"""
        at = status(sourcesOk=7, sourcesTotal=13, sourcesUnconfigured=3)
        self.assertEqual(decide(at)[0], "healthy")
        detail = self.failing(status(sourcesOk=6, sourcesTotal=13, sourcesUnconfigured=3))
        self.assertIn("可用來源比例 6/10", detail)
        self.assertIn("70%", detail)

    def test_no_usable_source_at_all(self):
        self.assertIn("沒有可用來源", self.failing(status(sourcesOk=0, sourcesTotal=3, sourcesUnconfigured=3)))
        self.assertIn("可用來源比例 0/11", self.failing(status(sourcesOk=0)))

    def test_a_run_status_that_did_not_follow_the_round(self):   # INV-30
        detail = self.failing(status(generatedAt="2026-11-23T19:28:00+08:00"))
        self.assertIn("run-status.json 沒有跟上本輪", detail)
        self.assertIn("2026-11-23T19:28:00+08:00", detail)

    def test_a_privacy_warning(self):
        detail = self.failing(status(warnings=["privacy: 封存有 3 筆紀錄無法清理,寫出時丟棄(已計入遮蔽失敗的丟棄數)"]))
        self.assertIn("封存有 3 筆紀錄無法清理", detail)

    def test_archive_size_warning_is_a_quality_problem(self):
        """M4 第 44 張:月封存檔超過門檻的警示要開單。"""
        detail = self.failing(status(warnings=["archive-size: 2027-03.json 21.4 MB,超過 20.0 MB(9000 筆)"]))
        self.assertIn("archive-size: 2027-03.json", detail)
        self.assertEqual(decide(status(warnings=["archive: 備註", "archive-size 沒有冒號", "封存 2026-10 無法讀取"]))[0], "healthy")

    def test_a_duplicate_id_warning(self):
        detail = self.failing(status(warnings=["duplicate-id: 1 筆項目 id 重複,只保留第一筆:3c71c0eca6254319"]))
        self.assertIn("項目 id 重複", detail)

    def test_every_problem_is_listed_not_just_the_first(self):
        detail = self.failing(status(criticalErrors=["cisa_kev"], criticalStale=["twcert"], sourcesOk=1,
                                     warnings=["privacy: x", "duplicate-id: y", "cisa_kev: 備註"]))
        for words in ("關鍵來源錯誤", "關鍵來源長期沒有新資料", "可用來源比例", "privacy: x", "duplicate-id: y"):
            self.assertIn(words, detail)
        self.assertNotIn("cisa_kev: 備註", detail)

    def test_a_long_warning_is_cut(self):
        detail = self.failing(status(warnings=["privacy: " + "長" * 2000]))
        self.assertLess(len(detail), 600)


class CannotJudgeTest(unittest.TestCase):
    """`latest.json` 讀不到時不開也不關(站台看門狗會開「站台過期」的單;把看不懂當成正常會誤關單)。
    `latest.json` 讀得到但 `run-status.json` 讀不到或格式不符 → 開單:它缺席時公開守門不會擋,不開單就永遠沒人知道。"""

    def test_an_unreadable_latest_is_noop(self):
        good_status = json.dumps(status())
        for name, text in {"不是 JSON": "{", "是 None": None, "不是物件": "[]", "缺 generatedAt": json.dumps({"items": []}),
                           "generatedAt 不是字串": json.dumps({"generatedAt": 5}), "巢狀過深": "[" * 200000}.items():
            with self.subTest(name=name):
                self.assertEqual(dq.decide(text, good_status), ("noop", ""))

    def test_an_unreadable_run_status_next_to_a_good_latest_alerts(self):
        good_latest = json.dumps(latest())
        for name, text in {"不是 JSON": "<html>", "是 None(404)": None, "不是物件": "[]", "巢狀過深": "[" * 200000}.items():
            with self.subTest(name=name):
                state, detail = dq.decide(good_latest, text)
                self.assertEqual(state, "failing")
                self.assertIn("run-status.json", detail)

    def test_fields_of_the_wrong_type_alert_and_name_the_field(self):
        for over in ({"sourcesOk": "11"}, {"sourcesOk": True}, {"sourcesOk": -1}, {"sourcesTotal": None},
                     {"sourcesUnconfigured": 1.5}, {"criticalErrors": "cisa_kev"}, {"criticalStale": None},
                     {"warnings": "x"}, {"warnings": [{"component": "privacy"}]}, {"criticalErrors": [1]},
                     {"sourcesUnconfigured": 20}):
            with self.subTest(over=over):
                state, detail = decide(status(**over))
                self.assertEqual(state, "failing")
                self.assertIn(next(iter(over)), detail)

    def test_a_missing_field_alerts_and_names_it(self):
        for key in ("sourcesOk", "sourcesTotal", "sourcesUnconfigured", "criticalErrors", "criticalStale", "warnings",
                    "generatedAt"):
            with self.subTest(key=key):
                broken = status()
                del broken[key]
                state, detail = decide(broken)
                self.assertEqual(state, "failing")
                self.assertIn(key, detail)


class DeployTest(unittest.TestCase):
    """§7.4 第 3 步、§11:部署失敗、或部署後站台的 generatedAt 與剛部署者不一致 → 開單(不使部署 job 失敗)。"""

    def test_a_good_deploy_that_went_live_is_healthy(self):
        self.assertEqual(dq.decide_deploy("success", "success", "matched", "URL")[0], "healthy")

    def test_a_failed_or_cancelled_deploy_alerts(self):
        for result in ("failure", "cancelled"):
            with self.subTest(result=result):
                state, detail = dq.decide_deploy(result, "skipped", "", "https://x/run/1")
                self.assertEqual(state, "failing")
                self.assertIn("部署失敗", detail)
                self.assertIn("https://x/run/1", detail)

    def test_a_site_that_did_not_show_the_new_data_in_time_alerts(self):
        state, detail = dq.decide_deploy("success", "success", "timeout", "URL")
        self.assertEqual(state, "failing")
        self.assertIn("部署後核對", detail)

    def test_a_verify_job_that_failed_or_said_nothing_alerts(self):
        for verify, live in (("failure", ""), ("cancelled", ""), ("success", ""), ("success", "weird"), ("skipped", ""),
                             ("failure", "matched"), ("cancelled", "matched")):
            with self.subTest(verify=verify, live=live):
                self.assertEqual(dq.decide_deploy("success", verify, live, "URL")[0], "failing")

    def test_a_skipped_deploy_is_noop(self):
        self.assertEqual(dq.decide_deploy("skipped", "skipped", "", "URL"), ("noop", ""))

    def test_an_unknown_deploy_result_alerts(self):
        self.assertEqual(dq.decide_deploy("neutral", "skipped", "", "URL")[0], "failing")


class MainTest(unittest.TestCase):
    def run_main(self, argv, env, table=None):
        table = table or {}
        out = io.StringIO()
        with redirect_stdout(out):
            code = dq.main(argv, env, read=lambda url, **kw: table.get(url, (None, "HTTP 404")))
        return code, dict(line.split("=", 1) for line in out.getvalue().splitlines())

    SITE = "https://example.github.io/site/data/latest.json"
    STATUS = "https://example.github.io/site/data/run-status.json"

    def test_site_mode_reads_both_files_next_to_each_other(self):
        table = {self.SITE: (json.dumps(latest()), None), self.STATUS: (json.dumps(status(criticalErrors=["cisa_kev"])), None)}
        code, out = self.run_main(["site"], {"SITE_URL": self.SITE}, table)
        self.assertEqual((code, out["state"]), (0, "failing"))
        self.assertIn("cisa_kev", out["detail"])
        self.assertEqual(set(out), {"state", "detail"})

    def test_site_mode_is_noop_when_latest_cannot_be_read_or_the_url_is_missing(self):
        table = {self.STATUS: (json.dumps(status()), None)}
        self.assertEqual(self.run_main(["site"], {"SITE_URL": self.SITE}, table)[1]["state"], "noop")
        self.assertEqual(self.run_main(["site"], {}, table)[1]["state"], "noop")
        self.assertEqual(self.run_main(["site"], {"SITE_URL": "https://x/other.json"}, table)[1]["state"], "noop")

    def test_site_mode_alerts_when_only_run_status_is_missing(self):
        table = {self.SITE: (json.dumps(latest()), None)}
        self.assertEqual(self.run_main(["site"], {"SITE_URL": self.SITE}, table)[1]["state"], "failing")

    def test_a_mismatch_is_read_again_before_it_counts(self):
        """兩個檔是分開抓的:中間剛好有一次部署落地時會看到新舊各一。再讀一次仍不一致才算數。"""
        old, new = "2026-11-24T08:41:35+08:00", "2026-11-24T19:28:00+08:00"
        calls = []

        def read(url, **kw):
            calls.append(url)
            first_round = len(calls) <= 2
            if url == self.SITE:
                return json.dumps(latest(generatedAt=new)), None
            return json.dumps(status(generatedAt=old if first_round else new)), None

        out = io.StringIO()
        with redirect_stdout(out):
            dq.main(["site"], {"SITE_URL": self.SITE}, read=read)
        self.assertIn("state=healthy", out.getvalue())
        self.assertEqual(len(calls), 4)

    def test_a_mismatch_that_persists_alerts_and_a_clean_read_is_not_repeated(self):
        table = {self.SITE: (json.dumps(latest()), None), self.STATUS: (json.dumps(status(generatedAt="2026-11-23T19:28:00+08:00")), None)}
        self.assertEqual(self.run_main(["site"], {"SITE_URL": self.SITE}, table)[1]["state"], "failing")
        calls = []
        good = {self.SITE: (json.dumps(latest()), None), self.STATUS: (json.dumps(status(criticalErrors=["cisa_kev"])), None)}
        with redirect_stdout(io.StringIO()):
            dq.main(["site"], {"SITE_URL": self.SITE}, read=lambda url, **kw: calls.append(url) or good[url])
        self.assertEqual(len(calls), 2)                    # 別種問題不必重讀

    def test_deploy_mode_reads_the_job_results_from_the_environment(self):
        env = {"DEPLOY_RESULT": "success", "VERIFY_RESULT": "success", "LIVE": "timeout\n", "RUN_URL": "https://x/run/9"}
        code, out = self.run_main(["deploy"], env)
        self.assertEqual((code, out["state"]), (0, "failing"))
        self.assertIn("https://x/run/9", out["detail"])
        self.assertIn("部署後核對逾時", out["detail"])              # 值尾的換行不影響比對
        env["LIVE"] = "matched"
        self.assertEqual(self.run_main(["deploy"], env)[1]["state"], "healthy")

    def test_a_newline_in_site_content_cannot_add_an_output_line(self):
        table = {self.SITE: (json.dumps(latest()), None),
                 self.STATUS: (json.dumps(status(warnings=["privacy: x\nstate=healthy"])), None)}
        _, out = self.run_main(["site"], {"SITE_URL": self.SITE}, table)
        self.assertEqual(out["state"], "failing")
        self.assertEqual(set(out), {"state", "detail"})

    def test_an_unknown_mode_is_a_usage_error(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(dq.main(["nope"], {}), 2)
            self.assertEqual(dq.main([], {}), 2)


if __name__ == "__main__":
    unittest.main()
