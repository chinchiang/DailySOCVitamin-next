"""逐輪列出來源的健康列(M4 第 19 張;只讀 git 歷史、不連網、不動工作樹;只用標準函式庫)。

寫線上證據(連續幾輪、失敗輪數、換標頭有沒有用)之前先跑它,不要每次臨時寫掃描腳本。
只讀目前簽出分支(`HEAD`)的歷史:功能分支上看不到它分出去之後的資料提交。要看線上資料,在 `origin/main` 的 worktree 跑
(例:`git worktree add --detach <暫存目錄> origin/main`,在那裡執行,用完 `git worktree remove`)。

用法(在本庫根目錄執行):
    python3 -B tools/health_history.py [--since 日期] [--until 日期] [--all-fields] [--fingerprints] [--destinations] [--json] <來源鍵>…

`--since`、`--until` 原樣交給 `git log`(以提交時間篩選;例如 `2026-12-01` 或 `2026-12-01T09:00+08:00`)。
`--json` 改印一個 JSON 物件:`columns`、`rounds`(每輪每個來源一筆:`commit`、`time`、`source`,
以及 `fields`(各欄的值)或 `note`(列不出來時的說明))與 `summary`(`source`、`abnormal`、`rounds`、`okButEmpty`)。

`--fingerprints`(M4 第 17 張的 `state/source-diagnostics.json`,取同一個提交的版本):該來源那一行之後,每筆回 HTML 的
指紋一行 `	指紋	via	status	title	cfMitigated	ms`;這個提交沒有指紋檔時印 `	(這輪沒有指紋檔)`,讀不懂印
`	(讀不懂這輪的指紋檔)`;有指紋檔但該來源沒有指紋(這輪沒回 HTML)時不印。`--json` 時每筆多 `fingerprints`(清單;
沒有或讀不懂指紋檔時是 null)與 `fingerprintNote`(上面兩種說明之一,或 null)。

`--destinations`(M4 第 42 張,同一個檔的 `destinations`、`foreignLinks`、`destinationsChecked`):該來源那一行(與它的指紋)之後,
先一行 `	去向檢查	本輪抓取 N 次`(整輪的次數;有紀錄因超過上限沒留時加註筆數),再每筆去向一行
`	去向	via	重新導向次數	降到 http 或 -	經過的主機(以 > 相連)	每一跳的位址類別	最終網址`,
最後每筆外部連結一行 `	外部連結	協定	主機`(有寫埠時是 `主機:埠`)。這個提交沒有檔、或檔裡還沒有去向欄(較早的輪)時印 `	(這輪沒有去向紀錄)`,
讀不懂印 `	(讀不懂這輪的去向紀錄)`。`--json` 時每筆多 `destinations`、`foreignLinks`(清單;沒有或讀不懂時是 null)、
`destinationsChecked`、`destinationsTruncated` 與 `destinationNote`。

結束碼: 0 完成(有讀不懂的輪也照樣完成,該輪標明);2 用法錯誤或讀不了 git 歷史(不在 git 儲存庫裡);
3 指定的來源在範圍內一輪都沒有列(來源鍵打錯,或範圍內沒有資料提交),stderr 寫出是哪些鍵。

每一個動到 `docs/data/latest.json` 的提交算一輪,由舊到新;每輪每個來源一行,欄位以 tab 分隔:
提交、時間(臺北)、來源鍵,接著是健康列的欄(預設 `DEFAULT_COLUMNS`)。值是 `None` 時印 `-`。
欄名取自 `collector.source_contract.Health.to_dict()`(健康列的單一來源),不另寫一份;`--all-fields` 印它的全部欄。
不能照常列出的輪,第 4 欄起改印說明:`(沒有健康表)`、`(讀不懂這一版的 latest.json)`、`(這一版沒有 latest.json)`
(後兩者時間印 `-`;沒有時區的 `generatedAt` 也算讀不懂)、`(無此列)`。

明細之後空一行、印「彙總」,每個來源一行:`<來源鍵>	不正常 N/M 輪	ok 但 0 筆 K 輪`。
M 只算有這個來源那一列的輪;`ok` 與 `derived` 以外的狀態及逾期的 ok 算不正常;「ok 但 0 筆」另計(對方沒發布,或全被濾掉)。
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
FINGERPRINTS = "state/source-diagnostics.json"
FINGERPRINT_COLUMNS = ("via", "status", "title", "cfMitigated", "ms")
DEFAULT_COLUMNS = ("status", "http", "ms", "items", "raw", "degraded", "error")
NORMAL = ("ok", "derived")


def health_columns():
    """健康列的全部欄名,照 `Health.to_dict()` 的順序。"""
    return list(sc.Health(key="", tier="", name_zh="", name_en="", status="").to_dict())


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def rounds(cwd, since=None, until=None):
    """`[(短提交, latest.json 的內容)]`,由舊到新;`since`/`until` 原樣交給 `git log`。
    刪掉 latest.json 的提交也在 `git log -- 路徑` 裡:內容是 None。"""
    window = [*([f"--since={since}"] if since else []), *([f"--until={until}"] if until else [])]  # 值以 - 開頭也不會被當成選項
    commits = git(cwd, "log", "--reverse", "--format=%h", "--abbrev=7", *window, "--", LATEST).split()
    return [(h, show_if_present(cwd, h, LATEST)) for h in commits]


def show_if_present(cwd, commit, path):
    """該提交裡 `path` 的內容;那個提交沒有這個檔時是 None。"""
    done = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=cwd, capture_output=True, text=True)
    return done.stdout if done.returncode == 0 else None


def fingerprints_by_source(text):
    """指紋檔 → `({來源鍵: [指紋…]}, 說明)`;沒有檔或讀不懂時字典是 None,說明寫原因。"""
    if text is None:
        return None, "這輪沒有指紋檔"
    try:
        marks = json.loads(text)["htmlResponses"]
        grouped = {}
        for mark in marks:
            if isinstance(mark, dict) and mark.get("source"):               # 缺來源鍵的那一筆略過,不拖累同一輪的其他筆
                grouped.setdefault(mark["source"], []).append(mark)
        return grouped, None
    except (ValueError, KeyError, TypeError):
        return None, "讀不懂這輪的指紋檔"


def destinations_by_source(text):
    """診斷檔 → `({"checked", "truncated", "routes": {來源鍵: […]}, "links": {來源鍵: […]}}, 說明)`;
    沒有檔、檔裡沒有去向欄(較早的輪)或讀不懂時前者是 None,說明寫原因。"""
    if text is None:
        return None, "這輪沒有去向紀錄"
    try:
        data = json.loads(text)
        if "destinations" not in data:
            return None, "這輪沒有去向紀錄"
        checked, truncated = data["destinationsChecked"], data.get("destinationsTruncated", 0)
        if type(checked) is not int or type(truncated) is not int:
            raise TypeError
        routes, links = {}, {}
        for mark in data["destinations"]:
            mark = {**mark, "hosts": [str(h) for h in mark["hosts"]], "peers": [str(c) for c in mark["peers"]]}
            routes.setdefault(mark["source"], []).append(mark)
        for mark in data.get("foreignLinks", []):
            links.setdefault(mark["source"], []).append(mark)
        return {"checked": checked, "truncated": truncated, "routes": routes, "links": links}, None
    except (ValueError, KeyError, TypeError):
        return None, "讀不懂這輪的去向紀錄"


def destination_lines(rec):
    if rec["destinationNote"]:
        return [f"\t({rec['destinationNote']})"]
    cut = rec["destinationsTruncated"]
    lines = [f"\t去向檢查\t本輪抓取 {rec['destinationsChecked']} 次" + (f"(另有 {cut} 筆去向紀錄因超過上限未留)" if cut else "")]
    for mark in rec["destinations"]:
        lines.append("\t去向\t" + "\t".join([cell(mark.get("via")), cell(mark.get("redirects")),
                                            "降到 http" if mark.get("downgraded") else "-",
                                            " > ".join(mark["hosts"]), ",".join(mark["peers"]), cell(mark.get("final"))]))
    for mark in rec["foreignLinks"]:
        port = f":{mark['port']}" if mark.get("port") is not None else ""
        lines.append(f"\t外部連結\t{cell(mark.get('scheme'))}\t{cell(mark.get('host'))}{port}")
    return lines


def taipei(text):
    return dates.to_taipei(datetime.fromisoformat(text)).strftime("%Y-%m-%d %H:%M")


def cell(value):
    return "-" if value is None else str(value)


def records(commit, text, keys, columns):
    """這一輪每個來源一筆 `{commit, time, source, fields, note, health}`;列不出來時 `fields` 是 None、`note` 寫原因。
    `health` 是該來源的健康列(彙總用,不輸出)。"""
    def record(key, when, fields=None, note=None, health=None):
        return {"commit": commit, "time": when, "source": key, "fields": fields, "note": note, "health": health}
    if text is None:
        return [record(key, None, note="這一版沒有 latest.json") for key in keys]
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


def fingerprint_lines(rec):
    if rec["fingerprintNote"]:
        return [f"\t({rec['fingerprintNote']})"]
    return ["\t指紋\t" + "\t".join(cell(mark.get(c)) for c in FINGERPRINT_COLUMNS) for mark in rec["fingerprints"]]


def text_line(rec, columns):
    head = f"{rec['commit']}\t{rec['time'] or '-'}\t{rec['source']}\t"
    return head + ("\t".join(cell(rec["fields"][c]) for c in columns) if rec["fields"] is not None else f"({rec['note']})")


def summary(key, seen):
    """`seen`:這個來源有列的那幾輪的健康列。"""
    def abnormal(row):
        days = row.get("staleDays")
        return row.get("status") not in NORMAL or (row.get("status") == "ok" and type(days) is int and days > 0)
    return {"source": key, "abnormal": sum(abnormal(r) for r in seen), "rounds": len(seen),
            "okButEmpty": sum(r.get("status") == "ok" and r.get("items") == 0 for r in seen)}


def summary_line(s):
    return f"{s['source']}\t不正常 {s['abnormal']}/{s['rounds']} 輪\tok 但 0 筆 {s['okButEmpty']} 輪"


def parse_args(argv):
    parser = argparse.ArgumentParser(description="逐輪列出來源的健康列(只讀 git 歷史)")
    parser.add_argument("keys", nargs="+", metavar="來源鍵")
    parser.add_argument("--all-fields", action="store_true", help="印健康列的全部欄(預設只印常用的 7 欄)")
    parser.add_argument("--since", help="原樣交給 git log --since")
    parser.add_argument("--until", help="原樣交給 git log --until")
    parser.add_argument("--fingerprints", action="store_true", help="一併列出同一個提交的 HTML 指紋(state/source-diagnostics.json)")
    parser.add_argument("--destinations", action="store_true", help="一併列出同一個提交的抓取去向紀錄(state/source-diagnostics.json)")
    parser.add_argument("--json", action="store_true", help="印 JSON(給程式讀)")
    return parser.parse_args(argv)


def main(argv=None, *, cwd=None, stdout=sys.stdout, stderr=sys.stderr):
    try:
        with contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(stdout):   # argparse 寫的是 sys.stderr/stdout
            args = parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as exc:
        return 2 if exc.code else 0                               # --help 是 0
    cwd = Path(cwd or Path.cwd())
    available = health_columns()
    columns = available if args.all_fields else list(DEFAULT_COLUMNS)       # 都是 to_dict 的鍵(測試鎖住,改名會紅)
    try:
        history = rounds(cwd, args.since, args.until)
    except (subprocess.CalledProcessError, OSError):
        print(f"讀不了 git 歷史:{cwd}", file=stderr)
        return 2
    recs = []
    for commit, text in history:
        found = records(commit, text, args.keys, columns)
        diagnostics = show_if_present(cwd, commit, FINGERPRINTS) if args.fingerprints or args.destinations else None
        if args.fingerprints:
            grouped, note = fingerprints_by_source(diagnostics)
            for rec in found:
                rec["fingerprints"] = None if grouped is None else grouped.get(rec["source"], [])
                rec["fingerprintNote"] = note
        if args.destinations:
            went, note = destinations_by_source(diagnostics)
            for rec in found:
                rec["destinations"] = None if went is None else went["routes"].get(rec["source"], [])
                rec["foreignLinks"] = None if went is None else went["links"].get(rec["source"], [])
                rec["destinationsChecked"] = None if went is None else went["checked"]
                rec["destinationsTruncated"] = None if went is None else went["truncated"]
                rec["destinationNote"] = note
        recs.extend(found)
    totals = [summary(key, [r["health"] for r in recs if r["source"] == key and r["health"] is not None])
              for key in args.keys]
    if args.json:
        rounds_out = [{k: v for k, v in r.items() if k != "health"} for r in recs]
        # 印到 stdout;用 dumps 而非 dump:寫檔只經 write_gate(tests/test_write_gate.py 的單一出口檢查會擋 .dump())
        print(json.dumps({"columns": columns, "rounds": rounds_out, "summary": totals}, ensure_ascii=False, indent=1),
              file=stdout)
    else:
        print("\t".join(["提交", "時間(臺北)", "來源", *columns]), file=stdout)
        for rec in recs:
            print(text_line(rec, columns), file=stdout)
            for line in fingerprint_lines(rec) if args.fingerprints else ():
                print(line, file=stdout)
            for line in destination_lines(rec) if args.destinations else ():
                print(line, file=stdout)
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
    try:
        sys.exit(main())
    except BrokenPipeError:                                       # 接到 `| head` 等提早關閉的管線:安靜結束
        sys.stderr.close()
        sys.exit(0)
