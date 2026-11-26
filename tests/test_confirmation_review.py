"""確認清單覆核的判定(M3 第 09 張;SPEC §7.1 第 22 步、§11;AC-G07)。

讀 `state/confirmation-diagnostics.json`(每輪由 collector.confirmations 寫出、隨資料 PR 提交):有任何一種診斷 → 開
`confirmation-review` 單,明細只寫在單裡(擁有者 2026-11-26 裁示:列完整明細)。判定是純函式,不連網、不寫檔;
明細由工作流程導向暫存檔交給開單步驟(不經 GITHUB_OUTPUT 與環境變數:步驟的環境變數會印在日誌裡);單行的 `detail` 只有筆數。
"""
import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import confirmation_review as cr  # noqa: E402

GEN = "2026-11-26T08:44:46+08:00"
UNMATCHED = {"index": 3, "match": {"company": "廣達", "group": "qilin"}, "evidenceType": "VICTIM_STATEMENT",
             "confirmedAt": "2026-08-11T09:00:00+08:00"}
INCOMPLETE = {"index": 5, "match": {"id": "leak-9"}, "retractedAt": None}
LEGACY = {"index": 7, "match": {"id": "old-id"}, "currentId": "leak-1"}


def payload(**over):
    base = {"schemaVersion": 1, "generatedAt": GEN, "unmatched": [], "auditIncomplete": [], "legacyIds": []}
    base.update(over)
    return base


def decide(data, error=None):
    return cr.decide(None if data is None else json.dumps(data, ensure_ascii=False), error)


class HealthyTest(unittest.TestCase):
    def test_no_diagnostics_is_healthy(self):
        state, detail, body = decide(payload())
        self.assertEqual((state, body), ("healthy", ""))
        self.assertIn("沒有待覆核", detail)
        self.assertIn(GEN, detail)

    def test_a_file_that_does_not_exist_is_healthy(self):
        state, detail, body = cr.decide(None, None)
        self.assertEqual((state, body), ("healthy", ""))
        self.assertIn("沒有診斷檔", detail)

    def test_the_older_shape_without_the_two_new_lists_is_still_read(self):
        """M3 第 09 張之前寫出的診斷檔只有 unmatched:缺的清單當成空的(合併後到下一輪收集之間就是這個形狀)。"""
        self.assertEqual(decide({"schemaVersion": 1, "generatedAt": GEN, "unmatched": []})[0], "healthy")
        self.assertEqual(decide({"schemaVersion": 1, "generatedAt": GEN, "unmatched": [UNMATCHED]})[0], "failing")


class FailingTest(unittest.TestCase):
    def test_each_kind_alone_is_failing_and_listed_in_full(self):
        cases = {"unmatched": (UNMATCHED, "未命中任何項目", ["廣達", "qilin", "VICTIM_STATEMENT", "2026-08-11T09:00:00+08:00"]),
                 "auditIncomplete": (INCOMPLETE, "撤回缺稽核欄位", ["leak-9"]),
                 "legacyIds": (LEGACY, "仍以舊 id 登錄", ["old-id", "leak-1"])}
        for key, (row, title, words) in cases.items():
            with self.subTest(key=key):
                state, detail, body = decide(payload(**{key: [row]}))
                self.assertEqual(state, "failing")
                self.assertIn("1 筆", detail)
                self.assertIn(title, detail)
                self.assertIn(title, body)
                self.assertIn(f"#{row['index']}", body)
                for word in words:
                    self.assertIn(word, body)
                    self.assertNotIn(word, detail, "單行說明只有筆數,不含明細")
                other_titles = [t for k, (_, t, _) in cases.items() if k != key]
                self.assertTrue(all(t not in body for t in other_titles), "沒有的種類不列標題")

    def test_all_three_kinds_are_counted_and_listed(self):
        state, detail, body = decide(payload(unmatched=[UNMATCHED, dict(UNMATCHED, index=4)], auditIncomplete=[INCOMPLETE], legacyIds=[LEGACY]))
        self.assertEqual(state, "failing")
        self.assertIn("4 筆", detail)
        for fragment in ("未命中任何項目 2", "撤回缺稽核欄位 1", "仍以舊 id 登錄 1"):
            self.assertIn(fragment, detail)
        self.assertEqual(len(re.findall(r"^- #", body, re.M)), 4)
        self.assertIn(GEN, detail)
        self.assertLess(body.index("#3"), body.index("#4"))

    def test_the_body_does_not_change_from_round_to_round_when_the_diagnostics_do_not(self):
        """開單腳本以內文是否改變決定要不要留言(裁示:內容有變才留言):內文不得含每輪都變的產生時間。"""
        one = decide(payload(unmatched=[UNMATCHED], generatedAt="2026-11-26T08:44:46+08:00"))
        two = decide(payload(unmatched=[UNMATCHED], generatedAt="2026-11-26T19:29:10+08:00"))
        self.assertEqual(one[2], two[2])
        self.assertNotEqual(one[1], two[1])
        self.assertNotIn("2026-11-26T", one[2].replace(UNMATCHED["confirmedAt"], ""))
        self.assertNotEqual(one[2], decide(payload(unmatched=[UNMATCHED, dict(UNMATCHED, index=9)]))[2])

    def test_the_body_cannot_break_out_of_its_markup(self):
        """比對條件是人填的:反引號、換行、HTML 註解、@提及都只能是程式碼區塊裡的字。"""
        nasty = {"index": 1, "match": {"company": "a```b\n## 標題 <!-- x --> @someone", "id": "`x`"}, "evidenceType": "x", "confirmedAt": "y"}
        _, _, body = decide(payload(unmatched=[nasty]))
        line = next(ln for ln in body.splitlines() if ln.startswith("- #1"))
        self.assertNotIn("```", line)
        self.assertEqual(line.count("`"), 2, "整筆包在一對反引號裡")
        self.assertNotIn("\n## 標題", body)
        self.assertIn("@someone", line)                                     # 在行內程式碼裡,不會變成提及

    def test_a_very_long_list_is_cut_with_a_count(self):
        many = [dict(UNMATCHED, index=n) for n in range(80)]
        state, detail, body = decide(payload(unmatched=many))
        self.assertIn("80 筆", detail)
        self.assertEqual(len(re.findall(r"^- #", body, re.M)), cr.MAX_ROWS_PER_KIND)
        self.assertIn(f"另有 {80 - cr.MAX_ROWS_PER_KIND} 筆", body)
        self.assertLess(len(body), 60000, "GitHub 的 issue 內文上限是 65536 字元")

    def test_the_worst_case_fits_in_one_command_line_argument(self):
        """內文最後是 gh 的一個參數:Linux 單一參數上限 131072 位元組。最壞情況(每種列滿、每筆截到上限、全是 4 位元組的字)要留有餘裕。"""
        wide = [{"index": n, "match": {"company": "\U0001F600" * 1000}} for n in range(200)]
        _, _, body = decide(payload(unmatched=wide, auditIncomplete=wide, legacyIds=wide))
        self.assertLess(len(body.encode("utf-8")), 110000)
        self.assertLess(len(body), 60000)

    def test_the_stamp_in_the_summary_can_only_be_a_timestamp(self):
        """generatedAt 會進單行說明(也就進單的內文):只接受時間格式的字元,其他一律顯示「不明」。"""
        for bad in ("`x` @someone", "<!-- fp:0123456789abcdef -->", "2026 11 26", "x" * 65, 20261126, None):
            state, detail, _ = decide(payload(unmatched=[UNMATCHED], generatedAt=bad))
            self.assertIn("generatedAt 不明", detail, repr(bad))
        self.assertIn(GEN, decide(payload(unmatched=[UNMATCHED]))[1])
        self.assertIn("2026-11-26T00:44:46Z", decide(payload(unmatched=[UNMATCHED], generatedAt="2026-11-26T00:44:46Z"))[1])

    def test_a_very_long_value_is_cut(self):
        _, _, body = decide(payload(unmatched=[dict(UNMATCHED, match={"company": "長" * 5000})]))
        self.assertLess(len(body), 2000)


class DamagedFileTest(unittest.TestCase):
    """檔案損毀 → 開單並寫明原因,不拋例外(票項明訂):看不懂就不能當成沒事。"""

    def test_unreadable_or_malformed_files_are_failing_with_a_reason(self):
        cases = [("讀不到", lambda: cr.decide(None, "PermissionError")),
                 ("不是 JSON", lambda: cr.decide("{broken", None)),
                 ("不是 JSON", lambda: cr.decide("[" * 100000, None)),
                 ("不是物件", lambda: decide([1, 2])),
                 ("不是物件", lambda: decide("x")),
                 ("unmatched 不是清單", lambda: decide(payload(unmatched={"a": 1}))),
                 ("缺少 unmatched", lambda: decide({"schemaVersion": 1})),
                 ("缺少 unmatched", lambda: decide({})),
                 ("auditIncomplete 不是清單", lambda: decide(payload(auditIncomplete="x"))),
                 ("legacyIds 不是清單", lambda: decide(payload(legacyIds=5))),
                 ("legacyIds 的內容不是物件", lambda: decide(payload(legacyIds=[LEGACY, "x"])))]
        for reason, call in cases:
            with self.subTest(reason=reason):
                state, detail, body = call()
                self.assertEqual(state, "failing")
                self.assertIn("診斷檔", detail)
                self.assertIn(reason, detail)
                self.assertIn(reason, body)

    def test_odd_rows_do_not_raise(self):
        state, _, body = decide(payload(unmatched=[{"index": None, "match": [1, 2], "evidenceType": {"a": 1}}, {}]))
        self.assertEqual(state, "failing")
        self.assertEqual(len(re.findall(r"^- #", body, re.M)), 2)
        _, _, body = decide(payload(unmatched=[{"index": None}, {"index": True}, {"index": "7; rm"}, {"index": 4}]))
        self.assertEqual(re.findall(r"^- #(\S+) ", body, re.M), ["?", "?", "?", "4"], "序號不是整數就印問號,不照印")


class ReadTest(unittest.TestCase):
    def test_reads_text_reports_missing_and_unreadable(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "d.json"
            good.write_text('{"unmatched": []}', encoding="utf-8")
            self.assertEqual(cr.read(good), ('{"unmatched": []}', None))
            self.assertEqual(cr.read(Path(tmp) / "nope.json"), (None, None))
            self.assertEqual(cr.read(Path(tmp)), (None, "IsADirectoryError"))
            bad = Path(tmp) / "bad.json"
            bad.write_bytes(b"\xff\xfe\x00bad")
            self.assertEqual(cr.read(bad), (None, "UnicodeDecodeError"))


class MainTest(unittest.TestCase):
    """兩種呼叫:不帶參數 → 給 GITHUB_OUTPUT 的 `state=`、`detail=` 兩行(只有筆數);`body` → 只印多行明細(由工作流程導向暫存檔)。
    明細不得經 GITHUB_OUTPUT 與環境變數傳遞:Actions 會把步驟的環境變數印在日誌開頭(審查發現)。"""

    def run_main(self, text=None, argv=()):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "confirmation-diagnostics.json"
            if text is not None:
                path.write_text(text, encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cr.main(list(argv), path=path)
            return code, out.getvalue()

    def outputs(self, text):
        lines = text.splitlines()
        self.assertTrue(all(re.fullmatch(r"(state|detail)=.*", ln) for ln in lines), lines)
        return dict(ln.split("=", 1) for ln in lines)

    FAILING = json.dumps(payload(unmatched=[UNMATCHED], legacyIds=[LEGACY]), ensure_ascii=False)

    def test_the_default_call_prints_only_state_and_a_summary_without_details(self):
        code, text = self.run_main(self.FAILING)
        got = self.outputs(text)
        self.assertEqual((code, got["state"], set(got)), (0, "failing", {"state", "detail"}))
        self.assertEqual(len(text.splitlines()), 2)
        for word in ("廣達", "qilin", "old-id", "leak-1"):
            self.assertNotIn(word, text)
        code, text = self.run_main(json.dumps(payload()))
        self.assertEqual(self.outputs(text)["state"], "healthy")

    def test_the_body_call_prints_only_the_details(self):
        code, text = self.run_main(self.FAILING, ["body"])
        self.assertEqual(code, 0)
        self.assertEqual(text.rstrip("\n"), decide(json.loads(self.FAILING))[2])
        self.assertIn("廣達", text)
        self.assertNotIn("state=", text)
        code, text = self.run_main(json.dumps(payload()), ["body"])
        self.assertEqual((code, text), (0, ""), "沒有待覆核的項目:內文是空的")

    def test_details_cannot_inject_an_output_line(self):
        nasty = json.dumps(payload(unmatched=[dict(UNMATCHED, match={"company": "x\nstate=healthy\rdetail=ok"})],
                                   generatedAt="2026\nstate=healthy"))
        code, text = self.run_main(nasty)
        self.assertEqual([ln for ln in text.splitlines() if ln.startswith("state=")], ["state=failing"])
        self.assertEqual(len(text.splitlines()), 2)

    def test_a_missing_file_is_healthy_and_a_broken_one_is_failing(self):
        self.assertEqual(self.outputs(self.run_main(None)[1])["state"], "healthy")
        self.assertEqual(self.outputs(self.run_main("{broken")[1])["state"], "failing")
        self.assertIn("不是 JSON", self.run_main("{broken", ["body"])[1])

    def test_an_unknown_argument_is_a_usage_error(self):
        for argv in (["nope"], ["body", "x"]):
            code, text = self.run_main(self.FAILING, argv)
            self.assertEqual((code, text), (2, ""))

    def test_an_internal_error_still_opens_an_issue(self):
        """看門狗自己出錯:照樣輸出 failing(步驟不得失敗而跳過開單),訊息只帶例外的種類。"""
        original = cr.read

        def boom(path):
            raise RuntimeError("SECRET-DETAIL-IN-EXCEPTION")
        cr.read = boom
        self.addCleanup(setattr, cr, "read", original)
        code, text = self.run_main("{}")
        got = self.outputs(text)
        self.assertEqual((code, got["state"]), (0, "failing"))
        self.assertIn("RuntimeError", got["detail"])
        self.assertNotIn("SECRET-DETAIL-IN-EXCEPTION", text + self.run_main("{}", ["body"])[1])

    def test_the_default_path_is_the_committed_private_file(self):
        self.assertEqual(cr.DIAGNOSTICS_PATH, ROOT / "state" / "confirmation-diagnostics.json")
        from collector import confirmations
        self.assertEqual(cr.DIAGNOSTICS_PATH, confirmations.DIAGNOSTICS_PATH)

    def test_the_committed_file_is_judged_without_error(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cr.main([]), 0)
        self.assertIn(self.outputs(out.getvalue())["state"], ("healthy", "failing"))


if __name__ == "__main__":
    unittest.main()
