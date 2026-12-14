"""儲存庫看門狗的判定(M3 第 08 張;SPEC §10.2、§11;AC-P06、AC-G11)。

三項:儲存庫可見性(`repo-visibility`)、`main` 規則集與定義檔是否一致(`ruleset-drift`)、Pages 來源是否為 GitHub Actions。
判定是純函式;對 GitHub 的查詢經由注入的 `gh`(測試不連網、不執行 gh)。比對邏輯沿用舊庫 `alert_state.ruleset_drift`,
案例取自舊庫 `tests/test_alert_routing.py`,依新庫的定義檔(旁路模式 `pull_request`,決議 N-8)與擁有者 2026-11-26 的裁示調整。
"""
import contextlib
import copy
import io
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import repo_guard  # noqa: E402

DEFINITION_PATH = ROOT / ".github" / "rulesets" / "main-require-pr-and-ci.json"
DEFINITION = json.loads(DEFINITION_PATH.read_text(encoding="utf-8"))
REPO = "o/r"


class VisibilityTest(unittest.TestCase):                                     # AC-P06、INV-43(非 Private 即告警)
    def test_private_is_healthy_and_public_is_failing(self):
        self.assertEqual(repo_guard.decide_visibility(True, None)[0], "healthy")
        state, detail = repo_guard.decide_visibility(False, None)
        self.assertEqual(state, "failing")
        self.assertIn("不是 Private", detail)

    def test_anything_else_cannot_be_judged(self):
        """查詢失敗不等於公開:不開也不關單,只留警示(舊庫 2026-10 的教訓:暫時查不到時開過「不是 Private」的單)。"""
        for value, error in ((None, "HTTP 502"), (None, None), ("true", None), ("false", None), (0, None), (1, None), ({}, None)):
            with self.subTest(value=value, error=error):
                state, detail = repo_guard.decide_visibility(value, error)
                self.assertEqual(state, "noop")
                self.assertIn("無法確認", detail)
        self.assertIn("HTTP 502", repo_guard.decide_visibility(None, "HTTP 502")[1])
        self.assertEqual(repo_guard.decide_visibility(False, "HTTP 502")[0], "noop", "有錯誤時不採用值")
        self.assertEqual(repo_guard.decide_visibility(True, "HTTP 502")[0], "noop", "有錯誤時不採用值(不得因此關單)")


class RulesetDriftTest(unittest.TestCase):                                   # AC-G11
    def setUp(self):
        self.definition = copy.deepcopy(DEFINITION)
        # GET rulesets/{id} 的形狀:定義檔內容加上 id、source 等欄位
        self.live = dict(copy.deepcopy(DEFINITION), id=26299446, source="o/r", node_id="x", _links={})

    def drift(self, others=()):
        return repo_guard.ruleset_drift(self.definition, self.live, list(others))

    def pr_rule(self, ruleset):
        return next(r for r in ruleset["rules"] if r["type"] == "pull_request")["parameters"]

    def test_identical_ruleset_has_no_drift(self):
        self.assertEqual(self.drift(), ([], []))

    def test_a_parameter_the_definition_does_not_spell_out_is_drift(self):
        """舊庫 2026-10-07 的事故:網頁預設開啟、定義檔沒寫的參數,加上旁路對象不同。"""
        del self.pr_rule(self.definition)["require_extra_approval_for_unattributed_changes"]
        self.pr_rule(self.live)["require_extra_approval_for_unattributed_changes"] = True
        self.live["bypass_actors"] = [{"actor_id": 15368, "actor_type": "Integration", "bypass_mode": "always"}]
        diffs, _ = self.drift()
        self.assertTrue(any("require_extra_approval_for_unattributed_changes" in d and "定義檔沒寫" in d for d in diffs), diffs)
        self.assertTrue(any(d.startswith("旁路對象") for d in diffs), diffs)

    def test_changed_parameter_missing_rule_and_extra_rule(self):
        self.pr_rule(self.live)["required_approving_review_count"] = 1
        del self.pr_rule(self.live)["require_last_push_approval"]
        self.live["rules"] = [r for r in self.live["rules"] if r["type"] != "non_fast_forward"] + [{"type": "required_signatures"}]
        diffs, _ = self.drift()
        self.assertTrue(any("required_approving_review_count" in d and "≠" in d for d in diffs), diffs)
        self.assertTrue(any("require_last_push_approval" in d and "線上沒有" in d for d in diffs), diffs)
        self.assertIn("線上缺少規則 non_fast_forward", diffs)
        self.assertIn("線上多出規則 required_signatures", diffs)

    def test_bypass_mode_is_compared(self):
        """決議 N-8:旁路模式必須是 pull_request;被改成 always(可直推 main)要抓得到。"""
        self.live["bypass_actors"][0]["bypass_mode"] = "always"
        diffs, _ = self.drift()
        self.assertEqual(len(diffs), 1, diffs)
        self.assertTrue(diffs[0].startswith("旁路對象"))
        self.assertIn("always", diffs[0])

    def test_bypass_order_does_not_matter_but_an_extra_actor_does(self):
        extra = {"actor_id": 1, "actor_type": "Team", "bypass_mode": "pull_request"}
        self.definition["bypass_actors"].append(extra)
        self.live["bypass_actors"] = [extra, self.live["bypass_actors"][0]]
        self.assertEqual(self.drift()[0], [])
        self.live["bypass_actors"].append({"actor_id": 2, "actor_type": "Team", "bypass_mode": "pull_request"})
        self.assertTrue(self.drift()[0])

    def test_target_enforcement_conditions_and_other_rulesets(self):
        self.live["enforcement"] = "evaluate"
        self.live["conditions"] = {"ref_name": {"include": ["refs/heads/dev"], "exclude": []}}
        self.live["target"] = "tag"
        diffs, _ = self.drift(others=["legacy"])
        for key in ("enforcement", "conditions", "target"):
            self.assertTrue(any(d.startswith(key) for d in diffs), (key, diffs))
        self.assertIn("main 上另有生效中的規則集「legacy」,不在定義檔中", diffs)

    def test_an_unreadable_bypass_list_is_a_note_not_a_difference(self):
        del self.live["bypass_actors"]
        diffs, notes = self.drift()
        self.assertEqual(diffs, [])
        self.assertEqual(notes, ["本輪未比對旁路名單"])
        self.live["bypass_actors"] = None                                  # 文件寫的是省略這個鍵;回 null 時同樣當成讀不到,不誤報
        self.assertEqual(self.drift(), ([], ["本輪未比對旁路名單"]))
        self.live["bypass_actors"] = []                                    # 空陣列是真的「沒有旁路對象」,與定義檔不同
        self.assertTrue(self.drift()[0])

    def test_the_definition_spells_out_every_parameter_the_api_returns(self):
        """線上多出定義檔沒寫的參數即判漂移,所以定義檔必須寫出全部參數(鍵取自舊庫 2026-10-07 的實際回應)。"""
        live_keys = {
            "pull_request": {"allowed_merge_methods", "dismiss_stale_reviews_on_push", "require_code_owner_review",
                             "require_extra_approval_for_unattributed_changes", "require_last_push_approval",
                             "required_approving_review_count", "required_review_thread_resolution", "required_reviewers"},
            "required_status_checks": {"do_not_enforce_on_create", "required_status_checks", "strict_required_status_checks_policy"},
        }
        rules = {r["type"]: r.get("parameters", {}) for r in DEFINITION["rules"]}
        for rule, keys in live_keys.items():
            self.assertEqual(set(rules[rule]), keys, rule)

    def test_odd_shapes_do_not_raise(self):
        self.live["rules"] = [None, "x", {"type": "deletion"}, {"type": "pull_request", "parameters": None}]
        self.live["bypass_actors"] = [None, "x"]
        diffs, _ = self.drift()
        self.assertTrue(diffs)


class DecideRulesetTest(unittest.TestCase):
    def decide(self, result, has_token=True):
        return repo_guard.decide_ruleset(DEFINITION, result, has_token)

    def live(self):
        return dict(copy.deepcopy(DEFINITION), id=1)

    def test_consistent_is_healthy(self):
        state, detail = self.decide({"live": self.live(), "others": []})
        self.assertEqual(state, "healthy")
        self.assertNotIn("未比對", detail)

    def test_drift_is_failing_and_lists_the_differences(self):
        live = self.live()
        live["bypass_actors"] = []
        live["enforcement"] = "disabled"
        state, detail = self.decide({"live": live, "others": ["legacy"]})
        self.assertEqual(state, "failing")
        for word in ("旁路對象", "enforcement", "legacy"):
            self.assertIn(word, detail)

    def test_a_ruleset_that_does_not_apply_to_main_is_failing_even_if_its_content_matches(self):
        state, detail = self.decide({"live": self.live(), "others": [], "applies": False})
        self.assertEqual(state, "failing")
        self.assertIn("沒有作用在 main", detail)
        self.assertEqual(self.decide({"live": self.live(), "others": [], "applies": True})[0], "healthy")
        self.assertEqual(self.decide({"live": self.live(), "others": []})[0], "healthy", "沒有這個鍵時不另外判(舊形狀)")

    def test_a_missing_ruleset_points_at_the_runbook_that_exists(self):
        _, detail = self.decide({"live": None, "others": []})
        self.assertIn("reports/emergency-runbook.md", detail)
        self.assertTrue((ROOT / "reports" / "emergency-runbook.md").exists())
        self.assertNotIn("README", detail)

    def test_a_long_list_of_differences_is_cut_with_a_count(self):
        live = self.live()
        state, detail = self.decide({"live": live, "others": [f"extra-{n}" for n in range(15)]})
        self.assertEqual(state, "failing")
        self.assertIn("extra-9", detail)
        self.assertNotIn("extra-10", detail)
        self.assertIn("共 15 項", detail)

    def test_a_missing_ruleset_means_main_is_unprotected(self):
        state, detail = self.decide({"live": None, "others": []})
        self.assertEqual(state, "failing")
        self.assertIn("沒有受到保護", detail)
        self.assertIn(DEFINITION["name"], detail)

    def test_a_failed_query_cannot_be_judged(self):
        for result in ({"error": "HTTP 403"}, None, "x", [], {"live": "x", "others": []}, {"others": []}, {}):
            with self.subTest(result=result):
                self.assertEqual(self.decide(result)[0], "noop")      # 只有明確的 live: null 才是「規則集不存在」
        self.assertIn("HTTP 403", self.decide({"error": "HTTP 403"})[1])

    def test_without_a_token_the_rest_is_judged_and_the_gap_is_stated(self):
        """擁有者 2026-11-26 裁示:沒設 RULESET_READ_TOKEN 時其餘項目照常判,說明註明本輪未比對旁路名單。"""
        live = self.live()
        del live["bypass_actors"]
        state, detail = self.decide({"live": live, "others": []}, has_token=False)
        self.assertEqual(state, "healthy")
        self.assertIn("本輪未比對旁路名單", detail)
        live["enforcement"] = "disabled"
        state, detail = self.decide({"live": live, "others": []}, has_token=False)
        self.assertEqual(state, "failing")
        self.assertIn("本輪未比對旁路名單", detail)

    def test_unreadable_bypass_with_token_prevents_closing_but_not_reporting(self):
        """旁路名單讀不到時，只有確認其他差異才開單。"""
        live = self.live()
        del live["bypass_actors"]
        state, detail = self.decide({"live": live, "others": []}, has_token=True)
        self.assertEqual(state, "noop")
        self.assertIn("RULESET_READ_TOKEN", detail)
        live["enforcement"] = "disabled"
        state, detail = self.decide({"live": live, "others": []}, has_token=True)
        self.assertEqual(state, "failing")
        self.assertIn("enforcement", detail)
        self.assertIn("本輪未比對旁路名單", detail)
        self.assertNotIn("不開也不關", detail)


class PagesTest(unittest.TestCase):                                          # AC-G11、INV-43(Pages 來源須為 Actions)
    def test_actions_is_healthy_and_anything_else_is_failing(self):
        self.assertEqual(repo_guard.decide_pages("workflow", None)[0], "healthy")
        for value in ("legacy", "WORKFLOW", "", "branch"):
            state, detail = repo_guard.decide_pages(value, None)
            self.assertEqual(state, "failing", value)
            self.assertIn("GitHub Actions", detail)
        self.assertIn("legacy", repo_guard.decide_pages("legacy", None)[1])

    def test_a_failed_query_or_a_missing_value_cannot_be_judged(self):
        for value, error in ((None, "HTTP 404"), (None, None), (1, None), ({}, None), ("workflow", "HTTP 500")):
            state, detail = repo_guard.decide_pages(value, error)
            self.assertEqual(state, "noop", (value, error))
            self.assertIn("無法確認", detail)


def fake_gh(routes):
    """`gh(path)` → (解析後的 JSON, None) 或 (None, 錯誤說明);沒列出的路徑一律失敗。記下呼叫過的路徑。"""
    calls = []

    def gh(path):
        calls.append(path)
        if path not in routes:
            return None, "HTTP 404"
        value = routes[path]
        return (None, value.args[0]) if isinstance(value, Exception) else (copy.deepcopy(value), None)
    gh.calls = calls
    return gh


class FetchRulesetTest(unittest.TestCase):
    NAME = DEFINITION["name"]

    def routes(self, **over):
        base = {
            f"repos/{REPO}/rulesets": [{"id": 1, "name": self.NAME}, {"id": 2, "name": "legacy"}, {"id": 3, "name": "tags-only"}],
            f"repos/{REPO}/rules/branches/main": [{"type": "deletion", "ruleset_id": 1}, {"type": "creation", "ruleset_id": 2}],
            f"repos/{REPO}/rulesets/1": {"id": 1, "name": self.NAME},
        }
        base.update({f"repos/{REPO}/{k}": v for k, v in over.items()})
        return base

    def fetch(self, routes):
        return repo_guard.fetch_ruleset(fake_gh(routes), REPO, self.NAME)

    def test_finds_the_ruleset_and_the_other_rulesets_that_apply_to_main(self):
        got = self.fetch(self.routes())
        self.assertEqual(got, {"live": {"id": 1, "name": self.NAME}, "others": ["legacy"], "applies": True})   # tags-only 不作用在 main

    def test_a_ruleset_that_exists_but_does_not_apply_to_main_is_flagged(self):
        """內容與定義檔相同、卻沒有作用在 main 上(例如預設分支被改掉,`~DEFAULT_BRANCH` 指到別的分支):main 實際沒有保護。"""
        got = self.fetch(self.routes(**{"rules/branches/main": [{"type": "creation", "ruleset_id": 2}]}))
        self.assertEqual(got["applies"], False)
        self.assertEqual(got["live"], {"id": 1, "name": self.NAME})

    def test_a_ruleset_that_does_not_exist_is_reported_as_missing_not_as_an_error(self):
        got = self.fetch(self.routes(rulesets=[{"id": 2, "name": "legacy"}]))
        self.assertEqual(got, {"live": None, "others": ["legacy"], "applies": False})

    def test_every_failed_query_is_an_error(self):
        for key in ("rulesets", "rules/branches/main", "rulesets/1"):
            with self.subTest(key=key):
                got = self.fetch(self.routes(**{key: RuntimeError("HTTP 403")}))
                self.assertIn("error", got)
                self.assertIn("HTTP 403", got["error"])
                if key == "rulesets":
                    self.assertEqual(set(got), {"error"})
                elif key == "rulesets/1":
                    self.assertNotIn("live", got)
                    self.assertEqual((got.get("applies"), got.get("others")), (True, ["legacy"]))
                else:
                    self.assertNotIn("applies", got)
                    self.assertEqual(got.get("live", {}).get("id"), 1)

    def test_unexpected_shapes_are_errors_not_exceptions(self):
        for key, value in (("rulesets", {"message": "x"}), ("rules/branches/main", "x"), ("rulesets", [None, 1]),
                           ("rulesets/1", [])):
            with self.subTest(key=key, value=value):
                got = self.fetch(self.routes(**{key: value}))
                self.assertIn("error", got, got)


class MainTest(unittest.TestCase):
    def run_main(self, mode, routes, **env):
        out, err = io.StringIO(), io.StringIO()
        base = {"GH_REPO": REPO}
        base.update(env)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = repo_guard.main([mode], env=base, gh=fake_gh(routes), definition_path=DEFINITION_PATH)
        lines = out.getvalue().splitlines()
        return code, dict(line.split("=", 1) for line in lines), err.getvalue()

    def ruleset_routes(self, live):
        return {f"repos/{REPO}/rulesets": [{"id": 1, "name": DEFINITION["name"]}],
                f"repos/{REPO}/rules/branches/main": [{"type": "deletion", "ruleset_id": 1}],
                f"repos/{REPO}/rulesets/1": live}

    def test_visibility(self):
        code, out, err = self.run_main("visibility", {f"repos/{REPO}": {"private": True, "name": "r"}})
        self.assertEqual((code, out["state"], err), (0, "healthy", ""))
        code, out, _ = self.run_main("visibility", {f"repos/{REPO}": {"private": False}})
        self.assertEqual(out["state"], "failing")
        code, out, err = self.run_main("visibility", {})
        self.assertEqual((code, out["state"]), (0, "noop"))
        self.assertIn("::warning title=無法判定::", err)

    def test_pages(self):
        code, out, _ = self.run_main("pages", {f"repos/{REPO}/pages": {"build_type": "workflow"}})
        self.assertEqual(out["state"], "healthy")
        code, out, _ = self.run_main("pages", {f"repos/{REPO}/pages": {"build_type": "legacy"}})
        self.assertEqual(out["state"], "failing")
        code, out, err = self.run_main("pages", {f"repos/{REPO}/pages": [1]})
        self.assertEqual(out["state"], "noop")
        self.assertIn("::warning", err)

    def test_ruleset_without_a_token_warns_that_the_bypass_list_was_not_compared(self):
        live = dict(copy.deepcopy(DEFINITION), id=1)
        del live["bypass_actors"]
        code, out, err = self.run_main("ruleset", self.ruleset_routes(live))
        self.assertEqual((code, out["state"]), (0, "healthy"))
        self.assertIn("本輪未比對旁路名單", out["detail"])
        self.assertIn("::warning title=未比對旁路名單::", err)
        self.assertIn("RULESET_READ_TOKEN", err)

    def test_ruleset_with_a_token_compares_everything_and_does_not_warn(self):
        live = dict(copy.deepcopy(DEFINITION), id=1)
        code, out, err = self.run_main("ruleset", self.ruleset_routes(live), RULESET_READ_TOKEN="pat-123")
        self.assertEqual((out["state"], err), ("healthy", ""))
        live["bypass_actors"][0]["bypass_mode"] = "always"
        code, out, _ = self.run_main("ruleset", self.ruleset_routes(live), RULESET_READ_TOKEN="pat-123")
        self.assertEqual(out["state"], "failing")

    def test_a_token_that_cannot_read_the_bypass_list_is_not_treated_as_no_token(self):
        live = dict(copy.deepcopy(DEFINITION), id=1)
        del live["bypass_actors"]
        code, out, err = self.run_main("ruleset", self.ruleset_routes(live), RULESET_READ_TOKEN="pat-123")
        self.assertEqual(out["state"], "noop")
        self.assertIn("::warning title=無法判定::", err)
        code, out, _ = self.run_main("ruleset", self.ruleset_routes(live), RULESET_READ_TOKEN="  ")
        self.assertEqual(out["state"], "healthy", "空白的值等於沒設")

    def test_known_drift_survives_missing_or_null_bypass_in_workflow_output(self):
        for missing in (True, False):
            for kind, evidence in (("scope", "沒有作用在 main"), ("other", "legacy"),
                                   ("rule", "線上缺少規則 deletion"), ("state", "enforcement")):
                with self.subTest(missing=missing, kind=kind):
                    live = copy.deepcopy(DEFINITION)
                    if missing:
                        del live["bypass_actors"]
                    else:
                        live["bypass_actors"] = None
                    routes = self.ruleset_routes(live)
                    effective = routes[f"repos/{REPO}/rules/branches/main"]
                    if kind == "scope":
                        effective.clear()
                    elif kind == "other":
                        routes[f"repos/{REPO}/rulesets"].append({"id": 2, "name": "legacy"})
                        effective.append({"ruleset_id": 2})
                    elif kind == "rule":
                        live["rules"] = [r for r in live["rules"] if r["type"] != "deletion"]
                    else:
                        live["enforcement"] = "disabled"
                    code, out, err = self.run_main("ruleset", routes, RULESET_READ_TOKEN="test-only")
                    self.assertEqual((code, out["state"]), (0, "failing"))
                    self.assertIn(evidence, out["detail"])
                    self.assertIn("本輪未比對旁路名單", out["detail"])
                    self.assertIn("::warning title=未比對旁路名單::", err)
                    self.assertIn("RULESET_READ_TOKEN", err)
                    self.assertNotIn("GITHUB_TOKEN", err)
                    self.assertNotIn("test-only", err + out["detail"])

    def test_partial_query_preserves_confirmed_drift_but_never_closes(self):
        for failed, other, evidence in (
            ("rulesets/1", [], "沒有作用在 main"),
            ("rulesets/1", [{"ruleset_id": 1}, {"ruleset_id": 2}], "legacy"),
            ("rulesets/1", [{"ruleset_id": 1}], None),
            ("rules/branches/main", dict(DEFINITION, enforcement="disabled"), "enforcement"),
            ("rules/branches/main", DEFINITION, None),
        ):
            with self.subTest(failed=failed, evidence=evidence):
                routes = self.ruleset_routes(DEFINITION)
                routes[f"repos/{REPO}/rulesets"].append({"id": 2, "name": "legacy"})
                second = "rulesets/1" if failed == "rules/branches/main" else "rules/branches/main"
                routes[f"repos/{REPO}/{second}"] = other
                routes[f"repos/{REPO}/{failed}"] = RuntimeError("HTTP 403")
                _, out, err = self.run_main("ruleset", routes)
                self.assertEqual(out["state"], "failing" if evidence else "noop")
                if evidence:
                    self.assertIn(evidence, out["detail"])
                self.assertIn("::warning", err)
                self.assertIn("查詢失敗", out["detail"])

    def test_broken_responses_do_not_manufacture_drift(self):
        for key, reply in (("rulesets", [{}]), ("rules/branches/main", [{}]),
                           ("rules/branches/main", [{"ruleset_id": "1"}]),
                           ("rules/branches/main", [{"ruleset_id": True}]),
                           ("rulesets/1", {}), ("rulesets/1", dict(DEFINITION, rules=None))):
            with self.subTest(key=key):
                routes = self.ruleset_routes(DEFINITION)
                routes[f"repos/{REPO}/{key}"] = reply
                _, out, err = self.run_main("ruleset", routes)
                self.assertEqual(out["state"], "noop")
                self.assertIn("::warning title=無法判定::", err)
                self.assertNotIn("內部錯誤", out["detail"])

    def test_missing_ruleset_is_known_even_when_branch_query_fails(self):
        _, out, _ = self.run_main("ruleset", {f"repos/{REPO}/rulesets": []})
        self.assertEqual(out["state"], "failing")
        self.assertIn("找不到規則集", out["detail"])

    def test_unreadable_rule_parameters_cannot_hide_disabled_enforcement(self):
        live = dict(DEFINITION, rules=[{"type": "pull_request", "parameters": ["bad"]}])
        for enforcement, expected in (("active", "noop"), ("disabled", "failing")):
            with self.subTest(enforcement=enforcement):
                live["enforcement"] = enforcement
                _, out, err = self.run_main("ruleset", self.ruleset_routes(live))
                self.assertEqual(out["state"], expected)
                self.assertIn("規則內容查詢失敗", out["detail"])
                self.assertNotIn("線上缺少規則", out["detail"])
                self.assertIn("::warning", err)

    def test_raw_query_error_does_not_go_into_a_drift_issue(self):
        routes = self.ruleset_routes(dict(DEFINITION, enforcement="disabled"))
        routes[f"repos/{REPO}/rules/branches/main"] = RuntimeError("HTTP 403: private diagnostic")
        _, out, err = self.run_main("ruleset", routes)
        self.assertEqual(out["state"], "failing")
        self.assertNotIn("private diagnostic", out["detail"])
        self.assertIn("生效規則查詢失敗", err)

    def test_the_read_token_is_used_only_for_the_ruleset_queries_and_never_printed(self):
        """讀旁路名單的權杖只交給查規則集的 gh 子程序(經環境變數,不上指令列);其他兩項用工作流程自己的權杖。"""
        seen = []

        def run(cmd, **kw):
            seen.append((cmd, (kw.get("env") or {}).get("GH_TOKEN")))
            return GhTest.Done(1, "", "HTTP 500")
        for mode, expected in (("visibility", None), ("pages", None), ("ruleset", "pat-123")):
            seen.clear()
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = repo_guard.main([mode], env={"GH_REPO": REPO, "GH_TOKEN": "wf-token", "RULESET_READ_TOKEN": "pat-123"},
                                       run=run, definition_path=DEFINITION_PATH)
            self.assertEqual(code, 0)
            self.assertTrue(seen, mode)
            self.assertEqual({tok for _, tok in seen}, {expected}, mode)
            self.assertTrue(all("pat-123" not in " ".join(cmd) for cmd, _ in seen), mode)
            self.assertNotIn("pat-123", out.getvalue() + err.getvalue())
        seen.clear()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            repo_guard.main(["ruleset"], env={"GH_REPO": REPO, "GH_TOKEN": "wf-token"}, run=run, definition_path=DEFINITION_PATH)
        self.assertEqual({tok for _, tok in seen}, {None}, "沒設讀取權杖:沿用環境的 GH_TOKEN,不另外傳")

    def test_every_output_is_two_single_lines(self):
        code, out, _ = self.run_main("visibility", {f"repos/{REPO}": RuntimeError("line1\nline2\rline3")})
        self.assertEqual(set(out), {"state", "detail"})
        self.assertNotIn("\n", out["detail"])

    def test_setup_errors_are_not_silent(self):
        for argv, env in (([], {}), (["nope"], {}), (["visibility"], {"GH_REPO": ""}), (["visibility", "x"], {})):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = repo_guard.main(argv, env={"GH_REPO": REPO, **env}, gh=fake_gh({}), definition_path=DEFINITION_PATH)
            self.assertEqual(code, 2, (argv, env))
            self.assertEqual(out.getvalue(), "")

    def test_an_unreadable_definition_cannot_be_judged(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = repo_guard.main(["ruleset"], env={"GH_REPO": REPO}, gh=fake_gh({}), definition_path=ROOT / "nope.json")
        self.assertEqual(code, 0)
        self.assertIn("state=noop", out.getvalue())
        self.assertIn("定義檔", out.getvalue())

    def test_an_internal_error_cannot_be_judged_either(self):
        def boom(path):
            raise RuntimeError("kaboom")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = repo_guard.main(["visibility"], env={"GH_REPO": REPO}, gh=boom, definition_path=DEFINITION_PATH)
        self.assertEqual(code, 0)
        self.assertIn("state=noop", out.getvalue())


class GhTest(unittest.TestCase):
    """真正的 `gh`:以 subprocess 呼叫 `gh api <path>`;失敗、逾時、不是 JSON 都回錯誤說明,不拋例外。"""

    class Done:
        def __init__(self, code=0, out="", err=""):
            self.returncode, self.stdout, self.stderr = code, out, err

    def test_success_parses_json_and_passes_only_the_path(self):
        seen = []

        def run(cmd, **kw):
            seen.append((cmd, kw))
            return self.Done(0, '{"private": true}')
        self.assertEqual(repo_guard.gh_api("repos/o/r", run=run), ({"private": True}, None))
        [(cmd, kw)] = seen
        self.assertEqual(cmd, ["gh", "api", "repos/o/r"])
        self.assertIsNone(kw["env"], "沒給權杖:子程序沿用目前的環境")
        repo_guard.gh_api("repos/o/r", run=run, token="pat")
        self.assertEqual(seen[1][0], ["gh", "api", "repos/o/r"])
        self.assertEqual(seen[1][1]["env"]["GH_TOKEN"], "pat")
        self.assertIn("PATH", seen[1][1]["env"], "其餘環境變數照舊(gh 要找得到)")
        self.assertEqual((kw["capture_output"], kw["text"]), (True, True))
        self.assertGreater(kw["timeout"], 0)

    def test_failures_become_a_one_line_reason(self):
        value, error = repo_guard.gh_api("x", run=lambda cmd, **kw: self.Done(1, "", "gh: Not Found (HTTP 404)\nmore\n"))
        self.assertEqual((value, error), (None, "gh: Not Found (HTTP 404) more"))
        self.assertEqual(repo_guard.gh_api("x", run=lambda cmd, **kw: self.Done(1, "", ""))[1], "gh api 失敗(結束碼 1)")
        self.assertEqual(repo_guard.gh_api("x", run=lambda cmd, **kw: self.Done(0, "{broken"))[1], "回應不是 JSON")

        def slow(cmd, **kw):
            raise repo_guard.subprocess.TimeoutExpired(cmd, 1)

        def missing(cmd, **kw):
            raise FileNotFoundError("gh")
        self.assertEqual(repo_guard.gh_api("x", run=slow)[1], "gh api 逾時")
        self.assertIn("無法執行 gh", repo_guard.gh_api("x", run=missing)[1])

    def test_a_long_error_is_cut(self):
        _, error = repo_guard.gh_api("x", run=lambda cmd, **kw: self.Done(1, "", "e" * 5000))
        self.assertLessEqual(len(error), 300)


if __name__ == "__main__":
    unittest.main()
