"""宣稱 id 遷移(M2 第 13 張;SPEC INV-26、INV-32、§5.7 `idAliases`、§6.1、§7.1 第 4、17 步;只用標準函式庫)。

leak-site 宣稱的 id 由 `claims.claim_id_of` 依現行正規化規則產生。規則改變時,上一輪、封存、歷史裡以舊規則產生的 id
在讀回後遷到現行 id,別名表(舊 id → 新 id)記下對應,讓以舊 id 登錄的確認仍然命中(INV-32)。
本模組不定規則,也不碰檔案:規則在 `claims`,讀寫在主流程。
"""
from collector import archive, claims, confirmations


def migrate_records(records):
    """紀錄串列 → `(新串列, {舊 id: 新 id})`。leak-site 宣稱的 id 不等於現行規則的 id 時改成現行 id;原物件不改。"""
    out, aliases = [], {}
    for rec in records:
        new = claims.claim_id_of(rec)
        if new and rec.get("id") and new != rec["id"]:
            aliases[rec["id"]] = new
            rec = {**rec, "id": new}
        out.append(rec)
    return out, aliases


def migrate_archive(stored):
    """`archive.read_months()` 的結果 → `(新 Loaded, 改到的月份, {舊 id: 新 id})`;原物件不改。

    各月的宣稱改成現行 id;同月撞到既有的新 id 時以 `archive.combine` 合併(決議 Q2);遷移後的 id 若在多個月份,
    併到最早的月份並從較晚的月份移除(INV-27)。只處理遷移產生的 id,其他跨月重複不在本函式範圍。"""
    months = {m: dict(recs) for m, recs in stored.months.items()}
    changed, aliases = set(), {}
    for month in sorted(months):
        recs = months[month]
        for iid in list(recs):
            new = claims.claim_id_of(recs[iid])
            if not new or new == iid:
                continue
            rec = {**recs.pop(iid), "id": new}
            recs[new] = archive.combine(recs[new], rec) if new in recs else rec
            aliases[iid] = new
            changed.add(month)
    for new in set(aliases.values()):
        found = [m for m in sorted(months) if new in months[m]]
        for later in found[1:]:
            months[found[0]][new] = archive.combine(months[found[0]][new], months[later].pop(new))
            changed.update({found[0], later})
    return archive.Loaded(months, stored.unreadable, stored.warnings), changed, aliases


def migrate_events(events, aliases):
    """歷史 `events`(`{id: 事件}`)→ 鍵沿別名表追到現行 id 的新 `events`;原物件不改。
    新舊鍵並存時保留事件日較早的那筆(決議 Q3,同舊系統:KPI 以首則報導日計)。"""
    out = {}
    for iid, ev in events.items():
        key = confirmations.resolve_alias(iid, aliases)
        if key not in out or ev["date"] < out[key]["date"]:
            out[key] = ev
    return out


def persisted_aliases(aliases, confirmation_set):
    """要寫進 `history.idAliases` 的別名(§5.7):只留確認或撤回列以 `match.id` 實際引用的舊 id,值追到現行 id。
    其餘別名在本輪已經完成上一輪、封存、歷史的遷移,不必留存。"""
    referenced = {rec.match_dict.get("id") for rec in [*confirmation_set.confirmed, *confirmation_set.retractions]}
    return {old: confirmations.resolve_alias(old, aliases) for old in sorted(aliases) if old in referenced}
