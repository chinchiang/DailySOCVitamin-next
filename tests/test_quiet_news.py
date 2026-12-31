"""M4 第 40 張:經相關性過濾的新聞來源,整輪下來不因「活著但沒有相關新聞」而逾期(AC-S16);原始 feed 凍結照舊逾期
(AC-S17);原始時鐘存在私有診斷檔,遺失或損毀時重新起算、不出現在公開檔(AC-S18)。"""
import json
import unittest
from datetime import timedelta

from test_pipeline import Repo, world
from test_news_rss import NOW, entry, rss, news_rss
from collector import pipeline, source_contract as sc

KEY = "news_hackernews"
URL = news_rss.SOURCES_BY_KEY[KEY].urls[0]


def unrelated(day, count=3):
    """每輪都不同、但沒有一則過得了相關性濾網的原始項目。"""
    return rss(*(entry(f"Gardening tips {day}-{n}", n=day * 100 + n) for n in range(count)))


class QuietNewsRoundTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        self.table = world()

    def observe(self, day, body):
        self.table[URL] = body
        result = self.repo.run(self.table, now=NOW + timedelta(days=day))
        row = {h["key"]: h for h in result.latest["health"]}[KEY]
        status = self.repo.read(pipeline.RUN_STATUS)
        # 其他來源在這個幾乎是空的世界裡會隨天數逾期;這裡只核對「逾期的不算、沒逾期的照算」對每一列都成立
        self.assertEqual(status["sourcesOk"], sum(h["status"] in ("ok", "derived") and not h["staleDays"]
                                                  for h in result.latest["health"]))
        return row, status, self.repo.read(pipeline.SOURCE_DIAGNOSTICS)

    def stale_warnings(self, status):
        return [w for w in status["warnings"] if w.startswith("source-stale:") and KEY in w]

    def test_a_live_feed_with_nothing_relevant_for_nine_days_does_not_warn(self):
        self.observe(0, unrelated(0))
        for day in range(1, 10):
            row, status, diag = self.observe(day, unrelated(day))
            self.assertEqual((row["status"], row["raw"], row["items"], row["staleDays"]), ("ok", 3, 0, None), day)
            self.assertEqual(self.stale_warnings(status), [], day)
        self.assertEqual(row["degraded"], "已 9 天沒有新的保留內容(原始內容仍在更新)")
        clock = diag["sourceRaw"][KEY]
        self.assertEqual(clock["changedAt"], (NOW + timedelta(days=9)).isoformat())
        self.assertRegex(clock["digest"], r"^[0-9a-f]{64}$")

    def test_the_raw_clock_survives_between_rounds_so_a_frozen_feed_warns(self):
        frozen = unrelated(0)
        self.observe(0, frozen)
        row, status, diag = self.observe(5, frozen)
        self.assertEqual((row["staleDays"], self.stale_warnings(status)), (None, []))
        self.assertEqual(diag["sourceRaw"][KEY]["changedAt"], NOW.isoformat())          # 讀回上一輪的時鐘,沒有重設
        row, status, _ = self.observe(6, frozen)
        self.assertEqual(row["staleDays"], 6)
        self.assertEqual(self.stale_warnings(status), [f"source-stale: {KEY} 原始內容已 6 天沒有變化(原始 3 筆)"])
        row, status, _ = self.observe(7, unrelated(7))
        self.assertEqual((row["staleDays"], self.stale_warnings(status)), (None, []))

    def test_a_missing_or_damaged_diagnostics_file_starts_the_clock_again(self):
        frozen = unrelated(0)
        self.observe(0, frozen)
        path = self.repo.root / pipeline.SOURCE_DIAGNOSTICS
        for damage in (lambda: path.unlink(), lambda: path.write_text("{not json", encoding="utf-8"),
                       lambda: path.write_text(json.dumps({"sourceRaw": {KEY: {"digest": 5, "changedAt": []}}}), encoding="utf-8"),
                       lambda: path.write_text(json.dumps({"sourceRaw": [1, 2]}), encoding="utf-8")):
            damage()
            row, status, diag = self.observe(9, frozen)
            self.assertEqual((row["status"], row["staleDays"], self.stale_warnings(status)), ("ok", None, []))
            self.assertEqual(diag["sourceRaw"][KEY]["changedAt"], (NOW + timedelta(days=9)).isoformat())

    def test_only_the_listed_category_gets_a_raw_clock_and_gone_sources_are_dropped(self):
        _, _, diag = self.observe(0, unrelated(0))
        filtered = {s.spec.key for s in news_rss.SOURCES if s.spec.category in sc.QUIET_DAYS_BY_CATEGORY}
        self.assertEqual(set(diag["sourceRaw"]), filtered)
        self.assertIn(KEY, filtered)
        path = self.repo.root / pipeline.SOURCE_DIAGNOSTICS
        saved = json.loads(path.read_text(encoding="utf-8"))
        saved["sourceRaw"]["retired_source"] = {"digest": "0" * 64, "changedAt": NOW.isoformat()}
        path.write_text(json.dumps(saved), encoding="utf-8")
        self.assertEqual(set(self.observe(1, unrelated(1))[2]["sourceRaw"]), filtered)

    def test_the_raw_clock_stays_out_of_the_public_files(self):
        _, _, diag = self.observe(0, unrelated(0))
        digest = diag["sourceRaw"][KEY]["digest"]
        for rel in (pipeline.LATEST, pipeline.RUN_STATUS, pipeline.HISTORY):
            text = (self.repo.root / rel).read_text(encoding="utf-8")
            self.assertNotIn(digest, text, rel)
            self.assertNotIn("sourceRaw", text, rel)


if __name__ == "__main__":
    unittest.main()
