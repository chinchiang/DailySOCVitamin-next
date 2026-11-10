"""倉庫內已提交的 docs/data/latest.json 的一致性(SPEC §5.3、AC-C04;追蹤彈快照)。"""
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from collector import cisa_kev, dates, public_gate, rules_table  # noqa: E402
import test_cisa_kev as ck  # noqa: E402

PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}


def _tracer_sort_key(item):
    """追蹤彈的排序(優先序、日期新→舊、id);主流程的排序規則見 `pipeline.order_items`。"""
    d = dates.parse_date(item.get("date"), now=datetime(2100, 1, 1, tzinfo=timezone.utc))
    return (PRIORITY_ORDER.get(item.get("priority"), 9), -d.timestamp() if d else 0.0, item.get("id", ""))


class CommittedDataTest(unittest.TestCase):
    """倉庫內已提交的 docs/data/latest.json 必須自洽,日後手動產生的檔案若漂移,持續整合會擋下。

    目前提交的快照是第 06 張追蹤彈(只有 KEV)產生的;第 20 張的主流程(`collector.pipeline`)取代追蹤彈,
    但不重產 `docs/`(會觸發部署)。第 23、24 張改由主流程產生快照時,本檔要改為主流程的契約。"""

    @classmethod
    def setUpClass(cls):
        cls.path = ROOT / "docs" / "data" / "latest.json"
        cls.data = json.loads(cls.path.read_text(encoding="utf-8"))

    def test_contract_fields(self):
        d = self.data
        self.assertEqual(d["schemaVersion"], 1)
        # 快照記錄的是它被產生當時的規則版本;「輸出等於程式常數」由 test_pipeline 鎖住(AC-C04),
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
                if name not in ("priority", "priorityRule"):              # 追蹤彈當時由收集器直接設定
                    self.assertNotIn(name, it)

    def test_counts_order_and_health_agree(self):
        d = self.data
        counts = {p: sum(1 for i in d["items"] if i["priority"] == p) for p in ("P0", "P1", "P2", "P3")}
        self.assertEqual(d["prioCounts"], counts)
        self.assertEqual(d["items"], sorted(d["items"], key=_tracer_sort_key))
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
