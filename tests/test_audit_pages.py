"""M4 公開站台查核。固定下載回應可驗證部署版本比對與私有特徵掃描。"""
import ast
import contextlib
import hashlib
import io
import json
import os
import tarfile
import tempfile
import unittest
from pathlib import Path

from collector.source_ledger import LedgerError
from tools.audit_pages import LEDGER_FIELDS, LEGACY_IDENTIFIERS, ROOT, PRIVATE_PROBES, artifact_files, audit, crawl, main, probe, source_identifiers

LATEST = "data/latest.json"
MISMATCH = (LATEST, "與部署 artifact 不符")
BASIS = "private audit fixture"


def as_json(text):
    """站台下載內容:合法 JSON(不合法的 JSON 會被公開守門另記 G3,干擾特徵字串的測試)。"""
    return json.dumps({"t": text}, ensure_ascii=False).encode()


def make_tar(path, files, *, extra=()):
    """部署 artifact 的形狀:`./` 開頭的路徑、目錄成員、一般檔案。`extra` 放特殊成員(符號連結、越界路徑)。"""
    with tarfile.open(path, "w") as tar:
        for name in ("./", *sorted({f"./{p.rsplit('/', 1)[0]}/" for p in files if "/" in p})):
            info = tarfile.TarInfo(name)
            info.type = tarfile.DIRTYPE
            tar.addfile(info)
        for rel, data in files.items():
            info = tarfile.TarInfo(f"./{rel}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for info in extra:
            tar.addfile(info)
    return path


class ArtifactFilesTest(unittest.TestCase):
    """部署 artifact `github-pages` 就是站台提供的檔案清單(Pages 每次部署整站替換;M4 第 14 張決議 Q1)。"""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)

    def test_regular_files_without_the_leading_dot_slash(self):
        tar = make_tar(self.dir / "a.tar", {"index.html": b"<html>", "data/latest.json": b"{}"})
        self.assertEqual(artifact_files(tar), {"data/latest.json": b"{}", "index.html": b"<html>"})

    def test_links_escaping_paths_and_special_members_refuse(self):
        link = tarfile.TarInfo("./data/link.json")
        link.type, link.linkname = tarfile.SYMTYPE, "latest.json"
        hard = tarfile.TarInfo("./hard.json")
        hard.type, hard.linkname = tarfile.LNKTYPE, "./index.html"
        fifo = tarfile.TarInfo("./pipe")
        fifo.type = tarfile.FIFOTYPE
        escaping = [tarfile.TarInfo(name) for name in ("../secret.json", "/etc/passwd", "./a/../../b")]
        for member in (link, hard, fifo, *escaping):
            with self.subTest(member=member.name):
                tar = make_tar(self.dir / "bad.tar", {"index.html": b"x"}, extra=[member])
                with self.assertRaises(ValueError):
                    artifact_files(tar)

    def test_a_member_that_normalises_to_the_root_or_to_an_earlier_name_refuses(self):   # code-review:原本會默默收下或覆蓋
        root_like = tarfile.TarInfo("./a/..")
        twin = tarfile.TarInfo("index.html")            # 與 ./index.html 正規化後同名
        for member in (root_like, twin):
            with self.subTest(member=member.name):
                tar = make_tar(self.dir / "bad.tar", {"index.html": b"x"}, extra=[member])
                with self.assertRaises(ValueError):
                    artifact_files(tar)

    def test_an_unreadable_artifact_refuses(self):
        (self.dir / "broken.tar").write_bytes(b"not a tar")
        with self.assertRaises(ValueError):
            artifact_files(self.dir / "broken.tar")

    def test_the_real_artifact_layout_is_read(self):   # 前提:實際下載的 artifact 只有 ./ 開頭的目錄與一般檔案
        files = {"index.html": b"i", "app.js": b"a", "data/archive/index.json": b"{}", "assets/x-hero.webp": b"w"}
        self.assertEqual(set(artifact_files(make_tar(self.dir / "a.tar", files))), set(files))


class SourceIdentifiersTest(unittest.TestCase):
    """原始碼識別字自動收集(決議 Q4):`collector/*.py` 裡含底線、10 字以上的函式與類別名稱。"""

    def test_long_names_with_an_underscore_are_collected(self):
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / "a.py").write_text(
                "def classify_priority(x):\n    def inner_helper_fn():\n        pass\n"
                "class Admiralty_Basis:\n    pass\n"
                "async def fetch_all_items():\n    pass\n"
                "def short_fn():\n    pass\n"                    # 8 字:太短
                "def longnamewithoutunderscore():\n    pass\n"     # 沒有底線:可能是一般英文字
                "def __init__(self):\n    pass\n", encoding="utf-8")
            (Path(temp) / "notes.txt").write_text("def not_python_source(): pass")
            self.assertEqual(source_identifiers(Path(temp)),
                             ["Admiralty_Basis", "classify_priority", "fetch_all_items", "inner_helper_fn"])

    def test_the_real_collector_includes_the_current_judgment_functions(self):
        names = source_identifiers(ROOT / "collector")
        for name in ("judge_priority", "priority_facts", "judge_item"):
            self.assertIn(name, names)

    def test_the_spec_example_from_the_old_system_is_always_searched(self):   # SPEC §13.11 第 5 點舉的 classify_priority
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(source_identifiers(Path(temp)), [])
            self.assertIn("classify_priority", LEGACY_IDENTIFIERS)


class LedgerFieldsTest(unittest.TestCase):
    """來源帳的欄位名是特徵字串(決議 Q3:不搜裸數字;SPEC §13.11 第 5 點「找不到帳的欄位名」)。"""

    def test_the_seven_field_names(self):
        self.assertEqual(sorted(LEDGER_FIELDS), sorted([
            "runs_observed", "confirmed_claims", "confirmed_claim_ids", "contradicted_claims",
            "confirmed_claims_adjustment", "manual_reliability", "manual_basis"]))

    def test_every_field_name_is_one_the_ledger_module_actually_uses(self):   # 改名時這裡會紅,提醒更新清單
        tree = ast.parse((ROOT / "collector/source_ledger.py").read_text(encoding="utf-8"))
        literals = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        self.assertEqual([f for f in LEDGER_FIELDS if f not in literals], [])


class CrawlTest(unittest.TestCase):
    """公開爬取的交叉核對(決議 Q1):從頁面與資料推出該有的路徑,都要在部署 artifact 裡。"""

    SITE = {
        "index.html": b'<link rel="stylesheet" href="style.css"><script src="app.js"></script>'
                      b'<a href="https://example.com/x">x</a><a href="#top">t</a><img src="data:image/png;base64,AA">',
        "app.js": b"getJson('data/latest.json'); getJson('data/run-status.json'); getJson('data/archive/index.json');"
                  b" var dir = 'data/archive/'; img('assets/' + id + '.webp');",
        "data/archive/index.json": json.dumps({"months": [{"month": "2026-11", "count": 1}, {"month": "2026-12", "count": 2}]}).encode(),
    }

    def test_paths_referenced_by_the_page_the_script_and_the_archive_index(self):
        self.assertEqual(crawl(self.SITE), ["app.js", "data/archive/2026-11.json", "data/archive/2026-12.json",
                                            "data/archive/index.json", "data/latest.json", "data/run-status.json", "style.css"])

    def test_an_unreadable_archive_index_contributes_nothing(self):   # 讀不了的索引由公開守門與版本比對處理
        for broken in (b"{broken", b'{"months": 5}', b"[1, 2]", b'{"months": [{"month": 7}]}'):
            with self.subTest(index=broken):
                self.assertFalse([p for p in crawl({**self.SITE, "data/archive/index.json": broken}) if p.startswith("data/archive/20")])

    def test_a_site_absolute_path_is_not_taken_as_a_project_file(self):   # 站台在 /DailySOCVitamin-next/ 之下,「/x」指向別處
        self.assertEqual(crawl({"index.html": b'<link rel="icon" href="/favicon.ico"><a href="//cdn.example/x.js">x</a>'}), [])


class ProbeTest(unittest.TestCase):
    """已知的私有路徑都不得由站台提供(決議 Q1):404 才算通過。"""

    def test_the_probe_list_covers_state_confirmations_source_and_repository_files(self):
        for path in ("state/source-ledger-manual.json", "state/kev-ransom-flags.json", "confirmations/confirmed_incidents.json",
                     "collector/pipeline.py", ".git/config", "SPEC.md", "docs/index.html"):
            self.assertIn(path, PRIVATE_PROBES)

    def test_all_not_found_passes(self):
        self.assertEqual(probe(lambda rel: 404), [])

    def test_a_private_path_that_is_served_is_reported(self):
        self.assertEqual(probe(lambda rel: 200 if rel == ".git/config" else 404), [(".git/config", "私有路徑可公開取得")])

    def test_any_other_answer_leaves_the_audit_incomplete(self):
        for status in (403, 500, 301):
            with self.subTest(status=status):
                with self.assertRaises(ValueError):
                    probe(lambda rel: status)

        def offline(rel):
            raise OSError("network down")
        with self.assertRaises(OSError):
            probe(offline)


class AuditPagesTest(unittest.TestCase):
    """逐檔從站台下載,與部署 artifact 的位元組比對,並掃私有特徵(M4 第 14 張)。"""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "state").mkdir()
        self.write_ledger({"example": {"manual_basis": BASIS}})
        (self.root / "state/source-ledger-auto.json").write_text('{"schemaVersion": 1, "sources": {}}')
        self.files = {LATEST: b"{}", "index.html": b"<!doctype html><title>t</title>"}

    def write_ledger(self, sources):
        manual = {"schemaVersion": 1, "sources": sources}
        (self.root / "state/source-ledger-manual.json").write_text(json.dumps(manual))

    def served(self, rel):
        return self.files[rel]

    def audit_with(self, content):
        """站台的 latest.json 換成 `content`,其餘照 artifact。"""
        return audit(self.root, self.files, lambda rel: content if rel == LATEST else self.files[rel])

    def test_the_site_matches_the_deployed_artifact(self):
        self.assertEqual(audit(self.root, self.files, self.served), [])

    def test_a_file_that_differs_from_the_artifact_is_reported(self):
        self.assertEqual(self.audit_with(b'{"changed": true}'), [MISMATCH])

    def test_a_file_in_the_artifact_that_the_site_does_not_serve_cannot_pass(self):
        def missing(rel):
            raise OSError("404")
        with self.assertRaises(OSError):
            audit(self.root, self.files, missing)

    def test_an_artifact_without_latest_json_refuses(self):
        with self.assertRaises(ValueError):
            audit(self.root, {"index.html": b"x"}, self.served)

    def test_a_source_identifier_in_live_content_is_reported(self):
        (self.root / "collector").mkdir()
        (self.root / "collector/m.py").write_text("def judge_everything():\n    pass\n", encoding="utf-8")
        self.assertEqual(self.audit_with(as_json("x judge_everything x")), [MISMATCH, (LATEST, "原始碼識別字")])

    def test_the_old_system_identifier_in_live_content_is_reported(self):
        self.assertEqual(self.audit_with(as_json("x classify_priority x")), [MISMATCH, (LATEST, "原始碼識別字")])

    def test_a_ledger_field_name_in_live_content_is_reported(self):
        for field in ("runs_observed", "manual_reliability"):
            with self.subTest(field=field):
                self.assertEqual(self.audit_with(as_json(f"x {field} x")), [MISMATCH, (LATEST, "來源帳欄位名")])

    def test_a_confirmation_note_in_live_content_fails_the_gate_without_being_printed(self):   # 確認清單目前 0 筆:證明有內容時抓得到
        note = "分析師私下記錄的聯絡窗口"
        (self.root / "confirmations").mkdir()
        (self.root / "confirmations/confirmed_incidents.json").write_text(json.dumps({"schemaVersion": 1, "confirmations": [
            {"match": {"id": "abc"}, "status": "confirmed", "evidence_type": "REGULATOR", "note": note}]}, ensure_ascii=False),
            encoding="utf-8")
        problems = self.audit_with(as_json(f"x {note} x"))
        self.assertEqual(problems, [MISMATCH, (LATEST, "G4")])
        self.assertNotIn(note, str(problems))

    def test_a_referenced_file_missing_from_the_artifact_is_reported(self):
        self.files["index.html"] = b'<!doctype html><title>t</title><script src="extra.js"></script>'
        self.assertEqual(audit(self.root, self.files, self.served), [("extra.js", "引用的檔案不在部署 artifact")])

    def test_manual_basis_is_found_but_not_printed(self):
        problems = self.audit_with(as_json(f"x {BASIS} x"))
        self.assertEqual(problems, [MISMATCH, (LATEST, "來源帳人工依據")])
        self.assertNotIn(BASIS, str(problems))

    def test_blank_or_short_manual_basis_is_not_compared(self):
        # 空白依據若參與子字串比對,每個檔案都會命中;短於 public_gate.MIN_SECRET_LEN 的依據誤報太多
        self.write_ledger({"a": {"manual_basis": "   "}, "b": {"manual_basis": "官方公告"}})
        self.assertEqual(self.audit_with(as_json("x 官方公告 x")), [MISMATCH])

    def test_secret_pattern_in_live_content(self):
        token = "gh" + "p_" + "A" * 36   # 拆開寫,本檔才不會被 secret_scan 掃到
        problems = self.audit_with(as_json(f"x {token} x"))
        self.assertEqual(problems, [MISMATCH, (LATEST, "github-token")])
        self.assertNotIn(token, str(problems))

    def test_the_public_gate_runs_on_what_the_site_serves(self):   # 決議 Q2:不是只對本機或 artifact 跑
        self.assertEqual(self.audit_with(b'{"classification":"AMBER"}'), [MISMATCH, (LATEST, "G3")])

    def test_a_restricted_artifact_served_as_is_still_fails_the_gate(self):
        self.files[LATEST] = b'{"classification":"AMBER"}'          # artifact 本身有問題、站台照實提供:仍要擋
        self.assertEqual(audit(self.root, self.files, self.served), [(LATEST, "G3")])

    def test_malformed_ledger_refuses(self):
        (self.root / "state/source-ledger-manual.json").write_text('{"sources": []}')
        with self.assertRaises(LedgerError):
            audit(self.root, self.files, self.served)


class MainTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "state").mkdir()
        (self.root / "state/source-ledger-manual.json").write_text(json.dumps(
            {"sources": {"a": {"manual_basis": BASIS}, "b": {"manual_basis": "短"}}}), encoding="utf-8")
        (self.root / "state/source-ledger-auto.json").write_text('{"sources": {}}')
        (self.root / "collector").mkdir()
        (self.root / "collector/m.py").write_text("def judge_everything():\n    pass\n", encoding="utf-8")
        self.files = {LATEST: b"{}", "index.html": b"<!doctype html><title>t</title>"}
        self.tar = make_tar(self.root / "artifact.tar", self.files)

    def run_main(self, download=None, status_of=lambda rel: 404, argv=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--artifact", str(self.tar)] if argv is None else argv, root=self.root,
                        download=download or (lambda rel: self.files[rel]), status_of=status_of)
        return code, out.getvalue(), err.getvalue()

    def test_pass_exits_zero_and_lists_each_file_with_its_digest(self):
        code, out, err = self.run_main()
        self.assertEqual((code, err), (0, ""))
        self.assertIn(f"{hashlib.sha256(b'{}').hexdigest()} {LATEST}", out.splitlines())
        self.assertEqual(out.splitlines()[-1], "檔案 2；異常 0")

    def test_the_summary_names_each_kind_of_private_marker_with_its_origin_and_count(self):   # 決議 Q5
        _, out, _ = self.run_main()
        rows = [line for line in out.splitlines() if line.startswith("特徵 ")]
        self.assertEqual(rows, [
            "特徵 原始碼識別字 collector/*.py 1",
            "特徵 原始碼識別字(舊系統,SPEC §13.11) 舊庫 collector/collect.py 1",
            "特徵 來源帳欄位名 collector/source_ledger.py 7",
            "特徵 來源帳人工依據(8 字以上) state/source-ledger-manual.json 1",
            "特徵 確認清單(公開守門 G4) confirmations/confirmed_incidents.json 0",
            "特徵 私有目錄子物件(公開守門 G4) state/、confirmations/ 2",
            "特徵 機密樣式 tools/secret_scan.py 9",
            "特徵 私有路徑探測(須 404) 站台 14",
        ])

    def test_the_number_of_crawled_paths_is_printed(self):   # 規格審查:報告寫的爬取路徑數要能從輸出核對
        self.files["index.html"] = b'<link href="style.css">'
        self.files["style.css"] = b"body{}"
        self.tar = make_tar(self.root / "artifact.tar", self.files)
        _, out, _ = self.run_main()
        self.assertIn("爬取 1(都在 artifact 裡才算通過)", out.splitlines())

    def test_private_values_never_appear_in_the_output(self):
        code, out, err = self.run_main(download=lambda rel: as_json(f"x {BASIS} x") if rel == LATEST else self.files[rel])
        self.assertEqual(code, 1)
        self.assertNotIn(BASIS, out + err)

    def test_a_problem_exits_one(self):
        code, _, err = self.run_main(download=lambda rel: b'{"changed": 1}' if rel == LATEST else self.files[rel])
        self.assertEqual((code, err.splitlines()), (1, [f"{LATEST} 與部署 artifact 不符"]))

    def test_a_served_private_path_exits_one(self):
        code, _, err = self.run_main(status_of=lambda rel: 200 if rel == "SPEC.md" else 404)
        self.assertEqual((code, err.splitlines()), (1, ["SPEC.md 私有路徑可公開取得"]))

    def test_unfinished_audits_exit_two(self):
        cases = {
            "壞的 artifact": dict(argv=["--artifact", str(self.root / "missing.tar")]),
            "站台沒提供 artifact 的檔案": dict(download=lambda rel: (_ for _ in ()).throw(OSError("404"))),
            "探測回 500": dict(status_of=lambda rel: 500),
        }
        for name, kw in cases.items():
            with self.subTest(name):
                code, _, err = self.run_main(**kw)
                self.assertEqual(code, 2)
                self.assertTrue(err.startswith("公開面查核未完成"))

    def test_other_ways_an_audit_cannot_finish_also_exit_two(self):   # code-review:原本會印堆疊、以 1 結束,與「有發現」混淆
        import http.client
        cases = {
            "回應不完整": dict(download=lambda rel: (_ for _ in ()).throw(http.client.IncompleteRead(b"x"))),
            "原始碼有語法錯誤": dict(),
        }
        for name, kw in cases.items():
            with self.subTest(name):
                if name == "原始碼有語法錯誤":
                    (self.root / "collector/broken.py").write_text("def (:\n", encoding="utf-8")
                code, _, err = self.run_main(**kw)
                self.assertEqual(code, 2)
                self.assertTrue(err.startswith("公開面查核未完成"))

    def test_a_malformed_ledger_exits_two(self):
        (self.root / "state/source-ledger-manual.json").write_text("[]")
        code, _, err = self.run_main()
        self.assertEqual(code, 2)
        self.assertTrue(err.startswith("公開面查核未完成"))


if __name__ == "__main__":
    unittest.main()
