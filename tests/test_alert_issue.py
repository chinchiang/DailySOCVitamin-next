"""告警單的開、更新與關閉 tools/alert_issue.sh(M3 第 01 張;SPEC §11;AC-O04、AC-O07)。

用假的 `gh` 實際執行腳本(見 test_merge_tools.FAKE_GH),不碰 GitHub(INV-53)。
預期取自 SPEC §11:「開單時恢復即自動關閉;一律指派給 `ALERT_ASSIGNEE`(預設儲存庫擁有者),指派失敗仍開單」。
"""
import json
import re
import subprocess
import unittest
from pathlib import Path

from test_merge_tools import ScriptCase

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "alert_issue.sh"
LABEL = "collector-failure"
# 兩種告警共用標籤 collector-failure(SPEC §11 的表),以標題分辨;各自只開關自己的單(M3 第 02 張)
TITLE = "排程收集失敗:儀表板資料未更新"
STALE = "site-stale"
STALE_TITLE = "公開站台資料過期:超過門檻沒有新資料"


def rows(*pairs):
    """假 gh 的 `issue list` 輸出:每列「編號<TAB>標題」。"""
    return "\n".join(f"{n}\t{title}" for n, title in pairs)
DETAIL = "排程收集失敗:https://github.com/o/r/actions/runs/77。資料 PR 的方法論驗證失敗"


class AlertIssueCase(ScriptCase):
    def rules(self, *, open_issues="", list_code=0, create_codes=(0,), label_code=0, edit_code=0, view="", view_code=0):
        self.gh_rules([
            {"re": r"^label create", "code": label_code},
            {"re": r"^issue view", "out": view, "code": view_code},
            {"re": r"^issue list", "out": open_issues, "code": list_code},
            {"re": r"^issue create", "codes": list(create_codes)},
            {"re": r"^issue comment", "out": ""},
            {"re": r"^issue edit", "code": edit_code},
            {"re": r"^issue close", "out": ""},
        ])

    def run_script(self, state, detail=DETAIL, label=LABEL, **env):
        base = {"GH_TOKEN": "t", "GH_REPO": "o/r", "ASSIGNEE": "owner"}
        base.update(env)
        full = self.env(**{k: v for k, v in base.items() if v is not None})
        for k in [k for k, v in base.items() if v is None]:
            full.pop(k, None)
        r = subprocess.run(["bash", str(SCRIPT), label, state, detail], env=full, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def calls(self, prefix):
        return [c for c in self.gh_calls() if c.startswith("gh " + prefix)]


class FailingTest(AlertIssueCase):
    def test_with_no_open_issue_one_is_opened_and_assigned(self):
        """AC-O04。"""
        self.rules()
        code, out = self.run_script("failing")
        self.assertEqual(code, 0, out)
        [create] = self.calls("issue create")
        self.assertIn("--assignee owner", create)
        self.assertIn(f"--label {LABEL}", create)
        self.assertIn(DETAIL, create)
        self.assertEqual(self.calls("issue comment"), [])

    def test_the_issue_list_is_asked_for_open_issues_with_this_label_only(self):
        self.rules()
        self.run_script("failing")
        [listing] = self.calls("issue list")
        self.assertIn(f"--label {LABEL}", listing)
        self.assertIn("--state open", listing)

    def test_when_assigning_fails_the_issue_is_still_opened(self):
        """SPEC §11:指派失敗仍開單。"""
        self.rules(create_codes=(1, 0))
        code, out = self.run_script("failing")
        self.assertEqual(code, 0, out)
        first, second = self.calls("issue create")
        self.assertIn("--assignee", first)
        self.assertNotIn("--assignee", second)
        self.assertIn(DETAIL, second)

    def test_when_the_issue_cannot_be_opened_at_all_the_script_fails(self):
        self.rules(create_codes=(1, 1))
        code, out = self.run_script("failing")
        self.assertEqual(code, 1, out)
        self.assertIn("::error", out)

    def test_with_an_open_issue_a_comment_is_added_instead_of_a_second_issue(self):
        self.rules(open_issues=rows((12, TITLE)))
        code, out = self.run_script("failing")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls("issue create"), [])
        [comment] = self.calls("issue comment")
        self.assertIn("issue comment 12", comment)
        self.assertIn(DETAIL, comment)
        self.assertEqual(self.calls("issue close"), [])

    def test_with_several_open_issues_only_the_first_gets_the_comment(self):
        self.rules(open_issues=rows((12, TITLE), (15, TITLE)))
        self.run_script("failing")
        [comment] = self.calls("issue comment")
        self.assertIn("issue comment 12", comment)

    def test_a_failed_reassign_does_not_stop_the_comment(self):
        self.rules(open_issues=rows((12, TITLE)), edit_code=1)
        code, out = self.run_script("failing")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.calls("issue comment")), 1)
        self.assertEqual(len(self.calls("issue edit")), 1)

    def test_a_label_that_already_exists_does_not_stop_the_issue(self):
        self.rules(label_code=1)
        code, out = self.run_script("failing")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.calls("label create")), 1)
        self.assertEqual(len(self.calls("issue create")), 1)

    def test_without_an_assignee_the_issue_is_opened_unassigned(self):
        self.rules()
        code, out = self.run_script("failing", ASSIGNEE="")
        self.assertEqual(code, 0, out)
        [create] = self.calls("issue create")
        self.assertNotIn("--assignee", create)


class HealthyTest(AlertIssueCase):
    def test_every_open_issue_with_the_label_gets_a_comment_and_is_closed(self):
        """AC-O07。"""
        self.rules(open_issues=rows((12, TITLE), (15, TITLE)))
        code, out = self.run_script("healthy", "收集恢復正常:https://github.com/o/r/actions/runs/78")
        self.assertEqual(code, 0, out)
        self.assertEqual([c.split()[3] for c in self.calls("issue comment")], ["12", "15"])
        self.assertEqual([c.split()[3] for c in self.calls("issue close")], ["12", "15"])
        self.assertIn("收集恢復正常", self.calls("issue comment")[0])
        self.assertEqual(self.calls("issue create"), [])

    def test_with_nothing_open_nothing_is_written(self):
        self.rules()
        code, out = self.run_script("healthy", "收集恢復正常")
        self.assertEqual(code, 0, out)
        self.assertEqual([c.split()[1:3] for c in self.gh_calls()], [["issue", "list"]])


class OtherStatesTest(AlertIssueCase):
    def test_noop_calls_nothing(self):
        self.rules()
        code, out = self.run_script("noop", "")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.gh_calls(), [])

    def test_an_unknown_state_or_label_is_a_usage_error(self):
        self.rules()
        for args in (("maybe", DETAIL, LABEL), ("failing", DETAIL, "no-such-label"), ("failing", "", LABEL)):
            with self.subTest(args=args):
                code, out = self.run_script(*args)
                self.assertEqual(code, 2, out)
        self.assertEqual(self.gh_calls(), [])

    def test_when_the_open_issues_cannot_be_listed_the_script_fails_without_writing(self):
        """查不到現況時不得開第二張單,也不得當成沒有單。"""
        self.rules(list_code=1)
        for state in ("failing", "healthy"):
            with self.subTest(state=state):
                code, out = self.run_script(state)
                self.assertEqual(code, 1, out)
        self.assertEqual(self.calls("issue create") + self.calls("issue comment") + self.calls("issue close"), [])

    def test_missing_environment_is_a_usage_error(self):
        self.rules()
        for name in ("GH_TOKEN", "GH_REPO"):
            with self.subTest(name=name):
                code, out = self.run_script("failing", **{name: None})
                self.assertEqual(code, 2, out)



class TwoKindsOneLabelTest(AlertIssueCase):
    """M3 第 02 張:收集失敗與站台過期共用標籤,但各管各的單。

    否則「收集成功、部署一直失敗」時,收集的 alert job 會關掉看門狗開的單,看門狗 6 小時後再開,如此反覆。
    """

    BOTH = rows((12, TITLE), (15, STALE_TITLE))

    def test_the_watchdog_opens_its_own_issue_under_the_shared_label(self):
        self.rules(open_issues=rows((12, TITLE)))
        code, out = self.run_script("failing", label=STALE)
        self.assertEqual(code, 0, out)
        [create] = self.calls("issue create")
        self.assertIn(f"--label {LABEL}", create)
        self.assertIn(f"--title {STALE_TITLE}", create)
        self.assertEqual(self.calls("issue comment"), [])                 # 不在收集失敗的單上留言

    def test_a_successful_collection_does_not_close_the_watchdogs_issue(self):
        self.rules(open_issues=self.BOTH)
        code, out = self.run_script("healthy", "收集恢復正常")
        self.assertEqual(code, 0, out)
        self.assertEqual([c.split()[3] for c in self.calls("issue close")], ["12"])

    def test_a_fresh_site_does_not_close_the_collection_issue(self):
        self.rules(open_issues=self.BOTH)
        code, out = self.run_script("healthy", "公開站台的資料在 18 小時內", label=STALE)
        self.assertEqual(code, 0, out)
        self.assertEqual([c.split()[3] for c in self.calls("issue close")], ["15"])

    def test_a_failing_collection_comments_on_its_own_issue_not_the_first_listed(self):
        self.rules(open_issues=rows((15, STALE_TITLE), (12, TITLE)))
        self.run_script("failing")
        [comment] = self.calls("issue comment")
        self.assertIn("issue comment 12", comment)

    def test_a_title_that_merely_contains_the_expected_one_is_not_ours(self):
        self.rules(open_issues=rows((20, "Re: " + TITLE), (21, TITLE + "(手動開的)")))
        code, out = self.run_script("failing")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.calls("issue create")), 1)
        self.assertEqual(self.calls("issue comment"), [])

    def test_the_listing_asks_for_titles_under_the_shared_label(self):
        self.rules()
        self.run_script("failing", label=STALE)
        [listing] = self.calls("issue list")
        self.assertIn(f"--label {LABEL}", listing)
        self.assertIn("--json number,title", listing)
        self.assertIn("--limit 200", listing)                             # gh 預設只列 30 筆


class DataQualityKindsTest(AlertIssueCase):
    """M3 第 11 張:資料品質(看門狗判內容)與部署品質(部署工作流程判)共用 `data-quality` 標籤,各管各的單;
    與 `collector-failure` 標籤互不相干(SPEC §11:收集成功不得關資料品質單,反之亦然)。"""

    DQ, DEPLOY = "data-quality", "deploy-quality"
    DQ_TITLE = "資料品質異常:收集成功但來源或資料有問題"
    DEPLOY_TITLE = "部署異常:公開站台沒有更新成剛部署的資料"

    def test_each_kind_opens_its_own_issue_under_the_data_quality_label(self):
        for kind, title in ((self.DQ, self.DQ_TITLE), (self.DEPLOY, self.DEPLOY_TITLE)):
            with self.subTest(kind=kind):
                self.setUp()
                self.rules()
                code, out = self.run_script("failing", label=kind)
                self.assertEqual(code, 0, out)
                [listing] = self.calls("issue list")
                self.assertIn("--label data-quality", listing)
                [create] = self.calls("issue create")
                self.assertIn("--label data-quality", create)
                self.assertIn(f"--title {title}", create)

    def test_the_two_kinds_do_not_close_each_other(self):
        both = rows((30, self.DQ_TITLE), (31, self.DEPLOY_TITLE))
        for kind, mine in ((self.DQ, "30"), (self.DEPLOY, "31")):
            with self.subTest(kind=kind):
                self.setUp()
                self.rules(open_issues=both)
                self.run_script("healthy", "恢復正常", label=kind)
                self.assertEqual([c.split()[3] for c in self.calls("issue close")], [mine])

    def test_the_watchdog_kind_does_not_repeat_itself_but_a_deploy_is_a_new_event(self):
        self.rules(open_issues=rows((30, self.DQ_TITLE)))
        self.run_script("failing", label=self.DQ)
        self.assertEqual(self.calls("issue comment"), [])
        self.setUp()
        self.rules(open_issues=rows((31, self.DEPLOY_TITLE)))
        self.run_script("failing", label=self.DEPLOY)
        self.assertEqual(len(self.calls("issue comment")), 1)

    def test_all_four_titles_are_different(self):
        self.assertEqual(len({TITLE, STALE_TITLE, self.DQ_TITLE, self.DEPLOY_TITLE}), 4)


class RepoGuardKindsTest(AlertIssueCase):
    """M3 第 08 張:規則集漂移與 Pages 來源共用 `ruleset-drift` 標籤(SPEC AC-G11 把 Pages 來源歸在 ruleset-drift),
    各管各的單。兩種都由看門狗每 6 小時重判,已有單時不重複留言。
    `repo-visibility` 隨儲存庫公開而移除(M4 第 39 張):它不再是合法的種類。"""

    KINDS = {"ruleset-drift": ("ruleset-drift", "main 的規則集與定義檔不一致"),
             "pages-source": ("ruleset-drift", "Pages 的來源不是 GitHub Actions")}

    def test_each_kind_opens_its_own_issue_under_its_label(self):
        for kind, (label, title) in self.KINDS.items():
            with self.subTest(kind=kind):
                self.setUp()
                self.rules()
                code, out = self.run_script("failing", label=kind)
                self.assertEqual(code, 0, out)
                [made] = self.calls("label create")
                self.assertIn(f"label create {label} ", made)
                [listing] = self.calls("issue list")
                self.assertIn(f"--label {label}", listing)
                [create] = self.calls("issue create")
                self.assertIn(f"--label {label}", create)
                self.assertIn(f"--title {title}", create)
                self.assertTrue(any("watchdog.yml 的 repo job" in line for line in self.gh_calls()), "單尾說明來源(內文換行後在紀錄的下一行)")

    def test_repo_visibility_is_no_longer_a_kind(self):
        """儲存庫已公開(SPEC §3.5):誤接回來時以用法錯誤結束,不開、不留言、不關任何單。"""
        self.rules(open_issues=rows((304, "儲存庫不是 Private:內容與 git 歷史已公開")))
        for state in ("failing", "healthy"):
            with self.subTest(state=state):
                code, out = self.run_script(state, label="repo-visibility")
                self.assertEqual(code, 2, out)
                self.assertIn("沒有定義的告警種類", out)
        self.assertEqual(self.gh_calls(), [])

    def test_ruleset_drift_and_pages_source_do_not_close_each_other(self):
        both = rows((40, self.KINDS["ruleset-drift"][1]), (41, self.KINDS["pages-source"][1]))
        for kind, mine in (("ruleset-drift", "40"), ("pages-source", "41")):
            with self.subTest(kind=kind):
                self.setUp()
                self.rules(open_issues=both)
                self.run_script("healthy", "恢復一致", label=kind)
                self.assertEqual([c.split()[3] for c in self.calls("issue close")], [mine])

    def test_an_open_issue_is_not_commented_on_every_six_hours(self):
        for kind, (_, title) in self.KINDS.items():
            with self.subTest(kind=kind):
                self.setUp()
                self.rules(open_issues=rows((40, title)))
                self.run_script("failing", label=kind)
                self.assertEqual(self.calls("issue comment"), [])
                self.assertEqual(self.calls("issue create"), [])

    def test_noop_touches_nothing(self):
        for kind in self.KINDS:
            self.setUp()
            self.rules()
            code, out = self.run_script("noop", label=kind)
            self.assertEqual((code, self.gh_calls()), (0, []), out)

    def test_every_title_is_different_from_every_other_kind(self):
        titles = [t for _, t in self.KINDS.values()] + [TITLE, STALE_TITLE, DataQualityKindsTest.DQ_TITLE, DataQualityKindsTest.DEPLOY_TITLE,
                                                          ActionsUsageKindTest.TITLE, ConfirmationReviewKindTest.TITLE_CR]
        self.assertEqual(len(set(titles)), 8)


class ActionsUsageKindTest(AlertIssueCase):
    """M3 第 14 張(AC-O09):Actions 用量提醒用 `data-quality` 標籤、自己的標題,與另外兩種 data-quality 單互不開關。
    已有單時,**級別改變才留言**(接近預算 ↔ 超過預算);數字平常的漲跌不留言。級別由工作流程經 FP_KEY 傳入,當作指紋的來源。"""
    TITLE = "Actions 用量接近預算"

    def test_it_opens_its_own_issue_under_the_data_quality_label(self):
        self.rules()
        code, out = self.run_script("failing", "近 30 天 Actions 用量 2540 分鐘", label="actions-usage")
        self.assertEqual(code, 0, out)
        [create] = self.calls("issue create")
        self.assertIn("--label data-quality", create)
        self.assertIn(f"--title {self.TITLE}", create)
        self.assertTrue(any("watchdog.yml 的 repo job" in line for line in self.gh_calls()))

    def test_it_leaves_the_other_data_quality_issues_alone(self):
        others = rows((30, "資料品質異常:收集成功但來源或資料有問題"), (31, "部署異常:公開站台沒有更新成剛部署的資料"))
        self.rules(open_issues=others)
        code, out = self.run_script("healthy", "近 30 天 Actions 用量 1200 分鐘", label="actions-usage")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls("issue close"), [])
        self.setUp()
        self.rules(open_issues=others + "\n" + rows((32, self.TITLE)))
        self.run_script("healthy", "近 30 天 Actions 用量 1200 分鐘", label="actions-usage")
        [close] = self.calls("issue close")
        self.assertIn("issue close 32", close)

    FP = re.compile(r"<!-- fp:([0-9a-f]{16}) -->")
    NEAR, OVER = "近 30 天 Actions 用量 2600 分鐘", "近 30 天 Actions 用量 3100 分鐘,已超過預算"

    def usage(self, detail, level, state="failing"):
        return self.run_script(state, detail, label="actions-usage", FP_KEY=level)

    def fingerprint(self, level):
        self.setUp()
        self.rules()
        self.usage(self.NEAR, level)
        [fp] = self.FP.findall("\n".join(self.gh_calls()))
        return fp

    def view(self, *texts):
        return json.dumps({"body": texts[0], "comments": [{"body": t} for t in texts[1:]]}, ensure_ascii=False)

    def test_the_fingerprint_follows_the_level_not_the_numbers(self):
        self.assertNotEqual(self.fingerprint("near-budget"), self.fingerprint("over-budget"))
        self.setUp()
        self.rules()
        self.usage("近 30 天 Actions 用量 2999 分鐘", "near-budget")
        [other_number] = self.FP.findall("\n".join(self.gh_calls()))
        self.assertEqual(other_number, self.fingerprint("near-budget"), "數字不同、級別相同 → 指紋相同")

    def test_the_same_level_is_not_posted_again_when_only_the_numbers_move(self):
        fp = self.fingerprint("near-budget")
        self.setUp()
        self.rules(open_issues=rows((32, self.TITLE)), view=self.view(f"開單內文\n\n<!-- fp:{fp} -->"))
        code, out = self.usage("近 30 天 Actions 用量 2750 分鐘", "near-budget")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls("issue comment"), [])
        self.assertEqual(self.calls("issue create"), [])

    def test_going_over_the_budget_comments_once_on_the_same_issue(self):
        """擁有者 2026-11-26 裁示:已有「接近預算」的單,漲過預算時在同一張單留言一次;之後維持超過預算不再留言。"""
        near, over = self.fingerprint("near-budget"), self.fingerprint("over-budget")
        self.setUp()
        self.rules(open_issues=rows((32, self.TITLE)), view=self.view(f"開單內文\n\n<!-- fp:{near} -->"))
        self.usage(self.OVER, "over-budget")
        [comment] = self.calls("issue comment")
        self.assertIn("issue comment 32", comment)
        self.assertIn("已超過預算", "\n".join(self.gh_calls()))
        self.assertEqual(self.calls("issue create"), [])
        self.setUp()
        self.rules(open_issues=rows((32, self.TITLE)), view=self.view(f"開單內文\n\n<!-- fp:{near} -->", f"更新\n\n<!-- fp:{over} -->"))
        self.usage("近 30 天 Actions 用量 3300 分鐘,已超過預算", "over-budget")
        self.assertEqual(self.calls("issue comment"), [])

    def test_coming_back_under_the_budget_comments_once_too(self):
        near, over = self.fingerprint("near-budget"), self.fingerprint("over-budget")
        self.setUp()
        self.rules(open_issues=rows((32, self.TITLE)), view=self.view(f"x\n<!-- fp:{near} -->", f"y\n<!-- fp:{over} -->"))
        self.usage(self.NEAR, "near-budget")
        self.assertEqual(len(self.calls("issue comment")), 1)

    def test_noop_touches_nothing(self):
        self.rules(open_issues=rows((32, self.TITLE)))
        code, out = self.run_script("noop", "無法取得 Actions 用量", label="actions-usage", FP_KEY="")
        self.assertEqual((code, self.gh_calls()), (0, []))

    def test_a_missing_level_does_not_fall_back_to_the_numbers(self):
        """級別沒傳到(輸出行遺失)時,不得退回用含數字的說明當指紋——那會每天留言一則。改用固定字串。"""
        self.rules()
        self.usage("近 30 天 Actions 用量 2600 分鐘", "")
        [first] = self.FP.findall("\n".join(self.gh_calls()))
        self.setUp()
        self.rules()
        self.usage("近 30 天 Actions 用量 2999 分鐘", "")
        [second] = self.FP.findall("\n".join(self.gh_calls()))
        self.assertEqual(first, second)
        self.assertNotEqual(first, self.fingerprint("near-budget"))

    def test_the_key_only_affects_the_usage_kind(self):
        """FP_KEY 只給 actions-usage 用:別的「內容有變才留言」的種類(確認清單覆核)即使環境裡有它,指紋仍看明細。"""
        def review(key):
            self.setUp()
            self.rules()
            path = self.base / "body.md"
            path.write_text("明細甲", encoding="utf-8")
            self.run_script("failing", "摘要", label="confirmation-review", BODY_FILE=str(path), **({"FP_KEY": key} if key else {}))
            [fp] = self.FP.findall("\n".join(self.gh_calls()))
            return fp
        self.assertEqual(review(""), review("anything"))

    def test_the_key_is_ignored_by_kinds_that_do_not_compare_fingerprints(self):
        self.rules(open_issues=rows((15, STALE_TITLE)))
        self.run_script("failing", label=STALE, FP_KEY="anything")
        self.assertEqual(self.calls("issue comment"), [])
        self.assertNotIn("<!-- fp:", "\n".join(self.gh_calls()))


class ConfirmationReviewKindTest(AlertIssueCase):
    """M3 第 09 張:`confirmation-review`。明細是多行內文,由檔案提供(環境變數 BODY_FILE 是路徑),接在單行說明之後。
    明細本身不經環境變數傳遞:Actions 會把步驟的環境變數印在日誌開頭(審查發現)。
    已有單時**內容有變才留言**(擁有者 2026-11-26 裁示):每次貼文附內文的指紋,與自己上一次貼的比對。"""

    KIND = "confirmation-review"
    TITLE_CR = "確認清單有待覆核的項目"
    SUMMARY = "確認清單有 2 筆待覆核:未命中任何項目 2(診斷檔 generatedAt 2026-11-26T08:44:46+08:00)"
    BODY = "確認清單有 2 筆待覆核。\n\n### 未命中任何項目(2)\n- #3 `{\"match\": {\"company\": \"廣達\"}}`\n- #4 `{\"match\": {\"company\": \"緯創\"}}`"
    FP = re.compile(r"<!-- fp:([0-9a-f]{16}) -->")

    def report(self, body=BODY, summary=SUMMARY, state="failing", **kw):   # 不能叫 fail:那會蓋掉 unittest 的 fail(),斷言就不會失敗了
        path = self.base / "body.md"
        path.write_text(body, encoding="utf-8")
        return self.run_script(state, summary, label=self.KIND, BODY_FILE=str(path), **kw)

    def posted(self):
        """假 gh 把參數接成一行記下;多行內文會跨好幾行。回傳整份紀錄的文字。"""
        return "\n".join(self.gh_calls())

    def fingerprint(self, body=BODY):
        self.setUp()
        self.rules()
        self.report(body)
        [fp] = self.FP.findall(self.posted())
        return fp

    def view(self, *texts):
        return json.dumps({"body": texts[0], "comments": [{"body": t} for t in texts[1:]]}, ensure_ascii=False)

    def test_opens_an_issue_with_the_summary_the_full_details_and_a_fingerprint(self):
        self.rules()
        code, out = self.report()
        self.assertEqual(code, 0, out)
        [create] = self.calls("issue create")
        self.assertIn("--label confirmation-review", create)
        self.assertIn(f"--title {self.TITLE_CR}", create)
        text = self.posted()
        for fragment in (self.SUMMARY, "廣達", "緯創", "watchdog.yml"):
            self.assertIn(fragment, text)
        self.assertEqual(len(self.FP.findall(text)), 1)
        self.assertLess(text.index(self.SUMMARY), text.index("廣達"))

    def test_the_same_details_are_not_posted_again_even_when_the_summary_changes(self):
        """單行說明含診斷檔的產生時間,每輪都不同;指紋只看明細。"""
        fp = self.fingerprint()
        self.setUp()
        self.rules(open_issues=rows((60, self.TITLE_CR)), view=self.view(f"舊內文\n\n<!-- fp:{fp} -->"))
        code, out = self.report(summary=self.SUMMARY.replace("08:44:46", "19:29:10"))
        self.assertEqual(code, 0, out)
        self.assertEqual((self.calls("issue comment"), self.calls("issue create")), ([], []))
        [view] = self.calls("issue view")
        self.assertIn("issue view 60 --json body,comments", view)

    def test_changed_details_are_posted_as_one_comment_with_the_new_fingerprint(self):
        old = self.fingerprint()
        changed = self.BODY + "\n- #9 `{\"match\": {\"company\": \"仁寶\"}}`"
        new = self.fingerprint(changed)
        self.assertNotEqual(old, new)
        self.setUp()
        self.rules(open_issues=rows((60, self.TITLE_CR)), view=self.view(f"舊內文\n\n<!-- fp:{old} -->"))
        code, out = self.report(changed)
        self.assertEqual(code, 0, out)
        [comment] = self.calls("issue comment")
        self.assertIn("issue comment 60", comment)
        text = self.posted()
        self.assertIn("仁寶", text)
        self.assertEqual(self.FP.findall(text), [new])
        self.assertEqual(self.calls("issue create"), [])

    def test_only_our_own_last_post_is_compared(self):
        """人在單上留言(沒有指紋)不算;比對的是最後一則帶指紋的貼文。"""
        old, new = self.fingerprint("舊的明細"), self.fingerprint()
        for texts, comments in (((f"內文\n<!-- fp:{old} -->", f"更新\n<!-- fp:{new} -->", "人:我來處理"), 0),
                                ((f"內文\n<!-- fp:{new} -->", f"更新\n<!-- fp:{old} -->", "人:我來處理"), 1),
                                (("人手動開的單,沒有指紋",), 1)):
            with self.subTest(texts=texts):
                self.setUp()
                self.rules(open_issues=rows((60, self.TITLE_CR)), view=self.view(*texts))
                self.report()
                self.assertEqual(len(self.calls("issue comment")), comments)

    def test_when_the_issue_cannot_be_read_the_details_are_posted_anyway(self):
        """讀不到上一次貼了什麼:寧可多留一則,不能讓單的內容過期。回應不是 JSON 時也一樣。"""
        for kw in ({"view_code": 1}, {"view": "not json"}, {"view": "[]"}, {"view": json.dumps({"body": None, "comments": None})}):
            with self.subTest(kw=kw):
                self.setUp()
                self.rules(open_issues=rows((60, self.TITLE_CR)), **kw)
                code, out = self.report()
                self.assertEqual(code, 0, out)
                self.assertEqual(len(self.calls("issue comment")), 1)

    def test_healthy_closes_with_the_summary_only(self):
        self.rules(open_issues=rows((60, self.TITLE_CR)))
        code, out = self.report(body="不該出現的舊明細", summary="確認清單沒有待覆核的項目", state="healthy")
        self.assertEqual(code, 0, out)
        self.assertEqual([c.split()[3] for c in self.calls("issue close")], ["60"])
        self.assertEqual(self.calls("issue view"), [])
        self.assertNotIn("不該出現的舊明細", self.posted())
        self.assertNotIn("<!-- fp:", self.posted())

    def test_the_details_come_only_from_the_file_never_from_the_environment(self):
        self.rules()
        code, out = self.run_script("failing", self.SUMMARY, label=self.KIND, BODY="經環境變數傳進來的明細")
        self.assertEqual(code, 0, out)
        self.assertNotIn("經環境變數傳進來的明細", self.posted())

    def test_a_body_file_that_is_missing_or_empty_falls_back_to_the_summary(self):
        for make in (lambda p: None, lambda p: p.write_text("", encoding="utf-8")):
            self.setUp()
            self.rules()
            path = self.base / "nope.md"
            make(path)
            code, out = self.run_script("failing", self.SUMMARY, label=self.KIND, BODY_FILE=str(path))
            self.assertEqual(code, 0, out)
            self.assertEqual(len(self.calls("issue create")), 1)
            self.assertIn(self.SUMMARY, self.posted())

    def test_the_fingerprint_does_not_depend_on_sha256sum_being_installed(self):
        """開發機(macOS)沒有 sha256sum;指紋用 python3 算,拿掉它結果相同。"""
        fp = self.fingerprint()
        self.setUp()
        self.rules()
        shim = self.bin / "sha256sum"
        shim.write_text("#!/bin/sh\nexit 127\n", encoding="utf-8")
        shim.chmod(0o755)
        self.report()
        self.assertEqual(self.FP.findall(self.posted()), [fp])

    def test_without_details_the_summary_itself_is_fingerprinted(self):
        """診斷檔損毀時也有內文;但就算沒有明細,同一句說明也不重複留言。"""
        self.rules()
        self.report(body="")
        [fp] = self.FP.findall(self.posted())
        self.setUp()
        self.rules(open_issues=rows((60, self.TITLE_CR)), view=self.view(f"x\n<!-- fp:{fp} -->"))
        self.report(body="")
        self.assertEqual(self.calls("issue comment"), [])

    def test_other_kinds_are_not_fingerprinted_and_do_not_read_the_issue(self):
        self.rules(open_issues=rows((9, TITLE)))
        self.run_script("failing")
        self.assertEqual(self.calls("issue view"), [])
        self.assertNotIn("<!-- fp:", self.posted())
        self.setUp()
        self.rules()
        self.run_script("failing")
        self.assertNotIn("<!-- fp:", self.posted())


class RepeatedCheckTest(AlertIssueCase):
    """看門狗每 6 小時重判同一份過期狀態:已有單時不重複留言;收集失敗每次都是新的一輪,要留言。"""

    def test_the_watchdog_does_not_comment_again_on_its_open_issue(self):
        self.rules(open_issues=rows((15, STALE_TITLE)))
        code, out = self.run_script("failing", label=STALE)
        self.assertEqual(code, 0, out)
        self.assertEqual([c.split()[1:3] for c in self.gh_calls()], [["issue", "list"]])

    def test_the_watchdog_still_comments_when_it_closes(self):
        self.rules(open_issues=rows((15, STALE_TITLE)))
        self.run_script("healthy", "公開站台的資料在 18 小時內", label=STALE)
        self.assertEqual(len(self.calls("issue comment")), 1)
        self.assertEqual(len(self.calls("issue close")), 1)

if __name__ == "__main__":
    unittest.main()
