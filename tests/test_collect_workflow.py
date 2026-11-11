"""收集工作流程的性質(第 23 張;SPEC §3.4、§7.4、§10.2、INV-49、INV-53)。

  - 排程恰為 `23 0 * * *` 與 `23 11 * * *`(臺北 08:23、19:23),另可手動觸發;
  - 收集 job 逾時 40 分鐘;併發群組 `cancel-in-progress: false`(只保留一個等待中的執行);只在 main 上執行;
  - 權限只能是 contents / pull-requests / actions 的子集(第 23 張只有 contents: read),不得有 pages、id-token;
  - 機密與 GITHUB_TOKEN / GH_TOKEN:執行收集器與測試的步驟本身不得取用(INV-53;收集步驟解析外部 feed)。
    job 層與工作流程層的 `env:` 綁定機密,由 test_workflow_hygiene 對所有工作流程擋下,本檔不重複;
  - 步驟順序:測試與編譯檢查 → 收集與公開守門(`collector.collect_job`)→ 上傳產物;
  - 上傳只在前面全部成功時執行(不得 always() / continue-on-error),內容為 docs/data/ 與 state/,保留 7 天;
  - 收集步驟不得把 stderr 丟掉(確認清單警示只寫到 stderr);`2>&1` 併進 stdout 仍保留,可以。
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

WORKFLOW = ROOT / ".github" / "workflows" / "collect.yml"

CRONS = {"23 0 * * *", "23 11 * * *"}
ALLOWED_PERMISSIONS = {"contents: read", "contents: write", "pull-requests: write", "actions: write"}
STEP_ORDER = (("unittest discover", "測試"), ("collector.collect_job", "收集與公開守門"), ("upload-artifact@", "上傳產物"))


def _job_block(body, job):
    m = re.search(rf"^  {re.escape(job)}:\n((?:    .*\n|\n)*)", body + "\n", re.M)
    return m.group(1) if m else ""


def _steps(block):
    """job 區塊 → 各步驟的文字(以「      - 」開頭切開)。"""
    parts = re.split(r"^      - ", block, flags=re.M)
    return parts[1:]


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
    if not entries or not entries <= ALLOWED_PERMISSIONS or {"contents: read", "contents: write"} <= entries:
        v.append(f"collect 的權限只能是 {sorted(ALLOWED_PERMISSIONS)} 的子集(INV-49),實際 {sorted(entries)}")
    steps = _steps(block)
    for step in steps:
        runs_code = "unittest" in step or "collector." in step
        if runs_code and re.search(r"secrets\s*(\.|\[)|GITHUB_TOKEN|GH_TOKEN|github\.token", step):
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
        if not paths or {p.strip() for p in paths.group(1).splitlines()} != {"docs/data/", "state/"}:
            v.append("上傳內容必須恰為 docs/data/ 與 state/")
        if not re.search(r"retention-days: 7\s*$", upload, re.M):
            v.append("上傳產物必須保留 7 天(retention-days: 7)")
    return v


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
        self.passes("            docs/data/\n            state/\n", "              docs/data/\n              state/\n")

    def test_concurrency_keys_in_either_order(self):
        self.passes("  group: collect\n  cancel-in-progress: false\n", "  cancel-in-progress: false\n  group: collect\n")

    def test_double_quoted_ref(self):
        self.passes("    if: github.ref == 'refs/heads/main'", '    if: github.ref == "refs/heads/main"')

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
        self.broken("cancel-in-progress: false", "cancel-in-progress: true", "併發必須是")
        self.broken("timeout-minutes: 40", "timeout-minutes: 60", "逾時必須是 40")
        self.broken("    if: github.ref == 'refs/heads/main'", "    if: true", "限定 if: github.ref")

    def test_permissions(self):
        for extra in ("pages: write", "id-token: write", "issues: write", "contents: write"):
            with self.subTest(extra=extra):
                self.broken("      contents: read\n", f"      contents: read\n      {extra}\n", "的權限只能是")

    def test_secrets_and_tokens_in_code_running_steps(self):
        for env in ("GH_TOKEN: ${{ github.token }}", "GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}", "X: ${{ secrets.ANY }}"):
            with self.subTest(env=env):
                self.broken("        run: python -m collector.collect_job",
                            f"        env:\n          {env}\n        run: python -m collector.collect_job",
                            "不得取用機密或 GITHUB_TOKEN")
        self.broken("        run: |\n          python -m unittest discover -s tests",
                    "        env:\n          K: ${{ secrets.K }}\n        run: |\n          python -m unittest discover -s tests",
                    "不得取用機密或 GITHUB_TOKEN")

    def test_stderr_is_kept(self):
        for tail in (" 2>/dev/null", " &>/dev/null", " >/dev/null 2>&1", " 2>err.log"):
            with self.subTest(tail=tail):
                self.broken("run: python -m collector.collect_job", f"run: python -m collector.collect_job{tail}",
                            "不得丟掉 stderr")

    def test_step_order_and_presence(self):
        self.broken("python -m collector.collect_job", "python -m collector.pipeline", "缺少步驟:收集與公開守門")
        self.broken("python -m unittest discover -s tests", "true", "缺少步驟:測試")

    def test_upload_before_collection_is_caught(self):
        start = self.text.index("      - name: Collect and public gate")
        upload = self.text.index("      # 守門通過才會走到這裡")
        swapped = self.text[:start] + self.text[upload:] + self.text[start:upload]
        self.assertTrue(any("步驟順序必須是" in f for f in violations(swapped)), violations(swapped))

    def test_upload_conditions_content_and_retention(self):
        self.broken("retention-days: 7", "retention-days: 90", "保留 7 天")
        self.broken("            state/\n", "            state/\n            confirmations/\n", "恰為 docs/data/ 與 state/")
        self.broken("        with:\n          name: collected-data",
                    "        if: always()\n        with:\n          name: collected-data", "只能在前面全部成功時執行")


if __name__ == "__main__":
    unittest.main()
