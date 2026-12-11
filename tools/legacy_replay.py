"""舊封存回放(M2 第 17 張;SPEC §13.11 第 1 點、AC-W02;M1 遺留 L1-01;只用標準函式庫)。

「之前」是舊系統寫在月封存裡的判定,「之後」是新系統以 `rejudge.record` 重判同一批紀錄;KPI「之前」取舊系統同一輪的
`latest.json` 的 `kpis`。每筆差異歸成一類(先比對先贏):
- §13.11 預期差異 (a):ThreatFox/OTX 彙總卡,變動欄位與值**正好**是 (a) 列的那幾欄(留待 M4);不符的歸「需說明」。
- §13.11 預期差異 (b):`5787050de02e8b8b`,變動欄位與值正好是 (b) 列的那幾欄(`twNote*` 清空);不符的歸「需說明」。
- 屬 M3/M4 來源:`sourceKey` 不是新系統目前收集的來源。
- 需說明:其餘(核心來源),原因寫在回放報告。

用法(在新庫根目錄執行;輸入取自舊庫,例如 `git -C 舊庫 show <提交>:docs/data/archive/2026-10.json`):
    python3 -B tools/legacy_replay.py --archive 月封存目錄 --legacy-latest 舊系統的latest.json [--watchlist 名單.json] [--now ISO 8601] [--head-root 程式碼樹]

`--now` 是 KPI 窗口的「今天」,預設是舊 `latest.json` 的 `generatedAt`(與舊 KPI 同一輪)。名單預設用新版自己的。
`--head-root` 是拿來重判的新版程式碼樹,預設是本工具所在的這個庫(要重判別的版本時,給該版本的 worktree)。
輸出第一行是 `回放差異筆數:N`,接著是歸類統計、依類別逐筆列出的差異、KPI 差異。同一組輸入跑兩次,輸出位元組相同。
結束碼: 0 完成; 2 輸入讀不了; 3 新版無法重判。

個資(§10.3、AC-P02;M2 第 24 張):舊封存的暗網紀錄帶著受害者原名與 leak site 的原文簡介。**重判用原文**——遮蔽會清空
簡介、改寫標題,而判定會讀這些文字,先遮蔽再重判會多出與規則無關的差異(實測 264 → 267 筆,§13.11 的預期差異 (b) 不再重現)。
**產生報告的 `format_report` 只拿得到 `for_report` 遮蔽過的紀錄**:日後報告多印標題、名稱或簡介,印出來的也是遮蔽後的。
要在報告裡用到紀錄的內容,一律取自 `for_report` 的結果,不要把原始紀錄傳進 `format_report`。本工具不寫任何檔。
**沒有遮蔽的兩處,各有前提**:(1) 差異的新舊值(`diffs`)取自原始紀錄與重判結果——比對的只有判定欄位與 `assessment.*`,
它們都是固定文字或代號,不內嵌名稱;日後若有判定欄位開始帶原文,要在這裡補遮蔽(`tests/test_legacy_replay.py` 以帶原名的
紀錄走真實重判來鎖住)。(2) 結束碼 3 的訊息是重判子程序的最後一行錯誤,目前只有型別描述。
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from collector import cisa_ics, cisa_kev, euvd, news_rss, nvd, pii, psirt, ransomlook, ransomware_live, replay, twcert  # noqa: E402

EXPECTED_A = "§13.11 預期差異 (a)(留待 M4)"
EXPECTED_B = "§13.11 預期差異 (b)"
M4_SOURCE = "屬 M3/M4 來源"
EXPLAIN = "需說明"

# 會產生獨立項目卡的來源；純富化與未介接來源不在此列。
CORE_SOURCES = frozenset(
    [module.SPEC.key for module in (cisa_kev, cisa_ics, nvd, euvd, ransomware_live, ransomlook)]
    + [source.spec.key for source in (*twcert.SOURCES, *psirt.SOURCES, *news_rss.SOURCES)]
)

# §13.11 第 1 點 (a)、(b) 的變動欄位與新舊值;值為 None 表示舊值不限(只核對新值)
_A_SOURCES = frozenset({"threatfox", "otx"})
_A_CHANGES = {"action": ("HUNT", "T-04"), "owner": ("SOC L2(Detection Queue)", "SOC → IT 基礎架構"),
              "sla": ("本週", "24h"), "assessment.action": ("僅記錄", "建議納入日報")}
_B_ID = "5787050de02e8b8b"
_B_CHANGES = {"admiralty": ("D3", "D5"), "confidence": ("credible", "unverified"),
              "priorityRule": ("R-RESEARCH", "R-UNVERIFIED"), "assessment.verify": ("需人工覆核", "未核實"),
              "assessment.twLevel": ("高", "無"), "assessment.twNoteZh": (None, ""), "assessment.twNoteEn": (None, ""),
              "assessment.action": ("僅記錄", "需交叉驗證")}


def _matches(changes, expected):
    if set(changes) != set(expected):
        return False
    return all((old is None or changes[k][0] == old) and changes[k][1] == new for k, (old, new) in expected.items())


def classify(entry, record):
    """一筆差異 `{"id", "changes": {欄位: [舊, 新]}}` 與其封存紀錄 → 類別(本模組的四個常數之一)。"""
    source = record.get("sourceKey")
    # (a)/(b) 的來源或 id 對上、但欄位或值不符:違反 §13.11「其餘欄位不變」,要說明(決議 Q4)
    if source in _A_SOURCES:
        return EXPECTED_A if _matches(entry["changes"], _A_CHANGES) else EXPLAIN
    if entry["id"] == _B_ID:
        return EXPECTED_B if _matches(entry["changes"], _B_CHANGES) else EXPLAIN
    if source not in CORE_SOURCES:
        return M4_SOURCE
    return EXPLAIN


# `transitionStatus` 不比(第 17 張決議 Q2):舊值是「對上一輪收集」,新版重判的值是「封存原判定 → 重判」,意義不同
NOT_COMPARED = ("transitionStatus",)


def compared_fields(item):
    """紀錄或重判結果 → 要比對的欄位 `{欄位: 值}`(同 `replay.replay_fields`,去掉 `NOT_COMPARED`)。"""
    return {k: v for k, v in replay.replay_fields(item).items() if k not in NOT_COMPARED}


CLASSES = (EXPECTED_A, EXPECTED_B, M4_SOURCE, EXPLAIN)

# 舊封存有些紀錄寫入時還沒有 `sourceTags` 欄位(2026-10-19 的封存 5694 筆中 4386 筆;另有 137 筆是空串列)。新版重判會剝掉衍生標籤,
# 來源預設的 ot/taiwan 也跟著不見;舊系統這時以 `_source_default_tags` 推回來源預設(第 17 張決議 Q5)。
# 照抄舊庫 30874a0 的 `collector/collect.py::_source_default_tags`(含 `RSS_SOURCES` 的預設標籤);沒列到的來源是空集合。
_LEGACY_DEFAULT_TAGS = {
    "cisa_kev": ("kev", "vuln"), "twcert": ("taiwan", "vuln"), "twcert_news": ("taiwan",), "cisa_ics": ("ot",),
    "nvd": ("vuln",), "euvd": ("vuln",), "osv": ("vuln",),
    "ransomware_live": ("darkweb", "ransom", "leak"), "ransomlook": ("darkweb", "ransom", "leak"),
    "news_databreaches": ("leak",), "research_dragos": ("ot",), "ot_securityweek": ("ot",), "ot_industrialcyber": ("ot",),
    "ot_darkreading": ("ot",), "research_nozomi": ("ot",), "research_sansics": ("ot",), "research_team82": ("ot",),
}


def legacy_source_tags(record):
    """舊系統對沒有(或空的)`sourceTags` 的紀錄推回的來源預設標籤(排序後的串列)。"""
    key = str(record.get("sourceKey") or "")
    tags = ("vuln",) if key.startswith("psirt_") else _LEGACY_DEFAULT_TAGS.get(key, ())
    return sorted(tags)


def backfill_source_tags(records):
    """`sourceTags` 沒有或是空的紀錄補上舊系統的來源預設 → `(紀錄串列, 補了幾筆)`;原物件不改。
    照抄舊系統 `set(sourceTags or []) or _source_default_tags(rec)` 的語意:空串列也退回預設(決議 Q5、審查 Spec 2)。"""
    out, filled = [], 0
    for rec in records:
        if not rec.get("sourceTags"):
            rec, filled = {**rec, "sourceTags": legacy_source_tags(rec)}, filled + 1
        out.append(rec)
    return out, filled


def diff_legacy(records, rejudged):
    """封存紀錄(舊系統的判定)對新版重判結果(`{id: 紀錄}`,每個 id 都有)→ `[{"id", "changes"}]`,依 id 排序;
    只比 `compared_fields` 的欄位。"""
    out = []
    for rec in sorted(records, key=lambda r: r["id"]):
        changes = replay.field_changes(compared_fields(rec), compared_fields(rejudged[rec["id"]]))   # 重判逐筆回傳,每個 id 都在
        if changes:
            out.append({"id": rec["id"], "changes": changes})
    return out


def for_report(records):
    """報告用的紀錄:每筆經寫檔出口的同一套遮蔽(`pii.mask_item`;非暗網項目原樣回傳),原物件不改。
    遮不了的只留 `id` 與 `sourceKey`(報告分類與列出差異只需要這兩欄),不退回未遮蔽的版本(同 AC-G09:丟棄並計數)。
    回傳 `(紀錄串列, 遮不了的筆數)`。"""
    out, failed = [], 0
    for rec in records:
        try:
            out.append(pii.mask_item(rec))
        except Exception:                                       # noqa: BLE001 遮蔽函式的任何例外都不得讓原文流進報告
            out.append({"id": rec.get("id"), "sourceKey": rec.get("sourceKey")})
            failed += 1
    return out, failed


def _show(value):
    return "(無)" if value is None else str(value)


def format_report(records, diffs, kpis, filled):
    """差異與 KPI 差異 → 報告文字(第一行 `回放差異筆數:N`);`filled` 是補上 sourceTags 的筆數。
    `records` 必須是 `for_report` 的結果(遮蔽過的),不是原始紀錄。"""
    by_id = {r["id"]: r for r in records}
    grouped = {c: [] for c in CLASSES}
    for entry in diffs:
        grouped[classify(entry, by_id[entry["id"]])].append(entry)
    lines = [f"回放差異筆數:{len(diffs)}", f"封存紀錄:{len(records)} 筆", f"補上 sourceTags:{filled} 筆",
             "不比的欄位:" + "、".join(NOT_COMPARED) + "(舊值對上一輪收集,新版重判的值對封存原判定,意義不同)", "歸類:"]
    lines += [f"- {c}:{len(grouped[c])}" for c in CLASSES]
    for c in CLASSES:
        if not grouped[c]:
            continue
        lines.append(f"## {c}")
        for entry in grouped[c]:
            parts = [f"{k} {_show(a)} → {_show(b)}" for k, (a, b) in sorted(entry["changes"].items())]
            lines.append(f"- {entry['id']} [{_show(by_id[entry['id']].get('sourceKey'))}]: " + "; ".join(parts))
    lines.append(f"KPI 差異:{len(kpis)}")
    lines += [f"- {k['key']}: {_show(k['before'])} → {_show(k['after'])}" for k in kpis]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tools/legacy_replay.py", description="舊封存回放(舊系統判定 → 新系統重判)")
    parser.add_argument("--archive", required=True, help="月封存目錄(YYYY-MM.json)")
    parser.add_argument("--legacy-latest", required=True, help="舊系統同一輪的 latest.json(取 kpis、generatedAt)")
    parser.add_argument("--watchlist", help="名單 JSON;沒給時用新版自己的")
    parser.add_argument("--now", help="KPI 窗口的「今天」(ISO 8601);預設是舊 latest.json 的 generatedAt")
    parser.add_argument("--head-root", default=str(Path(__file__).resolve().parents[1]), help="新版程式碼樹")
    args = parser.parse_args(argv)
    try:
        records = replay.read_archive(args.archive)
        latest = json.loads(Path(args.legacy_latest).read_text(encoding="utf-8"))
        old_kpis = latest["kpis"]
        if not isinstance(old_kpis, dict):
            raise TypeError("kpis 不是 {鍵: 件數} 字典")
        now = datetime.fromisoformat(args.now or latest["generatedAt"])
        watchlist = json.loads(Path(args.watchlist).read_text(encoding="utf-8")) if args.watchlist else None
    except (replay.ArchiveError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"輸入讀不了:{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    records, filled = backfill_source_tags(records)
    head = replay.rejudge_tree(records, args.head_root, watchlist=watchlist, now=now)
    if "unavailable" in head:
        print(f"新版無法重判:{head['unavailable']}", file=sys.stderr)
        return 3
    diffs = diff_legacy(records, head["items"])
    # 重判與比對用原文(上面);報告只拿遮蔽過的紀錄
    masked, unmaskable = for_report(records)
    if unmaskable:
        print(f"警示:{unmaskable} 筆紀錄遮蔽失敗,報告只保留它們的 id 與來源", file=sys.stderr)   # 只印筆數
    sys.stdout.write(format_report(masked, diffs, replay.diff_kpis(old_kpis, head["kpis"]), filled))
    return 0


if __name__ == "__main__":
    sys.exit(main())
