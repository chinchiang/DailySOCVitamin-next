"""收集主流程組裝與 latest.json 完整契約(SPEC §5.3~5.5、§7.1;INV-30、INV-50;AC-S10 最小版、AC-G01;票 20)。

全部用固定資料與暫存目錄,不連外網、不動 `docs/`。
"""
import io
import json
import re
import shutil
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import claims, cisa_ics, cisa_kev, epss, euvd, greynoise, http_fetch, news_rss, nvd, pipeline, psirt, public_gate, ransomlook  # noqa: E402
from collector import ransomware_live as rlive, rules_table, source_contract as sc, twcert, write_gate  # noqa: E402
from collector import confirmations, judge_chain, judgment, source_ledger  # noqa: E402
from collector.ids import make_id  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402
from test_events import bank_watchlist  # noqa: E402

UTC = timezone.utc
NOW = datetime(2026, 11, 10, 4, 0, tzinfo=UTC)
CONFIRMATIONS = pipeline.CONFIRMATIONS
DIAGNOSTICS = pipeline.DIAGNOSTICS
WL = Watchlist.load()


class BuildLatestContractTest(unittest.TestCase):
    """§5.3:頂層欄位齊全;屬 M2 的欄位存在、型別正確但內容為空。"""

    def test_top_level_fields_and_empty_m2_structures(self):
        data = pipeline.build_latest(sc.Run(), pipeline.rank_items([]), NOW, WL)
        self.assertEqual(list(data), [
            "schemaVersion", "generatedAt", "timezone", "rulesVersion", "kevCatalogTotal", "kpis", "trend",
            "prioCounts", "confCounts", "newCounts", "runsSummary", "items", "health", "nextRuns", "kpiWindowDays",
            "staleAfterHours", "watchlistMeta"])
        self.assertEqual((data["schemaVersion"], data["timezone"], data["rulesVersion"]),
                         (1, "Asia/Taipei", rules_table.RULES_VERSION))
        self.assertEqual(data["generatedAt"], "2026-11-10T12:00:00+08:00")
        kpi_keys = ["ransomLeak", "unverified"] + [g["kpiKey"] for g in WL.meta]
        self.assertEqual(data["kpis"], dict.fromkeys(kpi_keys, 0))
        self.assertEqual(data["trend"], {"days": [], "series": {k: [] for k in kpi_keys}})
        self.assertEqual(data["prioCounts"], {"P0": 0, "P1": 0, "P2": 0, "P3": 0})
        self.assertEqual(data["confCounts"], {"confirmed": 0, "credible": 0, "unverified": 0})
        self.assertEqual(data["newCounts"], {"P0": 0, "P1": 0, "total": 0})
        self.assertEqual((data["runsSummary"], data["items"], data["health"], data["nextRuns"]), ([], [], [], []))
        self.assertEqual(data["kpiWindowDays"], 30)
        # 前端新鮮度燈號的門檻(F-2、M3 第 07 張):與站台看門狗同一個參數,前端不另寫一份
        self.assertEqual(data["staleAfterHours"], rules_table.PARAMS["siteStaleHours"])
        self.assertEqual(data["staleAfterHours"], 18)
        self.assertEqual(data["watchlistMeta"], WL.meta)
        self.assertEqual(data["kevCatalogTotal"], 0)



def judged(n, priority="P3", days_ago=0, matched=0, taiwan=False, darkweb=False, confidence="credible"):
    """判定後項目的最小形狀(排序與計數只看這些欄位)。"""
    tags = (["taiwan"] if taiwan else []) + (["darkweb", "ransom", "leak"] if darkweb else [])
    return {"id": f"id{n}", "date": (NOW - timedelta(days=days_ago)).isoformat(), "priority": priority,
            "confidence": confidence, "tags": tags,
            "matchedCompanies": [{"id": f"c{k}"} for k in range(matched)]}


def darkweb_round():
    """65 筆暗網(64 筆 P3、1 筆排序靠前的 P1)＋ 5 筆非暗網 P3:超過暗網上限 60 筆。"""
    dark = [judged(100 + i, "P3", days_ago=i % 10, darkweb=True) for i in range(65)]
    dark[64] = judged(164, "P1", days_ago=9, darkweb=True, matched=1)     # 排序靠前:必須保留
    other = [judged(i, "P3", days_ago=20) for i in range(5)]
    return dark + other


class RankItemsTest(unittest.TestCase):
    """§7.1 第 16 步:先依日期新→舊,再依(優先序, −監控名單命中數, 臺灣相關優先)穩定排序;
    完整清單(`full`)保留每一筆,顯示清單(`shown`)才套暗網上限(INV-24、§5.3、§6.12)。"""

    def ids(self, items):
        return [i["id"] for i in pipeline.rank_items(items).shown]

    def test_priority_then_matches_then_taiwan_then_newest(self):
        items = [judged(1, "P2", days_ago=0), judged(2, "P1", days_ago=3), judged(3, "P2", days_ago=1, matched=2),
                 judged(4, "P2", days_ago=2, matched=1), judged(5, "P2", days_ago=5, taiwan=True),
                 judged(6, "P2", days_ago=4, taiwan=True), judged(7, "P0", days_ago=9)]
        self.assertEqual(self.ids(items), ["id7", "id2", "id3", "id4", "id6", "id5", "id1"])

    def test_darkweb_items_are_capped_at_sixty_in_sorted_order(self):
        ids = self.ids(darkweb_round())
        self.assertEqual(len(ids), 65)
        self.assertIn("id164", ids)
        kept_dark = [i for i in ids if i.startswith("id1") and len(i) == 5]
        self.assertEqual(len(kept_dark), 60)
        self.assertEqual(ids[:1], ["id164"])
        self.assertTrue(all(f"id{i}" in ids for i in range(5)))              # 非暗網不受上限影響

    def test_the_full_list_keeps_every_darkweb_item_and_the_shown_list_is_its_subsequence(self):   # M2 第 01 張
        ranked = pipeline.rank_items(darkweb_round())
        full, shown = [i["id"] for i in ranked.full], [i["id"] for i in ranked.shown]
        self.assertEqual(len(full), 70)
        self.assertEqual(sum(1 for i in ranked.full if "darkweb" in i["tags"]), 65)
        self.assertEqual(sum(1 for i in ranked.shown if "darkweb" in i["tags"]), 60)
        rest = iter(full)
        self.assertTrue(all(i in rest for i in shown), "shown 依序是 full 的子序列")
        self.assertEqual(full[:1], ["id164"], "full 也是排序後的清單")


class BuildLatestCountsTest(unittest.TestCase):
    """`latest.json` 的項目與計數都取顯示清單(暗網上限之後),兩者才對得上。"""

    def build(self, items):
        return pipeline.build_latest(sc.Run(), pipeline.rank_items(items), NOW, WL)

    def test_counts_by_priority_and_confidence(self):
        data = self.build([judged(1, "P1", confidence="confirmed"), judged(2, "P3"),
                           judged(3, "P3", confidence="unverified")])
        self.assertEqual(data["prioCounts"], {"P0": 0, "P1": 1, "P2": 0, "P3": 2})
        self.assertEqual(data["confCounts"], {"confirmed": 1, "credible": 1, "unverified": 1})

    def test_counts_follow_the_shown_list_not_the_full_one(self):         # M2 第 01 張、INV-24
        ranked = pipeline.rank_items(darkweb_round())
        self.assertEqual((len(ranked.full), len(ranked.shown)), (70, 65), "前提:暗網上限確實截掉了 5 筆")
        data = pipeline.build_latest(sc.Run(), ranked, NOW, WL)
        # 顯示清單:暗網 60 筆(P1 那筆排最前,其餘 59 筆 P3)+ 非暗網 5 筆 P3;完整清單則有 69 筆 P3
        self.assertEqual(data["prioCounts"], {"P0": 0, "P1": 1, "P2": 0, "P3": 64})
        self.assertEqual(data["confCounts"]["credible"], 65)
        self.assertEqual(len(data["items"]), 65)

    def test_new_counts_follow_the_shown_list_and_only_count_new_items(self):   # §6.9、§5.3;M2 第 05 張
        items = [{**i, "isNew": True} for i in darkweb_round()]
        items += [{**judged(200, "P0"), "isNew": True}, {**judged(201, "P0"), "isNew": False}, judged(202, "P1"),
                  {**judged(203, "P1"), "isNew": 1}]                       # 只認布林 true(同契約與前端)
        data = self.build(items)
        # 顯示清單裡 isNew 的:暗網 60 筆(1 筆 P1)+ 非暗網 5 筆 + P0 1 筆;被上限截掉的 5 筆暗網、isNew 不是 True 的不算
        self.assertEqual(data["newCounts"], {"P0": 1, "P1": 1, "total": 66})



class BuildRunStatusTest(unittest.TestCase):
    """§5.5:`generatedAt` 等於同輪 `latest.json`;只有公開守門允許的鍵;警示公開化(移除 TLP 字樣、200 字)。"""

    def run_with(self, *rows):
        run = sc.Run()
        for key, status, notes in rows:
            run.record_health(key, 1, key, key, status, notes=notes)
        return run

    def test_keys_are_exactly_what_the_public_gate_allows(self):
        status = pipeline.build_run_status(self.run_with(("cisa_kev", "ok", [])), [], "2026-11-10T12:00:00+08:00")
        self.assertEqual(set(status), public_gate.RUN_STATUS_KEYS)
        self.assertEqual(list(status)[:2], ["schemaVersion", "generatedAt"])
        self.assertEqual((status["schemaVersion"], status["generatedAt"]), (1, "2026-11-10T12:00:00+08:00"))

    def test_counts_and_critical_lists_come_from_the_run(self):
        run = self.run_with(("cisa_kev", "error", []), ("twcert", "ok", []), ("threatfox", "unconfigured", []),
                            ("news_bleeping", "error", []))
        stale = [{"key": "twcert", "staleDays": 31, "threshold": 30}]
        status = pipeline.build_run_status(run, stale, "g")
        self.assertEqual((status["sourcesOk"], status["sourcesTotal"], status["sourcesUnconfigured"]), (0, 4, 1))
        self.assertEqual((status["criticalErrors"], status["criticalStale"]), (["cisa_kev"], ["twcert"]))

    def test_warnings_drop_tlp_markings_and_are_capped(self):
        run = self.run_with(("twcert", "ok", ["來源標示 tlp:amber 的段落", "x" * 500]), ("ransomlook", "ok", ["TLP:RED 等級"]),
                            ("ransomware_live", "ok", ["TLP:RED " * 60]))
        warnings = pipeline.build_run_status(run, [], "g")["warnings"]
        self.assertEqual(len(warnings), 3)
        self.assertTrue(all(len(w) <= 200 for w in warnings))
        self.assertEqual(len(pipeline.public_warning("TLP:RED " * 60)), 200)           # 截斷在取代之後:取代後仍超過上限
        self.assertTrue(all("TLP" not in w.upper() for w in warnings))
        self.assertTrue(warnings[0].startswith("twcert: 來源標示 [已移除] 的段落"))
        self.assertEqual(warnings[1], "ransomlook: [已移除] 等級")

    def test_only_tlp_markings_are_removed_and_plain_colour_words_stay(self):   # §5.5「移除 TLP 字樣」;M4 第 21 張
        cases = [("Red Hat 修補 RED 漏洞", "Red Hat 修補 RED 漏洞"), ("AMBER alert 與 redis", "AMBER alert 與 redis"),
                 ("來源標示 tlp:amber 的段落", "來源標示 [已移除] 的段落"), ("TLP：RED 段落", "[已移除] 段落"),
                 ("TLP_GREEN 段落", "[已移除] 段落"), ("tlp - clear 段落", "[已移除] 段落"),
                 ("TLP:AMBER+STRICT 段落", "[已移除] 段落"),                          # TLP 2.0 的 AMBER+STRICT 是一個標記
                 # 分隔字元與公開守門 TLP_TEXT 同口徑([\W_]{0,3});審查發現舊寫法漏掉這幾種
                 ("TLP — AMBER 段落", "[已移除] 段落"), ("TLP/RED 段落", "[已移除] 段落"), ("TLP.AMBER 段落", "[已移除] 段落"),
                 ("TLP: AMBER + STRICT 段落", "[已移除] 段落"), ("TLP:琥珀 段落", "[已移除] 段落"), ("ＴＬＰ:ＡＭＢＥＲ 段落", "[已移除] 段落"),
                 ("TLP:REDACTED 段落", "TLP:REDACTED 段落"), ("TLP 段落", "TLP 段落")]   # 不是顏色:不移除
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(pipeline.public_warning(text), expected)



class ReadPreviousTest(unittest.TestCase):
    """上一輪 `latest.json`:缺失視為第一輪;損毀或型別錯亂視為空並記警示,不中止(§5.2 型別容錯)。"""

    def read(self, text=None):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "latest.json"
            if text is not None:
                path.write_text(text, encoding="utf-8")
            return pipeline.read_previous(path)

    def assert_empty(self, previous):
        self.assertEqual((previous.items, previous.by_id, previous.generated_at), ([], {}, None))

    def test_a_file_whose_content_cannot_be_read_is_empty_with_a_warning(self):   # M3 第 05 張(L2-09)
        """提交在 main 上的檔案含壞位元組時,若在這裡崩潰,之後每一輪都會崩潰、不會自己恢復。"""
        import unreadable
        for kind in unreadable.KINDS:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                path = unreadable.make(Path(tmp) / "secret-dir" / "latest.json", kind)
                previous, warnings = pipeline.read_previous(path)
                self.assert_empty(previous)
                [warning] = warnings
                self.assertIn("上一輪 latest.json 無法讀取", warning)
                self.assertNotIn("secret-dir", warning)                   # 警示會進公開的 run-status:不帶路徑

    def test_missing_file_is_a_first_round(self):
        previous, warnings = self.read()
        self.assert_empty(previous)
        self.assertEqual(warnings, [])

    def test_corrupt_or_wrong_shape_is_empty_with_a_warning(self):
        for text in ("{not json", "[]", '{"items": {}}', '"x"', "", "{}"):
            with self.subTest(text=text):
                previous, warnings = self.read(text)
                self.assert_empty(previous)
                self.assertEqual(len(warnings), 1)
                self.assertIn("上一輪 latest.json", warnings[0])

    def test_only_dict_items_with_a_string_id_are_kept_and_indexed(self):
        good = {"id": "a", "date": "2026-11-01T00:00:00+00:00"}
        previous, warnings = self.read(json.dumps({"items": [good, "x", 3, {"id": 5}, {"date": "d"}, None]}))
        self.assertEqual((previous.items, previous.by_id, warnings), ([good], {"a": good}, []))

    def test_generated_at_is_kept_only_when_it_is_a_string(self):          # M2 第 01 張
        previous, _ = self.read(json.dumps({"generatedAt": "2026-11-18T08:45:00+08:00", "items": []}))
        self.assertEqual(previous.generated_at, "2026-11-18T08:45:00+08:00")
        for value in (5, None, ["2026-11-18"]):
            with self.subTest(value=value):
                previous, warnings = self.read(json.dumps({"generatedAt": value, "items": []}))
                self.assertIsNone(previous.generated_at)
                self.assertEqual(warnings, [])
        self.assertIsNone(self.read('{"items": []}')[0].generated_at)

    def test_duplicate_ids_index_the_first_one(self):                     # 提交資料契約已擋重複 id;容錯時取第一筆
        first, second = {"id": "a", "date": "2026-11-01T00:00:00+00:00"}, {"id": "a", "date": "2026-11-02T00:00:00+00:00"}
        previous, _ = self.read(json.dumps({"items": [first, second]}))
        self.assertEqual(previous.items, [first, second])
        self.assertEqual(previous.by_id, {"a": first})


class PrepareItemsTest(unittest.TestCase):
    """§7.1 第 9、10 步:記錄 `sourceTags`;以先前已知日期回填無日期項目,以最早已知日期為準(S-6、AC-S10)。"""

    def test_source_tags_are_a_copy_of_the_collected_tags(self):
        item = {"id": "a", "date": NOW.isoformat(), "dateInferred": False, "tags": ["taiwan", "vuln"]}
        out = pipeline.prepare_items([item], {})
        self.assertEqual(out[0]["sourceTags"], ["taiwan", "vuln"])
        out[0]["tags"].append("ot")
        self.assertEqual((out[0]["sourceTags"], item["tags"]), (["taiwan", "vuln"], ["taiwan", "vuln"]))

    def test_undated_item_takes_the_earliest_known_date_from_last_round(self):
        earlier = "2026-11-03T08:00:00+00:00"
        item = {"id": "a", "date": NOW.isoformat(), "dateInferred": True, "tags": []}
        out = pipeline.prepare_items([item], {"a": {"id": "a", "date": earlier, "dateInferred": True}})
        self.assertEqual((out[0]["date"], out[0]["dateInferred"]), (earlier, True))

    def test_dated_items_and_unknown_or_later_previous_dates_are_left_alone(self):
        dated = {"id": "a", "date": NOW.isoformat(), "dateInferred": False, "tags": []}
        undated = {"id": "b", "date": NOW.isoformat(), "dateInferred": True, "tags": []}
        previous = {"a": {"id": "a", "date": "2026-11-01T00:00:00+00:00"},
                    "b": {"id": "b", "date": "not a date"}, "c": {"id": "c", "date": "2026-11-01T00:00:00+00:00"}}
        out = pipeline.prepare_items([dated, undated], previous)
        self.assertEqual([(i["date"], i["dateInferred"]) for i in out],
                         [(NOW.isoformat(), False), (NOW.isoformat(), True)])
        later = {"b": {"id": "b", "date": (NOW + timedelta(hours=1)).isoformat()}}
        self.assertEqual(pipeline.prepare_items([undated], later)[0]["date"], NOW.isoformat())

    def test_undated_item_missing_from_last_round_takes_its_archived_date(self):   # INV-27 的 KPI 部分;M2 第 07 張
        archived = "2026-10-20T08:00:00+00:00"
        item = {"id": "a", "date": NOW.isoformat(), "dateInferred": True, "tags": []}
        out = pipeline.prepare_items([item], {}, {"a": {"id": "a", "date": archived}})
        self.assertEqual(out[0]["date"], archived)
        both = pipeline.prepare_items([item], {"a": {"id": "a", "date": "2026-11-01T00:00:00+00:00"}},
                                      {"a": {"id": "a", "date": archived}})
        self.assertEqual(both[0]["date"], archived, "上一輪與封存都有時取最早")

    def test_items_without_corroboration_default_to_one_and_existing_counts_are_kept(self):   # 第 29 張、§5.2
        base = {"date": NOW.isoformat(), "dateInferred": False, "tags": []}
        items = [{**base, "id": "kev"}, {**base, "id": "dark1", "corroboration": 1},
                 {**base, "id": "dark2", "corroboration": 2}]
        out = pipeline.prepare_items(items, {})
        self.assertEqual([(i["id"], i["corroboration"]) for i in out], [("kev", 1), ("dark1", 1), ("dark2", 2)])
        self.assertNotIn("corroboration", items[0])                       # 不改呼叫端的原物件



# ── 一整輪(暫存目錄當儲存庫根目錄;固定資料當網路回應)─────────────────────

EMPTY_RSS = b'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title></channel></rss>'


def kev_catalog(*cves):
    rows = [{"cveID": c, "vendorProject": "Acme", "product": "Widget", "vulnerabilityName": f"{c} bug",
             "dateAdded": "2026-11-08", "shortDescription": "desc", "requiredAction": "patch", "dueDate": "2026-11-30",
             "knownRansomwareCampaignUse": "Unknown", "notes": "", "cwes": []} for c in cves]
    return json.dumps({"title": "t", "catalogVersion": "v", "count": len(rows), "vulnerabilities": rows}).encode()


ICS_CHANGES = b'"2020/icsa-20-001-01.json","2020-01-01T06:00:00.000000Z"\n'


NVD_URL = nvd.query_url(NOW)                 # 查詢網址帶時間;別的「現在」由 `serving` 對回這一格
NVD_EMPTY = b'{"resultsPerPage": 0, "startIndex": 0, "totalResults": 0, "vulnerabilities": []}'


def epss_reply(score="0.010000000"):
    """EPSS 的查詢網址隨 CVE 而變:表裡放的是「依網址產生回應」的函式(每個被問到的 CVE 都回一列)。"""
    def answer(url):
        rows = [{"cve": c, "epss": score, "percentile": "0.5", "date": "2026-11-09"} for c in url.split("cve=", 1)[1].split(",")]
        return json.dumps({"status": "OK", "total": len(rows), "data": rows}).encode("utf-8")
    return answer


def resolve(table, url):
    """`(表的鍵, 回應)`:查詢網址帶參數的來源(NVD、EPSS)對回表裡固定的那一格;回應是函式就呼叫它。沒列的網址回 None。"""
    key = url
    if url.startswith(epss.BASE_URL + "?"):
        key = epss.BASE_URL
    elif url not in table and url.startswith(nvd.BASE_URL + "?") and "startIndex" not in url:
        key = NVD_URL
    value = table.get(key)
    return key, (value(url) if callable(value) else value)


def world(**overrides):
    """每個來源一個正常但幾乎是空的回應;`overrides` 依網址覆寫(值為 bytes 或例外)。"""
    table = {cisa_kev.KEV_URL: kev_catalog("CVE-2026-0001"),
             rlive.RECENT_API_URL: b"[]", rlive.TAIWAN_API_URL: b"[]", ransomlook.RECENT_API_URL: b"[]"}
    for src in twcert.SOURCES:
        table[src.url] = EMPTY_RSS
    for src in news_rss.SOURCES:
        table[src.urls[0]] = EMPTY_RSS
    table[cisa_ics.BASE_URL + "changes.csv"] = ICS_CHANGES       # 一則很舊的通告:清單讀得懂、視窗內沒有通告
    for src in psirt.SOURCES:
        table[src.urls[0]] = EMPTY_RSS
    table[NVD_URL] = NVD_EMPTY
    table[euvd.page_url(0)] = b'{"items": [], "total": 0}'
    table[epss.BASE_URL] = epss_reply()
    table.update(overrides)
    return table


def serving(table):
    def fetch(url, **kw):
        _, v = resolve(table, url)
        v = http_fetch.FetchError("network", "連線失敗") if v is None else v
        if isinstance(v, Exception):
            raise v
        return type("Resp", (), {"body": v, "status": 200})()
    return fetch


class Repo:
    """暫存的儲存庫根目錄:確認清單取本庫現有檔案的外框(範本欄位照留),但**清單一律清空**;來源帳一律從空帳開始。
    庫裡的自動檔每輪由收集器改寫、確認清單與人工檔由分析師經 PR 填(M3 第 10 張),測試不得跟著線上資料變動。"""

    EMPTY_LEDGER = {"schemaVersion": 1, "sources": {}}

    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        rel = "confirmations/confirmed_incidents.json"
        (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
        shipped = json.loads((ROOT / rel).read_text(encoding="utf-8"))
        (self.root / rel).write_text(json.dumps({**shipped, "confirmations": []}, ensure_ascii=False), encoding="utf-8")
        for rel in ("state/source-ledger-manual.json", "state/source-ledger-auto.json"):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text(json.dumps(self.EMPTY_LEDGER), encoding="utf-8")
        self.writes = []

    def write(self, path, payload, **kw):
        self.writes.append(Path(path).relative_to(self.root).as_posix())
        return write_gate.write_public_json(path, payload, **kw)

    def remove(self, rel, docs):
        self.writes.append(f"刪除 docs/{rel}")
        return write_gate.remove_public_file(rel, docs)

    def remove_state(self, rel, root):
        self.writes.append(f"刪除 {rel}")
        return write_gate.remove_private_state(rel, root)

    def run(self, table=None, now=NOW, **kw):
        return pipeline.run_round(self.root, serving(world() if table is None else table), now, write=self.write,
                                  remove=self.remove, remove_state=self.remove_state, **kw)

    def read(self, rel):
        return json.loads((self.root / rel).read_text(encoding="utf-8"))

    def landed(self):
        """儲存庫根目錄裡所有檔案的內容(含私有的 state/),轉小寫:斷言「任何落地檔案都找不到原字串」用。"""
        return "\n".join(p.read_text(encoding="utf-8") for p in sorted(self.root.rglob("*")) if p.is_file()).casefold()

    def close(self):
        self.tmp.cleanup()


class RoundTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)

    def test_a_round_writes_latest_then_private_state_and_run_status_last(self):            # INV-30
        self.repo.run()
        self.assertEqual(self.repo.writes, ["docs/data/archive/2026-11.json",            # §7.1 第 17 步:先於 latest
                                            "docs/data/archive/index.json",
                                            "docs/data/latest.json", "docs/data/history.json",
                                            "state/kev-ransom-flags.json",                     # 第 21 步(M2 第 11 張)
                                            "state/confirmation-diagnostics.json",
                                            "state/source-diagnostics.json",                   # 第 22 步(M4 第 17 張)
                                            "state/source-ledger-auto.json",                   # 判定之後(M3 第 10 張)
                                            "docs/data/run-status.json"])
        latest, status = self.repo.read("docs/data/latest.json"), self.repo.read("docs/data/run-status.json")
        self.assertEqual(status["generatedAt"], latest["generatedAt"])
        self.assertEqual([i["sourceKey"] for i in latest["items"]], ["cisa_kev"])
        self.assertEqual(latest["items"][0]["priorityRule"], "R-KEV")
        for rel in ("docs/data/latest.json", "docs/data/run-status.json"):                  # 公開 JSON 頂層
            self.assertEqual(self.repo.read(rel)["schemaVersion"], 1)


    # ── 來源帳自動欄位(M3 第 10 張;SPEC §5.9;AC-A10、AC-A12)──
    LEDGER = "state/source-ledger-auto.json"
    MANUAL = "state/source-ledger-manual.json"

    CLAIM_WORLD = {rlive.RECENT_API_URL: json.dumps([{"victim": "Acme Widgets", "group": "storm",
                                                      "discovered": "2026-11-09 08:00:00"}]).encode()}

    def claim_card(self):
        """本輪 latest.json 裡那張暗網宣稱的卡(聚合器不是 A 級來源:人工覆核能改它的等級)。"""
        [item] = [i for i in self.repo.read("docs/data/latest.json")["items"] if i["sourceKey"] == "ransomware_live"]
        return item

    def published(self):
        """docs/ 下所有檔案的文字:斷言「公開輸出裡找不到」用。"""
        return "\n".join(p.read_text(encoding="utf-8") for p in sorted((self.repo.root / "docs").rglob("*")) if p.is_file())

    def test_each_round_adds_one_run_for_sources_that_answered_and_none_for_those_that_failed(self):
        table = world()
        table[twcert.SOURCES[0].url] = http_fetch.FetchError("network", "連線失敗")
        self.repo.run(table)
        sources = self.repo.read(self.LEDGER)["sources"]
        self.assertEqual(sources["cisa_kev"], {"runs_observed": 1, "confirmed_claims": 0, "confirmed_claim_ids": {}})
        self.assertNotIn(twcert.SOURCES[0].spec.key, sources, "失敗的來源這一輪不算觀測")
        self.repo.run(table, now=NOW + timedelta(hours=11))
        self.assertEqual(self.repo.read(self.LEDGER)["sources"]["cisa_kev"]["runs_observed"], 2)

    def test_the_tally_never_changes_a_card_and_never_reaches_the_published_files(self):   # AC-A10、INV-61、R-6
        """帳累積了幾輪,卡的等級與理由都不變;docs/ 裡找不到帳的任何數字或欄位名(擁有者 2026-11-26 裁示:來源帳不公開)。"""
        self.repo.run(world(**self.CLAIM_WORLD))
        first = self.claim_card()
        for hours in (11, 22, 33):
            self.repo.run(world(**self.CLAIM_WORLD), now=NOW + timedelta(hours=hours))
        self.assertEqual(self.repo.read(self.LEDGER)["sources"]["ransomware_live"]["runs_observed"], 4)   # 前提:帳真的有內容
        later = self.claim_card()
        self.assertEqual((later["admiralty"], later["admiraltyBasis"], later["priority"], later["confidence"]),
                         (first["admiralty"], first["admiraltyBasis"], first["priority"], first["confidence"]))
        text = self.published()
        for leaked in ("歷史帳", "ledger", "runs_observed", "confirmed_claim", "觀測 "):
            self.assertNotIn(leaked, text)

    def test_the_manual_file_is_never_written_and_an_override_shows_no_private_text(self):   # AC-A09、AC-A12、R-6
        basis = "SENTINEL-人工依據-三年逐筆核對"
        manual = {"schemaVersion": 1, "sources": {"ransomware_live": {
            "manual_reliability": "B", "manual_basis": basis, "confirmed_claims_adjustment": 4, "contradicted_claims": 1}}}
        (self.repo.root / self.MANUAL).write_text(json.dumps(manual, ensure_ascii=False), encoding="utf-8")
        before = (self.repo.root / self.MANUAL).read_bytes()
        self.repo.run(world(**self.CLAIM_WORLD))
        self.repo.run(world(**self.CLAIM_WORLD), now=NOW + timedelta(hours=11))
        self.assertEqual((self.repo.root / self.MANUAL).read_bytes(), before)
        self.assertNotIn(self.MANUAL, self.repo.writes)
        auto = self.repo.read(self.LEDGER)["sources"]["ransomware_live"]
        self.assertEqual(set(auto), {"runs_observed", "confirmed_claims", "confirmed_claim_ids"}, "人工欄位不會被抄進自動檔")
        card = self.claim_card()
        self.assertEqual(card["admiraltyBasis"]["rel"], "B", "人工覆核的等級照樣生效")
        self.assertEqual(card["admiraltyBasis"]["relZh"], "經人工覆核調整(依據保存在私有的來源帳)")
        self.assertNotIn(basis, self.published(), "分析師填的依據不進任何公開檔")
        text = self.published()
        for leaked in ("SENTINEL", "contradicted_claims", "confirmed_claims_adjustment", "manual_basis", "manual_reliability"):
            self.assertNotIn(leaked, text)

    def test_the_ledger_is_written_through_the_gate_and_never_reaches_docs(self):
        self.repo.run()
        self.assertIn(self.LEDGER, self.repo.writes)
        docs = "\n".join(p.read_text(encoding="utf-8") for p in (self.repo.root / "docs").rglob("*.json"))
        self.assertNotIn("runs_observed", docs)
        self.assertNotIn("confirmed_claim_ids", docs)

    def test_an_aborted_round_leaves_the_ledger_untouched(self):
        before = (self.repo.root / self.LEDGER).read_bytes()
        (self.repo.root / "docs/data").mkdir(parents=True, exist_ok=True)
        (self.repo.root / "docs/data/history.json").write_text("{broken", encoding="utf-8")
        with self.assertRaises(pipeline.Abort):
            self.repo.run()
        self.assertEqual((self.repo.root / self.LEDGER).read_bytes(), before)

    def test_missing_or_corrupt_private_input_aborts_before_any_write(self):                 # INV-50、AC-G01
        for rel in ("confirmations/confirmed_incidents.json", "state/source-ledger-manual.json",
                    "state/source-ledger-auto.json"):
            for damage in ("missing", "corrupt"):
                with self.subTest(file=rel, damage=damage):
                    repo = Repo()
                    self.addCleanup(repo.close)
                    path = repo.root / rel
                    if damage == "missing":
                        path.unlink()
                    else:
                        path.write_text("{broken", encoding="utf-8")
                    with self.assertRaises(pipeline.Abort):
                        repo.run()
                    self.assertEqual(repo.writes, [])
                    self.assertFalse((repo.root / "docs").exists())


    def test_kev_failing_still_writes_and_the_rest_is_judged(self):                         # S-2、決定 B
        twcert_feed = (b'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title><item>'
                       b'<title>CISA \xe6\x9b\xb4\xe6\x96\xb0 Medusa \xe5\x8b\x92\xe7\xb4\xa2\xe8\xbb\x9f\xe9\xab\x94</title>'
                       b'<link>https://www.twcert.org.tw/tw/cp-104-1-x-1.html</link>'
                       b'<pubDate>Mon, 09 Nov 2026 08:00:00 GMT</pubDate></item></channel></rss>')
        table = world(**{cisa_kev.KEV_URL: http_fetch.FetchError("network", "x"),
                         twcert.SOURCES_BY_KEY["twcert_news"].url: twcert_feed})
        result = self.repo.run(table)
        latest = self.repo.read("docs/data/latest.json")
        health = {h["key"]: h["status"] for h in latest["health"]}
        self.assertEqual(health["cisa_kev"], "error")
        self.assertEqual([i["sourceKey"] for i in latest["items"]], ["twcert_news"])
        self.assertIn("priority", latest["items"][0])
        self.assertEqual(result.run_status["criticalErrors"], ["cisa_kev"])
        self.assertEqual(latest["kevCatalogTotal"], 0)

    def test_kev_catalog_total_counts_the_whole_catalog_not_the_kept_items(self):
        catalog = json.loads(kev_catalog("CVE-2026-0001", "CVE-2026-0002"))
        catalog["vulnerabilities"][1]["dateAdded"] = "2025-01-01"                 # 60 天窗口外
        self.repo.run(world(**{cisa_kev.KEV_URL: json.dumps(catalog).encode()}))
        latest = self.repo.read("docs/data/latest.json")
        self.assertEqual((latest["kevCatalogTotal"], len(latest["items"])), (2, 1))

    def test_a_cisa_ics_advisory_in_the_window_becomes_a_p2_ot_card(self):                  # M4 第 03 張;AC-R20
        """整輪:清單 → 通告 → 判定 → latest.json。通告是真實的 ICSA-26-328-03,只把日期搬進測試的「現在」之前。"""
        doc = json.loads((ROOT / "tests" / "fixtures" / "cisa_ics" / "icsa-26-328-03.json").read_text(encoding="utf-8"))
        tracking = doc["document"]["tracking"]
        tracking["current_release_date"] = tracking["initial_release_date"] = "2026-11-09T06:00:00.000000Z"
        for revision in tracking["revision_history"]:
            revision["date"] = "2026-11-09T06:00:00.000000Z"
        self.repo.run(world(**{cisa_ics.BASE_URL + "changes.csv": b'"2026/icsa-26-328-03.json","2026-11-09T06:00:00.000000Z"\n',
                               cisa_ics.BASE_URL + "2026/icsa-26-328-03.json": json.dumps(doc).encode()}))
        latest = self.repo.read("docs/data/latest.json")
        [card] = [i for i in latest["items"] if i["sourceKey"] == "cisa_ics"]
        self.assertEqual((card["title"], card["priority"], card["priorityRule"], card["sourceTags"]),
                         ("Danfoss AK-SM 8xxA Series (ICSA-26-328-03)", "P2", "R-OT-ADVISORY", ["ot"]))
        [row] = [h for h in latest["health"] if h["key"] == "cisa_ics"]
        self.assertEqual((row["status"], row["items"]), ("ok", 1))

    def test_a_patch_tuesday_becomes_fifteen_microsoft_cards_and_one_summary_card(self):    # M4 第 04 張
        """整輪:MSRC 的真實 feed 片段 → 判定 → latest.json。片段裡的 Patch Tuesday 是 11-10 16:00(UTC),比這裡的「現在」晚,
        所以把那一天搬到 11-09;更晚的項目(日期在未來)會被來源略過。"""
        feed = (ROOT / "tests" / "fixtures" / "psirt" / "msrc-slice.xml").read_bytes().replace(b" 10 Nov 2026 ", b" 09 Nov 2026 ")
        self.repo.run(world(**{psirt.SOURCES_BY_KEY["psirt_msrc"].urls[0]: feed}))
        latest = self.repo.read("docs/data/latest.json")
        mine = [i for i in latest["items"] if i["sourceKey"] == "psirt_msrc"]
        self.assertEqual((len(mine), sum("summary" in i["sourceTags"] for i in mine)), (16, 1))
        self.assertTrue(all("msft" in i["tags"] for i in mine))
        self.assertTrue(all("priority" in i and i["admiralty"].startswith("B") for i in mine))
        [row] = [h for h in latest["health"] if h["key"] == "psirt_msrc"]
        self.assertEqual((row["status"], row["items"]), ("ok", 16))

    def test_nvd_criticals_become_cards_and_a_daily_summary(self):                          # M4 第 05 張
        """整輪:NVD 的真實回應片段(日期搬進測試的「現在」之前)→ 判定 → latest.json。"""
        body = (ROOT / "tests" / "fixtures" / "nvd" / "cves-slice.json").read_bytes().replace(b'"2026-11-2', b'"2026-11-0')
        self.repo.run(world(**{NVD_URL: body}))
        latest = self.repo.read("docs/data/latest.json")
        mine = [i for i in latest["items"] if i["sourceKey"] == "nvd"]
        self.assertEqual((len(mine), sum("summary" in i["sourceTags"] for i in mine)), (8, 1))
        self.assertEqual({i["priorityRule"] for i in mine if "summary" not in i["sourceTags"]}, {"R-CVSS-EDGE"})
        [row] = [h for h in latest["health"] if h["key"] == "nvd"]
        self.assertEqual((row["status"], row["items"]), ("ok", 8))

    def test_the_nvd_key_goes_out_as_a_header_and_lands_nowhere(self):
        seen = []
        table = world()

        def fetch(url, **kw):
            seen.append((url, kw.get("auth_headers")))
            if url.startswith(nvd.BASE_URL):
                raise http_fetch.FetchError("http", "HTTP 403 apiKey=s3cr3t-nvd-key rejected")
            return type("Resp", (), {"body": resolve(table, url)[1], "status": 200})()
        pipeline.run_round(self.repo.root, fetch, NOW, write=self.repo.write, remove=self.repo.remove,
                           remove_state=self.repo.remove_state, environ={"NVD_API_KEY": "s3cr3t-nvd-key"})
        self.assertEqual([auth for url, auth in seen if url.startswith(nvd.BASE_URL)], [{"apiKey": "s3cr3t-nvd-key"}])
        self.assertTrue(all(auth is None for url, auth in seen if not url.startswith(nvd.BASE_URL)))
        self.assertNotIn("s3cr3t-nvd-key", self.repo.landed())
        rows = {h["key"]: h for h in self.repo.read("docs/data/latest.json")["health"]}
        self.assertEqual(rows["nvd"]["status"], "error")

    def test_epss_is_filled_in_before_judging(self):                                        # M4 第 06 張;AC-R15
        """整輪:CISA ICS 的通告(非 KEV、帶 CVE)查到 EPSS 0.6 → `R-EPSS-HIGH`(判定在富化之後);KEV 的卡也帶分數。"""
        doc = json.loads((ROOT / "tests" / "fixtures" / "cisa_ics" / "icsa-26-328-03.json").read_text(encoding="utf-8"))
        tracking = doc["document"]["tracking"]
        tracking["current_release_date"] = tracking["initial_release_date"] = "2026-11-09T06:00:00.000000Z"
        for revision in tracking["revision_history"]:
            revision["date"] = "2026-11-09T06:00:00.000000Z"
        for vuln in doc["vulnerabilities"]:
            vuln["scores"] = []                                                     # 拿掉 CVSS:優先序只能來自 EPSS
        self.repo.run(world(**{cisa_ics.BASE_URL + "changes.csv": b'"2026/icsa-26-328-03.json","2026-11-09T06:00:00.000000Z"\n',
                               cisa_ics.BASE_URL + "2026/icsa-26-328-03.json": json.dumps(doc).encode(),
                               epss.BASE_URL: epss_reply("0.600000000")}))
        latest = self.repo.read("docs/data/latest.json")
        by_source = {i["sourceKey"]: i for i in latest["items"]}
        self.assertEqual((by_source["cisa_ics"]["epss"], by_source["cisa_kev"]["epss"]), (0.6, 0.6))
        self.assertEqual((by_source["cisa_ics"]["priority"], by_source["cisa_ics"]["priorityRule"]), ("P2", "R-EPSS-HIGH"))
        self.assertEqual(by_source["cisa_ics"]["epssMeta"], {"scoreDate": "2026-11-09", "modelVersion": "未取得", "source": "FIRST EPSS API"})
        self.assertEqual(by_source["cisa_kev"]["priorityRule"], "R-KEV")
        [row] = [h for h in latest["health"] if h["key"] == "epss"]
        self.assertEqual((row["status"], row["items"]), ("ok", 2))

    def test_an_epss_outage_does_not_demote_the_cards_it_was_holding_up(self):
        """審查發現:EPSS 查詢失敗的那一輪,靠它撐住 P2 的卡不得假降級(下一輪又假升級)。沿用上一輪的分數。"""
        doc = json.loads((ROOT / "tests" / "fixtures" / "cisa_ics" / "icsa-26-328-03.json").read_text(encoding="utf-8"))
        tracking = doc["document"]["tracking"]
        tracking["current_release_date"] = tracking["initial_release_date"] = "2026-11-09T06:00:00.000000Z"
        for revision in tracking["revision_history"]:
            revision["date"] = "2026-11-09T06:00:00.000000Z"
        for vuln in doc["vulnerabilities"]:
            vuln["scores"] = []
        base = {cisa_ics.BASE_URL + "changes.csv": b'"2026/icsa-26-328-03.json","2026-11-09T06:00:00.000000Z"\n',
                cisa_ics.BASE_URL + "2026/icsa-26-328-03.json": json.dumps(doc).encode()}
        self.repo.run(world(**base, **{epss.BASE_URL: epss_reply("0.600000000")}))
        result = self.repo.run(world(**base, **{epss.BASE_URL: http_fetch.FetchError("network", "x")}), now=NOW + timedelta(hours=11))
        [card] = [i for i in self.repo.read("docs/data/latest.json")["items"] if i["sourceKey"] == "cisa_ics"]
        self.assertEqual((card["priority"], card["priorityRule"], card["epss"], card["transitionStatus"]), ("P2", "R-EPSS-HIGH", 0.6, "ONGOING"))
        self.assertEqual(result.run_status["criticalErrors"], ["epss"])

    def test_without_epss_the_items_are_judged_as_before_and_the_round_reports_it(self):
        result = self.repo.run(world(**{epss.BASE_URL: http_fetch.FetchError("network", "x")}))
        latest = self.repo.read("docs/data/latest.json")
        self.assertTrue(all("epss" not in i for i in latest["items"]))
        self.assertEqual([i["priorityRule"] for i in latest["items"]], ["R-KEV"])
        self.assertEqual(result.run_status["criticalErrors"], ["epss"])

    def test_an_euvd_entry_is_p1_and_joins_the_kev_card_of_the_same_cve(self):               # M4 第 07 張;SPEC §6.5 #5、§6.10
        """整輪:EUVD 兩筆「已遭利用」(遭利用日期搬到測試的「現在」之前)。一筆的 CVE 也在 KEV → 併進 KEV 那張卡並補上產品與分數;
        另一筆獨立成卡,判 P1/`R-EXPLOITED-AUTH`。"""
        def entry(n, cve):
            return {"id": f"EUVD-2026-{n}", "description": "An exploited flaw.", "datePublished": "Aug 1, 2026, 1:00:00 AM",
                    "dateUpdated": "Nov 9, 2026, 1:00:00 AM", "exploitedSince": "Nov 8, 2026, 12:00:00 AM", "baseScore": 9.1,
                    "aliases": f"GHSA-x\n{cve}\n", "enisaIdProduct": [{"product": {"name": "Router", "vendor": {"name": "Acme"}}}],
                    "enisaIdVendor": [{"vendor": {"name": "Acme"}}]}
        body = json.dumps({"items": [entry(1001, "CVE-2026-0001"), entry(1002, "CVE-2026-7777")], "total": 2}).encode()
        self.repo.run(world(**{euvd.page_url(0): body}))
        latest = self.repo.read("docs/data/latest.json")
        by_cve = {i["cve"]: i for i in latest["items"]}
        self.assertEqual(sorted(by_cve), ["CVE-2026-0001", "CVE-2026-7777"])
        kev_card, own = by_cve["CVE-2026-0001"], by_cve["CVE-2026-7777"]
        self.assertEqual((kev_card["sourceKey"], kev_card["cvss"], "exploited" in kev_card["tags"]), ("cisa_kev", 9.1, True))
        self.assertEqual((own["sourceKey"], own["priority"], own["priorityRule"], own["assets"]), ("euvd", "P1", "R-EXPLOITED-AUTH", "Acme Router"))
        [row] = [h for h in latest["health"] if h["key"] == "euvd"]
        self.assertEqual((row["status"], row["items"]), ("ok", 2))

    def test_community_row_counts_the_unverified_claims(self):
        live = json.dumps([{"victim": "Acme Widgets", "group": "storm", "discovered": "2026-11-09 08:00:00"},
                           {"victim": "Beta Corp", "group": "akira", "discovered": "2026-11-09 09:00:00"}]).encode()
        self.repo.run(world(**{rlive.RECENT_API_URL: live}))
        rows = {h["key"]: h for h in self.repo.read("docs/data/latest.json")["health"]}
        self.assertEqual(rows["community"]["items"], 2)

    def test_dropped_items_become_a_public_warning(self):
        with mock.patch.object(write_gate.pii, "mask_item", side_effect=RuntimeError("boom")):
            self.repo.run()
        self.assertIn("1 個項目因遮蔽失敗被丟棄", self.repo.read("docs/data/run-status.json")["warnings"])

    def test_health_table_has_the_m1_sources_and_the_fixed_rows_only(self):                   # §7.1 第 7 步
        latest = (self.repo.run(environ={}), self.repo.read("docs/data/latest.json"))[1]     # 不受本機環境變數的金鑰影響
        rows = {h["key"]: h for h in latest["health"]}
        self.assertEqual(list(rows), [
            "cisa_kev", "twcert", "nvd", "ransomware_live", "ransomlook", "twcert_news",   # 關鍵來源先抓(M4 第 01 張);健康表照收集順序
            "cisa_ics",                                                                # M4 第 03 張
            "psirt_msrc", "psirt_fortinet",                                            # M4 第 04 張
            "euvd",                                                                    # M4 第 07 張
            "greynoise",                                                               # M4 第 11 張:排在新聞 RSS 之前,最壞情形也不被略過
            *[s.spec.key for s in news_rss.SOURCES], "epss", "threatfox", "otx", "community"])
        self.assertEqual([rows[k]["status"] for k in ("threatfox", "otx", "greynoise")], ["unconfigured"] * 3)
        self.assertEqual((rows["community"]["status"], rows["community"]["tier"]), ("derived", 7))
        self.assertTrue(all("尚未實作" in rows[k]["error"] for k in ("threatfox", "otx")))
        self.assertEqual(rows["greynoise"]["error"], "未設定 GREYNOISE_API_KEY;擁有者 2026-11-29 決定不訂付費方案"
                                                     "(社群方案沒有 CVE 端點),富化未實作")
        status = self.repo.read("docs/data/run-status.json")
        self.assertEqual((status["sourcesTotal"], status["sourcesUnconfigured"]), (len(rows), 3))


    def test_greynoise_reads_the_round_environ_with_a_budget_and_masks_the_key(self):              # M4 第 11 張
        key, seen = "gn-pipeline-key-456", {}
        inner = serving(world())

        def fetch(url, **kw):
            if url == greynoise.CANARY_URL:
                seen.update(kw)
                raise RuntimeError(f"意外的失敗,帶著 {key}")
            return inner(url, **kw)
        pipeline.run_round(self.repo.root, fetch, NOW, write=self.repo.write, remove=self.repo.remove,
                           remove_state=self.repo.remove_state, environ={"GREYNOISE_API_KEY": key})
        row = {h["key"]: h for h in self.repo.read("docs/data/latest.json")["health"]}["greynoise"]
        self.assertEqual(seen["auth_headers"], {"key": key})                       # 金鑰取自這一輪的 environ
        self.assertTrue(callable(seen["time_left"]))                              # 經 sc.budgeted 帶著時間預算
        self.assertEqual(row["status"], "error")
        self.assertNotIn(key, row["error"])                                       # secrets 交給 Run.collect 遮蔽
        self.assertIn("***", row["error"])
        rows = {h["key"]: h for h in self.repo.read("docs/data/latest.json")["health"]}
        neighbours = ("euvd", news_rss.SOURCES[0].spec.key)                       # 票面:不影響其他來源
        self.assertEqual([rows[k]["status"] for k in neighbours], ["ok", "ok"])

    def test_collector_prefilter_and_judgment_share_one_watchlist(self):
        data = json.loads((ROOT / "collector" / "watchlist.json").read_text(encoding="utf-8"))
        data["groups"][0]["companies"].append({"id": "zebracorp", "zh": "斑馬公司", "en": "Zebracorp", "ticker": "9999",
                                               "aliases_zh": [], "aliases_en": ["zebracorp"]})
        custom = Watchlist(data)
        title = "Zebracorp confirms cyberattack on its systems"   # 有資安語意,但只靠監控名單命中才通過相關性過濾
        feed = ('<?xml version="1.0"?><rss version="2.0"><channel><title>t</title><item>'
                f"<title>{title}</title><link>https://news.example.test/z</link>"
                "<pubDate>Mon, 09 Nov 2026 08:00:00 GMT</pubDate></item></channel></rss>").encode()
        table = world(**{news_rss.SOURCES_BY_KEY["news_bleeping"].urls[0]: feed})
        self.repo.run(table)
        self.assertEqual([i["title"] for i in self.repo.read("docs/data/latest.json")["items"]
                          if i["sourceKey"] == "news_bleeping"], [])            # 預設監控名單:被濾掉
        repo = Repo()
        self.addCleanup(repo.close)
        repo.run(table, watchlist=custom)
        news = [i for i in repo.read("docs/data/latest.json")["items"] if i["sourceKey"] == "news_bleeping"]
        self.assertEqual([[c["id"] for c in i["matchedCompanies"]] for i in news], [["zebracorp"]])
        self.assertEqual(repo.read("docs/data/latest.json")["watchlistMeta"], custom.meta)

    def test_judgment_context_is_built_exactly_once_per_round(self):                  # 第 20 張:判定脈絡只建立一次
        from collector import judgment
        real = judgment.JudgmentContext
        built = []
        def counting(*a, **kw):
            built.append(1)
            return real(*a, **kw)
        with mock.patch.object(judgment, "JudgmentContext", side_effect=counting):
            self.repo.run()
        items = self.repo.read("docs/data/latest.json")["items"]
        self.assertTrue(items and all("priority" in i for i in items))                   # 前提:這一輪確實判定了項目
        self.assertEqual(len(built), 1)

    def test_circular_reporting_adds_no_corroboration(self):                          # 第 18 張、INV-13:循環轉載不計佐證
        title = "Quanta Computer hit by ransomware attack, data leaked"
        feed = one_item_feed(title, "https://news.example.test/quanta", "Mon, 09 Nov 2026 08:00:00 GMT")
        table = world(**{news_rss.SOURCES_BY_KEY["news_bleeping"].urls[0]: feed,
                         news_rss.SOURCES_BY_KEY["news_therecord"].urls[0]: feed})        # 同一則報導被兩家轉載
        self.repo.run(table)
        [card] = [i for i in self.repo.read("docs/data/latest.json")["items"] if i["title"] == title]   # 第 12 張起去重成一張
        self.assertEqual(sorted(x["name"] for x in card["sources"]), sorted(
            [news_rss.SOURCES_BY_KEY["news_bleeping"].label, news_rss.SOURCES_BY_KEY["news_therecord"].label]),
            "前提:兩個來源都收進了這則報導")
        self.assertEqual(card["corroboration"], 1)

    def test_every_written_item_carries_an_integer_corroboration_of_at_least_one(self):   # 第 29 張、§5.2
        live = live_rows({"victim": "Dual Claim Co", "country": "US"}, {"victim": "Solo Claim Co", "country": "US"})
        look = json.dumps([{"post_title": "Dual Claim Co", "group_name": "Qilin", "discovered": POSTED}]).encode()
        table = world(**{rlive.RECENT_API_URL: live, ransomlook.RECENT_API_URL: look,
                         twcert.SOURCES[0].url: one_item_feed("TWCERT 漏洞通報", "https://www.twcert.org.tw/x",
                                                              "Mon, 09 Nov 2026 08:00:00 GMT"),
                         news_rss.SOURCES[0].urls[0]: one_item_feed("Ransomware gang hits hospital",
                                                                    "https://news.example.test/a",
                                                                    "Mon, 09 Nov 2026 08:00:00 GMT")})
        self.repo.run(table)
        items = self.repo.read("docs/data/latest.json")["items"]
        self.assertEqual({i["sourceKey"] for i in items} - {"ransomlook"},                       # 前提:四類來源都有
                         {"cisa_kev", twcert.SOURCES[0].spec.key, news_rss.SOURCES[0].spec.key, "ransomware_live"})
        for item in items:
            corr = item.get("corroboration")
            self.assertTrue(type(corr) is int and corr >= 1, (item["id"], corr))
        self.assertEqual(sorted(i["corroboration"] for i in items if "darkweb" in i["tags"]), [1, 2])



def one_item_feed(title, link, pub=None):
    pub_tag = f"<pubDate>{pub}</pubDate>" if pub else ""
    return ('<?xml version="1.0"?><rss version="2.0"><channel><title>t</title><item>'
            f"<title>{title}</title><link>{link}</link>{pub_tag}</item></channel></rss>").encode()


class AcrossRoundsTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)

    def items(self):
        return {i["id"]: i for i in self.repo.read("docs/data/latest.json")["items"]}

    def test_undated_item_keeps_its_first_seen_date_across_rounds(self):                  # AC-S10 最小版
        table = world(**{twcert.SOURCES_BY_KEY["twcert_news"].url:
                         one_item_feed("TWCERT 轉載:某勒索軟體攻擊事件", "https://www.twcert.org.tw/tw/cp-104-2-x-1.html")})
        self.repo.run(table, now=NOW)
        first = next(i for i in self.items().values() if i["sourceKey"] == "twcert_news")
        self.assertEqual((first["date"], first["dateInferred"]), (NOW.isoformat(), True))
        for later in (NOW + timedelta(days=1), NOW + timedelta(days=3)):
            self.repo.run(table, now=later)
            again = self.items()[first["id"]]
            self.assertEqual((again["date"], again["dateInferred"]), (NOW.isoformat(), True))

    def test_dual_aggregator_corroboration_carries_into_the_next_round(self):              # §7.3、AC-S13
        posted = "2026-11-09 08:00:00"
        live = json.dumps([{"victim": "Acme Widgets", "group": "storm", "discovered": posted}]).encode()
        look = json.dumps([{"post_title": "acme widgets", "group_name": "Storm", "discovered": posted}]).encode()
        self.repo.run(world(**{rlive.RECENT_API_URL: live, ransomlook.RECENT_API_URL: look}))
        claim = next(i for i in self.items().values() if i["sourceKey"] == "ransomware_live")
        self.assertEqual(claim["corroboration"], 2)
        self.repo.run(world(**{rlive.RECENT_API_URL: live,
                               ransomlook.RECENT_API_URL: http_fetch.FetchError("network", "x")}), now=NOW + timedelta(hours=12))
        self.assertEqual(self.items()[claim["id"]]["corroboration"], 2)           # RansomLook 失敗:缺席屬未知

    CLAIM = {"victim": "Acme Widgets", "group": "storm", "discovered": "2026-11-08 08:00:00"}

    def _round_with_corroborated_claim(self, extra_live=()):
        """第一輪:兩家都列 `CLAIM`(佐證 2);`extra_live` 是 Ransomware.live 另列的宣稱。回傳 `CLAIM` 的項目 id。"""
        look = [{"post_title": "acme widgets", "group_name": "Storm", "discovered": self.CLAIM["discovered"]}]
        self.repo.run(world(**{rlive.RECENT_API_URL: json.dumps([self.CLAIM, *extra_live]).encode(),
                               ransomlook.RECENT_API_URL: json.dumps(look).encode()}))
        return rlive.build_item({"victim": "Acme Widgets", "group": "storm"}, NOW)["id"]

    def _round_where_only_ransomware_live_still_lists_the_claim(self):
        """第二輪:Ransomware.live 只列 `CLAIM`,RansomLook 失敗(缺席屬未知,§7.3)。回傳該輪結果。"""
        return self.repo.run(world(**{rlive.RECENT_API_URL: json.dumps([self.CLAIM]).encode(),
                               ransomlook.RECENT_API_URL: http_fetch.FetchError("network", "x")}),
                      now=NOW + timedelta(hours=12))

    def test_corroboration_survives_a_round_where_the_display_cap_cut_the_claim(self):     # §7.3、AC-S13;M4 第 27 張
        newer = [{"victim": f"Victim {n:02d}", "group": "storm", "discovered": f"2026-11-09 {n % 24:02d}:{n // 24:02d}:00"}
                 for n in range(pipeline.DARKWEB_LIMIT)]
        claim_id = self._round_with_corroborated_claim(newer)
        self.assertNotIn(claim_id, self.items(), "前提:較新的宣稱把它擠出顯示清單")
        self.assertEqual(self.repo.read("docs/data/archive/2026-11.json")["items"][claim_id]["corroboration"], 2,
                         "前提:完整清單裡是佐證 2,寫進封存")
        self._round_where_only_ransomware_live_still_lists_the_claim()
        self.assertEqual(self.items()[claim_id]["corroboration"], 2)

    def test_the_last_round_still_carries_corroboration_when_the_archive_month_is_unreadable(self):   # M4 第 27 張
        claim_id = self._round_with_corroborated_claim()
        self.assertEqual(self.items()[claim_id]["corroboration"], 2, "前提:上一輪顯示清單裡是佐證 2")
        (self.repo.root / "docs/data/archive/2026-11.json").write_text("{broken", encoding="utf-8")
        result = self._round_where_only_ransomware_live_still_lists_the_claim()
        self.assertIn("封存 2026-11 無法讀取(JSONDecodeError),本輪不改寫該月", result.run_status["warnings"],
                      "前提:封存月份確實讀不了,佐證只能來自上一輪")
        self.assertEqual(self.items()[claim_id]["corroboration"], 2)

    def test_freshness_is_remembered_so_a_quiet_kev_becomes_critical_stale(self):          # S-10、S-11
        self.repo.run(now=NOW)
        old = json.loads(kev_catalog("CVE-2026-0009"))
        old["vulnerabilities"][0]["dateAdded"] = "2025-01-01"                    # 目錄正常,但窗口內 0 筆
        result = self.repo.run(world(**{cisa_kev.KEV_URL: json.dumps(old).encode()}), now=NOW + timedelta(days=2))
        self.assertIn("cisa_kev", result.run_status["criticalStale"])           # 不讀回狀態時首次出現日會重設
        self.assertIn("cisa_kev", self.repo.read("docs/data/history.json")["sourceLastKept"])   # M2 第 04 張起讀歷史檔

    def test_corrupt_previous_latest_is_a_warning_not_an_abort(self):
        (self.repo.root / "docs/data").mkdir(parents=True)
        (self.repo.root / "docs/data/latest.json").write_text("{broken", encoding="utf-8")
        result = self.repo.run()
        self.assertTrue(any("上一輪 latest.json" in w for w in result.run_status["warnings"]))
        self.assertEqual(self.repo.read("docs/data/run-status.json")["warnings"], result.run_status["warnings"])


class ClaimIdMigrationRoundTest(unittest.TestCase):
    """M2 第 13 張(INV-26、INV-32、§5.7、§6.1):上一輪、封存、歷史裡以舊規則產生的宣稱 id 遷到現行 id。
    第一輪以現行規則寫出,再把狀態檔裡的 id 改寫成舊規則的 id(集團名沒有正規化:threeam),模擬「正規化規則改了」。"""

    VICTIM = "Inventec"                                                        # 監控名單公司:才有歷史事件

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        self.table = world(**{rlive.RECENT_API_URL: json.dumps(
            [{"victim": self.VICTIM, "group": "threeam", "discovered": "2026-11-09 08:00:00"}]).encode()})
        self.repo.run(self.table, now=NOW)
        self.new = next(i["id"] for i in self.repo.read("docs/data/latest.json")["items"] if i["sourceKey"] == "ransomware_live")
        self.old = make_id("rlive", "threeam", claims.victim_key(self.VICTIM))
        assert self.old != self.new, "測試前提:舊規則與現行規則的 id 不同"
        for rel in ("docs/data/latest.json", "docs/data/history.json", "docs/data/archive/2026-11.json"):
            path = self.repo.root / rel
            text = path.read_text(encoding="utf-8")
            assert self.new in text, f"測試前提:{rel} 有這筆宣稱"
            path.write_text(text.replace(self.new, self.old), encoding="utf-8")
        confirmation = {"match": {"id": self.old}, "status": "confirmed", "evidence_type": "VICTIM_STATEMENT",
                        "evidence_urls": ["https://example.com/statement"], "confirmed_at": "2026-11-09T12:00:00+08:00",
                        "confirmed_by": "CSIRT-A1"}
        (self.repo.root / CONFIRMATIONS).write_text(json.dumps({"schemaVersion": 1, "confirmations": [confirmation]}),
                                                     encoding="utf-8")

    def later(self, hours=12):
        self.repo.writes.clear()
        return self.repo.run(self.table, now=NOW + timedelta(hours=hours))

    def test_a_confirmation_registered_with_the_old_id_still_hits(self):          # 票第 1 項、INV-32
        self.later()
        card = {i["id"]: i for i in self.repo.read("docs/data/latest.json")["items"]}[self.new]
        self.assertTrue(card["independentConfirmation"])

    def test_the_source_ledger_follows_the_migration_and_does_not_count_the_claim_twice(self):   # M3 第 10 張、§5.9
        """來源帳的去重清單存的是舊 id:遷移後換成現行 id,同一宣稱仍只算一筆(不經別名表的話會變成新舊各一筆)。"""
        ledger = self.repo.root / "state/source-ledger-auto.json"
        ledger.write_text(json.dumps({"schemaVersion": 1, "sources": {"ransomware_live": {
            "runs_observed": 1, "confirmed_claims": 1, "confirmed_claim_ids": {self.old: 1}}}}), encoding="utf-8")
        self.later()
        row = self.repo.read("state/source-ledger-auto.json")["sources"]["ransomware_live"]
        self.assertEqual((row["confirmed_claims"], row["confirmed_claim_ids"]), (1, {self.new: 1}))

    def test_archive_history_and_previous_move_to_the_new_id_and_the_claim_is_not_new(self):   # 票第 2 項、INV-26
        self.later()
        archive_ids = list(self.repo.read("docs/data/archive/2026-11.json")["items"])
        hist = self.repo.read("docs/data/history.json")
        card = {i["id"]: i for i in self.repo.read("docs/data/latest.json")["items"]}[self.new]
        self.assertEqual((archive_ids.count(self.new), self.old in archive_ids), (1, False))
        self.assertEqual((self.new in hist["events"], self.old in hist["events"]), (True, False))
        self.assertFalse(card["isNew"], "遷移前的 id 不得讓宣稱被判 NEW(§6.1)")

    def test_the_referenced_old_id_is_written_through_the_write_gate_as_an_alias(self):   # 票第 4 項、§5.7
        self.later()
        self.assertIn("docs/data/history.json", self.repo.writes)
        self.assertEqual(self.repo.read("docs/data/history.json")["idAliases"], {self.old: self.new})

    def test_the_previous_round_alone_is_migrated_when_the_archive_lacks_the_claim(self):   # §6.1:上一輪也要遷移
        (self.repo.root / "docs/data/archive/2026-11.json").unlink()
        self.later()
        card = {i["id"]: i for i in self.repo.read("docs/data/latest.json")["items"]}[self.new]
        self.assertFalse(card["isNew"])

    def test_an_archived_claim_absent_this_round_is_rewritten_and_unreferenced_aliases_are_not_kept(self):
        november = json.loads((self.repo.root / "docs/data/archive/2026-11.json").read_text(encoding="utf-8"))
        other = dict(november["items"][self.old], victimName="[受害者 已遮蔽#0f0f0f]", title="另一筆宣稱",
                     date="2026-10-20T01:00:00+00:00")
        other_old = make_id("rlive", "threeam", claims.victim_key(other["victimName"]))
        other_new = make_id("rlive", "3am", claims.victim_key(other["victimName"]))     # 現行規則:threeam → 3am(手寫)
        # 放在沒有本輪項目的月份:本輪 feed 沒有、確認也沒引用,只有遷移會讓這個月份寫出
        (self.repo.root / "docs/data/archive/2026-10.json").write_text(
            json.dumps({"items": {other_old: {**other, "id": other_old}}}, ensure_ascii=False), encoding="utf-8")
        self.later()
        archive_ids = set(self.repo.read("docs/data/archive/2026-10.json")["items"])
        self.assertEqual((other_new in archive_ids, other_old in archive_ids), (True, False))
        self.assertEqual(self.repo.read("docs/data/history.json")["idAliases"], {self.old: self.new})

    def test_without_a_confirmation_on_an_old_id_no_alias_table_is_written(self):        # §5.7 可選
        (self.repo.root / CONFIRMATIONS).write_text(json.dumps({"schemaVersion": 1, "confirmations": []}), encoding="utf-8")
        self.later()
        archive_ids = set(self.repo.read("docs/data/archive/2026-11.json")["items"])
        self.assertEqual((self.new in archive_ids, self.old in archive_ids), (True, False), "前提:這一輪確實遷移了")
        self.assertNotIn("idAliases", self.repo.read("docs/data/history.json"))

    def test_migration_is_idempotent(self):                                       # 票第 3 項
        self.later()
        first = (list(self.repo.read("docs/data/archive/2026-11.json")["items"]),
                 sorted(self.repo.read("docs/data/history.json")["events"]),
                 self.repo.read("docs/data/history.json")["idAliases"])
        self.later(hours=24)
        again = (list(self.repo.read("docs/data/archive/2026-11.json")["items"]),
                 sorted(self.repo.read("docs/data/history.json")["events"]),
                 self.repo.read("docs/data/history.json")["idAliases"])
        self.assertEqual(again, first)


# ── 暗網遮蔽接進主流程(票 21;§10.3、決議 N-7、INV-44)────────────────────────

POSTED = "2026-11-09 08:00:00"
VICTIM_MASK = re.compile(r"^\[受害者 已遮蔽#[0-9a-f]{6}\]$")


def live_rows(*rows):
    return json.dumps([{"group": "qilin", "discovered": POSTED, **r} for r in rows]).encode()


class MaskingRoundTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)

    def darkweb(self):
        return [i for i in self.repo.read("docs/data/latest.json")["items"] if "darkweb" in i["tags"]]

    def test_a_watchlisted_claim_on_both_aggregators_lands_masked_and_still_a_hit(self):   # AC-P01、P10、P11
        live = live_rows({"victim": "Quanta Computer Inc", "country": "TW",
                          "description": "Quanta Computer Inc: mail it@quanta.corp, call +886 2 2345 6789, dc01.quanta.corp"})
        look = json.dumps([{"post_title": "QUANTA  computer inc", "group_name": "Qilin", "discovered": POSTED}]).encode()
        self.repo.run(world(**{rlive.RECENT_API_URL: live, ransomlook.RECENT_API_URL: look}))
        [card] = self.darkweb()
        self.assertEqual(card["corroboration"], 2)                                    # 遮蔽前在記憶體內交叉比對
        self.assertEqual([c["id"] for c in card["matchedCompanies"]], ["quanta"])
        self.assertEqual((card["priority"], card["priorityRule"]), ("P1", "R-COMPANY-VERIFY"))
        self.assertRegex(card["victimName"], VICTIM_MASK)
        for kind in ("受害者", "email", "電話", "內部主機名"):
            self.assertIn(f"[{kind} 已遮蔽#", card["summary"])
        landed = self.repo.landed()
        for raw in ("quanta computer inc", "quanta  computer inc", "it@quanta.corp", "2345 6789", "dc01.quanta.corp"):
            self.assertNotIn(raw, landed)

    def test_whatever_url_the_aggregator_gives_for_a_claim_only_its_home_page_lands(self):   # M2 第 22 張;AC-P10
        # API 的 `url` 欄位原樣成為項目網址:來源改成不帶 www 的逐筆網址、或直接給受害者官網時,名稱不得跟著落地
        live = live_rows({"victim": "Northwind Fabrication Ltd", "url": "https://ransomware.live/id/Tm9ydGh3aW5kQHFpbGlu"},
                         {"victim": "Contoso Castings GmbH", "url": "https://www.contoso-castings.example/about-us"})
        self.repo.run(world(**{rlive.RECENT_API_URL: live}))
        cards = self.darkweb()
        self.assertEqual(len(cards), 2)                                               # 前提:兩筆宣稱都寫出了
        self.assertEqual({c["url"] for c in cards}, {"https://www.ransomware.live"})
        landed = self.repo.landed()
        for raw in ("tm9ydgh3aw5kqhfpbglu", "contoso-castings", "/id/"):
            self.assertNotIn(raw, landed)
        findings = public_gate.check_public_tree(self.repo.root / "docs",
                                                 [self.repo.root / "confirmations", self.repo.root / "state"])
        self.assertEqual([str(f) for f in findings], [])

    def test_an_unwatched_victim_profile_never_lands(self):                               # AC-P13、AC-G09(主流程層)
        live = live_rows({"victim": "David L Wade & Associates", "country": "US",
                          "description": "David L. Wade and Associates, P.C. (dlwade.com) is an accounting firm based in "
                                         "Fort Wayne; mail ceo@dlwade.com, call +1 260 555 0199, fs01.dlwade.corp"})
        self.repo.run(world(**{rlive.RECENT_API_URL: live}))
        [card] = self.darkweb()
        self.assertEqual((card["matchedCompanies"], card["summary"]), ([], ""))
        self.assertRegex(card["victimName"], VICTIM_MASK)
        landed = self.repo.landed()
        for raw in ("wade", "dlwade", "fort wayne", "accounting firm", "555 0199"):
            self.assertNotIn(raw, landed)

    def test_a_taiwan_victim_from_the_country_list_is_tagged_and_beats_newer_foreign_posts_to_the_cap(self):
        """countryvictims/TW 的欄位是 post_title/group_name(2026-11-11 實測);臺灣受害者要帶 taiwan 標籤,
        並因排序的「臺灣相關優先」留在暗網 60 筆上限內(§7.1 第 16 步、§5.3)。"""
        foreign = [{"victim": f"Foreign {n:02d}", "country": "US",
                    "discovered": f"2026-11-09 {n % 24:02d}:{n // 24:02d}:00"} for n in range(pipeline.DARKWEB_LIMIT)]
        tw = json.dumps([{"post_title": "Formosa Widgets", "group_name": "qilin", "discovered": "2026-11-01 08:00:00",
                          "published": "2026-11-01 08:00:00", "country": "TW", "post_url": "http://abc.onion/x",
                          "website": "example.com.tw", "description": "manufacturer"}]).encode()
        self.repo.run(world(**{rlive.RECENT_API_URL: live_rows(*foreign), rlive.TAIWAN_API_URL: tw}))
        cards = self.darkweb()
        self.assertEqual(len(cards), pipeline.DARKWEB_LIMIT)
        taiwan = [c for c in cards if c.get("victimCountry") == "TW"]
        self.assertEqual(len(taiwan), 1)                                          # 前提:臺灣受害者真的被收進來
        self.assertIn("taiwan", taiwan[0]["tags"])
        self.assertEqual(cards.index(taiwan[0]), 0)                               # 同優先序、同命中數時臺灣排第一

    def test_what_a_round_writes_satisfies_the_committed_data_contract(self):         # 第 24 張:資料 PR 的驗證
        """主流程寫出的 docs/data/ 必須通過 test_committed_data 的同一份契約,否則資料 PR 的驗證會擋下它。"""
        from test_committed_data import contract_violations
        live = live_rows({"victim": "Quanta Computer", "country": "TW", "description": "x"}, {"victim": "Other Co"})
        self.repo.run(world(**{rlive.RECENT_API_URL: live}))
        latest_text = (self.repo.root / "docs/data/latest.json").read_text(encoding="utf-8")
        latest = json.loads(latest_text)
        self.assertGreaterEqual(sum("darkweb" in i["tags"] for i in latest["items"]), 2)   # 前提:暗網與 KEV 項目都有
        self.assertTrue(any(i["sourceKey"] == "cisa_kev" for i in latest["items"]))
        self.assertEqual(contract_violations(latest, latest_text, self.repo.read("docs/data/run-status.json")), [])

    def test_what_a_round_writes_keeps_the_site_tree_shape(self):                     # 第 24 張:PR #60 驗證失敗的回歸
        """主流程寫出的 docs/data/ 蓋到本庫的前端程式上,必須通過 test_deploy_workflow 的站台樹檢查。"""
        from test_deploy_workflow import SITE_PROGRAM_FILES, site_files, site_tree_violations
        self.repo.run()
        site = self.repo.root / "docs"
        self.assertIn("data/run-status.json", site_files(site))                            # 前提
        for name in SITE_PROGRAM_FILES:
            (site / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / "docs" / name, site / name)
        self.assertEqual(site_tree_violations(site), [])

    def flaky(self, bad_name):
        real = write_gate.pii.mask_item

        def mask(item):
            if item.get("victimName") == bad_name:
                raise RuntimeError("boom")
            return real(item)
        return mock.patch.object(write_gate.pii, "mask_item", mask)

    def test_an_item_that_cannot_be_masked_is_not_counted_anywhere(self):                 # 決定 A
        live = live_rows({"victim": "Good Corp"}, {"victim": "Bad Corp"})
        with self.flaky("Bad Corp"):
            result = self.repo.run(world(**{rlive.RECENT_API_URL: live}))
        latest = self.repo.read("docs/data/latest.json")
        n = len(latest["items"])
        self.assertEqual(len(self.darkweb()), 1)
        self.assertEqual((sum(latest["prioCounts"].values()), sum(latest["confCounts"].values())), (n, n))
        community = next(h for h in latest["health"] if h["key"] == "community")
        self.assertEqual(community["items"], 1)
        self.assertEqual(result.dropped, 1)
        self.assertIn("1 個項目因遮蔽失敗被丟棄", self.repo.read("docs/data/run-status.json")["warnings"])

    def test_a_dropped_item_frees_its_place_under_the_darkweb_cap(self):                 # 決定 A、§6.12
        rows = [{"victim": f"Victim {n:02d}", "discovered": f"2026-11-09 {n % 24:02d}:{n // 24:02d}:00"} for n in range(61)]
        rows[-1]["discovered"] = "2026-11-10 01:00:00"                                # 最新的一筆排在最前
        with self.flaky("Victim 60"):
            self.repo.run(world(**{rlive.RECENT_API_URL: live_rows(*rows)}))
        self.assertEqual(len(self.darkweb()), pipeline.DARKWEB_LIMIT)


# ── 主流程產出 × 公開守門(票 22;§10.1 檢查 4、AC-P14、AC-G07)──────────────────

class PublicGateRoundTest(unittest.TestCase):
    """確認清單照範本登錄並命中時,主流程寫出的 docs/ 必須通過守門(否則一登錄確認就不能提交、部署)。"""

    LIVE = live_rows({"victim": "Quanta Computer", "group": "ransomhub", "country": "TW", "description": "leak"})
    BASE = {"status": "confirmed", "evidence_type": "VICTIM_STATEMENT", "evidence_urls": ["https://example.com/statement"],
            "confirmed_at": "2026-11-09T12:00:00+08:00", "confirmed_by": "CSIRT-A1", "note": "官網公告"}

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)

    def run_with(self, *rows):
        path = self.repo.root / CONFIRMATIONS
        data = json.loads(path.read_text(encoding="utf-8"))
        data["confirmations"] = [dict(self.BASE, **r) for r in rows]
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        self.repo.run(world(**{rlive.RECENT_API_URL: self.LIVE}))
        return [str(f) for f in public_gate.check_public_tree(
            self.repo.root / "docs", [self.repo.root / "confirmations", self.repo.root / "state"])]

    def card(self):
        return next(i for i in self.repo.read("docs/data/latest.json")["items"] if "darkweb" in i["tags"])

    def test_confirmations_that_hit_still_pass_the_gate(self):                           # AC-P14
        claim = claims.claim_id("ransomhub", "Quanta Computer")
        for match, hit in (({"company": "Quanta Computer", "group": "ransomhub"}, lambda i: "darkweb" in i["tags"]),
                           ({"id": claim}, lambda i: "darkweb" in i["tags"]),
                           ({"cve": "CVE-2026-0001"}, lambda i: i.get("cve") == "CVE-2026-0001")):
            with self.subTest(match=match):
                findings = self.run_with({"match": match})
                confirmed = [i for i in self.repo.read("docs/data/latest.json")["items"] if i["independentConfirmation"]]
                self.assertEqual([hit(i) for i in confirmed], [True])            # 前提:確實命中,守門通過才有意義
                self.assertEqual(findings, [])

    def test_a_ledger_that_remembers_several_confirmed_claims_still_passes_the_gate(self):   # M3 第 10 張
        """來源帳的自動檔存已計入的項目 id,而這些 id 也出現在公開的 latest.json:守門比對的是私有檔的整個子物件,
        不是單一字串。清單有兩筆以上(長到會被拿來比對)時仍須通過,否則一登錄第二筆確認,每一輪都不能提交。"""
        self.LIVE = live_rows({"victim": "Quanta Computer", "group": "ransomhub", "country": "TW", "description": "leak"},
                              {"victim": "Wistron", "group": "ransomhub", "country": "TW", "description": "leak"},
                              {"victim": "Compal", "group": "ransomhub", "country": "TW", "description": "leak"})
        ids = [claims.claim_id("ransomhub", v) for v in ("Quanta Computer", "Wistron", "Compal")]
        findings = self.run_with(*[{"match": {"id": i}} for i in ids])
        ledger = self.repo.read("state/source-ledger-auto.json")["sources"]["ransomware_live"]
        self.assertEqual((ledger["confirmed_claims"], ledger["confirmed_claim_ids"]), (3, {i: 1 for i in sorted(ids)}))   # 前提:真的記了三筆
        self.assertGreaterEqual(len(json.dumps(ledger["confirmed_claim_ids"])), public_gate.MIN_SUB_LEN)
        self.assertEqual(findings, [])
        self.repo.run(world(**{rlive.RECENT_API_URL: self.LIVE}), now=NOW + timedelta(hours=11))   # 第二輪:帳已有內容
        self.assertEqual([str(f) for f in public_gate.check_public_tree(
            self.repo.root / "docs", [self.repo.root / "confirmations", self.repo.root / "state"])], [])
        self.assertEqual(self.repo.read("state/source-ledger-auto.json")["sources"]["ransomware_live"]["confirmed_claims"], 3)

    def test_a_confirmed_claim_cut_by_the_display_cap_is_still_credited(self):               # M3 第 10 張、INV-24
        """來源帳用完整清單:被暗網顯示上限截掉、沒出現在 latest.json 的宣稱,確認了一樣要記。"""
        rows = [{"victim": f"Victim {n:02d}", "discovered": f"2026-11-09 {n % 24:02d}:{n // 24:02d}:00"}
                for n in range(pipeline.DARKWEB_LIMIT + 5)]
        self.LIVE = live_rows(*rows)
        self.run_with()
        shown = {i["id"] for i in self.repo.read("docs/data/latest.json")["items"]}
        cut = sorted(set(self.repo.read("docs/data/archive/2026-11.json")["items"]) - shown)
        self.assertTrue(cut, "前提:有宣稱被顯示上限截掉")
        self.run_with({"match": {"id": cut[0]}})
        self.assertNotIn(cut[0], {i["id"] for i in self.repo.read("docs/data/latest.json")["items"]}, "前提:確認後仍在上限之外")
        row = self.repo.read("state/source-ledger-auto.json")["sources"]["ransomware_live"]
        self.assertEqual(row["confirmed_claim_ids"], {cut[0]: 1})

    def test_a_retraction_with_a_short_reason_passes_and_the_reason_stays_private(self):  # AC-G13
        self.assertEqual(self.run_with({"match": {"company": "Quanta Computer"}, "status": "retracted",
                                        "retracted_reason": "誤認", "retracted_at": "2026-11-09T13:00:00+08:00"}), [])
        self.assertEqual(self.card()["confirmationRetractions"][0]["status"], "retracted")

    def test_an_unmatched_confirmation_stays_in_private_diagnostics(self):                 # AC-G07(守門面向)
        self.assertEqual(self.run_with({"match": {"company": "某不存在公司股份有限公司"}}), [])
        self.assertEqual(len(self.repo.read(DIAGNOSTICS)["unmatched"]), 1)



class MainTest(unittest.TestCase):
    """命令列:中止 → 2(不寫檔);遮蔽丟棄項目 → 1;其餘 0(來源失敗照常寫出,由 criticalErrors 反映)。"""

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)

    def main(self, table=None):
        out, err = io.StringIO(), io.StringIO()
        code = pipeline.main([], root=self.repo.root, fetch=serving(world() if table is None else table), now=NOW,
                             stdout=out, stderr=err)
        return code, out.getvalue(), err.getvalue()

    def test_a_normal_round_exits_0_and_prints_a_summary(self):
        code, out, err = self.main()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("已寫出 docs/data/latest.json:1 筆", out)
        self.assertTrue((self.repo.root / "docs/data/run-status.json").exists())

    def test_a_failed_source_still_exits_0_and_is_reported(self):
        code, out, err = self.main(world(**{cisa_kev.KEV_URL: http_fetch.FetchError("network", "x")}))
        self.assertEqual(code, 0)
        self.assertIn("關鍵來源錯誤:cisa_kev", out)

    def test_abort_exits_2_without_writing(self):  # AC-G01
        (self.repo.root / "state/source-ledger-auto.json").unlink()
        code, out, err = self.main()
        self.assertEqual((code, out), (2, ""))
        self.assertIn("整輪中止", err)
        self.assertFalse((self.repo.root / "docs").exists())

    def test_dropped_items_exit_1(self):
        with mock.patch.object(write_gate.pii, "mask_item", side_effect=RuntimeError("boom")):
            code, _, err = self.main()
        self.assertEqual(code, 1)
        self.assertIn("1 個項目因遮蔽失敗被丟棄", err)

    def test_confirmation_warnings_go_to_stderr_but_not_to_run_status(self):              # AC-R06 的日誌
        path = self.repo.root / CONFIRMATIONS
        data = json.loads(path.read_text(encoding="utf-8"))
        data["confirmations"] = [{**PublicGateRoundTest.BASE, "match": {"company": "quanta", "Company": "x"}},
                                 {**PublicGateRoundTest.BASE, "match": {"company": "quanta"}, "evidence_urls": []}]
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        code, _, err = self.main()
        self.assertEqual(code, 0)
        self.assertIn("確認 #0 的 match 含無法辨識的鍵:Company", err)
        self.assertIn("確認 #1 缺 evidence_type、有效的 evidence_urls", err)              # 既有的確認清單警示也一併印出
        status = json.dumps(self.repo.read("docs/data/run-status.json"), ensure_ascii=False)
        self.assertNotIn("確認 #", status)

    def test_real_fetch_passes_timeout_and_retry_options(self):
        with mock.patch.object(http_fetch, "fetch", return_value="resp") as f:
            self.assertEqual(pipeline.real_fetch("https://x.example/a", timeout=7), "resp")
            self.assertEqual(pipeline.real_fetch("https://x.example/b"), "resp")
        self.assertEqual(f.call_args_list, [
            mock.call("https://x.example/a", timeout=7, retries=2, browser_retry=True, time_left=None, auth_headers=None,
                      expect=None),
            mock.call("https://x.example/b", timeout=http_fetch.DEFAULT_TIMEOUT, retries=2, browser_retry=True,
                      time_left=None, auth_headers=None, expect=None)])

    def test_the_real_fetch_hands_the_expected_format_to_the_fetcher(self):        # M4 第 16 張:回 HTML 才會換瀏覽器標頭
        with mock.patch.object(http_fetch, "fetch", return_value="reply") as inner:
            self.assertEqual(pipeline.real_fetch("https://z", expect="feed"), "reply")
        self.assertEqual(inner.call_args.kwargs["expect"], "feed")

    def test_defaults_are_the_repo_root_the_real_fetch_and_the_clock(self):
        with mock.patch.object(pipeline, "run_round", return_value=pipeline.RoundResult({"items": []},
                                                                                       {"criticalErrors": []})) as rr:
            self.assertEqual(pipeline.main([], stdout=io.StringIO(), stderr=io.StringIO()), 0)
        root, fetch, now = rr.call_args.args
        self.assertEqual((root, fetch), (pipeline.ROOT, pipeline.real_fetch))
        self.assertLess(abs((now - datetime.now(UTC)).total_seconds()), 60)


class SourceDiagnosticsRoundTest(unittest.TestCase):
    """回 HTML 的指紋寫進私有的 `state/source-diagnostics.json`(M4 第 17 張;§7.1 第 22 步)。"""

    URL = twcert.SOURCES_BY_KEY["twcert_news"].url
    TITLE = "Access denied 9f3c"

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)

    def mark(self, n=0, via="default"):
        return {"url": self.URL, "via": via, "status": 200, "ms": 600 + n, "bytes": 512, "server": "",
                "contentType": "text/html", "cfRay": False, "cfMitigated": None, "cookieNames": ["sid"],
                "title": self.TITLE}

    def html(self, *marks):
        return http_fetch.FetchError("html", f"預期 feed 卻收到 HTML 頁面:{self.URL}", 200, html_seen=list(marks))

    def test_html_failures_are_written_with_the_rounds_timestamp(self):
        result = self.repo.run(world(**{self.URL: self.html(self.mark(), self.mark(1, "browser"))}))
        diag = self.repo.read(pipeline.SOURCE_DIAGNOSTICS)
        self.assertIn("cisa_kev", diag.pop("sourceDigests"))
        self.assertIn("news_bleeping", diag.pop("sourceRaw"))                       # M4 第 40 張
        self.assertGreater(diag.pop("destinationsChecked"), 0)
        self.assertEqual(diag.pop("archiveBytesTotal"), sum(m["bytes"] for m in diag.pop("archiveMonths")))   # M4 第 44 張
        self.assertEqual(diag, {"schemaVersion": 1, "generatedAt": result.latest["generatedAt"], "truncated": 0,
                                "htmlResponses": [{**self.mark(), "source": "twcert_news"},
                                                  {**self.mark(1, "browser"), "source": "twcert_news"}],
                                "destinations": [], "destinationsTruncated": 0, "foreignLinks": []})

    def test_a_round_without_html_failures_writes_an_empty_list(self):
        self.repo.run()
        diag = self.repo.read(pipeline.SOURCE_DIAGNOSTICS)
        self.assertEqual((diag["htmlResponses"], diag["truncated"]), ([], 0))

    def test_the_file_is_written_right_after_the_confirmation_diagnostics(self):
        self.repo.run()
        at = self.repo.writes.index("state/confirmation-diagnostics.json")
        self.assertEqual(self.repo.writes[at + 1], pipeline.SOURCE_DIAGNOSTICS)
        self.assertEqual(self.repo.writes[-1], "docs/data/run-status.json")

    def test_the_file_is_private(self):
        self.assertTrue(pipeline.SOURCE_DIAGNOSTICS.startswith("state/"))
        self.assertFalse(pipeline.SOURCE_DIAGNOSTICS.startswith("docs/"))

    def test_more_than_50_fingerprints_are_cut_and_counted(self):
        self.repo.run(world(**{self.URL: self.html(*(self.mark(n) for n in range(53)))}))
        diag = self.repo.read(pipeline.SOURCE_DIAGNOSTICS)
        self.assertEqual(pipeline.SOURCE_DIAGNOSTICS_MAX, 50)
        self.assertEqual(([r["ms"] for r in diag["htmlResponses"]], diag["truncated"]),
                         ([600 + n for n in range(50)], 3))

    # ── 抓取的去向(M4 第 42 張第一階段:只記錄) ──

    def route(self, n=0):
        return {"url": self.URL, "final": f"https://elsewhere.example/landing-{n}", "via": "default", "redirects": 1,
                "hosts": ["www.twcert.org.tw", "elsewhere.example"], "downgraded": False, "peers": ["public", "public"]}

    def routed(self, *routes):
        return http_fetch.FetchError("http", f"HTTP 503:{self.URL}", 503, routes=list(routes))

    def test_routes_are_written_with_their_source(self):
        self.repo.run(world(**{self.URL: self.routed(self.route())}))
        diag = self.repo.read(pipeline.SOURCE_DIAGNOSTICS)
        self.assertEqual((diag["destinations"], diag["destinationsTruncated"]),
                         ([{**self.route(), "source": "twcert_news"}], 0))

    def test_more_than_50_routes_are_cut_and_counted(self):
        self.repo.run(world(**{self.URL: self.routed(*(self.route(n) for n in range(53)))}))
        diag = self.repo.read(pipeline.SOURCE_DIAGNOSTICS)
        self.assertEqual(([r["final"] for r in diag["destinations"]], diag["destinationsTruncated"]),
                         ([self.route(n)["final"] for n in range(50)], 3))

    def test_more_than_50_foreign_links_are_cut(self):
        links = [{"source": "twcert", "scheme": "https", "host": f"h{n}.example"} for n in range(53)]
        run = types.SimpleNamespace(html_fingerprints=[], destinations=[], fetches=1, foreign_links=links)
        self.assertEqual(pipeline.source_diagnostics(run, "t", {}, [], {})["foreignLinks"], links[:50])

    def test_the_shape_from_a_run(self):
        run = types.SimpleNamespace(html_fingerprints=[], destinations=[{"source": "a"}, {"source": "b"}], fetches=7,
                                    foreign_links=[{"source": "twcert", "scheme": "https", "host": "x.example"}])
        sizes = [{"month": "2026-11", "count": 3, "bytes": 700}, {"month": "2026-12", "count": None, "bytes": 41}]
        clocks = {"news_x": {"digest": "f" * 64, "changedAt": "2026-12-29T00:00:00+00:00"}}
        self.assertEqual(pipeline.source_diagnostics(run, "2026-12-30T00:00:00+00:00", {"a": "d"}, sizes, clocks),
                         {"schemaVersion": 1, "generatedAt": "2026-12-30T00:00:00+00:00", "sourceDigests": {"a": "d"},
                          "sourceRaw": clocks,                                              # M4 第 40 張
                          "truncated": 0, "htmlResponses": [],
                          "destinationsChecked": 7, "destinationsTruncated": 0,
                          "destinations": [{"source": "a"}, {"source": "b"}],
                          "foreignLinks": [{"source": "twcert", "scheme": "https", "host": "x.example"}],
                          "archiveMonths": sizes, "archiveBytesTotal": 741})          # M4 第 44 張

    def test_no_archive_months_gives_a_zero_total(self):
        run = types.SimpleNamespace(html_fingerprints=[], destinations=[], fetches=0, foreign_links=[])
        got = pipeline.source_diagnostics(run, "t", {}, [], {})
        self.assertEqual((got["archiveMonths"], got["archiveBytesTotal"]), ([], 0))

    def test_nothing_of_the_routes_reaches_the_public_files(self):
        self.repo.run(world(**{self.URL: self.routed(self.route())}))
        self.assertTrue(self.repo.read(pipeline.SOURCE_DIAGNOSTICS)["destinations"])       # 前提:確實收到
        public = "\n".join(p.read_text(encoding="utf-8") for p in sorted((self.repo.root / "docs").rglob("*"))
                           if p.is_file())
        for marker in ("elsewhere.example", "destinations", "destinationsChecked", "downgraded"):
            self.assertNotIn(marker, public)

    def test_nothing_of_the_fingerprints_reaches_the_public_files(self):
        self.repo.run(world(**{self.URL: self.html(self.mark())}))
        self.assertEqual(self.repo.read(pipeline.SOURCE_DIAGNOSTICS)["htmlResponses"][0]["title"], self.TITLE)  # 前提:確實收到
        public = "\n".join(p.read_text(encoding="utf-8") for p in sorted((self.repo.root / "docs").rglob("*"))
                           if p.is_file())
        for marker in (self.TITLE, "htmlResponses", "cookieNames", "cfMitigated"):
            self.assertNotIn(marker, public)
        row = next(h for h in self.repo.read("docs/data/latest.json")["health"] if h["key"] == "twcert_news")
        self.assertEqual(sorted(row), sorted(["key", "tier", "name_zh", "name_en", "status", "items", "raw", "truncated",
                                              "ms", "http", "error", "degraded", "staleDays", "lastData"]))
        self.assertEqual((row["status"], row["http"]), ("error", 200))


class ArchiveRoundTest(unittest.TestCase):
    """一整輪的月封存(M2 第 03 張;§7.1 第 17 步、§7.2、INV-24)。"""

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)

    def archive_dir(self):
        """暫存儲存庫裡的封存目錄(先建好,讓測試預先放入既有月份)。"""
        folder = self.repo.root / "docs/data/archive"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def assert_archive_contract(self):
        """主流程寫出的封存必須通過 test_committed_data 的同一份契約,否則資料 PR 的驗證會擋下它。"""
        from test_committed_data import archive_violations
        self.assertEqual(archive_violations(self.repo.root / "docs"), [])

    def test_the_month_archive_holds_every_judged_item_including_darkweb_items_past_the_display_cap(self):   # INV-24
        live = live_rows(*({"victim": f"Victim {n:02d} Holdings"} for n in range(65)))   # 超過暗網上限 60 筆
        self.repo.run(world(**{rlive.RECENT_API_URL: live}))
        latest = self.repo.read("docs/data/latest.json")
        self.assertEqual(sum("darkweb" in i["tags"] for i in latest["items"]), 60)     # 顯示清單有截斷
        records = self.repo.read("docs/data/archive/2026-11.json")["items"]
        self.assertEqual(sum("darkweb" in r["tags"] for r in records.values()), 65)
        self.assertEqual(sum(r["sourceKey"] == "cisa_kev" for r in records.values()), 1)
        self.assertEqual(len(records), 66)
        self.assertTrue({i["id"] for i in latest["items"]} <= set(records))
        self.assertTrue(all(k == r["id"] for k, r in records.items()))
        self.assert_archive_contract()

    def test_the_index_lists_every_month_with_its_count_and_the_round_time(self):   # §7.2
        october = {"old": {"id": "old", "date": "2026-10-05T08:00:00+08:00", "tags": [], "corroboration": 1,
                           "sources": [], "firstSeen": "2026-10-05T12:00:00+08:00", "lastSeen": "2026-10-05T12:00:00+08:00"}}
        (self.archive_dir() / "2026-10.json").write_text(json.dumps({"items": october}), encoding="utf-8")
        self.repo.run()
        index = self.repo.read("docs/data/archive/index.json")
        self.assertEqual(index, {"months": [{"month": "2026-10", "count": 1}, {"month": "2026-11", "count": 1}],
                                 "updatedAt": self.repo.read("docs/data/latest.json")["generatedAt"]})
        self.assertNotIn("docs/data/archive/2026-10.json", self.repo.writes)          # 決議 D6:沒有項目進來的月份不改寫

    def seed_month(self, month, iid):
        stamp = f"{month}-05T12:00:00+08:00"
        folder = self.archive_dir()
        record = {"id": iid, "date": stamp, "tags": [], "corroboration": 1, "sources": [], "firstSeen": stamp,
                  "lastSeen": stamp}
        (folder / f"{month}.json").write_text(json.dumps({"items": {iid: record}}), encoding="utf-8")

    def damage_month(self, month):
        (self.archive_dir() / f"{month}.json").write_text("{broken", encoding="utf-8")

    # ── M4 第 44 張:月封存檔的大小(只量與警示)──
    def on_disk(self):
        return {p.stem: p.stat().st_size for p in self.archive_dir().glob("2026-*.json")}

    def test_the_diagnostics_list_every_month_file_with_its_real_size(self):
        self.seed_month("2026-10", "old")                       # 本輪沒有項目進來、不重寫的月份
        self.damage_month("2026-09")                            # 讀不了的月份:檔案還在
        self.repo.run()
        diag = self.repo.read(pipeline.SOURCE_DIAGNOSTICS)
        disk = self.on_disk()
        self.assertEqual(sorted(disk), ["2026-09", "2026-10", "2026-11"])           # 前提
        self.assertEqual(diag["archiveMonths"],
                         [{"month": "2026-09", "count": None, "bytes": disk["2026-09"]},
                          {"month": "2026-10", "count": 1, "bytes": disk["2026-10"]},
                          {"month": "2026-11", "count": 1, "bytes": disk["2026-11"]}])
        self.assertEqual(diag["archiveBytesTotal"], sum(disk.values()))
        index = self.repo.read("docs/data/archive/index.json")["months"]
        self.assertEqual({m["month"]: m["count"] for m in index},
                         {s["month"]: s["count"] for s in diag["archiveMonths"] if s["count"] is not None})

    def test_an_expired_month_is_not_measured(self):
        self.seed_month("2026-05", "gone")                      # 2026-11 的這一輪:5 月整月已過 120 天,本輪刪除
        self.repo.run()
        self.assertIn("刪除 docs/data/archive/2026-05.json", self.repo.writes)       # 前提
        self.assertEqual([s["month"] for s in self.repo.read(pipeline.SOURCE_DIAGNOSTICS)["archiveMonths"]], ["2026-11"])

    def test_no_size_warning_under_the_limit(self):
        self.repo.run()
        self.assertEqual([w for w in self.repo.read("docs/data/run-status.json")["warnings"] if "archive-size" in w], [])

    def test_a_month_over_the_limit_warns_in_public_and_the_round_goes_on(self):
        self.seed_month("2026-10", "old")
        plain = Repo()                                          # 對照組:同樣的既有封存,門檻照預設
        self.addCleanup(plain.close)
        shutil.copytree(self.repo.root / "docs", plain.root / "docs")
        baseline = plain.run()
        size = self.archive_dir().joinpath("2026-10.json").stat().st_size
        with mock.patch.object(pipeline.archive, "MONTH_WARN_BYTES", size - 1):
            result = self.repo.run()
        status = self.repo.read("docs/data/run-status.json")
        sized = [w for w in status["warnings"] if w.startswith("archive-size:")]
        self.assertEqual(len(sized), 2)                         # 10 月(既有)與 11 月(本輪寫出)都超過
        self.assertTrue(sized[0].startswith("archive-size: 2026-10.json "))
        self.assertTrue(sized[1].startswith("archive-size: 2026-11.json "))
        self.assertEqual(sized, [w for w in result.warnings if w.startswith("archive-size:")])   # 日誌與公開的一致
        # 只是警示:收集與發布照常
        self.assertEqual(result.dropped, 0)
        self.assertEqual(self.repo.writes, plain.writes)
        self.assertEqual(self.repo.read("docs/data/latest.json")["items"], plain.read("docs/data/latest.json")["items"])
        self.assertEqual({k: v for k, v in status.items() if k != "warnings"},
                         {k: v for k, v in baseline.run_status.items() if k != "warnings"})
        self.assertEqual(self.repo.read(pipeline.HISTORY)["runs"], plain.read(pipeline.HISTORY)["runs"])

    def test_a_month_exactly_at_the_limit_does_not_warn(self):
        self.repo.run()
        size = self.on_disk()["2026-11"]
        other = Repo()
        self.addCleanup(other.close)
        with mock.patch.object(pipeline.archive, "MONTH_WARN_BYTES", size):
            other.run()
        self.assertEqual([w for w in other.read("docs/data/run-status.json")["warnings"] if "archive-size" in w], [])
        with mock.patch.object(pipeline.archive, "MONTH_WARN_BYTES", size - 1):
            other.run()
        self.assertEqual(len([w for w in other.read("docs/data/run-status.json")["warnings"] if "archive-size" in w]), 1)

    def test_an_archived_record_that_cannot_be_rejudged_is_kept_and_the_round_goes_on(self):   # INV-16;M4 第 21 張
        stamp = "2026-10-05T12:00:00+08:00"                    # 120 天內會重判;本輪沒有項目歸這個月
        record = {"id": "bad", "date": stamp, "title": "Acme 資安事件", "summary": 123, "url": "https://example.com/bad",
                  "sourceKey": "news_ithome", "tier": 4, "tags": [], "corroboration": 1, "sources": [],
                  "firstSeen": stamp, "lastSeen": stamp}
        (self.archive_dir() / "2026-10.json").write_text(json.dumps({"items": {"bad": record}}), encoding="utf-8")
        self.repo.run()
        warnings = self.repo.read("docs/data/run-status.json")["warnings"]
        self.assertEqual([w for w in warnings if "重判" in w], ["封存重判失敗 1 筆,沿用原判定(TypeError;第一筆 bad)"])
        self.assertNotIn("docs/data/archive/2026-10.json", self.repo.writes)          # 原紀錄沒變,該月不改寫
        self.assertEqual(self.repo.read("docs/data/archive/2026-10.json")["items"]["bad"], record)

    def test_a_carry_candidate_that_cannot_be_rejudged_is_not_carried_and_the_round_goes_on(self):   # INV-16;M4 第 21 張
        self.repo.run()
        latest = self.repo.read("docs/data/latest.json")
        bad = {"id": "v1", "title": "Quanta server BMC vulnerability CVE-2026-1234 patched", "summary": 123,
               "url": "https://example.com/v1", "date": "2026-11-09T01:00:00+00:00", "sourceKey": "news_ithome", "tier": 4,
               "tags": [], "sources": [], "corroboration": 1}                  # 監控名單廠商的漏洞、30 天內:延續的候選
        (self.repo.root / "docs/data/latest.json").write_text(json.dumps({**latest, "items": [*latest["items"], bad]}),
                                                               encoding="utf-8")
        self.repo.run(now=NOW + timedelta(hours=11))
        warnings = self.repo.read("docs/data/run-status.json")["warnings"]
        self.assertEqual([w for w in warnings if "重判" in w], ["延續重判失敗 1 筆,本輪不延續(TypeError;第一筆 v1)"])
        self.assertNotIn("v1", {i["id"] for i in self.repo.read("docs/data/latest.json")["items"]})

    def test_an_unreadable_month_becomes_a_public_warning(self):   # 決議 D3
        self.damage_month("2026-10")
        self.repo.run()
        warnings = self.repo.read("docs/data/run-status.json")["warnings"]
        self.assertEqual([w for w in warnings if "封存" in w], ["封存 2026-10 無法讀取(JSONDecodeError),本輪不改寫該月"])

    def test_an_unreadable_month_is_neither_rewritten_nor_listed_in_the_index(self):   # 決議 D3;索引照舊系統
        self.damage_month("2026-11")
        self.repo.run()
        dates_this_round = [i["date"] for i in self.repo.read("docs/data/latest.json")["items"]]
        self.assertIn("2026-11-08T00:00:00+00:00", dates_this_round)   # 前提:本輪確實有項目歸這個月(臺北 11/08 08:00)
        self.assertEqual((self.repo.root / "docs/data/archive/2026-11.json").read_text(encoding="utf-8"), "{broken")
        self.assertNotIn("docs/data/archive/2026-11.json", self.repo.writes)
        self.assertEqual(self.repo.read("docs/data/archive/index.json")["months"], [])

    def test_an_archived_record_that_cannot_be_masked_counts_as_dropped(self):   # AC-G09:呼叫端不得忽略 dropped
        self.seed_month("2026-11", "bad")           # 既有紀錄不經 screen(),寫出時才第一次遮蔽
        real = write_gate.pii.mask_item

        def mask(item):
            if item.get("id") == "bad":
                raise RuntimeError("boom")
            return real(item)

        with mock.patch.object(write_gate.pii, "mask_item", side_effect=mask):
            result = self.repo.run()
        self.assertEqual(result.dropped, 1)
        self.assertIn("1 個項目因遮蔽失敗被丟棄", self.repo.read("docs/data/run-status.json")["warnings"])
        self.assertNotIn("bad", self.repo.read("docs/data/archive/2026-11.json")["items"])
        self.assertEqual(self.repo.read("docs/data/archive/index.json")["months"],
                         [{"month": "2026-11", "count": 1}])                     # 索引筆數與寫出的檔案一致

    def test_an_unreadable_month_past_the_retention_is_still_removed(self):   # 過期就刪,不必等人工修復
        self.damage_month("2026-06")
        self.repo.run()
        self.assertFalse((self.repo.root / "docs/data/archive/2026-06.json").exists())
        self.assertIn("刪除 docs/data/archive/2026-06.json", self.repo.writes)

    def test_the_written_tree_with_the_archive_passes_the_gate_and_archived_darkweb_records_are_masked(self):
        self.seed_month("2026-10", "old")
        live = live_rows({"victim": "Quanta Computer Inc", "country": "TW",
                          "description": "Quanta Computer Inc: mail it@quanta.corp, call +886 2 2345 6789"})
        self.repo.run(world(**{rlive.RECENT_API_URL: live}))
        folder = self.repo.root / "docs/data/archive"
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["2026-10.json", "2026-11.json", "index.json"])
        findings = public_gate.check_public_tree(self.repo.root / "docs",
                                                 [self.repo.root / "confirmations", self.repo.root / "state"])
        self.assertEqual([str(f) for f in findings], [])
        [record] = [r for r in self.repo.read("docs/data/archive/2026-11.json")["items"].values() if "darkweb" in r["tags"]]
        self.assertRegex(record["victimName"], VICTIM_MASK)
        self.assertIn("[email 已遮蔽#", record["summary"])
        self.assertNotIn("quanta computer inc", json.dumps(record, ensure_ascii=False).casefold())
        self.assert_archive_contract()

    def test_months_past_the_retention_are_removed_through_the_gate_and_dropped_from_the_index(self):   # §5.1、D2
        self.seed_month("2026-06", "june")         # NOW 往前 120 天是臺北 7/13 12:00:6 月整月過期,7 月沒有
        self.seed_month("2026-07", "july")
        self.repo.run()
        folder = self.repo.root / "docs/data/archive"
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["2026-07.json", "2026-11.json", "index.json"])
        self.assertEqual([m["month"] for m in self.repo.read("docs/data/archive/index.json")["months"]],
                         ["2026-07", "2026-11"])
        self.assertEqual(self.repo.writes[:3], ["docs/data/archive/2026-11.json", "刪除 docs/data/archive/2026-06.json",
                                                "docs/data/archive/index.json"])



RAW_VICTIM = "Northwind Fabrication Ltd"
RAW_CLAIM_ID = claims.claim_id("qilin", RAW_VICTIM)      # 依現行規則算出:假 id 會被 id 遷移改掉(M2 第 13 張)
RAW_STRINGS = ("northwind fabrication", "ops@northwind.corp", "dc01.northwind.corp", "+886 2 2345 6789")


def raw_claim(stamp, **extra):
    """既有檔案裡一筆沒遮蔽過的暗網紀錄(規則升級前寫下,或自舊系統帶來):原名、個資樣式、未命中名單卻留著簡介。
    預設沒有 `tags`:封存重判認為它殘缺而不動它,所以它所在的月份只有個資清理會去改寫。"""
    return {"id": RAW_CLAIM_ID, "date": stamp, "sourceKey": "ransomware_live", "corroboration": 1, "sources": [],
            "title": f"{RAW_VICTIM} — 遭 qilin 勒索集團公布於 leak site,聯絡 ops@northwind.corp",
            "summary": f"{RAW_VICTIM}: dc01.northwind.corp, call +886 2 2345 6789", "victimName": RAW_VICTIM,
            "group": "qilin", "firstSeen": stamp, "lastSeen": stamp, **extra}


class PiiCleanupRoundTest(unittest.TestCase):
    """既有封存、歷史與上一輪裡的個資,下一輪自動清理(M2 第 15 張;AC-P02、§10.3、§7.1 第 2 步、L1-03)。"""

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)

    def seed(self, rel, payload):
        path = self.repo.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def assert_nothing_raw_landed(self):
        landed = self.repo.landed()
        for raw in RAW_STRINGS:
            self.assertNotIn(raw, landed)

    def test_an_unmasked_record_in_a_month_nothing_else_touches_is_cleaned(self):   # AC-P02
        stamp = "2026-10-05T12:00:00+08:00"
        self.seed("docs/data/archive/2026-10.json", {"items": {RAW_CLAIM_ID: raw_claim(stamp)}})
        self.repo.run()                                   # 本輪只有 11 月的 KEV 項目:10 月沒有項目進來、也沒有重判
        record = self.repo.read("docs/data/archive/2026-10.json")["items"][RAW_CLAIM_ID]
        self.assertRegex(record["victimName"], VICTIM_MASK)
        self.assertEqual(record["summary"], "")           # 未命中監控名單:簡介不落地(AC-P13)
        self.assertIn("[email 已遮蔽#", record["title"])
        self.assert_nothing_raw_landed()

    def test_an_event_title_already_in_the_history_is_cleaned_even_when_its_item_is_gone(self):   # AC-P02
        # 事件紀錄沒有 tags/sourceKey,寫檔出口認不出它;項目本輪沒出現、封存裡也沒有,所以沒有東西會重建這筆事件
        event = {"date": "2026-11-01", "kinds": ["ransomLeak"], "priority": "P1", "companies": [],
                 "title": "[受害者 已遮蔽#a1b2c3] — 聯絡 ops@northwind.corp 或 dc01.northwind.corp"}
        self.seed("docs/data/history.json", {"schemaVersion": 1, "runs": [], "events": {"claim-gone": event},
                                            "sourceLastKept": {}, "sourceFirstSeen": {}})
        self.repo.run()
        title = self.repo.read("docs/data/history.json")["events"]["claim-gone"]["title"]
        self.assertIn("[email 已遮蔽#", title)
        self.assertIn("[內部主機名 已遮蔽#", title)
        self.assertIn("[受害者 已遮蔽#a1b2c3]", title)      # 既有遮罩不再被雜湊
        self.assert_nothing_raw_landed()

    def test_an_unmasked_claim_in_the_previous_round_does_not_reach_any_file(self):   # L1-03
        # 上一輪檔案在遮蔽規則升級前寫下:本輪兩個聚合器都不再列出這筆宣稱,回填、延續、升降級比較都不得把內容帶回來
        claim = raw_claim("2026-11-09T08:00:00+08:00", tags=["darkweb", "ransom", "leak"],
                          priority="P1", confidence="unverified")
        self.seed("docs/data/latest.json", {"generatedAt": "2026-11-09T19:00:00+08:00", "items": [claim]})
        previous, _ = pipeline.read_previous(self.repo.root / "docs/data/latest.json")
        self.assertEqual([i["victimName"] for i in previous.items], [RAW_VICTIM])     # 前提:上一輪確實讀得到這筆原名
        self.repo.run()
        self.assertEqual([i for i in self.repo.read("docs/data/latest.json")["items"] if "darkweb" in i["tags"]], [])
        self.assert_nothing_raw_landed()

    def test_a_legacy_format_month_with_raw_victims_is_cleaned(self):   # 舊系統月封存:原名、leak site 原文、沒有 sourceTags
        stamp = "2026-10-05T12:00:00+08:00"
        claim = raw_claim(stamp, tags=["darkweb", "ransom", "leak"], priority="P1")
        self.seed("docs/data/archive/2026-10.json", {"items": {RAW_CLAIM_ID: claim}})
        self.repo.run()
        record = self.repo.read("docs/data/archive/2026-10.json")["items"][RAW_CLAIM_ID]
        self.assertRegex(record["victimName"], VICTIM_MASK)
        self.assertEqual(record["summary"], "")
        self.assert_nothing_raw_landed()

    def test_a_month_that_is_already_clean_is_not_rewritten(self):   # 決議 D6 不因清理而破:沒有東西要清就不改寫
        self.repo.run(world(**{rlive.RECENT_API_URL: live_rows({"victim": RAW_VICTIM})}))   # 11 月:寫檔出口遮過的暗網紀錄
        path = self.repo.root / "docs/data/archive/2026-11.json"
        before = path.read_bytes()
        self.assertIn("已遮蔽#", before.decode("utf-8"))                                    # 前提:裡面確實有暗網紀錄
        del self.repo.writes[:]
        self.repo.run(world(**{cisa_kev.KEV_URL: kev_catalog()}), now=NOW + timedelta(hours=1))   # 本輪沒有任何項目
        self.assertNotIn("docs/data/archive/2026-11.json", self.repo.writes)
        self.assertEqual(path.read_bytes(), before)

    def test_a_record_that_cannot_be_cleaned_is_dropped_with_a_privacy_warning_and_the_round_goes_on(self):
        # §7.1 第 2 步:清理失敗只記 privacy 警示、不中止;AC-G09:清不了的紀錄不得留在檔案裡
        stamp = "2026-10-05T12:00:00+08:00"
        self.seed("docs/data/archive/2026-10.json", {"items": {RAW_CLAIM_ID: raw_claim(stamp)}})
        real = write_gate.pii.mask_item

        def mask(item):
            if item.get("id") == RAW_CLAIM_ID:
                raise RuntimeError("boom")
            return real(item)

        with mock.patch.object(write_gate.pii, "mask_item", side_effect=mask):
            result = self.repo.run()
        warnings = self.repo.read("docs/data/run-status.json")["warnings"]
        self.assertIn("privacy: 封存有 1 筆紀錄無法清理,寫出時丟棄(已計入遮蔽失敗的丟棄數)", warnings)
        self.assertEqual(result.dropped, 1)
        self.assertEqual(self.repo.read("docs/data/archive/2026-10.json")["items"], {})
        self.assertEqual(len(self.repo.read("docs/data/latest.json")["items"]), 1)      # 整輪照常:KEV 項目照樣寫出
        self.assert_nothing_raw_landed()


class HistoryRoundTest(unittest.TestCase):
    """一整輪的歷史檔(M2 第 04 張;§5.1、§5.7、§7.1 第 18、21 步;決議 H3、H4)。"""

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)

    def assert_history_contract(self):
        """主流程寫出的歷史檔必須通過 test_committed_data 的同一份契約,否則資料 PR 的驗證會擋下它。"""
        from test_committed_data import history_violations
        self.assertEqual(history_violations(self.repo.root / "docs", self.repo.read("docs/data/latest.json")), [])

    def test_each_round_adds_a_run_summary_and_latest_carries_the_latest_twelve(self):
        self.repo.run()
        self.repo.run(now=NOW + timedelta(hours=12))
        hist = self.repo.read("docs/data/history.json")
        latest, status = self.repo.read("docs/data/latest.json"), self.repo.read("docs/data/run-status.json")
        self.assertEqual(hist["schemaVersion"], 1)
        self.assertEqual([r["ts"] for r in hist["runs"]], ["2026-11-10T12:00:00+08:00", "2026-11-11T00:00:00+08:00"])
        self.assertEqual(hist["runs"][-1], {"ts": latest["generatedAt"], "kpis": latest["kpis"],
                                            "newCounts": latest["newCounts"], "prioCounts": latest["prioCounts"],
                                            "confCounts": latest["confCounts"], "ok": status["sourcesOk"],
                                            "total": status["sourcesTotal"]})            # 決議 H3:與同輪輸出一致
        self.assertEqual(latest["runsSummary"], hist["runs"])                            # 不足 12 輪時全給
        self.assert_history_contract()

    def test_a_damaged_history_aborts_the_round_before_any_write(self):   # AC-O02、INV-29、決議 H1
        path = self.repo.root / "docs/data/history.json"
        path.parent.mkdir(parents=True)
        path.write_text("{broken", encoding="utf-8")
        with self.assertRaises(pipeline.Abort):
            self.repo.run()
        self.assertEqual(self.repo.writes, [])
        self.assertEqual(path.read_text(encoding="utf-8"), "{broken")                  # 不被改寫:留待人工自 git 還原
        out, err = io.StringIO(), io.StringIO()
        code = pipeline.main([], root=self.repo.root, fetch=serving(world()), now=NOW, stdout=out, stderr=err)
        self.assertEqual((code, out.getvalue()), (2, ""))
        self.assertIn("history.json 無法解析", err.getvalue())
        self.assertNotIn("私有輸入", err.getvalue())                                    # 訊息指出真正的原因

    def test_a_history_field_with_a_wrong_type_becomes_a_public_warning_and_the_round_goes_on(self):   # INV-29
        path = self.repo.root / "docs/data/history.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"runs": ["x"], "events": {}}), encoding="utf-8")
        self.repo.run()
        self.assertIn("history.json 有 1 筆輪次摘要格式錯誤(不是物件或 ts 不是字串),已略過", self.repo.read("docs/data/run-status.json")["warnings"])
        self.assertEqual(len(self.repo.read("docs/data/history.json")["runs"]), 1)    # 壞的那筆不留,本輪照常記一筆

    def test_the_legacy_freshness_state_moves_into_the_history_and_is_removed(self):   # 決議 H2、H7
        legacy = {"lastKept": {"twcert_news": "2026-11-05T07:38:01+00:00"},
                  "firstSeen": {"cisa_kev": "2026-11-01T07:38:01+00:00", "twcert_news": "2026-11-01T07:38:01+00:00"}}
        path = self.repo.root / "state/source-freshness.json"
        path.write_text(json.dumps(legacy), encoding="utf-8")
        self.repo.run()
        hist = self.repo.read("docs/data/history.json")
        self.assertEqual(hist["sourceFirstSeen"]["cisa_kev"], "2026-11-01T07:38:01+00:00")      # 沒有被重設成本輪
        self.assertEqual(hist["sourceLastKept"]["twcert_news"], "2026-11-05T07:38:01+00:00")    # 本輪 0 筆:沿用舊值
        self.assertFalse(path.exists())
        at = self.repo.writes.index("docs/data/history.json")
        self.assertEqual(self.repo.writes[at + 1], "刪除 state/source-freshness.json")           # 歷史寫出後才刪

    def test_the_full_write_order_with_a_legacy_file_and_the_tree_passes_the_gate(self):   # 決議 H7、§7.1、INV-30
        (self.repo.root / "state/source-freshness.json").write_text('{"lastKept": {}, "firstSeen": {}}', encoding="utf-8")
        self.repo.run()
        self.assertEqual(self.repo.writes, ["docs/data/archive/2026-11.json", "docs/data/archive/index.json",
                                            "docs/data/latest.json", "docs/data/history.json",
                                            "刪除 state/source-freshness.json", "state/kev-ransom-flags.json",
                                            "state/confirmation-diagnostics.json", "state/source-diagnostics.json",
                                            "state/source-ledger-auto.json",
                                            "docs/data/run-status.json"])
        findings = public_gate.check_public_tree(self.repo.root / "docs",
                                                 [self.repo.root / "confirmations", self.repo.root / "state"])
        self.assertEqual([str(f) for f in findings], [])
        self.assert_history_contract()


class DedupeRoundTest(unittest.TestCase):
    """跨來源去重接進一整輪(§6.10、§7.1 第 14 步;M2 第 12 張 S3)。"""

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)

    def feeds(self, *sources):
        feed = one_item_feed("Quanta hit by ransomware attack", "https://example.com/quanta-story",
                             "Mon, 09 Nov 2026 08:00:00 GMT")
        return world(**{news_rss.SOURCES[n].urls[0]: feed for n in sources})

    def test_two_feeds_carrying_one_story_give_one_card_with_both_sources(self):
        self.repo.run(self.feeds(0, 1))
        cards = [i for i in self.repo.read("docs/data/latest.json")["items"] if i["url"] == "https://example.com/quanta-story"]
        self.assertEqual(len(cards), 1)
        [card] = cards
        self.assertEqual(card["sourceKey"], news_rss.SOURCES[0].spec.key, "同級來源:先收集的留下")
        self.assertEqual(len(card["sources"]), 2)
        self.assertEqual((card["corroboration"], len(card["mergedIds"])), (1, 1))

    def test_derived_tags_brought_by_a_merged_card_are_recomputed_from_the_kept_card(self):   # 決議 E1:先剝衍生標籤
        link = "https://example.com/acme-story"
        feeds = {news_rss.SOURCES[0].urls[0]: one_item_feed("Acme hit by ransomware attack", link, "Mon, 09 Nov 2026 08:00:00 GMT"),
                 news_rss.SOURCES[1].urls[0]: one_item_feed("Taiwan maker Acme hit by ransomware attack", link,
                                                            "Mon, 09 Nov 2026 08:00:00 GMT")}
        alone = Repo()
        self.addCleanup(alone.close)
        alone.run(world(**{news_rss.SOURCES[1].urls[0]: feeds[news_rss.SOURCES[1].urls[0]]}))
        [b] = [i for i in alone.read("docs/data/latest.json")["items"] if i["url"] == link]
        self.assertIn("taiwan", b["tags"], "前提:第二張卡單獨判定時帶 taiwan")
        self.repo.run(world(**feeds))
        [card] = [i for i in self.repo.read("docs/data/latest.json")["items"] if i["url"] == link]
        self.assertEqual((card["title"], len(card["sources"]), card["mergedIds"]), ("Acme hit by ransomware attack", 2, [b["id"]]),
                         "前提:留下先收集的那張,第二張確實併進來")
        self.assertNotIn("taiwan", card["tags"])

    def test_dedupe_runs_before_transition_so_the_merged_card_is_not_new(self):
        self.repo.run(self.feeds(0))
        self.repo.run(self.feeds(0, 1), now=NOW + timedelta(hours=1))
        latest = self.repo.read("docs/data/latest.json")
        [card] = [i for i in latest["items"] if i["url"] == "https://example.com/quanta-story"]
        self.assertEqual((len(card["sources"]), len(card["mergedIds"])), (2, 1), "前提:第二輪確實發生合併")
        self.assertEqual(card["transitionStatus"], "ONGOING")
        self.assertEqual(latest["newCounts"]["total"], 0)

    def test_a_card_absorbed_after_standing_alone_last_round_is_neither_new_nor_counted_twice(self):   # 決議 E5
        self.repo.run(self.feeds(1))                                         # 上一輪只有第二個來源:它自己成卡
        [alone] = [i for i in self.repo.read("docs/data/latest.json")["items"] if i["url"] == "https://example.com/quanta-story"]
        self.repo.run(self.feeds(0, 1), now=NOW + timedelta(hours=1))      # 這一輪先收集的來源也有:它被併入新主卡
        latest = self.repo.read("docs/data/latest.json")
        [card] = [i for i in latest["items"] if i["url"] == "https://example.com/quanta-story"]
        self.assertEqual((card["mergedIds"], card["id"] != alone["id"]), ([alone["id"]], True), "前提:主卡是新 id")
        self.assertEqual((card["transitionStatus"], card["isNew"], latest["newCounts"]["total"]), ("ONGOING", False, 0))
        events = self.repo.read("docs/data/history.json")["events"]
        self.assertEqual(sorted(events), [card["id"]], "被併入者的事件移除,同一事實只算一件")
        self.assertEqual(latest["kpis"]["big5"], 1)


def kev_rows(*rows):
    """`(cve, dateAdded, 旗標)` → KEV 目錄回應(其他欄位固定)。"""
    out = [{"cveID": c, "vendorProject": "Acme", "product": "Widget", "vulnerabilityName": f"{c} bug", "dateAdded": added,
            "shortDescription": "desc", "requiredAction": "patch", "dueDate": "2026-12-31", "knownRansomwareCampaignUse": flag,
            "notes": "", "cwes": []} for c, added, flag in rows]
    return json.dumps({"title": "t", "catalogVersion": "v", "count": len(out), "vulnerabilities": out}).encode()


class KevFlipRoundTest(unittest.TestCase):
    """KEV 勒索旗標翻轉的一整輪(§6.5.1、§7.1 第 21 步;AC-V01、V02;M2 第 11 張)。"""
    OLD = "CVE-2026-0800"
    FLAGS = "state/kev-ransom-flags.json"

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)

    def kev(self, *rows, now=NOW):
        self.repo.writes.clear()
        return self.repo.run(world(**{cisa_kev.KEV_URL: kev_rows(("CVE-2026-0001", "2026-11-08", "Unknown"), *rows)}), now=now)

    def test_ac_v01_an_old_entry_flipped_to_known_is_back_as_p0_and_its_archived_card_is_upgraded_in_place(self):
        self.kev((self.OLD, "2026-08-01", "Unknown"), now=datetime(2026, 8, 2, 4, 0, tzinfo=UTC))   # 收錄當時進封存
        self.kev((self.OLD, "2026-08-01", "Unknown"))                                    # 已在 60 天外:只更新基準
        oid = make_id("kev", self.OLD)
        self.assertNotIn(oid, {i["id"] for i in self.repo.read("docs/data/latest.json")["items"]})
        later = NOW + timedelta(hours=1)
        self.kev((self.OLD, "2026-08-01", "Known"), now=later)
        [it] = [i for i in self.repo.read("docs/data/latest.json")["items"] if i["id"] == oid]
        self.assertEqual((it["priority"], it["priorityRule"], it["transitionStatus"]), ("P0", "R-KEV-RANSOM", "ESCALATED"))
        self.assertEqual(it["kevRansomFlip"], {"detectedAt": later.isoformat(), "dateAdded": "2026-08-01"})
        self.assertEqual(self.repo.read("docs/data/archive/2026-08.json")["items"][oid]["priority"], "P0", "原月份就地升級")
        self.assertNotIn(oid, self.repo.read("docs/data/archive/2026-11.json")["items"])
        self.assertEqual(self.repo.read(self.FLAGS)["flips"], {self.OLD: later.isoformat()})

    def test_the_snapshot_goes_through_the_write_gate_and_holds_the_whole_catalog(self):
        self.kev((self.OLD, "2025-01-01", "Known"))
        self.assertIn(self.FLAGS, self.repo.writes)
        snap = self.repo.read(self.FLAGS)
        self.assertEqual(snap, {"updatedAt": NOW.isoformat(), "flags": {"CVE-2026-0001": "Unknown", self.OLD: "Known"}, "flips": {}})

    def test_ac_v02_a_failed_catalog_leaves_the_snapshot_untouched(self):
        self.kev((self.OLD, "2025-01-01", "Known"))
        before = (self.repo.root / self.FLAGS).read_bytes()
        self.repo.writes.clear()
        failed = http_fetch.FetchError("network", "x")
        self.repo.run(world(**{cisa_kev.KEV_URL: failed, cisa_kev.KEV_MIRROR_URL: failed}), now=NOW + timedelta(hours=1))
        self.assertNotIn(self.FLAGS, self.repo.writes)
        self.assertEqual((self.repo.root / self.FLAGS).read_bytes(), before)

    def test_a_failed_catalog_keeps_a_known_flip_on_the_board(self):                           # §6.5.1「自偵測起補回」
        self.kev((self.OLD, "2026-08-01", "Unknown"), now=datetime(2026, 8, 2, 4, 0, tzinfo=UTC))
        self.kev((self.OLD, "2026-08-01", "Unknown"))
        self.kev((self.OLD, "2026-08-01", "Known"), now=NOW + timedelta(hours=1))
        failed = http_fetch.FetchError("network", "x")
        self.repo.run(world(**{cisa_kev.KEV_URL: failed, cisa_kev.KEV_MIRROR_URL: failed}), now=NOW + timedelta(hours=2))
        [it] = [i for i in self.repo.read("docs/data/latest.json")["items"] if i["id"] == make_id("kev", self.OLD)]
        self.assertEqual((it["priority"], it["transitionStatus"]), ("P0", "ONGOING"))

    def test_a_damaged_snapshot_is_still_warned_about_when_the_catalog_fails(self):          # 決議 F3
        (self.repo.root / "state").mkdir(exist_ok=True)
        (self.repo.root / self.FLAGS).write_text("{broken", encoding="utf-8")
        failed = http_fetch.FetchError("network", "x")
        self.repo.run(world(**{cisa_kev.KEV_URL: failed, cisa_kev.KEV_MIRROR_URL: failed}))
        status = self.repo.read("docs/data/run-status.json")
        self.assertTrue(any(w.startswith("cisa_kev: KEV 勒索旗標快照無法解析") for w in status["warnings"]), status["warnings"])
        self.assertEqual((self.repo.root / self.FLAGS).read_text(encoding="utf-8"), "{broken", "KEV 失敗時不動快照")

    def test_an_anomaly_is_a_degraded_note_and_a_run_status_warning(self):                      # §6.5.1
        self.kev((self.OLD, "2025-01-01", "Known"))
        self.kev((self.OLD, "2025-01-01", "Unknown"), now=NOW + timedelta(hours=1))           # 上輪有 Known、本輪 0
        status = self.repo.read("docs/data/run-status.json")
        self.assertTrue(any(w.startswith("cisa_kev: KEV 勒索旗標結構異常") for w in status["warnings"]), status["warnings"])
        [health] = [h for h in self.repo.read("docs/data/latest.json")["health"] if h["key"] == "cisa_kev"]
        self.assertIn("KEV 勒索旗標結構異常", health["degraded"])
        self.assertEqual(self.repo.read(self.FLAGS)["flags"][self.OLD], "Known", "保留上一輪基準")

    def test_a_damaged_snapshot_is_warned_about_and_rebuilt(self):                             # 決議 F3
        (self.repo.root / "state").mkdir(exist_ok=True)
        (self.repo.root / self.FLAGS).write_text("{broken", encoding="utf-8")
        self.kev((self.OLD, "2025-01-01", "Known"))
        status = self.repo.read("docs/data/run-status.json")
        self.assertTrue(any("KEV 勒索旗標快照無法解析" in w for w in status["warnings"]), status["warnings"])
        self.assertEqual(self.repo.read(self.FLAGS)["flags"][self.OLD], "Known")
        self.assertNotIn(make_id("kev", self.OLD), {i["id"] for i in self.repo.read("docs/data/latest.json")["items"]})


class TransitionRoundTest(unittest.TestCase):
    """一整輪的升降級與 NEW(M2 第 05 張;§6.9、§7.1 第 15、17 步、INV-25、AC-T05、AC-T06)。"""

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)

    def latest(self):
        return self.repo.read("docs/data/latest.json")

    def by_cve(self):
        return {i["cve"]: i for i in self.latest()["items"] if i["sourceKey"] == "cisa_kev"}

    def test_the_first_round_flags_nothing_new_and_the_next_round_flags_only_what_appeared(self):
        self.repo.run(world(**{cisa_kev.KEV_URL: kev_catalog("CVE-2026-0001")}), now=NOW)
        first = self.by_cve()["CVE-2026-0001"]
        self.assertEqual((first["transitionStatus"], first["isNew"]), ("NEW", False))   # 已知集合為空:不標 NEW
        self.assertEqual(self.latest()["newCounts"]["total"], 0)
        self.repo.run(world(**{cisa_kev.KEV_URL: kev_catalog("CVE-2026-0001", "CVE-2026-0002")}),
                      now=NOW + timedelta(hours=12))
        got = self.by_cve()
        self.assertEqual((got["CVE-2026-0001"]["transitionStatus"], got["CVE-2026-0001"]["isNew"]), ("ONGOING", False))
        self.assertEqual((got["CVE-2026-0002"]["transitionStatus"], got["CVE-2026-0002"]["isNew"]), ("NEW", True))
        self.assertEqual(self.latest()["newCounts"]["total"], 1)

    def test_the_archive_keeps_the_transition_but_not_the_per_round_new_flag(self):   # §6.9、S-e;同舊系統封存
        self.repo.run(now=NOW)
        self.repo.run(world(**{cisa_kev.KEV_URL: kev_catalog("CVE-2026-0001", "CVE-2026-0002")}), now=NOW + timedelta(hours=12))
        records = self.repo.read("docs/data/archive/2026-11.json")["items"]
        fresh = next(r for r in records.values() if r.get("cve") == "CVE-2026-0002")
        self.assertTrue(self.by_cve()["CVE-2026-0002"]["isNew"], "前提:latest.json 標了 NEW")
        self.assertEqual(fresh["transitionStatus"], "NEW")
        self.assertEqual(fresh["transition"]["toPriority"], fresh["priority"])
        self.assertNotIn("isNew", fresh)

    def test_kev_items_back_after_a_failed_round_are_compared_with_the_archive_not_flagged_new(self):   # AC-T05、INV-25
        table = world(**{cisa_kev.KEV_URL: kev_catalog("CVE-2026-0001", "CVE-2026-0002")})
        self.repo.run(table, now=NOW)
        before = {c: i["priority"] for c, i in self.by_cve().items()}
        self.repo.run(world(**{cisa_kev.KEV_URL: http_fetch.FetchError("network", "連線失敗")}), now=NOW + timedelta(hours=12))
        self.assertEqual(self.by_cve(), {}, "前提:失敗那一輪的 latest.json 沒有 KEV 項目")
        self.repo.run(table, now=NOW + timedelta(days=1))
        got = self.by_cve()
        self.assertEqual({c: (i["transitionStatus"], i["isNew"]) for c, i in got.items()},
                         {"CVE-2026-0001": ("ONGOING", False), "CVE-2026-0002": ("ONGOING", False)})
        # AC-T05「不得整批判 NEW/P1」:優先序沿用斷線前的判定,前值取自封存(不是空的基準)
        self.assertEqual({c: (i["priority"], i["transition"]["fromPriority"]) for c, i in got.items()},
                         {c: (p, p) for c, p in before.items()})
        self.assertEqual(self.latest()["newCounts"], {"P0": 0, "P1": 0, "total": 0})

    def test_with_the_archive_month_unreadable_last_round_is_still_the_baseline(self):   # INV-25;封存損毀時
        self.repo.run(world(**{cisa_kev.KEV_URL: kev_catalog("CVE-2026-0001")}), now=NOW)
        (self.repo.root / "docs/data/archive/2026-11.json").write_text("{broken", encoding="utf-8")
        result = self.repo.run(world(**{cisa_kev.KEV_URL: kev_catalog("CVE-2026-0001", "CVE-2026-0002")}),
                               now=NOW + timedelta(hours=12))
        self.assertTrue(any("封存 2026-11 無法讀取" in w for w in result.run_status["warnings"]), "前提:封存讀不了")
        got = self.by_cve()
        self.assertEqual((got["CVE-2026-0001"]["transitionStatus"], got["CVE-2026-0001"]["isNew"]), ("ONGOING", False))
        self.assertEqual((got["CVE-2026-0002"]["transitionStatus"], got["CVE-2026-0002"]["isNew"]), ("NEW", True))

    def test_darkweb_claims_cut_by_the_display_cap_are_not_new_when_they_come_back(self):   # AC-T06、INV-24、INV-25
        def rows(ns):     # 編號越大越舊:上限截掉的是最舊的 5 筆(60～64)
            return live_rows(*({"victim": f"Victim {n:02d} Holdings",
                                "discovered": (datetime(2026, 11, 9, 8) - timedelta(hours=n)).strftime("%Y-%m-%d %H:%M:%S")}
                               for n in ns))
        self.repo.run(world(**{rlive.RECENT_API_URL: rows(range(65))}), now=NOW)
        shown_first = {i["id"] for i in self.latest()["items"] if "darkweb" in i["tags"]}
        self.assertEqual(len(shown_first), 60, "前提:第一輪有 5 筆被上限截掉")
        self.repo.run(world(**{rlive.RECENT_API_URL: rows(range(60, 65))}), now=NOW + timedelta(hours=12))
        back = [i for i in self.latest()["items"] if "darkweb" in i["tags"]]
        self.assertEqual(len(back), 5)
        self.assertFalse({i["id"] for i in back} & shown_first, "前提:回來的 5 筆上一輪不在顯示清單")
        self.assertEqual({(i["transitionStatus"], i["isNew"]) for i in back}, {("ONGOING", False)})
        self.assertEqual(self.latest()["newCounts"]["total"], 0)



class KpiRoundTest(unittest.TestCase):
    """一整輪的 KPI 與歷史事件(M2 第 07 張;§6.8、§5.7、§7.1 第 18 步)。"""

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)

    def news_world(self, title, summary="", pub=None, **overrides):
        feed = one_item_feed(title, "https://example.com/quanta", pub or "Mon, 09 Nov 2026 08:00:00 GMT")
        return world(**{news_rss.SOURCES[0].urls[0]: feed}, **overrides)

    def test_a_lost_event_stops_publication_even_if_the_kpis_and_trend_agree(self):
        with mock.patch.object(pipeline.events, "update", return_value={}):
            with self.assertRaisesRegex(pipeline.Abort, "events"):
                self.repo.run(self.news_world("Quanta hit by ransomware attack"))
        self.assertEqual(self.repo.writes, [])

    def test_a_watchlist_incident_is_counted_recorded_and_summarised(self):
        self.repo.run(self.news_world("Quanta hit by ransomware attack"))
        latest = self.repo.read("docs/data/latest.json")
        self.assertEqual({k: v for k, v in latest["kpis"].items() if v}, {"big5": 1, "ransomLeak": 1})
        hist = self.repo.read("docs/data/history.json")
        [event] = hist["events"].values()
        self.assertEqual((event["kinds"], event["companies"]), (["big5", "ransomLeak"], ["quanta"]))
        self.assertEqual(hist["runs"][-1]["kpis"], latest["kpis"])
        trend = latest["trend"]                                                     # M2 第 08 張
        self.assertEqual((len(trend["days"]), trend["days"][-1]), (30, latest["generatedAt"][:10]))
        self.assertEqual({k: sum(v) for k, v in trend["series"].items()}, latest["kpis"])

    def test_ac_w01_a_single_bank_group_list_gives_exactly_its_kpi_keys(self):   # §5.8、M2 第 09 張
        self.repo.run(self.news_world("Acme Bank hit by ransomware attack"), watchlist=bank_watchlist())
        latest = self.repo.read("docs/data/latest.json")
        self.assertEqual(latest["kpis"], {"ransomLeak": 1, "unverified": 0, "bank": 1})
        self.assertEqual(sorted(latest["trend"]["series"]), ["bank", "ransomLeak", "unverified"])
        self.assertEqual(latest["watchlistMeta"], [{
            "id": "bank", "kpiKey": "bank", "zh": "銀行業", "en": "Banking",
            "subsectors": [{"id": "retail", "zh": "零售銀行", "en": "Retail banking"}], "companies": 1,
            "members": [{"id": "acmebank", "zh": "甲乙銀行", "en": "Acme Bank"}]}])
        [event] = self.repo.read("docs/data/history.json")["events"].values()
        self.assertEqual((event["kinds"], event["companies"]), (["bank", "ransomLeak"], ["acmebank"]))

    def test_a_watchlist_claim_cut_from_the_display_still_counts(self):         # INV-24:KPI 用完整清單
        # 61 個不同集團宣稱廣達(AC-K04:不同集團是不同宣稱);同為 P1、同樣命中,最舊的一筆被暗網上限截掉
        rows = [{"victim": "Quanta Computer", "group": f"gang{chr(97 + n // 26)}{chr(97 + n % 26)}",
                 "discovered": (datetime(2026, 11, 9, 8) - timedelta(hours=n)).strftime("%Y-%m-%d %H:%M:%S")}
                for n in range(61)]
        self.repo.run(world(**{rlive.RECENT_API_URL: live_rows(*rows)}))
        latest = self.repo.read("docs/data/latest.json")
        self.assertEqual(sum("darkweb" in i["tags"] for i in latest["items"]), pipeline.DARKWEB_LIMIT, "前提:有截斷")
        self.assertEqual(len(self.repo.read("docs/data/history.json")["events"]), 61)
        self.assertEqual(latest["kpis"]["unverified"], 61)

    def test_an_undated_incident_back_after_a_failed_round_keeps_its_first_date_in_the_kpi(self):   # INV-27 的 KPI 部分
        url = twcert.SOURCES_BY_KEY["twcert_news"].url
        table = world(**{url: one_item_feed("廣達遭勒索軟體攻擊", "https://www.twcert.org.tw/tw/cp-104-2-q-1.html")})
        self.repo.run(table, now=NOW)
        self.repo.run(world(**{url: http_fetch.FetchError("network", "x")}), now=NOW + timedelta(days=1))
        self.repo.run(table, now=NOW + timedelta(days=3))
        [event] = self.repo.read("docs/data/history.json")["events"].values()
        self.assertEqual(event["date"], "2026-11-10", "沿用第一輪(臺北 11-10)的日期,不是第三輪蓋上的當下時間")
        item = next(i for i in self.repo.read("docs/data/latest.json")["items"] if i["sourceKey"] == "twcert_news")
        self.assertEqual(item["date"], NOW.isoformat())

    def confirm(self, **row):
        path = self.repo.root / CONFIRMATIONS
        data = json.loads(path.read_text(encoding="utf-8"))
        data["confirmations"] = [dict(PublicGateRoundTest.BASE, match={"company": "Quanta Computer", "group": "ransomhub"},
                                      **row)]
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def claim_event(self):
        [event] = self.repo.read("docs/data/history.json")["events"].values()
        return event

    def test_a_retracted_confirmation_takes_the_claim_out_of_p0_and_the_breach_kpis(self):   # AC-R10、INV-04
        table = world(**{rlive.RECENT_API_URL: PublicGateRoundTest.LIVE})
        self.confirm()
        self.repo.run(table)
        self.assertEqual((self.claim_event()["priority"], self.claim_event()["kinds"]), ("P0", ["big5", "ransomLeak"]),
                         "前提:確認後是 P0 遭駭事件")
        self.confirm(status="retracted", retracted_reason="誤認", retracted_at="2026-11-10T09:00:00+08:00")
        self.repo.run(table, now=NOW + timedelta(hours=12))
        self.assertEqual((self.claim_event()["priority"], self.claim_event()["kinds"]), ("P1", ["unverified"]))
        kpis = self.repo.read("docs/data/latest.json")["kpis"]
        self.assertEqual({k: v for k, v in kpis.items() if v}, {"unverified": 1})

    def test_the_written_history_with_a_darkweb_event_is_masked_passes_the_gate_and_the_contract(self):   # 決議 K1
        self.repo.run(world(**{rlive.RECENT_API_URL: PublicGateRoundTest.LIVE}))
        text = (self.repo.root / "docs/data/history.json").read_text(encoding="utf-8")
        self.assertEqual(self.claim_event()["companies"], ["quanta"], "前提:寫進歷史的是廣達那筆宣稱")
        self.assertIn("ransomhub", text, "前提:事件標題確實寫進歷史")
        self.assertNotIn("Quanta Computer", text)
        findings = public_gate.check_public_tree(self.repo.root / "docs",
                                                 [self.repo.root / "confirmations", self.repo.root / "state"])
        self.assertEqual([str(f) for f in findings], [])
        from test_committed_data import history_violations
        self.assertEqual(history_violations(self.repo.root / "docs", self.repo.read("docs/data/latest.json")), [])



def with_company(wl, group_id, company):
    """名單多一家公司(模擬名單變更)。"""
    data = wl.data
    return Watchlist({**data, "groups": [{**g, "companies": [*g["companies"], company]} if g["id"] == group_id else g
                                         for g in data["groups"]]})


ACME = {"id": "acmechip", "zh": "艾克米晶片", "en": "Acme Chip Works", "sub": "foundry", "aliases_zh": ["艾克米晶片"],
        "aliases_en": ["acme chip works"], "domains": []}


class RejudgeRoundTest(unittest.TestCase):
    """一整輪的封存重判與延續(M2 第 06 張;§7.2、§6.11、INV-12、決議 N-7)。"""

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        self.folder = self.repo.root / "docs/data/archive"
        self.folder.mkdir(parents=True)

    def record(self, iid, title, date, wl=WL, **extra):
        """一筆用現行規則(與這個暫存庫的私有輸入)判過的已封存新聞紀錄。"""
        ledger = source_ledger.load_ledger(self.repo.root / pipeline.LEDGER_MANUAL, self.repo.root / pipeline.LEDGER_AUTO)
        ctx = judgment.JudgmentContext(wl, ledger)
        book = confirmations.ConfirmationBook(confirmations.load_confirmations(self.repo.root / CONFIRMATIONS, NOW), ctx)
        item = {"id": iid, "title": title, "summary": "", "url": f"https://example.com/{iid}", "assets": "", "tags": [],
                "sourceTags": [], "sourceKey": "news_ithome", "tier": 4, "date": date, "dateInferred": False,
                "corroboration": 1, "sources": [{"name": "iThome", "url": f"https://example.com/{iid}"}], **extra}
        return {**judge_chain.judge_item(item, ctx, {}, book), "firstSeen": date, "lastSeen": date}

    def seed(self, month, *records):
        (self.folder / f"{month}.json").write_text(json.dumps({"items": {r["id"]: r for r in records}}, ensure_ascii=False),
                                                   encoding="utf-8")

    def archived(self, month):
        return self.repo.read(f"docs/data/archive/{month}.json")["items"]

    def test_a_company_added_to_the_watchlist_is_attributed_in_the_archive_and_untouched_months_are_not_rewritten(self):
        self.seed("2026-09", self.record("q1", "Quanta hit by ransomware attack", "2026-09-20T01:00:00+00:00"))
        self.seed("2026-10", self.record("a1", "Acme Chip Works hit by ransomware attack", "2026-10-20T01:00:00+00:00"))
        self.repo.run(watchlist=with_company(WL, "semiconductor", ACME))
        self.assertEqual([c["id"] for c in self.archived("2026-10")["a1"]["matchedCompanies"]], ["acmechip"])   # INV-12
        self.assertIn("docs/data/archive/2026-10.json", self.repo.writes)
        self.assertNotIn("docs/data/archive/2026-09.json", self.repo.writes, "判定沒變的月份不改寫(決議 R3、D6)")

    def test_old_judgements_within_120_days_are_rewritten_and_older_ones_are_left_alone(self):   # §7.2
        def stale(iid, date):   # 舊規則的結果:多一個衍生標籤 vuln、優先序 P3
            rec = self.record(iid, "Quanta hit by ransomware attack", date)
            return {**rec, "tags": [*rec["tags"], "vuln"], "priority": "P3", "priorityRule": "R-RESEARCH"}
        # NOW(11-10 04:00Z)往回 120 天 = 07-13 04:00Z:old 在邊界外 1 秒
        old, recent = stale("old", "2026-07-13T03:59:59+00:00"), stale("new", "2026-08-10T01:00:00+00:00")
        self.seed("2026-07", old)
        self.seed("2026-08", recent)
        self.repo.run()
        self.assertEqual(self.archived("2026-08")["new"]["priority"], "P1")
        self.assertNotIn("vuln", self.archived("2026-08")["new"]["tags"])
        self.assertNotIn("docs/data/archive/2026-07.json", self.repo.writes)
        self.assertEqual(self.archived("2026-07")["old"], old)

    def vuln_world(self, present):
        feed = one_item_feed("Quanta server BMC vulnerability CVE-2026-1234 patched", "https://example.com/quanta-bmc",
                             "Mon, 09 Nov 2026 08:00:00 GMT")
        return world(**{news_rss.SOURCES[0].urls[0]: feed if present else EMPTY_RSS})

    def vendor_vuln(self):
        return [i for i in self.repo.read("docs/data/latest.json")["items"] if i["url"] == "https://example.com/quanta-bmc"]

    def test_a_vendor_vulnerability_gone_from_the_feed_is_carried_for_30_days_and_not_flagged_new(self):   # §6.11
        self.repo.run(self.vuln_world(True), now=NOW)
        [first] = self.vendor_vuln()
        self.assertEqual(("vuln" in first["tags"], [c["id"] for c in first["matchedCompanies"]]), (True, ["quanta"]), "前提")
        self.repo.run(self.vuln_world(False), now=NOW + timedelta(days=1))
        [carried] = self.vendor_vuln()
        self.assertEqual((carried["id"], carried["isNew"], carried["transitionStatus"]), (first["id"], False, "ONGOING"))
        self.repo.run(self.vuln_world(False), now=NOW + timedelta(days=31))        # 項目日期 11-09:已超過 30 天
        self.assertEqual(self.vendor_vuln(), [])

    def test_only_carried_items_count_their_confirmation_hits_this_round(self):   # §6.11
        self.repo.run(self.vuln_world(True), now=NOW)
        [vuln] = self.vendor_vuln()
        self.seed("2026-10", self.record("q1", "Quanta hit by ransomware attack", "2026-10-20T01:00:00+00:00"))
        path = self.repo.root / CONFIRMATIONS
        data = json.loads(path.read_text(encoding="utf-8"))
        data["confirmations"] = [dict(PublicGateRoundTest.BASE, match={"id": vuln["id"]}),
                                 dict(PublicGateRoundTest.BASE, match={"id": "q1"})]
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        self.repo.run(self.vuln_world(False), now=NOW + timedelta(days=1))
        [carried] = self.vendor_vuln()
        self.assertTrue(carried["independentConfirmation"], "前提:加回的項目套用了確認")
        self.assertTrue(self.archived("2026-10")["q1"]["independentConfirmation"], "封存重判也照常套用確認")
        unmatched = [u.get("match") for u in self.repo.read(DIAGNOSTICS)["unmatched"]]
        self.assertEqual(unmatched, [{"id": "q1"}], "只在封存命中的不算本輪命中")

    def test_history_events_are_revalidated_against_the_rejudged_archive(self):   # §7.2;第 06 張決議 R2
        self.seed("2026-10", self.record("q1", "Quanta hit by ransomware attack", "2026-10-20T01:00:00+00:00"),
                  self.record("m1", "Quanta announces new AI server lineup", "2026-10-21T01:00:00+00:00"))
        wrong = {"date": "2026-10-21", "kinds": ["big5"], "title": "舊規則誤判的事件", "priority": "P1", "companies": ["quanta"]}
        (self.repo.root / "docs/data/history.json").write_text(json.dumps(
            {"schemaVersion": 1, "runs": [], "events": {"m1": wrong}, "sourceLastKept": {}, "sourceFirstSeen": {}},
            ensure_ascii=False), encoding="utf-8")
        self.repo.run()
        events = self.repo.read("docs/data/history.json")["events"]
        self.assertNotIn("m1", events, "重判後不是事件:移除")
        self.assertEqual((events["q1"]["date"], events["q1"]["kinds"]), ("2026-10-20", ["big5", "ransomLeak"]), "補回漏判的事件")

    def test_an_archived_darkweb_record_keeps_its_victims_through_a_round(self):   # §7.2 暗網例外、決議 N-7
        masked = "[受害者 已遮蔽#abc123]"
        iid = claims.claim_id("qilin", masked)                          # 現行規則的宣稱 id(M2 第 13 張起舊 id 會被遷移)
        rec = {"id": iid, "title": f"{masked} — claimed by qilin", "summary": "", "assets": "",
               "url": "https://www.ransomware.live", "tags": ["darkweb", "ransom", "leak"], "sourceTags": ["darkweb", "ransom", "leak"],
               "sourceKey": "ransomware_live", "victimName": masked, "group": "qilin", "date": "2026-10-20T01:00:00+00:00",
               "corroboration": 1, "sources": [], "firstSeen": "2026-10-20T09:00:00+08:00", "lastSeen": "2026-10-20T09:00:00+08:00",
               "matchedCompanies": [{"sector": "big5", "id": "inventec", "zh": "英業達", "en": "Inventec"}], "sectors": ["big5"],
               "priority": "P3", "priorityRule": "R-RESEARCH"}                       # 舊判定
        self.seed("2026-10", rec)
        ctx = judgment.JudgmentContext(WL, source_ledger.load_ledger(self.repo.root / pipeline.LEDGER_MANUAL,
                                                                     self.repo.root / pipeline.LEDGER_AUTO))
        self.assertEqual(judgment.attribute_companies(rec, ctx), [], "前提:遮罩後的名稱比對不到名單")
        self.repo.run()
        out = self.archived("2026-10")[iid]
        self.assertEqual(([c["id"] for c in out["matchedCompanies"]], out["sectors"]), (["inventec"], ["big5"]))
        self.assertEqual((out["priority"], out["priorityRule"]), ("P1", "R-COMPANY-VERIFY"), "其餘判定照常重算")
        self.assertEqual(self.repo.read("docs/data/history.json")["events"][iid]["kinds"], ["unverified"])



class UnreadableFilesRoundTest(unittest.TestCase):
    """M3 第 05 張(M2 報告 L2-09):磁碟上的檔案讀不到內容時,整輪照 SPEC 處理,不以未攔的例外崩潰。

    | 檔案 | 行為 |
    | 上一輪 latest.json | 視為沒有上一輪並警示,整輪照常(§7.1 第 3 步) |
    | history.json | 整輪中止、結束碼 2、一個檔都不寫(§5.1、INV-29、AC-O02) |
    | KEV 旗標快照 | 視同首次執行並警示,整輪照常(§6.5.1) |
    | 某月封存 | 該月不改寫並警示,整輪照常(決議 D3) |
    | 監控名單 | 整輪中止、結束碼 2(擁有者 2026-11-24 裁示;與確認清單、來源帳一致,INV-50) |
    """

    def setUp(self):
        import unreadable
        self.kinds = unreadable.KINDS
        self.make = unreadable.make
        self.repo = Repo()
        self.addCleanup(self.repo.close)

    def fresh(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        return self.repo

    def test_an_unreadable_previous_latest_does_not_stop_the_round(self):
        for kind in self.kinds:
            with self.subTest(kind=kind):
                repo = self.fresh()
                if kind == "是目錄":
                    continue                                   # 目錄佔住輸出路徑時寫不出 latest.json:屬寫檔出口的事,這裡不測
                self.make(repo.root / "docs/data/latest.json", kind)
                result = repo.run()
                self.assertTrue(any("上一輪 latest.json 無法讀取" in w for w in result.run_status["warnings"]))
                self.assertTrue(repo.read("docs/data/latest.json")["items"])

    def test_an_unreadable_history_aborts_before_any_write(self):   # AC-O02、INV-29
        for kind in self.kinds:
            with self.subTest(kind=kind):
                repo = self.fresh()
                self.make(repo.root / "docs/data/history.json", kind)
                with self.assertRaises(pipeline.Abort):
                    repo.run()
                self.assertEqual(repo.writes, [])
                out, err = io.StringIO(), io.StringIO()
                code = pipeline.main([], root=repo.root, fetch=serving(world()), now=NOW, stdout=out, stderr=err)
                self.assertEqual((code, out.getvalue()), (2, ""))
                self.assertIn("history.json", err.getvalue())
                self.assertNotIn("Traceback", err.getvalue())

    def test_an_unreadable_kev_snapshot_is_a_first_run_with_a_warning(self):
        for kind in self.kinds:
            with self.subTest(kind=kind):
                repo = self.fresh()
                if kind == "是目錄":
                    continue                                   # 同上:目錄佔住輸出路徑
                self.make(repo.root / pipeline.KEV_FLAGS, kind)
                result = repo.run()
                self.assertTrue(any("KEV 勒索旗標快照" in w for w in result.run_status["warnings"]), result.run_status["warnings"])
                self.assertTrue(repo.read("docs/data/latest.json")["items"])

    def test_an_unreadable_archive_month_is_left_alone_and_the_round_goes_on(self):
        for kind in self.kinds:
            with self.subTest(kind=kind):
                repo = self.fresh()
                month = self.make(repo.root / "docs/data/archive/2026-09.json", kind)
                before = None if month.is_dir() else month.read_bytes()
                result = repo.run()
                self.assertTrue(any("封存 2026-09 無法讀取" in w for w in result.run_status["warnings"]))
                self.assertEqual(None if month.is_dir() else month.read_bytes(), before)        # 不以空殼覆寫
                self.assertTrue(repo.read("docs/data/latest.json")["items"])

    def test_an_unreadable_watchlist_aborts_and_says_which_file(self):
        for kind in self.kinds:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                repo = self.fresh()
                bad = self.make(Path(tmp) / "watchlist.json", kind)
                with mock.patch.object(pipeline.watchlist_module, "DEFAULT_PATH", bad):
                    out, err = io.StringIO(), io.StringIO()
                    code = pipeline.main([], root=repo.root, fetch=serving(world()), now=NOW, stdout=out, stderr=err)
                self.assertEqual((code, out.getvalue()), (2, ""))
                self.assertIn("監控名單", err.getvalue())
                self.assertNotIn("Traceback", err.getvalue())
                self.assertFalse((repo.root / "docs" / "data" / "latest.json").exists())        # 真的沒有寫出

    def test_a_watchlist_that_parses_but_is_not_a_watchlist_aborts_too(self):
        for text in ("{}", "[]", "null", '{"companies": "x"}'):
            with self.subTest(text=text), tempfile.TemporaryDirectory() as tmp:
                repo = self.fresh()
                bad = Path(tmp) / "watchlist.json"
                bad.write_text(text, encoding="utf-8")
                with mock.patch.object(pipeline.watchlist_module, "DEFAULT_PATH", bad):
                    out, err = io.StringIO(), io.StringIO()
                    code = pipeline.main([], root=repo.root, fetch=serving(world()), now=NOW, stdout=out, stderr=err)
                self.assertEqual((code, out.getvalue()), (2, ""))
                self.assertIn("監控名單不合格", err.getvalue())
                self.assertFalse((repo.root / "docs" / "data" / "latest.json").exists())


class UniqueIdRoundTest(unittest.TestCase):
    """M3 第 04 張(M2 報告 L2-12):整輪的最後一道保護——寫出的項目 id 不得重複。

    提交資料契約(tests/test_committed_data.py)遇到重複 id 會讓資料 PR 的驗證失敗,之後每一輪都卡住。
    來源各自該去重(Ransomware.live 已做);這裡擋的是任何來源日後再出同樣的錯:只留第一筆並記警示,不讓收集停擺。

    實際會漏到這裡的情況比盤點寫的窄:同來源、同標題、相隔不到 `incidentMergeDays`(7 天)的兩筆,跨來源去重(§6.10)
    本來就會以標題併掉;相隔更久(但都在 14 天視窗內)、或網址與標題寫法都不同的,才會留下兩筆同 id。測試用相隔 10 天的兩筆。
    """

    FIRST, SECOND = "2026-11-09 10:00:00", "2026-10-30 10:00:00"

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        self.a = self.twin("https://www.ransomware.live/id/AAA", self.FIRST)
        self.b = self.twin("https://www.ransomware.live/id/BBB", self.SECOND)

    def run_with_live_items(self, *items):
        with mock.patch.object(pipeline.ransomware_live, "collect", lambda ctx, fetch, now: list(items)):
            return self.repo.run()

    def twin(self, url, when):
        posted = datetime.fromisoformat(when).replace(tzinfo=UTC)
        return rlive.build_item({"victim": "Acme Corp", "group": "Storm", "url": url, "description": "x", "country": "us"}, posted)

    def test_the_premise_two_items_with_one_id_survive_the_cross_source_dedupe(self):
        """停用同 id 去重時，兩筆都進入顯示清單，統計核對須在寫檔前攔下。"""
        self.assertEqual(self.a["id"], self.b["id"])
        with mock.patch.object(pipeline, "_unique_by_id", lambda items: (items, [])), \
                mock.patch.object(pipeline.statistics_check, "violations", wraps=pipeline.statistics_check.violations) as check:
            with self.assertRaisesRegex(pipeline.Abort, "items"):
                self.run_with_live_items(self.a, self.b)
        ids = [i["id"] for i in check.call_args.args[0]["items"]]
        self.assertEqual(ids.count(self.a["id"]), 2)
        self.assertEqual(self.repo.writes, [])

    def test_two_items_with_one_id_land_as_one_and_the_data_contract_holds(self):
        import test_committed_data as contract
        result = self.run_with_live_items(self.a, self.b)
        latest = self.repo.read("docs/data/latest.json")
        self.assertEqual([i["id"] for i in latest["items"]].count(self.a["id"]), 1)
        text = (self.repo.root / "docs/data/latest.json").read_text(encoding="utf-8")
        self.assertEqual(contract.contract_violations(latest, text, result.run_status), [])
        self.assertEqual(contract.archive_violations(self.repo.root / "docs"), [])

    def test_the_first_one_is_the_one_kept_everywhere(self):
        self.run_with_live_items(self.a, self.b)
        [item] = [i for i in self.repo.read("docs/data/latest.json")["items"] if i["id"] == self.a["id"]]
        self.assertEqual(item["date"][:10], "2026-11-09")
        archived = [rec for month in sorted((self.repo.root / "docs/data/archive").glob("20*.json"))
                    for key, rec in json.loads(month.read_text(encoding="utf-8"))["items"].items() if key == self.a["id"]]
        self.assertEqual(len(archived), 1)                                   # 封存用的是同一份清單,不會兩個月各一筆

    def test_the_drop_is_a_warning_that_names_the_id(self):
        result = self.run_with_live_items(self.a, self.b)
        [warning] = [w for w in result.run_status["warnings"] if w.startswith("duplicate-id:")]
        self.assertIn("1 筆", warning)
        self.assertIn(self.a["id"], warning)

    def test_a_normal_round_has_no_such_warning(self):
        result = self.repo.run()
        self.assertEqual([w for w in result.run_status["warnings"] if w.startswith("duplicate-id:")], [])


class UniqueByIdTest(unittest.TestCase):
    def test_the_first_of_each_id_is_kept_in_order_and_the_rest_reported(self):
        items = [{"id": "a", "n": 1}, {"id": "b", "n": 2}, {"id": "a", "n": 3}, {"id": "c", "n": 4}, {"id": "a", "n": 5},
                 {"id": "b", "n": 6}]
        kept, repeated = pipeline._unique_by_id(items)
        self.assertEqual([i["n"] for i in kept], [1, 2, 4])
        self.assertEqual(repeated, ["a", "a", "b"])

    def test_nothing_repeated_returns_the_same_items(self):
        items = [{"id": "a"}, {"id": "b"}]
        self.assertEqual(pipeline._unique_by_id(items), (items, []))
        self.assertEqual(pipeline._unique_by_id([]), ([], []))

    def test_the_warning_counts_every_dropped_item_and_lists_at_most_five_ids(self):
        self.assertEqual(pipeline._duplicate_warning(["a", "a", "b"]),
                         "duplicate-id: 3 筆項目 id 重複,只保留第一筆:a、b")
        text = pipeline._duplicate_warning([f"id{n}" for n in range(7)])
        self.assertIn("7 筆", text)
        self.assertTrue(text.endswith("id0、id1、id2、id3、id4…"), text)
        self.assertNotIn("id5", text)
        self.assertTrue(pipeline._duplicate_warning([f"id{n}" for n in range(5)]).endswith("id4"))     # 剛好五個:全部列出


class FetchBudgetRoundTest(unittest.TestCase):
    """M3 第 03 張(M2 報告 L2-08):一個不回應的來源在自己的時間預算內停下,不拖垮排在後面的關鍵來源(INV-20)。

    用真的 `http_fetch.fetch`(含重試與瀏覽器標頭備援),只把最底層的連線換成假的:不回應的網址每次嘗試都耗掉
    它拿到的逾時秒數後逾時,其餘網址立即回應。時鐘是假的,由假連線與退避推進,所以測試不真的等待。
    修正前:KEV 兩個網址各耗 183 秒(共 366 秒),再卡一個聚合器就超過整輪的 540 秒,後面的來源在開始前被略過。
    """

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        self.clock = 0.0
        self.opened = []                                   # (網址, 該次逾時)
        self.spent = {}                                    # 網址 → 耗掉的秒數

    def mono(self):
        return self.clock

    def run_round(self, hanging, table=None):
        table = world() if table is None else table

        def open_once(url, headers, timeout, max_bytes, strip_names):
            self.opened.append((url, timeout))
            if url in hanging:
                self.clock += timeout
                self.spent[url] = self.spent.get(url, 0) + timeout
                raise TimeoutError("timed out")
            _, body = resolve(table, url)
            if body is None:
                raise OSError("unreachable")
            return 200, {}, body, url

        def advance(seconds):
            self.clock += seconds

        def fetch(url, **kw):
            return http_fetch.fetch(url, retries=2, browser_retry=True, sleep=advance, **kw)

        with mock.patch.object(http_fetch, "_open_once", open_once):
            return pipeline.run_round(self.repo.root, fetch, NOW, write=self.repo.write, monotonic=self.mono)

    def health(self):
        return {h["key"]: h for h in self.repo.read("docs/data/latest.json")["health"]}

    def test_a_source_that_hangs_stops_within_its_own_budget(self):
        hanging = {cisa_kev.KEV_URL, cisa_kev.KEV_MIRROR_URL}
        self.run_round(hanging)
        budget = sc.DEFAULT_SOURCE_BUDGET_SEC
        self.assertLessEqual(self.clock, budget + http_fetch.MIN_TIMEOUT)          # 修正前是 366 秒
        self.assertGreater(self.clock, 30)                                         # 前提:它真的卡住過

    def test_the_mirror_still_gets_a_turn_when_the_primary_hangs(self):
        """主網址不回應時不得把預算用光:備援要連得到(KEV 的備援就是為了這種時候)。"""
        result = self.run_round({cisa_kev.KEV_URL}, world(**{cisa_kev.KEV_MIRROR_URL: kev_catalog("CVE-2026-0001")}))
        self.assertIn(cisa_kev.KEV_MIRROR_URL, [url for url, _ in self.opened])
        self.assertEqual(self.health()["cisa_kev"]["status"], "ok")
        self.assertEqual(result.run_status["criticalErrors"], [])
        self.assertLessEqual(self.spent[cisa_kev.KEV_URL], sc.DEFAULT_SOURCE_BUDGET_SEC * sc.CALL_SHARE + http_fetch.MIN_TIMEOUT)

    def test_the_hung_source_is_an_error_that_names_the_budget_and_the_round_goes_on(self):
        result = self.run_round({cisa_kev.KEV_URL, cisa_kev.KEV_MIRROR_URL})
        rows = self.health()
        self.assertEqual(rows["cisa_kev"]["status"], "error")
        self.assertIn("時間額度用盡", rows["cisa_kev"]["error"])
        self.assertEqual(result.run_status["criticalErrors"], ["cisa_kev"])
        self.assertEqual(result.run_status.get("skipped", []), [])

    def test_every_source_after_the_hung_ones_still_runs(self):
        """KEV 與第一個聚合器都卡住:修正前整輪預算在這裡用盡,RansomLook 與所有新聞來源被略過。"""
        self.run_round({cisa_kev.KEV_URL, cisa_kev.KEV_MIRROR_URL, rlive.RECENT_API_URL, rlive.TAIWAN_API_URL})
        rows = self.health()
        self.assertEqual(rows["ransomware_live"]["status"], "error")
        self.assertEqual(rows["ransomlook"]["status"], "ok")
        for src in news_rss.SOURCES:
            self.assertEqual(rows[src.spec.key]["status"], "ok", src.spec.key)
        self.assertLess(self.clock, sc.RUN_BUDGET_SEC)

    def test_every_noncritical_source_hanging_at_once_leaves_most_of_the_run_budget(self):
        """M4 第 01 張:其中六個非關鍵來源(五個核心新聞與 TWCERT 新聞)同時不回應,各自在 30 秒的預算內停下——
        合計不到整輪預算的一半,沒有來源被略過。修正前每個可耗 120 秒,六個就超過 540 秒。"""
        core_news = news_rss.SOURCES[:5]
        hanging = {u for src in core_news for u in src.urls} | {twcert.SOURCES_BY_KEY["twcert_news"].url}
        result = self.run_round(hanging)
        rows = self.health()
        stuck = [src.spec.key for src in core_news] + ["twcert_news"]
        self.assertEqual(len(stuck), 6)
        for key in stuck:
            self.assertEqual(rows[key]["status"], "error", key)
            self.assertLessEqual(rows[key]["ms"], (sc.NONCRITICAL_SOURCE_BUDGET_SEC + http_fetch.MIN_TIMEOUT) * 1000, key)
        self.assertGreater(self.clock, 6 * 15)                                     # 前提:它們真的各卡了十幾秒以上
        self.assertLess(self.clock, sc.RUN_BUDGET_SEC / 2)
        self.assertEqual(result.run_status.get("skipped", []), [])
        for key in ("cisa_kev", "twcert", "ransomware_live", "ransomlook"):
            self.assertEqual(rows[key]["status"], "ok", key)

    def test_a_short_budget_source_still_reaches_its_mirror_when_the_primary_hangs(self):
        """30 秒的短預算下,主網址不回應時備援仍連得到:主網址最多用掉一半(15 秒),備援還有時間。"""
        src = next(s for s in news_rss.SOURCES if len(s.urls) > 1)
        self.assertEqual(sc.source_budget_sec(src.spec.key), sc.NONCRITICAL_SOURCE_BUDGET_SEC)   # 前提:它用的是短預算
        # 備援要有內容:空的 feed 從第 23 張起算備援失敗,這裡要驗的是「時間夠不夠連到備援」
        one = EMPTY_RSS.replace(b"</channel>", b"<item><title>x</title><link>https://example.com/x</link>"
                                b"<pubDate>Mon, 09 Nov 2026 00:00:00 GMT</pubDate></item></channel>")
        self.run_round({src.urls[0]}, world(**{src.urls[1]: one}))
        self.assertIn(src.urls[1], [url for url, _ in self.opened])
        self.assertEqual(self.health()[src.spec.key]["status"], "ok")
        self.assertLessEqual(self.spent[src.urls[0]], sc.NONCRITICAL_SOURCE_BUDGET_SEC * sc.CALL_SHARE + http_fetch.MIN_TIMEOUT)

    def test_critical_sources_are_collected_before_the_others(self):
        """M4 第 01 張:整輪預算不夠時被犧牲的必須是非關鍵來源——關鍵來源一律排在前面。加來源時不得打亂。
        這裡看的是「收集階段」的來源;判定前的富化(EPSS,M4 第 06 張)要先知道有哪些 CVE,只能排在所有來源之後——
        它靠保留預算保住(`test_epss_still_runs_when_every_source_hangs`)。"""
        self.run_round(set())
        fetched = [h["key"] for h in self.repo.read("docs/data/latest.json")["health"]
                   if h["status"] not in ("unconfigured", "derived") and h["key"] != "epss"]   # EPSS 是富化:排最後,另有保留預算(見下一個測試)
        critical = [k for k in fetched if k in sc.CRITICAL_SOURCES]
        self.assertGreaterEqual(len(critical), 4)                                  # 前提:KEV、TWCERT、兩個聚合器
        self.assertGreater(len(fetched), len(critical))                            # 前提:也有非關鍵來源
        self.assertEqual(fetched[:len(critical)], critical, f"關鍵來源要先抓:{fetched}")

    def test_epss_still_runs_when_every_source_hangs(self):
        """M4 第 06 張(擁有者裁示:替 EPSS 保留 90 秒):所有來源都不回應的最壞情形,EPSS 仍然執行;被略過的只會是非關鍵來源。"""
        table = world()
        hanging = {u for u in table if u != epss.BASE_URL} | {cisa_kev.KEV_MIRROR_URL} | {u for src in news_rss.SOURCES for u in src.urls} \
            | {u for src in psirt.SOURCES for u in src.urls}
        self.run_round(hanging, table)
        health = self.health()
        self.assertNotIn("未執行", health["epss"]["error"] or "")
        self.assertEqual(health["epss"]["status"], "ok")                           # 沒有 CVE 可查:正常的 0 筆
        skipped = [k for k, h in health.items() if "未執行" in (h["error"] or "")]
        self.assertTrue(skipped, "前提:這個情境真的把預算用到只剩保留量")
        self.assertFalse(set(skipped) & sc.CRITICAL_SOURCES, skipped)
        self.assertLessEqual(self.clock, sc.RUN_BUDGET_SEC)

    def test_the_slow_warning_counts_the_enrichment_too(self):
        """M4 第 06 張:`fetch-slow` 在最後一次抓取(EPSS 富化)之後才結算——EPSS 卡住的時間要算進警示的秒數。"""
        slow = ({cisa_kev.KEV_MIRROR_URL, rlive.RECENT_API_URL, rlive.TAIWAN_API_URL, ransomlook.RECENT_API_URL}
                | {u for src in news_rss.SOURCES for u in src.urls})
        table = world()
        spent = []

        def epss_hangs(url):                                                       # KEV 正常(有 CVE 可查);EPSS 每次嘗試耗 20 秒
            self.clock += 20
            spent.append(20)
            raise TimeoutError("timed out")
        table[epss.BASE_URL] = epss_hangs
        result = self.run_round(slow, table)
        self.assertTrue(spent, "前提:EPSS 真的被查了")
        self.assertGreater(self.clock, sc.RUN_BUDGET_SEC / 2)
        [hit] = [w for w in result.run_status["warnings"] if w.startswith("fetch-slow:")]
        self.assertIn(f"已用 {round(self.clock)} 秒", hit)

    def test_a_round_that_spends_more_than_half_its_budget_fetching_says_so(self):
        """M4 第 01 張:抓取用掉整輪預算的一半以上 → `run-status` 留一則警示,寫明用了幾秒與最慢的來源。"""
        slow = ({cisa_kev.KEV_URL, cisa_kev.KEV_MIRROR_URL, rlive.RECENT_API_URL, rlive.TAIWAN_API_URL, ransomlook.RECENT_API_URL}
                | {u for src in news_rss.SOURCES for u in src.urls})
        result = self.run_round(slow)
        self.assertGreater(self.clock, sc.RUN_BUDGET_SEC / 2)                      # 前提:三個關鍵來源與五個新聞都卡住
        hits = [w for w in result.run_status["warnings"] if w.startswith("fetch-slow:")]
        self.assertEqual(len(hits), 1, result.run_status["warnings"])
        self.assertIn(f"{round(self.clock)} 秒", hits[0])                            # 含富化(EPSS)之後的時間:警示在最後一次抓取之後才結算
        self.assertIn("540", hits[0])
        for key in ("cisa_kev", "ransomware_live", "ransomlook"):
            self.assertIn(key, hits[0])
        self.assertNotIn("news_", hits[0], "只列最慢的三個")

    def test_a_round_within_half_its_budget_has_no_slow_warning(self):
        result = self.run_round({cisa_kev.KEV_URL, cisa_kev.KEV_MIRROR_URL, rlive.RECENT_API_URL, rlive.TAIWAN_API_URL})
        self.assertGreater(self.clock, 100)                                        # 前提:兩個關鍵來源卡住,用掉一百多秒
        self.assertLessEqual(self.clock, sc.RUN_BUDGET_SEC / 2)
        self.assertEqual([w for w in result.run_status["warnings"] if w.startswith("fetch-slow:")], [])

    def test_every_noncritical_source_hanging_skips_only_mirrors_and_leaves_room_for_the_enrichment(self):
        """非關鍵來源(TWCERT 新聞、CISA ICS、PSIRT、EUVD、十九個 RSS)全部不回應的最壞情形。M4 第 09 張,擁有者 2026-12-01 裁示:
        只靠 Google News 鏡像的來源排最後,**關鍵來源正常時**時間只剩保留給 EPSS 的 90 秒,被略過的只會是它們;有官方 feed 的來源一個都不略過,
        EPSS 照常執行。再加非鏡像的非關鍵來源會把略過的線往前推到它們身上——這個測試會變紅。"""
        table = world()
        hanging = ({u for src in news_rss.SOURCES for u in src.urls} | {u for src in psirt.SOURCES for u in src.urls}
                   | {twcert.SOURCES_BY_KEY["twcert_news"].url, cisa_ics.BASE_URL + "changes.csv", euvd.page_url(0), euvd.FALLBACK_URL})
        result = self.run_round(hanging, table)
        rows = self.health()
        skipped = [k for k, h in rows.items() if "未執行" in (h["error"] or "")]
        mirrors = [s.spec.key for s in news_rss.SOURCES if s.mirror]
        self.assertEqual(skipped, mirrors[-len(skipped):], "被略過的必須是排在最後的鏡像來源")
        self.assertEqual(skipped, ["research_nozomi", "research_sansics", "research_team82", "ot_darkreading"])
        self.assertTrue(all(rows[k]["status"] == "error" for k in skipped))
        # 最後一個有執行的來源可以超過保留線,但最多一個逾時下限(期限快到時單次逾時不低於 5 秒):EPSS 至少還有 85 秒
        self.assertLessEqual(self.clock, sc.RUN_BUDGET_SEC - sc.ENRICH_RESERVE_SEC + http_fetch.MIN_TIMEOUT)
        self.assertGreater(self.clock, 300)                                        # 前提:真的卡了一大段時間
        self.assertEqual(rows["epss"]["status"], "ok")
        self.assertEqual(result.run_status["criticalErrors"], [])

    def test_mirrors_are_collected_when_the_other_sources_answer(self):
        """鏡像排最後不等於平常收不到:其他來源正常時六個鏡像都執行。"""
        self.run_round(set())
        rows = self.health()
        for key in (s.spec.key for s in news_rss.SOURCES if s.mirror):
            self.assertEqual((rows[key]["status"], rows[key]["error"] or ""), ("ok", ""), key)

    def test_a_healthy_round_is_unchanged(self):
        result = self.run_round(set())
        self.assertEqual(self.clock, 0)
        self.assertEqual(result.run_status["criticalErrors"], [])
        slowest = max(http_fetch.DEFAULT_TIMEOUT, nvd.PAGE_TIMEOUT_SEC)             # NVD 一頁可到 6 MB,單次逾時給 60 秒
        self.assertTrue(all(timeout <= slowest for _, timeout in self.opened))


class EverySourceIsBudgetedTest(unittest.TestCase):
    """五類來源的每一次抓取都帶著時間預算;少包一個來源就變紅。"""

    def test_every_url_of_every_source_is_fetched_with_a_time_left(self):
        repo = Repo()
        self.addCleanup(repo.close)
        table = world()
        seen = {}

        def fetch(url, **kw):
            key, body = resolve(table, url)
            seen[key] = kw.get("time_left")
            return type("Resp", (), {"body": body, "status": 200})()

        pipeline.run_round(repo.root, fetch, NOW, write=repo.write)
        self.assertEqual(set(seen), set(table))                                    # 前提:每個來源都抓過
        self.assertGreaterEqual(len(seen), 5)
        missing = sorted(url for url, left in seen.items() if not callable(left))
        self.assertEqual(missing, [])
        self.assertTrue(all(0 < left() <= max(sc.SOURCE_BUDGET_SEC.values()) for left in seen.values()))

    def test_the_real_fetch_hands_the_budget_to_the_fetcher(self):
        with mock.patch.object(http_fetch, "fetch", return_value="reply") as inner:
            self.assertEqual(pipeline.real_fetch("https://x", timeout=7, time_left=len), "reply")
        self.assertEqual(inner.call_args.kwargs["time_left"], len)
        self.assertEqual(inner.call_args.kwargs["timeout"], 7)
        self.assertEqual((inner.call_args.kwargs["retries"], inner.call_args.kwargs["browser_retry"]), (2, True))
        self.assertIsNone(inner.call_args.kwargs["auth_headers"])

    def test_the_real_fetch_hands_the_auth_headers_to_the_fetcher(self):                        # M4 第 05 張:NVD 的金鑰
        with mock.patch.object(http_fetch, "fetch", return_value="reply") as inner:
            self.assertEqual(pipeline.real_fetch("https://y", auth_headers={"apiKey": "k"}), "reply")
        self.assertEqual(inner.call_args.kwargs["auth_headers"], {"apiKey": "k"})


if __name__ == "__main__":
    unittest.main()
