"""站台看門狗工作流程的性質(M3 第 02 張;SPEC §11;AC-O05)。

  - 觸發恰為 schedule 與 workflow_dispatch;排程恰為 `41 */6 * * *`(每 6 小時,避開整點與收集的 :23);
  - 自己一個併發群組、不取消進行中的執行(與收集工作流程不同群組,互不取代);
  - 一個 job `site`:逾時 5 分鐘;權限恰為 contents: read 與 issues: write;
  - 先判定(collector.site_watchdog)再開關單(tools/alert_issue.sh site-stale);
  - 站台網址直接寫在判定步驟的 env(擁有者 2026-11-24 裁示),必須是 https 並指向 data/latest.json;
  - 資料品質(M3 第 11 張;SPEC §11 `data-quality`):同一個 job 接著判公開站台的資料品質(collector.data_quality site)
    再開關單(tools/alert_issue.sh data-quality);兩個判定用同一個站台網址;前一組步驟失敗時這一組仍要執行(各判各的);
  - token 只在執行 tools/alert_issue.sh 的步驟;`run:` 不得直接內插 `${{ }}`(說明文字含站台回應的內容,只能經 env)。
衛生檢查(SHA 固定、頂層 permissions: {}、persist-credentials: false、不得 workflow_run…)由 test_workflow_hygiene 對所有工作流程套用。
只用標準函式庫(INV-70):以文字比對檢查。每項檢查都有「應失敗」的測試。
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from workflow_lint import strip_comments  # noqa: E402

WORKFLOW = ROOT / ".github" / "workflows" / "watchdog.yml"
CRON = "41 */6 * * *"
PERMISSIONS = {"contents: read", "issues: write"}
ORDER = (("collector.site_watchdog", "判定"), ("tools/alert_issue.sh site-stale", "開關告警單"),
         ("collector.data_quality site", "資料品質判定"), ("tools/alert_issue.sh data-quality", "開關資料品質單"))
TOKEN_REF = re.compile(r"secrets\s*(\.|\[)|GITHUB_TOKEN|GH_TOKEN|github\.token")
SITE_URL = re.compile(r"^\s+SITE_URL: https://[A-Za-z0-9.-]+/[A-Za-z0-9._/-]*data/latest\.json\s*$", re.M)


def violations(text):
    body = strip_comments(text)
    v = []
    on = re.search(r"^on:\n((?:  .*\n|\n)+)", body + "\n", re.M)
    triggers = set(re.findall(r"^  ([a-z_]+):", on.group(1), re.M)) if on else set()
    if triggers != {"schedule", "workflow_dispatch"}:
        v.append(f"觸發必須恰為 schedule 與 workflow_dispatch,實際 {sorted(triggers)}")
    crons = re.findall(r"cron:\s*[\"']([^\"']+)[\"']", on.group(1)) if on else []
    if crons != [CRON]:
        v.append(f"排程必須恰為 {CRON},實際 {crons}")
    cm = re.search(r"^concurrency:\n((?:  .*\n)+)", body + "\n", re.M)
    conc = cm.group(1) if cm else ""
    if not re.search(r"^  group: watchdog\s*$", conc, re.M) or not re.search(r"^  cancel-in-progress: false\s*$", conc, re.M):
        v.append("併發群組必須是 watchdog 且 cancel-in-progress: false")
    m = re.search(r"^  site:\n((?:    .*\n|\n)*)", body + "\n", re.M)
    if not m:
        return v + ["找不到名為 site 的 job"]
    block = m.group(1)
    if not re.search(r"^    timeout-minutes: 5\s*$", block, re.M):
        v.append("site 的逾時必須是 5 分鐘")
    pm = re.search(r"^    permissions:\n((?:      .*\n)+)", block, re.M)
    entries = {ln.strip() for ln in pm.group(1).splitlines()} if pm else set()
    if entries != PERMISSIONS:
        v.append(f"site 的權限必須恰為 {sorted(PERMISSIONS)},實際 {sorted(entries)}")
    steps = re.split(r"^      - ", block, flags=re.M)[1:]
    for step in steps:
        if TOKEN_REF.search(step) and "tools/alert_issue.sh" not in step:
            v.append("token 只能出現在執行 tools/alert_issue.sh 的步驟")
        run = step.split("        run:", 1)[1] if "        run:" in step else ""
        if "${{" in run:
            v.append("run: 不得直接內插 ${{ }}(只能經 env)")
    pos = [next((n for n, s in enumerate(steps) if key in s), -1) for key, _ in ORDER]
    for (_, label), at in zip(ORDER, pos):
        if at < 0:
            v.append(f"site 缺少步驟:{label}")
    if all(at >= 0 for at in pos) and pos != sorted(pos):
        v.append("步驟順序必須是 判定 → 開關告警單 → 資料品質判定 → 開關資料品質單")
    if pos[0] >= 0 and not SITE_URL.search(steps[pos[0]]):
        v.append("判定步驟必須以 env 給 SITE_URL(https、指向 data/latest.json)")
    urls = set(re.findall(r"^\s+SITE_URL: (\S+)\s*$", block, re.M))
    if pos[2] >= 0 and (not SITE_URL.search(steps[pos[2]]) or len(urls) != 1):
        v.append("資料品質判定必須以 env 給同一個 SITE_URL")
    # 判定與開單之間的接線:各自的 id、輸出導向、STATE/DETAIL 的來源(接錯時資料品質單會跟著站台過期的判定開關)
    for decide_at, alert_at, step_id, label in ((pos[0], pos[1], "state", "站台過期"), (pos[2], pos[3], "quality", "資料品質")):
        if decide_at < 0 or alert_at < 0:
            continue
        if not re.search(rf"^\s+id: {step_id}\s*$", steps[decide_at], re.M) or '>> "$GITHUB_OUTPUT"' not in steps[decide_at]:
            v.append(f"{label}的判定步驟必須是 id: {step_id} 並把輸出導向 $GITHUB_OUTPUT")
        for name in ("state", "detail"):
            want = rf"^\s+{name.upper()}: \$\{{\{{ steps\.{step_id}\.outputs\.{name} \}}\}}\s*$"
            if not re.search(want, steps[alert_at], re.M):
                v.append(f"{label}的開單步驟必須取 steps.{step_id}.outputs.{name}")
    for at in pos[2:]:
        if at >= 0 and not re.search(r"^        if: always\(\)\s*$", steps[at], re.M):
            v.append("資料品質的兩個步驟必須 if: always()(站台過期那一組失敗時仍要判)")
    return v


class RealWorkflowTest(unittest.TestCase):
    def test_the_watchdog_workflow_has_no_violations(self):
        self.assertTrue(WORKFLOW.exists(), "找不到 .github/workflows/watchdog.yml")
        self.assertEqual(violations(WORKFLOW.read_text(encoding="utf-8")), [])

    def test_the_site_url_is_the_one_the_deploy_publishes_to(self):
        """站台是 <擁有者>.github.io/<庫名>/;庫名取自本機目錄以外的來源(README 的站台連結)才算獨立,這裡只鎖格式與路徑。"""
        text = WORKFLOW.read_text(encoding="utf-8")
        [url] = set(re.findall(r"SITE_URL: (\S+)", strip_comments(text)))
        self.assertRegex(url, r"^https://[a-z0-9-]+\.github\.io/[A-Za-z0-9._-]+/data/latest\.json$")


class CheckerCatchesViolationsTest(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def broken(self, old, new, expect):
        self.assertIn(old, self.text, f"真實工作流程裡找不到要改的片段:{old!r}")
        found = violations(self.text.replace(old, new, 1))
        self.assertTrue(any(expect in f for f in found), f"{expect!r} 沒被抓到:{found}")

    def test_triggers_and_schedule(self):
        self.broken("  workflow_dispatch:", "  push:", "觸發必須恰為")
        self.broken(f'cron: "{CRON}"', 'cron: "41 * * * *"', "排程必須恰為")
        self.broken(f'    - cron: "{CRON}"\n', f'    - cron: "{CRON}"\n    - cron: "0 0 * * *"\n', "排程必須恰為")

    def test_concurrency_and_timeout(self):
        self.broken("  group: watchdog\n", "  group: collect\n", "併發群組必須是 watchdog")
        self.broken("  cancel-in-progress: false", "  cancel-in-progress: true", "併發群組必須是 watchdog")
        self.broken("    timeout-minutes: 5\n", "    timeout-minutes: 30\n", "site 的逾時必須是 5 分鐘")

    def test_permissions(self):
        self.broken("      issues: write\n", "      issues: write\n      contents: write\n", "site 的權限必須恰為")
        self.broken("      issues: write\n", "", "site 的權限必須恰為")

    def test_token_and_interpolation(self):
        self.broken("        run: python3 -m collector.site_watchdog",
                    "        env:\n          GH_TOKEN: ${{ github.token }}\n        run: python3 -m collector.site_watchdog",
                    "token 只能出現在執行 tools/alert_issue.sh 的步驟")
        self.broken('"$DETAIL"', '"${{ steps.state.outputs.detail }}"', "run: 不得直接內插")

    def test_steps(self):
        self.broken("python3 -m collector.site_watchdog", "true", "site 缺少步驟:判定")
        self.broken("bash tools/alert_issue.sh site-stale", "bash tools/alert_issue.sh collector-failure", "site 缺少步驟:開關告警單")
        self.broken("  site:\n", "  check:\n", "找不到名為 site 的 job")

    def test_data_quality_steps(self):   # M3 第 11 張
        self.broken("python3 -m collector.data_quality site", "true", "site 缺少步驟:資料品質判定")
        self.broken("bash tools/alert_issue.sh data-quality", "bash tools/alert_issue.sh site-stale", "site 缺少步驟:開關資料品質單")
        second = self.text.rindex("SITE_URL: https://")
        other = self.text[:second] + "SITE_URL: https://example.github.io/other/data/latest.json" + self.text[self.text.index("\n", second):]
        self.assertTrue(any("同一個 SITE_URL" in f for f in violations(other)), violations(other))
        quality = self.text.index("      - name: Decide data quality")
        no_always = self.text[:quality] + self.text[quality:].replace("        if: always()\n", "", 1)
        self.assertTrue(any("if: always()" in f for f in violations(no_always)), violations(no_always))
        alert = self.text.index("      - name: Open or close the data-quality issue")
        alert_no_always = self.text[:alert] + self.text[alert:].replace("        if: always()\n", "", 1)
        self.assertTrue(any("if: always()" in f for f in violations(alert_no_always)), violations(alert_no_always))
        self.broken("STATE: ${{ steps.quality.outputs.state }}", "STATE: ${{ steps.state.outputs.state }}",
                    "資料品質的開單步驟必須取 steps.quality.outputs.state")
        self.broken("DETAIL: ${{ steps.quality.outputs.detail }}", "DETAIL: ${{ steps.state.outputs.detail }}",
                    "資料品質的開單步驟必須取 steps.quality.outputs.detail")
        self.broken("        id: quality\n", "", "資料品質的判定步驟必須是 id: quality")
        self.broken('python3 -m collector.data_quality site >> "$GITHUB_OUTPUT"', "python3 -m collector.data_quality site",
                    "資料品質的判定步驟必須是 id: quality")
        self.broken("        id: state\n", "", "站台過期的判定步驟必須是 id: state")
        swapped_token = self.text.replace("        run: python3 -m collector.data_quality site",
                                          "        run: GH_TOKEN=${{ github.token }} python3 -m collector.data_quality site", 1)
        self.assertTrue(any("token 只能出現在" in f for f in violations(swapped_token)), violations(swapped_token))

    def test_site_url(self):
        self.broken("SITE_URL: https://", "SITE_URL: http://", "判定步驟必須以 env 給 SITE_URL")
        self.broken("data/latest.json\n", "data/run-status.json\n", "判定步驟必須以 env 給 SITE_URL")


if __name__ == "__main__":
    unittest.main()
