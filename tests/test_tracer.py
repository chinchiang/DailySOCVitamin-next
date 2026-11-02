"""追蹤彈:組裝 latest.json 與命令列(SPEC §5.3、AC-C04)。以及倉庫內已提交的 docs/data/latest.json 的一致性。"""
import io
import json
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from collector import cisa_kev, http_fetch, public_gate, rules_table, source_contract as sc, tracer, write_gate  # noqa: E402
import test_cisa_kev as ck  # noqa: E402

UTC = timezone.utc
NOW = ck.NOW


def good_fetch(*rows):
    return ck.fetcher({ck.OFFICIAL: ck.catalog(*rows)})


class BuildLatestTest(unittest.TestCase):
    def build(self, *rows, now=NOW):
        run, items = tracer.run_kev(good_fetch(*rows), now)
        return tracer.build_latest(run, items, now), run

    def test_top_level_fields_ac_c04(self):
        data, _ = self.build(ck.row("A", ck.day(-1)))
        self.assertEqual(list(data), ["schemaVersion", "generatedAt", "timezone", "rulesVersion", "kevCatalogTotal",
                                      "prioCounts", "items", "health"])
        self.assertEqual((data["schemaVersion"], data["timezone"]), (1, "Asia/Taipei"))
        self.assertEqual(data["rulesVersion"], rules_table.RULES_VERSION)
        self.assertEqual(rules_table.with_rules_version({})["rulesVersion"], data["rulesVersion"])

    def test_generated_at_is_taipei_iso_without_microseconds(self):
        data, _ = self.build(now=datetime(2026, 10, 31, 16, 30, 45, 123456, tzinfo=UTC))
        self.assertEqual(data["generatedAt"], "2026-11-01T00:30:45+08:00")

    def test_catalog_total_and_health_come_from_the_run(self):
        data, run = self.build(ck.row("A", ck.day(-1)), ck.row("OLD", ck.day(-300)), ck.row("OLD2", ck.day(-301)))
        self.assertEqual(data["kevCatalogTotal"], 3)
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["health"], [run.health["cisa_kev"].to_dict()])
        self.assertEqual((data["health"][0]["items"], data["health"][0]["raw"]), (1, 3))

    def test_priority_counts_and_ordering(self):
        rows = [ck.row("U1", ck.day(-5)), ck.row("K1", ck.day(-9), "Known"), ck.row("U2", ck.day(-1)),
                ck.row("K2", ck.day(-2), "Known"), ck.row("U3", ck.day(-5))]
        data, _ = self.build(*rows)
        self.assertEqual(data["prioCounts"], {"P0": 2, "P1": 3, "P2": 0, "P3": 0})
        self.assertEqual([i["cve"] for i in data["items"]][:2], ["K2", "K1"])          # P0 先,新的在前
        self.assertEqual([i["cve"] for i in data["items"]][2], "U2")
        self.assertEqual([i["priority"] for i in data["items"]], ["P0", "P0", "P1", "P1", "P1"])
        tie = [i for i in data["items"] if i["cve"] in ("U1", "U3")]
        self.assertEqual([i["id"] for i in tie], sorted(i["id"] for i in tie))         # 同優先序同日期:依 id,結果確定

    def test_sort_key_puts_unknown_priority_and_missing_date_last(self):
        odd = [{"id": "z", "priority": "P9", "date": ck.day(0)}, {"id": "y"}, {"id": "p3", "priority": "P3", "date": "bad"},
               {"id": "p0", "priority": "P0", "date": ck.day(0)}]
        self.assertEqual([i["id"] for i in sorted(odd, key=tracer._sort_key)], ["p0", "p3", "z", "y"])   # 未知優先序墊底;同為墊底時有日期的在前

    def test_deterministic(self):
        rows = [ck.row(f"C{i}", ck.day(-(i % 5)), "Known" if i % 3 == 0 else "Unknown") for i in range(30)]
        a, _ = self.build(*rows)
        b, _ = self.build(*reversed(rows))
        for data in (a, b):
            for h in data["health"]:
                h["ms"] = 0                       # 耗時是真實時鐘量到的,每次都不同;其餘內容必須完全一樣
        self.assertEqual(a, b)

    def test_failed_source_gives_empty_items_and_zero_total(self):
        run, items = tracer.run_kev(ck.fetcher({ck.OFFICIAL: ck.HTML, ck.MIRROR: ck.HTML}), NOW)
        data = tracer.build_latest(run, items, NOW)
        self.assertEqual((data["items"], data["kevCatalogTotal"], data["health"][0]["status"]), ([], 0, "error"))
        self.assertEqual(data["prioCounts"], {"P0": 0, "P1": 0, "P2": 0, "P3": 0})


class MainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name) / "data" / "latest.json"

    def run_main(self, fetch, extra=()):
        out, err = io.StringIO(), io.StringIO()
        code = tracer.main(["--out", str(self.out), *extra], fetch=fetch, now=NOW, stdout=out, stderr=err)
        return code, out.getvalue(), err.getvalue()

    def test_writes_latest_json_through_the_single_write_gate(self):
        with mock.patch.object(write_gate, "write_public_json", wraps=write_gate.write_public_json) as spy:
            code, out, err = self.run_main(good_fetch(ck.row("A", ck.day(-1)), ck.row("B", ck.day(-2), "Known")))
        self.assertEqual((code, err), (0, ""))
        spy.assert_called_once()
        self.assertEqual(Path(spy.call_args.args[0]), self.out)
        data = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual((data["schemaVersion"], len(data["items"]), data["prioCounts"]["P0"]), (1, 2, 1))
        self.assertIn("2 筆(目錄共 2 筆)", out)
        self.assertTrue(self.out.read_text(encoding="utf-8").endswith("\n"))

    def test_summary_distinguishes_kept_from_catalog_total(self):
        code, out, _ = self.run_main(good_fetch(ck.row("A", ck.day(-1)), ck.row("OLD", ck.day(-300)),
                                                ck.row("OLD2", ck.day(-301))))
        self.assertEqual(code, 0)
        self.assertIn("1 筆(目錄共 3 筆)", out)

    def test_note_is_reported_when_mirror_was_used(self):
        code, out, _ = self.run_main(ck.fetcher({ck.OFFICIAL: ck.HTML, ck.MIRROR: ck.catalog(ck.row("A", ck.day(-1)))}))
        self.assertEqual(code, 0)
        self.assertIn("改用備援", out)

    def test_source_failure_keeps_the_previous_file_and_exits_1(self):
        self.out.parent.mkdir(parents=True)
        self.out.write_text('{"previous": true}\n', encoding="utf-8")
        code, out, err = self.run_main(ck.fetcher({ck.OFFICIAL: ck.HTML, ck.MIRROR: ck.HTML}))
        self.assertEqual(code, 1)
        self.assertEqual(self.out.read_text(encoding="utf-8"), '{"previous": true}\n')
        self.assertIn("cisa_kev 失敗", err)
        self.assertIn("未覆寫", err)
        self.assertEqual(out, "")

    def test_source_failure_does_not_create_a_file(self):
        code, _, _ = self.run_main(ck.fetcher({ck.OFFICIAL: ck.HTML, ck.MIRROR: ck.HTML}))
        self.assertEqual(code, 1)
        self.assertFalse(self.out.exists())

    def test_dropped_items_make_the_command_fail(self):
        with mock.patch.object(write_gate, "write_public_json", return_value=write_gate.WriteReport(written=0, dropped=2)):
            code, out, err = self.run_main(good_fetch(ck.row("A", ck.day(-1))))
        self.assertEqual(code, 1)
        self.assertIn("2 個項目因遮蔽失敗被丟棄", err)
        self.assertEqual(out, "")

    def test_default_output_path_and_real_fetch_arguments(self):
        self.assertEqual(tracer.DEFAULT_OUT, "docs/data/latest.json")
        with mock.patch.object(http_fetch, "fetch", return_value="resp") as spy:
            self.assertEqual(tracer.real_fetch("https://x.example/a"), "resp")
        spy.assert_called_once_with("https://x.example/a", expect="json", timeout=30, retries=2, browser_retry=True)

    def test_default_now_is_the_real_clock(self):
        out, err = io.StringIO(), io.StringIO()
        rows = ck.catalog(ck.row("A", (datetime.now(UTC) - timedelta(days=1)).strftime("%Y-%m-%d")))
        code = tracer.main(["--out", str(self.out)], fetch=ck.fetcher({ck.OFFICIAL: rows}), stdout=out, stderr=err)
        self.assertEqual(code, 0)
        data = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertLess(abs(datetime.fromisoformat(data["generatedAt"]) - datetime.now(UTC)), timedelta(minutes=5))


class CommittedDataTest(unittest.TestCase):
    """倉庫內已提交的 docs/data/latest.json 必須自洽,日後手動產生的檔案若漂移,持續整合會擋下。"""

    @classmethod
    def setUpClass(cls):
        cls.path = ROOT / "docs" / "data" / "latest.json"
        cls.data = json.loads(cls.path.read_text(encoding="utf-8"))

    def test_contract_fields(self):
        d = self.data
        self.assertEqual(d["schemaVersion"], 1)
        # 快照記錄的是它被產生當時的規則版本;「輸出等於程式常數」由上面的產生端測試鎖住(AC-C04),
        # 這裡只要求格式合法,規則改版時才不必連動重產 docs/(那會觸發部署)。
        self.assertTrue(rules_table.valid_version(d["rulesVersion"]), d["rulesVersion"])
        self.assertEqual(d["timezone"], "Asia/Taipei")
        self.assertRegex(d["generatedAt"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00$")
        self.assertTrue(d["items"])

    def test_items_are_consistent_with_the_rule_table(self):
        ids = {r["id"] for r in rules_table.PRIORITY_RULES}
        for it in self.data["items"]:
            self.assertIn(it["priorityRule"], ids)
            bare = {k: v for k, v in it.items() if k not in ("priority", "priorityRule")}
            self.assertEqual(rules_table.apply_priority(bare), it, it["id"])
            self.assertEqual(it["kevRansom"], it["priorityRule"] == "R-KEV-RANSOM")
            self.assertEqual(it["id"], ck.make_id("kev", it["cve"]))
            self.assertEqual(it["sourceKey"], "cisa_kev")
            for name in cisa_kev.PENDING_FIELDS:
                self.assertNotIn(name, it)

    def test_counts_order_and_health_agree(self):
        d = self.data
        counts = {p: sum(1 for i in d["items"] if i["priority"] == p) for p in ("P0", "P1", "P2", "P3")}
        self.assertEqual(d["prioCounts"], counts)
        self.assertEqual(d["items"], sorted(d["items"], key=tracer._sort_key))
        self.assertEqual(len({i["id"] for i in d["items"]}), len(d["items"]))
        h = d["health"]
        self.assertEqual([x["key"] for x in h], ["cisa_kev"])
        self.assertEqual(h[0]["status"], "ok")
        self.assertEqual(h[0]["items"], len(d["items"]))
        self.assertEqual(h[0]["raw"], d["kevCatalogTotal"])
        self.assertGreaterEqual(d["kevCatalogTotal"], len(d["items"]))

    def test_items_are_inside_the_sixty_day_window_of_generated_at(self):
        generated = datetime.fromisoformat(self.data["generatedAt"])
        for it in self.data["items"]:
            added = datetime.fromisoformat(it["date"])
            self.assertGreaterEqual(added, generated - timedelta(days=cisa_kev.KEV_WINDOW_DAYS), it["id"])
            self.assertLessEqual(added, generated + timedelta(hours=1), it["id"])

    def test_file_is_the_canonical_write_gate_output(self):
        text = self.path.read_text(encoding="utf-8")
        self.assertEqual(text, json.dumps(self.data, ensure_ascii=False, indent=2) + "\n")

    def test_whole_docs_tree_passes_the_public_gate(self):
        findings = public_gate.check_public_tree(ROOT / "docs", [ROOT / "confirmations", ROOT / "state"])
        self.assertEqual([str(f) for f in findings], [])


if __name__ == "__main__":
    unittest.main()
