"""發布層(SPEC §3.5 R-1~R-4、§7.4、§10.1 檢查 5;INV-41、INV-46、INV-51、INV-54;AC-G02、G06、G10、G12、AC-P07)。

每個行為都有「應通過」與「應失敗」的案例。全部使用暫存目錄與固定資料,不連網
(部署後核對以注入的假 fetch 測試)。
"""
import ast
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import publisher  # noqa: E402
from publisher import GateFailed, PublishError, pages_artifact  # noqa: E402
from publisher.tree import diff_trees, hash_tree  # noqa: E402

LATEST = {"schemaVersion": 1, "generatedAt": "2026-11-01T12:00:00+08:00", "items": []}


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.docs = self.base / "docs"
        self.out = self.base / "out" / "site"
        self.manifest = self.base / "out" / "manifest.json"
        self.priv = [self.base / "confirmations", self.base / "state"]
        for p in self.priv:
            p.mkdir()
        self.put("index.html", "<!doctype html><title>x</title>")
        self.put("data/latest.json", json.dumps(LATEST))

    def put(self, rel, content, root=None):
        p = (root or self.docs) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return p

    def publish(self, **kw):
        return publisher.publish(self.docs, self.out, private_dirs=self.priv, **kw)

    def listing(self, root):
        return sorted(p.relative_to(root).as_posix() for p in Path(root).rglob("*") if p.is_file())


class PublishHappyPathTest(Base):
    def test_empty_content_passes_and_is_staged_exactly(self):
        result = self.publish()
        self.assertEqual(result.publisher, "pages-artifact")
        self.assertEqual(self.listing(self.out), ["data/latest.json", "index.html"])
        self.assertEqual(diff_trees(result.files, hash_tree(self.out)), {"missing": [], "extra": [], "changed": []})

    def test_truly_empty_tree_passes(self):
        for p in list(self.docs.rglob("*"))[::-1]:
            p.unlink() if p.is_file() else p.rmdir()
        self.publish()
        self.assertEqual(self.listing(self.out), [])

    def test_publish_is_idempotent_full_tree_each_time(self):  # AC-G06
        """INV-54:每次都處理完整的樹;同樣輸入得到同樣的清單。"""
        first = self.publish().files
        import shutil
        shutil.rmtree(self.out.parent)
        self.assertEqual(self.publish().files, first)

    def test_only_one_public_action(self):
        """R-2:對外只暴露一個動作。"""
        funcs = {n for n in publisher.__all__ if callable(getattr(publisher, n)) and not isinstance(getattr(publisher, n), type)}
        self.assertEqual(funcs, {"publish"})

    def test_unknown_publisher_rejected(self):
        with self.assertRaises(PublishError):
            self.publish(publisher="push-public-repo")
        self.assertFalse(self.out.exists())


class GateBlocksPublishTest(Base):
    """守門失敗:不產出任何東西(= 不上傳、不部署、站台維持上一份;AC-P07、INV-41 發布前)。"""

    def assertNothingProduced(self):
        self.assertFalse(self.out.exists())
        self.assertFalse(self.manifest.exists())

    def test_tlp_amber_blocks(self):
        self.put("index.html", "<p>TLP:AMBER</p>")
        with self.assertRaises(GateFailed) as cm:
            self.publish()
        self.assertIn("G3", {f.check for f in cm.exception.findings})
        self.assertNothingProduced()

    def test_marking_key_blocks(self):
        self.put("data/latest.json", json.dumps(dict(LATEST, tlp="AMBER")))
        with self.assertRaises(GateFailed):
            self.publish()
        self.assertNothingProduced()

    def test_path_outside_whitelist_blocks(self):
        self.put("secrets.txt", "x")
        with self.assertRaises(GateFailed):
            self.publish()
        self.assertNothingProduced()

    def test_hidden_file_blocks(self):
        self.put(".env", "x")
        with self.assertRaises(GateFailed):
            self.publish()
        self.assertNothingProduced()

    def test_private_overlap_blocks(self):
        blob = json.dumps({"claims": [{"id": "c1", "note": "private note about a victim confirmation"}]})
        self.put("confirmed.json", blob, root=self.priv[0])
        self.put("data/history.json", blob)
        with self.assertRaises(GateFailed):
            self.publish()
        self.assertNothingProduced()

    def test_previous_stage_is_untouched_when_gate_fails(self):
        self.publish()
        before = hash_tree(self.out)
        self.put("index.html", "<p>TLP:RED</p>")
        with self.assertRaises(GateFailed):
            publisher.publish(self.docs, self.out, private_dirs=self.priv)
        self.assertEqual(hash_tree(self.out), before)

    def test_tree_changed_during_gate_is_refused(self):
        real = publisher.public_gate.check_public_tree

        def mutating(*a, **k):
            result = real(*a, **k)
            self.put("index.html", "<p>swapped after the gate</p>")
            return result

        publisher.public_gate.check_public_tree = mutating
        try:
            with self.assertRaises(publisher.TreeChanged):
                self.publish()
        finally:
            publisher.public_gate.check_public_tree = real
        self.assertFalse(self.out.exists())


class DeliveryFailureTest(Base):
    """INV-54:部署失敗不影響資料,下一輪能重新部署完整的樹。"""

    def test_failed_delivery_leaves_no_partial_output_and_source_untouched(self):
        before = hash_tree(self.docs)
        real = pages_artifact.shutil.copyfile
        calls = []

        def flaky(src, dst):
            calls.append(src)
            if len(calls) == 2:
                raise OSError("disk full")
            return real(src, dst)

        pages_artifact.shutil.copyfile = flaky
        try:
            with self.assertRaises(OSError):
                self.publish()
        finally:
            pages_artifact.shutil.copyfile = real
        self.assertFalse(self.out.exists(), "出錯不得留下半成品")
        self.assertEqual(hash_tree(self.docs), before, "資料(發布樹)不得被動到")
        result = self.publish()                      # 下一輪:完整重做
        self.assertEqual(self.listing(self.out), ["data/latest.json", "index.html"])
        self.assertEqual(result.files, before)

    def test_existing_nonempty_output_dir_is_refused(self):
        self.put("stale.txt", "x", root=self.out)
        with self.assertRaises(PublishError):
            self.publish()
        self.assertEqual(self.listing(self.out), ["stale.txt"])

    def test_empty_existing_output_dir_is_cleaned_on_failure(self):
        self.out.mkdir(parents=True)
        self.put("index.html", "<p>TLP:AMBER</p>")
        with self.assertRaises(GateFailed):
            self.publish()
        self.assertEqual(self.listing(self.out), [])


class VerifyStagedArtifactTest(Base):
    """AC-G10:上傳前內容與守門通過的樹逐檔相同;不同則不上傳。"""

    def setUp(self):
        super().setUp()
        self.expected = self.publish().files

    def check(self):
        return pages_artifact.verify_dir(self.out, self.expected)

    def test_identical_passes(self):
        self.assertEqual(self.check(), {"missing": [], "extra": [], "changed": []})

    def test_modified_file_detected(self):
        self.put("index.html", "<p>changed</p>", root=self.out)
        self.assertEqual(self.check()["changed"], ["index.html"])

    def test_extra_file_detected(self):
        self.put("collector/pii.py", "print(1)", root=self.out)
        self.assertEqual(self.check()["extra"], ["collector/pii.py"])

    def test_extra_hidden_file_detected(self):
        self.put(".nojekyll", "", root=self.out)
        self.assertEqual(self.check()["extra"], [".nojekyll"])

    def test_missing_file_detected(self):
        (self.out / "data" / "latest.json").unlink()
        self.assertEqual(self.check()["missing"], ["data/latest.json"])

    def test_symlink_detected(self):
        (self.out / "index.html").unlink()
        os.symlink(self.docs / "index.html", self.out / "index.html")
        self.assertEqual(self.check()["changed"], ["index.html"])

    def test_symlinked_directory_detected(self):
        os.symlink(self.base, self.out / "extra_dir")
        self.assertEqual(self.check()["extra"], ["extra_dir"])


class CliTest(Base):
    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = pages_artifact.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def stage(self, *extra):
        return self.run_cli("stage", "--docs", str(self.docs), "--out", str(self.out),
                            "--manifest", str(self.manifest), *extra)

    def test_stage_then_verify_pass_and_write_outputs(self):
        gh = self.base / "gh_output"
        code, out, _ = self.stage("--require-latest-json", "--github-output", str(gh))
        self.assertEqual(code, 0, out)
        self.assertEqual(gh.read_text(), f"generated_at={LATEST['generatedAt']}\n")
        code, out, _ = self.run_cli("verify", "--dir", str(self.out), "--manifest", str(self.manifest))
        self.assertEqual(code, 0)
        self.assertIn("data/latest.json", out)       # 上傳前列出內容
        self.assertIn("index.html", out)

    def test_verify_fails_when_artifact_differs(self):
        self.stage()
        self.put("tests/test_x.py", "x", root=self.out)
        code, out, err = self.run_cli("verify", "--dir", str(self.out), "--manifest", str(self.manifest))
        self.assertEqual(code, 1)
        self.assertIn("多出:tests/test_x.py", out)
        self.assertIn("不得上傳", err)

    def test_verify_fails_without_manifest(self):
        code, _, _ = self.run_cli("verify", "--dir", str(self.out), "--manifest", str(self.base / "nope.json"))
        self.assertEqual(code, 1)

    def test_stage_fails_on_tlp_amber_and_produces_nothing(self):
        self.put("index.html", "<p>TLP:AMBER</p>")
        code, out, err = self.stage()
        self.assertEqual(code, 1)
        self.assertIn("G3", out)
        self.assertIn("不得上傳、不得部署", err)
        self.assertFalse(self.out.exists())
        self.assertFalse(self.manifest.exists())

    def test_stage_requires_latest_json_when_asked(self):
        (self.docs / "data" / "latest.json").unlink()
        code, _, err = self.stage("--require-latest-json")
        self.assertEqual(code, 1)
        self.assertIn("latest.json", err)
        self.assertFalse(self.out.exists())
        for bad in ("{}", '{"generatedAt": 5}', "[1]", "not json"):
            with self.subTest(bad=bad):
                self.put("data/latest.json", bad)
                self.assertEqual(self.stage("--require-latest-json")[0], 1)
                self.assertFalse(self.out.exists())

    def test_stage_refuses_output_inside_docs_or_manifest_inside_output(self):
        code, _, _ = self.run_cli("stage", "--docs", str(self.docs), "--out", str(self.docs / "site"),
                                  "--manifest", str(self.manifest))
        self.assertEqual(code, 2)
        code, _, _ = self.run_cli("stage", "--docs", str(self.docs), "--out", str(self.out),
                                  "--manifest", str(self.out / "m.json"))
        self.assertEqual(code, 2)

    def test_module_entrypoint_runs_against_the_real_site(self):
        """端到端:真實的 docs/ 通過守門並產出暫存目錄(空內容可通過守門並部署)。"""
        out, manifest = self.base / "real" / "site", self.base / "real" / "m.json"
        proc = subprocess.run(
            [sys.executable, "-m", "publisher", "stage", "--docs", str(ROOT / "docs"), "--out", str(out),
             "--manifest", str(manifest), "--require-latest-json"],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(self.listing(out), self.listing(ROOT / "docs"))


class AwaitLiveTest(unittest.TestCase):
    """AC-G12 / 檢查 5:部署後核對。"""

    URL = "https://example.invalid/site/data/latest.json"

    def run_wait(self, answers, timeout=600, interval=15):
        seq, slept, now = list(answers), [], [0.0]

        calls = [0]

        def fetch(url):
            calls[0] += 1
            if calls[0] > 200:               # 輪詢沒有上限時要明確失敗,而不是讓測試卡死
                raise AssertionError("輪詢次數超過合理上限:逾時沒有生效")
            return seq.pop(0) if len(seq) > 1 else seq[0]

        def sleep(s):
            slept.append(s)
            now[0] += s

        ok = pages_artifact.await_live(self.URL, "T1", timeout=timeout, interval=interval,
                                       fetch=fetch, sleep=sleep, clock=lambda: now[0])
        return ok, slept

    def test_matches_immediately(self):
        self.assertEqual(self.run_wait(["T1"]), (True, []))

    def test_waits_through_stale_and_unreachable_responses(self):
        ok, slept = self.run_wait([None, "T0", "T0", "T1"])
        self.assertTrue(ok)
        self.assertEqual(slept, [15, 15, 15])

    def test_timeout_returns_false_after_at_most_the_budget(self):
        ok, slept = self.run_wait(["T0"])
        self.assertFalse(ok)
        self.assertLessEqual(sum(slept), 600)
        self.assertGreaterEqual(sum(slept), 600 - 15)

    def test_requires_https_and_expected_value(self):
        with self.assertRaises(ValueError):
            pages_artifact.await_live("http://example.invalid/x.json", "T1", fetch=lambda u: "T1")
        with self.assertRaises(ValueError):
            pages_artifact.await_live(self.URL, "", fetch=lambda u: "T1")

    @contextlib.contextmanager
    def fake_world(self, answer):
        """CLI 層測試用:假的網路與時鐘,並限制呼叫次數,避免實作出錯時卡死或連網。"""
        now, calls = [0.0], [0]
        real_fetch, real_time = pages_artifact._fetch_generated_at, pages_artifact.time

        def fetch(url):
            calls[0] += 1
            if calls[0] > 200:
                raise AssertionError("輪詢次數超過合理上限")
            return answer

        def fake_sleep(s):
            now[0] += s

        class FakeTime:
            monotonic = staticmethod(lambda: now[0])
            sleep = staticmethod(fake_sleep)
            time = staticmethod(real_time.time)

        pages_artifact._fetch_generated_at, pages_artifact.time = fetch, FakeTime
        try:
            yield calls
        finally:
            pages_artifact._fetch_generated_at, pages_artifact.time = real_fetch, real_time

    def test_cli_timeout_is_warning_only_and_exit_zero(self):
        out = io.StringIO()
        with self.fake_world("OLD") as calls, contextlib.redirect_stdout(out):
            code = pages_artifact.main(["await-live", "--url", self.URL, "--expected", "T1",
                                        "--timeout", "600", "--interval", "15"])
        self.assertEqual(code, 0)
        self.assertIn("::warning", out.getvalue())
        self.assertLessEqual(calls[0], 600 // 15 + 1)

    def test_cli_success_when_site_matches(self):
        out = io.StringIO()
        with self.fake_world("T1"), contextlib.redirect_stdout(out):
            self.assertEqual(pages_artifact.main(["await-live", "--url", self.URL, "--expected", "T1"]), 0)
        self.assertNotIn("::warning", out.getvalue())

    def test_cli_writes_the_outcome_for_the_alert_job(self):   # M3 第 11 張:部署後不一致要開單,結束碼仍是 0(AC-G12)
        for site, expected in (("T1", "live=matched\n"), ("OLD", "live=timeout\n")):
            with self.subTest(site=site), tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / "out"
                with self.fake_world(site), contextlib.redirect_stdout(io.StringIO()):
                    code = pages_artifact.main(["await-live", "--url", self.URL, "--expected", "T1",
                                                "--github-output", str(target)])
                self.assertEqual(code, 0)
                self.assertEqual(target.read_text(encoding="utf-8"), expected)

    def test_cli_appends_to_the_output_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "out"
            target.write_text("other=1\n", encoding="utf-8")
            with self.fake_world("T1"), contextlib.redirect_stdout(io.StringIO()):
                pages_artifact.main(["await-live", "--url", self.URL, "--expected", "T1", "--github-output", str(target)])
            self.assertEqual(target.read_text(encoding="utf-8"), "other=1\nlive=matched\n")

    def test_cli_rejects_non_https_without_touching_the_network(self):
        with self.fake_world("T1") as calls, contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pages_artifact.main(["await-live", "--url", "http://x.invalid/a.json",
                                                  "--expected", "T1"]), 2)
        self.assertEqual(calls[0], 0)

    def test_fetch_helper_tolerates_garbage(self):
        class Resp(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False

        real = pages_artifact.urllib.request.urlopen
        try:
            for body, want in ((b'{"generatedAt":"T1"}', "T1"), (b"not json", None), (b"[1]", None),
                               (b'{"generatedAt": 5}', None), (b"\xff\xfe", None)):
                pages_artifact.urllib.request.urlopen = lambda req, timeout=0, b=body: Resp(b)
                self.assertEqual(pages_artifact._fetch_generated_at(self.URL), want, body)

            def boom(req, timeout=0):
                raise OSError("network down")
            pages_artifact.urllib.request.urlopen = boom
            self.assertIsNone(pages_artifact._fetch_generated_at(self.URL))
        finally:
            pages_artifact.urllib.request.urlopen = real


class LayeringTest(unittest.TestCase):
    """R-2:判定層與收集層(collector/)不得引用發布層或任何部署細節。"""

    FORBIDDEN = ("upload-pages", "deploy-pages", "configure-pages", "github.io", "pages-artifact",
                 "github-pages", "GITHUB_OUTPUT")

    def violations(self, source, name):
        tree = ast.parse(source)
        doc_nodes = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                body = node.body
                if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant):
                    doc_nodes.add(id(body[0].value))
        out = []
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            out += [f"{name}:{node.lineno} 匯入 {n}" for n in names if n.split(".")[0] == "publisher"]
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in doc_nodes:
                out += [f"{name}:{node.lineno} 字串含部署細節 {t!r}" for t in self.FORBIDDEN if t in node.value]
        return out

    def test_collector_does_not_know_how_it_is_published(self):
        found = []
        for py in sorted((ROOT / "collector").glob("*.py")):
            found += self.violations(py.read_text(encoding="utf-8"), py.name)
        self.assertEqual(found, [])

    def test_detector_catches_violations(self):
        for src in ("import publisher", "from publisher import publish", "from publisher.tree import x",
                    'URL = "https://x.github.io/y"', 'STEP = "actions/upload-pages-artifact"'):
            with self.subTest(src=src):
                self.assertTrue(self.violations(src, "t.py"))
        self.assertEqual(self.violations('"""提到 upload-pages-artifact 的說明"""\nx = 1', "t.py"), [])

    def test_publisher_only_depends_on_the_gate(self):
        """發布層只依賴守門,不依賴收集層的其他模組。"""
        bad = []
        for py in sorted((ROOT / "publisher").glob("*.py")):
            for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
                mods = []
                if isinstance(node, ast.Import):
                    mods = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    mods = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
                bad += [f"{py.name}: {m}" for m in mods
                        if m.startswith("collector.") and m not in ("collector.public_gate", "collector")
                        and not m.startswith("collector.public_gate")]
        self.assertEqual(bad, [])

    def test_publisher_is_stdlib_only(self):
        std = set(sys.stdlib_module_names) | {"publisher", "collector"}
        bad = []
        for py in (ROOT / "publisher").glob("*.py"):
            for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                    [node.module] if isinstance(node, ast.ImportFrom) and node.level == 0 else [])
                bad += [f"{py.name}: {n}" for n in names if n.split(".")[0] not in std]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
