"""雙聚合器交叉 `cross_verify_darkweb`(SPEC §7.3、§6.3;INV-05、INV-13;只用標準函式庫)。

同一宣稱同時出現在 Ransomware.live 與 RansomLook → 一張卡、`corroboration = 2`、來源合併。
這只證明「貼文存在」,不構成獨立確認(資訊可信度上限 3,由 `admiralty.rate` 評定)。
主卡一律是 Ransomware.live 的項目。

本檔不讀檔、不寫檔、不讀時間,import 時沒有副作用。
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from collector import claims, pii, rules_table as rt

DATE_TOLERANCE = timedelta(days=rt.PARAMS["aggregatorDateToleranceDays"])
SUBSTRING_MIN_LEN = rt.PARAMS["aggregatorVictimSubstringMinLen"]


def _names_overlap(a, b):
    """受害者名稱部分相符(§6.3:僅限同一輪記憶體內的原始名稱)。兩邊正規化後都至少 `SUBSTRING_MIN_LEN` 字才比子字串。"""
    x, y = pii.normalize_name(a["victimName"]), pii.normalize_name(b["victimName"])
    return len(x) >= SUBSTRING_MIN_LEN and len(y) >= SUBSTRING_MIN_LEN and (x in y or y in x)


def _partial_match(a, b):
    return claims.norm_group(a["group"]) == claims.norm_group(b["group"]) and _names_overlap(a, b) and _corroborates(a, b)


def _corroborates(a, b):
    """兩則宣稱(已知是同一宣稱或部分相符)可否互相佐證:名稱都可辨識,且兩邊日期相近(§6.3)。
    名稱不可辨識(如 `**********`)者有 id 卻不得交叉核實,否則兩個不同受害者會被「交叉核實」。"""
    if claims.is_masked_victim(a["victimName"]) or claims.is_masked_victim(b["victimName"]):
        return False
    return abs(datetime.fromisoformat(a["date"]) - datetime.fromisoformat(b["date"])) <= DATE_TOLERANCE


def prior_corroboration(previous, archived=()):
    """上一輪與封存(都已落地,受害者名稱只剩遮罩)各 leak-site 宣稱的最大佐證數與佐證來源(§7.3 第 3 點)。

    `previous` 是上一輪 `latest.json` 的項目,`archived` 是封存紀錄(`archive.last_judgements` 的值)。上一輪只有
    顯示清單:被暗網顯示上限擠出的卡,佐證只留在封存(M4 第 27 張)。
    隔輪只能做 id 完全相符(§10.3);主卡與 `mergedIds` 都建索引,下一輪只剩 RansomLook 那一筆時也對得到。
    同一 id 多筆取最大值、來源聯集,不相加(INV-13)。"""
    out = {}
    for rec in [*previous, *archived]:
        if not claims.is_leak_claim_record(rec):
            continue
        corr = rec.get("corroboration")
        corr = corr if isinstance(corr, int) else 1     # 布林也是 int;True 等於 1,不影響取最大值
        for key in [claims.claim_id_of(rec), rec.get("id"), *(rec.get("mergedIds") or [])]:
            if not isinstance(key, str):
                continue
            cur = out.setdefault(key, {"corroboration": 1, "sources": []})
            cur["corroboration"] = max(cur["corroboration"], corr)
            for src in rec.get("sources") or []:
                if isinstance(src, dict) and src not in cur["sources"]:
                    cur["sources"].append({"name": src.get("name"), "url": src.get("url")})
    return out


OTHER = {"ransomware_live": "ransomlook", "ransomlook": "ransomware_live"}


def _absence_unknown(card, coverage):
    """另一個聚合器本輪清單是否還涵蓋此宣稱日期;不涵蓋(或該聚合器失敗、沒有涵蓋期)時其缺席屬「未知」。
    比對容許日期差,所以清單最舊一筆之後容差內的宣稱也可能已被滾出。"""
    oldest = coverage.get(OTHER[card["sourceKey"]])
    if oldest is None:
        return True
    return datetime.fromisoformat(card["date"]) < oldest + DATE_TOLERANCE


def _carry_prior(card, coverage, prior):
    """清單輪替不讓雙聚合器佐證掉回單源(§7.3):另一方缺席屬未知時,沿用上一輪與封存的最大佐證數並合併來源
    (`prior` 是 `prior_corroboration()` 的結果)。"""
    past = prior.get(card["id"])
    if past is None or past["corroboration"] < 2 or not _absence_unknown(card, coverage):
        return
    card["corroboration"] = past["corroboration"]
    for src in past["sources"]:
        if src not in card["sources"]:
            card["sources"].append(dict(src))


def _valid(item):
    """交叉比對用得到的欄位都在且型別正確;日期必須可解析且帶時區。"""
    if not isinstance(item, dict) or item.get("sourceKey") not in OTHER:
        return False
    if not all(isinstance(item.get(k), str) for k in ("id", "victimName", "group", "date")):
        return False
    if not isinstance(item.get("sources"), list):
        return False
    try:
        return datetime.fromisoformat(item["date"]).tzinfo is not None
    except ValueError:
        return False


@dataclass
class CrossResult:
    items: list
    notes: list = field(default_factory=list)


def cross(live_items, look_items, *, coverage, prior):
    """`coverage`:{來源鍵: 本輪清單最舊時間或 None};`prior`:`prior_corroboration()` 的結果。"""
    bad = sum(not _valid(it) for it in [*live_items, *look_items])
    live_items = [it for it in live_items if _valid(it)]
    look_items = [it for it in look_items if _valid(it)]
    look_by_id = {it["id"]: it for it in look_items}
    # Ransomware.live 的宣稱 id 一開始就全部算「已用」:與它完全相符的 RansomLook 宣稱不得被排在前面的部分相符借走,
    # 否則同一則貼文會佐證兩張卡、結果還取決於清單順序(INV-13;M4 第 21 張)。同一宣稱 id 也因此只留一張卡,
    # 不能互相佐證時 RansomLook 那筆不再成卡
    items, used = [], {it["id"] for it in live_items}
    for it in live_items:
        card = {**it, "sources": list(it["sources"]), "corroboration": 1}
        other = look_by_id.get(it["id"])
        if other is not None:
            if not _corroborates(it, other):
                other = None
        else:
            other = next((o for o in look_items if o["id"] not in used and _partial_match(it, o)), None)
            if other is not None:
                used.add(other["id"])
                card["mergedIds"] = [other["id"]]
        if other is not None:
            card["corroboration"] = 2
            card["sources"] += other["sources"]
        else:
            _carry_prior(card, coverage, prior)
        items.append(card)
    # 只在 RansomLook 出現的宣稱以單源未核實保留:Ransomware.live 漏收或當輪失敗時不得遺漏
    for it in look_items:
        if it["id"] not in used:
            used.add(it["id"])             # RansomLook 重複列出同一宣稱:只留一張卡
            card = {**it, "sources": list(it["sources"]), "corroboration": 1}
            _carry_prior(card, coverage, prior)
            items.append(card)
    notes = [f"{bad} 筆聚合器項目欄位不符,交叉比對時略過"] if bad else []
    return CrossResult(items, notes)


def cross_round(run, live_items, look_items, prior):
    """一輪收集之後的交叉比對。警示一律掛在 RansomLook 健康列的備註,經 `summarize` 進 `warnings[]`。

    交叉比對整體失敗 → 保留 Ransomware.live 單源結果並記警示(§7.3)。"""
    notes = run.health["ransomlook"].notes
    try:
        out = cross(live_items, look_items, coverage=run.coverage, prior=prior)
    except Exception as exc:  # noqa: BLE001  最後防線:逐筆已個別防護
        notes.append(f"雙聚合器交叉比對失敗({type(exc).__name__}),本輪僅保留 Ransomware.live 單源結果")
        return [{**it, "corroboration": 1} for it in live_items]
    notes.extend(out.notes)
    return out.items
