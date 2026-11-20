"""KEV 勒索旗標翻轉的快照比對(SPEC §6.5.1;只用標準函式庫)。

CISA 常在收錄數月後才把 `knownRansomwareCampaignUse` 由 Unknown 改標為 Known;`cisa_kev` 只取 60 天內收錄的
條目,舊條目翻轉後若不另外補進,永遠不會走 R-KEV-RANSOM 升 P0。私有快照 `state/kev-ransom-flags.json`
(`{updatedAt, flags{cve: flag}, flips{cve: 偵測時間}}`)記上一輪全目錄的旗標,本模組只做比對:

- 首次執行(無快照,或快照損毀;決議 F3)只建基準、不報翻轉:無從得知旗標何時改變。
- 結構異常(目錄無有效條目、缺欄位超過一半、上一輪有 Known 而本輪 0)與數量異常(翻轉數嚴格大於門檻):
  不判翻轉、保留上一輪基準,由呼叫端記降級與警示。
- 翻轉紀錄保留 `FLIP_DAYS` 天,且基準仍為 Known 才留。

本模組屬判定層(決定哪些舊 CVE 走 R-KEV-RANSOM;M2 第 11 張決議 F2),門檻與天數取自 `rules_table.PARAMS`。
讀檔在這裡,寫檔一律經 `write_gate`。
"""
import json
from dataclasses import dataclass, field
from datetime import timedelta

from collector import dates, rules_table as rt

SUSPECT_THRESHOLD = rt.PARAMS["kevFlipSuspect"]
FLIP_DAYS = rt.PARAMS["kevFlipDays"]
RANSOM_FIELD = "knownRansomwareCampaignUse"
KNOWN = "Known"
FILE_NAME = "kev-ransom-flags.json"


@dataclass(frozen=True)
class Outcome:
    """`evaluate` 的結果。`problem` 不是 None 時本輪不判翻轉(`flipped` 為空)、`state.flags` 是上一輪基準。"""
    flipped: set
    state: dict
    problem: str | None = None
    previous_flags: dict = field(default_factory=dict)
    structural: bool = False          # 結構異常:本輪目錄旗標不可信,窗內條目沿用上一輪(§6.5.1)


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _rows(rows):
    return [r for r in rows or [] if isinstance(r, dict) and _text(r.get("cveID"))]


def flags_of(rows):
    """目錄列 → `{cve: 旗標}`;缺欄位或空白視為 Unknown(Unknown ≠ 未被勒索使用)。"""
    return {_text(r["cveID"]): _text(r.get(RANSOM_FIELD)) or "Unknown" for r in _rows(rows)}


def anomaly(rows, prev_flags):
    """結構異常的理由;正常回傳 None。"""
    valid = _rows(rows)
    if not valid:
        return "目錄沒有有效條目"
    values = [_text(r.get(RANSOM_FIELD)) for r in valid]
    missing = sum(1 for v in values if not v)
    if missing * 2 > len(valid):
        return f"{missing}/{len(valid)} 筆缺少 {RANSOM_FIELD} 欄位"
    prev_known = sum(1 for f in (prev_flags or {}).values() if f == KNOWN)
    if prev_known and KNOWN not in values:
        return f"全目錄 {len(valid)} 筆沒有任何 Known(上一輪基準有 {prev_known} 筆)"
    return None


def _kept_flips(flips, basis, now):
    cutoff = now - timedelta(days=FLIP_DAYS)
    out = {}
    for cve, at in (flips or {}).items():
        when = dates.parse_date(at, now=now) if isinstance(at, str) else None
        if when is not None and when >= cutoff and basis.get(cve) == KNOWN:
            out[cve] = at
    return out


def evaluate(previous, rows, now):
    """比對上一輪快照(`previous`,None 或空表示首次執行)與本輪目錄列,回傳 `Outcome`。"""
    prev_flags = (previous or {}).get("flags") or {}
    flags = flags_of(rows)
    # 首次執行時 prev_flags 是空的,沒有任何 CVE「在上一輪」,自然不報翻轉
    flipped = {c for c, f in flags.items() if f == KNOWN and c in prev_flags and prev_flags[c] != KNOWN}
    structural = anomaly(rows, prev_flags)
    problem = None
    if structural is not None:
        problem = f"KEV 勒索旗標結構異常({structural}):保留上一輪基準、本輪不判翻轉"
    elif len(flipped) > SUSPECT_THRESHOLD:
        problem = (f"KEV 勒索旗標單輪翻轉 {len(flipped)} 筆,超過門檻 {SUSPECT_THRESHOLD}:疑似目錄或基準異常,不補進 P0、"
                   f"保留上一輪基準(若確屬 CISA 大量改標,刪除 state/{FILE_NAME} 即以當輪目錄為新基準)")
    if problem is not None:
        flipped, basis = set(), dict(prev_flags)
    else:
        basis = flags
    flips = _kept_flips((previous or {}).get("flips"), basis, now)
    for cve in sorted(flipped):
        flips.setdefault(cve, now.isoformat())
    return Outcome(flipped, {"updatedAt": now.isoformat(), "flags": basis, "flips": flips}, problem, dict(prev_flags),
                   structural is not None)


def read(path):
    """讀上一輪快照。回傳 `(快照或 None, 問題或 None)`:缺檔是首次執行(沒有問題);損毀也當首次執行,但回報問題。"""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, None
    try:
        data = json.loads(text)
    except ValueError as exc:
        return None, f"{FILE_NAME} 無法解析({type(exc).__name__}),本輪重建基準、不判翻轉"
    flags, flips = (data.get("flags"), data.get("flips", {})) if isinstance(data, dict) else (None, None)
    ok = isinstance(flags, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in flags.items()) \
        and isinstance(flips, dict)
    if not ok:
        return None, f"{FILE_NAME} 格式不符(flags 須為 {{cve: 旗標}}、flips 須為物件),本輪重建基準、不判翻轉"
    return data, None
