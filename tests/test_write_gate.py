"""唯一寫檔出口(SPEC §10.3、INV-44、INV-70;AC-G09)。"""
import ast
import json
import shutil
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

    def test_a_per_claim_url_never_lands_whatever_its_spelling(self):   # M2 第 22 張;§10.3、AC-P10
        token = "QWNtZUBzdG9ybQ=="                                       # base64("Acme@storm")
        claims = [dict(dirty(), id=f"c{n}", sourceKey="ransomware_live", url=url) for n, url in enumerate(
            (f"https://ransomware.live/id/{token}", f"http://www.ransomware.live/id/{token}",
             "https://www.acme-widgets.example/about", "http://qilinabcdefgh.onion/post/acme"))]
        for payload in (claims, {"items": {c["id"]: c for c in claims}}):
            with self.subTest(shape=type(payload).__name__):
                write_gate.write_public_json(self.path, payload)
                text = self.read()
                for raw in (token, "acme-widgets.example", ".onion"):
                    self.assertNotIn(raw, text)
                self.assertEqual(text.count('"url": "https://www.ransomware.live"'), 4)   # 四筆都還在,網址換成首頁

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

    def test_a_failed_replace_keeps_the_existing_file_and_leaves_no_temp_file(self):   # §5 開頭、M2 第 02 張
        write_gate.write_public_json(self.path, [{"id": "old", "tags": []}])
        before = self.read()
        with mock.patch.object(write_gate.os, "replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                write_gate.write_public_json(self.path, [{"id": "new", "tags": []}])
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


class KeyedItemsTest(unittest.TestCase):
    """月封存 `{"items": {id: 項目}}` 與歷史 `{"events": {id: 事件}}`:以 id 為鍵的字典也經同一套遮蔽(M2 第 02 張)。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "data" / "archive" / "2026-11.json"

    def write(self, payload, **kw):
        return write_gate.write_public_json(self.path, payload, **kw)

    def landed(self):
        return self.path.read_text(encoding="utf-8")

    def test_pii_in_an_id_keyed_dict_never_lands(self):
        cases = [("月封存", {"items": {"d1": dirty("d1")}}, {}),
                 ("歷史", {"runs": [], "events": {"d1": dirty("d1")}}, {"items_key": "events"})]
        for name, payload, kw in cases:
            with self.subTest(name):
                report = self.write(payload, **kw)
                text = self.landed()
                self.assertIn('"d1"', text, "前提:項目確實寫出")
                for raw in (RAW_EMAIL, RAW_HOST, RAW_PHONE):
                    self.assertNotIn(raw, text)
                self.assertIn("已遮蔽#", text)
                self.assertEqual((report.written, report.dropped), (1, 0))

    def test_keys_order_and_non_darkweb_entries_are_kept(self):
        news = {"id": "n", "tags": ["news"], "summary": "ok"}
        self.write({"items": {"n": news, "d1": dirty("d1")}})
        data = json.loads(self.landed())
        self.assertEqual(list(data["items"]), ["n", "d1"])
        self.assertEqual(data["items"]["n"], news)

    def test_a_mask_failure_drops_that_key_and_reports(self):
        real = pii.mask_item

        def flaky(item):
            if item["id"] == "bad":
                raise RuntimeError("boom " + RAW_EMAIL)
            return real(item)

        with mock.patch.object(pii, "mask_item", flaky):
            report = self.write({"items": {"k-bad": dirty("bad"), "k-good": dirty("good")}})
        self.assertEqual((report.written, report.dropped), (1, 1))
        self.assertEqual(report.drop_reasons, [{"id": "k-bad", "error": "RuntimeError"}], "記字典的鍵,不是項目 id")
        self.assertEqual(list(json.loads(self.landed())["items"]), ["k-good"])
        self.assertNotIn(RAW_EMAIL, self.landed())

    def test_screen_takes_an_id_keyed_dict_and_reports_what_writing_it_would(self):   # M2 第 07 張(承接第 02 張)
        real = pii.mask_item

        def flaky(item):
            if item["id"] == "bad":
                raise RuntimeError("boom")
            return real(item)

        keyed = {"k-bad": dirty("bad"), "k-good": dirty("good")}
        with mock.patch.object(pii, "mask_item", flaky):
            kept, screened = write_gate.screen(keyed)
            written = self.write({"items": keyed})
        self.assertEqual(kept, {"k-good": keyed["k-good"]}, "回傳遮得了的原始項目,鍵不變")
        self.assertEqual((screened.written, screened.dropped, screened.drop_reasons),
                         (written.written, written.dropped, written.drop_reasons))

    def test_input_dict_not_mutated(self):
        payload = {"items": {"d1": dirty("d1")}}
        snapshot = json.dumps(payload)
        self.write(payload)
        self.assertEqual(json.dumps(payload), snapshot)


class SingleExitTest(unittest.TestCase):
    """整個專案(`tests/` 以外的 .py)除 write_gate.py 與下列逐條白名單外,不得有任何直接寫檔的呼叫。

    工作流程的 shell 寫檔不在此掃描範圍(第 23 張);`getattr` 之類的動態呼叫也抓不到。"""

    WRITE_ATTRS = {"write_text", "write_bytes", "dump", "replace", "rename", "mkstemp", "touch",
                   "NamedTemporaryFile", "copyfile", "copy", "copy2", "move",
                   "unlink", "remove", "rmtree", "rmdir"}                      # 刪檔也只經寫檔出口(M2 第 02 張)
    # (檔案, 寫法) → 理由。寫法是 violations() 去掉行號後的字串;行號會變,寫法不會
    ALLOWED = {
        ("collector/write_gate.py", ".mkstemp()"): "唯一寫檔出口本身:同目錄暫存檔",
        ("collector/write_gate.py", ".replace()"): "唯一寫檔出口本身:原子取代",
        ("collector/write_gate.py", ".unlink()"): "唯一寫檔出口本身:寫入失敗時清掉同目錄暫存檔",
        ("collector/write_gate.py", ".remove()"): "兩個刪檔出口:remove_public_file 只刪月封存與先制簡報每日檔;"
                                                 "remove_private_state 只刪已遷入歷史檔的 state/source-freshness.json",
        ("publisher/pages_artifact.py", ".copyfile()"): "把守門通過的 docs/ 原樣複製到部署暫存目錄,不產生新內容",
        ("publisher/pages_artifact.py", ".write_text()"): "部署清單(檔名與雜湊),寫在 docs/ 以外的暫存位置",
        ("publisher/pages_artifact.py", "open(mode='a')"): "GitHub Actions 的 GITHUB_OUTPUT 步驟輸出",
        ("publisher/pages_artifact.py", ".rmtree()"): "部署暫存目錄(docs/ 以外):出錯時清掉半成品、重做前清空舊內容(INV-54)",
        ("publisher/pages_artifact.py", ".unlink()"): "部署暫存目錄(docs/ 以外):重做前清空舊檔",
        ("publisher/tree.py", ".remove()"): "list.remove:把符號連結目錄從 os.walk 的 dirnames 拿掉(不是檔案操作,偵測器同名誤報)",
        ("tools/audit_pages.py", ".open()"): "查核工具:tarfile.open 唯讀開啟部署 artifact(不是寫檔,偵測器同名誤報)",
        ("tools/audit_pages.py", ".write_bytes()"): "查核工具:站台下載內容寫進暫存目錄(docs/ 以外)交給公開守門,檢查完即刪(M4 第 14 張)",
        ("tools/mutrun.py", ".copy()"): "開發工具:備份與還原 docs/data/latest.json",
        ("tools/mutrun.py", ".replace()"): "開發工具:str.replace 套用變異字串(不是檔案操作,偵測器同名誤報)",
        ("tools/mutrun.py", "open(mode='w')"): "開發工具:寫入變異版本並在結束時還原被變異檔",
        ("tools/mutrun.py", ".rmtree()"): "開發工具:每次執行前清掉 __pycache__",
        ("tools/mutrun.py", ".remove()"): "開發工具:刪掉測試在 docs/ 下產生的未追蹤檔案",
    }

    def scanned(self):
        for py in sorted(ROOT.rglob("*.py")):
            rel = py.relative_to(ROOT)
            if rel.parts[0] == "tests" or "__pycache__" in rel.parts or any(p.startswith(".") for p in rel.parts):
                continue
            yield rel.as_posix(), py.read_text(encoding="utf-8")

    def found(self):
        """{(檔案, 寫法): [行號…]}"""
        out = {}
        for rel, source in self.scanned():
            for v in self.violations(source, rel):
                path, rest = v.split(":", 1)
                line, kind = rest.split(" ", 1)
                out.setdefault((path, kind), []).append(int(line))
        return out

    def test_project_has_no_other_write_path(self):
        extra = {f"{p}:{lines} {k}" for (p, k), lines in self.found().items() if (p, k) not in self.ALLOWED}
        self.assertEqual(extra, set())

    def test_allowlist_has_no_stale_entries(self):
        self.assertEqual(set(self.ALLOWED) - set(self.found()), set())

    def test_scan_covers_the_whole_project(self):
        tops = {rel.split("/", 1)[0] for rel, _ in self.scanned()}
        self.assertLessEqual({"collector", "publisher", "tools"}, tops)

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

    def test_detector_catches_write_attempts(self):
        """偵測器本身要有效,否則上一項永遠綠燈。"""
        for src in ('open("a","w")', 'Path("a").write_text("x")', 'json.dump(o, f)',
                    'open("a", mode="ab")', 'p.open("w")', 'os.open("a", os.O_WRONLY)', 'Path("a").touch()',
                    'os.remove("a")', 'os.unlink("a")', 'Path("a").unlink()', 'shutil.rmtree("d")', 'Path("d").rmdir()'):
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


class RemovePublicFileTest(unittest.TestCase):
    """保留天數的刪檔出口(M2 第 02 張):只刪月封存與先制簡報每日檔;其他路徑一律拒絕,檔案不動。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.docs = Path(self.tmp.name) / "docs"
        for rel in ("data/latest.json", "data/history.json", "data/archive/index.json", "data/archive/2026-07.json",
                    "data/preempt/index.json", "data/preempt/2026-07-15.json", "index.html"):
            (self.docs / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.docs / rel).write_text("{}\n", encoding="utf-8")
        (Path(self.tmp.name) / "outside.json").write_text("{}\n", encoding="utf-8")

    def exists(self, rel):
        return (self.docs / rel).exists()

    def test_an_archive_month_and_a_preempt_day_are_removed(self):
        for rel in ("data/archive/2026-07.json", "data/preempt/2026-07-15.json"):
            with self.subTest(rel=rel):
                self.assertTrue(self.exists(rel), "前提:檔案存在")
                self.assertTrue(write_gate.remove_public_file(rel, self.docs))
                self.assertFalse(self.exists(rel))
        self.assertTrue(self.exists("data/archive/index.json"), "同目錄的其他檔案不受影響")

    def test_a_missing_allowed_file_is_a_no_op(self):
        self.assertFalse(write_gate.remove_public_file("data/archive/2026-01.json", self.docs))

    def test_every_other_path_is_refused_and_left_alone(self):
        absolute = str(self.docs / "data/archive/2026-07.json")
        for rel in ("data/latest.json", "data/history.json", "data/archive/index.json", "data/preempt/index.json",
                    "index.html", "data/archive/2026-13.json", "data/preempt/2026-07-32.json",
                    "data/archive/../latest.json", "../outside.json", "data/archive/2026-07.json/..",
                    "./data/archive/2026-07.json", absolute, ""):
            with self.subTest(rel=rel):
                with self.assertRaises(ValueError):
                    write_gate.remove_public_file(rel, self.docs)
        for rel in ("data/latest.json", "data/history.json", "data/archive/index.json", "data/archive/2026-07.json",
                    "data/preempt/index.json", "index.html"):
            self.assertTrue(self.exists(rel), rel)
        self.assertTrue((Path(self.tmp.name) / "outside.json").exists())

    def test_full_width_digits_are_refused(self):
        rel = "data/archive/２０２６-07.json"
        (self.docs / rel).write_text("{}\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            write_gate.remove_public_file(rel, self.docs)
        self.assertTrue(self.exists(rel))

    def test_a_symlinked_directory_pointing_outside_docs_is_refused(self):
        outside = Path(self.tmp.name) / "elsewhere"
        outside.mkdir()
        (outside / "2026-09.json").write_text("{}\n", encoding="utf-8")
        shutil.rmtree(self.docs / "data/archive")
        (self.docs / "data/archive").symlink_to(outside, target_is_directory=True)
        self.assertTrue(self.exists("data/archive/2026-09.json"), "前提:經符號連結看得到外部檔案")
        with self.assertRaises(ValueError):
            write_gate.remove_public_file("data/archive/2026-09.json", self.docs)
        self.assertTrue((outside / "2026-09.json").exists())

    def test_a_directory_with_a_month_name_raises_and_is_left_alone(self):
        (self.docs / "data/archive/2026-08.json").mkdir()
        with self.assertRaises(IsADirectoryError):
            write_gate.remove_public_file("data/archive/2026-08.json", self.docs)
        self.assertTrue((self.docs / "data/archive/2026-08.json").is_dir())



class RemovePrivateStateTest(unittest.TestCase):
    """M1 暫存新鮮度檔的刪檔出口(M2 第 04 張;決議 H2):只刪 `state/source-freshness.json`,其他路徑一律拒絕。"""

    KEEP = ("state/source-ledger-manual.json", "state/source-ledger-auto.json", "state/confirmation-diagnostics.json",
            "state/source-diagnostics.json",                                       # M4 第 17 張
            "confirmations/confirmed_incidents.json", "docs/data/latest.json")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        for rel in ("state/source-freshness.json", *self.KEEP):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text("{}\n", encoding="utf-8")
        (Path(self.tmp.name) / "outside.json").write_text("{}\n", encoding="utf-8")

    def test_the_legacy_freshness_file_is_removed_once(self):
        self.assertTrue(write_gate.remove_private_state("state/source-freshness.json", self.root))
        self.assertFalse((self.root / "state/source-freshness.json").exists())
        self.assertFalse(write_gate.remove_private_state("state/source-freshness.json", self.root))   # 已刪:不是錯誤

    def test_every_other_path_is_refused_and_left_alone(self):
        absolute = str(self.root / "state/source-freshness.json")
        for rel in (*self.KEEP, "state/../state/source-freshness.json", "../outside.json", "./state/source-freshness.json",
                    "state/source-freshness.json/..", absolute, ""):
            with self.subTest(rel=rel):
                with self.assertRaises(ValueError):
                    write_gate.remove_private_state(rel, self.root)
        for rel in ("state/source-freshness.json", *self.KEEP):
            self.assertTrue((self.root / rel).exists(), rel)
        self.assertTrue((Path(self.tmp.name) / "outside.json").exists())

if __name__ == "__main__":
    unittest.main()
