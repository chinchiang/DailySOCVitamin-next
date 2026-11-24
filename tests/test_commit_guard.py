"""提交前的封存下限保護 collector/commit_guard.py(M3 第 04 張;M2 報告 L2-11;SPEC §7.4 提交 job)。

提交 job 先刪掉整個 `docs/data/archive/` 再下載本輪產物(到期月份的刪除才會跟著提交)。產物少了封存目錄或少了月份時,
缺的月份會被當成「刪除」提交並自動合併。這道保護在提交前比對:main 上尚未到期的月份,本輪產物都要有。
到期的判準與收集端相同(`archive.expired_months`:整個月都早於 `now − 120 天`),`now` 取本輪 `latest.json` 的 `generatedAt`。
不連網;git 只在暫存目錄裡的真實儲存庫上執行。
"""
import io
import json
import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from collector import archive, commit_guard as guard
from collector import rules_table as rt

NOW = "2026-12-05T08:41:35+08:00"      # 往前 120 天是 8-07:7 月(結束於 8-01)已到期,8 月(結束於 9-01)還沒
BASE = ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]


def when(text=NOW):
    return datetime.fromisoformat(text)


def index(months):
    return json.dumps({"months": [{"month": m, "count": 3} for m in months], "updatedAt": NOW})


class MissingMonthsTest(unittest.TestCase):
    def test_the_retention_is_the_one_the_collector_uses(self):
        self.assertEqual(rt.PARAMS["eventRetentionDays"], 120)

    def test_everything_still_there_is_fine(self):
        self.assertEqual(guard.missing_months(BASE, BASE, when()), [])

    def test_a_month_gone_from_the_artifact_is_reported(self):
        self.assertEqual(guard.missing_months(BASE, ["2026-08", "2026-09", "2026-11"], when()), ["2026-10"])

    def test_an_artifact_without_any_archive_reports_every_unexpired_month(self):
        self.assertEqual(guard.missing_months(BASE, [], when()), ["2026-08", "2026-09", "2026-10", "2026-11"])

    def test_a_month_past_retention_may_go(self):
        """2026-07 整個月都早於 12-05 往前 120 天(8-07):到期,收集端會刪,不算缺。"""
        self.assertEqual(guard.missing_months(BASE, BASE[1:], when()), [])

    def test_the_expiry_boundary_is_the_collectors(self):
        """7 月結束於 8-01 00:00(臺北);往前 120 天的界線剛好落在那一刻時到期,早一秒就還沒。"""
        edge = "2026-11-29T00:00:00+08:00"
        self.assertEqual(archive.expired_months(["2026-07"], when(edge)), ["2026-07"])               # 前提
        self.assertEqual(guard.missing_months(["2026-07"], [], when(edge)), [])
        self.assertEqual(guard.missing_months(["2026-07"], [], when("2026-11-28T23:59:59+08:00")), ["2026-07"])

    def test_new_months_in_the_artifact_are_fine(self):
        self.assertEqual(guard.missing_months(BASE, BASE + ["2026-12"], when()), [])

    def test_no_archive_on_main_yet_expects_nothing(self):
        self.assertEqual(guard.missing_months([], [], when()), [])


class IndexMonthsTest(unittest.TestCase):
    def test_months_are_read_from_the_index(self):
        self.assertEqual(guard.index_months(index(BASE)), BASE)

    def test_a_damaged_index_is_an_error_not_an_empty_archive(self):
        """基準讀得到但解析不了時,不得當成「main 上沒有封存」而放行。"""
        for text in ("", "{", "[]", '{"months": "x"}', '{"months": [{"count": 1}]}', '{"months": [{"month": 7}]}',
                     '{"months": [{"month": "../../etc"}]}', '{"items": []}'):
            with self.subTest(text=text):
                with self.assertRaises(guard.GuardError):
                    guard.index_months(text)


class Tree:
    """暫存的工作目錄:`docs/data/latest.json` 與封存月份檔。"""

    def __init__(self, months, generated_at=NOW, latest=True):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        folder = self.root / "docs" / "data" / "archive"
        if months is not None:
            folder.mkdir(parents=True)
            for m in months:
                (folder / f"{m}.json").write_text('{"items": {}}', encoding="utf-8")
            (folder / "index.json").write_text(index(months), encoding="utf-8")
        else:
            (self.root / "docs" / "data").mkdir(parents=True)
        if latest:
            (self.root / "docs" / "data" / "latest.json").write_text(json.dumps({"generatedAt": generated_at}), encoding="utf-8")


class MainTest(unittest.TestCase):
    def run_main(self, tree, base):
        self.addCleanup(tree.tmp.cleanup)
        out = io.StringIO()
        code = guard.main(root=tree.root, stdout=out, base=lambda root: base)
        return code, out.getvalue()

    def test_a_complete_artifact_passes(self):
        code, out = self.run_main(Tree(BASE[1:]), index(BASE))
        self.assertEqual(code, 0, out)
        self.assertIn("通過", out)

    def test_a_missing_month_fails_and_names_it(self):
        code, out = self.run_main(Tree(["2026-08", "2026-09", "2026-11"]), index(BASE))
        self.assertEqual(code, 1)
        self.assertIn("::error title=封存下限保護::", out)
        self.assertIn("2026-10", out)
        self.assertNotIn("2026-07", out)

    def test_an_artifact_without_the_archive_directory_fails(self):
        code, out = self.run_main(Tree(None), index(BASE))
        self.assertEqual(code, 1)
        self.assertIn("2026-08、2026-09、2026-10、2026-11", out)

    def test_the_index_file_alone_does_not_count_as_a_month(self):
        tree = Tree([])
        (tree.root / "docs/data/archive/index.json").write_text(index(BASE), encoding="utf-8")
        self.assertEqual(self.run_main(tree, index(BASE))[0], 1)

    def test_only_real_month_files_count(self):
        tree = Tree(["2026-08", "2026-09", "2026-11"])
        for name in ("2026-10.json.bak", "2026-10.txt", "2026-10", "x2026-10.json"):
            (tree.root / "docs/data/archive" / name).write_text("{}", encoding="utf-8")
        code, out = self.run_main(tree, index(BASE))
        self.assertEqual(code, 1)
        self.assertIn("2026-10", out)

    def test_no_archive_on_main_yet_passes(self):
        code, out = self.run_main(Tree(None), None)
        self.assertEqual(code, 0, out)
        self.assertIn("main 上還沒有封存", out)

    def test_a_damaged_base_index_fails(self):
        code, out = self.run_main(Tree(BASE), "{")
        self.assertEqual(code, 1)
        self.assertIn("::error title=封存下限保護::", out)

    def test_without_a_readable_generated_at_it_fails_rather_than_guess_the_time(self):
        for tree in (Tree(BASE, latest=False), Tree(BASE, generated_at="昨天"), Tree(BASE, generated_at="2026-11-24T08:41:35")):
            with self.subTest(tree=tree.root.name):
                code, out = self.run_main(tree, index(BASE))
                self.assertEqual(code, 1)
                self.assertIn("generatedAt", out)

    def test_the_time_used_is_the_rounds_own(self):
        """到期以本輪的 `generatedAt` 判定,不是提交當下的時鐘:同一份產物,時間往後就到期更多。"""
        early, late = "2026-12-05T08:41:35+08:00", "2027-03-05T08:00:00+08:00"     # 後者連 8、9 月都到期了
        self.assertEqual(self.run_main(Tree(["2026-10", "2026-11"], generated_at=early), index(BASE))[0], 1)
        self.assertEqual(self.run_main(Tree(["2026-10", "2026-11"], generated_at=late), index(BASE))[0], 0)


class ReadBaseTest(unittest.TestCase):
    """基準取自 `git show HEAD:…`:提交 job 的工作目錄已被產物蓋過,磁碟上的不是 main 的。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.git("init", "-q", "-b", "main")
        (self.root / "README.md").write_text("x\n", encoding="utf-8")
        self.commit("base")

    def git(self, *args):
        ident = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        return subprocess.run(["git", *ident, *args], cwd=self.root, check=True, capture_output=True, text=True).stdout

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def test_no_index_in_head_means_no_archive_yet(self):
        self.assertIsNone(guard.read_base(self.root))

    def test_the_committed_index_is_returned_even_after_the_working_tree_changed(self):
        path = self.root / "docs" / "data" / "archive" / "index.json"
        path.parent.mkdir(parents=True)
        path.write_text(index(BASE), encoding="utf-8")
        self.commit("archive")
        path.unlink()                                                         # 提交 job 的 rm -rf
        self.assertEqual(guard.index_months(guard.read_base(self.root)), BASE)

    def test_it_is_head_that_is_read_not_what_has_been_staged(self):
        path = self.root / "docs" / "data" / "archive" / "index.json"
        path.parent.mkdir(parents=True)
        path.write_text(index(BASE), encoding="utf-8")
        self.commit("archive")
        path.write_text(index(BASE[-1:]), encoding="utf-8")                   # 本輪產物的索引,而且已經 git add
        self.git("add", "-A")
        self.assertEqual(guard.index_months(guard.read_base(self.root)), BASE)

    def test_outside_a_repository_it_is_an_error_not_a_missing_archive(self):
        with tempfile.TemporaryDirectory() as plain:
            with self.assertRaises(guard.GuardError):
                guard.read_base(Path(plain))


if __name__ == "__main__":
    unittest.main()
