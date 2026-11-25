"""KEV 勒索旗標翻轉的快照比對(SPEC §6.5.1;AC-V03～V06;M2 第 11 張)。

預期值取自規格:門檻 20(嚴格大於)、翻轉紀錄保留 60 天(附錄 E `params`),以字面值寫在測試裡。
"""
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import kev_flags  # noqa: E402

UTC = timezone.utc
NOW = datetime(2026, 11, 20, 1, 0, tzinfo=UTC)


def row(cve, flag="Unknown", **extra):
    out = {"cveID": cve, **extra}
    if flag is not None:
        out["knownRansomwareCampaignUse"] = flag
    return out


def state(flags, flips=None):
    return kev_flags.Snapshot("2026-11-19T01:00:00+00:00", dict(flags), dict(flips or {}))


def catalog(n_unknown=30, **flags):
    """n_unknown 筆 Unknown 填底(避免小目錄碰到「缺欄位過半」),再加指定旗標的條目。"""
    rows = [row(f"CVE-2020-{i:04d}") for i in range(n_unknown)]
    return rows + [row(cve.replace("_", "-"), flag) for cve, flag in flags.items()]


BASE = {f"CVE-2020-{i:04d}": "Unknown" for i in range(30)}


class FlipTest(unittest.TestCase):
    def test_unknown_to_known_is_a_flip_and_becomes_the_new_basis(self):          # AC-V01 的偵測部分
        prev = state({**BASE, "CVE-2024-0001": "Unknown", "CVE-2024-0002": "Known"})
        out = kev_flags.evaluate(prev, catalog(CVE_2024_0001="Known", CVE_2024_0002="Known"), NOW)
        self.assertEqual((out.flipped, out.problem), ({"CVE-2024-0001"}, None))
        self.assertEqual(out.snapshot.flags["CVE-2024-0001"], "Known")
        self.assertEqual(out.snapshot.flips, {"CVE-2024-0001": NOW.isoformat()})
        self.assertEqual(out.snapshot.updated_at, NOW.isoformat())

    def test_a_new_entry_already_known_and_a_missing_field_are_not_flips(self):
        prev = state({**BASE, "CVE-2024-0003": "Unknown"})
        rows = catalog(CVE_2024_0009="Known") + [row("CVE-2024-0003", None)]
        out = kev_flags.evaluate(prev, rows, NOW)
        self.assertEqual(out.flipped, set(), "新收錄即為 Known 不算翻轉;缺欄位視為 Unknown")
        self.assertEqual(out.snapshot.flags["CVE-2024-0003"], "Unknown")

    def test_first_run_only_builds_the_basis(self):                                   # AC-V04
        rows = catalog(**{f"CVE_2023_{i:04d}": "Known" for i in range(50)})
        for prev in (None, state({})):
            out = kev_flags.evaluate(prev, rows, NOW)
            self.assertEqual((out.flipped, out.problem, out.snapshot.flips), (set(), None, {}), repr(prev))
            self.assertEqual(sum(f == "Known" for f in out.snapshot.flags.values()), 50)

    def test_twenty_flips_are_normal_and_twenty_one_are_suspect(self):               # AC-V03
        for n, suspect in ((20, False), (21, True)):
            prev = state({**BASE, **{f"CVE-2023-{i:04d}": "Unknown" for i in range(n)}})
            out = kev_flags.evaluate(prev, catalog(**{f"CVE_2023_{i:04d}": "Known" for i in range(n)}), NOW)
            if suspect:
                self.assertEqual(out.flipped, set())
                self.assertIn("21", out.problem)
                self.assertNotIn("state/", out.problem, "公開警示不帶私有路徑")
                self.assertEqual(out.snapshot.flags, prev.flags, "保留上一輪基準")
                self.assertEqual(out.snapshot.flips, {})
            else:
                self.assertEqual((len(out.flipped), out.problem), (20, None))

    def test_more_than_half_missing_the_field_is_a_structural_anomaly(self):          # AC-V05
        prev = state({**BASE, "CVE-2024-0001": "Unknown"})
        rows = [row(f"CVE-2021-{i:04d}", None) for i in range(16)] + [row(f"CVE-2022-{i:04d}") for i in range(14)] + \
            [row("CVE-2024-0001", "Known")]
        out = kev_flags.evaluate(prev, rows, NOW)
        self.assertEqual(out.flipped, set())
        self.assertIn("16/31", out.problem)
        self.assertEqual(out.snapshot.flags, prev.flags)
        half = [row(f"CVE-2021-{i:04d}", None) for i in range(15)] + [row(f"CVE-2022-{i:04d}") for i in range(15)]
        self.assertIsNone(kev_flags.evaluate(prev, half, NOW).problem, "剛好一半不算超過")

    def test_no_known_this_round_after_a_known_basis_is_a_structural_anomaly(self):    # AC-V06
        prev = state({**BASE, "CVE-2024-0002": "Known"})
        out = kev_flags.evaluate(prev, catalog(CVE_2024_0002="Unknown"), NOW)
        self.assertEqual(out.flipped, set())
        self.assertIn("Known", out.problem)
        self.assertEqual(out.snapshot.flags, prev.flags)
        self.assertIsNone(kev_flags.evaluate(state(BASE), catalog(), NOW).problem, "上一輪也沒有 Known 時不算異常")

    def test_a_catalog_without_valid_entries_is_a_structural_anomaly(self):
        prev = state({**BASE, "CVE-2024-0002": "Known"})
        for rows in ([], [{"x": 1}, "y", {"cveID": ""}]):
            out = kev_flags.evaluate(prev, rows, NOW)
            self.assertEqual((out.flipped, out.snapshot.flags), (set(), prev.flags))
            self.assertIn("有效條目", out.problem)

    def test_flip_records_are_kept_sixty_days_and_only_while_the_basis_is_known(self):
        at = lambda days: (NOW - timedelta(days=days)).isoformat()
        prev = state({**BASE, "CVE-2024-0010": "Known", "CVE-2024-0011": "Known", "CVE-2024-0012": "Known",
                      "CVE-2024-0013": "Unknown"},
                     {"CVE-2024-0010": at(60), "CVE-2024-0011": at(61), "CVE-2024-0012": at(5), "CVE-2024-0013": at(5),
                      "CVE-2024-0014": "garbage"})
        out = kev_flags.evaluate(prev, catalog(CVE_2024_0010="Known", CVE_2024_0011="Known", CVE_2024_0012="Unknown",
                                               CVE_2024_0013="Unknown"), NOW)
        self.assertEqual(out.snapshot.flips, {"CVE-2024-0010": at(60)}, "60 天整的留、61 天去掉;已改回或基準非 Known 去掉")

    def test_an_existing_flip_keeps_its_first_detection_time(self):
        first = (NOW - timedelta(days=3)).isoformat()
        prev = state({**BASE, "CVE-2024-0010": "Unknown"}, {"CVE-2024-0010": first})
        # 改回 Unknown 又再翻:翻轉紀錄因基準不是 Known 而已被清掉的情況另見上一測;這裡是紀錄仍在時又被偵測到
        out = kev_flags.evaluate(prev, catalog(CVE_2024_0010="Known"), NOW)
        self.assertEqual(out.snapshot.flips, {"CVE-2024-0010": first})

    def test_on_an_anomaly_existing_flips_still_carry_on_with_the_old_basis(self):
        at = (NOW - timedelta(days=5)).isoformat()
        prev = state({**BASE, "CVE-2024-0010": "Known"}, {"CVE-2024-0010": at})
        out = kev_flags.evaluate(prev, catalog(CVE_2024_0010="Unknown"), NOW)      # 上輪有 Known、本輪 0:結構異常
        self.assertIsNotNone(out.problem)
        self.assertEqual(out.snapshot.flips, {"CVE-2024-0010": at})


class RansomFlagOfWindowEntriesTest(unittest.TestCase):
    """異常時 60 天窗內條目的 `kevRansom` 雙向沿用上一輪基準;上一輪沒有的新條目照目錄(§6.5.1;審查後決議)。"""

    def test_normal_rounds_follow_the_catalog(self):
        out = kev_flags.evaluate(state({**BASE, "CVE-2024-0001": "Unknown"}), catalog(CVE_2024_0001="Known"), NOW)
        self.assertEqual((out.ransom("CVE-2024-0001", True), out.ransom("CVE-2024-0002", False)), (True, False))

    def test_a_structural_anomaly_keeps_last_round_both_ways(self):
        prev = state({**BASE, "CVE-2024-0001": "Unknown", "CVE-2024-0002": "Known"})
        rows = [row(f"CVE-2021-{i:04d}", None) for i in range(40)] + [row("CVE-2024-0001", "Known"), row("CVE-2024-0002", None)]
        out = kev_flags.evaluate(prev, rows, NOW)
        self.assertIsNotNone(out.problem)
        self.assertEqual((out.ransom("CVE-2024-0001", True), out.ransom("CVE-2024-0002", False)), (False, True))
        self.assertIs(out.ransom("CVE-2026-9999", True), True, "上一輪沒有的新條目照目錄")

    def test_too_many_flips_do_not_raise_window_entries_either(self):                       # AC-V03「不補進 P0」
        n = 21
        prev = state({**BASE, **{f"CVE-2023-{i:04d}": "Unknown" for i in range(n)}})
        out = kev_flags.evaluate(prev, catalog(**{f"CVE_2023_{i:04d}": "Known" for i in range(n)}), NOW)
        self.assertIs(out.ransom("CVE-2023-0000", True), False)


class ReadTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "kev-ransom-flags.json"

    def test_a_missing_file_is_a_first_run_without_a_problem(self):
        self.assertEqual(kev_flags.read(self.path), (None, None))

    def test_a_valid_file_is_read_back(self):
        self.path.write_text('{"updatedAt": "x", "flags": {"CVE-1": "Known"}, "flips": {}}', encoding="utf-8")
        self.assertEqual(kev_flags.read(self.path), (kev_flags.Snapshot("x", {"CVE-1": "Known"}, {}), None))

    def test_a_snapshot_round_trips_through_its_json_shape(self):                      # §6.5.1 `{updatedAt, flags, flips}`
        snap = kev_flags.Snapshot("x", {"CVE-1": "Known"}, {"CVE-1": "y"})
        self.assertEqual(snap.to_json(), {"updatedAt": "x", "flags": {"CVE-1": "Known"}, "flips": {"CVE-1": "y"}})

    def test_content_that_cannot_be_read_is_a_first_run_with_a_problem(self):          # M3 第 05 張(L2-09)
        import unreadable
        for kind in unreadable.KINDS:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                snapshot, problem = kev_flags.read(unreadable.make(Path(tmp) / "private-dir" / "flags.json", kind))
                self.assertIsNone(snapshot)
                self.assertIn("KEV 勒索旗標快照", problem)
                self.assertNotIn("private-dir", problem)

    def test_a_damaged_file_is_a_first_run_with_a_problem(self):                      # 決議 F3
        for text in ("{not json", "[]", '{"flags": []}', '{"flags": {"CVE-1": 3}}', '{"flags": {}, "flips": []}'):
            self.path.write_text(text, encoding="utf-8")
            prev, problem = kev_flags.read(self.path)
            self.assertIsNone(prev, text)
            self.assertIn("KEV 勒索旗標快照", problem, text)
            self.assertNotIn("state/", problem, "公開警示不帶私有路徑")


if __name__ == "__main__":
    unittest.main()
