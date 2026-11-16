"""收集 job 的入口 `python3 -m collector.collect_job`(第 23 張;SPEC §7.4、§10.1):
跑主流程 → 依結束碼決定 → 跑公開守門 → 以 GitHub 工作流程指令(::warning / ::error)標示結果。

主流程與守門都以假物件注入,不連網、不寫檔。預期的結束碼與訊息取自票 23 的決定 D:
結束碼 1(遮蔽丟棄)只警告並繼續;結束碼 2(整輪中止)與守門失敗讓 job 失敗。
"""
import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import collect_job, public_gate  # noqa: E402

class Fake:
    def __init__(self, code=0, findings=()):
        self.code, self.findings = code, list(findings)
        self.gate_calls = []

    def run(self, argv, *, root, stdout, stderr):
        return self.code

    def gate(self, docs, private_dirs):
        self.gate_calls.append((docs, list(private_dirs)))
        return self.findings


def run_job(fake, root=Path("/repo")):
    out, err = io.StringIO(), io.StringIO()
    code = collect_job.main(run=fake.run, gate=fake.gate, root=root, stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


class ExitCodeTest(unittest.TestCase):
    def test_a_clean_round_runs_the_gate_on_docs_with_both_private_dirs_and_passes(self):  # INV-41 提交前
        fake = Fake(0)
        code, out, _ = run_job(fake)
        self.assertEqual(code, 0)
        self.assertEqual(fake.gate_calls, [(Path("/repo/docs"), [Path("/repo/confirmations"), Path("/repo/state")])])
        self.assertIn("公開守門:通過", out)
        self.assertNotIn("::error", out)

    def test_dropped_items_are_a_warning_and_the_gate_still_runs(self):           # 決定 D
        fake = Fake(1)
        code, out, _ = run_job(fake)
        self.assertEqual(code, 0)
        self.assertEqual(len(fake.gate_calls), 1)
        self.assertIn("::warning title=遮蔽丟棄::", out)

    def test_an_aborted_round_is_an_error_and_the_gate_is_skipped(self):          # INV-50、AC-G01
        fake = Fake(2)
        code, out, _ = run_job(fake)
        self.assertEqual(code, 2)
        self.assertEqual(fake.gate_calls, [])
        self.assertIn("::error title=收集中止::", out)

    def test_each_gate_finding_is_an_error_line_and_the_job_fails(self):          # 守門失敗不提交(§10.1)、AC-P07
        findings = [public_gate.Finding("G3", "data/latest.json"),
                    public_gate.Finding("G4", "index.html", "(含確認清單非白名單欄位的值)")]
        code, out, _ = run_job(Fake(0, findings))
        self.assertEqual(code, 1)
        errors = [line for line in out.splitlines() if line.startswith("::error title=公開守門失敗::")]
        self.assertEqual(errors, ["::error title=公開守門失敗::G3 標記掃描 失敗:data/latest.json",
                                  "::error title=公開守門失敗::G4 私有比對 失敗:index.html (含確認清單非白名單欄位的值)"])

    def test_an_unexpected_exit_code_fails_without_running_the_gate(self):
        fake = Fake(3)
        code, out, _ = run_job(fake)
        self.assertEqual(code, 3)
        self.assertEqual(fake.gate_calls, [])
        self.assertIn("::error title=收集失敗::", out)


class AnnotationTest(unittest.TestCase):
    def test_workflow_command_messages_are_escaped(self):
        """GitHub 工作流程指令的訊息要把 % 與換行跳脫,否則被截斷或注入成另一道指令。"""
        findings = [public_gate.Finding("G1", "data/100%.json\n::error::injected")]
        _, out, _ = run_job(Fake(0, findings))
        self.assertIn("data/100%25.json%0A::error::injected", out)
        self.assertNotIn("\n::error::injected", out)


if __name__ == "__main__":
    unittest.main()
