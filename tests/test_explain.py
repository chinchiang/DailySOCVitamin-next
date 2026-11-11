"""`python3 -m collector.explain`:寫測試預期值前,先印出一則標題實際的關鍵字命中、監控名單公司、
`news_relevant`、`is_marketing` 與日期換算(檢討第 4 項:預期值寫錯多次)。

預期值取自 `collector/watchlist.json` 的字面內容(ransom 組有 ransomware、taiwan 組有 hsinchu)與手算的時區換算,
不經過本工具計算。
"""
import io
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import explain  # noqa: E402

NOW = datetime(2026, 11, 11, 0, 0, tzinfo=timezone.utc)


class ExplainTest(unittest.TestCase):
    def test_keyword_groups_report_hit_and_words(self):
        out = explain.explain("Hsinchu chipmaker hit by ransomware", now=NOW)
        self.assertEqual(out["keywords"]["taiwan"], {"hit": True, "words": ["hsinchu"]})
        self.assertEqual(out["keywords"]["ransom"], {"hit": True, "words": ["ransomware"]})   # ransom 有字詞邊界,不中 ransomware
        self.assertEqual(out["keywords"]["ot"], {"hit": False, "words": []})
        self.assertIn("sector", out["keywords"])

    def test_cjk_keywords_match_as_substrings(self):
        out = explain.explain("新竹廠遭勒索軟體攻擊、資料外洩", now=NOW)
        self.assertEqual(out["keywords"]["taiwan"], {"hit": True, "words": ["新竹"]})
        self.assertEqual(out["keywords"]["ransom"], {"hit": True, "words": ["勒索", "外洩", "資料外洩"]})

    def test_watchlist_companies_victims_and_relevance(self):
        hit = explain.explain("Quanta Computer hit by ransomware attack", now=NOW)
        self.assertEqual([c["id"] for c in hit["companies"]], ["quanta"])
        self.assertEqual(hit["victims"], ["quanta"])
        self.assertTrue(hit["news_relevant"])
        quiet = explain.explain("Quanta Computer quarterly earnings", now=NOW)
        self.assertEqual([c["id"] for c in quiet["companies"]], ["quanta"])
        self.assertFalse(quiet["news_relevant"])                          # 沒有資安語意

    def test_a_company_only_mentioned_in_the_summary_is_not_the_victim(self):           # AC-R13、INV-12
        out = explain.explain("Foxconn hit by ransomware", summary="Customers include Quanta Computer", now=NOW)
        self.assertEqual(sorted(c["id"] for c in out["companies"]), ["foxconn", "quanta"])
        self.assertEqual(out["victims"], ["foxconn"])

    def test_marketing(self):
        self.assertTrue(explain.explain("Join our webinar on cloud security", now=NOW)["is_marketing"])
        self.assertFalse(explain.explain("Quanta Computer hit by ransomware", now=NOW)["is_marketing"])
        self.assertFalse(explain.explain("Quanta Computer hit by ransomware", summary="Join our webinar",
                                         now=NOW)["is_marketing"])            # 只看標題(與 news_rss 相同)

    def test_dates_are_shown_in_utc_and_taipei(self):
        for raw in ("2026-11-09T23:30:00Z", "2026-11-09 23:30:00"):           # 無時區者視為 UTC
            with self.subTest(raw=raw):
                d = explain.explain("t", date=raw, now=NOW)["date"]
                self.assertEqual((d["reason"], d["utc"], d["taipei"]),
                                 ("ok", "2026-11-09T23:30:00+00:00", "2026-11-10T07:30:00+08:00"))
        bad = explain.explain("t", date="sometime last week", now=NOW)["date"]
        self.assertEqual((bad["reason"], bad["utc"], bad["taipei"]), ("unparseable", None, None))
        self.assertIsNone(explain.explain("t", now=NOW)["date"])


class ExplainCliTest(unittest.TestCase):
    def run_cli(self, *argv):
        out = io.StringIO()
        code = explain.main(list(argv), stdout=out, now=NOW)
        return code, out.getvalue()

    def test_text_output(self):
        code, out = self.run_cli("Quanta Computer hit by ransomware attack", "--date", "2026-11-09T23:30:00Z")
        self.assertEqual(code, 0)
        for text in ("ransom", "ransomware", "quanta", "news_relevant", "2026-11-10T07:30:00+08:00"):
            self.assertIn(text, out)

    def test_json_output(self):
        code, out = self.run_cli("Hsinchu chipmaker hit by ransomware", "--summary", "x", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["keywords"]["taiwan"]["words"], ["hsinchu"])


if __name__ == "__main__":
    unittest.main()
