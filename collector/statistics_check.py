"""M4-34 寫檔前和資料 PR 共用的統計核對。只回報欄名，不輸出項目內容。"""
import json
from collections import Counter
from datetime import datetime, timedelta

from collector import dates, events, history


def _valid_run(run):
    """舊輪次只驗證當時統計的內部關係，不以今日規則重算過去。"""
    fields = ("prioCounts", "confCounts", "newCounts", "kpis", "ok", "total")
    if not all(k in run for k in fields):
        return True  # 舊版摘要可能不完整，新資料的必填欄位由檔案契約檢查
    p, c, new, kpis, ok, total = (run[k] for k in fields)
    if not all(isinstance(d, dict) for d in (p, c, new, kpis)):
        return False
    if not all(type(n) is int and n >= 0 for n in (ok, total, *p.values(), *c.values(), *new.values(), *kpis.values())):
        return False
    return (ok <= total and set(p) == {"P0", "P1", "P2", "P3"}
            and set(c) == {"confirmed", "credible", "unverified"} and set(new) == {"P0", "P1", "total"}
            and sum(p.values()) == sum(c.values()) and new["P0"] <= p["P0"] and new["P1"] <= p["P1"]
            and 0 <= new["total"] - new["P0"] - new["P1"] <= p["P2"] + p["P3"])


def current_events_match(full, recorded, ctx, now):
    """用截斷前的本輪卡片核對事件，防止事件漏寫後 KPI 與走勢一起少算。"""
    cutoff = (dates.to_taipei(now).date() - timedelta(days=events.RETENTION_DAYS)).isoformat()
    for item in full:
        kinds = events.event_kinds(item, ctx)
        expected = events.record(item, kinds, ctx, now) if kinds else None
        if expected and expected["date"] < cutoff:
            expected = None
        if recorded.get(item["id"]) != expected:
            return False
    return True


def violations(latest, hist, status):
    errors = []

    def check(field, actual, expected):
        # JSON 型別也須相符（Python 的 True == 1 == 1.0）。
        if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
            errors.append(field)

    cards = latest["items"]
    priorities = ("P0", "P1", "P2", "P3")
    confidences = ("confirmed", "credible", "unverified")
    if len({c.get("id") for c in cards}) != len(cards) or any(
            not c.get("id") or c.get("priority") not in priorities or c.get("confidence") not in confidences
            or type(c.get("isNew")) is not bool for c in cards):
        errors.append("items")
    for field, attr, keys in (("prioCounts", "priority", priorities), ("confCounts", "confidence", confidences)):
        counts = Counter(c.get(attr) for c in cards)
        check(field, latest.get(field), {k: counts[k] for k in keys})
    fresh = Counter(c.get("priority") for c in cards if c.get("isNew") is True)
    check("newCounts", latest.get("newCounts"), {"P0": fresh["P0"], "P1": fresh["P1"], "total": sum(fresh.values())})

    now = datetime.fromisoformat(latest["generatedAt"])
    keys = [events.RANSOM_LEAK, events.UNVERIFIED, *(g["kpiKey"] for g in latest["watchlistMeta"])]
    check("kpiWindowDays", latest.get("kpiWindowDays"), events.WINDOW_DAYS)
    # 共用 §6.8 的併件規則，獨立核對日期軸與每天的件數，不呼叫待驗的 trend 或 count。
    today = dates.to_taipei(now).date()
    days = [(today - timedelta(days=n)).isoformat() for n in reversed(range(events.WINDOW_DAYS))]
    daily = Counter(events.incidents(hist["events"], now))
    series = {k: [daily[k, day] for day in days] for k in keys}
    check("trend", latest.get("trend"), {"days": days, "series": series})
    check("kpis", latest.get("kpis"), {k: sum(values) for k, values in series.items()})

    check("runsSummary", latest.get("runsSummary"), history.runs_summary(hist))
    for n, run in enumerate(hist["runs"][:-1]):
        if not _valid_run(run):
            errors.append(f"runs[{n}]")
    last = hist["runs"][-1] if hist["runs"] else {}
    check("runs.ts", last.get("ts"), latest["generatedAt"])
    for field in ("prioCounts", "confCounts", "newCounts", "kpis"):
        check("runs." + field, last.get(field), latest.get(field))
    health = latest["health"]
    ok = sum(h["status"] in ("ok", "derived") and not h.get("staleDays") for h in health)
    check("generatedAt", status.get("generatedAt"), latest["generatedAt"])
    check("sourcesOk", status.get("sourcesOk"), ok)
    check("sourcesTotal", status.get("sourcesTotal"), len(health))
    check("runs.ok", last.get("ok"), ok)
    check("runs.total", last.get("total"), len(health))
    return errors
