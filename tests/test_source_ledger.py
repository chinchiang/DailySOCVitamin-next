"""來源帳讀取與人工覆蓋(SPEC §5.9、§6.4.1;INV-50、INV-61、INV-29)。"""
import dataclasses
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import public_gate, source_ledger as sl  # noqa: E402

EMPTY = {"schemaVersion": 1, "sources": {}}


class TmpCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.manual = self.dir / "source-ledger-manual.json"
        self.auto = self.dir / "source-ledger-auto.json"

    def write(self, path, data):
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")

    def write_both(self, manual=EMPTY, auto=EMPTY):
        self.write(self.manual, manual)
        self.write(self.auto, auto)

    def load(self):
        return sl.load_ledger(self.manual, self.auto)


def ledger(manual_sources=None, auto_sources=None):
    return sl.Ledger.from_data({"sources": manual_sources or {}}, {"sources": auto_sources or {}})


class CommittedFilesTest(unittest.TestCase):
    def test_both_empty_ledger_files_ship_with_the_repo(self):
        self.assertEqual(sl.MANUAL_PATH, ROOT / "state" / "source-ledger-manual.json")
        self.assertEqual(sl.AUTO_PATH, ROOT / "state" / "source-ledger-auto.json")
        for path in (sl.MANUAL_PATH, sl.AUTO_PATH):
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), EMPTY, path.name)
        loaded = sl.load_ledger()
        self.assertEqual((len(loaded), loaded.keys()), (0, []))

    def test_the_committed_files_pass_the_public_gate_against_docs(self):
        findings = public_gate.check_public_tree(ROOT / "docs", [ROOT / "confirmations", ROOT / "state"])
        self.assertEqual([str(f) for f in findings], [])


class FailClosedTest(TmpCase):
    """INV-50:缺失或損毀整輪中止,不得以空帳發布。"""

    def assertAborts(self, fragment=None):
        with self.assertRaises(sl.LedgerError) as cm:
            self.load()
        if fragment:
            self.assertIn(fragment, str(cm.exception))
        return cm.exception

    def test_a_valid_pair_loads(self):
        self.write_both()
        self.assertEqual(len(self.load()), 0)

    def test_missing_files(self):
        self.assertAborts("來源帳不存在")
        self.write(self.manual, EMPTY)
        self.assertAborts("source-ledger-auto.json")
        self.manual.unlink()
        self.write(self.auto, EMPTY)
        self.assertAborts("source-ledger-manual.json")

    def test_missing_file_message_names_the_file_but_not_the_directory(self):
        err = self.assertAborts("來源帳不存在")
        self.assertIn("source-ledger-manual.json", str(err))
        self.assertNotIn(str(self.dir), str(err))
        self.assertNotIn("/", str(err))

    def test_one_corrupt_file_aborts_even_if_the_other_is_fine(self):
        self.write_both(manual="{not json", auto=EMPTY)
        self.assertAborts("source-ledger-manual.json")
        self.write_both(manual=EMPTY, auto="{not json")
        self.assertAborts("source-ledger-auto.json")

    def test_not_valid_json(self):
        for bad in ("", "   ", "\n", "{", '{"sources": {', "garbage", "{'a': 1}", '{"a": 1,}', "<html></html>", "\x00\x01"):
            with self.subTest(bad=bad[:12]):
                self.write_both(manual=bad)
                self.assertAborts("不是合法 JSON")

    def test_deeply_nested_json_does_not_crash_the_loader(self):
        self.write_both(manual="[" * 200000)
        self.assertAborts("不是合法 JSON")

    def test_top_level_must_be_an_object_with_a_sources_object(self):
        for bad in ([], [1], None, 5, "x", True, {"schemaVersion": 1}, {"sources": []}, {"sources": None},
                    {"sources": "x"}, {"sources": 3}, {"Sources": {}}):
            with self.subTest(bad=bad):
                self.write_both(auto=bad)
                self.assertAborts()
        for bad in ([], None, {"sources": []}):
            self.write_both(manual=bad)
            self.assertAborts()

    def test_structure_errors_name_the_offending_file(self):
        self.write_both(manual=EMPTY, auto=[])
        self.assertAborts("source-ledger-auto.json")
        self.write_both(manual={"sources": []}, auto=EMPTY)
        self.assertAborts("source-ledger-manual.json")
        self.write_both(manual={"schemaVersion": 9, "sources": {}}, auto=EMPTY)
        self.assertAborts("source-ledger-manual.json")
        self.write_both(manual=EMPTY, auto={"schemaVersion": 9, "sources": {}})
        self.assertAborts("source-ledger-auto.json")

    def test_unknown_schema_version_aborts_but_a_missing_one_is_fine(self):
        for version in (2, 0, "1", True, None, 1.5, [1]):
            with self.subTest(version=version):
                self.write_both(manual={"schemaVersion": version, "sources": {}})
                self.assertAborts("schemaVersion")
        self.write_both(manual={"sources": {}}, auto={"sources": {}})
        self.assertEqual(len(self.load()), 0)

    def test_unreadable_paths(self):
        self.manual.mkdir()
        self.write(self.auto, EMPTY)
        self.assertAborts("讀不到")
        self.manual.rmdir()
        self.manual.write_bytes(b"\xff\xfe\x00bad bytes \xc3\x28")
        self.assertAborts("讀不到")

    def test_a_utf8_bom_from_a_windows_editor_is_accepted(self):
        self.manual.write_bytes(b"\xef\xbb\xbf" + json.dumps(EMPTY).encode())
        self.write(self.auto, EMPTY)
        self.assertEqual(len(self.load()), 0)

    def test_error_messages_only_name_the_file_not_its_content_or_directory(self):
        analyst_note = "PRIVATE-ANALYST-NOTE-12345"
        self.write_both(manual='{"sources": {"x": {"manual_basis": "%s"' % analyst_note)           # 截斷的 JSON
        err = self.assertAborts()
        self.assertNotIn(analyst_note, str(err))
        self.assertNotIn(str(self.dir), str(err))
        self.assertNotIn(analyst_note, repr(err))

    def test_there_is_no_way_to_get_an_empty_ledger_from_missing_files(self):
        with self.assertRaises(sl.LedgerError):
            sl.load_ledger(self.dir / "nope-1.json", self.dir / "nope-2.json")
        self.assertFalse(hasattr(sl, "empty_ledger"))


class TypeToleranceTest(TmpCase):
    """AC-O03、INV-29:欄位型別錯誤(非數字、非物件)視為 0 或空帳,不得使整輪中止。"""

    def test_a_source_entry_that_is_not_an_object_is_an_empty_ledger(self):
        for junk in ([], "x", 5, None, True, 1.5, [{"a": 1}]):
            with self.subTest(junk=junk):
                self.write_both(manual={"sources": {"s": junk}}, auto={"sources": {"s": junk}})
                record = self.load().get("s")
                self.assertEqual(record, sl.SourceRecord())
                self.assertFalse(record.present)

    def test_counts_that_are_not_numbers_are_zero(self):
        for junk in ("5", "x", "", None, True, False, [], [3], {}, {"n": 3}):
            with self.subTest(junk=junk):
                led = ledger({"s": {"contradicted_claims": junk, "confirmed_claims_adjustment": junk}},
                             {"s": {"runs_observed": junk, "confirmed_claims": junk}})
                r = led.get("s")
                self.assertEqual((r.contradicted_claims, r.confirmed_claims_adjustment, r.runs_observed, r.confirmed_claims),
                                 (0, 0, 0, 0))
                self.assertTrue(r.present)

    def test_json_nan_and_infinity_are_zero(self):
        self.write_both(manual='{"sources": {"s": {"contradicted_claims": NaN, "confirmed_claims_adjustment": Infinity}}}',
                        auto='{"sources": {"s": {"runs_observed": -Infinity, "confirmed_claims": 1e999}}}')
        r = self.load().get("s")
        self.assertEqual((r.contradicted_claims, r.confirmed_claims_adjustment, r.runs_observed, r.confirmed_claims), (0, 0, 0, 0))

    def test_numbers_are_floored_and_negatives_handled(self):
        led = ledger({"s": {"contradicted_claims": 2.9, "confirmed_claims_adjustment": -2.9}},
                     {"s": {"runs_observed": -5, "confirmed_claims": 7.99}})
        r = led.get("s")
        self.assertEqual((r.contradicted_claims, r.confirmed_claims_adjustment, r.runs_observed, r.confirmed_claims),
                         (2, -2, 0, 7))                                    # 只有調整差額可以是負的
        self.assertEqual(sl.count(-3), 0)
        self.assertEqual(sl.count(-3, signed=True), -3)
        self.assertEqual(sl.count(10 ** 30), 10 ** 30)
        self.assertEqual(sl.count(0), 0)

    def test_manual_reliability_must_be_a_grade(self):
        for good, want in (("A", "A"), ("f", "F"), (" c ", "C"), ("b\n", "B"), ("D", "D"), ("e", "E")):
            self.assertEqual(ledger({"s": {"manual_reliability": good}}).get("s").manual_reliability, want, good)
        for bad in ("G", "AB", "", " ", "1", "a b", 5, None, True, ["A"], {"A": 1}, "Ａ", "ａ"):
            self.assertIsNone(ledger({"s": {"manual_reliability": bad}}).get("s").manual_reliability, repr(bad))

    def test_manual_basis_must_be_a_string(self):
        self.assertEqual(ledger({"s": {"manual_basis": "  長期準確  "}}).get("s").manual_basis, "長期準確")
        for bad in (5, None, True, ["x"], {"a": 1}, 1.5):
            self.assertEqual(ledger({"s": {"manual_basis": bad}}).get("s").manual_basis, "", repr(bad))

    def test_unknown_fields_are_ignored(self):
        r = ledger({"s": {"note": "x", "extra": [1], "manual_reliability": "B", "manual_basis": "b"}},
                   {"s": {"whatever": 1, "runs_observed": 3}}).get("s")
        self.assertEqual((r.manual_reliability, r.runs_observed), ("B", 3))


class FieldOwnershipTest(unittest.TestCase):
    """兩個檔案由不同角色寫入,互不覆蓋:手動檔只有人工欄位算數,自動檔只有自動欄位算數。"""

    def test_automatic_fields_in_the_manual_file_are_ignored(self):
        r = ledger({"s": {"runs_observed": 999, "confirmed_claims": 999, "contradicted_claims": 4}}).get("s")
        self.assertEqual((r.runs_observed, r.confirmed_claims, r.contradicted_claims), (0, 0, 4))

    def test_manual_fields_in_the_automatic_file_are_ignored(self):
        r = ledger(auto_sources={"s": {"manual_reliability": "A", "manual_basis": "x", "contradicted_claims": 9,
                                       "confirmed_claims_adjustment": 9, "runs_observed": 5}}).get("s")
        self.assertEqual((r.manual_reliability, r.manual_basis, r.contradicted_claims, r.confirmed_claims_adjustment,
                          r.runs_observed), (None, "", 0, 0, 5))
        self.assertFalse(r.has_manual_override)

    def test_a_source_only_in_one_file_still_gets_a_record(self):
        led = ledger({"only_manual": {"contradicted_claims": 1}}, {"only_auto": {"runs_observed": 2}})
        self.assertEqual(led.keys(), ["only_auto", "only_manual"])
        self.assertTrue(led.get("only_manual").present and led.get("only_auto").present)
        self.assertEqual(led.get("only_auto").contradicted_claims, 0)

    def test_keys_are_sorted_and_the_length_counts_every_source(self):
        names = ["zeta", "alpha", "mu", "beta", "omega", "delta", "kappa", "gamma"]
        led = ledger({n: {"contradicted_claims": 1} for n in names[:5]}, {n: {"runs_observed": 1} for n in names[3:]})
        self.assertEqual(led.keys(), sorted(names))
        self.assertEqual(len(led), 8)
        self.assertEqual(len(ledger({"a": {}}, {"a": {}})), 1)
        self.assertEqual(len(ledger({"a": {}}, {"b": {}})), 2)

    def test_effective_confirmed_is_automatic_plus_adjustment(self):
        for auto, adj, want in ((5, 2, 7), (5, -2, 3), (5, 0, 5), (0, 3, 3), (2, -5, 0), (0, 0, 0)):
            r = ledger({"s": {"confirmed_claims_adjustment": adj}}, {"s": {"confirmed_claims": auto}}).get("s")
            self.assertEqual(r.effective_confirmed, want, (auto, adj))
        self.assertEqual(ledger({"s": {"confirmed_claims_adjustment": 4}}).get("s").effective_confirmed, 4)


class SnapshotTest(TmpCase):
    """判定用的是上一輪結束時的帳:一輪開始時讀成快照,之後檔案的變動不影響本輪。"""

    def test_later_file_edits_do_not_change_a_loaded_ledger(self):
        self.write_both(manual={"sources": {"s": {"manual_reliability": "B", "manual_basis": "原本的基準"}}},
                        auto={"sources": {"s": {"runs_observed": 10}}})
        snapshot = self.load()
        self.write_both(manual={"sources": {"s": {"manual_reliability": "F", "manual_basis": "改過了"}}},
                        auto={"sources": {"s": {"runs_observed": 11}}})
        self.assertEqual((snapshot.get("s").manual_reliability, snapshot.get("s").manual_basis, snapshot.get("s").runs_observed),
                         ("B", "原本的基準", 10))
        self.assertEqual(self.load().get("s").manual_reliability, "F")           # 下一輪才讀到新的

    def test_records_are_immutable(self):
        record = ledger({"s": {"manual_reliability": "B"}}).get("s")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            record.manual_reliability = "A"
        with self.assertRaises(dataclasses.FrozenInstanceError):
            record.runs_observed = 5

    def test_the_constructor_copies_the_records_it_is_given(self):
        records = {"s": sl.SourceRecord(present=True, runs_observed=3)}
        led = sl.Ledger(records)
        records["t"] = sl.SourceRecord(present=True)
        records["s"] = sl.SourceRecord()
        self.assertEqual(led.keys(), ["s"])
        self.assertEqual(led.get("s").runs_observed, 3)
        self.assertFalse(led.get("t").present)

    def test_the_source_data_is_not_kept_by_reference(self):
        manual = {"sources": {"s": {"manual_reliability": "B", "manual_basis": "x"}}}
        led = sl.Ledger.from_data(manual, {"sources": {}})
        manual["sources"]["s"]["manual_reliability"] = "F"
        manual["sources"]["t"] = {"manual_reliability": "A"}
        self.assertEqual(led.get("s").manual_reliability, "B")
        self.assertFalse(led.get("t").present)

    def test_unknown_sources_get_an_empty_record(self):
        r = ledger().get("anything")
        self.assertEqual(r, sl.SourceRecord())
        self.assertFalse(r.present)
        self.assertEqual(r.effective_confirmed, 0)


class ReliabilityOverrideTest(unittest.TestCase):
    def apply(self, base, manual=None, auto=None, key="s"):
        led = ledger({key: manual} if manual is not None else {}, {key: auto} if auto is not None else {})
        return sl.apply_track_record(key, base, "理由", "reason", led)

    def test_both_manual_fields_override_the_grade(self):
        rel, zh, en = self.apply("D", {"manual_reliability": "b", "manual_basis": "三年來逐筆核對皆屬實"})
        self.assertEqual(rel, "B")
        self.assertEqual(zh, "人工覆核之歷史基準:三年來逐筆核對皆屬實")
        self.assertEqual(en, "Analyst-reviewed historical baseline: 三年來逐筆核對皆屬實")

    def test_manual_grade_alone_or_basis_alone_does_not_override(self):
        for manual in ({"manual_reliability": "A"}, {"manual_reliability": "A", "manual_basis": ""},
                       {"manual_reliability": "A", "manual_basis": "   "}, {"manual_basis": "有理由沒等級"},
                       {"manual_reliability": "Z", "manual_basis": "等級不合法"},
                       {"manual_reliability": "A", "manual_basis": 5}):
            with self.subTest(manual=manual):
                rel, zh, en = self.apply("D", manual)
                self.assertEqual(rel, "D")
                self.assertTrue(zh.startswith("理由;歷史帳:"))

    def test_an_official_source_is_never_overridden(self):
        for grade in "ABCDEF":
            self.assertEqual(self.apply("A", {"manual_reliability": grade, "manual_basis": "x"}),
                             ("A", "理由", "reason"))
        self.assertEqual(self.apply("A", {"contradicted_claims": 3}, {"runs_observed": 9}), ("A", "理由", "reason"))

    def test_any_manual_grade_can_replace_a_non_a_baseline(self):
        for base in "BCDEF":
            for grade in "ABCDEF":
                self.assertEqual(self.apply(base, {"manual_reliability": grade, "manual_basis": "x"})[0], grade, (base, grade))

    def test_history_is_appended_without_changing_the_grade(self):
        rel, zh, en = self.apply("D", {"contradicted_claims": 2, "confirmed_claims_adjustment": 1},
                                 {"runs_observed": 150, "confirmed_claims": 4})
        self.assertEqual(rel, "D")
        self.assertEqual(zh, "理由;歷史帳:觀測 150 輪、人工確認 5、反駁 2")
        self.assertEqual(en, "reason; ledger: 150 runs, 5 analyst-confirmed, 2 contradicted")

    def test_a_source_with_no_ledger_record_is_untouched(self):
        self.assertEqual(self.apply("D"), ("D", "理由", "reason"))
        self.assertEqual(sl.apply_track_record("nope", "C", "z", "e", ledger({"other": {"runs_observed": 5}})), ("C", "z", "e"))
        self.assertEqual(self.apply("D", 5, 5), ("D", "理由", "reason"))                   # 兩邊都不是物件 = 無帳

    def test_uptime_alone_never_changes_the_grade_inv_61(self):
        for base in "ABCDEF":
            for runs in (0, 1, 7, 150, 10_000, 10 ** 9, 10 ** 30):
                for confirmed in (0, 3, 10 ** 6):
                    rel = self.apply(base, None, {"runs_observed": runs, "confirmed_claims": confirmed})[0]
                    self.assertEqual(rel, base, (base, runs, confirmed))
        # 自動檔裡冒出人工欄位也一樣無效
        self.assertEqual(self.apply("D", None, {"runs_observed": 10 ** 6, "manual_reliability": "A", "manual_basis": "x"})[0], "D")

    def test_effective_confirmed_not_raw_automatic_count_is_reported(self):
        _, zh, _ = self.apply("C", {"confirmed_claims_adjustment": -3}, {"confirmed_claims": 2})
        self.assertIn("人工確認 0", zh)                                                      # 下修後不低於 0


class CountHelperTest(unittest.TestCase):
    def test_count(self):
        for value, want in ((3, 3), (3.9, 3), (0, 0), (-1, 0), (-0.5, 0), (True, 0), (False, 0), ("3", 0), (None, 0),
                            (float("nan"), 0), (float("inf"), 0), (float("-inf"), 0), ([], 0), ({}, 0)):
            self.assertEqual(sl.count(value), want, repr(value))
        self.assertEqual(sl.count(float("inf"), signed=True), 0)
        self.assertEqual(sl.count(-7.9, signed=True), -7)


if __name__ == "__main__":
    unittest.main()
