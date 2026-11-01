"""公開守門最小版(SPEC §10.1 檢查 1–4;INV-40/41/42)。

每項檢查都有「應失敗」與「應通過」的案例。私有內容一律是測試現場組出的假資料。
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import public_gate as gate  # noqa: E402

NOTE = "internal review: the claim was confirmed by phone with the CISO of the victim"
RETRACT = "retracted because the screenshot was fabricated by a broker"


class TreeCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.docs = self.base / "docs"
        self.docs.mkdir()
        self.conf = self.base / "confirmations"
        self.state = self.base / "state"
        self.conf.mkdir()
        self.state.mkdir()

    def put(self, rel, content, root=None):
        p = (root or self.docs) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, (dict, list)):
            content = json.dumps(content, ensure_ascii=False)
        if isinstance(content, str):
            content = content.encode("utf-8")
        p.write_bytes(content)
        return p

    def run_gate(self):
        return gate.check_public_tree(self.docs, [self.conf, self.state])

    def checks(self):
        return sorted({f.check for f in self.run_gate()})

    def assertPasses(self):
        self.assertEqual([str(f) for f in self.run_gate()], [])

    def assertFails(self, check):
        self.assertIn(check, self.checks())


class EmptyTreeTest(TreeCase):
    def test_empty_tree_passes(self):
        self.assertPasses()

    def test_placeholder_site_passes(self):
        self.put("index.html", "<!doctype html><title>x</title>")
        self.assertPasses()

    def test_real_repository_passes(self):
        self.assertEqual(gate.check_public_tree(ROOT / "docs", [ROOT / "confirmations", ROOT / "state"]), [])


class G1PathTest(TreeCase):
    def test_allowed_paths_pass(self):
        for rel in ("index.html", "style.css", "app.js", "assets/logo.png", "assets/fonts/a.woff2",
                    "data/latest.json", "data/history.json", "data/watchlist.json", "data/preempt-latest.json",
                    "data/archive/index.json", "data/archive/2026-10.json",
                    "data/preempt/index.json", "data/preempt/2026-10-31.json"):
            with self.subTest(rel=rel):
                self.put(rel, "{}" if rel.endswith(".json") else "x")
        self.assertPasses()

    def test_run_status_allowed(self):
        self.put("data/run-status.json", {"generatedAt": "t", "schemaVersion": 1})
        self.assertPasses()

    def test_disallowed_paths_fail(self):
        for rel in ("secret.txt", "Index.html", "data/other.json", "data/archive/2026-13.json",
                    "data/archive/2026-1.json", "data/latest.json.bak", "state/x.json", "collector/a.py",
                    ".env", ".github/w.yml", ".nojekyll", "assets/.hidden", ".well-known/x", "data/expii/r.json", "data/preempt/2026-02-32.json"):
            with self.subTest(rel=rel):
                self.put(rel, "x")
                self.assertFails("G1")
                (self.docs / rel).unlink()

    def test_symlink_file_fails(self):
        outside = self.put("secret.json", {"a": 1}, root=self.base)
        os.symlink(outside, self.docs / "data.json")
        self.assertFails("G1")

    def test_symlink_dir_fails(self):
        outside = self.base / "outside"
        outside.mkdir()
        self.put("x.txt", "x", root=outside)
        os.symlink(outside, self.docs / "assets")
        self.assertFails("G1")


class G2KeyTest(TreeCase):
    def test_known_keys_pass(self):
        self.put("data/run-status.json", {k: 0 for k in gate.RUN_STATUS_KEYS})
        self.assertPasses()

    def test_unknown_key_fails(self):
        self.put("data/run-status.json", {"generatedAt": "t", "internalNote": "x"})
        self.assertFails("G2")

    def test_non_object_or_broken_fails(self):
        for body in ("[1,2]", "{not json", '"str"'):
            with self.subTest(body=body):
                self.put("data/run-status.json", body)
                self.assertFails("G2")

    def test_other_files_may_have_other_keys(self):
        self.put("data/latest.json", {"anything": 1, "items": []})
        self.assertPasses()


class G3MarkingTest(TreeCase):
    def test_clean_values_pass(self):
        self.put("data/latest.json", {
            "tlp": "CLEAR", "marking": "TLP:CLEAR", "classification": "public",
            "items": [{"summary": "REDACTED by a red team; Internal Revenue; green energy; TLP:CLEAR"}]})
        self.put("index.html", "<p>TLP:CLEAR · REDACTED · red team</p>")
        self.assertPasses()

    def test_restricted_values_under_marking_keys_fail(self):
        cases = [{"tlp": "AMBER"}, {"tlp": "TLP:AMBER+STRICT"}, {"Marking": "Confidential"},
                 {"dataClassification": "Internal"}, {"handling_caveat": ["x", "RED"]},
                 {"meta": {"distribution": {"level": "GREEN"}}}, {"sensitivity": "機密"},
                 {"tlp": "ＡＭＢＥＲ"}, {"tlp": "\\u0041MBER"}, {"tlp": "AMBER"}]
        for obj in cases:
            with self.subTest(obj=obj):
                self.put("data/latest.json", obj)
                self.assertFails("G3")

    def test_json_escape_in_raw_text_fails(self):
        self.put("data/latest.json", '{"tlp": "\\u0041MBER"}')
        self.assertFails("G3")

    def test_tlp_in_key_name_fails(self):
        self.put("data/latest.json", {"TLP:AMBER": 1})
        self.assertFails("G3")

    def test_tlp_text_in_page_fails(self):
        cases = ["TLP:AMBER", "TLP: RED", "TLP-AMBER", "TLP_RED_STRICT", "ＴＬＰ：ＡＭＢＥＲ",
                 "TLP&#58;AMBER", "TLP&colon;AMBER", "TLP:&#x41;MBER", "TLP:<b>AMBER</b>"]
        for text in cases:
            with self.subTest(text=text):
                self.put("index.html", f"<p>{text}</p>")
                self.assertFails("G3")

    def test_tlp_text_in_script_fails(self):
        for text in ('var x = "TLP:\\x41MBER";', 'var x = "TLP:\\u0041MBER";', 'var x = "TLP:\\u{41}MBER";'):
            with self.subTest(text=text):
                self.put("app.js", text)
                self.assertFails("G3")

    def test_unparseable_json_fails(self):
        self.put("data/latest.json", "{broken")
        self.assertFails("G3")

    def test_intel_free_text_may_quote_tlp_words(self):
        """情資摘要內文引用「TLP:RED」不應讓整站部署失敗(只有標記類欄位與程式頁面檔會被擋)。"""
        self.put("data/latest.json", {"items": [{"summary": "report marked TLP:RED leaked"}]})
        self.assertPasses()


class G4PrivateOverlapTest(TreeCase):
    CONF = {"confirmations": [{"id": "c1", "claim": "victim-a|storm", "status": "confirmed",
                               "evidence_type": "VICTIM_STATEMENT",
                               "evidence_urls": ["https://victim.example.com/statement-2026-10"],
                               "confirmed_at": "2026-10-30", "confirmed_by": "SOC-A", "note": NOTE}]}
    STATE = {"flags": {"CVE-2026-0001": {"ransom": True, "since": "2026-10-01"},
                       "CVE-2026-0002": {"ransom": False, "since": "2026-10-02"}}}

    def setUp(self):
        super().setUp()
        self.put("confirmed_incidents.json", self.CONF, root=self.conf)
        self.put("kev-ransom-flags.json", self.STATE, root=self.state)

    def test_unrelated_public_data_passes(self):
        self.put("data/latest.json", {"schemaVersion": 1, "items": [{"id": "a", "title": "something else"}]})
        self.assertPasses()

    def test_byte_identical_copy_fails(self):
        self.put("data/latest.json", (self.state / "kev-ransom-flags.json").read_bytes())
        self.assertFails("G4")

    def test_non_json_byte_identical_copy_fails(self):
        """非 JSON 的私有檔(沒有結構可比)只能靠位元組比對。"""
        blob = bytes(range(256)) * 2
        self.put("snapshot.bin", blob, root=self.state)
        self.put("assets/blob.bin", blob)
        self.assertFails("G4")
        self.put("assets/blob.bin", blob[:-1] + b"!")
        self.assertPasses()

    def test_reserialised_copy_fails(self):
        """重新排序、縮排後位元組不同,但正規化後相同。"""
        reordered = {"flags": dict(reversed(list(self.STATE["flags"].items())))}
        self.put("data/latest.json", json.dumps(reordered, indent=4))
        self.assertFails("G4")

    def test_embedded_subobject_fails(self):
        self.put("data/latest.json", {"items": [], "extra": {"deep": [self.STATE["flags"]["CVE-2026-0001"]
                                                                    | {"pad": "x" * 10}]}})
        # 該子物件與私有的不同(多了 pad),不應命中
        self.assertPasses()
        self.put("data/latest.json", {"items": [], "extra": {"deep": [self.STATE["flags"]]}})
        self.assertFails("G4")

    def test_confirmation_entry_copied_fails(self):
        self.put("data/latest.json", {"cards": [self.CONF["confirmations"][0]]})
        self.assertFails("G4")

    def test_whitelisted_fields_may_appear(self):
        entry = self.CONF["confirmations"][0]
        public = {k: entry[k] for k in ("evidence_type", "evidence_urls", "confirmed_at", "confirmed_by", "status")}
        self.put("data/latest.json", {"items": [{"id": "a", "confirmation": public}]})
        self.assertPasses()

    def test_note_text_anywhere_fails(self):
        for rel, body in (("data/latest.json", {"items": [{"summary": NOTE}]}),
                          ("index.html", f"<p>{NOTE}</p>"),
                          ("app.js", f"const n = '{NOTE.upper()}';"),
                          ("data/history.json", {"x": NOTE.replace(" ", "  ")})):
            with self.subTest(rel=rel):
                self.put(rel, body)
                self.assertFails("G4")
                (self.docs / rel).unlink()

    def test_note_text_with_unicode_escapes_fails(self):
        escaped = "".join(f"\\u{ord(c):04x}" for c in "internal review")
        self.put("data/latest.json", '{"summary": "' + escaped + ': the claim was confirmed by phone with the CISO of the victim"}')
        self.assertFails("G4")

    def test_retracted_reason_fails(self):
        conf = json.loads(json.dumps(self.CONF))
        conf["confirmations"][0].update(status="retracted", retracted_at="2026-10-31", retracted_reason=RETRACT)
        self.put("confirmed_incidents.json", conf, root=self.conf)
        self.put("data/latest.json", {"items": [{"summary": RETRACT}]})
        self.assertFails("G4")
        self.put("data/latest.json", {"items": [{"claimStatus": "retracted", "retracted_at": "2026-10-31"}]})
        self.assertPasses()

    def test_small_shared_objects_do_not_false_positive(self):
        self.put("data/latest.json", {"schemaVersion": 1, "items": [], "short": "TW"})
        self.put("state/small.json", {"schemaVersion": 1, "items": []}, root=self.base)
        self.assertPasses()

    def test_missing_private_dirs_are_fine(self):
        self.put("data/latest.json", {"items": []})
        self.assertEqual(gate.check_public_tree(self.docs, [self.base / "nope"]), [])


class OutputDisciplineTest(TreeCase):
    """失敗訊息只列檢查編號與路徑,不得印出私有內容(INV-47 精神)。"""

    def test_cli_exit_codes_and_no_private_content(self):
        self.put("confirmed_incidents.json", {"c": [{"note": NOTE, "status": "confirmed"}]}, root=self.conf)
        self.put("kev.json", {"secretKey": "SECRET-VALUE-0123456789-ABCDEF", "more": "x" * 40}, root=self.state)
        self.put("data/latest.json", {"items": [{"summary": NOTE}], "leak": {"secretKey": "SECRET-VALUE-0123456789-ABCDEF",
                                                                           "more": "x" * 40}})
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = gate.main([str(self.docs), str(self.conf), str(self.state)])
        self.assertEqual(code, 1)
        shown = out.getvalue() + err.getvalue()
        self.assertIn("G4", shown)
        self.assertIn("data/latest.json", shown)
        for secret in (NOTE, "SECRET-VALUE", "CISO", "xxxxxxxx"):
            self.assertNotIn(secret, shown)

    def test_cli_passes_with_zero(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(gate.main([str(self.docs), str(self.conf), str(self.state)]), 0)

    def test_cli_missing_docs_is_usage_error(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(gate.main([str(self.base / "nope")]), 2)

    def test_control_characters_in_filenames_are_sanitised(self):
        self.put("bad\x1b[31mname.txt", "x")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            gate.main([str(self.docs)])
        self.assertNotIn("\x1b", out.getvalue())


if __name__ == "__main__":
    unittest.main()
