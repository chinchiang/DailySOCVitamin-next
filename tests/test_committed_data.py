"""倉庫內已提交的公開資料 `docs/data/` 的契約(SPEC §5.2 的 `corroboration`、§5.3~5.5、AC-C04、INV-30、§10.1 檢查 2;第 24 張)。

第 24 張起,`docs/data/latest.json` 由排程收集經資料 PR 寫入,每一個資料 PR 的驗證都會對**新資料**跑本檔。
所以這裡只檢查「不論哪一輪的真實產出都必須成立」的契約;同一份契約也對第 06 張追蹤彈的舊快照成立,
本檔合併時不必連動重產 `docs/`(那會觸發部署)。`contract_violations()` 也由 test_pipeline 對主流程
寫出的檔案呼叫,確保兩邊用的是同一份契約。排序與各欄位的判定細節由 test_pipeline 與判定層測試負責。
"""
import json
import re
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import cisa_kev, dates, pipeline, public_gate, rules_table, source_contract  # noqa: E402
from collector.ids import make_id  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

DATA = ROOT / "docs" / "data"
PRIORITIES = ("P0", "P1", "P2", "P3")
TOP_LEVEL = {"schemaVersion", "generatedAt", "timezone", "rulesVersion", "kevCatalogTotal", "prioCounts", "items",
             "health"}
ITEM_FIELDS = {"id", "date", "title", "url", "tier", "sourceKey", "sources", "tags", "priority", "priorityRule"}
_FAR_FUTURE = datetime(2100, 1, 1, tzinfo=timezone.utc)
TRANSITION_KEYS = {"fromPriority", "toPriority", "fromConfidence", "toConfidence", "changedAt"}


TREND_DAYS = 30                                                                    # §6.8「今天往回 29 天,共 30 天」


def _trend_violations(latest, generated):
    """§5.3 `trend`:天數非空時,必須是 KPI 窗口的 30 個連續臺北日、序列與 `kpis` 同鍵且加總相等(AC-K07)。
    天數為空是 M2 第 08 張之前的資料,不檢查。"""
    trend = latest.get("trend")
    if not isinstance(trend, dict) or not trend.get("days"):
        return []
    days, series, kpis = trend["days"], trend.get("series"), latest.get("kpis") or {}
    try:
        parsed = [date.fromisoformat(d) for d in days]
    except (TypeError, ValueError):
        return ["trend.days 必須是 YYYY-MM-DD 日期"]
    want = [generated.date() - timedelta(days=n) for n in range(TREND_DAYS - 1, -1, -1)]
    if parsed != want:
        return [f"trend.days 必須是到 generatedAt 當天為止的 {TREND_DAYS} 個連續臺北日"]
    if not isinstance(series, dict) or set(series) != set(kpis):
        return ["trend.series 的鍵必須等於 kpis 的鍵"]
    bad = [k for k, s in series.items()
           if not isinstance(s, list) or len(s) != TREND_DAYS or not all(type(n) is int and n >= 0 for n in s)]
    if bad:
        return [f"trend.series 的 {sorted(bad)} 必須是 {TREND_DAYS} 個 ≥0 的整數"]
    off = sorted(k for k, s in series.items() if sum(s) != kpis.get(k))
    return [f"trend.series 的 {off} 加總不等於 kpis(AC-K07)"] if off else []


def _transition_violations(ident, it):
    """§6.9 的三個欄位:有就要合法(M2 第 05 張之前提交的快照沒有這三欄)。"""
    table = rules_table.TRANSITION
    v = []
    if "transitionStatus" in it and it["transitionStatus"] not in table["status"].values():
        v.append(f"{ident}:transitionStatus {it['transitionStatus']!r} 不在 §6.9 的狀態裡")
    if "transition" in it:
        tr = it["transition"]
        if not isinstance(tr, dict) or set(tr) != TRANSITION_KEYS:
            return v + [f"{ident}:transition 必須是含 {sorted(TRANSITION_KEYS)} 的物件"]
        if (tr["toPriority"], tr["toConfidence"]) != (it["priority"], it.get("confidence")):
            v.append(f"{ident}:transition 的 to 與本輪的優先序或信心不符")
        if tr["fromPriority"] not in (None, *table["priorityRank"]) or tr["fromConfidence"] not in (None, *table["confidenceRank"]):
            v.append(f"{ident}:transition 的 from 不是 None 或合法值")
        if not isinstance(tr["changedAt"], str) or dates.parse_date(tr["changedAt"], now=_FAR_FUTURE) is None:
            v.append(f"{ident}:transition.changedAt 無法解析")
    if "isNew" in it:
        if type(it["isNew"]) is not bool:
            v.append(f"{ident}:isNew 必須是布林")
        elif it["isNew"] and it.get("transitionStatus") != table["status"]["noPrevious"]:
            v.append(f"{ident}:isNew 為真時 transitionStatus 必須是 NEW(兩者都表示沒有比較基準)")
    return v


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
        v += _transition_violations(ident, it)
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
    if "kpis" in latest:                                               # §5.3、§6.8(M2 第 07 張)
        keys = {"ransomLeak", "unverified"} | {m.get("kpiKey") for m in latest.get("watchlistMeta") or []}
        kpis = latest["kpis"]
        if not isinstance(kpis, dict) or set(kpis) != keys or not all(type(n) is int and n >= 0 for n in kpis.values()):
            v.append(f"kpis 必須是 {sorted(keys)} 各一個 ≥0 的整數,實際 {kpis!r}")
    v += _trend_violations(latest, generated)
    fresh = [i for i in items if i.get("isNew") is True]
    new_counts = {"P0": sum(1 for i in fresh if i.get("priority") == "P0"),
                  "P1": sum(1 for i in fresh if i.get("priority") == "P1"), "total": len(fresh)}
    if "newCounts" in latest and latest["newCounts"] != new_counts:
        v.append(f"newCounts {latest['newCounts']} 與項目的 isNew 筆數 {new_counts} 不符(§6.9)")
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


ARCHIVE_FIELDS = {"id", "date", "sources", "corroboration", "firstSeen", "lastSeen"}


def _archive_record_violations(month, key, rec):
    if not isinstance(rec, dict):
        return [f"封存 {month} {key}:紀錄不是物件"]
    if rec.get("id") != key:
        return [f"封存 {month} {key}:鍵與 id 不符"]
    if not ARCHIVE_FIELDS <= set(rec):
        return [f"封存 {month} {key}:缺欄位 {sorted(ARCHIVE_FIELDS - set(rec))}"]
    v = []
    corr = rec["corroboration"]
    if type(corr) is not int or corr < 1:                  # 不用 isinstance:bool 是 int 的子類別
        v.append(f"封存 {month} {key}:corroboration 必須是 ≥1 的整數(§5.2),實際 {corr!r}")
    if not isinstance(rec["date"], str) or dates.parse_date(rec["date"], now=_FAR_FUTURE) is None:
        v.append(f"封存 {month} {key}:日期無法解析")
    try:
        first, last = datetime.fromisoformat(rec["firstSeen"]), datetime.fromisoformat(rec["lastSeen"])
    except (TypeError, ValueError):
        return v + [f"封存 {month} {key}:firstSeen、lastSeen 必須是 ISO 8601 時間字串"]
    if first > last:
        v.append(f"封存 {month} {key}:firstSeen 晚於 lastSeen")
    return v


def archive_violations(docs):
    """`docs/data/archive/` 的各月封存 → 違反契約之處的清單;空清單代表通過(月封存:`{"items": {id: 紀錄}}`)。"""
    v, counts, files = [], {}, []
    folder = Path(docs) / "data" / "archive"
    for path in sorted(folder.glob("*.json")):
        if path.name == "index.json":
            continue
        month = path.stem
        files.append(month)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            v.append(f"封存 {month}:JSON 無法解析")
            continue
        if not isinstance(data, dict) or not isinstance(data.get("items"), dict):
            v.append(f"封存 {month}:格式必須是 {{\"items\": {{id: 紀錄}}}}")
            continue
        counts[month] = len(data["items"])
        for key, rec in data["items"].items():
            v += _archive_record_violations(month, key, rec)
    index_path = folder / "index.json"
    if files or index_path.exists():
        v += _index_violations(index_path, files, counts)
    return v


def _index_violations(path, files, counts):
    """索引(§7.2 `{months:[{month,count}], updatedAt}`)必須列出每個月份檔(由舊到新)且筆數相符。"""
    try:
        index = json.loads(path.read_text(encoding="utf-8"))
        listed = [(m["month"], m["count"]) for m in index["months"]]
    except (OSError, ValueError, TypeError, KeyError):
        return ["封存索引不存在或格式錯誤(要有 {months:[{month,count}], updatedAt})"]
    v = []
    if [m for m, _ in listed] != files:
        v.append(f"封存索引的月份清單 {[m for m, _ in listed]} 與月份檔 {files} 不符")
    v += [f"封存索引 {m} 的筆數 {n} 與檔案的 {counts[m]} 筆不符" for m, n in listed if m in counts and n != counts[m]]
    try:
        datetime.fromisoformat(index["updatedAt"])
    except (KeyError, TypeError, ValueError):
        v.append("封存索引的 updatedAt 必須是 ISO 8601 時間字串")
    return v


RUN_FIELDS = {"ts", "kpis", "newCounts", "prioCounts", "confCounts", "ok", "total"}   # §5.7 runs[](決議 H3)
RUNS_KEEP = 180                                                                    # §5.1:輪次 180 筆(規格字面值)
RUNS_SUMMARY = 12                                                                  # §5.3、附錄 B:runsSummary 12 輪


def _is_time(value):
    try:
        datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return False
    return True


EVENT_FIELDS = {"date", "kinds", "title", "priority", "companies"}                 # §5.7;`group` 只在未核實宣稱
EVENT_TITLE_LIMIT = 120                                                            # §5.7「前 120 字」


def _event_problems(event):
    """§5.7 的事件紀錄形狀;類別必須是 `ransomLeak`、`unverified` 或名單群組的 `kpiKey`。"""
    if not isinstance(event, dict):
        return ["不是物件"]
    claim = event.get("kinds") == ["unverified"]
    want = EVENT_FIELDS | ({"group"} if claim else set())
    if set(event) != want:
        return [f"欄位必須是 {sorted(want)}"]
    keys = {"ransomLeak", "unverified"} | {g["kpiKey"] for g in Watchlist.load().meta}
    p = []
    if not isinstance(event["date"], str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", event["date"]):
        p.append("date 必須是 YYYY-MM-DD")
    if not isinstance(event["kinds"], list) or not event["kinds"] or not set(event["kinds"]) <= keys:
        p.append(f"kinds 必須是 {sorted(keys)} 的非空子集")
    if not isinstance(event["title"], str) or len(event["title"]) > EVENT_TITLE_LIMIT:
        p.append(f"title 必須是至多 {EVENT_TITLE_LIMIT} 字的字串")
    if event["priority"] not in PRIORITIES:
        p.append("priority 不是 P0～P3")
    if not isinstance(event["companies"], list) or not all(isinstance(c, str) for c in event["companies"]):
        p.append("companies 必須是字串清單")
    if claim and not isinstance(event["group"], str):
        p.append("group 必須是字串")
    return p


def history_violations(docs, latest=None):
    """`docs/data/history.json` → 違反契約之處的清單;空清單代表通過。還沒有歷史檔時通過(M2 第 04 張之前)。

    給了同輪的 `latest`(已解析的 `latest.json`)時另做交叉檢查:`runsSummary` 是歷史最後 12 輪、最後一輪就是這一輪;
    還沒有歷史檔時 `runsSummary` 必須是空清單。"""
    path = Path(docs) / "data" / "history.json"
    if not path.exists():
        if latest is not None and latest.get("runsSummary") != []:
            return ["沒有歷史檔時 latest.json 的 runsSummary 必須是空清單"]
        return []
    try:
        hist = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return ["歷史檔 JSON 無法解析"]
    if not isinstance(hist, dict):
        return ["歷史檔的頂層必須是物件"]
    v = []
    if hist.get("schemaVersion") != 1:
        v.append(f"歷史檔的 schemaVersion 必須是 1,實際 {hist.get('schemaVersion')!r}")
    runs = hist.get("runs")
    if not isinstance(runs, list):
        v.append("歷史檔的 runs 必須是清單")
        runs = []
    if len(runs) > RUNS_KEEP:
        v.append(f"歷史檔的 runs 有 {len(runs)} 筆,超過 {RUNS_KEEP} 筆")
    for n, run in enumerate(runs):
        if not isinstance(run, dict):
            v.append(f"歷史檔 runs[{n}] 不是物件")
        elif not RUN_FIELDS <= set(run):
            v.append(f"歷史檔 runs[{n}] 缺欄位 {sorted(RUN_FIELDS - set(run))}")
        elif not _is_time(run["ts"]):
            v.append(f"歷史檔 runs[{n}] 的 ts 必須是 ISO 8601 時間字串")
    if not isinstance(hist.get("events"), dict):
        v.append("歷史檔的 events 必須是物件")
    else:
        v += [f"歷史檔 events[{k}]:{p}" for k, e in hist["events"].items() for p in _event_problems(e)]
    for key in ("sourceLastKept", "sourceFirstSeen"):
        times = hist.get(key)
        if not isinstance(times, dict) or not all(isinstance(k, str) and _is_time(t) for k, t in times.items()):
            v.append(f"歷史檔的 {key} 必須是 {{來源: ISO 8601 時間字串}}")
    if latest is not None:
        if latest.get("runsSummary") != runs[-RUNS_SUMMARY:]:
            v.append(f"latest.json 的 runsSummary 必須是歷史檔最後 {RUNS_SUMMARY} 輪")
        if not runs or not isinstance(runs[-1], dict) or runs[-1].get("ts") != latest.get("generatedAt"):
            v.append("歷史檔最後一輪的 ts 必須等於 latest.json 的 generatedAt(同一輪寫出)")
    return v


class CommittedDataTest(unittest.TestCase):
    def test_cross_file_statistics(self):
        from collector.statistics_check import violations
        snapshots = [json.loads((DATA / name).read_text(encoding="utf-8"))
                     for name in ("latest.json", "history.json", "run-status.json")]
        self.assertEqual(violations(*snapshots), [])


    def test_the_committed_data_satisfies_the_contract(self):
        text = (DATA / "latest.json").read_text(encoding="utf-8")
        status_path = DATA / "run-status.json"
        status = json.loads(status_path.read_text(encoding="utf-8")) if status_path.exists() else None
        self.assertEqual(contract_violations(json.loads(text), text, status), [])

    def test_the_committed_archive_satisfies_the_contract(self):   # M2 第 03 張;還沒有封存時為空清單
        self.assertEqual(archive_violations(ROOT / "docs"), [])

    def test_the_committed_history_satisfies_the_contract(self):   # M2 第 04 張;還沒有歷史檔時只看 runsSummary 是空的
        latest = json.loads((DATA / "latest.json").read_text(encoding="utf-8"))
        self.assertEqual(history_violations(ROOT / "docs", latest), [])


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


    def with_transitions(self):
        """快照的每一筆補上合法的升降級欄位(已提交的快照在 M2 第 05 張之前沒有這三欄),第一筆標 NEW。"""
        d = self.fresh()
        for n, it in enumerate(d["items"]):
            fresh = n == 0
            it["transitionStatus"] = "NEW" if fresh else "ONGOING"
            it["transition"] = {"fromPriority": None if fresh else it["priority"], "toPriority": it["priority"],
                                "fromConfidence": None if fresh else it["confidence"], "toConfidence": it["confidence"],
                                "changedAt": "2026-11-19T09:00:00+08:00"}
            it["isNew"] = fresh
        first = d["items"][0]["priority"]
        d["newCounts"] = {"P0": int(first == "P0"), "P1": int(first == "P1"), "total": 1}
        return d

    @staticmethod
    def counts_with(d):
        fresh = [i for i in d["items"] if i.get("isNew") is True]
        return {"P0": sum(i["priority"] == "P0" for i in fresh), "P1": sum(i["priority"] == "P1" for i in fresh),
                "total": len(fresh)}

    def test_transition_fields_when_present_must_be_well_formed(self):   # §6.9、§5.2;M2 第 05 張
        good = self.with_transitions()
        text = json.dumps(good, ensure_ascii=False, indent=2) + "\n"
        self.assertEqual(contract_violations(good, text), [])
        tr1 = lambda d: d["items"][1]["transition"]                  # noqa: E731
        for label, damage, expect in [
            ("未知狀態", lambda d: d["items"][1].__setitem__("transitionStatus", "UP"), "transitionStatus 'UP' 不在"),
            ("transition 不是物件", lambda d: d["items"][1].__setitem__("transition", "x"), "transition 必須是"),
            ("transition 少鍵", lambda d: tr1(d).pop("changedAt"), "transition 必須是"),
            ("transition 多鍵", lambda d: tr1(d).__setitem__("note", "x"), "transition 必須是"),
            ("to 優先序與本輪不符", lambda d: tr1(d).__setitem__("toPriority", "P9"), "to 與本輪"),
            ("to 信心與本輪不符", lambda d: tr1(d).__setitem__("toConfidence", "rumour"), "to 與本輪"),
            ("from 優先序不是列舉值", lambda d: tr1(d).__setitem__("fromPriority", "P9"), "from 不是"),
            ("from 信心不是列舉值", lambda d: tr1(d).__setitem__("fromConfidence", "rumour"), "from 不是"),
            ("changedAt 無法解析", lambda d: tr1(d).__setitem__("changedAt", "昨天"), "changedAt 無法解析"),
            ("isNew 不是布林", lambda d: d["items"][1].__setitem__("isNew", 1), "isNew 必須是布林"),
            ("isNew 卻有基準", lambda d: (d["items"][1].__setitem__("isNew", True),
                                        d["newCounts"].update(self.counts_with(d))), "isNew 為真時"),
            ("newCounts 不符", lambda d: d["newCounts"].__setitem__("total", 2), "newCounts"),
        ]:
            with self.subTest(label):
                d = self.with_transitions()
                damage(d)
                text = json.dumps(d, ensure_ascii=False, indent=2) + "\n"
                found = contract_violations(d, text)
                self.assertEqual(len(found), 1, found)            # 恰好抓到這一項,不是碰巧被別的檢查抓到
                self.assertIn(expect, found[0])

    def test_kpis_must_be_the_kpi_keys_with_non_negative_integers(self):   # §5.3、§6.8;M2 第 07 張
        for label, damage in [("少一個鍵", lambda k: k.pop("ems")), ("多一個鍵", lambda k: k.__setitem__("x", 0)),
                              ("負數", lambda k: k.__setitem__("big5", -1)), ("布林", lambda k: k.__setitem__("big5", True)),
                              ("字串", lambda k: k.__setitem__("big5", "1"))]:
            with self.subTest(label):
                d = self.fresh(); damage(d["kpis"]); self.caught(d, "kpis")

    def with_trend(self):
        """快照補上合法的走勢:30 個連續臺北日、最後一天是 generatedAt 當天,各 KPI 的件數都記在最後一天。"""
        d = self.fresh()
        last = datetime.fromisoformat(d["generatedAt"]).date()
        d["trend"] = {"days": [(last - timedelta(days=n)).isoformat() for n in range(29, -1, -1)],
                      "series": {k: [0] * 29 + [v] for k, v in d["kpis"].items()}}
        return d

    def test_a_trend_when_present_must_be_thirty_days_matching_the_kpis(self):   # §5.3、AC-K07;M2 第 08 張
        good = self.with_trend()
        self.assertEqual(contract_violations(good, json.dumps(good, ensure_ascii=False, indent=2) + "\n"), [])
        key = next(iter(good["kpis"]))
        for label, damage, expect in [
            ("少一天", lambda d: (d["trend"]["days"].pop(0), [s.pop(0) for s in d["trend"]["series"].values()]), "trend.days"),
            ("日期不連續", lambda d: d["trend"]["days"].__setitem__(5, d["trend"]["days"][4]), "trend.days"),
            ("最後一天不是本輪", lambda d: d["trend"].__setitem__("days", [
                (datetime.fromisoformat(x) - timedelta(days=1)).date().isoformat() for x in d["trend"]["days"]]), "trend.days"),
            ("序列的鍵不同", lambda d: d["trend"]["series"].pop(key), "鍵必須等於"),
            ("序列長度不同", lambda d: d["trend"]["series"][key].pop(0), "≥0 的整數"),
            ("負數", lambda d: d["trend"]["series"][key].__setitem__(0, -1), "≥0 的整數"),
            ("布林", lambda d: d["trend"]["series"][key].__setitem__(0, True), "≥0 的整數"),
            ("總和不等於 KPI", lambda d: d["trend"]["series"][key].__setitem__(0, 1), "AC-K07"),
        ]:
            with self.subTest(label):
                d = self.with_trend()
                damage(d)
                found = contract_violations(d, json.dumps(d, ensure_ascii=False, indent=2) + "\n")
                self.assertEqual(len(found), 1, found)
                self.assertIn(expect, found[0])

    def test_an_empty_trend_is_accepted_before_the_first_round_with_trends(self):   # 合併後、第一份資料 PR 之前
        d = self.fresh(); d["trend"] = {"days": [], "series": {k: [] for k in d["kpis"]}}
        self.assertEqual(contract_violations(d, json.dumps(d, ensure_ascii=False, indent=2) + "\n"), [])

    def test_without_new_items_new_counts_must_be_zero(self):   # 合併後、第一份資料 PR 之前的 main
        d = self.fresh(); d["newCounts"] = {"P0": 0, "P1": 1, "total": 1}; self.caught(d, "newCounts")


class ArchiveContractCatchesViolationsTest(unittest.TestCase):
    """月封存的契約(§5.1、§5.2 `firstSeen`/`lastSeen`、§7.2;M2 第 03 張):好的月份通過,逐項改壞都要抓到。"""

    GOOD = {"id": "a", "date": "2026-11-09T08:00:00+08:00", "sources": [{"name": "s", "url": "https://example.com/a"}],
            "corroboration": 1, "firstSeen": "2026-11-09T12:00:00+08:00", "lastSeen": "2026-11-10T12:00:00+08:00"}

    def setUp(self):
        self.docs = Path(tempfile.mkdtemp()) / "docs"
        self.addCleanup(shutil.rmtree, self.docs.parent)
        (self.docs / "data" / "archive").mkdir(parents=True)

    def found(self, text):
        (self.docs / "data" / "archive" / "2026-11.json").write_text(text, encoding="utf-8")
        return archive_violations(self.docs)

    def write_index(self, payload):
        text = payload if isinstance(payload, str) else json.dumps(payload)
        (self.docs / "data" / "archive" / "index.json").write_text(text, encoding="utf-8")

    def test_a_good_month_passes_and_each_damage_is_caught(self):
        self.write_index({"months": [{"month": "2026-11", "count": 1}], "updatedAt": "2026-11-10T12:00:00+08:00"})
        self.assertEqual(self.found(json.dumps({"items": {"a": self.GOOD}})), [])
        record = lambda **kw: json.dumps({"items": {"a": {**self.GOOD, **kw}}})   # noqa: E731
        drop = lambda key: json.dumps({"items": {"a": {k: v for k, v in self.GOOD.items() if k != key}}})   # noqa: E731
        cases = (("不是 JSON", "{broken", "無法解析"),
                 ("頂層不是字典", "[]", "格式"),
                 ("items 不是字典", '{"items": []}', "格式"),
                 ("鍵與 id 不符", record(id="b"), "鍵與 id 不符"),
                 ("紀錄不是物件", json.dumps({"items": {"a": [1]}}), "不是物件"),
                 ("缺 sources", drop("sources"), "缺欄位"),
                 ("firstSeen 不是字串", record(firstSeen=1), "firstSeen、lastSeen"),
                 ("缺 lastSeen", drop("lastSeen"), "缺欄位"),
                 ("firstSeen 晚於 lastSeen", record(firstSeen="2026-11-11T00:00:00+08:00"), "firstSeen 晚於 lastSeen"),
                 ("日期無法解析", record(date="not a date"), "日期無法解析"),
                 *((f"corroboration={bad!r}", record(corroboration=bad), "corroboration 必須是")
                   for bad in (0, "2", 1.0, True, None)))
        for name, text, expect in cases:
            with self.subTest(damage=name):
                found = self.found(text)
                self.assertTrue(any(expect in f for f in found), f"{expect!r} 沒被抓到:{found}")
                self.assertTrue(all("2026-11" in f for f in found), found)          # 違規訊息指出是哪個月

    def test_the_index_must_list_the_month_files_with_their_counts(self):   # §7.2
        month = json.dumps({"items": {"a": self.GOOD}})
        index = {"months": [{"month": "2026-11", "count": 1}], "updatedAt": "2026-11-10T12:00:00+08:00"}
        self.write_index(index)
        self.assertEqual(self.found(month), [])
        cases = (("沒有索引", None, "索引"),
                 ("不是 JSON", "{broken", "索引"),
                 ("少列一個月", dict(index, months=[]), "月份清單"),
                 ("多列一個月", dict(index, months=[{"month": "2026-10", "count": 0}, *index["months"]]), "月份清單"),
                 ("筆數不符", dict(index, months=[{"month": "2026-11", "count": 2}]), "筆數"),
                 ("updatedAt 不是時間", dict(index, updatedAt="昨天"), "updatedAt"),
                 ("缺 updatedAt", {"months": index["months"]}, "updatedAt"))
        for name, payload, expect in cases:
            with self.subTest(damage=name):
                path = self.docs / "data" / "archive" / "index.json"
                if payload is None:
                    path.unlink(missing_ok=True)
                else:
                    self.write_index(payload)
                found = self.found(month)
                self.assertTrue(any(expect in f for f in found), f"{expect!r} 沒被抓到:{found}")



class HistoryContractCatchesViolationsTest(unittest.TestCase):
    """歷史檔的契約(§5.1、§5.7;M2 第 04 張決議 H3、H5):好的歷史通過,逐項改壞都要抓到。"""

    RUN = {"ts": "2026-11-18T19:23:00+08:00", "kpis": {}, "newCounts": {}, "prioCounts": {}, "confCounts": {},
           "ok": 9, "total": 10}
    GOOD = {"schemaVersion": 1, "runs": [RUN], "events": {},
            "sourceLastKept": {"cisa_kev": "2026-11-18T11:23:00+00:00"},
            "sourceFirstSeen": {"cisa_kev": "2026-11-11T07:38:01.742391+00:00"}}
    EVENT = {"date": "2026-11-17", "kinds": ["big5", "ransomLeak"], "title": "廣達遭勒索", "priority": "P0",
             "companies": ["quanta"]}
    CLAIM = {"date": "2026-11-17", "kinds": ["unverified"], "title": "宣稱", "priority": "P1", "companies": ["quanta"],
             "group": "qilin"}
    BAD_EVENTS = {                                                       # 名稱 → (改壞的事件, 應抓到的那一條)
        "不是物件": ("x", "不是物件"),
        "缺 priority": ({k: v for k, v in EVENT.items() if k != "priority"}, "欄位必須是"),
        "多一個鍵": ({**EVENT, "sourceKey": "x"}, "欄位必須是"),
        "遭駭事件帶 group": ({**EVENT, "group": "qilin"}, "欄位必須是"),
        "宣稱缺 group": ({k: v for k, v in CLAIM.items() if k != "group"}, "欄位必須是"),
        "日期帶時間": ({**EVENT, "date": "2026-11-17T08:00:00+08:00"}, "date 必須是"),
        "日期不是字串": ({**EVENT, "date": 20261117}, "date 必須是"),
        "kinds 空": ({**EVENT, "kinds": []}, "kinds 必須是"),
        "kinds 有未知鍵": ({**EVENT, "kinds": ["big6"]}, "kinds 必須是"),
        "kinds 不是清單": ({**EVENT, "kinds": "big5"}, "kinds 必須是"),
        "標題超過 120 字": ({**EVENT, "title": "x" * 121}, "title 必須是"),
        "標題不是字串": ({**EVENT, "title": 5}, "title 必須是"),
        "未知優先序": ({**EVENT, "priority": "P9"}, "priority 不是"),
        "companies 不是字串清單": ({**EVENT, "companies": [1]}, "companies 必須是"),
        "companies 不是清單": ({**EVENT, "companies": "quanta"}, "companies 必須是"),
        "group 不是字串": ({**CLAIM, "group": None}, "group 必須是"),
    }

    def test_each_damaged_event_is_caught_by_exactly_its_own_check(self):   # §5.7;M2 第 07 張
        for name, (event, expect) in self.BAD_EVENTS.items():
            with self.subTest(damage=name):
                found = self.found({**self.GOOD, "events": {"ok": self.EVENT, "e1": event}})
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith("歷史檔 events[e1]:") and expect in found[0], found)

    def test_good_events_pass(self):
        self.assertEqual(self.found({**self.GOOD, "events": {"e1": self.EVENT, "c1": self.CLAIM}}), [])

    def setUp(self):
        self.docs = Path(tempfile.mkdtemp()) / "docs"
        self.addCleanup(shutil.rmtree, self.docs.parent)
        (self.docs / "data").mkdir(parents=True)

    def write(self, payload):
        text = payload if isinstance(payload, str) else json.dumps(payload)
        (self.docs / "data" / "history.json").write_text(text, encoding="utf-8")

    def found(self, payload):
        self.write(payload)
        return history_violations(self.docs)

    def test_no_history_yet_passes(self):
        self.assertEqual(history_violations(self.docs), [])

    def test_a_good_history_passes_and_each_damage_is_caught(self):
        self.assertEqual(self.found(self.GOOD), [])
        good = self.GOOD
        no_ok = {k: v for k, v in self.RUN.items() if k != "ok"}
        cases = (("不是 JSON", "{broken", "無法解析"),
                 ("頂層不是物件", [], "頂層"),
                 ("缺 schemaVersion", {k: v for k, v in good.items() if k != "schemaVersion"}, "schemaVersion"),
                 ("schemaVersion 不是 1", {**good, "schemaVersion": 2}, "schemaVersion"),
                 ("runs 不是清單", {**good, "runs": {}}, "runs"),
                 ("runs 超過 180 筆", {**good, "runs": [self.RUN] * 181}, "180"),
                 ("輪次不是物件", {**good, "runs": ["x"]}, "不是物件"),
                 ("輪次缺欄位", {**good, "runs": [no_ok]}, "缺欄位"),
                 ("輪次 ts 不是時間", {**good, "runs": [{**self.RUN, "ts": "昨天"}]}, "ts"),
                 ("events 不是物件", {**good, "events": []}, "events"),
                 ("sourceLastKept 不是物件", {**good, "sourceLastKept": []}, "sourceLastKept"),
                 ("sourceFirstSeen 值不是時間", {**good, "sourceFirstSeen": {"cisa_kev": 1}}, "sourceFirstSeen"),
                 ("缺 sourceFirstSeen", {k: v for k, v in good.items() if k != "sourceFirstSeen"}, "sourceFirstSeen"))
        for name, payload, expect in cases:
            with self.subTest(damage=name):
                found = self.found(payload)
                self.assertTrue(any(expect in f for f in found), f"{expect!r} 沒被抓到:{found}")
                self.assertTrue(all(f.startswith("歷史檔") for f in found), found)

    def test_latest_must_carry_the_last_twelve_runs_of_the_same_round(self):   # §5.3 runsSummary、INV-30 同輪
        runs = [{**self.RUN, "ts": f"2026-11-{d:02d}T19:23:00+08:00"} for d in range(1, 15)]
        hist = {**self.GOOD, "runs": runs}
        latest = {"generatedAt": runs[-1]["ts"], "runsSummary": runs[-12:]}
        self.write(hist)
        self.assertEqual(history_violations(self.docs, latest), [])
        cases = (("runsSummary 不是最後 12 筆", {**latest, "runsSummary": runs[:12]}, "runsSummary"),
                 ("runsSummary 少一筆", {**latest, "runsSummary": runs[-11:]}, "runsSummary"),
                 ("不是同一輪", {**latest, "generatedAt": "2026-11-15T07:23:00+08:00"}, "generatedAt"))
        for name, bad, expect in cases:
            with self.subTest(damage=name):
                found = history_violations(self.docs, bad)
                self.assertTrue(any(expect in f for f in found), f"{expect!r} 沒被抓到:{found}")

    def test_without_a_history_latest_must_have_an_empty_summary(self):   # 合併後、第一份資料 PR 之前的 main
        self.assertEqual(history_violations(self.docs, {"generatedAt": "x", "runsSummary": []}), [])
        found = history_violations(self.docs, {"generatedAt": "x", "runsSummary": [self.RUN]})
        self.assertTrue(any("runsSummary" in f for f in found), found)

if __name__ == "__main__":
    unittest.main()
