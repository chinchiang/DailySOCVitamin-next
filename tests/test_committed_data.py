"""倉庫內已提交的公開資料 `docs/data/` 的契約(SPEC §5.2 的 `corroboration`、§5.3~5.5、AC-C04、INV-30、§10.1 檢查 2;第 24 張)。

第 24 張起,`docs/data/latest.json` 由排程收集經資料 PR 寫入,每一個資料 PR 的驗證都會對**新資料**跑本檔。
所以這裡只檢查「不論哪一輪的真實產出都必須成立」的契約;同一份契約也對第 06 張追蹤彈的舊快照成立,
本檔合併時不必連動重產 `docs/`(那會觸發部署)。`contract_violations()` 也由 test_pipeline 對主流程
寫出的檔案呼叫,確保兩邊用的是同一份契約。排序與各欄位的判定細節由 test_pipeline 與判定層測試負責。
"""
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import cisa_kev, dates, pipeline, public_gate, rules_table, source_contract  # noqa: E402
from collector.ids import make_id  # noqa: E402

DATA = ROOT / "docs" / "data"
PRIORITIES = ("P0", "P1", "P2", "P3")
TOP_LEVEL = {"schemaVersion", "generatedAt", "timezone", "rulesVersion", "kevCatalogTotal", "prioCounts", "items",
             "health"}
ITEM_FIELDS = {"id", "date", "title", "url", "tier", "sourceKey", "sources", "tags", "priority", "priorityRule"}
_FAR_FUTURE = datetime(2100, 1, 1, tzinfo=timezone.utc)


def contract_violations(latest, latest_text, run_status=None):
    """`latest.json`(已解析的內容與原文)與可選的 `run-status.json` → 違反契約之處的清單;空清單代表通過。"""
    v = []
    missing = TOP_LEVEL - set(latest)
    if missing:
        return [f"latest.json 缺頂層欄位 {sorted(missing)}"]
    if latest["schemaVersion"] != 1:
        v.append("schemaVersion 必須是 1")
    # 快照記錄的是它被產生當時的規則版本;「輸出等於程式常數」由 test_pipeline 鎖住(AC-C04)
    if not rules_table.valid_version(latest["rulesVersion"]):
        v.append(f"rulesVersion 格式不合法:{latest['rulesVersion']!r}")
    if latest["timezone"] != "Asia/Taipei":
        v.append("timezone 必須是 Asia/Taipei")
    try:
        generated = datetime.fromisoformat(latest["generatedAt"])
        if generated.utcoffset() != timedelta(hours=8) or generated.microsecond:
            v.append("generatedAt 必須是到秒、+08:00 的時間")
    except (TypeError, ValueError):
        return v + ["generatedAt 無法解析"]
    items = latest["items"]
    if not items:
        v.append("items 不得為空")
    rule_ids = {r["id"] for r in rules_table.PRIORITY_RULES}
    if len({i.get("id") for i in items}) != len(items):
        v.append("項目 id 重複")
    for it in items:
        ident = it.get("id")
        if not ITEM_FIELDS <= set(it):
            v.append(f"{ident}:缺欄位 {sorted(ITEM_FIELDS - set(it))}")
            continue
        if it["priority"] not in PRIORITIES or it["priorityRule"] not in rule_ids:
            v.append(f"{ident}:未知的優先序或規則代號")
        corr = it.get("corroboration")
        if type(corr) is not int or corr < 1:              # 不用 isinstance:bool 是 int 的子類別
            v.append(f"{ident}:corroboration 必須是 ≥1 的整數(§5.2),實際 {corr!r}")
        if dates.parse_date(it["date"], now=_FAR_FUTURE) is None:
            v.append(f"{ident}:日期無法解析")
        if it["sourceKey"] == "cisa_kev":
            if it["id"] != make_id("kev", it.get("cve")):
                v.append(f"{ident}:KEV 項目 id 與 CVE 不符")
            if it.get("kevRansom") != (it["priorityRule"] == "R-KEV-RANSOM"):
                v.append(f"{ident}:kevRansom 與規則代號不一致")
            added = datetime.fromisoformat(it["date"])
            if not generated - timedelta(days=cisa_kev.KEV_WINDOW_DAYS) <= added <= generated + timedelta(hours=1):
                v.append(f"{ident}:KEV 項目不在 {cisa_kev.KEV_WINDOW_DAYS} 天視窗內")
    counts = {p: sum(1 for i in items if i.get("priority") == p) for p in PRIORITIES}
    if latest["prioCounts"] != counts:
        v.append(f"prioCounts {latest['prioCounts']} 與項目實際筆數 {counts} 不符")
    if sum(1 for i in items if "darkweb" in (i.get("tags") or [])) > pipeline.DARKWEB_LIMIT:
        v.append(f"暗網項目超過上限 {pipeline.DARKWEB_LIMIT} 筆")
    health = latest["health"]
    keys = [h.get("key") for h in health]
    if len(set(keys)) != len(keys):
        v.append("健康列的 key 重複")
    v += [f"健康列 {h.get('key')} 的狀態 {h.get('status')!r} 不在 {source_contract.STATUSES}"
          for h in health if h.get("status") not in source_contract.STATUSES]
    kev = next((h for h in health if h.get("key") == "cisa_kev"), None)
    if kev is None:
        v.append("健康列缺 cisa_kev")
    elif kev["status"] == "ok" and kev["raw"] != latest["kevCatalogTotal"]:
        v.append("kevCatalogTotal 與 cisa_kev 健康列的 raw 不符")
    if latest["kevCatalogTotal"] < sum(1 for i in items if i.get("sourceKey") == "cisa_kev"):
        v.append("kevCatalogTotal 小於 KEV 項目數")
    if latest_text != json.dumps(latest, ensure_ascii=False, indent=2) + "\n":
        v.append("latest.json 不是寫檔出口的標準格式")
    if run_status is not None:
        if run_status.get("generatedAt") != latest["generatedAt"]:
            v.append("run-status.json 的 generatedAt 必須等於 latest.json(INV-30)")
        extra = set(run_status) - public_gate.RUN_STATUS_KEYS
        if extra:
            v.append(f"run-status.json 有白名單外的鍵 {sorted(extra)}(§10.1 檢查 2)")
    return v


class CommittedDataTest(unittest.TestCase):
    def test_the_committed_data_satisfies_the_contract(self):
        text = (DATA / "latest.json").read_text(encoding="utf-8")
        status_path = DATA / "run-status.json"
        status = json.loads(status_path.read_text(encoding="utf-8")) if status_path.exists() else None
        self.assertEqual(contract_violations(json.loads(text), text, status), [])


class ContractCatchesViolationsTest(unittest.TestCase):
    """把真實快照逐項改壞,契約都要抓到(否則上一項永遠綠燈)。"""

    def setUp(self):
        self.text = (DATA / "latest.json").read_text(encoding="utf-8")
        self.good = json.loads(self.text)

    def caught(self, data, expect, run_status=None):
        text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        found = contract_violations(data, text, run_status)
        self.assertTrue(any(expect in f for f in found), f"{expect!r} 沒被抓到:{found}")

    def fresh(self):
        return json.loads(self.text)

    def test_counts_ids_rules_and_cap(self):
        d = self.fresh(); d["prioCounts"]["P1"] += 1; self.caught(d, "prioCounts")
        d = self.fresh(); d["items"].append(dict(d["items"][0])); self.caught(d, "項目 id 重複")
        d = self.fresh(); d["items"][0]["priorityRule"] = "R-NOPE"; self.caught(d, "未知的優先序或規則代號")
        d = self.fresh()
        d["items"] += [dict(d["items"][0], id=f"dw{n}", tags=["darkweb"], sourceKey="ransomlook")
                       for n in range(pipeline.DARKWEB_LIMIT + 1)]
        self.caught(d, "暗網項目超過上限")

    def test_corroboration_must_be_an_integer_of_at_least_one(self):   # 第 29 張、§5.2
        d = self.fresh(); del d["items"][0]["corroboration"]; self.caught(d, "corroboration 必須是")
        for bad in (0, -1, "2", 1.0, True, None):
            d = self.fresh(); d["items"][0]["corroboration"] = bad
            with self.subTest(bad=bad):
                self.caught(d, "corroboration 必須是")

    def test_formats_and_health(self):
        d = self.fresh(); d["generatedAt"] = "2026-11-11T00:00:00+00:00"; self.caught(d, "generatedAt 必須是")
        d = self.fresh(); d["rulesVersion"] = "v1"; self.caught(d, "rulesVersion 格式不合法")
        d = self.fresh(); d["health"].append(dict(d["health"][0])); self.caught(d, "健康列的 key 重複")
        d = self.fresh(); d["health"][0]["status"] = "fine"; self.caught(d, "不在")

    def test_canonical_text_and_run_status(self):
        found = contract_violations(self.good, self.text.replace("\n", "\r\n"))
        self.assertTrue(any("標準格式" in f for f in found), found)
        status = {"generatedAt": self.good["generatedAt"]}
        self.caught(self.fresh(), "INV-30", dict(status, generatedAt="2026-01-01T00:00:00+08:00"))
        self.caught(self.fresh(), "白名單外的鍵", dict(status, extra=1))


if __name__ == "__main__":
    unittest.main()
