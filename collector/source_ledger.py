"""來源帳讀取與人工覆蓋(SPEC §5.9、§6.4.1、INV-50、INV-61、INV-29;只用標準函式庫)。

來源帳拆成兩個檔案,由不同角色寫入,避免人工編輯與機器提交互相覆蓋:

| 檔案 | 寫入者 | 本模組只讀取的欄位 |
|---|---|---|
| `state/source-ledger-manual.json` | 分析師(經拉取請求) | `manual_reliability`(A–F)、`manual_basis`、`contradicted_claims`、`confirmed_claims_adjustment` |
| `state/source-ledger-auto.json` | 收集器 | `runs_observed`、`confirmed_claims`(由 `next_auto` 每輪算出;另有只供去重的 `confirmed_claim_ids`,讀取端不讀) |

**欄位歸屬嚴格**:手動檔裡的自動欄位、自動檔裡的人工欄位一律忽略。收集器寫自動檔不可能覆蓋分析師的判斷,
分析師誤編輯自動檔也不會改變判定。

檔案格式:`{"schemaVersion": 1, "sources": {"<來源 key>": {...}}}`。

**fail closed(INV-50)**:檔案缺失、讀不到、不是合法 JSON、頂層不是物件、`sources` 不是物件、
`schemaVersion` 不是 1(有寫的話),一律拋 `LedgerError`,呼叫端必須中止整輪,**不得以空帳發布**。

**型別容錯(INV-29)**:單一來源的值不是物件 → 視為無帳;計數欄位不是數字(含布林、字串、`Infinity`、`NaN`)→ 0;
`manual_reliability` 不是 A–F、`manual_basis` 不是字串 → 視為沒填。這些都**不得**使整輪中止。

**判定用「上一輪結束時」的帳**:`load_ledger()` 在一輪開始時讀成不可變的 `Ledger` 快照,之後檔案怎麼變動,
本輪判定都不受影響;本輪的累計在本輪判定之後才由 `next_auto` 算出、寫檔(M3 第 10 張)。

**營運可用率 ≠ 內容正確率(INV-61)**:`runs_observed` 只會附註在理由後面,**永遠不會**單獨改變可靠度等級。
等級只在「來源可靠度不是 A,且分析師同時填了 `manual_reliability`(A–F)與非空 `manual_basis`」時才被人工值取代。

來源帳不得出現在任何公開輸出(INV-43 的精神:它只存在於私有庫),本模組沒有任何輸出到公開檔的函式。
"""
import json
from dataclasses import dataclass
from pathlib import Path

STATE_DIR = Path(__file__).resolve().parents[1] / "state"
MANUAL_PATH = STATE_DIR / "source-ledger-manual.json"
AUTO_PATH = STATE_DIR / "source-ledger-auto.json"
GRADES = frozenset("ABCDEF")
SCHEMA_VERSION = 1


class LedgerError(Exception):
    """來源帳缺失或損毀。呼叫端必須中止整輪(INV-50)。"""


def count(value, *, signed=False):
    """計數欄位:非數字(布林、字串、Infinity、NaN、None…)當 0;小數無條件捨去;負數預設當 0。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    try:
        n = int(value)
    except (OverflowError, ValueError):
        return 0
    return n if signed else max(n, 0)


@dataclass(frozen=True)
class SourceRecord:
    """單一來源在兩個檔案中的值(已正規化、不可變)。"""
    present: bool = False                 # 兩個檔案中至少有一個有這個來源的物件
    manual_reliability: str = None        # 'A'–'F' 或 None
    manual_basis: str = ""
    contradicted_claims: int = 0
    confirmed_claims_adjustment: int = 0
    runs_observed: int = 0
    confirmed_claims: int = 0

    @property
    def effective_confirmed(self):
        """有效的人工確認數 ＝ 自動累計值 ＋ 調整差額(不低於 0)。"""
        return max(self.confirmed_claims + self.confirmed_claims_adjustment, 0)

    @property
    def has_manual_override(self):
        return self.manual_reliability in GRADES and bool(self.manual_basis)


def _read_json(path):
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
        return json.loads(text)
    except FileNotFoundError:
        raise LedgerError(f"來源帳不存在:{Path(path).name}") from None
    except (OSError, UnicodeDecodeError) as exc:
        raise LedgerError(f"來源帳讀不到:{Path(path).name}({type(exc).__name__})") from None
    except (ValueError, RecursionError):
        raise LedgerError(f"來源帳不是合法 JSON:{Path(path).name}") from None


def _sources(data, name):
    if not isinstance(data, dict):
        raise LedgerError(f"來源帳頂層必須是物件:{name}")
    if "schemaVersion" in data and (data["schemaVersion"] != SCHEMA_VERSION or isinstance(data["schemaVersion"], bool)):
        raise LedgerError(f"來源帳 schemaVersion 不支援:{name}")
    sources = data.get("sources")
    if not isinstance(sources, dict):
        raise LedgerError(f"來源帳缺少 sources 物件:{name}")
    return sources


def _grade(value):
    if not isinstance(value, str):
        return None
    g = value.strip().upper()
    return g if g in GRADES else None


class Ledger:
    """一輪開始時讀成的來源帳快照(不可變)。"""

    def __init__(self, records):
        self._records = dict(records)

    @classmethod
    def from_data(cls, manual, auto, names=("manual", "auto")):
        """由已解析的兩份資料建立。頂層結構不合格拋 `LedgerError`。"""
        manual_sources = _sources(manual, names[0])
        auto_sources = _sources(auto, names[1])
        records = {}
        for key in set(manual_sources) | set(auto_sources):
            m = manual_sources.get(key)
            a = auto_sources.get(key)
            m = m if isinstance(m, dict) else {}
            a = a if isinstance(a, dict) else {}
            basis = m.get("manual_basis")
            records[key] = SourceRecord(
                present=isinstance(manual_sources.get(key), dict) or isinstance(auto_sources.get(key), dict),
                manual_reliability=_grade(m.get("manual_reliability")),
                manual_basis=basis.strip() if isinstance(basis, str) else "",
                contradicted_claims=count(m.get("contradicted_claims")),
                confirmed_claims_adjustment=count(m.get("confirmed_claims_adjustment"), signed=True),
                runs_observed=count(a.get("runs_observed")),
                confirmed_claims=count(a.get("confirmed_claims")),
            )
        return cls(records)

    def get(self, key):
        return self._records.get(key, SourceRecord())

    def keys(self):
        return sorted(self._records)

    def __len__(self):
        return len(self._records)


def load_ledger(manual_path=MANUAL_PATH, auto_path=AUTO_PATH):
    """讀兩個檔案成快照。任何一個缺失或損毀都拋 `LedgerError`(fail closed,INV-50)。"""
    manual = _read_json(manual_path)
    auto = _read_json(auto_path)
    return Ledger.from_data(manual, auto, names=(Path(manual_path).name, Path(auto_path).name))


# ── 自動檔的下一版(M3 第 10 張;§5.9)────────────────────────────────────────────
# 每輪判定**之後**算、與當輪資料同一次提交;本輪判定用的仍是一輪開始時讀的快照(上一輪結束時的帳)。
# 擁有者 2026-11-26 裁示:觀測輪數只算正常回應的輪次;確認記給項目的主要來源(`sourceKey`);
# 去重清單存項目 id、不存名稱(宣稱的 id 本身就是正規化「集團｜受害者」的雜湊);不帶舊庫的其他統計。
OBSERVED_STATUSES = ("ok", "derived")
CLAIM_IDS = "confirmed_claim_ids"      # 已計入的項目 id:只用來跨輪去重,讀取端不讀它
MAX_ALIAS_HOPS = 8


def _current_id(item_id, id_aliases):
    """存的 id 沿別名表(舊 id → 新 id,§5.7)追到現行 id;循環或過長的鏈停在上限。"""
    hops = 0
    while item_id in id_aliases and hops < MAX_ALIAS_HOPS:
        item_id, hops = id_aliases[item_id], hops + 1
    return item_id


def next_auto(previous, items, healths, id_aliases=None):
    """回傳要寫進 `source-ledger-auto.json` 的內容。

    `previous`:上一輪的自動檔(已解析);頂層結構不合格拋 `LedgerError`,個別來源的值壞掉則當成沒有(INV-29)。
    `items`:本輪判定後的**完整清單**(不是顯示清單,INV-24);`healths`:本輪各來源的健康紀錄(只讀 `key`、`status`)。
    每個來源只寫三個鍵:`runs_observed`、`confirmed_claims`(恆等於清單的大小)、`confirmed_claim_ids`。
    人工欄位就算出現在上一輪的自動檔裡也不帶過來(欄位歸屬嚴格)。
    """
    aliases = id_aliases if isinstance(id_aliases, dict) else {}
    runs, ids = {}, {}
    for key, value in _sources(previous, "auto").items():
        if not isinstance(key, str) or not key or not isinstance(value, dict):
            continue
        stored = value.get(CLAIM_IDS)
        runs[key] = count(value.get("runs_observed"))
        ids[key] = {_current_id(x, aliases) for x in (stored if isinstance(stored, list) else []) if isinstance(x, str) and x}
    for h in healths:
        key = getattr(h, "key", None)
        if isinstance(key, str) and key and getattr(h, "status", None) in OBSERVED_STATUSES:
            runs[key] = runs.get(key, 0) + 1
    for item in items:
        if not isinstance(item, dict):
            continue
        key, item_id = item.get("sourceKey"), item.get("id")
        if not (isinstance(key, str) and key and isinstance(item_id, str) and item_id):
            continue
        if item.get("independentConfirmation") is True:
            ids.setdefault(key, set()).add(item_id)
        elif item.get("confirmationRetractions"):
            ids.get(key, set()).discard(item_id)          # 有效確認已不成立、只剩撤回紀錄:扣除
    return {"schemaVersion": SCHEMA_VERSION, "sources": {
        key: {"runs_observed": runs.get(key, 0), "confirmed_claims": len(ids.get(key, ())), CLAIM_IDS: sorted(ids.get(key, ()))}
        for key in sorted(set(runs) | set(ids))}}


def read_auto(auto_path=AUTO_PATH):
    """讀自動檔的原始內容(給 `next_auto` 當上一輪的帳)。缺失或損毀拋 `LedgerError`(INV-50)。"""
    data = _read_json(auto_path)
    _sources(data, Path(auto_path).name)
    return data


def apply_track_record(key, rel, rel_zh, rel_en, ledger):
    """依來源帳調整來源可靠度及其書面理由(§6.4.1)。回傳 `(等級, 中文理由, 英文理由)`。

    - 可靠度為 A:不動(官方權威來源不被人工覆蓋)。
    - 否則若分析師同時填了 `manual_reliability`(A–F)與非空 `manual_basis`:採人工值,理由改為人工基準。
    - 否則若來源在帳上有紀錄:只在理由後附註歷史(觀測輪數、人工確認數、反駁數),**不調整等級**(INV-61)。
    """
    if rel == "A":
        return rel, rel_zh, rel_en
    record = ledger.get(key)
    if record.has_manual_override:
        return (record.manual_reliability, f"人工覆核之歷史基準:{record.manual_basis}",
                f"Analyst-reviewed historical baseline: {record.manual_basis}")
    if record.present:
        return (rel,
                rel_zh + f";歷史帳:觀測 {record.runs_observed} 輪、人工確認 {record.effective_confirmed}、反駁 {record.contradicted_claims}",
                rel_en + f"; ledger: {record.runs_observed} runs, {record.effective_confirmed} analyst-confirmed, "
                         f"{record.contradicted_claims} contradicted")
    return rel, rel_zh, rel_en
