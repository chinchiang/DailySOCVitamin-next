"""歷史檔 `docs/data/history.json`(SPEC §5.1、§5.7、S-10、INV-22、INV-29;只用標準函式庫)。

本模組只做讀回與不碰檔案的計算;寫出在主流程,一律經 `write_gate`。
頂層:`{schemaVersion, runs, events, sourceLastKept, sourceFirstSeen}`(決議 H5),可選 `idAliases`(M2 第 13 張);`events` 由 `collector/events.py` 更新(M2 第 07 張)。
"""
import json
from datetime import date

from collector import pii

SCHEMA_VERSION = 1
RUNS_KEEP = 180      # §5.1、附錄 B:輪次摘要保留筆數(筆數不是門檻或天數,不進 PARAMS)
RUNS_SUMMARY = 12    # 附錄 B:`latest.json` 的 `runsSummary` 筆數
FRESHNESS_KEYS = ("sourceLastKept", "sourceFirstSeen")   # S-10 的計算依據(M1 暫存於 state/source-freshness.json)
ID_ALIASES = "idAliases"     # §5.7 可選:確認/撤回列引用的舊 id → 現行 id(M2 第 13 張)


class HistoryCorrupt(Exception):
    """歷史檔損毀:整輪中止、不寫任何檔案(INV-29;決議 H1),由人工自 git 歷史還原。
    照寫下去會以空白覆寫 180 輪紀錄與 120 天事件。"""


def _empty():
    return {"schemaVersion": SCHEMA_VERSION, "runs": [], "events": {}, "sourceLastKept": {}, "sourceFirstSeen": {}}


def read_history(path):
    """讀歷史檔;回傳 `(歷史, 警示清單)`。缺檔視為第一輪(空歷史);舊系統格式沒有 `schemaVersion`,讀回時補上。

    不是 JSON、頂層不是字典、`runs` 不是清單或 `events` 不是字典時拋 `HistoryCorrupt`(決議 H6)。
    更細的型別錯誤不中止(INV-29):不是物件、或 `ts` 不是字串的 `runs` 項目捨棄,記一條警示;`sourceLastKept`、`sourceFirstSeen`
    缺少時當成空物件(舊檔可能沒有),不是物件時也當成空物件並警示;其中的值不是字串時捨棄該鍵,每個物件一條警示。
    KPI 計數讀不了的事件(見 `_countable`)整筆捨棄,一條警示記筆數(M2 第 07 張)。"""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return _empty(), []
    except (OSError, UnicodeDecodeError) as exc:          # 讀不到內容也是損毀:不得當成第一輪而以空白覆寫(M3 第 05 張)
        raise HistoryCorrupt(f"history.json 無法讀取({type(exc).__name__})") from None
    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise HistoryCorrupt(f"history.json 無法解析({type(exc).__name__})") from None
    if not isinstance(data, dict) or not isinstance(data.get("runs"), list) or not isinstance(data.get("events"), dict):
        raise HistoryCorrupt("history.json 缺少 runs 清單或 events 物件")
    warnings = []
    runs = [r for r in data["runs"] if isinstance(r, dict) and isinstance(r.get("ts"), str)]
    if len(runs) < len(data["runs"]):
        warnings.append(f"history.json 有 {len(data['runs']) - len(runs)} 筆輪次摘要格式錯誤(不是物件或 ts 不是字串),已略過")
    events = {k: e for k, e in data["events"].items() if _countable(e)}
    if len(events) < len(data["events"]):
        warnings.append(f"history.json 有 {len(data['events']) - len(events)} 筆事件格式錯誤"
                        "(日期不是 YYYY-MM-DD,或 kinds、companies 不是字串清單),已略過")
    out = {**data, "runs": runs, "events": events, "schemaVersion": SCHEMA_VERSION}
    for key in FRESHNESS_KEYS:
        raw = data.get(key, {})
        if not isinstance(raw, dict):
            warnings.append(f"history.json 的 {key} 不是物件,本輪當成空的")
            raw = {}
        out[key] = _times(raw)
        if len(out[key]) < len(raw):
            warnings.append(f"history.json 的 {key} 有 {len(raw) - len(out[key])} 筆不是時間字串,已略過")
    if ID_ALIASES in data:                          # 可選(§5.7;M2 第 13 張):沒有就不加這個鍵
        raw = data[ID_ALIASES]
        if not isinstance(raw, dict):
            warnings.append(f"history.json 的 {ID_ALIASES} 不是物件,本輪當成沒有別名")
            out.pop(ID_ALIASES)
        else:
            out[ID_ALIASES] = {k: v for k, v in raw.items() if isinstance(v, str)}
            if len(out[ID_ALIASES]) < len(raw):
                warnings.append(f"history.json 的 {ID_ALIASES} 有 {len(raw) - len(out[ID_ALIASES])} 筆不是「舊 id → 新 id」字串,已略過")
    return out, warnings


def scrub_events(events):
    """讀回的事件標題以寫檔出口對標題用的同一套樣式規則重新清理(§10.3、AC-P02;M2 第 15 張);回傳新字典。

    事件紀錄沒有 `tags`、`sourceKey` 與原始受害者名稱,寫檔出口認不出暗網事件,所以在讀回時清。
    已知限制:只清得掉樣式(email、內部主機名、私有 IP);標題裡未遮蔽的受害者原名沒有名稱可對照,清不掉。
    本系統的事件在建立時已遮過名稱(`events.record`,決議 K1);舊系統的歷史檔不匯入。"""
    return {key: {**ev, "title": pii.mask_title(ev["title"])} if "title" in ev else ev for key, ev in events.items()}


def _strings(value):
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _countable(event):
    """KPI 計數讀得了的事件(§5.7):日期是 `YYYY-MM-DD`,`kinds`、`companies` 是字串清單。"""
    if not isinstance(event, dict) or not isinstance(event.get("date"), str):
        return False
    try:
        if date.fromisoformat(event["date"]).isoformat() != event["date"]:
            return False
    except ValueError:
        return False
    return _strings(event.get("kinds")) and _strings(event.get("companies"))


def record_run(hist, entry):
    """追加一筆輪次摘要,只留最新的 `RUNS_KEEP` 筆;回傳新的歷史,不改動傳入的物件。"""
    return {**hist, "runs": [*hist["runs"], entry][-RUNS_KEEP:]}


def runs_summary(hist):
    """`latest.json` 的 `runsSummary`:最近 `RUNS_SUMMARY` 輪,由舊到新。"""
    return hist["runs"][-RUNS_SUMMARY:]


def migrate_freshness(hist, legacy):
    """把 M1 暫存在 `state/source-freshness.json` 的新鮮度(`{lastKept, firstSeen}`)遷入歷史檔(決議 H2);
    回傳新的歷史,不改動傳入的物件。

    歷史的 `sourceLastKept` 或 `sourceFirstSeen` 任一不空就算已有新鮮度,以歷史為準、舊檔忽略:
    舊檔在提交 job 刪不掉時,不得每輪用舊值蓋掉新值。舊檔壞掉的部分(缺欄位、不是物件、值不是字串)直接捨棄,
    不發警示:讀檔時損毀的舊檔本來就靜默當成 `{}`,遷移後舊檔即刪。"""
    if any(hist[key] for key in FRESHNESS_KEYS):
        return hist
    return {**hist, "sourceLastKept": _times(legacy.get("lastKept")), "sourceFirstSeen": _times(legacy.get("firstSeen"))}


def _times(raw):
    """`{來源: 時間字串}`;不是物件時為空,值不是字串的鍵捨棄。"""
    return {k: v for k, v in raw.items() if isinstance(v, str)} if isinstance(raw, dict) else {}
