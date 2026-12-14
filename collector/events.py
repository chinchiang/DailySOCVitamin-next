"""KPI 事件分類與計數(SPEC §6.8、§5.7、INV-04、INV-28;附錄 E `kpiClassification`;只用標準函式庫)。

`classify` 只吃衍生量與監控名單(黃金檔探針驅動它);規則與順序只在 `rules_table.KPI_CLASSIFICATION` 記載。
"""
from datetime import date, datetime, timedelta, timezone

from collector import claims, dates, judgment, pii, rules_table as rt

RETENTION_DAYS = rt.PARAMS["eventRetentionDays"]   # §5.1:事件保留 120 天(與月封存同一個參數)
WINDOW_DAYS = rt.PARAMS["kpiWindowDays"]          # §6.8:臺北今天往回 29 天,共 30 天
MERGE_DAYS = rt.PARAMS["incidentMergeDays"]       # §6.8:距該件首則 7 天內併為一件
TITLE_LIMIT = 120                                  # §5.7:事件標題取前 120 字
_FAR_FUTURE = datetime(2100, 1, 1, tzinfo=timezone.utc)

RANSOM_LEAK = "ransomLeak"
UNVERIFIED = "unverified"


def classify(facts, watchlist):
    """§6.8 第 1～7 步。`facts` 的鍵同附錄 E 探針:`tags`、`sectors`、`matchedCompanies`、`confidence`、
    `unverifiedClaim`、`isIncident`、`victimGroups`(受害公司所屬群組 id)、`keywordSectors`(產業關鍵字帶入的群組 id)。
    回傳排序後的 KPI 鍵清單。"""
    tags = set(facts.get("tags") or [])
    if "vuln" in tags:                                                        # 第 1 列
        return []
    if not facts.get("sectors") and not facts.get("matchedCompanies"):       # 第 2 列
        return []
    if facts.get("confidence") == UNVERIFIED or facts.get("unverifiedClaim") is True:   # 第 3 列(INV-04)
        return [UNVERIFIED]
    if facts.get("isIncident") is not True:                                  # 第 4 列
        return []
    kinds = {RANSOM_LEAK} if tags & {"ransom", "leak"} else set()           # 第 5 列
    groups = {g["id"]: g for g in watchlist.data["groups"]}
    victims = set(facts.get("victimGroups") or [])
    keyword = set(facts.get("keywordSectors") or [])
    hit = victims | keyword
    for a in victims:                                                         # 第 7 列:B 只由關鍵字帶入時剔除
        for b in groups.get(a, {}).get("suppressKeywordOnly", []):
            if b not in victims:
                hit.discard(b)
    kinds |= {groups[g]["kpiKey"] for g in hit if g in groups}               # 第 6 列
    return sorted(kinds)


def facts_of(item, ctx):
    """真實項目 → `classify` 吃的衍生量。受害公司與產業關鍵字同 `judgment.victim_sectors`(INV-12:順帶提及者不算)。"""
    text = judgment.item_text(item)
    return {"tags": item.get("tags") or [], "sectors": item.get("sectors") or [],
            "matchedCompanies": item.get("matchedCompanies") or [], "confidence": item.get("confidence"),
            "unverifiedClaim": item.get("unverifiedClaim"), "isIncident": judgment.is_incident(item, ctx),
            "victimGroups": sorted({c["sector"] for c in judgment.victim_companies(item, ctx)}),
            "keywordSectors": sorted(ctx.watchlist.sector_match(text, tw=judgment.country_tw(item, text, ctx)))}


def event_kinds(item, ctx):
    """§6.8:事件資格的唯一判準(INV-28)。回傳排序後的 KPI 鍵清單;空清單表示不是 KPI 事件。"""
    return classify(facts_of(item, ctx), ctx.watchlist)


def _day(item, now):
    """事件日期:項目日期的臺北日曆日(§5.7 `YYYY-MM-DD`);讀不了時用本輪。"""
    when = dates.parse_date(item.get("date"), now=_FAR_FUTURE) if isinstance(item.get("date"), str) else None
    return dates.to_taipei(when or now).date().isoformat()


def record(item, kinds, ctx, now):
    """§5.7 的事件紀錄。只有未核實宣稱記 `group`(正規化集團名;新聞認不出集團為空字串),供「集團＋時間窗」併件。"""
    # 事件紀錄沒有 tags/sourceKey,寫檔出口認不出暗網事件:先遮蔽再取標題(決議 K1)。主流程只把通過
    # `write_gate.screen()` 的項目交進來,遮蔽不會失敗;萬一失敗就往外拋,不得退回未遮蔽的標題(AC-G09)
    title = pii.mask_item(item).get("title") or ""
    out = {"date": _day(item, now), "kinds": kinds, "title": title[:TITLE_LIMIT],
           "priority": item.get("priority"),
           "companies": sorted({c["id"] for c in judgment.victim_companies(item, ctx)})}
    if kinds == [UNVERIFIED]:
        out["group"] = claims.norm_group(item.get("group") or item.get("claimGroup") or "")
    return out


def _absorbed_ids(items, current_ids):
    """先看整批合併關係。本輪仍獨立顯示的主卡優先。若封存跨輪互併成環，固定保留最小 id。"""
    owners = {}
    for item in items:
        for alias in item.get("mergedIds") or []:
            if alias not in current_ids:
                owners[alias] = min(item["id"], owners.get(alias, item["id"]))
    absorbed = set(owners)
    visited = set()
    for start in owners:
        path = {}
        node = start
        while node in owners and node not in visited:
            path[node] = len(path)
            visited.add(node)
            node = owners[node]
        if node in path:
            absorbed.discard(min(list(path)[path[node]:]))
    return absorbed


def update(events, items, ctx, now, *, current_ids=frozenset()):
    """§7.1 第 18 步:本輪項目逐一以 `event_kinds` 重算後寫回。回傳新字典,不改呼叫端的物件。"""
    items = list(items)
    absorbed = _absorbed_ids(items, current_ids)
    out = {key: value for key, value in events.items() if key not in absorbed}
    for it in items:
        if it["id"] in absorbed:
            continue
        kinds = event_kinds(it, ctx)
        if not kinds:
            out.pop(it["id"], None)              # 重判後不再構成事件者移除(AC-K08);不得再以標題字樣二次清除
            continue
        out[it["id"]] = record(it, kinds, ctx, now)
    cutoff = (dates.to_taipei(now) - timedelta(days=RETENTION_DAYS)).date().isoformat()
    return {k: v for k, v in out.items() if v["date"] >= cutoff}


def _days_between(start, day):
    return (date.fromisoformat(day) - date.fromisoformat(start)).days


def window_days(now):
    """KPI 與走勢共用的窗口:臺北今天往回 29 天,共 30 個 `YYYY-MM-DD`,由舊到新(§6.8)。"""
    today = dates.to_taipei(now).date()
    return [(today - timedelta(days=n)).isoformat() for n in range(WINDOW_DAYS - 1, -1, -1)]


def _incident_order(event):
    group = event.get("group")
    name = group if isinstance(group, str) else ""
    return event["date"], not name, name


def incidents(events, now):
    """窗口內每一件的 `(類別, 首則日期)`(§6.8):同一組公司、同一類別,距該件首則 `incidentMergeDays` 天內併為一件;
    未核實宣稱依「集團＋時間窗」;沒有監控公司的各自計件。KPI 與走勢都由它導出,序列總和必然等於 KPI(AC-K07)。"""
    days = window_days(now)
    inside = [e for e in events.values() if days[0] <= e["date"] <= days[-1]]   # 先篩窗口再分群(AC-K06)
    starts = {}                                                     # (類別, 公司) → 該件首則日期
    claim_clusters = {}                                             # (unverified, 公司) → [{start, group}]
    out = []
    for ev in sorted(inside, key=_incident_order):
        for k in sorted(set(ev["kinds"])):
            key = (k, frozenset(ev["companies"]))
            if not ev["companies"]:                                 # 沒有監控公司:無從判斷是否同一事件,各自計件
                out.append((k, ev["date"]))
                continue
            if k == UNVERIFIED:
                new = _new_claim(claim_clusters.setdefault(key, []), ev)
            else:
                start = starts.get(key)
                new = start is None or _days_between(start, ev["date"]) > MERGE_DAYS
                if new:
                    starts[key] = ev["date"]
            if new:
                out.append((k, ev["date"]))
    return out


def count(events, kpi_keys, now):
    """§6.8 計數:回傳 `{kpi 鍵: 件數}`;名單外的類別不計。"""
    counts = dict.fromkeys(kpi_keys, 0)
    for k, _ in incidents(events, now):
        if k in counts:
            counts[k] += 1
    return counts


def _new_claim(clusters, ev):
    """未核實宣稱是否為新的一件:同一組公司下,依「集團＋時間窗」比對既有宣稱(§6.8)。`group` 空字串是新聞認不出
    集團,可與窗內任一集團合併;沒有 `group` 鍵的舊紀錄無從判斷,各自計件。時間窗同 `incidentMergeDays`。"""
    group = ev.get("group")
    if not isinstance(group, str):
        return True
    for c in clusters:
        if _days_between(c["start"], ev["date"]) <= MERGE_DAYS and (not group or not c["group"] or group == c["group"]):
            c["group"] = c["group"] or group
            return False
    clusters.append({"start": ev["date"], "group": group})
    return True


def trend(events, kpi_keys, now):
    """§5.3 `trend{days, series}`:KPI 窗口的 30 個臺北日(由舊到新),每個 KPI 鍵一條每日序列。"""
    days = window_days(now)
    series = {k: [0] * len(days) for k in kpi_keys}
    index = {d: n for n, d in enumerate(days)}
    for k, day in incidents(events, now):                         # 每件記在首則報導日(§6.8)
        if k in series:
            series[k][index[day]] += 1
    return {"days": days, "series": series}
