"""M4 公開站台查核。固定下載回應可驗證部署版本比對與私有特徵掃描。"""
import json
import tempfile
import unittest
from pathlib import Path

from tools.audit_pages import audit


class AuditPagesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "docs/data").mkdir(parents=True)
        (self.root / "docs/data/latest.json").write_text("{}")
        (self.root / "state").mkdir()
        ledger = {"sources": {"example": {"manual_basis": "private audit fixture"}}}
        (self.root / "state/source-ledger-manual.json").write_text(json.dumps(ledger))

    def test_exact_deployment(self):
        files, problems = audit(self.root, lambda rel: (self.root / "docs" / rel).read_bytes())
        self.assertEqual(set(files), {"data/latest.json"})
        self.assertEqual(problems, [])

    def test_live_change_scanned_even_when_hash_differs(self):
        content = b'{"example": "classify_priority private audit fixture", "classification":"AMBER"}'
        _, problems = audit(self.root, lambda rel: content)
        reasons = {reason for _, reason in problems}
        self.assertTrue({"部署版本雜湊不符", "原始碼識別字", "來源帳人工依據"} <= reasons)
        self.assertNotIn("private audit fixture", str(problems))

    def test_identical_but_restricted_deployment_fails_gate(self):
        (self.root / "docs/data/latest.json").write_text('{"classification":"AMBER"}')
        _, problems = audit(self.root, lambda rel: (self.root / "docs" / rel).read_bytes())
        self.assertIn(("data/latest.json", "G3"), problems)

    def test_download_failure_cannot_pass(self):
        def missing(rel):
            raise OSError("unavailable")
        with self.assertRaises(OSError):
            audit(self.root, missing)
