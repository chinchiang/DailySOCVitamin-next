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
    def test_both_ledger_files_ship_with_the_repo_and_load(self):
        """兩個檔都在庫裡、讀得進來。**不得斷言內容是空的**:自動檔每輪由收集器改寫並隨資料 PR 提交(M3 第 10 張),
        人工檔由分析師經 PR 填;資料 PR 的驗證會跑這個測試,斷言空檔會讓每一輪收集都合併不了。"""
        self.assertEqual(sl.MANUAL_PATH, ROOT / "state" / "source-ledger-manual.json")
        self.assertEqual(sl.AUTO_PATH, ROOT / "state" / "source-ledger-auto.json")
        for path in (sl.MANUAL_PATH, sl.AUTO_PATH):
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["schemaVersion"], 1, path.name)
            self.assertIsInstance(data["sources"], dict, path.name)
        sl.load_ledger()                                  # 讀得進來、不拋

    def test_the_committed_auto_file_holds_only_what_the_collector_writes(self):
        """自動檔的每個來源只有收集器寫的三個鍵,數字不為負,確認數等於去重清單的大小;檔裡沒有人工欄位。"""
        sources = json.loads(sl.AUTO_PATH.read_text(encoding="utf-8"))["sources"]
        for key, row in sources.items():
            self.assertEqual(set(row), {"runs_observed", "confirmed_claims", "confirmed_claim_ids"}, key)
            self.assertGreaterEqual(row["runs_observed"], 0, key)
            self.assertEqual(row["confirmed_claims"], sum(1 for v in row["confirmed_claim_ids"].values() if v == 1), key)
            self.assertIsInstance(row["confirmed_claim_ids"], dict, key)
        self.assertEqual(sl.next_auto(sl.load_ledger().auto_data, [], [])["sources"], sources, "現有內容經一次不加料的重算不變")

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
        # 擁有者 2026-11-26 裁示(SPEC R-6):來源帳的內容不公開。理由是固定文字,不帶分析師填的依據
        self.assertEqual((zh, en), ("經人工覆核調整(依據保存在私有的來源帳)", "Adjusted after analyst review (basis kept in the private source ledger)"))
        self.assertNotIn("三年來逐筆核對皆屬實", zh + en)

    def test_manual_grade_alone_or_basis_alone_does_not_override(self):
        for manual in ({"manual_reliability": "A"}, {"manual_reliability": "A", "manual_basis": ""},
                       {"manual_reliability": "A", "manual_basis": "   "}, {"manual_basis": "有理由沒等級"},
                       {"manual_reliability": "Z", "manual_basis": "等級不合法"},
                       {"manual_reliability": "A", "manual_basis": 5}):
            with self.subTest(manual=manual):
                rel, zh, en = self.apply("D", manual)
                self.assertEqual((rel, zh, en), ("D", "理由", "reason"))

    def test_an_official_source_is_never_overridden(self):
        for grade in "ABCDEF":
            self.assertEqual(self.apply("A", {"manual_reliability": grade, "manual_basis": "x"}),
                             ("A", "理由", "reason"))
        self.assertEqual(self.apply("A", {"contradicted_claims": 3}, {"runs_observed": 9}), ("A", "理由", "reason"))

    def test_any_manual_grade_can_replace_a_non_a_baseline(self):
        for base in "BCDEF":
            for grade in "ABCDEF":
                self.assertEqual(self.apply(base, {"manual_reliability": grade, "manual_basis": "x"})[0], grade, (base, grade))

    def test_the_ledger_numbers_never_reach_the_public_rationale(self):                  # AC-A10、R-6
        """只有帳(觀測輪數、確認數、反駁數)而沒有人工覆蓋:等級不變,理由一個字都不變——這段文字會進公開的 latest.json。"""
        out = self.apply("D", {"contradicted_claims": 2, "confirmed_claims_adjustment": 1},
                         {"runs_observed": 150, "confirmed_claims": 4})
        self.assertEqual(out, ("D", "理由", "reason"))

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

    def test_effective_confirmed_combines_both_files_and_is_never_negative(self):         # AC-A12
        get = lambda manual, auto: ledger({"s": manual}, {"s": auto}).get("s").effective_confirmed   # noqa: E731
        self.assertEqual(get({"confirmed_claims_adjustment": 4}, {"confirmed_claims": 2}), 6)
        self.assertEqual(get({"confirmed_claims_adjustment": -3}, {"confirmed_claims": 2}), 0)      # 下修後不低於 0


class H:
    """健康紀錄的替身:只有 key 與 status(本模組只讀這兩個)。"""

    def __init__(self, key, status="ok"):
        self.key, self.status = key, status


def claim(item_id, source="ransomware_live", confirmed=False, retracted=False):
    return {"id": item_id, "sourceKey": source, "independentConfirmation": confirmed,
            "confirmationRetractions": [{"status": "retracted"}] if retracted else []}


def ids(*item_ids):
    """去重清單在檔案裡的形狀:以項目 id 為鍵的物件。"""
    return {item_id: 1 for item_id in item_ids}


def auto(**sources):
    return {"schemaVersion": 1, "sources": sources}


class NextAutoTest(unittest.TestCase):
    """自動檔的下一版(M3 第 10 張;SPEC §5.9):由上一輪的自動檔、本輪判定後的完整清單、本輪各來源的狀態算出。
    擁有者 2026-11-26 裁示:觀測輪數只算正常回應的輪次;確認記給項目的主要來源;去重清單存項目 id、不存名稱;不帶其他統計。"""

    def next(self, previous=None, items=(), healths=(), aliases=None):
        return sl.next_auto(previous if previous is not None else auto(), list(items), list(healths), aliases)

    def test_a_source_that_answered_normally_gains_one_run(self):
        out = self.next(healths=[H("cisa_kev"), H("social", "derived"), H("twcert", "error"), H("otx", "unconfigured")])
        self.assertEqual(out, {"schemaVersion": 1, "sources": {
            "cisa_kev": {"runs_observed": 1, "confirmed_claims": 0, "confirmed_claim_ids": ids()},
            "social": {"runs_observed": 1, "confirmed_claims": 0, "confirmed_claim_ids": ids()}}})

    def test_runs_accumulate_and_a_failed_round_does_not_count(self):
        previous = auto(cisa_kev={"runs_observed": 41, "confirmed_claims": 0}, twcert={"runs_observed": 7})
        out = self.next(previous, healths=[H("cisa_kev"), H("twcert", "error")])["sources"]
        self.assertEqual((out["cisa_kev"]["runs_observed"], out["twcert"]["runs_observed"]), (42, 7))

    def test_a_source_not_seen_this_round_keeps_its_record(self):
        previous = auto(retired={"runs_observed": 9, "confirmed_claims": 2, "confirmed_claim_ids": ids("a", "b")})
        self.assertEqual(self.next(previous)["sources"]["retired"],
                         {"runs_observed": 9, "confirmed_claims": 2, "confirmed_claim_ids": ids("a", "b")})

    def test_a_confirmed_claim_is_credited_once_to_its_primary_source(self):
        items = [claim("c1", confirmed=True), claim("c2"), claim("n1", "news_reuters", confirmed=True)]
        out = self.next(items=items, healths=[H("ransomware_live"), H("ransomlook"), H("news_reuters")])["sources"]
        self.assertEqual((out["ransomware_live"]["confirmed_claims"], out["ransomware_live"]["confirmed_claim_ids"]), (1, ids("c1")))
        self.assertEqual(out["news_reuters"]["confirmed_claim_ids"], ids("n1"))
        self.assertEqual(out["ransomlook"]["confirmed_claims"], 0, "另一個也報過的聚合器不記(裁示)")
        again = self.next({"schemaVersion": 1, "sources": out}, items=items, healths=[H("ransomware_live")])["sources"]
        self.assertEqual(again["ransomware_live"]["confirmed_claims"], 1, "同一宣稱跨輪不重複計")

    def test_confirmations_accumulate_after_the_item_has_rolled_out(self):
        previous = auto(ransomware_live={"runs_observed": 3, "confirmed_claims": 2, "confirmed_claim_ids": ids("old1", "old2")})
        out = self.next(previous, items=[claim("c1", confirmed=True)], healths=[H("ransomware_live")])["sources"]["ransomware_live"]
        self.assertEqual((out["confirmed_claims"], out["confirmed_claim_ids"]), (3, ids("c1", "old1", "old2")))

    def test_a_retraction_removes_the_claim(self):
        previous = auto(ransomware_live={"runs_observed": 3, "confirmed_claims": 2, "confirmed_claim_ids": ids("c1", "c2")})
        out = self.next(previous, items=[claim("c1", retracted=True)], healths=[H("ransomware_live")])["sources"]["ransomware_live"]
        self.assertEqual((out["confirmed_claims"], out["confirmed_claim_ids"]), (1, ids("c2")))

    def test_a_claim_that_is_confirmed_again_after_a_retraction_still_counts(self):
        """同一張卡同時有撤回紀錄與有效確認(另一筆確認仍成立):以有效確認為準。"""
        out = self.next(items=[claim("c1", confirmed=True, retracted=True)], healths=[H("ransomware_live")])["sources"]["ransomware_live"]
        self.assertEqual(out["confirmed_claim_ids"], ids("c1"))
        kept = self.next(auto(ransomware_live={"confirmed_claim_ids": ids("c1")}), items=[claim("c1", confirmed=True, retracted=True)])
        self.assertEqual(kept["sources"]["ransomware_live"]["confirmed_claim_ids"], ids("c1"), "已在帳上的也一樣:不因撤回紀錄而扣")

    def test_a_confirmation_counts_even_when_its_source_failed_this_round(self):
        """確認是對內容的判斷,與來源這一輪有沒有回應無關(項目可能來自上一輪的資料)。觀測輪數不加。"""
        out = self.next(items=[claim("c1", confirmed=True)], healths=[H("ransomware_live", "error")])["sources"]["ransomware_live"]
        self.assertEqual(out, {"runs_observed": 0, "confirmed_claims": 1, "confirmed_claim_ids": ids("c1")})

    def test_stored_ids_follow_an_id_migration(self):
        """id 規則變更(§5.7 別名表):存的舊 id 換成現行 id,同一宣稱不因此算兩次。"""
        previous = auto(ransomware_live={"runs_observed": 1, "confirmed_claims": 1, "confirmed_claim_ids": ids("old-id")})
        out = self.next(previous, items=[claim("new-id", confirmed=True)], healths=[H("ransomware_live")],
                        aliases={"old-id": "mid-id", "mid-id": "new-id"})["sources"]["ransomware_live"]
        self.assertEqual((out["confirmed_claims"], out["confirmed_claim_ids"]), (1, ids("new-id")))
        loop = self.next(previous, aliases={"old-id": "x", "x": "old-id"})["sources"]["ransomware_live"]
        self.assertEqual(loop["confirmed_claims"], 1, "循環的別名表不得卡住")

    def test_a_claim_already_credited_to_one_source_is_not_credited_to_another(self):
        """主要來源會換(聚合器失敗一輪,卡改由另一個聚合器帶進來):同一筆確認只屬於先記到的那個來源。"""
        previous = auto(ransomware_live={"runs_observed": 3, "confirmed_claim_ids": ids("c1")})
        out = self.next(previous, items=[claim("c1", "ransomlook", confirmed=True)], healths=[H("ransomlook")])["sources"]
        self.assertEqual((out["ransomware_live"]["confirmed_claims"], out["ransomlook"]["confirmed_claims"]), (1, 0))

    def test_a_retraction_removes_the_claim_from_whichever_source_holds_it(self):
        previous = auto(ransomware_live={"runs_observed": 3, "confirmed_claim_ids": ids("c1", "c2")})
        out = self.next(previous, items=[claim("c1", "ransomlook", retracted=True)], healths=[H("ransomlook")])["sources"]
        self.assertEqual(out["ransomware_live"]["confirmed_claim_ids"], ids("c2"))
        self.assertEqual(out["ransomlook"]["confirmed_claims"], 0)

    def test_merged_ids_count_as_the_same_claim(self):
        """跨來源去重後的主卡帶著被併掉的卡的 id(`mergedIds`):其中任何一個已記過,就不再記;撤回時一起移除。"""
        previous = auto(ransomware_live={"runs_observed": 3, "confirmed_claim_ids": ids("c1", "keep")})
        merged = dict(claim("c9", "ransomlook", confirmed=True), mergedIds=["c1", 5, "", ["x"], None])
        out = self.next(previous, items=[merged], healths=[H("ransomlook")])["sources"]
        self.assertEqual(out["ransomware_live"]["confirmed_claim_ids"], {"c1": 1, "keep": 1, "c9": "c1"}, "新的 id 掛在原來那一筆底下,不另計")
        self.assertEqual((out["ransomware_live"]["confirmed_claims"], out["ransomlook"]["confirmed_claims"]), (2, 0))
        gone = dict(claim("c9", "ransomlook", retracted=True), mergedIds=["c1"])
        out = self.next(previous, items=[gone], healths=[H("ransomlook")])["sources"]
        self.assertEqual(out["ransomware_live"]["confirmed_claim_ids"], ids("keep"))
        for not_a_list in ("c1", 5, {"c1": 1}):
            fresh = dict(claim("c9", "ransomlook", confirmed=True), mergedIds=not_a_list)
            out = self.next(auto(ransomware_live={"confirmed_claim_ids": ids("c", "1", "c1")}), items=[fresh])["sources"]
            self.assertEqual(out["ransomlook"]["confirmed_claim_ids"], ids("c9"), f"mergedIds 不是清單時當成沒有:{not_a_list!r}")

    def test_a_card_that_later_appears_under_its_merged_id_is_not_credited_again(self):
        """第 1 輪記的是主卡 X(併入 Y);第 2 輪主卡的來源失敗,卡以 Y 單獨出現、來源換人:仍是同一筆,不再記。
        (獨立審查以真實主流程重現的情境。)帳上把 Y 記成「X 的別名」,不計數。"""
        first = self.next(items=[dict(claim("X", "ransomware_live", confirmed=True), mergedIds=["Y"])])
        self.assertEqual(first["sources"]["ransomware_live"], {"runs_observed": 0, "confirmed_claims": 1, "confirmed_claim_ids": {"X": 1, "Y": "X"}})
        second = self.next(first, items=[claim("Y", "ransomlook", confirmed=True)], healths=[H("ransomlook")])["sources"]
        self.assertEqual((second["ransomware_live"]["confirmed_claims"], second["ransomlook"]["confirmed_claims"]), (1, 0))
        third = self.next({"schemaVersion": 1, "sources": second}, items=[claim("X", confirmed=True), claim("Y", "ransomlook", confirmed=True)])
        self.assertEqual(sum(row["confirmed_claims"] for row in third["sources"].values()), 1)

    def test_a_retraction_seen_under_a_merged_id_removes_the_whole_claim(self):
        previous = auto(ransomware_live={"runs_observed": 1, "confirmed_claim_ids": {"X": 1, "Y": "X", "Z": "X", "keep": 1}})
        out = self.next(previous, items=[claim("Y", "ransomlook", retracted=True)])["sources"]
        self.assertEqual(out["ransomware_live"]["confirmed_claim_ids"], ids("keep"), "從別名找回那一筆,連同它其他的別名一起移除")
        self.assertEqual(out["ransomware_live"]["confirmed_claims"], 1)

    def test_merged_id_records_follow_an_id_migration(self):
        previous = auto(s={"confirmed_claim_ids": {"old-x": 1, "old-y": "old-x"}})
        out = self.next(previous, aliases={"old-x": "new-x", "old-y": "new-y"})["sources"]["s"]
        self.assertEqual(out["confirmed_claim_ids"], {"new-x": 1, "new-y": "new-x"})
        both = self.next(auto(a={"confirmed_claim_ids": {"X": 1, "Y": "X"}}, b={"confirmed_claim_ids": {"Y": 1}}))["sources"]
        self.assertEqual((both["a"]["confirmed_claim_ids"], both["b"]["confirmed_claim_ids"]), (ids("X"), ids("Y")), "別名不蓋掉另一筆確認")
        folded = self.next(previous, aliases={"old-y": "old-x"})["sources"]["s"]
        self.assertEqual((folded["confirmed_claims"], folded["confirmed_claim_ids"]), (1, ids("old-x")), "別名遷移後與本尊同 id:只留本尊")

    def test_an_id_stored_under_two_sources_is_kept_under_one(self):
        """舊檔或遷移讓同一個 id 落在兩個來源:只留一邊(來源 key 字典序在前者),總數不重複。"""
        previous = auto(b={"confirmed_claim_ids": ids("x", "old")}, a={"confirmed_claim_ids": ids("x")})
        out = self.next(previous, aliases={"old": "x"})["sources"]
        self.assertEqual((out["a"]["confirmed_claim_ids"], out["b"]["confirmed_claim_ids"]), (ids("x"), {}))

    def test_an_alias_that_leads_to_an_empty_id_is_dropped(self):
        previous = auto(s={"runs_observed": 1, "confirmed_claim_ids": ids("old", "keep")})
        out = self.next(previous, aliases={"old": "", "bad": 5, "keep2": None})["sources"]["s"]
        self.assertEqual(out["confirmed_claim_ids"], ids("keep"))
        out = self.next(auto(s={"confirmed_claim_ids": ids("n")}), aliases={"n": 5})["sources"]["s"]
        self.assertEqual(out["confirmed_claim_ids"], {}, "別名指到不是字串的值:丟掉,不寫進檔案")

    def test_the_dedupe_list_is_an_object_not_a_list_of_strings(self):
        """公開守門比對私有檔每個子物件的雜湊;字串清單可能與某張卡的 `mergedIds` 一模一樣而每輪被擋,物件不會。"""
        out = self.next(items=[claim("c1", "s", confirmed=True)])["sources"]["s"]
        self.assertEqual(out["confirmed_claim_ids"], {"c1": 1})
        out = self.next(items=[dict(claim("c1", "s", confirmed=True), mergedIds=["m1"])])["sources"]["s"]
        self.assertEqual(out["confirmed_claim_ids"], {"c1": 1, "m1": "c1"}, "併入的 id 記成指向那一筆的字串,仍是物件")

    def test_the_count_is_always_the_size_of_the_stored_set(self):
        """上一輪檔案裡的 confirmed_claims 若被人改過,以清單為準(人工調整只能寫在人工檔)。"""
        previous = auto(ransomware_live={"runs_observed": 1, "confirmed_claims": 99, "confirmed_claim_ids": ids("a")})
        self.assertEqual(self.next(previous)["sources"]["ransomware_live"]["confirmed_claims"], 1)

    def test_malformed_previous_values_are_tolerated(self):                              # INV-29
        previous = auto(a="x", b={"runs_observed": "many", "confirmed_claim_ids": "abc"},
                        c={"runs_observed": 2.9, "confirmed_claim_ids": {"ok": 1, "": 1, "also": None, "n": 0, "o": "", "orphan": "gone", "l": ["ok"]}},
                        e={"runs_observed": 1, "confirmed_claim_ids": ["legacy-list"]}, d=None)
        out = self.next(previous, healths=[H("a"), H("b")])["sources"]
        self.assertEqual(out["a"], {"runs_observed": 1, "confirmed_claims": 0, "confirmed_claim_ids": ids()})
        self.assertEqual(out["b"], {"runs_observed": 1, "confirmed_claims": 0, "confirmed_claim_ids": ids()})
        self.assertEqual(out["c"], {"runs_observed": 2, "confirmed_claims": 1, "confirmed_claim_ids": ids("ok")},
                         "值是 1 才算一筆;空字串的鍵、看不懂的值、指到不存在的確認的別名都丟掉")
        self.assertEqual(out["e"]["confirmed_claim_ids"], {}, "不是物件的清單當成沒有")
        self.assertNotIn("d", out, "不是物件、這一輪也沒觀測到的來源不留空殼")

    def test_malformed_items_and_healths_are_tolerated(self):
        items = [None, "x", {"id": 5, "sourceKey": "s", "independentConfirmation": True}, {"id": "ok", "independentConfirmation": True},
                 {"id": "c9", "sourceKey": "s", "independentConfirmation": "yes"},
                 {"id": "", "sourceKey": "s", "independentConfirmation": True}, {"id": "z", "sourceKey": "", "independentConfirmation": True}]
        out = self.next(items=items, healths=[H("s"), H(None), H(5), H("")])["sources"]
        self.assertEqual(out, {"s": {"runs_observed": 1, "confirmed_claims": 0, "confirmed_claim_ids": ids()}})

    def test_only_the_auto_fields_are_written_and_nothing_names_a_victim(self):
        previous = auto(s={"runs_observed": 1, "manual_reliability": "A", "manual_basis": "x", "contradicted_claims": 3,
                           "confirmed_claims_adjustment": 5, "last_error": "boom"})
        item = dict(claim("c1", "s", confirmed=True), victimName="Inventec", group="qilin", title="Inventec — claimed by qilin")
        out = self.next(previous, items=[item], healths=[H("s")])
        self.assertEqual(set(out["sources"]["s"]), {"runs_observed", "confirmed_claims", "confirmed_claim_ids"})
        self.assertNotIn("Inventec", json.dumps(out))

    def test_the_output_is_deterministic_and_does_not_touch_its_inputs(self):
        previous = auto(b={"runs_observed": 1, "confirmed_claim_ids": ids("z", "a")}, a={"runs_observed": 1})
        snapshot = json.dumps(previous, sort_keys=True)
        out = self.next(previous, healths=[H("b"), H("a")])
        self.assertEqual(list(out["sources"]), ["a", "b"])
        self.assertEqual(out["sources"]["b"]["confirmed_claim_ids"], ids("a", "z"))
        self.assertEqual(list(out["sources"]["b"]["confirmed_claim_ids"]), ["a", "z"], "鍵照字典序寫出")
        self.assertEqual(json.dumps(previous, sort_keys=True), snapshot)

    def test_a_previous_file_with_a_bad_top_level_is_refused(self):                      # INV-50
        for bad in ([], {"sources": []}, {"schemaVersion": 2, "sources": {}}):
            with self.assertRaises(sl.LedgerError):
                self.next(bad)

    def test_the_result_reads_back_as_the_same_counts(self):
        """寫出的檔由讀取端讀回:觀測輪數與確認數就是判定下一輪會用的值;去重清單不影響讀取。"""
        out = self.next(items=[claim("c1", "s", confirmed=True)], healths=[H("s")])
        record = sl.Ledger.from_data(auto(), out).get("s")
        self.assertEqual((record.runs_observed, record.confirmed_claims, record.effective_confirmed), (1, 1, 1))


class AutoDataTest(TmpCase):
    """快照帶著自動檔的原始內容(`auto_data`):主流程算下一版時用它,不必再讀一次檔案(兩次讀之間檔案不會變成兩個樣子)。"""

    def test_the_snapshot_carries_the_raw_auto_file(self):
        data = {"schemaVersion": 1, "sources": {"s": {"runs_observed": 3, "confirmed_claim_ids": {"a": 1}}}}
        self.write_both(auto=data)
        loaded = self.load()
        self.assertEqual(loaded.auto_data, data)
        self.assertEqual(sl.next_auto(loaded.auto_data, [], [H("s")])["sources"]["s"]["runs_observed"], 4)

    def test_a_ledger_built_without_files_has_an_empty_auto_file(self):
        self.assertEqual(sl.Ledger({}).auto_data, {"schemaVersion": 1, "sources": {}})


class CountHelperTest(unittest.TestCase):
    def test_count(self):
        for value, want in ((3, 3), (3.9, 3), (0, 0), (-1, 0), (-0.5, 0), (True, 0), (False, 0), ("3", 0), (None, 0),
                            (float("nan"), 0), (float("inf"), 0), (float("-inf"), 0), ([], 0), ({}, 0)):
            self.assertEqual(sl.count(value), want, repr(value))
        self.assertEqual(sl.count(float("inf"), signed=True), 0)
        self.assertEqual(sl.count(-7.9, signed=True), -7)


if __name__ == "__main__":
    unittest.main()
