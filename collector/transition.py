"""升降級與 NEW(SPEC §6.9、INV-25、AC-T01～T06;附錄 E `transition` 一節;只用標準函式庫)。

順位與狀態名稱只在 `rules_table.TRANSITION` 定義,黃金檔才保護得到。
"""
from collector import dates, rules_table as rt

NO_BASELINE = (None, None)


def status(before, after):
    """`before`、`after` 是 `(優先序, 信心)`;`before` 為 None 表示沒有比較基準(`NEW`)。
    元組裡的 None(基準的怪值)當最低順位 0(同舊系統)。"""
    table = rt.TRANSITION
    names = table["status"]
    if before is None:
        return names["noPrevious"]

    def rank(pair):
        return table["priorityRank"].get(pair[0], 0), table["confidenceRank"].get(pair[1], 0)
    old, new = rank(before), rank(after)
    return names["greater"] if new > old else names["less"] if new < old else names["equal"]


def _baseline(old):
    """基準的 `(優先序, 信心)`;不是附錄 E 列舉值的記 None,不把怪值帶進公開檔(§5.2 型別錯誤視為缺值)。"""
    def valid(value, ranks):
        return value if isinstance(value, str) and value in ranks else None
    return (valid(old.get("priority"), rt.TRANSITION["priorityRank"]),
            valid(old.get("confidence"), rt.TRANSITION["confidenceRank"]))


def _earlier_change(old):
    """基準的 `transition.changedAt`;不是字串(或基準沒有 transition)時回 None(§5.2 型別錯誤視為缺值)。"""
    prior = old.get("transition")
    changed_at = prior.get("changedAt") if isinstance(prior, dict) else None
    return changed_at if isinstance(changed_at, str) else None


def _ids(item):
    """項目自己的 id 在前,再來是去重時併入的 id(`mergedIds`,§6.10;M2 第 12 張決議 E5②)。"""
    merged = item.get("mergedIds")
    return [item["id"], *(merged if isinstance(merged, list) else [])]


def _known(item, by_id):
    return next((by_id[i] for i in _ids(item) if i in by_id), None)


def apply(items, previous_by_id, archived_by_id, now):
    """§7.1 第 15 步:每個項目與上一輪比較,上一輪沒有再與封存的最後判定比較。回傳新清單,不改呼叫端的物件。"""
    stamp = dates.to_taipei(now).isoformat(timespec="seconds")
    out = []
    for it in items:
        old = _known(it, previous_by_id) or _known(it, archived_by_id)
        before = _baseline(old) if old else None
        after = (it["priority"], it["confidence"])
        state = status(before, after)
        changed_at = _earlier_change(old) if state == rt.TRANSITION["status"]["equal"] else None
        from_priority, from_confidence = before or NO_BASELINE
        out.append({**it, "transitionStatus": state,
                    "transition": {"fromPriority": from_priority, "toPriority": after[0], "fromConfidence": from_confidence,
                                   "toConfidence": after[1], "changedAt": changed_at or stamp}})
    return out


def mark_new(items, known_ids):
    """§7.1 第 17 步:`known_ids` 是(封存 ∪ 上一輪)的 id。回傳新清單,不改呼叫端的物件。"""
    return [{**it, "isNew": bool(known_ids) and not any(i in known_ids for i in _ids(it))} for it in items]
