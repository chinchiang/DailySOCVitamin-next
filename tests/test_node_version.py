"""Node 版本固定與部署前重驗前端(M3 第 15 張;SPEC §3、§7.4;M2 報告 L2-17)。

擁有者 2026-11-27 裁示:固定 Node 22,部署也重驗前端。
  - 會跑前端測試的三個 job(PR 驗證的 `test`、收集的 `collect`、部署的 `deploy`)都以 `actions/setup-node` 固定 Node 22,
    而且排在第一個跑測試的步驟之前——否則用的是執行機內建的版本,哪天換了版本沒有人知道。
  - 部署 job 在公開守門之前重驗前端(`tests/test_frontend.py`:`node --check` 與繪製煙霧測試):`main` 上的前端若壞了,不部署。
只用標準函式庫:以文字比對檢查;每項檢查都有「應失敗」的反例。SHA 固定由 test_workflow_hygiene 把關,這裡不重複。
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from workflow_lint import strip_comments  # noqa: E402

WORKFLOWS = ROOT / ".github" / "workflows"
NODE_VERSION = "22"
# (工作流程檔, job, 該 job 第一個需要 Node 的步驟的特徵)
NODE_JOBS = (("validate-methodology.yml", "test", "unittest discover"),
             ("collect.yml", "collect", "unittest discover"),
             ("deploy-pages.yml", "deploy", "test_frontend.py"))
REVERIFY = 'python3 -B -m unittest discover -s tests -p "test_frontend.py"'
GATE = "publisher stage"


def _steps(text, job):
    body = strip_comments(text)
    m = re.search(rf"^  {job}:\n((?:    .*\n|\n)*)", body + "\n", re.M)
    return re.split(r"^      - ", m.group(1), flags=re.M)[1:] if m else None


def node_violations(text, job, needs_node):
    steps = _steps(text, job)
    if steps is None:
        return [f"找不到名為 {job} 的 job"]
    setup = [n for n, s in enumerate(steps) if "actions/setup-node@" in s]
    if len(setup) != 1:
        return [f"{job} 必須恰有一個 actions/setup-node 步驟"]
    v = []
    if not re.search(rf'^\s+node-version: "{NODE_VERSION}"\s*$', steps[setup[0]], re.M):
        v.append(f'{job} 的 setup-node 必須寫 node-version: "{NODE_VERSION}"')
    first = next((n for n, s in enumerate(steps) if needs_node in s), -1)
    if first < 0:
        v.append(f"{job} 找不到需要 Node 的步驟({needs_node})")
    elif setup[0] > first:
        v.append(f"{job} 的 setup-node 必須排在跑前端測試的步驟之前")
    return v


def reverify_violations(text):
    steps = _steps(text, "deploy")
    if steps is None:
        return ["找不到名為 deploy 的 job"]
    check = next((n for n, s in enumerate(steps) if REVERIFY in s), -1)
    gate = next((n for n, s in enumerate(steps) if GATE in s), -1)
    if check < 0:
        return [f"deploy 必須在公開守門之前重驗前端({REVERIFY})"]
    v = []
    if gate < 0 or check > gate:
        v.append("deploy 的前端重驗必須排在公開守門之前")
    if re.search(r"continue-on-error|^\s+if:", steps[check], re.M):
        v.append("前端重驗失敗必須擋下部署(不得 continue-on-error 或另設 if:)")
    return v


class RealWorkflowsTest(unittest.TestCase):
    def test_every_job_that_runs_the_frontend_tests_pins_node(self):
        for name, job, needs_node in NODE_JOBS:
            with self.subTest(workflow=name):
                self.assertEqual(node_violations((WORKFLOWS / name).read_text(encoding="utf-8"), job, needs_node), [])

    def test_the_deploy_job_reverifies_the_frontend_before_the_gate(self):
        self.assertEqual(reverify_violations((WORKFLOWS / "deploy-pages.yml").read_text(encoding="utf-8")), [])


class CheckerCatchesViolationsTest(unittest.TestCase):
    def setUp(self):
        self.texts = {name: (WORKFLOWS / name).read_text(encoding="utf-8") for name, _, _ in NODE_JOBS}

    def broken(self, name, job, needs_node, old, new, expect):
        text = self.texts[name]
        self.assertIn(old, text, old)
        found = node_violations(text.replace(old, new, 1), job, needs_node)
        self.assertTrue(any(expect in f for f in found), f"{expect!r} 沒被抓到:{found}")

    def test_a_missing_or_wrong_node_version_is_caught(self):
        for name, job, needs_node in NODE_JOBS:
            with self.subTest(workflow=name):
                self.broken(name, job, needs_node, 'node-version: "22"', 'node-version: "20"', "node-version")
                self.broken(name, job, needs_node, 'node-version: "22"', "node-version: lts/*", "node-version")
                self.broken(name, job, needs_node, "actions/setup-node@", "actions/setup-python@", "恰有一個 actions/setup-node")

    def test_setting_up_node_after_the_tests_is_caught(self):
        for name, job, needs_node in NODE_JOBS:
            with self.subTest(workflow=name):
                text = self.texts[name]
                steps_at = [m.start() for m in re.finditer(r"^      - ", text, re.M)]
                node_at = text.index("actions/setup-node@")
                start = max(p for p in steps_at if p <= node_at)
                end = min([p for p in steps_at if p > node_at] + [len(text)])
                step = text[start:end]
                job_end = text.find("\n  ", text.index(needs_node))          # 搬到 job 的最後
                tail = text.find("\n\n  ", end)
                moved = text[:start] + text[end:] + "\n" + step if tail < 0 else text[:start] + text[end:tail] + "\n" + step.rstrip("\n") + text[tail:]
                found = node_violations(moved, job, needs_node)
                self.assertTrue(any("之前" in f for f in found), found)

    def test_a_missing_misplaced_or_optional_reverify_is_caught(self):
        text = self.texts["deploy-pages.yml"]
        self.assertTrue(reverify_violations(text.replace(REVERIFY, "true", 1)))
        self.assertTrue(any("不得 continue-on-error" in f for f in
                            reverify_violations(text.replace(f"        run: {REVERIFY}", f"        continue-on-error: true\n        run: {REVERIFY}", 1))))
        gate_step = text.index("      - name: Public gate and stage publish tree")
        check_step = text.index("      - name: Re-verify the frontend")
        self.assertLess(check_step, gate_step)
        swapped = text[:check_step] + text[gate_step:].split("      - name: Verify staged artifact", 1)[0] + text[check_step:gate_step] + \
            "      - name: Verify staged artifact" + text[gate_step:].split("      - name: Verify staged artifact", 1)[1]
        self.assertTrue(any("之前" in f for f in reverify_violations(swapped)), reverify_violations(swapped))


if __name__ == "__main__":
    unittest.main()
