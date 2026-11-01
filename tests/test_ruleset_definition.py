"""`main` 規則集定義檔的內容(SPEC §10.2、決議 6、INV-45)。

定義檔與線上規則集必須一致(每日漂移檢查屬 M3);這裡先鎖住定義檔本身:
禁止刪除、禁止 force-push、必須經 PR 合併、`test` 必須通過、旁路只留管理員,且旁路模式必須是 pull_request(只能在 PR 上旁路;直推、強制推送、刪除一律被擋)。
review 核准數為 0 是刻意的:個人帳號的儲存庫無法自己核准自己的 PR(決議 6,擁有者可自行合併)。
"""
import copy
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULESET = ROOT / ".github" / "rulesets" / "main-require-pr-and-ci.json"
GITHUB_ACTIONS_APP_ID = 15368      # 必要檢查須由 GitHub Actions 回報,避免他人偽造同名檢查
REPOSITORY_ADMIN_ROLE_ID = 5       # RepositoryRole: admin
EXPECTED_BYPASS_MODE = "pull_request"   # 決議 L-02 的 O1:不得是 always(可直推)或 exempt(規則不執行、不留紀錄)
EXPECTED_RULE_TYPES = {"deletion", "non_fast_forward", "pull_request", "required_status_checks"}


def problems(d: dict) -> list:
    p = []
    if d.get("target") != "branch":
        p.append("target 必須是 branch")
    if d.get("enforcement") != "active":
        p.append("enforcement 必須是 active")
    ref = (d.get("conditions") or {}).get("ref_name") or {}
    if ref.get("include") != ["~DEFAULT_BRANCH"] or ref.get("exclude") != []:
        p.append("必須只套用到預設分支")
    types = [r.get("type") for r in d.get("rules", [])]
    if set(types) != EXPECTED_RULE_TYPES or len(types) != len(EXPECTED_RULE_TYPES):
        p.append(f"規則種類必須恰為 {sorted(EXPECTED_RULE_TYPES)},實際 {sorted(types)}")
    by_type = {r.get("type"): r for r in d.get("rules", [])}
    pr = (by_type.get("pull_request") or {}).get("parameters") or {}
    if pr.get("required_approving_review_count") != 0:
        p.append("核准數必須為 0(個人帳號無法自己核准自己的 PR)")
    rs = (by_type.get("required_status_checks") or {}).get("parameters") or {}
    checks = rs.get("required_status_checks") or []
    if [(c.get("context"), c.get("integration_id")) for c in checks] != [("test", GITHUB_ACTIONS_APP_ID)]:
        p.append("必要檢查必須恰為 test,且由 GitHub Actions 回報")
    if rs.get("strict_required_status_checks_policy") is not False:
        p.append("不要求分支跟上最新 main(strict 必須為 false)")
    bypass = d.get("bypass_actors") or []
    if [(b.get("actor_id"), b.get("actor_type"), b.get("bypass_mode")) for b in bypass] != \
            [(REPOSITORY_ADMIN_ROLE_ID, "RepositoryRole", EXPECTED_BYPASS_MODE)]:
        p.append(f"旁路只能留管理員,且模式必須是 {EXPECTED_BYPASS_MODE}")
    return p


class RealRulesetTest(unittest.TestCase):
    def setUp(self):
        self.defn = json.loads(RULESET.read_text(encoding="utf-8"))

    def test_real_definition_has_no_problems(self):
        self.assertEqual([], problems(self.defn))

    def test_definition_name(self):
        self.assertEqual("main-require-pr-and-ci", self.defn["name"])


class CheckerCatchesProblemsTest(unittest.TestCase):
    def setUp(self):
        self.good = json.loads(RULESET.read_text(encoding="utf-8"))

    def assertCaught(self, d: dict, keyword: str):
        found = problems(d)
        self.assertTrue(any(keyword in x for x in found), f"應偵測到「{keyword}」,實際 {found}")

    def test_missing_deletion_rule(self):
        d = copy.deepcopy(self.good)
        d["rules"] = [r for r in d["rules"] if r["type"] != "deletion"]
        self.assertCaught(d, "規則種類")

    def test_missing_non_fast_forward_rule(self):
        d = copy.deepcopy(self.good)
        d["rules"] = [r for r in d["rules"] if r["type"] != "non_fast_forward"]
        self.assertCaught(d, "規則種類")

    def test_missing_pull_request_rule(self):
        d = copy.deepcopy(self.good)
        d["rules"] = [r for r in d["rules"] if r["type"] != "pull_request"]
        self.assertCaught(d, "規則種類")

    def test_wrong_required_check_name(self):
        d = copy.deepcopy(self.good)
        for r in d["rules"]:
            if r["type"] == "required_status_checks":
                r["parameters"]["required_status_checks"][0]["context"] = "build"
        self.assertCaught(d, "必要檢查")

    def test_check_not_pinned_to_github_actions(self):
        d = copy.deepcopy(self.good)
        for r in d["rules"]:
            if r["type"] == "required_status_checks":
                r["parameters"]["required_status_checks"][0]["integration_id"] = 1
        self.assertCaught(d, "GitHub Actions")

    def test_extra_bypass_actor(self):
        d = copy.deepcopy(self.good)
        d["bypass_actors"].append({"actor_id": 1, "actor_type": "Integration", "bypass_mode": "always"})
        self.assertCaught(d, "旁路")

    def test_always_bypass_must_be_caught(self):
        """L-02:管理員 always 旁路可以直推 main,必須被抓到。"""
        d = copy.deepcopy(self.good)
        d["bypass_actors"][0]["bypass_mode"] = "always"
        self.assertCaught(d, "pull_request")

    def test_exempt_bypass_must_be_caught(self):
        """exempt 比 always 更寬鬆:規則完全不執行,也不留稽核紀錄。"""
        d = copy.deepcopy(self.good)
        d["bypass_actors"][0]["bypass_mode"] = "exempt"
        self.assertCaught(d, "pull_request")

    def test_missing_bypass_must_be_caught(self):
        """移除旁路(O2)不是已決議的選項:平台故障時會逼人停用整份規則集。"""
        d = copy.deepcopy(self.good)
        d["bypass_actors"] = []
        self.assertCaught(d, "旁路")

    def test_bypass_mode_is_exactly_pull_request_in_the_real_definition(self):
        d = json.loads(RULESET.read_text(encoding="utf-8"))
        self.assertEqual([(5, "RepositoryRole", "pull_request")],
                         [(b["actor_id"], b["actor_type"], b["bypass_mode"]) for b in d["bypass_actors"]])

    def test_enforcement_not_active(self):
        d = copy.deepcopy(self.good)
        d["enforcement"] = "evaluate"
        self.assertCaught(d, "active")

    def test_review_approvals_required(self):
        d = copy.deepcopy(self.good)
        for r in d["rules"]:
            if r["type"] == "pull_request":
                r["parameters"]["required_approving_review_count"] = 1
        self.assertCaught(d, "核准數")

    def test_applies_to_other_branches(self):
        d = copy.deepcopy(self.good)
        d["conditions"]["ref_name"]["include"] = ["refs/heads/*"]
        self.assertCaught(d, "預設分支")


if __name__ == "__main__":
    unittest.main()
