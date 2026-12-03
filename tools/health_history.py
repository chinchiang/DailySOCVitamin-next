"""逐輪列出來源的健康列(M4 第 19 張;只讀 git 歷史、不連網、不動工作樹;只用標準函式庫)。

寫線上證據(連續幾輪、失敗輪數、換標頭有沒有用)之前先跑它,不要每次臨時寫掃描腳本。

用法(在本庫根目錄執行):
    python3 -B tools/health_history.py [--since 日期] [--until 日期] [--all-fields] [--json] <來源鍵>…

`--since`、`--until` 原樣交給 `git log`(以提交時間篩選;例如 `2026-12-01` 或 `2026-12-01T09:00+08:00`)。
`--json` 改印一個 JSON 物件:`columns`、`rounds`(每輪每個來源一筆:`commit`、`time`、`source`,
以及 `fields`(各欄的值)或 `note`(列不出來時的說明))與 `summary`(`source`、`abnormal`、`rounds`、`okButEmpty`)。

結束碼: 0 完成(有讀不懂的輪也照樣完成,該輪標明);2 用法錯誤或讀不了 git 歷史(不在 git 儲存庫裡);
3 指定的來源在範圍內一輪都沒有列(來源鍵打錯,或範圍內沒有資料提交),stderr 寫出是哪些鍵。

每一個動到 `docs/data/latest.json` 的提交算一輪,由舊到新;每輪每個來源一行,欄位以 tab 分隔:
提交、時間(臺北)、來源鍵,接著是健康列的欄(預設 `DEFAULT_COLUMNS`)。值是 `None` 時印 `-`。
欄名取自 `collector.source_contract.Health.to_dict()`(健康列的單一來源),不另寫一份;`--all-fields` 印它的全部欄。
不能照常列出的輪,第 4 欄起改印說明:`(沒有健康表)`、`(讀不懂這一版的 latest.json)`(時間印 `-`)、`(無此列)`。

明細之後空一行、印「彙總」,每個來源一行:`<來源鍵>	不正常 N/M 輪	ok 但 0 筆 K 輪`。
M 只算有這個來源那一列的輪;`ok` 與 `derived` 以外的狀態算不正常;「ok 但 0 筆」另計(對方沒發布,或全被濾掉)。
"""
import argparse
import contextlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import dates, source_contract as sc  # noqa: E402

LATEST = "docs/data/latest.json"
DEFAULT_COLUMNS = ("status", "http", "ms", "items", "raw", "degraded", "error")
NORMAL = ("ok", "derived")


def health_columns():
    """健康列的全部欄名,照 `Health.to_dict()` 的順序。"""
    return list(sc.Health(key="", tier="", name_zh="", name_en="", status="").to_dict())


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def rounds(cwd, since=None, until=None):
    """`[(短提交, latest.json 的內容)]`,由舊到新;`since`/`until` 原樣交給 `git log`。"""
    window = [*(["--since", since] if since else []), *(["--until", until] if until else [])]
    commits = git(cwd, "log", "--reverse", "--format=%h", "--abbrev=7", *window, "--", LATEST).split()
    return [(h, git(cwd, "show", f"{h}:{LATEST}")) for h in commits]


def taipei(text):
    return dates.to_taipei(datetime.fromisoformat(text)).strftime("%Y-%m-%d %H:%M")


def cell(value):
    return "-" if value is None else str(value)


def records(commit, text, keys, columns):
    """這一輪每個來源一筆 `{commit, time, source, fields, note, health}`;列不出來時 `fields` 是 None、`note` 寫原因。
    `health` 是該來源的健康列(彙總用,不輸出)。"""
    def record(key, when, fields=None, note=None, health=None):
        return {"commit": commit, "time": when, "source": key, "fields": fields, "note": note, "health": health}
    try:
        data = json.loads(text)
        when = taipei(data["generatedAt"])
    except (ValueError, KeyError, TypeError):
        return [record(key, None, note="讀不懂這一版的 latest.json") for key in keys]
    if not isinstance(data.get("health"), list):
        return [record(key, when, note="沒有健康表") for key in keys]
    rows = {r.get("key"): r for r in data["health"] if isinstance(r, dict)}
    return [record(key, when, fields={c: rows[key].get(c) for c in columns}, health=rows[key]) if key in rows
            else record(key, when, note="無此列") for key in keys]


def text_line(rec, columns):
    head = f"{rec['commit']}\t{rec['time'] or '-'}\t{rec['source']}\t"
    return head + ("\t".join(cell(rec["fields"][c]) for c in columns) if rec["fields"] is not None else f"({rec['note']})")


def summary(key, seen):
    """`seen`:這個來源有列的那幾輪的健康列。"""
    return {"source": key, "abnormal": sum(r.get("status") not in NORMAL for r in seen), "rounds": len(seen),
            "okButEmpty": sum(r.get("status") == "ok" and r.get("items") == 0 for r in seen)}


def summary_line(s):
    return f"{s['source']}\t不正常 {s['abnormal']}/{s['rounds']} 輪\tok 但 0 筆 {s['okButEmpty']} 輪"


def parse_args(argv):
    parser = argparse.ArgumentParser(description="逐輪列出來源的健康列(只讀 git 歷史)")
    parser.add_argument("keys", nargs="+", metavar="來源鍵")
    parser.add_argument("--all-fields", action="store_true", help="印健康列的全部欄(預設只印常用的 7 欄)")
    parser.add_argument("--since", help="原樣交給 git log --since")
    parser.add_argument("--until", help="原樣交給 git log --until")
    parser.add_argument("--json", action="store_true", help="印 JSON(給程式讀)")
    return parser.parse_args(argv)


def main(argv=None, *, cwd=None, stdout=sys.stdout, stderr=sys.stderr):
    try:
        with contextlib.redirect_stderr(stderr):                  # argparse 的用法訊息寫到 sys.stderr
            args = parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as exc:
        return 2 if exc.code else 0                               # --help 是 0
    cwd = Path(cwd or Path.cwd())
    available = health_columns()
    columns = available if args.all_fields else [c for c in DEFAULT_COLUMNS if c in available]
    try:
        history = rounds(cwd, args.since, args.until)
    except (subprocess.CalledProcessError, OSError):
        print(f"讀不了 git 歷史:{cwd}", file=stderr)
        return 2
    recs = [rec for commit, text in history for rec in records(commit, text, args.keys, columns)]
    totals = [summary(key, [r["health"] for r in recs if r["source"] == key and r["health"] is not None])
              for key in args.keys]
    if args.json:
        rounds_out = [{k: v for k, v in r.items() if k != "health"} for r in recs]
        json.dump({"columns": columns, "rounds": rounds_out, "summary": totals}, stdout, ensure_ascii=False, indent=1)
        stdout.write("\n")
    else:
        print("\t".join(["提交", "時間(臺北)", "來源", *columns]), file=stdout)
        for rec in recs:
            print(text_line(rec, columns), file=stdout)
        print("", file=stdout)
        print("彙總", file=stdout)
        for s in totals:
            print(summary_line(s), file=stdout)
    missing = [s["source"] for s in totals if s["rounds"] == 0]
    if missing:
        print(f"範圍內一輪都沒有這些來源的列(來源鍵打錯了?):{'、'.join(missing)}", file=stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
