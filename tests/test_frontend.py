"""前端測試基礎(SPEC §9 F-9、AC-Z02、AC-F01):由 Python 測試統一呼叫 Node。

這樣拉取請求驗證的既有步驟(`python -m unittest discover -s tests`)就同時涵蓋:
`node --check` 語法檢查,以及 `node --test` 的繪製煙霧測試;不必改工作流程。
只用 Node 內建模組:不得有 package.json,JS 只能 `require('node:...')` 或相對路徑。
"""
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

NODE = shutil.which("node")
JS_ROOTS = ("docs", "tests/frontend")
SKIP_DIRS = {"node_modules", ".git"}


def js_files(root):
    return sorted(p for p in root.rglob("*") if p.suffix in (".js", ".mjs", ".cjs")
                  and not (SKIP_DIRS & set(p.relative_to(root).parts)))


def check_syntax(files):
    """回傳 `[(檔名, 錯誤輸出)]`;空表示全部通過。"""
    bad = []
    for f in files:
        r = subprocess.run([NODE, "--check", str(f)], capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            bad.append((f.name, r.stderr.strip()))
    return bad


def disallowed_imports(text):
    """JS 原始碼裡不是 `node:` 內建模組、也不是相對路徑的 require/import。"""
    specs = re.findall(r"""require\(\s*['"]([^'"]+)['"]\s*\)""", text)
    specs += re.findall(r"""(?:^|\s)import\s[^;'"]*?from\s*['"]([^'"]+)['"]""", text, re.M)
    specs += re.findall(r"""(?:^|\s)import\s*['"]([^'"]+)['"]""", text, re.M)
    specs += re.findall(r"""import\(\s*['"]([^'"]+)['"]\s*\)""", text)
    return [s for s in specs if not (s.startswith("node:") or s.startswith("./") or s.startswith("../"))]


@unittest.skipIf(NODE is None, "找不到 node")
class NodeAvailabilityNote(unittest.TestCase):
    def test_node_major_version(self):
        out = subprocess.run([NODE, "--version"], capture_output=True, text=True).stdout.strip()
        self.assertGreaterEqual(int(out.lstrip("v").split(".")[0]), 20, out)


class NodePresentTest(unittest.TestCase):
    def test_node_is_installed(self):
        # 不用 skip:CI 與開發機都必須有 Node,否則前端測試會被悄悄略過
        self.assertIsNotNone(NODE, "找不到 node;前端測試需要 Node 20 以上")


@unittest.skipIf(NODE is None, "找不到 node")
class SyntaxCheckTest(unittest.TestCase):
    def test_all_js_files_pass_node_check(self):
        files = [f for r in JS_ROOTS for f in js_files(ROOT / r)]
        self.assertGreaterEqual(len(files), 4)                       # 至少含測試座本身
        self.assertEqual(check_syntax(files), [])

    def test_check_actually_detects_syntax_errors(self):
        with tempfile.TemporaryDirectory() as d:
            ok, bad = Path(d, "ok.js"), Path(d, "bad.js")
            ok.write_text("const a = 1;\n", encoding="utf-8")
            bad.write_text("const = ;\nfunction (\n", encoding="utf-8")
            result = check_syntax(js_files(Path(d)))
            self.assertEqual([name for name, _ in result], ["bad.js"])
            self.assertIn("SyntaxError", result[0][1])

    def test_docs_tree_is_scanned(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "app.js").write_text("let = ;", encoding="utf-8")
            Path(d, "sub").mkdir()
            Path(d, "sub", "x.mjs").write_text("export const a = 1;", encoding="utf-8")
            Path(d, "node_modules").mkdir()
            Path(d, "node_modules", "skip.js").write_text("let = ;", encoding="utf-8")
            self.assertEqual([p.name for p in js_files(Path(d))], ["app.js", "x.mjs"])


@unittest.skipIf(NODE is None, "找不到 node")
class RenderSmokeTest(unittest.TestCase):
    def test_node_test_suite_passes(self):
        files = sorted(str(p) for p in (ROOT / "tests" / "frontend").glob("*.test.js"))
        self.assertGreaterEqual(len(files), 2)
        r = subprocess.run([NODE, "--test", "--test-reporter=tap", *files], capture_output=True, text=True, timeout=300, cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-1000:])
        counts = {k: int(v) for k, v in re.findall(r"^# (tests|pass|fail|skipped|cancelled) (\d+)$", r.stdout, re.M)}
        self.assertEqual((counts["fail"], counts["skipped"], counts["cancelled"]), (0, 0, 0))
        self.assertGreaterEqual(counts["tests"], 40)                  # 整批被略過或只剩零星幾項也算失敗
        self.assertEqual(counts["pass"], counts["tests"])


class ZeroDependencyTest(unittest.TestCase):
    """AC-Z02:前端測試只用 Node 內建模組,專案沒有 package.json 相依。"""

    def test_no_package_manifests(self):
        names = ("package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "npm-shrinkwrap.json",
                 ".npmrc", "bun.lockb")
        found = [p.relative_to(ROOT).as_posix() for n in names for p in ROOT.rglob(n)
                 if not ({".git", "node_modules"} & set(p.relative_to(ROOT).parts))]
        self.assertEqual(found, [])

    def test_js_imports_only_builtins_or_relative(self):
        for root in JS_ROOTS:
            for f in js_files(ROOT / root):
                self.assertEqual(disallowed_imports(f.read_text(encoding="utf-8")), [], f.name)

    def test_import_detector_catches_packages(self):
        bad = ("const x = require('jsdom');\nimport y from 'lodash';\nimport 'left-pad';\n"
               "const z = await import('react');\nimport {a} from \"@scope/pkg\";\n")
        self.assertEqual(sorted(disallowed_imports(bad)), ["@scope/pkg", "jsdom", "left-pad", "lodash", "react"])
        ok = "const t = require('node:test');\nconst h = require('./harness.js');\nimport fs from 'node:fs';\nimport '../x.js';\n"
        self.assertEqual(disallowed_imports(ok), [])
        self.assertEqual(disallowed_imports("const fs = require('fs');"), ["fs"])   # 要寫 node: 前綴,避免被套件遮蔽

    def test_no_node_modules_directory(self):
        self.assertFalse((ROOT / "node_modules").exists())


if __name__ == "__main__":
    unittest.main()
