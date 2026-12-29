"""站台看門狗工作流程的性質(M3 第 02 張;SPEC §11;AC-O05)。

  - 觸發恰為 schedule、workflow_dispatch 與 push;排程恰為 `41 */6 * * *`(每 6 小時,避開整點與收集的 :23);
    push 只限 main 且只限 `.github/rulesets/**`(規則集定義檔一改就比對一次;M3 第 08 張);
  - 自己一個併發群組、不取消進行中的執行(與收集工作流程不同群組,互不取代);
  - 一個 job `site`:逾時 5 分鐘;權限恰為 contents: read 與 issues: write;
  - 先判定(collector.site_watchdog)再開關單(tools/alert_issue.sh site-stale);
  - 站台網址直接寫在判定步驟的 env(擁有者 2026-11-24 裁示),必須是 https 並指向 data/latest.json;
  - 資料品質(M3 第 11 張;SPEC §11 `data-quality`):同一個 job 接著判公開站台的資料品質(collector.data_quality site)
    再開關單(tools/alert_issue.sh data-quality);兩個判定用同一個站台網址;前一組步驟失敗時這一組仍要執行(各判各的);
  - token 只在執行 tools/alert_issue.sh 的步驟;`run:` 不得直接內插 `${{ }}`(說明文字含站台回應的內容,只能經 env)。
  - 另一個 job `repo`(M3 第 08 張;SPEC §10.2;AC-G11):逾時 5 分鐘;權限恰為 contents: read、issues: write、pages: read、actions: read(Actions 用量量測,M3 第 14 張);
    兩組「判定(collector.repo_guard <模式>)→ 開關單(tools/alert_issue.sh <種類>)」依序是規則集、Pages 來源,
    各自的輸出接到各自的開單步驟;第一步以外都 if: always();`secrets.RULESET_READ_TOKEN` 只綁在規則集的判定步驟。
    儲存庫已公開(M4 第 39 張;SPEC §3.5):不得再有可見性的判定與 `repo-visibility` 單;Actions 用量只量測、
    排在最後、不得接開單腳本(公開庫的標準執行機不計費)。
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
    if triggers != {"schedule", "workflow_dispatch", "push"}:
        v.append(f"觸發必須恰為 schedule、workflow_dispatch 與 push,實際 {sorted(triggers)}")
    push = re.search(r"^  push:\n((?:    .*\n|\n)*)", on.group(1) if on else "", re.M)
    push_block = push.group(1) if push else ""
    paths = re.findall(r"^      - [\"']?([^\"'\n]+)[\"']?\s*$", push_block, re.M)
    if not re.search(r"^    branches: \[main\]\s*$", push_block, re.M) or paths != [".github/rulesets/**"]:
        v.append("push 觸發必須只限 main 且只限 .github/rulesets/**")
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
    return v + repo_violations(body)


# actions: read 給 Actions 用量量測讀本庫的執行與 job(M3 第 14 張);只讀
REPO_PERMISSIONS = {"contents: read", "issues: write", "pages: read", "actions: read"}
# (判定執行的模組與模式, 步驟 id, 開單的種類, 說法)
REPO_CHECKS = (("collector.repo_guard ruleset", "ruleset", "ruleset-drift", "規則集"),
               ("collector.repo_guard pages", "pages", "pages-source", "Pages 來源"))
# 儲存庫公開後移除的告警(M4 第 39 張):這些字樣不得再出現在工作流程裡
RETIRED = ("collector.repo_guard visibility", "alert_issue.sh repo-visibility", "alert_issue.sh actions-usage")
USAGE_COMMAND = 'python3 -m collector.actions_usage >> "$GITHUB_OUTPUT"'
READ_TOKEN = "secrets.RULESET_READ_TOKEN"


def repo_violations(body):
    """`repo` job(M3 第 08 張)。`body` 已去掉註解。"""
    m = re.search(r"^  repo:\n((?:    .*\n|\n)*)", body + "\n", re.M)
    if not m:
        return ["找不到名為 repo 的 job"]
    block, v = m.group(1), []
    if not re.search(r"^    timeout-minutes: 5\s*$", block, re.M):
        v.append("repo 的逾時必須是 5 分鐘")
    pm = re.search(r"^    permissions:\n((?:      .*\n)+)", block, re.M)
    entries = {ln.strip() for ln in pm.group(1).splitlines()} if pm else set()
    if entries != REPO_PERMISSIONS:
        v.append(f"repo 的權限必須恰為 {sorted(REPO_PERMISSIONS)},實際 {sorted(entries)}")
    steps = re.split(r"^      - ", block, flags=re.M)[1:]
    order = []
    for command, step_id, kind, label in REPO_CHECKS:
        decide = next((n for n, s in enumerate(steps) if f"{command} " in s), -1)
        alert = next((n for n, s in enumerate(steps) if f"tools/alert_issue.sh {kind} " in s), -1)
        if decide < 0 or alert < 0:
            v.append(f"repo 缺少{label}的判定或開單步驟")
            continue
        order.extend([decide, alert])
        if not re.search(rf"^\s+id: {step_id}\s*$", steps[decide], re.M) or '>> "$GITHUB_OUTPUT"' not in steps[decide]:
            v.append(f"{label}的判定步驟必須是 id: {step_id} 並把輸出導向 $GITHUB_OUTPUT")
        for name in ("state", "detail"):
            if not re.search(rf"^\s+{name.upper()}: \$\{{\{{ steps\.{step_id}\.outputs\.{name} \}}\}}\s*$", steps[alert], re.M):
                v.append(f"{label}的開單步驟必須取 steps.{step_id}.outputs.{name}")
        for at in (decide, alert):
            if not re.search(r"^\s+GH_REPO: \$\{\{ github\.repository \}\}\s*$", steps[at], re.M):
                v.append(f"{label}的步驟必須以 env 給 GH_REPO")
            if not re.search(r"^\s+GH_TOKEN: \$\{\{ github\.token \}\}\s*$", steps[at], re.M):
                v.append(f"{label}的步驟必須以 env 給 GH_TOKEN(工作流程自己的權杖)")
    # 確認清單覆核(M3 第 09 張):讀庫內的診斷檔,判定步驟不連網、拿不到 token。
    # 明細只寫進 runner 的暫存檔、由開單腳本從檔案讀:不得經步驟輸出或環境變數(Actions 會把步驟的 env 印在日誌開頭)
    body_file = '"$RUNNER_TEMP/confirmation-review-body.md"'
    decide = next((n for n, s in enumerate(steps) if "collector.confirmation_review " in s), -1)
    alert = next((n for n, s in enumerate(steps) if "tools/alert_issue.sh confirmation-review " in s), -1)
    if decide < 0 or alert < 0:
        v.append("repo 缺少確認清單覆核的判定或開單步驟")
    else:
        order += [decide, alert]
        decide_run = steps[decide].split("        run:", 1)[1] if "        run:" in steps[decide] else ""
        alert_run = steps[alert].split("        run:", 1)[1] if "        run:" in steps[alert] else ""
        if (not re.search(r"^\s+id: confirmations\s*$", steps[decide], re.M)
                or 'python3 -m collector.confirmation_review >> "$GITHUB_OUTPUT"' not in decide_run):
            v.append("確認清單覆核的判定步驟必須是 id: confirmations 並把輸出導向 $GITHUB_OUTPUT")
        if f"python3 -m collector.confirmation_review body > {body_file}" not in decide_run:
            v.append("確認清單覆核的明細必須導向 runner 暫存檔")
        if TOKEN_REF.search(steps[decide]):
            v.append("確認清單覆核的判定步驟不得拿到 token(它只讀庫內的檔案)")
        for name in ("state", "detail"):
            if not re.search(rf"^\s+{name.upper()}: \$\{{\{{ steps\.confirmations\.outputs\.{name} \}}\}}\s*$", steps[alert], re.M):
                v.append(f"確認清單覆核的開單步驟必須取 steps.confirmations.outputs.{name}")
        if f"BODY_FILE={body_file} bash tools/alert_issue.sh confirmation-review " not in alert_run:
            v.append("確認清單覆核的開單步驟必須以 BODY_FILE 指向同一個暫存檔")
        if re.search(r"outputs\.body|^\s+BODY(_FILE)?:", block, re.M) or "$BODY\"" in alert_run or "$BODY " in alert_run:
            v.append("明細不得經步驟輸出或環境變數傳遞(會印在日誌裡)")
        if re.search(r"\bcat\b|\becho\b|\btee\b", decide_run + alert_run):
            v.append("確認清單覆核的步驟不得把明細印到日誌")
    # Actions 用量(M3 第 14 張;M4 第 39 張改為只量測):排在最後(量得慢也擠不掉前面的告警),不接開單腳本
    usage = next((n for n, s in enumerate(steps) if "collector.actions_usage" in s), -1)
    if usage < 0 or USAGE_COMMAND not in steps[usage] or not re.search(r"^\s+id: usage\s*$", steps[usage], re.M):
        v.append("repo 缺少 Actions 用量的量測步驟(id: usage,輸出導向 $GITHUB_OUTPUT)")
    else:
        order.append(usage)
        for name, ref in (("GH_REPO", "github.repository"), ("GH_TOKEN", "github.token")):
            if not re.search(rf"^\s+{name}: \$\{{\{{ {re.escape(ref)} \}}\}}\s*$", steps[usage], re.M):
                v.append(f"Actions 用量的量測步驟必須以 env 給 {name}")
    for gone in RETIRED:
        if gone in block:
            v.append(f"儲存庫已公開,不得再有這個告警:{gone}")
    if order != sorted(order):
        v.append("repo 的步驟順序必須是 規則集 → Pages 來源 → 確認清單覆核 → Actions 用量,每項先判定再開關單")
    for n in order[1:]:
        if not re.search(r"^        if: always\(\)\s*$", steps[n], re.M):
            v.append("repo 第一步以外的步驟必須 if: always()(前一項失敗時後面的仍要判)")
            break
    for n, step in enumerate(steps):
        run = step.split("        run:", 1)[1] if "        run:" in step else ""
        if "${{" in run:
            v.append("repo 的 run: 不得直接內插 ${{ }}(只能經 env)")
        if READ_TOKEN in step and "collector.repo_guard ruleset " not in step:
            v.append("RULESET_READ_TOKEN 只能綁在規則集的判定步驟")
    ruleset_step = next((s for s in steps if "collector.repo_guard ruleset " in s), "")
    if not re.search(r"^\s+RULESET_READ_TOKEN: \$\{\{ secrets\.RULESET_READ_TOKEN \}\}\s*$", ruleset_step, re.M):
        v.append("規則集的判定步驟必須以 env 綁 RULESET_READ_TOKEN")
    if body.count(READ_TOKEN) != 1:
        v.append("RULESET_READ_TOKEN 在整個工作流程只能出現一次")
    if re.search(r"secrets\s*\[|toJSON\(\s*secrets", body):
        v.append("不得以 secrets[...] 或 toJSON(secrets) 取用機密(繞過逐一綁定的檢查)")
    # 三項各判各的:整個 job 或個別步驟不得被跳過或吞掉失敗
    if re.search(r"^    (?:needs|if):", block, re.M):
        v.append("repo 不得有 needs 或 job 層級的 if(site 失敗時 repo 仍要判)")
    if "continue-on-error" in block:
        v.append("repo 的步驟不得 continue-on-error(判定失敗要看得見)")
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
        self.broken("  workflow_dispatch:", "  pull_request:", "觸發必須恰為")
        self.broken("    branches: [main]\n", "", "push 觸發必須只限 main")
        self.broken('      - ".github/rulesets/**"\n', '      - ".github/**"\n', "push 觸發必須只限 main")
        self.broken('      - ".github/rulesets/**"\n', '      - ".github/rulesets/**"\n      - "docs/**"\n', "push 觸發必須只限 main")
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

    def test_repo_job(self):   # M3 第 08 張
        self.broken("  repo:\n", "  guard:\n", "找不到名為 repo 的 job")
        repo_at = self.text.index("  repo:\n")

        def in_repo(old, new, expect, count=1):
            self.assertIn(old, self.text[repo_at:], old)
            found = violations(self.text[:repo_at] + self.text[repo_at:].replace(old, new, count))
            self.assertTrue(any(expect in f for f in found), f"{expect!r} 沒被抓到:{found}")
        in_repo("    timeout-minutes: 5\n", "    timeout-minutes: 30\n", "repo 的逾時必須是 5 分鐘")
        in_repo("      pages: read\n", "      pages: write\n", "repo 的權限必須恰為")
        in_repo("      actions: read\n", "      actions: write\n", "repo 的權限必須恰為")
        in_repo("      actions: read\n", "", "repo 的權限必須恰為")
        in_repo(USAGE_COMMAND, "true", "repo 缺少 Actions 用量的量測步驟")
        in_repo("        id: usage\n", "", "repo 缺少 Actions 用量的量測步驟")
        # 儲存庫已公開(M4 第 39 張):移除的告警不得回來
        usage_alert = ("      - name: Open or close the Actions-usage issue\n        if: always()\n        env:\n"
                       "          GH_TOKEN: ${{ github.token }}\n          GH_REPO: ${{ github.repository }}\n"
                       "          STATE: ${{ steps.usage.outputs.state }}\n          DETAIL: ${{ steps.usage.outputs.detail }}\n"
                       '        run: bash tools/alert_issue.sh actions-usage "$STATE" "$DETAIL"\n')
        found = violations(self.text.rstrip("\n") + "\n" + usage_alert)
        self.assertTrue(any("alert_issue.sh actions-usage" in f for f in found), found)
        in_repo("python3 -m collector.repo_guard pages ", "python3 -m collector.repo_guard visibility ",
                "不得再有這個告警:collector.repo_guard visibility")
        in_repo("bash tools/alert_issue.sh pages-source ", "bash tools/alert_issue.sh repo-visibility ",
                "不得再有這個告警:alert_issue.sh repo-visibility")
        usage_at = self.text.index("      # Actions 用量(M3 第 14 張;")
        review_at = self.text.index("      # 確認清單覆核(M3 第 09 張;")
        moved = self.text[:review_at] + self.text[usage_at:].rstrip("\n") + "\n" + self.text[review_at:usage_at]
        self.assertTrue(any("repo 的步驟順序必須是" in f for f in violations(moved)), "用量排在確認清單覆核之前要被抓到")
        for command, step_id, kind, label in REPO_CHECKS:
            in_repo(f"python3 -m {command} ", "true ", f"repo 缺少{label}的判定或開單步驟")
            in_repo(f"bash tools/alert_issue.sh {kind} ", "bash tools/alert_issue.sh site-stale ", f"repo 缺少{label}的判定或開單步驟")
            in_repo(f"        id: {step_id}\n", "", f"{label}的判定步驟必須是 id: {step_id}")
            in_repo(f'python3 -m {command} >> "$GITHUB_OUTPUT"', f"python3 -m {command} ",
                    f"{label}的判定步驟必須是 id: {step_id}")
            other = next(i for _, i, _, _ in REPO_CHECKS if i != step_id)
            in_repo(f"STATE: ${{{{ steps.{step_id}.outputs.state }}}}", f"STATE: ${{{{ steps.{other}.outputs.state }}}}",
                    f"{label}的開單步驟必須取 steps.{step_id}.outputs.state")
            in_repo(f"DETAIL: ${{{{ steps.{step_id}.outputs.detail }}}}", f"DETAIL: ${{{{ steps.{other}.outputs.detail }}}}",
                    f"{label}的開單步驟必須取 steps.{step_id}.outputs.detail")
        in_repo("          GH_REPO: ${{ github.repository }}\n", "", "的步驟必須以 env 給 GH_REPO")
        in_repo("          GH_TOKEN: ${{ github.token }}\n", "", "的步驟必須以 env 給 GH_TOKEN")
        in_repo("        if: always()\n", "", "repo 第一步以外的步驟必須 if: always()")
        in_repo('"$DETAIL"', '"${{ steps.ruleset.outputs.detail }}"', "repo 的 run: 不得直接內插")
        in_repo("          RULESET_READ_TOKEN: ${{ secrets.RULESET_READ_TOKEN }}\n", "", "規則集的判定步驟必須以 env 綁 RULESET_READ_TOKEN")
        pages_step = "        id: pages\n        if: always()\n        env:\n          GH_TOKEN: ${{ github.token }}\n"   # 規則集以外的步驟
        in_repo(pages_step, pages_step.replace("github.token", "secrets.RULESET_READ_TOKEN"),
                "RULESET_READ_TOKEN 只能綁在規則集的判定步驟")
        in_repo("          RULESET_READ_TOKEN: ${{ secrets.RULESET_READ_TOKEN }}\n",
                "          RULESET_READ_TOKEN: ${{ secrets['RULESET_READ_TOKEN'] }}\n", "不得以 secrets[...]")
        in_repo("          GH_REPO: ${{ github.repository }}\n", "          GH_REPO: ${{ github.repository }}\n          ALL: ${{ toJSON(secrets) }}\n",
                "不得以 secrets[...]")
        in_repo("    timeout-minutes: 5\n", "    timeout-minutes: 5\n    needs: site\n", "repo 不得有 needs")
        in_repo("    timeout-minutes: 5\n", "    timeout-minutes: 5\n    if: github.event_name == 'schedule'\n", "repo 不得有 needs")
        in_repo("        id: pages\n", "        id: pages\n        continue-on-error: true\n", "不得 continue-on-error")
        # 確認清單覆核(M3 第 09 張)
        in_repo("          python3 -m collector.confirmation_review >> ", "          true >> ", "確認清單覆核的判定步驟必須是 id: confirmations")
        in_repo("bash tools/alert_issue.sh confirmation-review ", "bash tools/alert_issue.sh ruleset-drift ", "repo 缺少確認清單覆核的判定或開單步驟")
        in_repo("        id: confirmations\n", "", "確認清單覆核的判定步驟必須是 id: confirmations")
        in_repo('python3 -m collector.confirmation_review body > "$RUNNER_TEMP/confirmation-review-body.md"',
                'python3 -m collector.confirmation_review body', "確認清單覆核的明細必須導向 runner 暫存檔")
        in_repo('python3 -m collector.confirmation_review body > "$RUNNER_TEMP/confirmation-review-body.md"',
                'python3 -m collector.confirmation_review body > docs/data/body.md', "確認清單覆核的明細必須導向 runner 暫存檔")
        in_repo("        id: confirmations\n", "        id: confirmations\n        env:\n          GH_TOKEN: ${{ github.token }}\n",
                "確認清單覆核的判定步驟不得拿到 token")
        for name in ("state", "detail"):
            in_repo(f"{name.upper()}: ${{{{ steps.confirmations.outputs.{name} }}}}", f"{name.upper()}: ${{{{ steps.pages.outputs.{name} }}}}",
                    f"確認清單覆核的開單步驟必須取 steps.confirmations.outputs.{name}")
        in_repo('BODY_FILE="$RUNNER_TEMP/confirmation-review-body.md" bash', 'bash', "確認清單覆核的開單步驟必須以 BODY_FILE 指向同一個暫存檔")
        in_repo('BODY_FILE="$RUNNER_TEMP/confirmation-review-body.md" bash', 'BODY_FILE="$RUNNER_TEMP/other.md" bash',
                "確認清單覆核的開單步驟必須以 BODY_FILE 指向同一個暫存檔")
        in_repo("          DETAIL: ${{ steps.confirmations.outputs.detail }}\n",
                "          DETAIL: ${{ steps.confirmations.outputs.detail }}\n          BODY: ${{ steps.confirmations.outputs.body }}\n",
                "明細不得經步驟輸出或環境變數傳遞")
        in_repo("          DETAIL: ${{ steps.confirmations.outputs.detail }}\n",
                "          DETAIL: ${{ steps.confirmations.outputs.detail }}\n          BODY_FILE: /tmp/x\n", "明細不得經步驟輸出或環境變數傳遞")
        in_repo('python3 -m collector.confirmation_review body > "$RUNNER_TEMP/confirmation-review-body.md"',
                'python3 -m collector.confirmation_review body > "$RUNNER_TEMP/confirmation-review-body.md"\n          cat "$RUNNER_TEMP/confirmation-review-body.md"',
                "不得把明細印到日誌")
        for step_name in ("Decide confirmation review", "Open, update, or close the confirmation-review issue"):
            at = self.text.index(f"      - name: {step_name}")
            no_always = self.text[:at] + self.text[at:].replace("        if: always()\n", "", 1)
            self.assertTrue(any("if: always()" in f for f in violations(no_always)), (step_name, violations(no_always)))
        # 順序:把 Pages 來源那一組搬到規則集之前
        ruleset_at = self.text.index("      - name: Decide ruleset drift")
        pages_at = self.text.index("      - name: Decide Pages source")
        review_step_at = self.text.index("      # 確認清單覆核(M3 第 09 張;")
        moved = self.text[:ruleset_at] + self.text[pages_at:review_step_at] + self.text[ruleset_at:pages_at] + self.text[review_step_at:]
        self.assertTrue(any("步驟順序必須是" in f for f in violations(moved)), violations(moved))

    def test_site_url(self):
        self.broken("SITE_URL: https://", "SITE_URL: http://", "判定步驟必須以 env 給 SITE_URL")
        self.broken("data/latest.json\n", "data/run-status.json\n", "判定步驟必須以 env 給 SITE_URL")


if __name__ == "__main__":
    unittest.main()
