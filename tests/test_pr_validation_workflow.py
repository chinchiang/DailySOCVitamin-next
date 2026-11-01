"""PR 驗證工作流程的安全性質(SPEC §10.2、INV-53、INV-47)。

PR 觸發的驗證會執行 PR 分支帶入的程式,所以它:
  - 不得使用任何機密;
  - 不得持有寫入權限、部署權限(id-token / pages);
  - 不得以 pull_request_target / workflow_run 觸發(這兩者在持有機密的環境執行);
  - checkout 不得把 GITHUB_TOKEN 留在 .git/config。

只用標準函式庫(INV-70):以文字比對檢查,不解析 YAML。每項檢查都有「應通過」與「應失敗」的測試。
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "validate-methodology.yml"
ALLOWED_TRIGGERS = {"pull_request", "push"}
REQUIRED_CHECK_JOB = "test"  # 規則集要求的必要檢查名稱


def strip_comments(text: str) -> str:
    return "\n".join(re.sub(r"(^|\s)#.*$", r"\1", line) for line in text.splitlines())


def _job_block(body: str, job: str) -> str:
    m = re.search(rf"^  {re.escape(job)}:\n((?:    .*\n|\n)*)", body + "\n", re.M)
    return m.group(1) if m else ""


def violations(text: str) -> list:
    """回傳違規描述清單;空清單代表通過。"""
    body = strip_comments(text)
    v = []

    if re.search(r"\bsecrets\s*(\.|\[)", body):
        v.append("使用了機密 (secrets)")
    if "pull_request_target" in body:
        v.append("以 pull_request_target 觸發")
    if "workflow_run" in body:
        v.append("以 workflow_run 觸發")
    if re.search(r"^\s*environment\s*:", body, re.M):
        v.append("宣告了 environment(可能取得環境機密)")
    if re.search(r":\s*write\b", body):
        v.append("宣告了寫入權限")
    if re.search(r"\bid-token\b|\bpages\s*:", body):
        v.append("宣告了部署相關權限 (id-token / pages)")

    m = re.search(r"^on:\n((?:  .*\n|\n)+)", body + "\n", re.M)
    if not m:
        v.append("找不到 on: 區塊")
    else:
        triggers = set(re.findall(r"^  ([a-z_]+):", m.group(1), re.M))
        extra = triggers - ALLOWED_TRIGGERS
        if extra:
            v.append(f"出現不允許的觸發: {sorted(extra)}")
        if "pull_request" not in triggers:
            v.append("缺少 pull_request 觸發")

    if not re.search(r"^permissions:\s*\{\}\s*$", body, re.M):
        v.append("頂層缺少 permissions: {}(預設權限必須為空)")

    block = _job_block(body, REQUIRED_CHECK_JOB)
    if not block:
        v.append(f"找不到名為 {REQUIRED_CHECK_JOB} 的 job")
    else:
        pm = re.search(r"^    permissions:\n((?:      .*\n)+)", block, re.M)
        entries = {ln.strip() for ln in pm.group(1).splitlines()} if pm else set()
        if entries != {"contents: read"}:
            v.append(f"{REQUIRED_CHECK_JOB} 的權限必須恰為 contents: read,實際為 {sorted(entries)}")

    for m in re.finditer(r"actions/checkout@\S+", body):
        window = body[m.end(): m.end() + 200].split("\n- ")[0]
        if "persist-credentials: false" not in window:
            v.append("checkout 未設定 persist-credentials: false")
    return v


class RealWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_real_workflow_has_no_violations(self):
        self.assertEqual([], violations(self.text))

    def test_required_check_job_is_named_test(self):
        self.assertIn("\n  test:\n", self.text)


class CheckerCatchesViolationsTest(unittest.TestCase):
    """檢查器本身必須抓得到違規:把正確的工作流程改壞一處,應恰好出現對應的違規。"""

    def setUp(self):
        self.good = WORKFLOW.read_text(encoding="utf-8")

    def mutate(self, old: str, new: str) -> str:
        self.assertIn(old, self.good, f"測試前提不成立:找不到 {old!r}")
        return self.good.replace(old, new, 1)

    def assertCaught(self, text: str, keyword: str):
        found = violations(text)
        self.assertTrue(any(keyword in x for x in found), f"應偵測到「{keyword}」,實際 {found}")

    def test_secret_usage(self):
        self.assertCaught(self.mutate("    timeout-minutes: 10\n",
                                      "    timeout-minutes: 10\n    env:\n      T: ${{ secrets.TOKEN }}\n"), "機密")

    def test_secret_in_comment_is_not_a_violation(self):
        self.assertEqual([], violations(self.mutate("    timeout-minutes: 10\n",
                                                    "    timeout-minutes: 10  # 不使用 secrets.X\n")))

    def test_pull_request_target(self):
        self.assertCaught(self.mutate("on:\n  pull_request:\n", "on:\n  pull_request_target:\n  pull_request:\n"),
                          "pull_request_target")

    def test_workflow_run(self):
        self.assertCaught(self.mutate("  push:\n", "  workflow_run:\n  push:\n"), "workflow_run")

    def test_write_permission(self):
        self.assertCaught(self.mutate("      contents: read\n", "      contents: write\n"), "寫入權限")

    def test_deploy_permission(self):
        self.assertCaught(self.mutate("      contents: read\n", "      contents: read\n      id-token: write\n"),
                          "id-token")

    def test_environment(self):
        self.assertCaught(self.mutate("    timeout-minutes: 10\n",
                                      "    timeout-minutes: 10\n    environment: production\n"), "environment")

    def test_default_permissions_must_be_empty(self):
        self.assertCaught(self.mutate("permissions: {}\n", "permissions:\n  contents: read\n"), "permissions: {}")

    def test_job_permissions_must_be_exactly_contents_read(self):
        self.assertCaught(self.mutate("      contents: read\n", "      contents: read\n      issues: read\n"), "恰為")

    def test_checkout_must_not_persist_credentials(self):
        self.assertCaught(self.mutate("          persist-credentials: false\n", ""), "persist-credentials")

    def test_job_must_be_named_test(self):
        self.assertCaught(self.mutate("\n  test:\n", "\n  check:\n"), "test")

    def test_unexpected_trigger(self):
        self.assertCaught(self.mutate("  push:\n", "  schedule:\n    - cron: '0 0 * * *'\n  push:\n"), "schedule")


if __name__ == "__main__":
    unittest.main()
