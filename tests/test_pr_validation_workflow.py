"""PR 驗證工作流程的安全性質(SPEC §10.2、INV-53、INV-47;AC-G04、G05)。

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


PULL_REQUEST_TYPES = {"opened", "synchronize", "reopened", "edited"}
DISCIPLINE_STEPS = {
    "golden": r'--base-ref "origin/\$GITHUB_BASE_REF"',
    "body": r'--event "\$GITHUB_EVENT_PATH" --base-ref "origin/\$GITHUB_BASE_REF"',
}


def _steps(block: str) -> list:
    """job 區塊 → 各步驟的文字(步驟以 6 個空格加 `- ` 開頭)。"""
    return re.split(r"(?m)^(?=      - )", block)[1:]


def _step_text(body: str, pos: int) -> str:
    """`pos` 所在步驟的文字(到下一個步驟開頭為止)。"""
    start = body.rfind("\n      - ", 0, pos) + 1
    nxt = body.find("\n      - ", pos)
    return body[start: nxt if nxt != -1 else len(body)]


def _pull_request_types(body: str) -> set:
    m = re.search(r"^  pull_request:\n((?:    .*\n)*)", body, re.M)
    t = re.search(r"types:\s*\[([^\]]*)\]", m.group(1)) if m else None
    return {x.strip() for x in t.group(1).split(",")} if t else set()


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
        if "fetch-depth: 0" not in _step_text(body, m.start()):
            v.append("checkout 缺少 fetch-depth: 0(紀律檢查要比對基準分支;persist-credentials: false 之後無法再抓取)")

    # 規則變更紀律檢查(SPEC §6.13;AC-C01、AC-C08、AC-C09)接在必要檢查 job 裡
    if re.search(r"\$\{\{\s*github\.(event\.|head_ref)", body):
        v.append("以表達式取用事件內容(github.event.* / github.head_ref):PR 標題、說明內文、分支名是不可信輸入,"
                 "可能造成指令注入;改讀 $GITHUB_EVENT_PATH 事件檔")
    for kind in sorted(PULL_REQUEST_TYPES - _pull_request_types(body)):
        v.append(f"pull_request 觸發缺少 types 的 {kind}(指定 types 會蓋掉預設值;edited 讓作者改說明內文後檢查會重跑)")
    steps = _steps(block)
    for sub, pattern in DISCIPLINE_STEPS.items():
        mine = [s for s in steps if f"collector.rule_discipline {sub} " in s]
        if not mine:
            v.append(f"{REQUIRED_CHECK_JOB} 缺少 rule_discipline {sub} 步驟")
        for step in mine:
            if not re.search(pattern, step):
                v.append(f"rule_discipline {sub} 步驟的參數不對(應符合 {pattern})")
            if "if: github.event_name == 'pull_request'" not in step:
                v.append(f"rule_discipline {sub} 步驟缺少 if: github.event_name == 'pull_request' 守衛")
    return v


class RealWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_real_workflow_has_no_violations(self):
        self.assertEqual([], violations(self.text))

    def test_required_check_job_is_named_test(self):
        self.assertIn("\n  test:\n", self.text)

    def test_the_rule_discipline_checks_run_inside_the_required_job_only_for_pull_requests(self):
        block = _job_block(strip_comments(self.text), REQUIRED_CHECK_JOB)
        golden = [s for s in _steps(block) if "collector.rule_discipline golden" in s]
        body = [s for s in _steps(block) if "collector.rule_discipline body" in s]
        self.assertEqual((len(golden), len(body)), (1, 1))
        for step in golden + body:
            self.assertIn("if: github.event_name == 'pull_request'", step)
        self.assertIn('--event "$GITHUB_EVENT_PATH"', body[0])                     # 說明內文只從事件檔讀,不經表達式
        self.assertIn('--base-ref "origin/$GITHUB_BASE_REF"', body[0])
        self.assertIn('--base-ref "origin/$GITHUB_BASE_REF"', golden[0])

    def test_checkout_fetches_the_whole_history_so_the_base_branch_is_available(self):
        body = strip_comments(self.text)
        self.assertIn("fetch-depth: 0", _step_text(body, body.index("actions/checkout@")))

    def test_pull_request_trigger_names_all_four_types_including_edited(self):
        self.assertEqual(_pull_request_types(strip_comments(self.text)), PULL_REQUEST_TYPES)

    def test_event_name_expressions_are_fine_but_event_payload_expressions_are_not(self):
        self.assertIn("github.event_name", self.text)
        self.assertEqual([], [x for x in violations(self.text) if "指令注入" in x])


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

    def test_secret_usage(self):  # AC-G04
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

    def test_deploy_permission(self):  # AC-G04、AC-G05
        self.assertCaught(self.mutate("      contents: read\n", "      contents: read\n      id-token: write\n"),
                          "id-token")

    def test_environment(self):  # AC-G04
        self.assertCaught(self.mutate("    timeout-minutes: 10\n",
                                      "    timeout-minutes: 10\n    environment: production\n"), "environment")

    def test_default_permissions_must_be_empty(self):
        self.assertCaught(self.mutate("permissions: {}\n", "permissions:\n  contents: read\n"), "permissions: {}")

    def test_job_permissions_must_be_exactly_contents_read(self):  # AC-G04
        self.assertCaught(self.mutate("      contents: read\n", "      contents: read\n      issues: read\n"), "恰為")

    def test_checkout_must_not_persist_credentials(self):
        self.assertCaught(self.mutate("          persist-credentials: false\n", ""), "persist-credentials")

    def test_job_must_be_named_test(self):
        self.assertCaught(self.mutate("\n  test:\n", "\n  check:\n"), "test")

    def test_checkout_must_fetch_the_whole_history(self):
        self.assertCaught(self.mutate("          fetch-depth: 0\n", ""), "fetch-depth")

    def test_edited_must_be_a_pull_request_type(self):
        self.assertCaught(self.mutate("reopened, edited]", "reopened]"), "edited")

    def test_every_pull_request_type_is_required_because_listing_types_replaces_the_defaults(self):
        self.assertCaught(self.mutate("synchronize, ", ""), "synchronize")
        self.assertCaught(self.mutate("    types: [opened, synchronize, reopened, edited]\n", ""), "types")

    def test_event_payload_expressions_are_script_injection(self):
        for expr in ("${{ github.event.pull_request.body }}", "${{ github.event.pull_request.title }}",
                     "${{ github.head_ref }}", "${{ github.event.pull_request.head.ref }}"):
            with self.subTest(expr=expr):
                bad = self.mutate("      - name: Python syntax checks\n",
                                  f"      - name: x\n        run: echo \"{expr}\"\n      - name: Python syntax checks\n")
                self.assertCaught(bad, "指令注入")

    def test_the_discipline_steps_must_exist(self):
        self.assertCaught(self.mutate("rule_discipline golden", "rule_discipline gold"), "缺少 rule_discipline golden")
        self.assertCaught(self.mutate("rule_discipline body", "rule_discipline bod"), "缺少 rule_discipline body")

    def test_the_discipline_steps_must_be_guarded_to_pull_requests(self):
        guard = "        if: github.event_name == 'pull_request'\n"
        good = self.good
        first = good.index(guard)
        second = good.index(guard, first + 1)
        self.assertCaught(good[:first] + good[first + len(guard):], "守衛")
        self.assertCaught(good[:second] + good[second + len(guard):], "守衛")

    def test_the_discipline_steps_must_read_the_event_file_and_the_base_branch(self):
        self.assertCaught(self.mutate('--event "$GITHUB_EVENT_PATH"', '--event "$OTHER"'), "參數不對")
        self.assertCaught(self.mutate('--base-ref "origin/$GITHUB_BASE_REF"', '--base-ref origin/main'), "參數不對")

    def test_unexpected_trigger(self):
        self.assertCaught(self.mutate("  push:\n", "  schedule:\n    - cron: '0 0 * * *'\n  push:\n"), "schedule")


if __name__ == "__main__":
    unittest.main()
