"""收集工作流程的性質(第 23 張;SPEC §3.4、§7.4、§10.2、INV-41、INV-49、INV-53;AC-P07、AC-G05)。

  - 排程恰為 `23 0 * * *` 與 `23 11 * * *`(臺北 08:23、19:23),另可手動觸發;
  - 收集 job 逾時 40 分鐘;併發群組 `cancel-in-progress: false`(只保留一個等待中的執行);只在 main 上執行;
  - collect job 的權限恰為 contents: read(SPEC §10.2:寫入權限只在提交 job);
  - 機密與 GITHUB_TOKEN / GH_TOKEN:執行測試的步驟不得取用任何一個(INV-53:測試只用固定資料);
    收集步驟(`collector.collect_job`)只准以 `NAME: ${{ secrets.NAME }}`(同名)**恰好**綁定白名單 `SOURCE_KEYS`
    (M4 第 20 張,擁有者 2026-12-04 裁示),白名單外的機密與 token 一律不得取用(收集步驟解析外部 feed)。
    job 層與工作流程層的 `env:` 綁定機密,由 test_workflow_hygiene 對所有工作流程擋下,本檔不重複;
  - 步驟順序:測試與編譯檢查 → 收集與公開守門(`collector.collect_job`)→ 上傳產物;
  - 上傳只在前面全部成功時執行(不得 always() / continue-on-error),內容為 docs/data/ 與 state/(排除來源帳的人工檔),保留 7 天;
  - 收集步驟不得把 stderr 丟掉(確認清單警示只寫到 stderr);`2>&1` 併進 stdout 仍保留,可以。
  - 提交 job(第 24 張):`needs: collect`、只在 main、逾時 30 分鐘、權限恰為 contents / pull-requests / actions 寫入;
    不得執行解析外部 feed 的程式(collector.pipeline / collect_job);token 只能出現在執行 tools/commit_data.sh 的
    步驟本身的 env;步驟順序為 清掉舊封存 → 清掉舊新鮮度檔 → 下載產物 → 人工檔以 main 為準 → 公開守門 → 封存下限保護 → 提交(下載只新增、覆寫,
    不會刪檔:M2 第 03 張先清掉 `docs/data/archive/`,收集 job 依保留天數刪掉的月份才會跟著提交;第 04 張先刪
    `state/source-freshness.json`,收集 job 遷入歷史檔後刪掉的舊檔才會跟著提交)。
  - 告警 job(M3 第 01 張;SPEC §11、AC-O04、AC-O06、AC-O07):`needs: [collect, commit]`、`if: always()` 且只在 main
    (收集或提交失敗、逾時時仍會執行;排隊中被取代的執行整輪不會開始,所以不開單)、逾時 5 分鐘、
    權限恰為 contents: read 與 issues: write;不執行收集程式;token 只在執行 tools/alert_issue.sh 的步驟;
    先判定(collector.alert_state)再開關單;判定要的每個輸入(兩個 job 的結果、collector.alert_state 列出的每個步驟的結果、
    提交腳本寫出的 reason / pr / branch)都由 `needs.*` 經 env 傳入,collect 與 commit 兩個 job 也確實宣告了這些輸出;
    `run:` 裡不得直接內插 `${{ }}`(說明文字含 PR 網址等外來內容,只能經 env)。
衛生檢查(SHA 固定、頂層 permissions: {}、persist-credentials: false…)由 test_workflow_hygiene 對所有工作流程套用。
只用標準函式庫(INV-70):以文字比對檢查。每項檢查都有「應通過」與「應失敗」的測試。
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from workflow_lint import strip_comments  # noqa: E402

from collector import alert_state, greynoise, http_fetch, nvd  # noqa: E402

WORKFLOW = ROOT / ".github" / "workflows" / "collect.yml"
SPEC = ROOT / "SPEC.md"
# 收集步驟准許綁定的來源金鑰(M4 第 20 張,擁有者 2026-12-04 裁示白名單);單一來源在收集器端(curl 子程序也據此剔除)
SOURCE_KEYS = set(http_fetch.SOURCE_KEY_ENVS)

CRONS = {"23 0 * * *", "23 11 * * *"}
# 來源帳的人工檔只由分析師經 PR 改:不隨產物走(收集期間 main 上的人工檔若更新了,舊產物會把它蓋回去;M3 第 10 張)
UPLOAD_PATHS = ["docs/data/", "state/", "!state/source-ledger-manual.json"]     # 有順序:樣式依序套用,排除要在 state/ 之後
STEP_ORDER = (("unittest discover", "測試"), ("collector.collect_job", "收集與公開守門"), ("upload-artifact@", "上傳產物"))
COMMIT_PERMISSIONS = {"contents: write", "pull-requests: write", "actions: write"}
COMMIT_ORDER = (("rm -rf docs/data/archive", "清掉舊封存"), ("rm -f state/source-freshness.json", "清掉舊新鮮度檔"),
                ("download-artifact@", "下載產物"), ("git checkout HEAD -- state/source-ledger-manual.json", "人工檔以 main 為準"),
                ("collector.public_gate", "公開守門"),
                ("collector.commit_guard", "封存下限保護"), ("tools/commit_data.sh", "提交"))
ALERT_PERMISSIONS = {"contents: read", "issues: write"}
ALERT_ORDER = (("collector.alert_state", "判定"), ("tools/alert_issue.sh", "開關告警單"))
# 告警 job 的 env → 它必須取自哪個運算式;步驟代號以 collector.alert_state 為準(那邊多一個步驟,這裡就要求多一條線)
ALERT_INPUTS = {
    "COLLECT_RESULT": "needs.collect.result", "COMMIT_RESULT": "needs.commit.result",
    **{f"STEP_{name.upper()}": f"needs.collect.outputs.{name}" for name in alert_state.COLLECT_STEPS},
    **{f"STEP_{name.upper()}": f"needs.commit.outputs.{name}" for name in alert_state.COMMIT_STEPS},
    "REASON": "needs.commit.outputs.reason", "PR": "needs.commit.outputs.pr", "BRANCH": "needs.commit.outputs.branch",
}
# job 輸出 → 它必須取自哪個運算式(步驟的結果用 outcome:conclusion 會被 continue-on-error 改寫)
JOB_OUTPUTS = {
    "collect": {name: f"steps.{name}.outcome" for name in alert_state.COLLECT_STEPS},
    "commit": {**{name: f"steps.{name}.outcome" for name in alert_state.COMMIT_STEPS},
               **{key: f"steps.commit.outputs.{key}" for key in ("reason", "pr", "branch")}},
}
# 步驟代號 → 該步驟必須執行的東西(代號貼錯步驟時,告警單會說錯失敗的地方)
STEP_IDS = {"collect": {"tests": "unittest discover", "collect": "collector.collect_job", "upload": "upload-artifact@"},
            "commit": {"gate": "collector.public_gate", "guard": "collector.commit_guard", "commit": "tools/commit_data.sh"}}
SOURCE_KEY_BINDING = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*):\s*\$\{\{\s*secrets\.([A-Za-z0-9_]+)\s*\}\}\s*$")
CODE_SECRET_REF = re.compile(r"secrets\s*(\.|\[)|GITHUB_TOKEN|GH_TOKEN|github\.token")
TOKEN_REF = re.compile(r"secrets\s*(\.|\[)|GITHUB_TOKEN|GH_TOKEN|GIT_TOKEN|github\.token")


def _job_block(body, job):
    m = re.search(rf"^  {re.escape(job)}:\n((?:    .*\n|\n)*)", body + "\n", re.M)
    return m.group(1) if m else ""


def _steps(block):
    """job 區塊 → 各步驟的文字(以「      - 」開頭切開)。"""
    parts = re.split(r"^      - ", block, flags=re.M)
    return parts[1:]


def _source_key_violations(step):
    """收集步驟:每個提到機密或 token 的行都必須是白名單內的同名綁定,且白名單恰好綁齊(M4 第 20 張)。"""
    v, bound = [], set()
    for line in step.splitlines():
        if not CODE_SECRET_REF.search(line):
            continue
        m = SOURCE_KEY_BINDING.match(line)
        if m and m.group(1) == m.group(2) and m.group(1) in SOURCE_KEYS:
            bound.add(m.group(1))
        else:
            v.append(f"收集步驟只准以同名 secrets.<NAME> 綁定白名單內的來源金鑰,不得取用其他機密或 token:{line.strip()}")
    if bound != SOURCE_KEYS:
        v.append(f"收集步驟必須恰好綁定來源金鑰 {sorted(SOURCE_KEYS)},缺少 {sorted(SOURCE_KEYS - bound)}")
    return v


def violations(text):
    body = strip_comments(text)
    v = []
    on = re.search(r"^on:\n((?:  .*\n|\n)+)", body + "\n", re.M)
    triggers = set(re.findall(r"^  ([a-z_]+):", on.group(1), re.M)) if on else set()
    if triggers != {"schedule", "workflow_dispatch"}:
        v.append(f"觸發必須恰為 schedule 與 workflow_dispatch,實際 {sorted(triggers)}")
    crons = set(re.findall(r"cron:\s*[\"']([^\"']+)[\"']", on.group(1))) if on else set()
    if crons != CRONS:
        v.append(f"排程必須恰為 {sorted(CRONS)},實際 {sorted(crons)}")
    cm = re.search(r"^concurrency:\n((?:  .*\n)+)", body + "\n", re.M)
    if not cm or {ln.strip() for ln in cm.group(1).splitlines()} != {"group: collect", "cancel-in-progress: false"}:
        v.append("併發必須是 group: collect、cancel-in-progress: false")
    block = _job_block(body, "collect")
    if not block:
        return v + ["找不到名為 collect 的 job"]
    if not re.search(r"^    timeout-minutes: 40\s*$", block, re.M):
        v.append("collect 的逾時必須是 40 分鐘")
    if not re.search(r"^    if: github\.ref == (['\"])refs/heads/main\1\s*$", block, re.M):
        v.append("collect 必須限定 if: github.ref == 'refs/heads/main'")
    pm = re.search(r"^    permissions:\n((?:      .*\n)+)", block, re.M)
    entries = {ln.strip() for ln in pm.group(1).splitlines()} if pm else set()
    if entries != {"contents: read"}:
        v.append(f"collect 的權限必須恰為 contents: read(寫入權限只在 commit job,§10.2),實際 {sorted(entries)}")
    steps = _steps(block)
    for step in steps:
        if "collector.collect_job" in step:
            v += _source_key_violations(step)
        elif ("unittest" in step or "collector." in step) and CODE_SECRET_REF.search(step):
            v.append("執行測試或收集器的步驟不得取用機密或 GITHUB_TOKEN(INV-49、INV-53)")
        if "collector.collect_job" in step and re.search(r"/dev/null|2>(?!&1)|&>|continue-on-error", step):
            v.append("收集步驟不得丟掉 stderr,也不得 continue-on-error")
    pos = [next((n for n, s in enumerate(steps) if key in s), -1) for key, _ in STEP_ORDER]
    for (_, label), at in zip(STEP_ORDER, pos):
        if at < 0:
            v.append(f"collect 缺少步驟:{label}")
    if all(at >= 0 for at in pos):
        if pos != sorted(pos):
            v.append("collect 的步驟順序必須是 測試 → 收集與公開守門 → 上傳產物")
        upload = steps[pos[2]]
        if re.search(r"^\s+if:", upload, re.M) or "continue-on-error" in upload:
            v.append("上傳步驟只能在前面全部成功時執行(不得另設 if: 或 continue-on-error)")
        paths = re.search(r"path: \|\n((?:\s{12}.*\n)+)", upload + "\n")
        if not paths or [p.strip() for p in paths.group(1).splitlines()] != UPLOAD_PATHS:
            v.append("上傳內容必須恰為 docs/data/ 與 state/,並排除來源帳的人工檔")
        if not re.search(r"retention-days: 7\s*$", upload, re.M):
            v.append("上傳產物必須保留 7 天(retention-days: 7)")
    return v + commit_violations(body) + alert_violations(body)


def _expr(name, source):
    return re.compile(rf"^\s+{re.escape(name)}: \$\{{\{{ {re.escape(source)} \}}\}}\s*$", re.M)


def alert_violations(body):
    block = _job_block(body, "alert")
    if not block:
        return ["找不到名為 alert 的 job"]
    v = []
    if not re.search(r"^    needs: \[collect, commit\]\s*$", block, re.M):
        v.append("alert 必須 needs: [collect, commit]")
    if not re.search(r"^    if: always\(\) && github\.ref == (['\"])refs/heads/main\1\s*$", block, re.M):
        v.append("alert 必須是 if: always() && github.ref == 'refs/heads/main'")
    if not re.search(r"^    timeout-minutes: 5\s*$", block, re.M):
        v.append("alert 的逾時必須是 5 分鐘")
    pm = re.search(r"^    permissions:\n((?:      .*\n)+)", block, re.M)
    entries = {ln.strip() for ln in pm.group(1).splitlines()} if pm else set()
    if entries != ALERT_PERMISSIONS:
        v.append(f"alert 的權限必須恰為 {sorted(ALERT_PERMISSIONS)},實際 {sorted(entries)}")
    steps = _steps(block)
    for step in steps:
        if "collector.pipeline" in step or "collector.collect_job" in step:
            v.append("alert 不得執行收集程式")
        if TOKEN_REF.search(step) and "tools/alert_issue.sh" not in step:
            v.append("token 只能出現在執行 tools/alert_issue.sh 的步驟")
        run = step.split("        run:", 1)[1] if "        run:" in step else ""
        if "${{" in run:
            v.append("alert 的 run: 不得直接內插 ${{ }}(只能經 env)")
    pos = [next((n for n, s in enumerate(steps) if key in s), -1) for key, _ in ALERT_ORDER]
    for (_, label), at in zip(ALERT_ORDER, pos):
        if at < 0:
            v.append(f"alert 缺少步驟:{label}")
    if all(at >= 0 for at in pos) and pos != sorted(pos):
        v.append("alert 的步驟順序必須是 判定 → 開關告警單")
    decide = steps[pos[0]] if pos[0] >= 0 else ""
    for name, source in ALERT_INPUTS.items():
        if not _expr(name, source).search(decide):
            v.append(f"alert 的判定步驟必須以 env 傳入 {name}: ${{{{ {source} }}}}")
    for job, outputs in JOB_OUTPUTS.items():
        job_block = _job_block(body, job)
        om = re.search(r"^    outputs:\n((?:      .*\n)+)", job_block, re.M)
        declared = om.group(1) if om else ""
        for name, source in outputs.items():
            if not _expr(name, source).search(declared):
                v.append(f"{job} 必須宣告輸出 {name}: ${{{{ {source} }}}}")
        for step_id, marker in STEP_IDS[job].items():
            owners = [s for s in _steps(job_block) if re.search(rf"^\s+id: {step_id}\s*$", s, re.M)]
            if len(owners) != 1 or marker not in owners[0]:
                v.append(f"{job} 的步驟代號 {step_id} 必須恰好標在執行 {marker} 的步驟上")
    return v


def commit_violations(body):
    block = _job_block(body, "commit")
    if not block:
        return ["找不到名為 commit 的 job"]
    v = []
    if not re.search(r"^    needs: collect\s*$", block, re.M):
        v.append("commit 必須 needs: collect")
    if not re.search(r"^    if: github\.ref == (['\"])refs/heads/main\1\s*$", block, re.M):
        v.append("commit 必須限定 if: github.ref == 'refs/heads/main'")
    if not re.search(r"^    timeout-minutes: 45\s*$", block, re.M):
        v.append("commit 的逾時必須是 45 分鐘")
    pm = re.search(r"^    permissions:\n((?:      .*\n)+)", block, re.M)
    entries = {ln.strip() for ln in pm.group(1).splitlines()} if pm else set()
    if entries != COMMIT_PERMISSIONS:
        v.append(f"commit 的權限必須恰為 {sorted(COMMIT_PERMISSIONS)},實際 {sorted(entries)}")
    steps = _steps(block)
    for step in steps:
        if "collector.pipeline" in step or "collector.collect_job" in step:
            v.append("commit 不得執行解析外部 feed 的程式(collector.pipeline / collect_job)")
        if TOKEN_REF.search(step) and "tools/commit_data.sh" not in step:
            v.append("token 只能出現在執行 tools/commit_data.sh 的步驟")
    pos = [next((n for n, s in enumerate(steps) if key in s), -1) for key, _ in COMMIT_ORDER]
    for (_, label), at in zip(COMMIT_ORDER, pos):
        if at < 0:
            v.append(f"commit 缺少步驟:{label}")
    if all(at >= 0 for at in pos) and pos != sorted(pos):
        v.append("commit 的步驟順序必須是 清掉舊封存 → 清掉舊新鮮度檔 → 下載產物 → 人工檔以 main 為準 → 公開守門 → 封存下限保護 → 提交")
    return v


def spec_plain_secrets(text):
    """SPEC §4.3 表中「種類」欄恰為 `Secret` 的名稱(`Secret（repo）`、`Secret（私有庫）`、`Variable…` 不算)。"""
    m = re.search(r"^### 4\.3 .*?\n(.*?)(?=^#{2,3} )", text, re.M | re.S)
    rows = re.findall(r"^\| `([A-Z0-9_]+)` \| ([^|]+?) \|", m.group(1), re.M) if m else []
    return {name for name, kind in rows if kind.strip() == "Secret"}


class SourceKeysMatchSpecTest(unittest.TestCase):
    def test_the_whitelist_is_the_plain_secret_rows_of_spec_4_3(self):
        names = spec_plain_secrets(SPEC.read_text(encoding="utf-8"))
        self.assertIn("NVD_API_KEY", names)                                       # 前提:讀得到表
        self.assertNotIn("HEALTHCHECK_PING_URL", names)                           # 「Secret（repo）」不算
        self.assertEqual(SOURCE_KEYS, names)

    def test_the_modules_read_their_keys_under_whitelisted_names(self):                    # M4 第 20 張
        """來源模組改了金鑰名稱、白名單沒跟著改時,收集步驟會綁錯名稱、模組讀不到金鑰。"""
        for module in (nvd, greynoise):
            with self.subTest(module=module.__name__):
                self.assertIn(module.KEY_ENV, SOURCE_KEYS)


class RealWorkflowTest(unittest.TestCase):
    def test_the_collect_workflow_has_no_violations(self):
        self.assertTrue(WORKFLOW.exists(), "找不到 .github/workflows/collect.yml")
        self.assertEqual(violations(WORKFLOW.read_text(encoding="utf-8")), [])


class HarmlessReformattingTest(unittest.TestCase):
    """無害的格式調整(縮排寬度、鍵的順序、引號、把 stderr 併進 stdout)不得被判成違規。"""

    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def passes(self, old, new):
        self.assertIn(old, self.text, f"真實工作流程裡找不到要改的片段:{old!r}")
        self.assertEqual(violations(self.text.replace(old, new, 1)), [])

    def test_upload_paths_with_wider_indentation(self):
        self.passes("            docs/data/\n            state/\n            !state/source-ledger-manual.json\n",
                    "              docs/data/\n              state/\n              !state/source-ledger-manual.json\n")

    def test_concurrency_keys_in_either_order(self):
        self.passes("  group: collect\n  cancel-in-progress: false\n", "  cancel-in-progress: false\n  group: collect\n")

    def test_double_quoted_ref(self):
        self.passes("    if: github.ref == 'refs/heads/main'", '    if: github.ref == "refs/heads/main"')

    def test_source_keys_in_any_order_and_without_inner_spaces(self):                          # M4 第 20 張
        nvd = "          NVD_API_KEY: ${{ secrets.NVD_API_KEY }}\n"
        greynoise = "          GREYNOISE_API_KEY: ${{ secrets.GREYNOISE_API_KEY }}\n"
        self.assertIn(nvd, self.text)
        self.assertEqual(violations(self.text.replace(nvd, "").replace(greynoise, greynoise + nvd, 1)), [])
        self.passes("NVD_API_KEY: ${{ secrets.NVD_API_KEY }}", "NVD_API_KEY: ${{secrets.NVD_API_KEY}}")

    def test_merging_stderr_into_stdout_keeps_it(self):
        self.passes("run: python -m collector.collect_job", "run: python -m collector.collect_job 2>&1")


class CheckerCatchesViolationsTest(unittest.TestCase):
    """把真實工作流程逐項改壞,檢查器都要抓到(否則上一項永遠綠燈)。"""

    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def broken(self, old, new, expect):
        self.assertIn(old, self.text, f"真實工作流程裡找不到要改的片段:{old!r}")
        found = violations(self.text.replace(old, new, 1))
        self.assertTrue(any(expect in f for f in found), f"{expect!r} 沒被抓到:{found}")

    def test_triggers(self):
        self.broken("  workflow_dispatch:", "  push:", "觸發必須恰為")
        self.broken('    - cron: "23 11 * * *"', '    - cron: "0 11 * * *"', "排程必須恰為")

    def test_concurrency_and_timeout(self):
        # AC-O06:排隊中的排程被較新的取代(GitHub 併發群組只留最新一個)而不是取消進行中的那一輪;被取代的整輪不會開始,
        # 所以也不會跑告警 job。平台行為本身驗不到,這裡鎖住設定。
        self.broken("cancel-in-progress: false", "cancel-in-progress: true", "併發必須是")
        self.broken("timeout-minutes: 40", "timeout-minutes: 60", "逾時必須是 40")
        self.broken("    if: github.ref == 'refs/heads/main'", "    if: true", "限定 if: github.ref")

    def test_permissions(self):  # AC-G05
        for extra in ("pages: write", "id-token: write", "issues: write", "contents: write", "pull-requests: write",
                      "actions: write"):
            with self.subTest(extra=extra):
                self.broken("      contents: read\n", f"      contents: read\n      {extra}\n", "collect 的權限必須恰為")

    def test_secrets_and_tokens_in_code_running_steps(self):
        """收集步驟的 env: 下多插一行白名單外的機密或 token;測試步驟連白名單內的金鑰也不得取用(INV-53)。"""
        anchor = "        env:\n          NVD_API_KEY: ${{ secrets.NVD_API_KEY }}\n"
        for env in ("GH_TOKEN: ${{ github.token }}", "GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}", "X: ${{ secrets.ANY }}"):
            with self.subTest(env=env):
                self.broken(anchor, f"{anchor}          {env}\n", "收集步驟只准以同名 secrets.<NAME> 綁定白名單內的來源金鑰")
        for key in ("K: ${{ secrets.K }}", "NVD_API_KEY: ${{ secrets.NVD_API_KEY }}"):
            with self.subTest(tests_step=key):
                self.broken("        run: |\n          python -m unittest discover -s tests",
                            f"        env:\n          {key}\n        run: |\n          python -m unittest discover -s tests",
                            "不得取用機密或 GITHUB_TOKEN")

    def test_the_collect_step_binds_exactly_the_source_keys_by_the_same_name(self):           # M4 第 20 張
        missing = "          GREYNOISE_API_KEY: ${{ secrets.GREYNOISE_API_KEY }}\n"
        self.broken(missing, "", "缺少 ['GREYNOISE_API_KEY']")
        for old, new in (
                (missing, missing + "          HEALTHCHECK_PING_URL: ${{ secrets.HEALTHCHECK_PING_URL }}\n"),   # 白名單外
                ("NVD_API_KEY: ${{ secrets.NVD_API_KEY }}", "NVD_API_KEY: ${{ secrets.OTX_API_KEY }}"),           # 不同名
                ("NVD_API_KEY: ${{ secrets.NVD_API_KEY }}", "NVD_API_KEY: ${{ secrets.NVD_API_KEY || 'x' }}"),     # 不是單純的綁定
                ("NVD_API_KEY: ${{ secrets.NVD_API_KEY }}", "NVD_API_KEY: ${{ secrets['NVD_API_KEY'] }}"),
                ("NVD_API_KEY: ${{ secrets.NVD_API_KEY }}",                                                       # 後面接別的機密
                 "NVD_API_KEY: ${{ secrets.NVD_API_KEY }}${{ secrets.HEALTHCHECK_PING_URL }}"),
                (missing, missing + "          X: ${{ github.token }}\n")):                                     # 變數名不像 token
            with self.subTest(new=new.strip()):
                self.broken(old, new, "收集步驟只准以同名 secrets.<NAME> 綁定白名單內的來源金鑰")

    def test_stderr_is_kept(self):
        for tail in (" 2>/dev/null", " &>/dev/null", " >/dev/null 2>&1", " 2>err.log"):
            with self.subTest(tail=tail):
                self.broken("run: python -m collector.collect_job", f"run: python -m collector.collect_job{tail}",
                            "不得丟掉 stderr")

    def test_step_order_and_presence(self):
        self.broken("python -m collector.collect_job", "python -m collector.pipeline", "缺少步驟:收集與公開守門")
        self.broken("python -m unittest discover -s tests", "true", "缺少步驟:測試")

    def test_commit_job_rules(self):
        self.broken("    needs: collect", "    needs: []", "commit 必須 needs: collect")
        self.broken("    timeout-minutes: 45", "    timeout-minutes: 60", "commit 的逾時必須是 45")
        self.broken("      actions: write\n", "      actions: write\n      pages: write\n", "commit 的權限必須恰為")
        self.broken("      actions: write\n", "", "commit 的權限必須恰為")
        self.broken("        run: python -m collector.public_gate", "        run: python -m collector.collect_job",
                    "commit 不得執行解析外部 feed 的程式")
        self.broken("        run: python -m collector.public_gate",
                    "        env:\n          GH_TOKEN: ${{ github.token }}\n        run: python -m collector.public_gate",
                    "token 只能出現在執行 tools/commit_data.sh 的步驟")
        self.broken("        run: python -m collector.public_gate", "        run: true", "commit 缺少步驟:公開守門")
        self.broken("        run: python -m collector.commit_guard", "        run: true", "commit 缺少步驟:封存下限保護")

    def test_the_archive_guard_runs_after_the_download_and_before_the_commit(self):   # M3 第 04 張(L2-11)
        start = self.text.index("      # 封存下限保護")
        commit = self.text.index("      # 只有這一步拿得到 token")
        end = self.text.index("  # 收集失敗告警")
        swapped = self.text[:start] + self.text[commit:end] + self.text[start:commit] + self.text[end:]
        self.assertTrue(any("commit 的步驟順序必須是" in f for f in violations(swapped)), violations(swapped))
        download = self.text.index("      # 產物只有資料(JSON)")
        early = self.text[:download] + self.text[start:commit] + self.text[download:start] + self.text[commit:]
        self.assertTrue(any("commit 的步驟順序必須是" in f for f in violations(early)), violations(early))

    def test_the_archive_is_cleared_before_the_download(self):   # M2 第 03 張:過期月份的刪除要進提交
        self.broken("        run: rm -rf docs/data/archive", "        run: true", "commit 缺少步驟:清掉舊封存")
        start = self.text.index("      - name: Clear the archive before download")
        download = self.text.index("      - name: Download collected data")
        gate = self.text.index("      # 提交前再過一次公開守門")
        swapped = self.text[:start] + self.text[download:gate] + self.text[start:download] + self.text[gate:]
        self.assertTrue(any("commit 的步驟順序必須是" in f for f in violations(swapped)), violations(swapped))

    def test_the_legacy_freshness_file_is_removed_before_the_download(self):   # M2 第 04 張
        self.broken("        run: rm -f state/source-freshness.json", "        run: true", "commit 缺少步驟:清掉舊新鮮度檔")
        start = self.text.index("      - name: Remove the legacy freshness file before download")
        download = self.text.index("      - name: Download collected data")
        gate = self.text.index("      # 提交前再過一次公開守門")
        swapped = self.text[:start] + self.text[download:gate] + self.text[start:download] + self.text[gate:]
        self.assertTrue(any("commit 的步驟順序必須是" in f for f in violations(swapped)), violations(swapped))

    def test_commit_before_gate_is_caught(self):  # AC-P07、INV-41 提交前
        start = self.text.index("      - name: Public gate before commit")
        commit = self.text.index("      - name: Commit data, merge via PR, trigger deploy")
        end = self.text.index("  # 收集失敗告警")                          # commit job 之後接著 alert job
        swapped = self.text[:start] + self.text[commit:end] + self.text[start:commit] + self.text[end:]
        self.assertTrue(any("commit 的步驟順序必須是" in f for f in violations(swapped)), violations(swapped))

    def test_upload_before_collection_is_caught(self):
        start = self.text.index("      - name: Collect and public gate")
        upload = self.text.index("      # 守門通過才會走到這裡")
        end = self.text.index("\n  commit:")                                      # collect job 到此為止
        swapped = self.text[:start] + self.text[upload:end] + "\n" + self.text[start:upload].rstrip("\n") + self.text[end:]
        self.assertTrue(any("步驟順序必須是" in f for f in violations(swapped)), violations(swapped))

    def test_upload_conditions_content_and_retention(self):
        self.broken("retention-days: 7", "retention-days: 90", "保留 7 天")
        self.broken("            state/\n", "            state/\n            confirmations/\n", "恰為 docs/data/ 與 state/")
        self.broken("            !state/source-ledger-manual.json\n", "", "排除來源帳的人工檔")
        # 樣式依序套用:排除要排在 state/ 之後才有效
        self.broken("            docs/data/\n            state/\n            !state/source-ledger-manual.json\n",
                    "            !state/source-ledger-manual.json\n            docs/data/\n            state/\n", "排除來源帳的人工檔")
        self.broken("        with:\n          name: collected-data",
                    "        if: always()\n        with:\n          name: collected-data", "只能在前面全部成功時執行")

    def test_the_manual_ledger_is_restored_from_main_after_the_download(self):   # M3 第 10 張
        self.broken("        run: git checkout HEAD -- state/source-ledger-manual.json", "        run: true", "commit 缺少步驟:人工檔以 main 為準")
        start = self.text.index("      # 來源帳的人工檔一律以 main 為準")
        gate = self.text.index("      # 提交前再過一次公開守門")
        download = self.text.index("      # 產物只有資料(JSON)")
        early = self.text[:download] + self.text[start:gate] + self.text[download:start] + self.text[gate:]
        self.assertTrue(any("commit 的步驟順序必須是" in f for f in violations(early)), violations(early))


if __name__ == "__main__":
    unittest.main()


class AlertJobTest(unittest.TestCase):
    """M3 第 01 張:告警 job 的接線逐項改壞,檢查器都要抓到。"""

    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def broken(self, old, new, expect):
        self.assertIn(old, self.text, f"真實工作流程裡找不到要改的片段:{old!r}")
        found = violations(self.text.replace(old, new, 1))
        self.assertTrue(any(expect in f for f in found), f"{expect!r} 沒被抓到:{found}")

    def test_the_job_must_exist(self):
        self.broken("  alert:\n", "  alarm:\n", "找不到名為 alert 的 job")

    def test_it_runs_even_when_the_round_failed_and_only_on_main(self):   # AC-O04、AC-O06
        self.broken("    if: always() && github.ref == 'refs/heads/main'", "    if: github.ref == 'refs/heads/main'", "alert 必須是 if: always()")
        self.broken("    if: always() && github.ref == 'refs/heads/main'", "    if: always()", "alert 必須是 if: always()")
        self.broken("    if: always() && github.ref == 'refs/heads/main'", "    if: failure() && github.ref == 'refs/heads/main'",
                    "alert 必須是 if: always()")                             # 只在失敗時跑就關不了單(AC-O07)
        self.broken("    needs: [collect, commit]", "    needs: [commit]", "alert 必須 needs: [collect, commit]")
        self.broken("    timeout-minutes: 5\n", "    timeout-minutes: 50\n", "alert 的逾時必須是 5 分鐘")

    def test_permissions_are_exactly_read_contents_and_write_issues(self):
        self.broken("      issues: write\n", "      issues: write\n      contents: write\n", "alert 的權限必須恰為")
        self.broken("      issues: write\n", "", "alert 的權限必須恰為")

    def test_the_token_stays_in_the_issue_step_and_nothing_is_interpolated_into_a_script(self):
        self.broken("        run: python3 -m collector.alert_state", "        env:\n          GH_TOKEN: ${{ github.token }}\n        run: python3 -m collector.alert_state",
                    "token 只能出現在執行 tools/alert_issue.sh 的步驟")
        self.broken('"$DETAIL"', '"${{ steps.state.outputs.detail }}"', "alert 的 run: 不得直接內插")
        self.broken("        run: python3 -m collector.alert_state", "        run: python3 -m collector.collect_job", "alert 不得執行收集程式")

    def test_decide_then_write(self):
        self.broken("python3 -m collector.alert_state", "true", "alert 缺少步驟:判定")
        self.broken("bash tools/alert_issue.sh", "true", "alert 缺少步驟:開關告警單")

    def test_every_input_of_the_decision_is_wired(self):
        self.assertEqual(len(ALERT_INPUTS), 11)
        for name, source in ALERT_INPUTS.items():
            with self.subTest(name=name):
                line = f"          {name}: ${{{{ {source} }}}}\n"
                self.broken(line, "", f"以 env 傳入 {name}:")
        self.broken("COLLECT_RESULT: ${{ needs.collect.result }}", "COLLECT_RESULT: ${{ needs.commit.result }}", "以 env 傳入 COLLECT_RESULT")

    def test_both_jobs_declare_the_outputs_and_the_step_ids_sit_on_the_right_steps(self):
        for job, outputs in JOB_OUTPUTS.items():
            for name, source in outputs.items():
                with self.subTest(job=job, name=name):
                    self.broken(f"      {name}: ${{{{ {source} }}}}\n", "", f"{job} 必須宣告輸出 {name}:")
        self.broken("      tests: ${{ steps.tests.outcome }}", "      tests: ${{ steps.tests.conclusion }}", "collect 必須宣告輸出 tests")
        self.broken("        id: upload\n", "", "步驟代號 upload 必須恰好標在")
        self.broken("        id: gate\n        run: python -m collector.public_gate", "        run: python -m collector.public_gate", "步驟代號 gate")

