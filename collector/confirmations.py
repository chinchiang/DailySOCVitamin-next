"""確認清單(SPEC §5.6、§10.4、INV-03、INV-07、INV-08、INV-50、INV-52;只用標準函式庫)。

私有的人工確認清單 `confirmations/confirmed_incidents.json`:leak-site 與媒體轉述的宣稱預設是 P1 待驗證,
唯有分析師登錄「真正獨立」的證據,才會升為 P0。

**fail closed(INV-50)**:檔案缺失、讀不到、不是合法 JSON、頂層不是物件、`confirmations` 不是清單、
`schemaVersion` 不是 1(有寫的話),一律拋 `ConfirmationError`,呼叫端必須中止整輪,**不得以空清單發布**。
單一列的問題(不是物件、缺證據、status 不明…)則只拒絕套用該列並產生警示,不中止。

**每列的要求(INV-07)**:`evidence_type` 與 `evidence_urls`(至少一個 http/https 網址)缺一就拒絕;
`match` 必須能指認受害對象(`id`、`company` 或 `cve`;只有 `group` 不夠);以 `company` 指認(未指定 `id`)
必須有有效的 `confirmed_at`。撤回以 `status: "retracted"` 保留,不得刪列;撤回缺 `retracted_reason` 或
`retracted_at` 時標 `auditIncomplete`(仍不構成確認)。

**確認狀態每輪重新導出(INV-08)**:`ConfirmationBook.apply()` 先清空 `independentConfirmation`、
`confirmationSources`、`confirmationRetractions`、`claimStatus`,再依清單重新導出,撤回後不會殘留。

**`independentConfirmation` 只能由這裡設定(INV-03)**:項目、來源或其他模組都不得直接設定;
`tests/test_confirmations.py` 掃描 `collector/` 全部模組鎖住。

**公開輸出的欄位只限白名單(INV-52、§10.4、決議 N-3)**:導出到項目上的只有
`independentConfirmation`、`confirmationSources`(型別、網址、確認時間、單位代號、狀態)、
`confirmationRetractions`(僅狀態、`retractedAt`、`auditIncomplete`);`note`、`retracted_reason`、
`match` 的比對細節**絕不**進入項目。`confirmed_by` 若像電子郵件、電話或網址就丟棄並警示
(它會公開;無法偵測個人姓名,那要靠分析師遵守規則)。

本模組唯一的寫檔是診斷檔(經唯一寫檔出口 `write_gate`),而且拒絕寫進 `docs/`。
"""
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from collector import claims, dates, judgment, write_gate
from collector.rules_table import PARAMS

ROOT = Path(__file__).resolve().parents[1]
CONFIRMATIONS_PATH = ROOT / "confirmations" / "confirmed_incidents.json"
DIAGNOSTICS_PATH = ROOT / "state" / "confirmation-diagnostics.json"
SCHEMA_VERSION = 1

VALID_EVIDENCE_TYPES = frozenset({"VICTIM_STATEMENT", "REGULATOR", "LAW_ENFORCEMENT", "INDEPENDENT_REPORTING"})
# 三個天數的唯一來源是規則表的 `PARAMS`(黃金檔 `params` 會一併保護)
CONFIRMATION_LOOKBACK_DAYS = PARAMS["confirmationLookbackDays"]          # 確認時點之前:集團貼文常晚於入侵數週,再早者是另一起事件
CONFIRMATION_REACH_DAYS = PARAMS["confirmationReachDays"]                # 確認時點之後仍視為同一事件的天數
CONFIRMATION_GROUP_REACH_DAYS = PARAMS["confirmationGroupReachDays"]     # 同時指定 group 時的後窗:同一集團再次點名同一公司幾乎必為同一事件
MAX_ALIAS_HOPS = 8
_FAR_FUTURE = datetime(2100, 1, 1, tzinfo=dates.UTC)
_URL = re.compile(r"https?://\S+$")
_DIGIT_RUN = re.compile(r"\d[\d\s().+-]{5,}\d")


class ConfirmationError(Exception):
    """確認清單缺失或損毀。呼叫端必須中止整輪(INV-50)。"""


@dataclass(frozen=True)
class Confirmation:
    index: int
    status: str                      # confirmed | retracted
    match: tuple                     # (欄位, 值) 的排序元組,不可變
    evidence_type: str
    evidence_urls: tuple
    confirmed_at: str                # 原字串(輸出用)
    at: datetime                     # 解析後(比對窗用);None 表示無效
    confirmed_by: str
    retracted_at: str
    audit_incomplete: bool

    @property
    def match_dict(self):
        return dict(self.match)


@dataclass
class ConfirmationSet:
    confirmed: list = field(default_factory=list)
    retractions: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    # 撤回但稽核欄位不完整的列(含 match 指認不了對象、不會顯示在卡片上的):只供診斷檔用(§7.1 第 22 步),不參與判定
    audit_incomplete: list = field(default_factory=list)


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise ConfirmationError(f"確認清單不存在:{Path(path).name}") from None
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfirmationError(f"確認清單讀不到:{Path(path).name}({type(exc).__name__})") from None
    except (ValueError, RecursionError):
        raise ConfirmationError(f"確認清單不是合法 JSON:{Path(path).name}") from None


def _timestamp(value, now):
    """`confirmed_at`/`retracted_at`:ISO 8601 字串;無時區視為臺北時間;晚於現在的視為無效(多半是打錯年份)。"""
    if not isinstance(value, str) or not value.strip():
        return None
    return dates.parse_date(value.strip(), naive_tz=dates.TAIPEI, now=now)


def _safe_confirmed_by(value):
    """單位或代號;像電子郵件、電話、網址的丟棄(它會進入公開輸出)。回傳 (值或 None, 是否被丟棄)。"""
    if value is None or value == "":
        return None, False
    if not isinstance(value, str):
        return None, True
    text = value.strip()
    if not text or len(text) > 64 or "@" in text or "://" in text or _DIGIT_RUN.search(text):
        return None, True
    return text, False


MATCH_KEYS = frozenset({"id", "company", "group", "cve"})   # 只有這些參與比對(`ConfirmationBook._applies`)
_SHOWN_KEY_MAX = 32


def _unknown_match_keys_warning(i, raw):
    """`match` 有未知鍵時的警示:列出鍵名(分析師常打錯大小寫,如 `Company`),不列值(值可能是私密文字)。
    過長或含控制字元的鍵名只計數。沒有未知鍵回傳 None。"""
    if not isinstance(raw, dict):
        return None
    unknown = [k for k in raw if k not in MATCH_KEYS]
    if not unknown:
        return None
    shown = [k for k in unknown if isinstance(k, str) and len(k) <= _SHOWN_KEY_MAX and k.isprintable()]
    hidden = len(unknown) - len(shown)
    parts = ["、".join(shown)] if shown else []
    if hidden:
        parts.append(f"{hidden} 個過長或含控制字元的鍵")
    return (f"確認 #{i} 的 match 含無法辨識的鍵:{','.join(parts)}。只有 id / company / group / cve 參與比對,"
            f"這些條件不生效")


def _clean_match(raw):
    match = raw if isinstance(raw, dict) else {}
    return tuple(sorted((k, str(v).strip()) for k, v in match.items()
                        if isinstance(k, str) and isinstance(v, (str, int, float)) and not isinstance(v, bool)
                        and str(v).strip()))


def parse_confirmations(data, now):
    """已解析的 JSON → `ConfirmationSet`。頂層結構不合格拋 `ConfirmationError`。"""
    if not isinstance(data, dict):
        raise ConfirmationError("確認清單頂層必須是物件")
    if "schemaVersion" in data and (data["schemaVersion"] != SCHEMA_VERSION or isinstance(data["schemaVersion"], bool)):
        raise ConfirmationError("確認清單 schemaVersion 不支援")
    rows = data.get("confirmations")
    if not isinstance(rows, list):
        raise ConfirmationError("確認清單缺少 confirmations 清單")
    out = ConfirmationSet()
    warn = out.warnings.append
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            warn(f"確認 #{i} 不是物件,已略過")
            continue
        raw_status = row.get("status", "confirmed")
        status = raw_status.strip().lower() if isinstance(raw_status, str) else None
        if status == "pending":
            continue                                           # 待查證:不套用、不留卡片紀錄
        if status not in ("confirmed", "retracted"):
            warn(f"確認 #{i} 的 status 無法辨識(僅 confirmed / retracted / pending),不套用")
            continue
        etype = row.get("evidence_type")
        etype = etype.strip().upper() if isinstance(etype, str) else ""
        raw_urls = row.get("evidence_urls")
        # 須為網址清單:字串會被逐字元拆開誤判為多筆證據
        urls = tuple(str(u).strip() for u in raw_urls if _URL.match(str(u).strip())) \
            if isinstance(raw_urls, list) else ()
        unknown = _unknown_match_keys_warning(i, row.get("match"))
        if unknown:
            warn(unknown)
        match = _clean_match(row.get("match"))
        mdict = dict(match)
        # 須能指認受害對象:id、company 或 cve。只有 group 會讓該集團所有受害宣稱一併升為已確認,繞過上限
        identifies = any(mdict.get(k) for k in ("id", "company", "cve"))
        at = _timestamp(row.get("confirmed_at"), now)
        by, dropped = _safe_confirmed_by(row.get("confirmed_by"))
        if dropped:
            warn(f"確認 #{i} 的 confirmed_by 像個人聯絡方式或格式不合,已丟棄(請填單位或代號)")
        if status == "retracted":
            reason = row.get("retracted_reason")
            r_raw = row.get("retracted_at")
            r_at = _timestamp(r_raw, now)
            incomplete = not (isinstance(reason, str) and reason.strip() and r_at)
            if incomplete:
                warn(f"確認 #{i} 已撤回但缺 retracted_reason 或有效 retracted_at,稽核軌跡不完整(仍不套用確認)")
                out.audit_incomplete.append({"index": i, "match": mdict, "retractedAt": r_raw.strip() if r_at else None})
            if not identifies or (mdict.get("company") and not mdict.get("id") and not at):
                warn(f"確認 #{i} 撤回列的 match 無法指認對象或期間,卡片上不會顯示撤回紀錄")
                continue
            out.retractions.append(Confirmation(
                i, "retracted", match, etype, urls, row.get("confirmed_at") if at else None, at, by,
                r_raw.strip() if r_at else None, incomplete))
            continue
        if mdict.get("company") and not mdict.get("id") and not at:
            warn(f"確認 #{i} 以 company 指認(未指定 id)時必須填有效的 confirmed_at,依規則拒絕套用")
            continue
        if etype not in VALID_EVIDENCE_TYPES or not urls or not identifies:
            warn(f"確認 #{i} 缺 evidence_type、有效的 evidence_urls(http/https 網址清單),或 match 未指認受害對象"
                 f"(需 id / company / cve;只有 group 不足),依規則拒絕套用")
            continue
        confirmed_at = row["confirmed_at"].strip() if at is not None else None     # 以 id 指認時可以沒有有效的 confirmed_at
        out.confirmed.append(Confirmation(i, "confirmed", match, etype, urls, confirmed_at, at, by, None, False))
    return out


def load_confirmations(path=CONFIRMATIONS_PATH, now=None):
    """讀確認清單。缺失或損毀拋 `ConfirmationError`(fail closed,INV-50)。"""
    return parse_confirmations(_read(path), now or datetime.now(dates.UTC))


# ── 比對 ──────────────────────────────────────────────────────────────────

def resolve_alias(item_id, id_aliases, limit=MAX_ALIAS_HOPS):
    """舊 id 沿 id 別名表(舊 id → 新 id)追到現行 id(遷移可能分多次發生)。"""
    hops = 0
    while item_id in id_aliases and hops < limit:
        item_id, hops = id_aliases[item_id], hops + 1
    return item_id


def _item_date(item):
    """項目日期(無時區視為 UTC)。解析不出來回傳 None;`str(datetime)` 也是可解析的 ISO 寫法。"""
    return dates.parse_date(str(item.get("date") or ""), now=_FAR_FUTURE)


class ConfirmationBook:
    """一輪的確認比對:把確認清單套到每個項目,並記錄哪些確認命中過。

    `ctx` 是判定脈絡(`judgment.JudgmentContext`,持有這一輪唯一的監控名單);`id_aliases` 是舊 id → 新 id 的別名表。
    """

    def __init__(self, confirmation_set, ctx, id_aliases=None):
        self.set = confirmation_set
        self.ctx = ctx
        self.id_aliases = dict(id_aliases or {})
        self.hits = {}                  # 確認索引 → 以舊 id 命中時的現行 id(直接命中為 None)

    def _applies(self, rec, item, victim_ids):
        m = rec.match_dict
        if m.get("id"):
            current = item.get("id")
            # 舊 id(別名表)與去重時被併入的 id(`mergedIds`,§6.10)都指向現行這張卡
            if not (m["id"] == current or resolve_alias(m["id"], self.id_aliases) == current
                    or m["id"] in (item.get("mergedIds") or [])):
                return False
        if m.get("cve") and m["cve"].upper() != str(item.get("cve") or "").upper():
            return False
        # 兩個聚合器對同一集團寫法不同(incransom / INC Ransom);新聞轉述的宣稱以標題抽出的集團(claimGroup)比對
        if m.get("group") and claims.norm_group(m["group"]) != claims.norm_group(item.get("group") or item.get("claimGroup")):
            return False
        if m.get("company"):
            # 分析師常填簡稱(鴻海、Foxconn、臺積電):經監控名單別名解析為公司 id,再比對受害公司
            wid = self.ctx.watchlist.name_to_id.get(m["company"].lower())
            if wid is None or wid not in victim_ids:
                return False
        # 只有 group 或空條件不得廣泛命中:解析階段已要求 id、company 或 cve 至少一項(見 parse_confirmations)
        if not m.get("id") and rec.at is not None:
            # 確認只涵蓋確認時點前後的事件;更早或更晚出現的宣稱/報導是另一起事件,須另行確認。
            # 無法解析日期的項目無從證明是同一起事件,不套用(寧可停在 P1,也不憑猜測升 P0)。
            d = _item_date(item)
            reach = CONFIRMATION_GROUP_REACH_DAYS if m.get("group") else CONFIRMATION_REACH_DAYS
            if d is None or not (rec.at - timedelta(days=CONFIRMATION_LOOKBACK_DAYS) <= d <= rec.at + timedelta(days=reach)):
                return False
        if m.get("company") and not m.get("id") and not judgment.is_incident(item, self.ctx):
            return False                                # 以公司指認只能確認該公司「遭害」的項目,產品新聞不算
        return True

    def apply(self, item):
        """回傳新項目:先清空確認欄位,再依清單重新導出(INV-08)。不改動輸入。"""
        out = dict(item)
        out["independentConfirmation"] = False
        out["confirmationSources"] = []
        out["claimStatus"] = None
        # 只認受害公司(新聞以標題點名者為準):摘要順帶提及的他公司的確認不得套到本則
        victim_ids = {c["id"] for c in judgment.victim_companies(out, self.ctx)}
        for rec in self.set.confirmed:
            if not self._applies(rec, out, victim_ids):
                continue
            wanted = rec.match_dict.get("id")
            self.hits.setdefault(rec.index, None)
            if wanted and wanted != out.get("id"):
                self.hits[rec.index] = out.get("id")    # 以舊 id 命中:記下現行 id 提醒分析師改用
            out["independentConfirmation"] = True
            out["confirmationSources"].append({
                "type": rec.evidence_type, "urls": list(rec.evidence_urls), "confirmedAt": rec.confirmed_at,
                "confirmedBy": rec.confirmed_by, "status": "confirmed"})
        out["confirmationRetractions"] = [
            {"status": "retracted", "retractedAt": rec.retracted_at, "auditIncomplete": rec.audit_incomplete}
            for rec in self.set.retractions if self._applies(rec, out, victim_ids)]
        return out

    # 一輪結束後 ──────────────────────────────────────────────────────────

    def unmatched(self):
        """有效但本輪沒命中任何項目的確認(多半是 match 寫錯,或事件已滾出保留視窗)。"""
        return [rec for rec in self.set.confirmed if rec.index not in self.hits]

    def warnings(self):
        out = list(self.set.warnings)
        for rec in self.unmatched():
            out.append(f"有效確認 #{rec.index} 本輪未命中任何項目(company 須為監控名單公司的名稱/別名/id;事件可能已滾出保留視窗)")
        for rec in self.set.confirmed:
            if self.hits.get(rec.index):
                out.append(f"有效確認 #{rec.index} 的 match.id 是舊 id(遷移前,或已在去重時併入其他卡),仍已套用;建議改為現行 id {self.hits[rec.index]}")
        return out

    def diagnostics(self, generated_at):
        """確認清單的診斷資料(私有,只寫進 `state/`,絕不進 `docs/`;由看門狗開 `confirmation-review` 單,§11)。

        三種:有效但本輪未命中任何項目、撤回缺稽核欄位、仍以舊 id 登錄(已套用,建議改用現行 id)。
        不含 note、撤回理由、證據網址。
        """
        return {"schemaVersion": SCHEMA_VERSION, "generatedAt": generated_at,
                "unmatched": [{"index": r.index, "match": r.match_dict, "evidenceType": r.evidence_type,
                               "confirmedAt": r.confirmed_at} for r in self.unmatched()],
                "auditIncomplete": [dict(row) for row in self.set.audit_incomplete],
                "legacyIds": [{"index": r.index, "match": r.match_dict, "currentId": self.hits[r.index]}
                              for r in self.set.confirmed if self.hits.get(r.index)]}


def write_diagnostics(payload, path=DIAGNOSTICS_PATH):
    """把診斷資料寫進私有檔(經唯一寫檔出口)。拒絕寫進 `docs/` 底下任何位置。"""
    target = Path(path).resolve()
    docs = (ROOT / "docs").resolve()
    if target == docs or docs in target.parents:
        raise ValueError("診斷檔不得寫進 docs/")
    return write_gate.write_public_json(target, payload)
