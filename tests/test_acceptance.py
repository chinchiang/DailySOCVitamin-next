"""M4-38 公開站台驗收，只使用本地資料。"""
import hashlib
import json
import unittest
from pathlib import Path

from publisher import acceptance as ac

ROOT = Path(__file__).resolve().parents[1]


class AcceptanceTest(unittest.TestCase):
    def setUp(self):
        self.files = {name: (ROOT / "docs" / name).read_bytes() for name in ac.FILES}
        self.expected = {k: hashlib.sha256(v).hexdigest() for k, v in self.files.items()}
        self.latest = json.loads(self.files["data/latest.json"])

    def verify(self):
        return ac.inspect(self.expected, self.files.__getitem__, self.latest["generatedAt"])

    def test_shipped_files_match_their_own_manifest(self):
        result = self.verify()
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["cards"], len(self.latest["items"]))
        self.assertEqual(result["kpis"], self.latest["kpis"])
        self.assertEqual(len(result["sources"]), len(self.latest["health"]))

    def test_stale_frontend_with_current_timestamp(self):
        self.files["app.js"] += b"old"
        self.assertIn("app.js", self.verify()["errors"])

    def test_missing_manifest_entry_fails(self):
        del self.expected["style.css"]
        self.assertIn("style.css", self.verify()["errors"])

    def test_wrong_round_and_bad_kpi_even_when_hashes_match(self):
        self.latest["kpis"]["big5"] += 1
        self.files["data/latest.json"] = json.dumps(self.latest).encode()
        self.expected["data/latest.json"] = hashlib.sha256(self.files["data/latest.json"]).hexdigest()
        result = ac.inspect(self.expected, self.files.__getitem__, "wrong")
        self.assertIn("generatedAt", result["errors"])
        self.assertIn("kpis", result["errors"])

    def test_rendered_counts_sources_and_ot_cards(self):
        pages = dict(overview='<section class="kpis"><strong>2</strong></section>',
                     ot='<section class="ot-list"><article class="card" data-id="abc"></article>',
                     sources='<tr><td class="status stale">逾期</td></tr>')
        expected = dict(kpis=[2], ot=["abc"], sources=["stale"])
        self.assertEqual(ac.render_errors(pages, expected), [])
        for name in pages:
            self.assertEqual(ac.render_errors({**pages, name: ""}, expected), [name])

    def test_workflow_preserves_evidence_on_failure(self):
        text = (ROOT / ".github/workflows/deploy-pages.yml").read_text()
        self.assertIn("python3 -m publisher.acceptance", text)
        self.assertIn("needs.deploy.outputs.manifest", text)
        self.assertRegex(text, r"if: always\(\)\s+uses: actions/upload-artifact@[a-f0-9]{40}")

    def test_summary_and_evidence_survive_timeout_mismatch_and_quality_warning(self):
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / "summary"
            env = dict(PAGE_URL="https://example.org/", MANIFEST="{}", EXPECTED_GENERATED_AT="stamp",
                       DEPLOY_REVISION="abc", GITHUB_RUN_ID="123", GITHUB_STEP_SUMMARY=str(summary), RUNNER_TEMP=tmp)
            for live, errors, quality, rc, state in [
                    ("timeout", [], [], 0, "未通過"), ("matched", ["ot"], [], 1, "未通過"),
                    ("matched", [], ["source-stale"], 0, "有資料品質告警"), ("matched", [], [], 0, "通過")]:
                with self.subTest(state=state), patch.dict(ac.os.environ, env, LIVE=live), \
                        patch.object(ac, "verify", return_value=dict(errors=errors, quality=quality)) as verify, \
                        patch.object(ac.time, "sleep"):
                    self.assertEqual(ac.main(), rc)
                    evidence = json.loads((Path(tmp) / "acceptance.json").read_text())
                    self.assertEqual((evidence["result"], evidence["revision"]), (state, "abc"))
                    self.assertEqual(verify.call_count, 0 if live == "timeout" else 2 if errors else 1)
                    self.assertIn("正式站驗收　" + state, summary.read_text())
