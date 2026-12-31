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


class SummaryTest(unittest.TestCase):
    def setUp(self):
        self.repo = HistoryRepo()
        self.addCleanup(self.repo.close)
        standard_history(self.repo)

    def summary(self, out):
        lines = out.splitlines()
        return lines[lines.index("彙總") + 1:]

    def test_abnormal_rounds_and_ok_with_nothing_are_counted_over_rounds_that_have_the_row(self):
        code, out, err = self.repo.run("twcert_news")
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines()[-3], "", "明細與彙總之間空一行")
        self.assertEqual(self.summary(out), ["twcert_news\t不正常 1/3 輪\tok 但 0 筆 1 輪"])

    def test_an_ok_but_overdue_round_is_abnormal_even_with_items(self):
        rows = [row("x", items=1, staleDays=6), row("x", staleDays=6), row("x", items=1)]
        self.assertEqual(health_history.summary("x", rows),
                         {"source": "x", "abnormal": 2, "rounds": 3, "okButEmpty": 1})

    def test_derived_rows_count_as_normal(self):
        code, out, err = self.repo.run("community")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.summary(out), ["community\t不正常 0/1 輪\tok 但 0 筆 0 輪"])

    def test_statuses_other_than_ok_and_derived_are_abnormal(self):
        repo = HistoryRepo()
        self.addCleanup(repo.close)
        for n, status in enumerate(("unconfigured", "error", "ok", "derived", "skipped")):
            repo.commit(latest(f"2026-12-0{n + 1}T09:00:00+08:00", row("x", status=status, items=1)),
                        f"2026-12-0{n + 1}T01:00:00+00:00")
        code, out, err = repo.run("x")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.summary(out), ["x\t不正常 3/5 輪\tok 但 0 筆 0 輪"])


class SeveralSourcesTest(unittest.TestCase):
    def test_each_round_lists_every_requested_source_in_order_and_each_gets_a_summary(self):
        repo = HistoryRepo()
        self.addCleanup(repo.close)
        standard_history(repo)
        code, out, err = repo.run("community", "twcert_news")
        self.assertEqual(code, 0, err)
        h = repo.hashes
        body = out.splitlines()
        self.assertEqual([tuple(line.split("\t")[:3]) for line in body[1:5]],
                         [(h[0], "2026-11-30 09:00", "community"), (h[0], "2026-11-30 09:00", "twcert_news"),
                          (h[1], "2026-11-30 19:30", "community"), (h[1], "2026-11-30 19:30", "twcert_news")])
        self.assertEqual(len(body[1:body.index("")]), 2 * len(h))
        self.assertEqual(body[body.index("彙總") + 1:], ["community\t不正常 0/1 輪\tok 但 0 筆 0 輪",
                                                       "twcert_news\t不正常 1/3 輪\tok 但 0 筆 1 輪"])


class RangeTest(unittest.TestCase):
    def test_since_and_until_are_handed_to_git_log(self):
        repo = HistoryRepo()
        self.addCleanup(repo.close)
        standard_history(repo)
        code, out, err = repo.run("--since", "2026-12-01T00:00:00+00:00", "--until", "2026-12-01T23:59:00+00:00",
                                  "twcert_news")
        self.assertEqual(code, 0, err)
        body = out.splitlines()
        self.assertEqual([line.split("\t")[0] for line in body[1:body.index("")]], repo.hashes[2:4])
        self.assertEqual(body[-1], "twcert_news\t不正常 1/2 輪\tok 但 0 筆 1 輪")


class JsonOutputTest(unittest.TestCase):
    def test_json_carries_the_same_rounds_and_summary(self):
        repo = HistoryRepo()
        self.addCleanup(repo.close)
        standard_history(repo)
        code, out, err = repo.run("--json", "twcert_news")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        h = repo.hashes
        self.assertEqual(data["columns"], ["status", "http", "ms", "items", "raw", "degraded", "error"])
        self.assertEqual(data["rounds"][0], {"commit": h[0], "time": "2026-11-30 09:00", "source": "twcert_news",
                                             "fields": None, "note": "沒有健康表"})
        self.assertEqual(data["rounds"][2], {"commit": h[2], "time": "2026-12-01 09:00", "source": "twcert_news",
                                             "fields": {"status": "error", "http": 200, "ms": 612, "items": 0, "raw": None,
                                                        "degraded": "", "error": "AllUrlsFailed: 回 HTML"},
                                             "note": None})
        self.assertEqual(data["rounds"][4], {"commit": h[4], "time": None, "source": "twcert_news",
                                             "fields": None, "note": "讀不懂這一版的 latest.json"})
        self.assertEqual(data["rounds"][5]["note"], "無此列")
        self.assertEqual(len(data["rounds"]), 6)
        self.assertEqual(data["summary"], [{"source": "twcert_news", "abnormal": 1, "rounds": 3, "okButEmpty": 1}])


class TimezoneTest(unittest.TestCase):
    def test_a_utc_timestamp_is_shown_in_taipei_time(self):
        repo = HistoryRepo()
        self.addCleanup(repo.close)
        repo.commit(latest("2026-12-01T01:00:00Z", row("x", items=1)), "2026-12-01T01:00:00+00:00")
        code, out, err = repo.run("x")
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines()[1].split("\t")[1], "2026-12-01 09:00")


class ExitCodeTest(unittest.TestCase):
    def setUp(self):
        self.repo = HistoryRepo()
        self.addCleanup(self.repo.close)
        standard_history(self.repo)

    def test_a_finished_run_is_0_even_with_unreadable_rounds(self):
        code, out, err = self.repo.run("twcert_news")
        self.assertIn("(讀不懂這一版的 latest.json)", out)                    # 前提:範圍內確實有讀不懂的輪
        self.assertEqual((code, err), (0, ""))

    def test_usage_errors_are_2(self):
        for argv, named in (([], "來源鍵"), (["--since"], "--since"), (["--bogus", "x"], "--bogus")):
            with self.subTest(argv=argv):
                code, out, err = self.repo.run(*argv)
                self.assertEqual(code, 2, err)
                self.assertIn(named, err, "訊息寫到 main 的 stderr;只斷言我們自己的參數名(argparse 的用詞隨版本變)")

    def test_help_is_0_and_printed_to_the_given_stdout(self):
        code, out, err = self.repo.run("--help")
        self.assertEqual(code, 0, err)
        self.assertIn("--fingerprints", out)                                # 只斷言旗標名稱(argparse 的用詞隨版本變)

    def test_outside_a_git_repository_is_2(self):
        with tempfile.TemporaryDirectory() as plain:
            out, err = io.StringIO(), io.StringIO()
            code = health_history.main(["x"], cwd=plain, stdout=out, stderr=err)
        self.assertEqual(code, 2)
        self.assertIn(f"讀不了 git 歷史:{plain}", err.getvalue())

    def test_a_source_that_never_appears_is_3_and_named(self):
        code, out, err = self.repo.run("twcert_news", "twcert_nwes")
        self.assertEqual(code, 3, err)
        self.assertEqual(err, "範圍內一輪都沒有這些來源的列(來源鍵打錯了?):twcert_nwes\n")
        self.assertIn("twcert_news\t不正常 1/3 輪\tok 但 0 筆 1 輪", out.splitlines(), "其他來源照樣列出")

    def test_an_empty_range_is_3(self):
        code, out, err = self.repo.run("--since", "2030-01-01", "twcert_news")
        self.assertEqual(code, 3, err)
        self.assertEqual(err, "範圍內一輪都沒有這些來源的列(來源鍵打錯了?):twcert_news\n")


class ReadOnlyTest(unittest.TestCase):
    def test_the_working_tree_is_left_untouched(self):
        repo = HistoryRepo()
        self.addCleanup(repo.close)
        standard_history(repo)
        self.assertEqual(repo.git("status", "--porcelain"), "")                  # 前提:跑之前是乾淨的
        for argv in (["twcert_news"], ["--json", "--all-fields", "--fingerprints", "twcert_news", "nvd"]):
            code, out, err = repo.run(*argv)
            self.assertEqual(code, 0, err)                                      # 前提:確實跑完,不是一開始就失敗
        self.assertEqual(repo.git("status", "--porcelain"), "")
        self.assertEqual(len(repo.git("log", "--format=%h").split()), 6)


def mark(source, via, title, mitigated=None, ms=600, status=200):
    return {"source": source, "url": "https://x/feed", "via": via, "status": status, "ms": ms, "bytes": 512, "server": "",
            "contentType": "text/html", "cfRay": False, "cfMitigated": mitigated, "cookieNames": [], "title": title}


class FingerprintsTest(unittest.TestCase):
    def setUp(self):
        self.repo = HistoryRepo()
        self.addCleanup(self.repo.close)
        self.repo.commit(latest("2026-12-03T09:00:00+08:00", row("twcert_news", status="error")), "2026-12-03T01:00:00+00:00")
        diag = {"schemaVersion": 1, "generatedAt": "2026-12-03T19:30:00+08:00", "truncated": 0,
                "htmlResponses": [mark("twcert_news", "default", "Access denied", "challenge", 612),
                                  mark("news_databreaches", "default", "One moment, please..."),
                                  mark("twcert_news", "browser", "Access denied", None, 700)]}
        self.repo.commit(latest("2026-12-03T19:30:00+08:00", row("twcert_news", status="error"), row("nvd")),
                         "2026-12-03T11:30:00+00:00", extra={"state/source-diagnostics.json": diag})

    def test_each_sources_fingerprints_follow_its_line_and_rounds_without_the_file_say_so(self):
        code, out, err = self.repo.run("--fingerprints", "twcert_news", "nvd")
        self.assertEqual(code, 0, err)
        h = self.repo.hashes
        body = out.splitlines()
        self.assertEqual(body[1:body.index("")], [
            f"{h[0]}\t2026-12-03 09:00\ttwcert_news\terror\t200\t100\t0\t-\t\t",
            "\t(這輪沒有指紋檔)",
            f"{h[0]}\t2026-12-03 09:00\tnvd\t(無此列)",
            "\t(這輪沒有指紋檔)",
            f"{h[1]}\t2026-12-03 19:30\ttwcert_news\terror\t200\t100\t0\t-\t\t",
            "\t指紋\tdefault\t200\tAccess denied\tchallenge\t612",
            "\t指紋\tbrowser\t200\tAccess denied\t-\t700",
            f"{h[1]}\t2026-12-03 19:30\tnvd\tok\t200\t100\t0\t-\t\t",
        ])

    def test_without_the_flag_no_fingerprint_lines_are_printed(self):
        _, with_flag, _ = self.repo.run("--fingerprints", "twcert_news")
        self.assertIn("\t指紋\tdefault\t200\tAccess denied\tchallenge\t612", with_flag.splitlines())  # 前提:同一份歷史有指紋
        code, out, err = self.repo.run("twcert_news")
        self.assertEqual(code, 0, err)
        self.assertNotIn("指紋", out)

    def test_json_carries_the_fingerprints_or_null_when_the_round_has_no_file(self):
        code, out, err = self.repo.run("--json", "--fingerprints", "twcert_news")
        self.assertEqual(code, 0, err)
        rounds = json.loads(out)["rounds"]
        self.assertIsNone(rounds[0]["fingerprints"])
        self.assertEqual([(f["via"], f["ms"]) for f in rounds[1]["fingerprints"]], [("default", 612), ("browser", 700)])

    def test_an_unreadable_fingerprint_file_is_marked(self):
        (self.repo.root / "state/source-diagnostics.json").write_text("{", encoding="utf-8")     # 與 latest 同一個提交
        self.repo.commit(latest("2026-12-04T09:00:00+08:00", row("twcert_news")), "2026-12-04T01:00:00+00:00")
        code, out, err = self.repo.run("--fingerprints", "twcert_news")
        self.assertEqual(code, 0, err)
        self.assertIn("\t(讀不懂這輪的指紋檔)", out.splitlines())


def route(source, final="https://b.example/feed", redirects=1, downgraded=False, hosts=("a.example", "b.example"),
          peers=("public", "public"), via="default"):
    return {"source": source, "url": "https://a.example/feed", "final": final, "via": via, "redirects": redirects,
            "hosts": list(hosts), "downgraded": downgraded, "peers": list(peers)}


class DestinationsTest(unittest.TestCase):
    """`--destinations`:抓取的去向紀錄(M4 第 42 張),取同一個提交的 `state/source-diagnostics.json`。"""

    def setUp(self):
        self.repo = HistoryRepo()
        self.addCleanup(self.repo.close)
        self.repo.commit(latest("2026-12-30T09:00:00+08:00", row("twcert")), "2026-12-30T01:00:00+00:00")          # 沒有檔
        old = {"schemaVersion": 1, "htmlResponses": []}                                                           # 舊版:沒有去向欄
        self.repo.commit(latest("2026-12-30T19:30:00+08:00", row("twcert")), "2026-12-30T11:30:00+00:00",
                         extra={"state/source-diagnostics.json": old})
        diag = {"schemaVersion": 1, "htmlResponses": [], "destinationsChecked": 61, "destinationsTruncated": 0,
                "destinations": [route("news_csn"),
                                 route("twcert", "http://c.example/x", 2, True, ("a.example", "c.example"),
                                       ("public", "public", "private"), "browser"),
                                 route("news_csn", "https://b.example/other")],
                "foreignLinks": [{"source": "twcert", "scheme": "http", "host": "evil.example", "port": None},
                                 {"source": "twcert", "scheme": "https", "host": "www.twcert.org.tw", "port": 8443},
                                 {"source": "other", "scheme": "https", "host": "x.example", "port": None}]}
        self.repo.commit(latest("2026-12-31T09:00:00+08:00", row("twcert"), row("news_csn"), row("nvd")),
                         "2026-12-31T01:00:00+00:00", extra={"state/source-diagnostics.json": diag})

    def test_each_sources_routes_and_foreign_links_follow_its_line(self):
        code, out, err = self.repo.run("--destinations", "twcert", "news_csn", "nvd")
        self.assertEqual(code, 0, err)
        h = self.repo.hashes
        body = out.splitlines()
        self.assertEqual(body[1:body.index("")], [
            f"{h[0]}\t2026-12-30 09:00\ttwcert\tok\t200\t100\t0\t-\t\t",
            "\t(這輪沒有去向紀錄)",
            f"{h[0]}\t2026-12-30 09:00\tnews_csn\t(無此列)",
            "\t(這輪沒有去向紀錄)",
            f"{h[0]}\t2026-12-30 09:00\tnvd\t(無此列)",
            "\t(這輪沒有去向紀錄)",
            f"{h[1]}\t2026-12-30 19:30\ttwcert\tok\t200\t100\t0\t-\t\t",
            "\t(這輪沒有去向紀錄)",
            f"{h[1]}\t2026-12-30 19:30\tnews_csn\t(無此列)",
            "\t(這輪沒有去向紀錄)",
            f"{h[1]}\t2026-12-30 19:30\tnvd\t(無此列)",
            "\t(這輪沒有去向紀錄)",
            f"{h[2]}\t2026-12-31 09:00\ttwcert\tok\t200\t100\t0\t-\t\t",
            "\t去向檢查\t本輪抓取 61 次",
            "\t去向\tbrowser\t2\t降到 http\ta.example > c.example\tpublic,public,private\thttp://c.example/x",
            "\t外部連結\thttp\tevil.example",
            "\t外部連結\thttps\twww.twcert.org.tw:8443",
            f"{h[2]}\t2026-12-31 09:00\tnews_csn\tok\t200\t100\t0\t-\t\t",
            "\t去向檢查\t本輪抓取 61 次",
            "\t去向\tdefault\t1\t-\ta.example > b.example\tpublic,public\thttps://b.example/feed",
            "\t去向\tdefault\t1\t-\ta.example > b.example\tpublic,public\thttps://b.example/other",
            f"{h[2]}\t2026-12-31 09:00\tnvd\tok\t200\t100\t0\t-\t\t",
            "\t去向檢查\t本輪抓取 61 次",
        ])

    def test_without_the_flag_nothing_about_destinations_is_printed(self):
        code, out, err = self.repo.run("twcert")
        self.assertEqual(code, 0, err)
        for word in ("去向", "外部連結"):
            self.assertNotIn(word, out)

    def test_json_carries_the_records_or_null(self):
        code, out, err = self.repo.run("--json", "--destinations", "twcert")
        self.assertEqual(code, 0, err)
        rounds = json.loads(out)["rounds"]
        self.assertEqual([(r["destinations"], r["destinationNote"]) for r in rounds[:2]],
                         [(None, "這輪沒有去向紀錄")] * 2)
        last = rounds[2]
        self.assertEqual((last["destinationsChecked"], last["destinationNote"]), (61, None))
        self.assertEqual([d["final"] for d in last["destinations"]], ["http://c.example/x"])
        self.assertEqual([(m["host"], m["port"]) for m in last["foreignLinks"]],
                         [("evil.example", None), ("www.twcert.org.tw", 8443)])

    def test_truncated_records_are_announced(self):
        diag = {"destinationsChecked": 9, "destinationsTruncated": 3, "destinations": [], "foreignLinks": []}
        self.repo.commit(latest("2026-12-31T19:30:00+08:00", row("twcert")), "2026-12-31T11:30:00+00:00",
                         extra={"state/source-diagnostics.json": diag})
        _, out, _ = self.repo.run("--destinations", "twcert")
        self.assertIn("\t去向檢查\t本輪抓取 9 次(另有 3 筆去向紀錄因超過上限未留)", out.splitlines())

    def test_an_unreadable_file_or_field_is_marked(self):
        for n, bad in enumerate(("{", '{"destinations": 5}', '{"destinations": [], "destinationsChecked": "x"}',
                                 '{"destinations": [{"source": "twcert", "hosts": 3}], "destinationsChecked": 1}')):
            with self.subTest(bad=bad):
                (self.repo.root / "state/source-diagnostics.json").write_text(bad, encoding="utf-8")
                self.repo.commit(latest(f"2027-01-0{n + 1}T09:00:00+08:00", row("twcert")), f"2027-01-0{n + 1}T01:00:00+00:00")
                code, out, err = self.repo.run("--destinations", "twcert")
                self.assertEqual(code, 0, err)
                self.assertEqual(out.splitlines()[out.splitlines().index("") - 1], "\t(讀不懂這輪的去向紀錄)")

    def test_both_flags_together_print_fingerprints_first(self):
        diag = {"htmlResponses": [mark("twcert", "default", "Blocked")], "destinationsChecked": 2, "destinations": [],
                "foreignLinks": []}
        self.repo.commit(latest("2026-12-31T19:30:00+08:00", row("twcert")), "2026-12-31T11:30:00+00:00",
                         extra={"state/source-diagnostics.json": diag})
        _, out, _ = self.repo.run("--fingerprints", "--destinations", "twcert")
        body = out.splitlines()
        self.assertEqual(body[body.index("") - 2:body.index("")],
                         ["\t指紋\tdefault\t200\tBlocked\t-\t600", "\t去向檢查\t本輪抓取 2 次"])


class RobustnessTest(unittest.TestCase):
    """審查補的邊界:刪掉 latest.json 的提交、預設欄改名、缺 source 的指紋。"""

    def test_a_commit_that_deletes_latest_is_marked_and_the_rest_still_listed(self):
        repo = HistoryRepo()
        self.addCleanup(repo.close)
        repo.commit(latest("2026-12-01T09:00:00+08:00", row("x", items=1)), "2026-12-01T01:00:00+00:00")
        repo.git("rm", "-q", "docs/data/latest.json")
        repo.git("commit", "-q", "-m", "刪掉", when="2026-12-01T02:00:00+00:00")
        deleted = repo.git("rev-parse", "--short=7", "HEAD")
        repo.commit(latest("2026-12-01T19:30:00+08:00", row("x", items=2)), "2026-12-01T11:30:00+00:00")
        code, out, err = repo.run("x")
        self.assertEqual(code, 0, err)
        self.assertIn(f"{deleted}\t-\tx\t(這一版沒有 latest.json)", out.splitlines())
        self.assertEqual(out.splitlines()[-1], "x\t不正常 0/2 輪\tok 但 0 筆 0 輪")

    def test_every_default_column_is_a_key_of_the_health_row(self):
        self.assertTrue(set(health_history.DEFAULT_COLUMNS) <= set(health_history.health_columns()),
                        "預設欄在 to_dict 改名時要跟著改,不能默默少一欄")

    def test_a_fingerprint_without_a_source_is_skipped_not_the_whole_file(self):
        repo = HistoryRepo()
        self.addCleanup(repo.close)
        diag = {"htmlResponses": [{"via": "default", "title": "orphan"}, mark("x", "default", "Blocked")]}
        repo.commit(latest("2026-12-01T09:00:00+08:00", row("x", status="error")), "2026-12-01T01:00:00+00:00",
                    extra={"state/source-diagnostics.json": diag})
        code, out, err = repo.run("--fingerprints", "x")
        self.assertEqual(code, 0, err)
        self.assertIn("\t指紋\tdefault\t200\tBlocked\t-\t600", out.splitlines())
        self.assertNotIn("orphan", out)


if __name__ == "__main__":
    unittest.main()
