"""`tools/health_history.py`:逐輪列出來源的健康列(M4 第 19 張;擁有者 2026-12-03 裁示見 .scratch/m4-19/decisions.md)。

每條測試在暫存目錄建一個 git 儲存庫,依序提交幾版 `docs/data/latest.json`(提交時間固定),再直接呼叫 `main`;
不連網、不碰本庫的歷史。
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import health_history  # noqa: E402


def row(key, status="ok", items=0, http=200, ms=100, raw=None, degraded="", error="", **extra):
    return {"key": key, "tier": 6, "name_zh": f"{key}中文", "name_en": f"{key} en", "status": status, "items": items,
            "raw": raw, "truncated": None, "ms": ms, "http": http, "error": error, "degraded": degraded,
            "staleDays": None, "lastData": None, **extra}


def latest(generated, *rows):
    return {"generatedAt": generated, "health": list(rows)}


class HistoryRepo:
    """暫存的 git 儲存庫:`commit(內容, 時間)` 提交一版 `docs/data/latest.json`(內容是 dict 或原始字串)。"""

    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.git("init", "-q")
        self.hashes = []

    def git(self, *args, when="2026-12-01T00:00:00+00:00"):
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
        return subprocess.run(["git", *args], cwd=self.root, env=env, check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit(self, content, when, extra=None):
        path = self.root / "docs/data/latest.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content if isinstance(content, str) else json.dumps(content, ensure_ascii=False), encoding="utf-8")
        for rel, value in (extra or {}).items():
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", f"收集 {when}", when=when)
        self.hashes.append(self.git("rev-parse", "--short=7", "HEAD"))
        return self.hashes[-1]

    def run(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        code = health_history.main(list(argv), cwd=self.root, stdout=out, stderr=err)
        return code, out.getvalue(), err.getvalue()

    def close(self):
        self.tmp.cleanup()


def standard_history(repo):
    """六版:沒有健康表 → ok 3 筆 → 回 HTML 失敗 → ok 但 0 筆 → JSON 損毀 → 沒有這個來源的列。"""
    repo.commit({"generatedAt": "2026-11-30T09:00:00+08:00"}, "2026-11-30T01:00:00+00:00")
    repo.commit(latest("2026-11-30T19:30:00+08:00", row("twcert_news", items=3, raw=5),
                       row("community", status="derived", items=9, http=None)), "2026-11-30T11:30:00+00:00")
    repo.commit(latest("2026-12-01T09:00:00+08:00", row("twcert_news", status="error", ms=612,
                                                         error="AllUrlsFailed: 回 HTML")), "2026-12-01T01:00:00+00:00")
    repo.commit(latest("2026-12-01T19:30:00+08:00", row("twcert_news", degraded="改用瀏覽器標頭備援:https://x")),
                "2026-12-01T11:30:00+00:00")
    repo.commit('{"generatedAt": "2026-12-02T09:00:00+08:00", "health": [', "2026-12-02T01:00:00+00:00")
    repo.commit(latest("2026-12-02T19:30:00+08:00", row("nvd")), "2026-12-02T11:30:00+00:00")


class DefaultOutputTest(unittest.TestCase):
    def setUp(self):
        self.repo = HistoryRepo()
        self.addCleanup(self.repo.close)

    def test_one_line_per_round_oldest_first_with_the_seven_default_columns(self):
        self.repo.commit(latest("2026-11-30T19:30:00+08:00", row("twcert_news", items=3, raw=5)), "2026-11-30T11:30:00+00:00")
        self.repo.commit(latest("2026-12-01T09:00:00+08:00", row("twcert_news", status="error", ms=612, items=0,
                                                                  error="AllUrlsFailed: 回 HTML")), "2026-12-01T01:00:00+00:00")
        code, out, err = self.repo.run("twcert_news")
        self.assertEqual(code, 0, err)
        first, second = self.repo.hashes
        self.assertEqual(out.splitlines()[:3], [
            "提交\t時間(臺北)\t來源\tstatus\thttp\tms\titems\traw\tdegraded\terror",
            f"{first}\t2026-11-30 19:30\ttwcert_news\tok\t200\t100\t3\t5\t\t",
            f"{second}\t2026-12-01 09:00\ttwcert_news\terror\t200\t612\t0\t-\t\tAllUrlsFailed: 回 HTML",
        ])


class ColumnsTest(unittest.TestCase):
    def setUp(self):
        self.repo = HistoryRepo()
        self.addCleanup(self.repo.close)
        self.repo.commit(latest("2026-11-30T19:30:00+08:00", row("twcert_news", items=3, staleDays=2, newField="x")),
                         "2026-11-30T11:30:00+00:00")

    def test_all_fields_follow_the_health_rows_to_dict(self):
        real = health_history.sc.Health.to_dict
        with mock.patch.object(health_history.sc.Health, "to_dict", lambda self: {**real(self), "newField": None}):
            code, out, err = self.repo.run("--all-fields", "twcert_news")
            default_code, default_out, _ = self.repo.run("twcert_news")
        self.assertEqual((code, default_code), (0, 0), err)
        columns = list(health_history.sc.Health(key="", tier="", name_zh="", name_en="", status="").to_dict())
        header, line = out.splitlines()[:2]
        self.assertEqual(header.split("\t"), ["提交", "時間(臺北)", "來源", *columns, "newField"])
        self.assertEqual(line.split("\t")[-1], "x")
        self.assertEqual(line.split("\t")[3 + columns.index("staleDays")], "2")
        self.assertEqual(default_out.splitlines()[0],
                         "提交\t時間(臺北)\t來源\tstatus\thttp\tms\titems\traw\tdegraded\terror")


class SpecialRoundsTest(unittest.TestCase):
    def setUp(self):
        self.repo = HistoryRepo()
        self.addCleanup(self.repo.close)
        standard_history(self.repo)

    def test_rounds_without_a_table_unreadable_or_without_the_row_are_marked_and_the_rest_still_listed(self):
        code, out, err = self.repo.run("twcert_news")
        self.assertEqual(code, 0, err)
        h = self.repo.hashes
        self.assertEqual(out.splitlines()[1:7], [
            f"{h[0]}\t2026-11-30 09:00\ttwcert_news\t(沒有健康表)",
            f"{h[1]}\t2026-11-30 19:30\ttwcert_news\tok\t200\t100\t3\t5\t\t",
            f"{h[2]}\t2026-12-01 09:00\ttwcert_news\terror\t200\t612\t0\t-\t\tAllUrlsFailed: 回 HTML",
            f"{h[3]}\t2026-12-01 19:30\ttwcert_news\tok\t200\t100\t0\t-\t改用瀏覽器標頭備援:https://x\t",
            f"{h[4]}\t-\ttwcert_news\t(讀不懂這一版的 latest.json)",
            f"{h[5]}\t2026-12-02 19:30\ttwcert_news\t(無此列)",
        ])


if __name__ == "__main__":
    unittest.main()
