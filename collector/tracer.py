"""追蹤彈(M1 第 06 張):`cisa_kev` 從收集到 `latest.json`(SPEC §5.3、§5.4;只用標準函式庫)。

手動命令(排程與自動提交在第 23、24 張):

    python3 -m collector.tracer [--out docs/data/latest.json]

流程:來源外殼收集 `cisa_kev` → 規則表判定 → 組成 `latest.json` → 經唯一寫檔出口(`write_gate`)寫出。
來源記 `error` 時**不覆寫**既有的 `latest.json`(保留上一份好的資料),結束碼為 1。
`latest.json` 目前只含這個切片支援的頂層欄位;`kpis`、`trend`、`newCounts`、`runsSummary` 等
由第 20 張(管線組裝)補齊,這裡不假裝完整。
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from collector import cisa_kev, dates, http_fetch, rules_table, source_contract as sc, write_gate

SCHEMA_VERSION = 1
TIMEZONE = "Asia/Taipei"
PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
DEFAULT_OUT = "docs/data/latest.json"


def _sort_key(item):
    return (PRIORITY_ORDER.get(item.get("priority"), 9), _neg_date(item.get("date")), item.get("id", ""))


def _neg_date(value):
    d = dates.parse_date(value, now=datetime(2100, 1, 1, tzinfo=timezone.utc))
    return -d.timestamp() if d else 0.0


def build_latest(run, items, now):
    """組成 `latest.json` 的內容(尚未遮蔽;遮蔽在寫檔出口)。"""
    ordered = sorted(items, key=_sort_key)
    counts = {p: 0 for p in PRIORITY_ORDER}
    for item in ordered:
        counts[item["priority"]] += 1
    kev = run.health.get("cisa_kev")
    return {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": dates.to_taipei(now).isoformat(timespec="seconds"),
        "timezone": TIMEZONE,
        "rulesVersion": rules_table.RULES_VERSION,
        "kevCatalogTotal": kev.raw if kev and kev.raw is not None else 0,
        "prioCounts": counts,
        "items": ordered,
        "health": [h.to_dict() for h in run.health.values()],
    }


def run_kev(fetch, now):
    """收集 `cisa_kev`。回傳 `(run, items)`。"""
    run = sc.Run()
    items = run.collect(cisa_kev.SPEC, lambda ctx: cisa_kev.collect(ctx, fetch, now))
    return run, items


def real_fetch(url):
    return http_fetch.fetch(url, expect="json", timeout=30, retries=2, browser_retry=True)


def main(argv=None, *, fetch=real_fetch, now=None, stdout=sys.stdout, stderr=sys.stderr):
    parser = argparse.ArgumentParser(description="收集 CISA KEV 並產生 latest.json(追蹤彈)")
    parser.add_argument("--out", default=DEFAULT_OUT, help="輸出路徑(預設 docs/data/latest.json)")
    args = parser.parse_args(argv)
    now = now or datetime.now(timezone.utc)
    run, items = run_kev(fetch, now)
    health = run.health["cisa_kev"]
    if health.status != "ok":
        print(f"cisa_kev 失敗({health.status}):{health.error};未覆寫 {args.out}", file=stderr)
        return 1
    report = write_gate.write_public_json(Path(args.out), build_latest(run, items, now))
    if report.dropped:
        print(f"警告:{report.dropped} 個項目因遮蔽失敗被丟棄", file=stderr)
        return 1
    print(f"已寫出 {args.out}:{len(items)} 筆(目錄共 {health.raw} 筆),備註:{'; '.join(health.notes) or '無'}", file=stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
