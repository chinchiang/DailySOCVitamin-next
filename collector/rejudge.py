"""封存重判與監控名單廠商漏洞的延續(SPEC §7.2、§6.11、INV-12、決議 N-7;只用標準函式庫)。

本模組不定規則:拿現行判定鏈(`judge`,通常是 `judge_chain.judge_item` 綁好本輪脈絡)重判過去的紀錄。
"""
from datetime import datetime, timedelta, timezone

from collector import dates, judgment, pii, rules_table as rt

REJUDGE_DAYS = rt.PARAMS["eventRetentionDays"]       # §7.2:封存 120 天內的項目每輪重判(與保留天數同一個參數)
CARRY_DAYS = rt.PARAMS["carryDays"]                  # §6.11:監控名單廠商漏洞延續 30 天
_FAR_FUTURE = datetime(2100, 1, 1, tzinfo=timezone.utc)

# 暗網紀錄重判時沿用的衍生標籤:由文字關鍵字判出,遮罩後無從重算(§7.2 暗網例外)
DARKWEB_KEPT_TAGS = ("taiwan", "msft", "ot")

# §7.2 重判後回寫的判定欄位(`assessment`、`admiraltyBasis` 另有口徑,見 `record`)
JUDGMENT_FIELDS = ("tags", "sourceTags", "matchedCompanies", "sectors", "claimGroup", "admiralty", "confidence",
                   "priority", "priorityRule", "action", "owner", "sla", "unverifiedClaim", "independentConfirmation",
                   "confirmationSources", "claimStatus", "confirmationRetractions")


def record(rec, judge):
    """以現行規則重判一筆封存紀錄(先剝衍生標籤)。回傳 `(紀錄, 是否改變)`;只改判定欄位,其他欄位照舊。"""
    darkweb = pii.is_darkweb_item(rec)
    base = judgment.strip_derived_tags(rec)
    if darkweb:
        # 這幾個標籤由文字關鍵字判出,暗網紀錄的可能來自遮蔽前的受害者名稱;遮罩後無從重算,與受害歸屬一樣沿用
        # (§7.2 暗網例外;資料 PR #110 發現)
        kept = [t for t in DARKWEB_KEPT_TAGS if t in (rec.get("tags") or []) and t not in base["tags"]]   # 來源標籤已有的不重複加
        base = {**base, "tags": [*base["tags"], *kept]}
    fresh = judge(base, darkweb)
    out = dict(rec)
    for key in JUDGMENT_FIELDS:
        if key in fresh and not _same(key, rec.get(key), fresh[key]):
            out[key] = fresh[key]
    if isinstance(fresh.get("assessment"), dict):
        # 封存項目不在本輪:本輪的來源健康與它無關,保留寫入當時的 srcHealth(決議 R3)
        stored = rec.get("assessment") if isinstance(rec.get("assessment"), dict) else {}
        out["assessment"] = {**fresh["assessment"], "srcHealth": stored.get("srcHealth", fresh["assessment"].get("srcHealth"))}
    old_basis, new_basis = rec.get("admiraltyBasis"), fresh.get("admiraltyBasis")
    if isinstance(new_basis, dict) and _grades(old_basis) != _grades(new_basis):
        out["admiraltyBasis"] = new_basis          # 理由文字含每輪變動的來源帳統計:等級變了才換(決議 R3)
    if out == rec:
        return rec, False
    return out, True


def _same(key, old, new):
    """判定欄位是否相同:None、[]、False、"" 都算「無」;標籤不看順序(決議 R3,同舊系統)。"""
    if key in ("tags", "sourceTags"):
        return set(old or []) == set(new or [])
    return (not old and not new) or old == new


def _grades(basis):
    return (basis.get("rel"), basis.get("cred")) if isinstance(basis, dict) else None


def archive(stored, current_ids, judge, now):
    """§7.2:重判封存紀錄並回寫。`stored` 是 `archive.read_months()` 的結果。
    回傳 `(各月 {id: 紀錄}, 有改變的月份, 重判過的紀錄, 失敗清單)`;沒變的紀錄是原物件。重判過的紀錄交給歷史事件重驗
    (§7.2「歷史會補回規則修正後才認得的事件」)。

    重判失敗的紀錄保留原樣、不交給歷史事件重驗(同一筆紀錄在那裡多半也會失敗),記進失敗清單 `[(id, 例外型別)]`;
    呼叫端轉成警示(INV-16「重判失敗時退回原判定並警示」;M4 第 21 張)。"""
    months, changed, recent, failed = {}, set(), [], []
    cutoff = now - timedelta(days=REJUDGE_DAYS)
    for month, recs in stored.months.items():
        out = {}
        for iid, rec in recs.items():
            if iid in current_ids or not _within(rec, cutoff) or not _complete(rec):
                # 本輪項目由合併覆寫;沒日期、太舊或殘缺(缺來源、標籤、標題,無從判斷)的不動
                out[iid] = rec
                continue
            try:
                new, moved = record(rec, judge)
            except Exception as exc:  # noqa: BLE001  INV-16:任何一筆失敗都不得讓整輪中止
                out[iid] = rec
                failed.append((iid, type(exc).__name__))
                continue
            out[iid] = new
            recent.append(new)
            if moved:
                changed.add(month)
        months[month] = out
    return months, changed, recent, failed


def _within(rec, cutoff):
    when = dates.parse_date(rec.get("date"), now=_FAR_FUTURE) if isinstance(rec.get("date"), str) else None
    return when is not None and when >= cutoff


def carried(previous_by_id, archived, current_ids, judge, now, *, probe=None):
    """§6.11 的延續:回傳要加回本輪清單的項目(重判後的副本,不改呼叫端的物件)。

    候選先以 `probe` 重判、篩選(重判後仍是監控名單廠商的產品漏洞);加回者再以 `judge` 重判一次。
    主流程的 `judge` 用本輪的確認清單(命中計入本輪),`probe` 用另一本,沒加回的候選命中不算(§6.11)。

    回傳 `(項目, 失敗清單)`。篩選或重判失敗的候選不延續(原紀錄進本輪清單,下游同樣會失敗),記進失敗清單
    `[(id, 例外型別)]`,由呼叫端轉成警示(INV-16;M4 第 21 張)。"""
    probe = probe or judge
    cutoff = now - timedelta(days=CARRY_DAYS)
    out, failed = [], []
    for iid, rec in {**archived, **previous_by_id}.items():           # 上一輪優先(判定較新)
        if iid in current_ids or not _within(rec, cutoff):
            continue
        try:
            base = judgment.strip_derived_tags({k: v for k, v in rec.items() if k not in ("firstSeen", "lastSeen")})
            screened = probe(base, False)
            if "vuln" in (screened.get("tags") or []) and screened.get("matchedCompanies"):
                out.append({**judge(base, False), "isNew": False})
        except Exception as exc:  # noqa: BLE001  INV-16:任何一筆失敗都不得讓整輪中止
            failed.append((iid, type(exc).__name__))
    return out, failed


def _complete(rec):
    return isinstance(rec.get("sourceKey"), str) and isinstance(rec.get("tags"), list) and isinstance(rec.get("title"), str)
