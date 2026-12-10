"""M4 公開站台查核。固定下載回應可驗證部署版本比對與私有特徵掃描。"""
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from collector.source_ledger import LedgerError
from tools.audit_pages import audit, main

LATEST = "data/latest.json"
MISMATCH = (LATEST, "部署版本雜湊不符")
BASIS = "private audit fixture"


class AuditPagesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "docs/data").mkdir(parents=True)
        (self.root / "docs" / LATEST).write_text("{}")
        (self.root / "state").mkdir()
        self.write_ledger({"example": {"manual_basis": BASIS}})
        (self.root / "state/source-ledger-auto.json").write_text('{"schemaVersion": 1, "sources": {}}')

    def write_ledger(self, sources):
        manual = {"schemaVersion": 1, "sources": sources}
        (self.root / "state/source-ledger-manual.json").write_text(json.dumps(manual))

    def local(self, rel):
        return (self.root / "docs" / rel).read_bytes()

    def test_exact_deployment(self):
        expected, problems = audit(self.root, self.local)
        self.assertEqual(set(expected), {LATEST})
        self.assertEqual(problems, [])

    def test_harmless_live_change_reports_only_hash_mismatch(self):
        _, problems = audit(self.root, lambda rel: b'{"changed": true}')
        self.assertEqual(problems, [MISMATCH])

    def test_each_source_marker_is_found_in_live_content(self):
        # 清單寫在測試裡:從工具匯入的話,清單少一項也照樣通過
        for marker in ("classify_priority", "def judge_priority(", "def priority_facts("):
            with self.subTest(marker=marker):
                _, problems = audit(self.root, lambda rel: f"x {marker} x".encode())
                self.assertEqual(problems, [MISMATCH, (LATEST, "原始碼識別字")])

    def test_manual_basis_is_found_but_not_printed(self):
        _, problems = audit(self.root, lambda rel: f"x {BASIS} x".encode())
        self.assertEqual(problems, [MISMATCH, (LATEST, "來源帳人工依據")])
        self.assertNotIn(BASIS, str(problems))

    def test_blank_or_short_manual_basis_is_not_compared(self):
        # 空白依據若參與子字串比對,每個檔案都會命中;短於 public_gate.MIN_SECRET_LEN 的依據誤報太多
        self.write_ledger({"a": {"manual_basis": "   "}, "b": {"manual_basis": "官方公告"}})
        _, problems = audit(self.root, lambda rel: "x 官方公告 x".encode())
        self.assertEqual(problems, [MISMATCH])

    def test_secret_pattern_in_live_content(self):
        token = "gh" + "p_" + "A" * 36   # 拆開寫,本檔才不會被 secret_scan 掃到
        _, problems = audit(self.root, lambda rel: f"x {token} x".encode())
        self.assertEqual(problems, [MISMATCH, (LATEST, "github-token")])
        self.assertNotIn(token, str(problems))

    def test_identical_but_restricted_deployment_fails_gate(self):
        (self.root / "docs" / LATEST).write_text('{"classification":"AMBER"}')
        _, problems = audit(self.root, self.local)
        self.assertEqual(problems, [(LATEST, "G3")])

    def test_missing_latest_json_refuses(self):
        (self.root / "docs" / LATEST).unlink()
        (self.root / "docs/index.html").write_text("<!doctype html>")
        with self.assertRaises(ValueError):
            audit(self.root, self.local)

    def test_special_file_in_tree_refuses(self):
        os.symlink(self.root / "docs" / LATEST, self.root / "docs/link.json")
        with self.assertRaises(ValueError):
            audit(self.root, self.local)

    def test_download_failure_cannot_pass(self):
        def missing(rel):
            raise OSError("unavailable")
        with self.assertRaises(OSError):
            audit(self.root, missing)

    def test_malformed_ledger_refuses(self):
        (self.root / "state/source-ledger-manual.json").write_text('{"sources": []}')
        with self.assertRaises(LedgerError):
            audit(self.root, self.local)


class MainTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "docs/data").mkdir(parents=True)
        (self.root / "docs" / LATEST).write_text("{}")
        (self.root / "state").mkdir()
        (self.root / "state/source-ledger-manual.json").write_text('{"sources": {}}')
        (self.root / "state/source-ledger-auto.json").write_text('{"sources": {}}')

    def run_main(self, download):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(self.root, download)
        return code, out.getvalue(), err.getvalue()

    def test_pass_exits_zero(self):
        code, out, _ = self.run_main(lambda rel: (self.root / "docs" / rel).read_bytes())
        self.assertEqual((code, out.splitlines()[-1]), (0, "檔案 1；異常 0"))

    def test_problem_exits_one(self):
        code, _, err = self.run_main(lambda rel: b"changed")
        self.assertEqual((code, err.splitlines()), (1, [f"{LATEST} 部署版本雜湊不符"]))

    def test_malformed_ledger_exits_two(self):
        (self.root / "state/source-ledger-manual.json").write_text("[]")
        code, _, err = self.run_main(lambda rel: b"{}")
        self.assertEqual(code, 2)
        self.assertTrue(err.startswith("公開面查核未完成"))


if __name__ == "__main__":
    unittest.main()
