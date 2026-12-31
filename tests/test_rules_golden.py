"""規則表黃金檔與驅動測試框架(SPEC §6.13、附錄 E;AC-C03、AC-C05、AC-C06、AC-C07、AC-C04;INV-01、INV-71;AC-R26)。

`golden_problems()` 與 `probe_problems()` 是可重用的檢查函式(吃資料、回傳問題清單),
正式測試用真實的規則表與黃金檔呼叫;「檢查本身會抓錯」的測試則餵入被動過手腳的資料。
"""
import copy
import json
import random
import re
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import admiralty, assessment, sop, rules_table as rt  # noqa: E402
from collector import confirmations as cf  # noqa: E402
from collector import transition as tr  # noqa: E402
from collector import events as ev  # noqa: E402
from collector import judgment as jd  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

GOLDEN_PATH = ROOT / "tests" / "golden" / "rules-table.json"


def row_of(rows, key):
    """依 key 取規則列(測試不依賴列在清單中的位置)。"""
    return next(r for r in rows if r["key"] == key)


def swap_orders(rows, key_a, key_b):
    a, b = row_of(rows, key_a), row_of(rows, key_b)
    a["order"], b["order"] = b["order"], a["order"]


def load_golden():
    return json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))


def golden_problems(code, golden):
    """程式內規則表(序列化後)與黃金檔的差異:結構(AC-C07)、版本與內容(AC-C03)。"""
    problems = []
    if not isinstance(golden, dict):
        return ["黃金檔頂層不是物件"]
    for name in rt.SECTIONS:
        if not isinstance(golden.get(name), (list, dict)):       # admiralty 一節是物件(附錄 E),其餘是清單
            problems.append(f"黃金檔缺少 {name} 一節(或不是清單)")
    if not rt.valid_version(golden.get("rulesVersion")):
        problems.append("黃金檔的 rulesVersion 格式不合法")
    if code.get("rulesVersion") != golden.get("rulesVersion"):
        problems.append("程式內 rulesVersion 不等於黃金檔")

    def body(d):
        return {k: v for k, v in d.items() if k != "rulesVersion"}
    if body(code) != body(golden):
        problems.append("程式內規則表序列化後與黃金檔內容不同")
        problems += [f"  位置:{where}" for where in drift_locations("", body(code), body(golden))]
    return problems


def _row_label(row):
    if isinstance(row, dict):
        for k in ("key", "code", "id"):
            if row.get(k):
                return f"({row[k]})"
    return ""


def drift_locations(path, code, golden):
    """逐節、逐列找出不同之處(第 14 張:指出是哪一列)。清單點名到列,物件點名到鍵,不再往下鑽。"""
    if code == golden:
        return []
    if isinstance(code, dict) and isinstance(golden, dict):
        out = []
        for k in sorted(set(code) | set(golden), key=str):
            if code.get(k, object()) != golden.get(k, object()):
                sub = f"{path}.{k}" if path else str(k)
                a, b = code.get(k), golden.get(k)
                out += drift_locations(sub, a, b) if isinstance(a, (dict, list)) and isinstance(b, (dict, list)) else [sub]
        return out
    if isinstance(code, list) and isinstance(golden, list):
        out = [f"{path} 列數不同(程式 {len(code)}、黃金檔 {len(golden)})"] if len(code) != len(golden) else []
        for i, (a, b) in enumerate(zip(code, golden)):
            if a != b:
                out.append(f"{path} 第 {i + 1} 列{_row_label(b) or _row_label(a)}")
        return out
    return [path or "(頂層)"]


_CASE_T = datetime(2026, 8, 11, 9, 0, tzinfo=timezone.utc)        # case 裡的 `T`:確認時點 confirmed_at
_CASE_NOW = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)
_CASE_OFFSET = re.compile(r"T(?:([+-])(\d+)d)?(?:([+-])(\d+)s)?")  # 例如 T、T-30d、T+14d+1s
_CASE_URL = "https://example.com/statement"


def _case_date(text):
    m = _CASE_OFFSET.fullmatch(text) if isinstance(text, str) else None
    if m is None:
        raise ValueError(f"itemDate {text!r} 不是 T[±Nd][±Ns]")
    sign_d, days, sign_s, secs = m.groups()
    delta = timedelta()
    if days:
        delta += timedelta(days=int(days)) * (1 if sign_d == "+" else -1)
    if secs:
        delta += timedelta(seconds=int(secs)) * (1 if sign_s == "+" else -1)
    return _CASE_T + delta


def _run_confirmation_case(case):
    """一個 case → 真實的確認列與項目,經 `parse_confirmations` / `ConfirmationBook.apply` 執行。回傳 hit/miss/rejected。"""
    kinds = {"company": {"company": "英業達"}, "company+group": {"company": "英業達", "group": "qilin"},
             "id": {"id": "item-1"}}
    if case.get("match") not in kinds:
        raise ValueError(f"match {case.get('match')!r} 無法辨識")
    row = {"match": kinds[case["match"]], "status": "confirmed", "evidence_type": "VICTIM_STATEMENT",
           "evidence_urls": [_CASE_URL], "confirmed_at": _CASE_T.isoformat(), "confirmed_by": "CSIRT-A1"}
    if "confirmedAt" in case:
        if case["confirmedAt"] is None:
            row.pop("confirmed_at")
        else:
            row["confirmed_at"] = case["confirmedAt"]
    ctx = jd.JudgmentContext(Watchlist.load(), Ledger({}))
    parsed = cf.parse_confirmations({"schemaVersion": 1, "confirmations": [row]}, _CASE_NOW)
    if not parsed.confirmed:
        return "rejected" if parsed.warnings else "miss"
    when = _case_date(case.get("itemDate", "T")).isoformat()
    if case["match"] == "company+group":       # 集團點名的宣稱:ransomware_live 的受害者項目
        base = {"id": "leak-1", "title": "Inventec — claimed by qilin", "summary": "", "assets": "",
                "tags": ["darkweb", "ransom", "leak"], "sourceKey": "ransomware_live", "victimName": "Inventec",
                "group": "qilin", "date": when}
    else:
        base = {"id": "item-1", "title": "Qilin claims attack on Inventec", "summary": "Qilin claims attack on Inventec",
                "assets": "", "tags": [], "sourceKey": "news_reuters", "date": when}
    out = cf.ConfirmationBook(parsed, ctx).apply(jd.judge_tags(base, ctx))
    return "hit" if out["independentConfirmation"] is True else "miss"


def confirmation_problems(golden):
    """`confirmation.cases` 逐一執行(AC-C05)。節為空清單(尚未啟用)不檢查;問題訊息指出是哪一個 case。"""
    section = golden.get("confirmation")
    if section is None or section == []:         # 缺節由 golden_problems 報告;空清單是尚未啟用
        return []
    cases = section.get("cases") if isinstance(section, dict) else None
    if not isinstance(cases, list):
        return ["confirmation 缺 cases 清單"]
    problems = []
    for i, case in enumerate(cases):
        who = f"confirmation.cases[{i}]"
        try:
            got = _run_confirmation_case(case)
        except ValueError as exc:
            problems.append(f"{who} 無法執行:{exc}")
            continue
        if got != case.get("expect"):
            problems.append(f"{who} 的結果是 {got},預期 {case.get('expect')}")
    return problems


def transition_problems(golden):
    """`transition.cases` 逐一經真實的 `transition.status` 執行(AC-C05)。節為空清單(尚未啟用)不檢查。"""
    section = golden.get("transition")
    if section is None or section == []:
        return []
    cases = section.get("cases") if isinstance(section, dict) else None
    if not isinstance(cases, list):
        return ["transition 缺 cases 清單"]
    problems = []
    for i, case in enumerate(cases):
        before = tuple(case["from"]) if case.get("from") is not None else None
        got = tr.status(before, tuple(case["to"]))
        if got != case.get("expect"):
            problems.append(f"transition.cases[{i}] 的結果是 {got},預期 {case.get('expect')}")
    return problems


def kpi_problems(golden):
    """`kpiClassification` 每列的探針與反例逐一經真實的 `events.classify` 執行(AC-C05;§6.8)。"""
    problems = []
    wl = Watchlist.load()
    for row in golden.get("kpiClassification") or []:
        who = f"kpiClassification 第 {row.get('order')} 列"
        got = ev.classify(copy.deepcopy(row.get("probe") or {}), wl)
        if got != row.get("result"):
            problems.append(f"{who} 的結果是 {got},預期 {row.get('result')}")
        for i, neg in enumerate(row.get("negativeProbes") or []):
            got = ev.classify(copy.deepcopy(neg.get("probe") or {}), wl)
            if got != neg.get("expect"):
                problems.append(f"{who} 的反例 {i} 結果是 {got},預期 {neg.get('expect')}")
    return problems


def probe_problems(golden, evaluate):
    """逐列執行 probe(AC-C05、AC-C06)。`evaluate(item)` 回傳 `{"key","priority","priorityRule"}`。
    七節都有評估函式(M2 第 07 張起);priorityRules 由 `evaluate` 執行,其餘節由各自的 *_problems 執行。"""
    problems = confirmation_problems(golden) + transition_problems(golden) + kpi_problems(golden)
    for row in golden.get("priorityRules") or []:
        key = row.get("key", "?")
        probe = row.get("probe")
        if not isinstance(probe, dict):
            problems.append(f"{key} 缺 probe")
        else:
            out = evaluate(copy.deepcopy(probe))
            if out["key"] != key:
                problems.append(f"{key} 的 probe 落在 {out['key']}")
            elif (out["priority"], out["priorityRule"]) != (row.get("priority"), row.get("id")):
                problems.append(f"{key} 的 probe 輸出與該列的優先序或代號不符")
        for i, neg in enumerate(row.get("negativeProbes") or []):
            out = evaluate(copy.deepcopy(neg.get("probe", {})))
            if out["key"] != neg.get("expectKey"):
                problems.append(f"{key} 的反例 {i} 落在 {out['key']},預期 {neg.get('expectKey')}")
        for i, member in enumerate(row.get("memberProbes") or []):
            out = evaluate(copy.deepcopy(member))
            if out["key"] != key:
                problems.append(f"{key} 的成員探針 {i} 落在 {out['key']}")
    return problems


def real_evaluate(item):
    return rt.evaluate_priority(item)


class RealAdmiralty:
    """把黃金檔 `admiralty` 的探針接到真實的評鑑函式(探針直接注入 `textChina`、`taiwanKeyword` 兩個衍生量)。"""

    def short_circuit(self, probe):
        out = admiralty.rate(probe, jd.JudgmentContext(Watchlist.load(), Ledger({})))
        return {"admiralty": out["admiralty"], "confidence": out["confidence"]}

    def reliability(self, source_key):
        return admiralty.reliability_row(source_key)

    def override(self, probe):
        ledger = Ledger.from_data({"sources": {probe["sourceKey"]: probe["ledger"]}}, {"sources": {}})
        return admiralty.source_reliability(probe["sourceKey"], ledger)[0]

    def credibility(self, probe):
        return admiralty.credibility_row(probe, text_china=probe.get("textChina", False),
                                         taiwan_keyword=probe.get("taiwanKeyword", False))


class RealAssessment:
    """把黃金檔 `assessment` 的探針接到真實函式(探針直接注入 `textChina`、`taiwanKeyword`、`taiwanContent`)。"""

    def conf_level(self, probe):
        return assessment.conf_level(probe["cred"], probe["rel"])

    def verify(self, probe):
        return assessment.verify(probe["cred"])

    def tw_level(self, probe):
        return assessment.tw_level(probe, text_china=probe.get("textChina", False),
                                   taiwan_keyword=probe.get("taiwanKeyword", False),
                                   taiwan_content=probe.get("taiwanContent", False))

    def action(self, probe):
        return assessment.action_row(probe)

    def src_health(self, probe):
        return assessment.src_health(probe.get("sourceStatus"))


def assessment_probe_problems(golden, ev):
    """逐列執行 `assessment` 各表的探針(AC-C05、AC-C06);輸出落在其他列也算失敗。"""
    section = golden.get("assessment")
    if not isinstance(section, dict):
        return ["assessment 不是物件"]
    problems = []
    for table, evaluate in (("confLevel", ev.conf_level), ("verify", ev.verify), ("twLevel", ev.tw_level),
                            ("action", ev.action), ("srcHealth", ev.src_health)):
        for row in section.get(table) or []:
            label = f"assessment.{table} 第 {row.get('order')} 列"
            if not isinstance(row.get("probe"), dict):
                problems.append(f"{label}缺 probe")
                continue
            order, result = evaluate(copy.deepcopy(row["probe"]))
            if order != row.get("order"):
                problems.append(f"{label}的 probe 落在第 {order} 列")
            elif result != row.get("result"):
                problems.append(f"{label}的 probe 評為 {result},預期 {row.get('result')}")
            for i, neg in enumerate(row.get("negativeProbes") or []):
                _, got = evaluate(copy.deepcopy(neg.get("probe", {})))
                if got != neg.get("expect"):
                    problems.append(f"{label}的反例 {i} 評為 {got},預期 {neg.get('expect')}")
    return problems


def sop_probe_problems(golden, evaluate):
    """逐列執行 `sop` 的探針與成員探針;`evaluate(probe)` 回傳命中的規則列。保留代號不得出現在任何一列。"""
    problems = []
    for code in golden.get("reservedSopCodes") or []:
        if any(r.get("code") == code for r in golden.get("sop") or []):
            problems.append(f"保留代號 {code} 出現在 sop 規則列")
    for row in golden.get("sop") or []:
        label = f"sop 第 {row.get('order')} 列"
        if not isinstance(row.get("probe"), dict):
            problems.append(f"{label}缺 probe")
            continue
        for who, probe in [("probe", row["probe"])] + [(f"成員探針 {i}", m) for i, m in enumerate(row.get("memberProbes") or [])]:
            hit = evaluate(copy.deepcopy(probe))
            if hit["order"] != row.get("order"):
                problems.append(f"{label}的{who}落在第 {hit['order']} 列")
            elif (hit["code"], hit["owner"], hit["sla"]) != (row.get("code"), row.get("owner"), row.get("sla")):
                problems.append(f"{label}的{who}輸出與該列的代號、Owner 或 SLA 不符")
    return problems


def real_sop(probe):
    return sop.sop_row(probe)


def _member_orders(reference):
    """`admiralty.sourceReliability[1..2].members` → [1, 2]。"""
    m = re.fullmatch(r"admiralty\.sourceReliability\[(\d+)\.\.(\d+)\]\.members", reference or "")
    return list(range(int(m.group(1)), int(m.group(2)) + 1)) if m else []


def admiralty_probe_problems(golden, ev):
    """逐列執行 `admiralty` 的探針(AC-C05、AC-C06);輸出落在其他列也算失敗。"""
    adm = golden.get("admiralty")
    if not isinstance(adm, dict):
        return ["admiralty 不是物件"]
    problems = []
    short = adm.get("shortCircuit") or {}
    if not isinstance(short.get("probe"), dict):
        problems.append("shortCircuit 缺 probe")
    elif ev.short_circuit(copy.deepcopy(short["probe"])) != short.get("result"):
        problems.append("shortCircuit 的 probe 輸出不等於該列的 result")
    for row in adm.get("sourceReliability") or []:
        label = f"sourceReliability 第 {row.get('order')} 列"
        if not row.get("members"):
            problems.append(f"{label}缺 members")
        for member in row.get("members") or []:
            order, rel = ev.reliability(member)
            if order != row.get("order"):
                problems.append(f"{label}的成員 {member} 落在第 {order} 列")
            elif rel != row.get("result"):
                problems.append(f"{label}的成員 {member} 評為 {rel},預期 {row.get('result')}")
    override = adm.get("sourceLedgerOverride") or {}
    if not isinstance(override.get("probe"), dict):
        problems.append("sourceLedgerOverride 缺 probe")
    elif ev.override(copy.deepcopy(override["probe"])) != override.get("expectRel"):
        problems.append("sourceLedgerOverride 的 probe 輸出不等於 expectRel")
    rows = {r.get("order"): r for r in adm.get("sourceReliability") or []}
    for row in adm.get("infoCredibility") or []:
        label = f"infoCredibility 第 {row.get('order')} 列"
        if not isinstance(row.get("probe"), dict):
            problems.append(f"{label}缺 probe")
            continue
        probes = [(None, row["probe"])]
        for n in _member_orders(row.get("memberProbesFrom")):
            probes += [(m, dict(row["probe"], sourceKey=m)) for m in (rows.get(n) or {}).get("members", [])]
        for member, probe in probes:
            order, cred = ev.credibility(copy.deepcopy(probe))
            who = f"{label}的成員 {member}" if member else label
            if order != row.get("order"):
                problems.append(f"{who}的 probe 落在第 {order} 列")
            elif cred != row.get("result"):
                problems.append(f"{who}的 probe 評為 {cred},預期 {row.get('result')}")
        for i, neg in enumerate(row.get("negativeProbes") or []):
            _, cred = ev.credibility(copy.deepcopy(neg.get("probe", {})))
            if cred != neg.get("expectCred"):
                problems.append(f"{label}的反例 {i} 評為 {cred},預期 {neg.get('expectCred')}")
    return problems


class GoldenFileTest(unittest.TestCase):
    def setUp(self):
        self.golden = load_golden()
        self.code = rt.serialize()

    def test_code_table_matches_golden_file(self):
        self.assertEqual(golden_problems(self.code, self.golden), [])

    def test_golden_file_text_is_canonical(self):
        # 黃金檔必須是 `python -m collector.rules_table` 的原樣輸出,避免手改格式造成雜訊差異
        self.assertEqual(GOLDEN_PATH.read_text(encoding="utf-8"), rt.golden_text())

    def test_rules_version_matches_and_is_valid(self):
        self.assertEqual(rt.RULES_VERSION, self.golden["rulesVersion"])
        self.assertTrue(rt.valid_version(rt.RULES_VERSION))

    def test_golden_has_all_seven_sections_and_top_level_keys(self):
        sections = {"priorityRules", "admiralty", "assessment", "sop", "kpiClassification", "transition", "confirmation"}
        self.assertEqual(set(rt.SECTIONS), sections)       # AC-C07 的七節,與規格 §6.5/6.4/6.7/6.6/6.8/6.9/5.6 對應
        self.assertEqual(set(self.golden), {"schemaVersion", "rulesVersion", "probeNote", "params", "reservedSopCodes",
                                            *sections})                       # 頂層同附錄 E,多一個保留代號清單
        self.assertEqual(self.golden["reservedSopCodes"], ["T-07", "T-08"])
        self.assertEqual(self.golden["schemaVersion"], 1)

    def test_serialization_is_plain_data(self):
        text = json.dumps(self.code)       # 含函式會在這裡拋例外
        self.assertEqual(json.loads(text), self.code)
        self.assertNotIn("<function", text)

    def test_priority_row_shape(self):
        rows = self.golden["priorityRules"]
        self.assertEqual([r["order"] for r in rows], list(range(1, len(rows) + 1)))
        self.assertEqual(len({r["key"] for r in rows}), len(rows))
        for r in rows:
            for field in ("order", "key", "id", "priority", "when", "specRef", "probe"):
                self.assertIn(field, r, r.get("key"))
            self.assertRegex(r["id"], r"^R-[A-Z0-9-]+$")
            self.assertIn(r["priority"], ("P0", "P1", "P2", "P3"))
        self.assertEqual(rt.validate_table(), [])


# 附錄 E `params` 的字面值(規格是獨立來源,不從程式算)
SPEC_PARAMS = {
    "epssHigh": 0.5,
    "cvssCritical": 9.0,
    "iocHighConfidence": 75,
    "iocC2ThreatTypes": ["botnet_cc"],
    "kpiWindowDays": 30,
    "incidentMergeDays": 7,
    "confirmationLookbackDays": 30,
    "confirmationReachDays": 14,
    "confirmationGroupReachDays": 45,
    "aggregatorDateToleranceDays": 2,
    "aggregatorVictimSubstringMinLen": 6,
    "eventRetentionDays": 120,
    "carryDays": 30,
    "kevFlipSuspect": 20,
    "kevFlipDays": 60,
    "siteStaleHours": 18,     # §11、INV-54(M3 第 02 張)
    "minSourceRatio": 0.7,    # §11(M3 第 11 張)
    "actionsBudgetMinutes": 3000,   # 決議 N-4(M3 第 14 張)
    "actionsAlertMinutes": 2400,    # AC-O09
    "actionsWindowDays": 30,
    "archiveMonthWarnBytes": 20_000_000,
    # 原本散在各模組的門檻與天數(M3 第 15 張;L2-10)
    "kevWindowDays": 60,            # §4.1、附錄 B KEV_WINDOW_DAYS
    "ransomWindowDays": 14,         # 附錄 B RANSOM_WINDOW_DAYS
    "newsWindowDays": 4,            # 附錄 B NEWS_WINDOW_DAYS
    "twcertWindowDays": 7,          # §4.2
    "twcertChannelCap": 20,         # §4.2:每個頻道的數量上限
    "cisaIcsWindowDays": 7,         # §4.2:CISA ICS 通告的視窗(M4 第 03 張)
    "cisaIcsCap": 40,               # §4.2:CISA ICS 通告的數量上限
    "psirtWindowDays": 7,           # §4.2:廠商通告的視窗(M4 第 04 張)
    "psirtCap": 15,                 # §4.2:廠商通告個別列出的上限
    "nvdWindowDays": 3,             # §4.2:NVD 的查詢視窗(M4 第 05 張)
    "nvdCap": 10,                   # §4.2:NVD 重大漏洞個別列出的上限
    "epssMinCoverage": 0.5,         # §4.2:EPSS 覆蓋率下限(M4 第 06 張)
    "euvdWindowDays": 21,           # §4.2:EUVD 的視窗(M4 第 07 張)
    "darkwebDisplayLimit": 60,      # §5.3、§6.12、附錄 B DARKWEB_LIMIT
    "sourceStaleDays": 30,          # §4.3:來源長期無新資料的預設天數
    "shortSummaryMinChars": 10,     # §6.4:沒有網址且摘要短於此值算內容不足
    # §4.3 S-10:各來源多久沒有新資料算異常(天);沒列的用 sourceStaleDays
    "sourceStaleDaysByKey": {"cisa_kev": 1, "ransomware_live": 1, "ransomlook": 1, "epss": 1, "nvd": 2, "psirt_fortinet": 40},
    "sourceStaleDaysByCategory": {"filtered_news": 5, "mirror_research": 14},
    "sourceQuietDaysByCategory": {"filtered_news": 30},
    # 各新聞來源的數量上限(過濾之後才套用)
    "newsSourceCaps": {"news_bleeping": 30, "news_therecord": 30, "news_hackernews": 30, "news_securityweek": 30, "news_databreaches": 20,
                       "news_csn": 30, "research_unit42": 10, "research_mandiant": 10, "ot_securityweek": 8, "ot_industrialcyber": 8,   # M4 第 08 張
                       "cert_jpcert": 8, "cert_certeu": 8, "cert_nukib": 8,
                       "cert_enisa": 8, "research_dragos": 10, "research_nozomi": 8, "research_sansics": 6, "research_team82": 10,     # M4 第 09 張(鏡像)
                       "ot_darkreading": 8},
    "newsSourceWindowDays": {"research_unit42": 14, "research_mandiant": 14, "ot_securityweek": 14, "ot_industrialcyber": 14,          # §4.2
                             "cert_jpcert": 14, "cert_certeu": 14, "cert_nukib": 30,
                             "cert_enisa": 30, "research_dragos": 14, "research_nozomi": 30, "research_sansics": 30, "research_team82": 30,
                             "ot_darkreading": 14},
}


class ParamsTest(unittest.TestCase):
    def test_golden_params_are_the_ones_in_appendix_e(self):
        self.assertEqual(load_golden()["params"], SPEC_PARAMS)

    def test_code_params_serialize_to_the_same(self):
        self.assertEqual(rt.serialize()["params"], SPEC_PARAMS)

    def test_confirmation_windows_come_from_the_params(self):
        from collector import confirmations as cf
        self.assertEqual((cf.CONFIRMATION_LOOKBACK_DAYS, cf.CONFIRMATION_REACH_DAYS, cf.CONFIRMATION_GROUP_REACH_DAYS),
                         (SPEC_PARAMS["confirmationLookbackDays"], SPEC_PARAMS["confirmationReachDays"],
                          SPEC_PARAMS["confirmationGroupReachDays"]))
        self.assertIs(cf.CONFIRMATION_LOOKBACK_DAYS, rt.PARAMS["confirmationLookbackDays"])
        self.assertIs(cf.CONFIRMATION_REACH_DAYS, rt.PARAMS["confirmationReachDays"])
        self.assertIs(cf.CONFIRMATION_GROUP_REACH_DAYS, rt.PARAMS["confirmationGroupReachDays"])

    def test_source_windows_caps_and_limits_come_from_the_params(self):
        """M3 第 15 張(L2-10):這八個值原本寫死在各模組,黃金檔保護不到。每個模組的常數必須**取自** PARAMS(不是剛好相等)。"""
        from collector import admiralty, cisa_ics, cisa_kev, claims, epss, euvd, news_rss, nvd, pipeline, psirt, source_contract, twcert
        wired = ((cisa_kev, "KEV_WINDOW_DAYS", "kevWindowDays"), (claims, "RANSOM_WINDOW_DAYS", "ransomWindowDays"),
                 (news_rss, "NEWS_WINDOW_DAYS", "newsWindowDays"), (twcert, "WINDOW_DAYS", "twcertWindowDays"),
                 (twcert, "CAP", "twcertChannelCap"), (pipeline, "DARKWEB_LIMIT", "darkwebDisplayLimit"),
                 (cisa_ics, "WINDOW_DAYS", "cisaIcsWindowDays"), (cisa_ics, "CAP", "cisaIcsCap"),
                 (psirt, "WINDOW_DAYS", "psirtWindowDays"), (psirt, "CAP", "psirtCap"),
                 (nvd, "WINDOW_DAYS", "nvdWindowDays"), (nvd, "CAP", "nvdCap"), (nvd, "CRITICAL", "cvssCritical"),
                 (epss, "MIN_COVERAGE", "epssMinCoverage"), (euvd, "WINDOW_DAYS", "euvdWindowDays"),
                 (source_contract, "DEFAULT_STALE_DAYS", "sourceStaleDays"), (admiralty, "SHORT_MIN_SUMMARY", "shortSummaryMinChars"),
                 (source_contract, "STALE_DAYS_BY_KEY", "sourceStaleDaysByKey"),
                 (source_contract, "STALE_DAYS_BY_CATEGORY", "sourceStaleDaysByCategory"), (news_rss, "CAPS", "newsSourceCaps"), (news_rss, "WINDOWS", "newsSourceWindowDays"))
        for module, name, key in wired:
            with self.subTest(key=key):
                self.assertEqual(getattr(module, name), SPEC_PARAMS[key])
                source = Path(module.__file__).read_text(encoding="utf-8")
                self.assertRegex(source, rf'(?m)^{name} = \S*PARAMS\["{key}"\]', f"{module.__name__}.{name} 必須取自 PARAMS[{key!r}]")

    def test_every_news_source_takes_its_cap_from_the_params(self):
        """每個新聞來源的上限取自 `params.newsSourceCaps`,而且表裡的來源與實際的來源一一對應(多一個、少一個都要被發現)。"""
        from collector import news_rss
        caps = {source.spec.key: source.cap for source in news_rss.SOURCES}
        self.assertEqual(caps, SPEC_PARAMS["newsSourceCaps"])
        windows = {source.spec.key: source.window_days for source in news_rss.SOURCES}
        self.assertEqual(windows, {key: SPEC_PARAMS["newsSourceWindowDays"].get(key, SPEC_PARAMS["newsWindowDays"]) for key in caps})
        self.assertLessEqual(set(SPEC_PARAMS["newsSourceWindowDays"]), set(caps), "視窗表裡不得有沒在收的來源")
        source = Path(news_rss.__file__).read_text(encoding="utf-8")                      # 來源表由 `_source` 建:上限與視窗只在那裡取一次
        self.assertEqual((source.count("CAPS[key]"), source.count("WINDOWS.get(key, NEWS_WINDOW_DAYS)")), (1, 1))

    def test_the_stale_tables_are_the_ones_the_threshold_uses(self):
        from collector import source_contract as sc
        self.assertEqual(sc.stale_threshold("cisa_kev"), 1)
        self.assertEqual(sc.stale_threshold("psirt_fortinet"), 40)
        self.assertEqual(sc.stale_threshold("news_x", "filtered_news"), 5)
        self.assertEqual(sc.stale_threshold("nvd", "filtered_news"), 2, "來源自己的天數優先於類別的")
        self.assertEqual(sc.stale_threshold("other"), SPEC_PARAMS["sourceStaleDays"])

    def test_aggregator_cross_tolerances_come_from_the_params(self):
        from datetime import timedelta
        from collector import darkweb_cross as dc
        self.assertEqual(dc.DATE_TOLERANCE, timedelta(days=SPEC_PARAMS["aggregatorDateToleranceDays"]))
        self.assertIs(dc.SUBSTRING_MIN_LEN, rt.PARAMS["aggregatorVictimSubstringMinLen"])
        self.assertEqual(dc.SUBSTRING_MIN_LEN, SPEC_PARAMS["aggregatorVictimSubstringMinLen"])

    def test_the_archive_retention_comes_from_the_params(self):   # M2 第 03 張;第 04 張的歷史也從這裡取值
        from collector import archive
        self.assertIs(archive.RETENTION_DAYS, rt.PARAMS["eventRetentionDays"])
        self.assertEqual(archive.RETENTION_DAYS, SPEC_PARAMS["eventRetentionDays"])

    def test_the_carry_window_is_taken_from_the_params(self):               # §6.11;M2 第 06 張決議 R7
        from collector import rejudge
        self.assertIs(rejudge.CARRY_DAYS, rt.PARAMS["carryDays"])
        self.assertEqual(rejudge.CARRY_DAYS, SPEC_PARAMS["carryDays"])


    def test_the_kev_flip_threshold_and_days_are_taken_from_the_params(self):   # §6.5.1;M2 第 11 張決議 F4
        from collector import kev_flags
        self.assertIs(kev_flags.SUSPECT_THRESHOLD, rt.PARAMS["kevFlipSuspect"])
        self.assertIs(kev_flags.FLIP_DAYS, rt.PARAMS["kevFlipDays"])
        self.assertEqual((kev_flags.SUSPECT_THRESHOLD, kev_flags.FLIP_DAYS), (SPEC_PARAMS["kevFlipSuspect"], SPEC_PARAMS["kevFlipDays"]))


# 附錄 E `confirmation` 一節的字面值(規格是獨立來源)
SPEC_CONFIRMATION = {
    "requiredFields": ["evidence_type", "evidence_urls"],
    "statusValues": ["confirmed", "retracted", "pending"],
    "evidenceTypes": ["VICTIM_STATEMENT", "REGULATOR", "LAW_ENFORCEMENT", "INDEPENDENT_REPORTING"],
    "companyMatchRequiresConfirmedAt": True,
    "windowInclusive": True,
    "cases": [
        {"match": "company", "itemDate": "T-30d", "expect": "hit"},
        {"match": "company", "itemDate": "T-30d-1s", "expect": "miss"},
        {"match": "company", "itemDate": "T+14d", "expect": "hit"},
        {"match": "company", "itemDate": "T+14d+1s", "expect": "miss"},
        {"match": "company+group", "itemDate": "T+45d", "expect": "hit"},
        {"match": "company+group", "itemDate": "T+45d+1s", "expect": "miss"},
        {"match": "id", "itemDate": "T+400d", "expect": "hit"},
        {"match": "company", "confirmedAt": None, "expect": "rejected"},
    ],
}


# 附錄 E `kpiClassification` 一節的字面值(§6.8;規格是獨立來源,自 SPEC 附錄 E 原文取出)
SPEC_KPI_CLASSIFICATION = [{'order': 1,
  'when': 'vuln',
  'result': [],
  'probe': {'tags': ['vuln'], 'matchedCompanies': ['c1'], 'sectors': ['semiconductor']}},
 {'order': 2,
  'when': 'no sectors AND no matchedCompanies',
  'result': [],
  'probe': {'tags': [], 'sectors': [], 'matchedCompanies': []}},
 {'order': 3,
  'when': 'confidence = unverified OR unverifiedClaim',
  'result': ['unverified'],
  'probe': {'tags': ['darkweb'], 'sectors': ['semiconductor'], 'confidence': 'unverified'}},
 {'order': 4,
  'when': 'NOT is_incident',
  'result': [],
  'probe': {'tags': ['ransom'], 'sectors': ['semiconductor'], 'confidence': 'credible', 'isIncident': False}},
 {'order': 5,
  'when': 'ransom OR leak → add ransomLeak',
  'result': ['ransomLeak', 'semi'],
  'probe': {'tags': ['ransom'],
            'sectors': ['semiconductor'],
            'victimGroups': ['semiconductor'],
            'confidence': 'confirmed',
            'isIncident': True}},
 {'order': 6,
  'when': 'add kpiKey of victim groups and keyword sectors',
  'result': ['ems'],
  'probe': {'tags': [],
            'sectors': ['electronics'],
            'victimGroups': ['electronics'],
            'confidence': 'confirmed',
            'isIncident': True}},
 {'order': 7,
  'when': 'group A suppressKeywordOnly B AND victims only in A AND B only by keyword → drop B',
  'result': ['big5'],
  'probe': {'tags': [],
            'sectors': ['big5'],
            'victimGroups': ['big5'],
            'keywordSectors': ['electronics'],
            'confidence': 'confirmed',
            'isIncident': True},
  'negativeProbes': [{'probe': {'tags': [],
                                'sectors': ['big5', 'electronics'],
                                'victimGroups': ['big5', 'electronics'],
                                'confidence': 'confirmed',
                                'isIncident': True},
                      'expect': ['big5', 'ems']}]}]


class KpiClassificationSectionTest(unittest.TestCase):
    """附錄 E `kpiClassification` 一節(§6.8、INV-28;M2 第 07 張)。"""

    def test_golden_section_is_appendix_e(self):
        self.assertEqual(load_golden()["kpiClassification"], SPEC_KPI_CLASSIFICATION)

    def test_code_table_serializes_to_the_same(self):
        self.assertEqual(rt.serialize()["kpiClassification"], SPEC_KPI_CLASSIFICATION)

    def test_every_probe_and_negative_probe_of_the_real_golden_file_passes(self):
        self.assertEqual(kpi_problems(load_golden()), [])

    def test_a_wrong_result_names_exactly_that_row(self):
        for i, row in enumerate(SPEC_KPI_CLASSIFICATION):
            g = load_golden()
            g["kpiClassification"][i]["result"] = ["x"]
            self.assertEqual(kpi_problems(g), [f"kpiClassification 第 {row['order']} 列 的結果是 {row['result']},預期 ['x']"])

    def test_a_wrong_negative_expectation_is_reported_and_probe_problems_runs_the_section(self):
        g = load_golden()
        g["kpiClassification"][6]["negativeProbes"][0]["expect"] = ["big5"]
        self.assertEqual(probe_problems(g, real_evaluate),
                         ["kpiClassification 第 7 列 的反例 0 結果是 ['big5', 'ems'],預期 ['big5']"])


# 附錄 E `transition` 一節的字面值(§6.9;規格是獨立來源)
SPEC_TRANSITION = {
    "priorityRank": {"P3": 0, "P2": 1, "P1": 2, "P0": 3},
    "confidenceRank": {"unverified": 0, "credible": 1, "confirmed": 2},
    "compare": "tuple(priorityRank, confidenceRank)",
    "status": {"greater": "ESCALATED", "less": "DE-ESCALATED", "equal": "ONGOING", "noPrevious": "NEW"},
    "cases": [
        {"from": ["P2", "credible"], "to": ["P1", "credible"], "expect": "ESCALATED"},
        {"from": ["P1", "credible"], "to": ["P1", "confirmed"], "expect": "ESCALATED"},
        {"from": ["P1", "confirmed"], "to": ["P1", "confirmed"], "expect": "ONGOING"},
        {"from": ["P1", "confirmed"], "to": ["P2", "confirmed"], "expect": "DE-ESCALATED"},
        {"from": ["P1", "confirmed"], "to": ["P1", "credible"], "expect": "DE-ESCALATED"},
        {"from": None, "to": ["P3", "credible"], "expect": "NEW"},
    ],
}


class TransitionSectionTest(unittest.TestCase):
    """附錄 E `transition` 一節(§6.9、AC-T01～T03;M2 第 05 張決議 T1)。"""

    def test_golden_transition_section_is_appendix_e(self):
        self.assertEqual(load_golden()["transition"], SPEC_TRANSITION)

    def test_code_table_serializes_to_the_same(self):
        self.assertEqual(rt.serialize()["transition"], SPEC_TRANSITION)

    def test_every_case_of_the_real_golden_file_passes(self):
        self.assertEqual(transition_problems(load_golden()), [])

    def test_a_wrong_expectation_names_exactly_that_case(self):
        flip = {"ESCALATED": "ONGOING", "DE-ESCALATED": "ONGOING", "ONGOING": "ESCALATED", "NEW": "ONGOING"}
        for i in range(len(SPEC_TRANSITION["cases"])):
            g = load_golden()
            case = g["transition"]["cases"][i]
            case["expect"] = flip[case["expect"]]
            self.assertEqual(transition_problems(g), [f"transition.cases[{i}] 的結果是 {SPEC_TRANSITION['cases'][i]['expect']},"
                                                      f"預期 {case['expect']}"])

    def test_probe_problems_runs_the_transition_cases_too(self):
        g = load_golden()
        g["transition"]["cases"][0]["expect"] = "ONGOING"
        self.assertEqual(probe_problems(g, real_evaluate), ["transition.cases[0] 的結果是 ESCALATED,預期 ONGOING"])


class FallbackRowTest(unittest.TestCase):
    """附錄 E:`priorityRules` 保底列(`R-RESEARCH`)的 `when` 寫 `otherwise`,與 admiralty、assessment、sop 各節一致。"""

    def test_golden_fallback_row_says_otherwise(self):
        last = load_golden()["priorityRules"][-1]
        self.assertEqual((last["id"], last["when"]), ("R-RESEARCH", "otherwise"))

    def test_code_table_says_otherwise_too(self):
        self.assertEqual(rt.serialize()["priorityRules"][-1]["when"], "otherwise")


class ConfirmationSectionTest(unittest.TestCase):
    def test_golden_confirmation_section_is_appendix_e(self):
        self.assertEqual(load_golden()["confirmation"], SPEC_CONFIRMATION)

    def test_code_table_serializes_to_the_same(self):
        self.assertEqual(rt.serialize()["confirmation"], SPEC_CONFIRMATION)

    def test_evidence_types_and_statuses_match_the_parser(self):
        from collector import confirmations as cf
        self.assertEqual(set(rt.CONFIRMATION["evidenceTypes"]), set(cf.VALID_EVIDENCE_TYPES))
        self.assertEqual(len(rt.CONFIRMATION["evidenceTypes"]), len(cf.VALID_EVIDENCE_TYPES))


FLIPPED = {"hit": "miss", "miss": "hit", "rejected": "hit"}


class ConfirmationProbeTest(unittest.TestCase):
    """AC-C05:`confirmation.cases` 逐一經真實的 `parse_confirmations` / `ConfirmationBook.apply` 執行。"""

    def test_every_case_of_the_real_golden_file_passes(self):
        self.assertEqual(confirmation_problems(load_golden()), [])

    def test_probe_problems_runs_the_confirmation_cases_too(self):
        self.assertEqual(probe_problems(load_golden(), real_evaluate), [])
        g = load_golden()
        g["confirmation"]["cases"][1]["expect"] = "hit"
        self.assertEqual(probe_problems(g, real_evaluate), ["confirmation.cases[1] 的結果是 miss,預期 hit"])

    def test_a_wrong_expectation_names_exactly_that_case(self):
        n = len(SPEC_CONFIRMATION["cases"])
        for i in range(n):
            g = load_golden()
            case = g["confirmation"]["cases"][i]
            case["expect"] = FLIPPED[case["expect"]]
            got = confirmation_problems(g)
            self.assertEqual(len(got), 1, (i, got))
            self.assertTrue(got[0].startswith(f"confirmation.cases[{i}] 的結果是"), got)

    def test_window_edges_move_with_the_params(self):
        # 邊界是「含」:把某天的 case 往外推一秒必須翻成 miss,往內推一秒必須維持 hit(探針真的在量窗口)
        for case_i, (inside, outside) in {0: ("T-30d+1s", "T-30d-1s"), 2: ("T+14d-1s", "T+14d+1s"),
                                          4: ("T+45d-1s", "T+45d+1s")}.items():
            g = load_golden()
            g["confirmation"]["cases"][case_i]["itemDate"] = inside
            self.assertEqual(confirmation_problems(g), [], inside)
            g["confirmation"]["cases"][case_i]["itemDate"] = outside
            self.assertEqual(len(confirmation_problems(g)), 1, outside)

    def test_missing_or_malformed_section_is_reported(self):
        g = load_golden()
        g["confirmation"] = {}
        self.assertEqual(confirmation_problems(g), ["confirmation 缺 cases 清單"])
        g["confirmation"] = []
        self.assertEqual(confirmation_problems(g), [])        # 空清單 = 尚未啟用的節(例如 kpiClassification)

    def test_unknown_match_kind_and_bad_offset_are_reported(self):
        g = load_golden()
        g["confirmation"]["cases"][0]["match"] = "nonsense"
        g["confirmation"]["cases"][1]["itemDate"] = "yesterday"
        got = confirmation_problems(g)
        self.assertEqual(len(got), 2)
        self.assertIn("confirmation.cases[0]", got[0])
        self.assertIn("confirmation.cases[1]", got[1])

    def test_content_drift_in_the_confirmation_section_is_detected(self):
        code = rt.serialize()
        for name, (mutate, where) in {
            "改證據型別": (lambda s: s["evidenceTypes"].pop(), "confirmation.evidenceTypes 列數不同(程式 4、黃金檔 3)"),
            "改必填欄位": (lambda s: s["requiredFields"].append("note"), "confirmation.requiredFields 列數不同(程式 2、黃金檔 3)"),
            "改狀態值": (lambda s: s["statusValues"].remove("pending"), "confirmation.statusValues 列數不同(程式 3、黃金檔 2)"),
            "關掉 company 需要 confirmedAt": (lambda s: s.__setitem__("companyMatchRequiresConfirmedAt", False),
                                            "confirmation.companyMatchRequiresConfirmedAt"),
            "關掉含邊界": (lambda s: s.__setitem__("windowInclusive", False), "confirmation.windowInclusive"),
            "少一個 case": (lambda s: s["cases"].pop(), "confirmation.cases 列數不同(程式 8、黃金檔 7)"),
            "改 case 預期": (lambda s: s["cases"][0].__setitem__("expect", "miss"), "confirmation.cases 第 1 列"),
        }.items():
            g = load_golden()
            mutate(g["confirmation"])
            self.assertEqual(golden_problems(code, g), ["程式內規則表序列化後與黃金檔內容不同", f"  位置:{where}"], name)

    def test_swapped_cases_are_caught_by_content_comparison(self):
        # case 的順序沒有語意(每個 case 自帶 match、itemDate、expect),所以探針都會過;
        # 順序被調換由逐列內容比對(AC-C03)抓到
        g = load_golden()
        cases = g["confirmation"]["cases"]
        cases[0], cases[1] = cases[1], cases[0]
        self.assertEqual(confirmation_problems(g), [])
        self.assertEqual(golden_problems(rt.serialize(), g), ["程式內規則表序列化後與黃金檔內容不同",
                                                             "  位置:confirmation.cases 第 1 列", "  位置:confirmation.cases 第 2 列"])

    def test_a_wrong_expectation_swapped_between_cases_is_pinpointed(self):
        # 只對調兩個 case 的 expect(hit ↔ miss):兩個 case 都該被點名
        g = load_golden()
        cases = g["confirmation"]["cases"]
        cases[0]["expect"], cases[1]["expect"] = cases[1]["expect"], cases[0]["expect"]
        got = confirmation_problems(g)
        self.assertEqual(len(got), 2)
        self.assertTrue(got[0].startswith("confirmation.cases[0]") and got[1].startswith("confirmation.cases[1]"), got)

    def test_code_side_drift_is_pinpointed_by_the_probe(self):
        # 程式端的窗口被改動(例如後窗 14 → 13 天),黃金檔不變:探針必須指出 T+14d 那一列
        from unittest import mock
        with mock.patch.object(cf, "CONFIRMATION_REACH_DAYS", 13):
            got = confirmation_problems(load_golden())
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0].startswith("confirmation.cases[2]"), got)


class SerializeAndCliTest(unittest.TestCase):
    def test_serialize_arguments(self):
        self.assertEqual(rt.serialize(version="2030-01-01")["rulesVersion"], "2030-01-01")
        only = rt.serialize(tables={"priorityRules": [{"key": "K"}]})
        self.assertEqual(only["priorityRules"], [{"key": "K"}])
        self.assertEqual(only["sop"], [])                       # 沒給的節補空清單
        copy_of = rt.serialize()
        copy_of["priorityRules"][0]["priority"] = "P9"           # 序列化結果是深拷貝,不影響程式內資料表
        self.assertEqual(rt.PRIORITY_RULES[0]["priority"], "P0")

    def test_cli_prints_golden_text(self):
        import subprocess
        out = subprocess.run([sys.executable, "-B", "-m", "collector.rules_table"], cwd=ROOT, capture_output=True,
                             text=True, encoding="utf-8", check=True).stdout
        self.assertEqual(out, GOLDEN_PATH.read_text(encoding="utf-8"))


class ProbeDrivenTest(unittest.TestCase):
    def test_every_row_probe_lands_on_its_own_row(self):
        self.assertEqual(probe_problems(load_golden(), real_evaluate), [])

    def test_every_row_has_probe_and_negative_probes_cover_masking(self):
        for row in load_golden()["priorityRules"]:
            self.assertIsInstance(row.get("probe"), dict, row["key"])
        # 最後一列(保底)與被前列遮蔽風險最高的 P1 列都要有反例
        by_key = {r["key"]: r for r in load_golden()["priorityRules"]}
        self.assertTrue(by_key["P1-KEV"]["negativeProbes"])
        self.assertTrue(by_key["P3-RESEARCH"]["negativeProbes"])


class SopAndAssessmentProbeTest(unittest.TestCase):
    """`sop` 與 `assessment` 的探針:每列、每個成員、每個反例都真的執行(AC-C05、AC-C06)。"""

    def setUp(self):
        self.golden = load_golden()

    def sop_problems(self, mutate):
        g = copy.deepcopy(self.golden)
        mutate(g)
        return sop_probe_problems(g, real_sop)

    def assessment_problems(self, mutate):
        g = copy.deepcopy(self.golden)
        mutate(g)
        return assessment_probe_problems(g, RealAssessment())

    def test_real_golden_passes(self):
        self.assertEqual(sop_probe_problems(self.golden, real_sop), [])
        self.assertEqual(assessment_probe_problems(self.golden, RealAssessment()), [])

    def test_shape_and_coverage(self):
        self.assertEqual([r["order"] for r in self.golden["sop"]], list(range(1, 11)))
        for row in self.golden["sop"]:
            for field in ("when", "code", "owner", "sla", "probe"):
                self.assertIn(field, row, row["order"])
        for table, count in (("confLevel", 4), ("verify", 3), ("twLevel", 8), ("action", 9), ("srcHealth", 3)):
            rows = self.golden["assessment"][table]
            self.assertEqual([r["order"] for r in rows], list(range(1, count + 1)), table)
            for row in rows:
                self.assertIsInstance(row.get("probe"), dict, (table, row["order"]))

    def test_sop_checker_catches_each_kind_of_drift(self):
        self.assertIn("sop 第 3 列缺 probe", self.sop_problems(lambda g: g["sop"][2].pop("probe")))
        out = self.sop_problems(lambda g: g["sop"][5]["probe"].__setitem__("tags", ["kev", "darkweb", "ioc"]))
        self.assertEqual(out, [])                                             # 仍落在第 6 列(kev 先於 darkweb、ioc)
        out = self.sop_problems(lambda g: g["sop"][5].__setitem__("probe", {"tags": ["ot"], "tier": 1}))
        self.assertIn("sop 第 6 列的probe落在第 3 列", out)
        out = self.sop_problems(lambda g: g["sop"][4]["memberProbes"].append({"tags": ["kev"]}))
        self.assertIn("sop 第 5 列的成員探針 1落在第 6 列", out)
        for field, value in (("code", "T-99"), ("owner", "x"), ("sla", "x")):
            out = self.sop_problems(lambda g: g["sop"][1].__setitem__(field, value))
            self.assertIn("sop 第 2 列的probe輸出與該列的代號、Owner 或 SLA 不符", out, field)
        out = self.sop_problems(lambda g: g["sop"][3].__setitem__("code", "T-07"))
        self.assertIn("保留代號 T-07 出現在 sop 規則列", out)
        out = self.sop_problems(lambda g: g["sop"][7]["probe"]["iocStats"].__setitem__("c2HighConfidence", 0))
        self.assertIn("sop 第 8 列的probe落在第 9 列", out)

    def test_assessment_checker_catches_each_kind_of_drift(self):
        self.assertEqual(assessment_probe_problems({"assessment": []}, RealAssessment()), ["assessment 不是物件"])
        out = self.assessment_problems(lambda g: g["assessment"]["twLevel"][3].pop("probe"))
        self.assertIn("assessment.twLevel 第 4 列缺 probe", out)
        out = self.assessment_problems(lambda g: g["assessment"]["twLevel"][3].__setitem__("result", "高"))
        self.assertIn("assessment.twLevel 第 4 列的 probe 評為 中,預期 高", out)
        out = self.assessment_problems(lambda g: g["assessment"]["twLevel"][3].__setitem__("probe", {"matchedCompanies": ["c"]}))
        self.assertIn("assessment.twLevel 第 4 列的 probe 落在第 1 列", out)
        out = self.assessment_problems(lambda g: g["assessment"]["twLevel"][2]["negativeProbes"][0].__setitem__("expect", "高"))
        self.assertIn("assessment.twLevel 第 3 列的反例 0 評為 無,預期 高", out)
        for table in ("confLevel", "verify", "action", "srcHealth"):
            out = self.assessment_problems(lambda g: g["assessment"][table][0].__setitem__("result", "X"))
            self.assertTrue(any(f"assessment.{table} 第 1 列" in p for p in out), table)


class AdmiraltyProbeTest(unittest.TestCase):
    """`admiralty` 一節的探針:每列、每個成員、每個反例都真的執行(AC-C05、AC-C06)。"""

    def test_every_admiralty_probe_lands_on_its_own_row(self):
        self.assertEqual(admiralty_probe_problems(load_golden(), RealAdmiralty()), [])

    def test_every_admiralty_row_is_probed_and_members_cover_the_code_sets(self):
        adm = load_golden()["admiralty"]
        self.assertEqual([r["order"] for r in adm["sourceReliability"]], list(range(1, 9)))
        self.assertEqual([r["order"] for r in adm["infoCredibility"]], list(range(1, 12)))
        for row in adm["infoCredibility"]:
            self.assertIsInstance(row.get("probe"), dict, row["order"])
        # 以集合為準的列:程式用的集合就是黃金檔的 members(單一真相)
        for order, code_set in ((1, admiralty.OFFICIAL), (4, admiralty.SECURITY_MEDIA), (5, admiralty.SECONDHAND),
                                (6, admiralty.MACHINE_FEEDS), (7, admiralty.AGGREGATORS)):
            self.assertEqual(set(adm["sourceReliability"][order - 1]["members"]), set(code_set), order)

    def test_confidence_map_matches_the_function(self):
        mapping = load_golden()["admiralty"]["confidenceMap"]
        parsed = {}
        for span, label in mapping.items():
            low, _, high = span.partition("-")
            for n in range(int(low), int(high or low) + 1):
                parsed[n] = label
        self.assertEqual(sorted(parsed), [1, 2, 3, 4, 5, 6])
        for n, label in parsed.items():
            self.assertEqual(admiralty.confidence_of(n), label, n)


class AdmiraltyCheckersCatchDriftTest(unittest.TestCase):
    def setUp(self):
        self.golden = load_golden()
        self.ev = RealAdmiralty()

    def problems_for(self, mutate):
        g = copy.deepcopy(self.golden)
        mutate(g)
        return admiralty_probe_problems(g, self.ev)

    def test_not_an_object(self):
        self.assertEqual(admiralty_probe_problems({"admiralty": []}, self.ev), ["admiralty 不是物件"])

    def test_missing_probes_are_reported(self):
        self.assertIn("shortCircuit 缺 probe", self.problems_for(lambda g: g["admiralty"]["shortCircuit"].pop("probe")))
        self.assertIn("sourceLedgerOverride 缺 probe",
                      self.problems_for(lambda g: g["admiralty"]["sourceLedgerOverride"].pop("probe")))
        self.assertIn("infoCredibility 第 3 列缺 probe", self.problems_for(lambda g: g["admiralty"]["infoCredibility"][2].pop("probe")))
        self.assertIn("sourceReliability 第 2 列缺 members", self.problems_for(lambda g: g["admiralty"]["sourceReliability"][1].pop("members")))

    def test_wrong_results_are_reported(self):
        self.assertIn("shortCircuit 的 probe 輸出不等於該列的 result",
                      self.problems_for(lambda g: g["admiralty"]["shortCircuit"]["result"].__setitem__("admiralty", "F5")))
        self.assertIn("sourceLedgerOverride 的 probe 輸出不等於 expectRel",
                      self.problems_for(lambda g: g["admiralty"]["sourceLedgerOverride"].__setitem__("expectRel", "C")))
        out = self.problems_for(lambda g: g["admiralty"]["sourceReliability"][0].__setitem__("result", "B"))
        self.assertTrue(any("評為 A,預期 B" in p for p in out))
        out = self.problems_for(lambda g: g["admiralty"]["infoCredibility"][2].__setitem__("result", 2))
        self.assertIn("infoCredibility 第 3 列的 probe 評為 1,預期 2", out)

    def test_probe_landing_on_another_row_is_reported(self):
        out = self.problems_for(lambda g: g["admiralty"]["infoCredibility"][10].__setitem__(
            "probe", {"tags": ["kev"], "sourceKey": "cisa_kev"}))
        self.assertIn("infoCredibility 第 11 列的 probe 落在第 3 列", out)
        out = self.problems_for(lambda g: g["admiralty"]["sourceReliability"][3]["members"].append("cisa_kev"))
        self.assertIn("sourceReliability 第 4 列的成員 cisa_kev 落在第 1 列", out)

    def test_negative_probe_and_member_probes_are_executed(self):
        out = self.problems_for(lambda g: g["admiralty"]["infoCredibility"][1]["negativeProbes"][0].__setitem__("expectCred", 5))
        self.assertIn("infoCredibility 第 2 列的反例 0 評為 3,預期 5", out)
        out = self.problems_for(lambda g: g["admiralty"]["sourceReliability"][0]["members"].append("some_unlisted_source"))
        self.assertTrue(out)
        # 第 5 列的成員探針(官方與 psirt 成員)被逐一執行
        out = self.problems_for(lambda g: g["admiralty"]["infoCredibility"][4].__setitem__("memberProbesFrom", "admiralty.sourceReliability[4..4].members"))
        self.assertTrue(any("的成員" in p and "落在第" in p for p in out))

    def test_the_real_golden_file_probes_members_of_the_referenced_rows(self):
        self.assertEqual(_member_orders("admiralty.sourceReliability[1..2].members"), [1, 2])
        self.assertEqual(_member_orders("x"), [])
        self.assertEqual(_member_orders(None), [])


class CheckersCatchDriftTest(unittest.TestCase):
    """檢查本身必須會抓錯:餵入被動過手腳的資料,應該回報問題。"""

    def setUp(self):
        self.golden = load_golden()
        self.code = rt.serialize()

    def problems_for(self, mutate):
        g = copy.deepcopy(self.golden)
        mutate(g)
        return golden_problems(self.code, g)

    def test_content_drift_detected(self):
        for name, fn in {
            "改優先序": lambda g: g["priorityRules"][0].__setitem__("priority", "P1"),
            "改代號": lambda g: g["priorityRules"][1].__setitem__("id", "R-OTHER"),
            "改順序": lambda g: g["priorityRules"].reverse(),
            "少一列": lambda g: g["priorityRules"].pop(),
            "多一列": lambda g: g["priorityRules"].append(dict(g["priorityRules"][0], key="X", order=9)),
            "改說明": lambda g: g["priorityRules"][0].__setitem__("when", "kev"),
            "改探針": lambda g: g["priorityRules"][0]["probe"].__setitem__("kevRansom", False),
            "改參數": lambda g: g["params"].__setitem__("x", 1),
            "改schema": lambda g: g.__setitem__("schemaVersion", 2),
            "改附註": lambda g: g.__setitem__("probeNote", "x"),
            "其他節多一列": lambda g: g["kpiClassification"].append({"key": "x"}),
            "transition 改順位": lambda g: g["transition"]["priorityRank"].__setitem__("P0", 9),
            "改保留代號": lambda g: g["reservedSopCodes"].append("T-09"),
            "sop 改 Owner": lambda g: g["sop"][0].__setitem__("owner", "x"),
            "assessment 改結果": lambda g: g["assessment"]["verify"][0].__setitem__("result", "x"),
        }.items():
            with self.subTest(name):
                self.assertIn("程式內規則表序列化後與黃金檔內容不同", self.problems_for(fn))

    def test_content_drift_names_where_it_is(self):                          # 第 14 張:任一條規則被改動,指出是哪一列
        g0 = self.golden
        p0 = g0["priorityRules"][0]
        label = lambda row: row.get("key") or row.get("code") or row.get("id")  # noqa: E731
        cases = {
            "改說明": (lambda g: g["priorityRules"][0].__setitem__("when", "kev"), f"priorityRules 第 1 列({p0['key']})"),
            "改探針": (lambda g: g["priorityRules"][0]["probe"].__setitem__("kevRansom", False), f"priorityRules 第 1 列({p0['key']})"),
            "改代號": (lambda g: g["priorityRules"][1].__setitem__("id", "R-OTHER"),
                       f"priorityRules 第 2 列({g0['priorityRules'][1]['key']})"),
            "sop 改 Owner": (lambda g: g["sop"][0].__setitem__("owner", "x"), f"sop 第 1 列({label(g0['sop'][0])})"),
            "少一列": (lambda g: g["priorityRules"].pop(),
                       f"priorityRules 列數不同(程式 {len(g0['priorityRules'])}、黃金檔 {len(g0['priorityRules']) - 1})"),
            "改參數": (lambda g: g["params"].__setitem__("x", 1), "params.x"),
            "改schema": (lambda g: g.__setitem__("schemaVersion", 2), "schemaVersion"),
        }
        for name, (fn, where) in cases.items():
            with self.subTest(name):
                out = self.problems_for(fn)
                self.assertIn("程式內規則表序列化後與黃金檔內容不同", out)
                self.assertIn(f"  位置:{where}", out)
        self.assertEqual([p for p in golden_problems(self.code, copy.deepcopy(g0)) if "位置" in p], [], "前提:未改動時沒有位置")

    def test_version_mismatch_detected_even_if_content_same(self):
        out = self.problems_for(lambda g: g.__setitem__("rulesVersion", "2030-01-01"))
        self.assertIn("程式內 rulesVersion 不等於黃金檔", out)
        self.assertNotIn("程式內規則表序列化後與黃金檔內容不同", out)

    def test_bad_version_format_detected(self):
        for bad in ("2026-11", "2026-13-01", "2026-11-02ab", "v1", "", None, 5, "2026-11-02A"):
            with self.subTest(bad=bad):
                self.assertIn("黃金檔的 rulesVersion 格式不合法", self.problems_for(lambda g: g.__setitem__("rulesVersion", bad)))

    def test_missing_top_level_section_detected(self):
        for name in rt.SECTIONS:
            with self.subTest(name):
                out = self.problems_for(lambda g: g.pop(name))
                self.assertIn(f"黃金檔缺少 {name} 一節(或不是清單)", out)

    def test_non_dict_golden(self):
        for bad in ([], None, "x", 3):
            self.assertEqual(golden_problems(self.code, bad), ["黃金檔頂層不是物件"])

    def test_missing_probe_fails(self):
        g = copy.deepcopy(self.golden)
        del row_of(g["priorityRules"], "P1-KEV")["probe"]
        self.assertEqual(probe_problems(g, real_evaluate), ["P1-KEV 缺 probe"])
        row_of(g["priorityRules"], "P1-KEV")["probe"] = "not a dict"
        self.assertEqual(probe_problems(g, real_evaluate), ["P1-KEV 缺 probe"])

    def test_probe_output_on_another_row_fails(self):
        g = copy.deepcopy(self.golden)
        row_of(g["priorityRules"], "P1-KEV")["probe"] = {"tags": ["kev"], "kevRansom": True}   # 實際會落在第 1 列
        self.assertEqual(probe_problems(g, real_evaluate), ["P1-KEV 的 probe 落在 P0-KEV-RANSOM"])

    def test_member_probes_are_executed_and_must_land_on_their_own_row(self):
        rows = self.golden["priorityRules"]
        ot = row_of(rows, "P2-OT-ADVISORY")
        self.assertEqual([m["tier"] for m in ot["memberProbes"]], [1, 2])
        self.assertTrue(row_of(rows, "P2-TW-RANSOM")["memberProbes"])
        g = copy.deepcopy(self.golden)
        row_of(g["priorityRules"], "P2-OT-ADVISORY")["memberProbes"][1]["tier"] = 3         # 實際落在保底列
        self.assertEqual(probe_problems(g, real_evaluate), ["P2-OT-ADVISORY 的成員探針 1 落在 P3-RESEARCH"])
        g = copy.deepcopy(self.golden)
        row_of(g["priorityRules"], "P2-OT-ADVISORY")["memberProbes"][0]["tier"] = 3
        self.assertEqual(probe_problems(g, real_evaluate), ["P2-OT-ADVISORY 的成員探針 0 落在 P3-RESEARCH"])

    def test_negative_probe_wrong_expectation_fails(self):
        g = copy.deepcopy(self.golden)
        row_of(g["priorityRules"], "P1-KEV")["negativeProbes"][0]["expectKey"] = "P3-RESEARCH"
        self.assertEqual(len(probe_problems(g, real_evaluate)), 1)

    def test_row_priority_or_id_mismatch_fails(self):
        for field, value in (("priority", "P2"), ("id", "R-X")):
            g = copy.deepcopy(self.golden)
            g["priorityRules"][0][field] = value
            self.assertEqual(probe_problems(g, real_evaluate),
                             ["P0-KEV-RANSOM 的 probe 輸出與該列的優先序或代號不符"])

    def test_too_broad_earlier_condition_masks_later_rows(self):
        conds = dict(rt.CONDITIONS, **{"P0-KEV-RANSOM": lambda item, params: True})
        evaluate = lambda item: rt.evaluate_priority(item, conditions=conds)   # noqa: E731
        out = probe_problems(self.golden, evaluate)
        self.assertIn("P1-KEV 的 probe 落在 P0-KEV-RANSOM", out)
        self.assertIn("P3-RESEARCH 的 probe 落在 P0-KEV-RANSOM", out)

    def test_reordered_table_is_caught_by_probes(self):
        table = copy.deepcopy(rt.PRIORITY_RULES)
        swap_orders(table, "P0-KEV-RANSOM", "P1-KEV")                    # P1-KEV 排到 P0 前面
        evaluate = lambda item: rt.evaluate_priority(item, table=table)  # noqa: E731
        problems = probe_problems(self.golden, evaluate)
        self.assertTrue(any("P0-KEV-RANSOM" in p and "P1-KEV" in p for p in problems), problems)   # 第 14 張:指出是哪一列


class EvaluationOrderTest(unittest.TestCase):
    def test_order_comes_from_data_not_list_position(self):
        item = {"tags": ["kev"], "kevRansom": True}
        self.assertEqual(rt.evaluate_priority(item)["key"], "P0-KEV-RANSOM")
        table = copy.deepcopy(rt.PRIORITY_RULES)
        swap_orders(table, "P0-KEV-RANSOM", "P1-KEV")
        self.assertEqual(rt.evaluate_priority(item, table=table)["key"], "P1-KEV")
        table.reverse()                                                  # 清單位置顛倒,order 不變
        self.assertEqual(rt.evaluate_priority(item, table=table)["key"], "P1-KEV")

    def test_first_hit_wins_with_multiple_matches(self):
        hit = rt.evaluate_priority({"tags": ["kev"], "kevRansom": True})
        self.assertEqual(hit, {"key": "P0-KEV-RANSOM", "priority": "P0", "priorityRule": "R-KEV-RANSOM"})

    def test_no_catch_all_raises(self):
        with self.assertRaises(LookupError):
            rt.evaluate_priority({"tags": []}, table=rt.PRIORITY_RULES[:2])

    def test_condition_receives_params(self):
        seen = {}
        table = [{"order": 1, "key": "A", "id": "R-A", "priority": "P3"}]
        rt.evaluate_priority({}, table=table, conditions={"A": lambda i, p: seen.setdefault("p", p) is not None},
                             params={"x": 1})
        self.assertEqual(seen["p"], {"x": 1})


class Inv01PropertyTest(unittest.TestCase):
    """INV-01:每個項目恆有且僅有一個 `priority` 與一個屬於規則表的 `priorityRule`。"""

    def test_every_item_gets_one_priority_rule_from_table(self):  # AC-R26
        ids = {r["id"] for r in rt.PRIORITY_RULES}
        rng = random.Random(11)
        tag_pool = ["kev", "vuln", "ransom", "ot", "darkweb", "x", ""]
        for _ in range(500):
            item = {"id": str(rng.random())}
            if rng.random() < 0.8:
                item["tags"] = rng.sample(tag_pool, rng.randint(0, 4))
            if rng.random() < 0.6:
                item["kevRansom"] = rng.choice([True, False, None, "yes", 1, 0])
            before = json.dumps(item, sort_keys=True)
            out = rt.apply_priority(item)
            self.assertEqual(json.dumps(item, sort_keys=True), before)               # 不改動輸入
            self.assertIn(out["priorityRule"], ids)
            self.assertIn(out["priority"], ("P0", "P1", "P2", "P3"))
            expected = ("R-KEV-RANSOM" if "kev" in item.get("tags", []) and item.get("kevRansom") is True
                        else "R-KEV" if "kev" in item.get("tags", []) else "R-RESEARCH")
            self.assertEqual(out["priorityRule"], expected)
            self.assertEqual(rt.apply_priority(item), out)                            # 決定性

    def test_odd_inputs_still_get_a_rule(self):  # AC-R26
        for item in ({}, {"tags": None}, {"tags": "kev"}, {"tags": 5}, {"tags": ["kev"], "kevRansom": "true"}):
            with self.subTest(item=item):
                self.assertIn(rt.apply_priority(item)["priorityRule"], {"R-KEV", "R-RESEARCH"})
        self.assertEqual(rt.apply_priority({"tags": "kev"})["priorityRule"], "R-RESEARCH")

    def test_apply_priority_forwards_table_arguments(self):
        table = [{"order": 1, "key": "Z", "id": "R-Z", "priority": "P2"}]
        out = rt.apply_priority({"a": 1}, table=table, conditions={"Z": lambda i, p: True})
        self.assertEqual((out["priority"], out["priorityRule"], out["a"]), ("P2", "R-Z", 1))


class TableValidationTest(unittest.TestCase):
    def test_detects_inconsistencies(self):
        rows = copy.deepcopy(rt.PRIORITY_RULES)
        self.assertEqual(rt.validate_table({"priorityRules": rows}), [])
        dup_key = rows + [dict(rows[0], order=9)]
        self.assertIn("priorityRules 的 key 重複", rt.validate_table({"priorityRules": dup_key}))
        dup_order = rows + [dict(rows[0], key="N", order=1)]
        self.assertIn("priorityRules 的 order 重複", rt.validate_table({"priorityRules": dup_order}))
        self.assertIn("N 沒有條件函式", rt.validate_table({"priorityRules": dup_order}))
        self.assertIn("條件函式 P3-RESEARCH 沒有對應的規則列", rt.validate_table({"priorityRules": rows[:2]}))


class LatestJsonVersionTest(unittest.TestCase):
    """AC-C04:`latest.json` 頂層帶 `rulesVersion`,且等於程式內常數。"""

    def test_with_rules_version(self):
        base = {"schemaVersion": 1, "items": []}
        out = rt.with_rules_version(base)
        self.assertEqual(out["rulesVersion"], rt.RULES_VERSION)
        self.assertEqual(out["items"], [])
        self.assertNotIn("rulesVersion", base)

    def test_version_format_rules(self):
        for ok in ("2026-11-02", "2026-11-02a", "2024-02-29"):
            self.assertTrue(rt.valid_version(ok), ok)
        for bad in ("2026-02-30", "2026-11-2", "2026-11-02aa", "2026-11-02 ", "20261102"):
            self.assertFalse(rt.valid_version(bad), bad)


class SpecAppendixETest(unittest.TestCase):
    """SPEC 附錄 E 內嵌的黃金檔內容必須與 `tests/golden/rules-table.json` 相同(M2 第 18 張)。
    內嵌版曾停在 2026-11-01、實際黃金檔已是 2026-11-20a 而沒人發現;黃金檔改動時,把檔案內容整份貼回附錄 E 的 json 區塊。"""

    def setUp(self):
        spec = (ROOT / "SPEC.md").read_text(encoding="utf-8")
        start = spec.index("## 附錄 E")
        self.appendix = spec[start:spec.index("## 附錄 F", start)]

    def test_the_embedded_json_is_the_golden_file(self):
        blocks = re.findall(r"```json\n(.*?)\n```", self.appendix, re.S)
        self.assertEqual(len(blocks), 1, "前提:附錄 E 恰有一個 json 區塊")
        self.assertEqual(blocks[0] + "\n", GOLDEN_PATH.read_text(encoding="utf-8"),
                         "SPEC 附錄 E 與 tests/golden/rules-table.json 不同:把黃金檔內容整份貼回附錄 E 的 json 區塊")

    def test_the_version_the_appendix_names_is_the_golden_version(self):
        named = re.findall(r'`rulesVersion = "([^"]+)"`', self.appendix)
        self.assertEqual(named, [load_golden()["rulesVersion"]])


if __name__ == "__main__":
    unittest.main()
