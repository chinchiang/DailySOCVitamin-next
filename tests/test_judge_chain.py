"""整串判定函式(SPEC §6.13 回放的基礎;M1 第 15 張)。

順序固定:`judge_tags` → `ConfirmationBook.apply` → `admiralty.rate` → `priority.judge_priority`
→ `sop.assign` → `assessment.assess`。期望值取自規格(附錄 E、§6.4~6.7),不從程式算。
"""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import confirmations as cf, judgment  # noqa: E402
from collector.judge_chain import judge_item  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

UTC = timezone.utc
CTX = judgment.JudgmentContext(Watchlist.load(), Ledger({}))
NOW = datetime(2026, 11, 2, 12, 0, tzinfo=UTC)
AT = "2026-08-11T09:00:00+08:00"
AT_UTC = datetime(2026, 8, 11, 1, 0, tzinfo=UTC).isoformat()
CONFIRM_ROW = {"match": {"company": "英業達", "group": "qilin"}, "status": "confirmed",
               "evidence_type": "VICTIM_STATEMENT", "evidence_urls": ["https://example.com/statement"],
               "confirmed_at": AT, "confirmed_by": "CSIRT-A1"}


def book(*rows):
    return cf.ConfirmationBook(cf.parse_confirmations({"schemaVersion": 1, "confirmations": list(rows)}, NOW), CTX)


def leak_claim(**extra):
    item = {"id": "leak-1", "title": "Inventec — claimed by qilin", "summary": "", "url": "https://example.com/leak-1",
            "assets": "",
            "tags": ["darkweb", "ransom", "leak"], "sourceKey": "ransomware_live", "victimName": "Inventec",
            "group": "qilin", "date": AT_UTC}
    item.update(extra)
    return item


def ioc_card(**extra):
    item = {"id": "ioc-1", "title": "ThreatFox IOC summary", "summary": "Daily summary of indicators",
            "url": "https://example.com/a", "assets": "", "tags": ["ioc", "summary"], "sourceKey": "threatfox",
            "tier": 4, "date": AT_UTC, "iocStats": {"total": 10, "byType": {}, "c2HighConfidence": 3}}
    item.update(extra)
    return item


class JudgeItemTest(unittest.TestCase):
    def test_confirmed_leak_claim_flows_through_every_step(self):
        out = judge_item(leak_claim(), CTX, {}, book(CONFIRM_ROW))
        self.assertTrue(out["independentConfirmation"])                         # 確認清單先套用
        self.assertEqual((out["admiralty"], out["confidence"]), ("D1", "confirmed"))    # 評鑑看到確認:darkweb ∧ 獨立確認 → 1
        self.assertEqual((out["priority"], out["priorityRule"]), ("P0", "R-WATCH-RANSOM-CONFIRMED"))
        self.assertEqual((out["action"], out["owner"], out["sla"]), ("T-05", "CSIRT", "24h"))
        self.assertEqual(out["assessment"]["action"], "建議立即告警")             # 評估看到 P0

    def test_same_claim_without_confirmation_is_verify_only(self):
        out = judge_item(leak_claim(), CTX, {}, book())
        self.assertFalse(out["independentConfirmation"])
        self.assertEqual((out["priority"], out["priorityRule"]), ("P1", "R-COMPANY-VERIFY"))
        self.assertEqual((out["action"], out["owner"], out["sla"]), ("T-05-VERIFY", "CSIRT / CTI 分析師", "2h 複查"))
        self.assertEqual(out["assessment"]["action"], "2h 內複查(不得宣告遭入侵)")

    def test_an_archived_darkweb_record_keeps_its_stored_attribution_when_asked(self):   # §7.2、決議 N-7;M2 第 06 張 R6
        masked = leak_claim(victimName="[受害者 已遮蔽#abc123]", title="[受害者 已遮蔽#abc123] — claimed by qilin",
                            tags=["darkweb", "ransom", "leak"], sourceTags=["darkweb", "ransom", "leak"],
                            matchedCompanies=[{"sector": "big5", "id": "inventec", "zh": "英業達", "en": "Inventec"}],
                            sectors=["big5"])
        self.assertEqual(judge_item(masked, CTX, {}, book())["matchedCompanies"], [], "前提:遮罩後的名稱比對不到名單")
        out = judge_item(masked, CTX, {}, book(), keep_attribution=True)
        self.assertEqual(([c["id"] for c in out["matchedCompanies"]], out["sectors"]), (["inventec"], ["big5"]))
        self.assertIn("taiwan", out["tags"])                                     # 監控名單公司 → 臺灣相關
        self.assertEqual((out["priority"], out["priorityRule"]), ("P1", "R-COMPANY-VERIFY"))

    def test_ioc_card_gets_the_assigned_actions(self):
        out = judge_item(ioc_card(), CTX, {}, book())
        self.assertEqual((out["action"], out["owner"], out["sla"]), ("T-06", "SOC L2(Detection Queue)", "24h"))
        self.assertEqual(out["assessment"]["action"], "建議納入日報")             # 決議 V-1:T-06 例外列

    def test_source_status_reaches_the_assessment(self):
        ok = judge_item(ioc_card(), CTX, {"threatfox": "ok"}, book())
        down = judge_item(ioc_card(), CTX, {"threatfox": "error"}, book())
        self.assertEqual((ok["assessment"]["srcHealth"], down["assessment"]["srcHealth"]), ("OK", "Error"))

    def test_input_is_not_modified(self):
        item = leak_claim()
        before = repr(item)
        judge_item(item, CTX, {}, book(CONFIRM_ROW))
        self.assertEqual(repr(item), before)


if __name__ == "__main__":
    unittest.main()
