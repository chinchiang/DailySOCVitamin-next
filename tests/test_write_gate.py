"""唯一寫檔出口(SPEC §10.3、INV-44、INV-70;AC-G09)。"""
import ast
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import pii, write_gate  # noqa: E402

RAW_EMAIL = "victim.admin@acme.example.com"
RAW_HOST = "dc01.acme.corp"
RAW_PHONE = "+886 2 2345 6789"


def dirty(ident="d1"):
    return {"id": ident, "tags": ["darkweb"], "sourceKey": "ransomware_live",
            "victimName": f"Acme {RAW_HOST}", "title": "Acme claimed",
            "summary": f"mail {RAW_EMAIL} call {RAW_PHONE} host {RAW_HOST}"}


class WriteGateBehaviourTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "out" / "latest.json"

    def read(self):
        return self.path.read_text(encoding="utf-8")

    def test_pii_cannot_land_verbatim(self):
        for payload in ([dirty()], {"generatedAt": "t", "items": [dirty()]}):
            with self.subTest(shape=type(payload).__name__):
                write_gate.write_public_json(self.path, payload)
                text = self.read()
                for raw in (RAW_EMAIL, RAW_HOST, RAW_PHONE):
                    self.assertNotIn(raw, text)
                self.assertIn("已遮蔽#", text)

    def test_victim_name_never_lands_verbatim(self):
        item = dict(dirty(), victimName="Acme Semiconductor", title="Acme Semiconductor claimed")
        write_gate.write_public_json(self.path, [item])
        text = self.read()
        self.assertNotIn("Acme Semiconductor", text)
        self.assertEqual(text.count("受害者 已遮蔽#"), 2)

    def test_other_keys_and_non_darkweb_pass_through(self):
        news = {"id": "n", "tags": ["news"], "summary": "ok"}
        write_gate.write_public_json(self.path, {"generatedAt": "t", "items": [news]})
        data = json.loads(self.read())
        self.assertEqual(data, {"generatedAt": "t", "items": [news]})

    def test_mask_failure_drops_item_and_reports(self):
        real = pii.mask_item

        def flaky(item):
            if item["id"] == "bad":
                raise RuntimeError("boom " + RAW_EMAIL)
            return real(item)

        with mock.patch.object(pii, "mask_item", flaky):
            report = write_gate.write_public_json(self.path, [dirty("bad"), dirty("good")])
        self.assertEqual((report.written, report.dropped), (1, 1))
        self.assertEqual(report.drop_reasons, [{"id": "bad", "error": "RuntimeError"}])
        text = self.read()
        self.assertNotIn('"bad"', text)
        self.assertIn('"good"', text)
        self.assertNotIn(RAW_EMAIL, text)
        # 報告本身不得帶出例外訊息(訊息可能含個資)
        self.assertNotIn(RAW_EMAIL, json.dumps(report.drop_reasons))

    def test_all_items_failing_writes_empty_not_raw(self):
        with mock.patch.object(pii, "mask_item", side_effect=ValueError("x")):
            report = write_gate.write_public_json(self.path, [dirty()])
        self.assertEqual(report.dropped, 1)
        self.assertEqual(json.loads(self.read()), [])

    def test_failed_serialization_keeps_existing_file(self):
        write_gate.write_public_json(self.path, [{"id": "old", "tags": []}])
        before = self.read()
        with self.assertRaises(TypeError):
            write_gate.write_public_json(self.path, [{"id": "n", "tags": [], "bad": object()}])
        self.assertEqual(self.read(), before)
        self.assertEqual([p.name for p in self.path.parent.iterdir()], ["latest.json"])

    def test_bad_payload_type_rejected(self):
        with self.assertRaises(TypeError):
            write_gate.write_public_json(self.path, "text")
        self.assertFalse(self.path.exists())

    def test_input_not_mutated(self):
        item = dirty()
        snapshot = json.dumps(item)
        write_gate.write_public_json(self.path, [item])
        self.assertEqual(json.dumps(item), snapshot)


class SingleExitTest(unittest.TestCase):
    """除 write_gate.py 外,collector/ 內不得有任何直接寫檔的呼叫。"""

    WRITE_ATTRS = {"write_text", "write_bytes", "dump", "replace", "rename", "mkstemp",
                   "NamedTemporaryFile", "copyfile", "copy", "copy2", "move"}
    ALLOWED = {"write_gate.py"}

    def violations(self, source, name):
        out = []
        for node in ast.walk(ast.parse(source)):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            if isinstance(f, ast.Name) and f.id == "open":
                mode = None
                if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                    mode = node.args[1].value
                for kw in node.keywords:
                    if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                        mode = kw.value.value
                if mode is None or any(c in str(mode) for c in "wax+"):
                    if mode is not None:
                        out.append(f"{name}:{node.lineno} open(mode={mode!r})")
            elif isinstance(f, ast.Attribute) and f.attr in self.WRITE_ATTRS:
                out.append(f"{name}:{node.lineno} .{f.attr}()")
            elif isinstance(f, ast.Attribute) and f.attr == "open":
                out.append(f"{name}:{node.lineno} .open()")
        return out

    def test_collector_has_no_other_write_path(self):
        found = []
        for py in sorted((ROOT / "collector").glob("*.py")):
            if py.name in self.ALLOWED:
                continue
            found += self.violations(py.read_text(encoding="utf-8"), py.name)
        self.assertEqual(found, [])

    def test_detector_catches_write_attempts(self):
        """偵測器本身要有效,否則上一項永遠綠燈。"""
        for src in ('open("a","w")', 'Path("a").write_text("x")', 'json.dump(o, f)',
                    'open("a", mode="ab")', 'p.open("w")'):
            with self.subTest(src=src):
                self.assertTrue(self.violations(src, "t.py"), src)
        self.assertEqual(self.violations('open("a")\nopen("a","r")', "t.py"), [])


class StdlibOnlyTest(unittest.TestCase):
    """INV-70:專案內沒有相依宣告檔,且 collector/ 只匯入標準函式庫與自己。"""

    DEP_FILES = ("requirements*.txt", "pyproject.toml", "setup.py", "setup.cfg", "Pipfile",
                 "Pipfile.lock", "poetry.lock", "uv.lock", "environment.yml", "tox.ini", "constraints*.txt")

    def test_no_dependency_manifest(self):
        found = []
        for pat in self.DEP_FILES:
            found += [str(p.relative_to(ROOT)) for p in ROOT.rglob(pat)
                      if ".git" not in p.parts]
        self.assertEqual(found, [])

    def test_collector_imports_only_stdlib(self):
        std = set(sys.stdlib_module_names) | {"collector"}
        bad = []
        for py in (ROOT / "collector").glob("*.py"):
            for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    names = [node.module]
                bad += [f"{py.name}: {n}" for n in names if n.split(".")[0] not in std]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
