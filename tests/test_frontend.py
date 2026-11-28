"""前端測試基礎(SPEC §9 F-9、AC-Z02、AC-F01):由 Python 測試統一呼叫 Node。

這樣拉取請求驗證的既有步驟(`python -m unittest discover -s tests`)就同時涵蓋:
`node --check` 語法檢查,以及 `node --test` 的繪製煙霧測試;不必改工作流程。
只用 Node 內建模組:不得有 package.json,JS 只能 `require('node:...')` 或相對路徑。
"""
import json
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
        self.assertGreaterEqual(int(out.lstrip("v").split(".")[0]), 22, out)        # SPEC §3:Node 22;CI 由 setup-node 固定


class NodePresentTest(unittest.TestCase):
    def test_node_is_installed(self):
        # 不用 skip:CI 與開發機都必須有 Node,否則前端測試會被悄悄略過
        self.assertIsNotNone(NODE, "找不到 node;前端測試需要 Node 22 以上")


CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
       "base-uri 'none'; form-action 'none'")


class ContentSecurityPolicyTest(unittest.TestCase):
    """M3 第 15 張(L2-17;擁有者 2026-11-27 裁示):前端以 `<meta>` 設嚴格的 CSP——只允許同源的指令碼、樣式、圖片與資料請求。
    頁面沒有行內指令碼與行內樣式,所以不需要 `'unsafe-inline'`;這裡同時鎖住「之後也不得出現」,否則會被自己的 CSP 擋掉。"""

    def setUp(self):
        self.html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        self.js = (ROOT / "docs" / "app.js").read_text(encoding="utf-8")

    def test_the_page_declares_exactly_this_policy_before_loading_anything(self):
        metas = re.findall(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">', self.html)
        self.assertEqual(metas, [CSP])
        at = self.html.index("Content-Security-Policy")
        self.assertLess(at, self.html.index("<link "), "CSP 要在樣式表之前")
        self.assertLess(at, self.html.index("<script "), "CSP 要在指令碼之前")

    def test_the_policy_allows_nothing_inline_and_nothing_remote(self):
        [policy] = re.findall(r'http-equiv="Content-Security-Policy" content="([^"]*)"', self.html)      # 讀頁面上的,不是測試自己的常數
        for forbidden in ("unsafe-inline", "unsafe-eval", "http:", "https:", "*", "data:", "blob:"):
            self.assertNotIn(forbidden, policy)
        self.assertIn("default-src 'none'", policy)

    def test_the_page_has_no_inline_script_style_or_handlers(self):
        self.assertEqual(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", self.html), [], "不得有行內指令碼")
        self.assertNotRegex(self.html, r"<style\b|\sstyle=|\son[a-z]+=", "不得有行內樣式或事件屬性")

    def test_the_script_never_builds_inline_styles_handlers_or_code_from_strings(self):
        for pattern, what in ((r"style=", "行內樣式"), (r"\bon[a-z]+=[\"']", "事件屬性"), (r"\beval\(|new Function\(", "由字串執行程式"),
                              (r"\.style\b|cssText", "以程式設定行內樣式"), (r"createElement\(['\"](script|style|link)", "動態載入指令碼或樣式"),
                              (r"setAttribute\(\s*['\"](style|on[a-z]+)", "以 setAttribute 設行內樣式或事件"),
                              (r"insertAdjacentHTML|document\.write", "繞過繪製出口插入 HTML"),
                              (r"set(Timeout|Interval)\(\s*['\"]", "以字串當計時器的程式")):
            with self.subTest(what=what):
                self.assertNotRegex(self.js, pattern, f"app.js 不得有{what}(會被 CSP 擋掉)")

    def test_every_resource_the_page_loads_is_same_origin(self):
        refs = re.findall(r'(?:src|href)="([^"]+)"', self.html)
        self.assertEqual(sorted(refs), ["app.js", "style.css"])
        css = (ROOT / "docs" / "style.css").read_text(encoding="utf-8")
        self.assertNotRegex(css, r"url\(|@import", "樣式表不得再載入其他資源")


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


def default_group_names():
    """預設名單的群組與子產業名稱(zh/en);前端不得寫死這些字樣(F-15、AC-W01;M2 第 09 張)。"""
    data = json.loads((ROOT / "collector" / "watchlist.json").read_text(encoding="utf-8"))
    return sorted({n for g in data["groups"]
                   for n in [g["zh"], g["en"], *(x for s in g.get("subsectors", []) for x in (s["zh"], s["en"]))]})


def hardcoded_names(text, names):
    return [n for n in names if n in text]


def frontend_sources(docs):
    """前端原始碼(docs 最上層的 js/html/css);`docs/data/` 是收集器產出的資料,本來就帶名單名稱。"""
    return sorted(p for p in docs.glob("*") if p.suffix in (".js", ".html", ".css"))


class NoHardcodedGroupNamesTest(unittest.TestCase):
    """群組名稱、KPI 標籤、子產業標籤一律讀 `watchlistMeta`(§5.8、F-15、AC-W01)。"""

    def test_frontend_sources_do_not_spell_out_default_group_names(self):
        files = frontend_sources(ROOT / "docs")
        self.assertLessEqual({"app.js", "index.html", "style.css"}, {p.name for p in files}, "前提:掃到前端原始碼")
        names = default_group_names()
        self.assertIn("電子五哥", names, "前提:讀到預設名單")
        for p in files:
            with self.subTest(p.name):
                self.assertEqual(hardcoded_names(p.read_text(encoding="utf-8"), names), [])

    def test_the_detector_finds_a_name_spelt_out_in_source(self):
        self.assertEqual(hardcoded_names("var t = '晶圓代工';", ["電子五哥", "晶圓代工"]), ["晶圓代工"])
        self.assertEqual(hardcoded_names("var t = s.kpiGroup;", ["電子五哥"]), [])

    def test_only_top_level_frontend_sources_are_scanned(self):
        with tempfile.TemporaryDirectory() as d:
            for rel in ("app.js", "index.html", "style.css", "notes.md", "data/latest.json"):
                Path(d, rel).parent.mkdir(parents=True, exist_ok=True)
                Path(d, rel).write_text("x", encoding="utf-8")
            self.assertEqual([p.name for p in frontend_sources(Path(d))], ["app.js", "index.html", "style.css"])


if __name__ == "__main__":
    unittest.main()
