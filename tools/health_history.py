"""逐輪列出來源的健康列(M4 第 19 張;只讀 git 歷史、不連網、不動工作樹;只用標準函式庫)。

寫線上證據(連續幾輪、失敗輪數、換標頭有沒有用)之前先跑它,不要每次臨時寫掃描腳本。

用法(在本庫根目錄執行):
    python3 -B tools/health_history.py [--all-fields] <來源鍵>…

每一個動到 `docs/data/latest.json` 的提交算一輪,由舊到新;每輪每個來源一行,欄位以 tab 分隔:
提交、時間(臺北)、來源鍵,接著是健康列的欄(預設 `DEFAULT_COLUMNS`)。值是 `None` 時印 `-`。
欄名取自 `collector.source_contract.Health.to_dict()`(健康列的單一來源),不另寫一份;`--all-fields` 印它的全部欄。
不能照常列出的輪,第 4 欄起改印說明:`(沒有健康表)`、`(讀不懂這一版的 latest.json)`(時間印 `-`)、`(無此列)`。

明細之後空一行、印「彙總」,每個來源一行:`<來源鍵>	不正常 N/M 輪	ok 但 0 筆 K 輪`。
M 只算有這個來源那一列的輪;`ok` 與 `derived` 以外的狀態算不正常;「ok 但 0 筆」另計(對方沒發布,或全被濾掉)。
"""
import argparse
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


def rounds(cwd):
    """`[(短提交, latest.json 的內容)]`,由舊到新。"""
    commits = git(cwd, "log", "--reverse", "--format=%h", "--abbrev=7", "--", LATEST).split()
    return [(h, git(cwd, "show", f"{h}:{LATEST}")) for h in commits]


def taipei(text):
    return dates.to_taipei(datetime.fromisoformat(text)).strftime("%Y-%m-%d %H:%M")


def cell(value):
    return "-" if value is None else str(value)


def lines(commit, text, keys, columns):
    """這一輪每個來源的 `(該來源的健康列或 None, 已用 tab 串好的一行)`;列不出來的輪,健康列是 None。"""
    try:
        data = json.loads(text)
        when = taipei(data["generatedAt"])
    except (ValueError, KeyError, TypeError):
        return [(None, f"{commit}\t-\t{key}\t(讀不懂這一版的 latest.json)") for key in keys]
    if not isinstance(data.get("health"), list):
        return [(None, f"{commit}\t{when}\t{key}\t(沒有健康表)") for key in keys]
    rows = {r.get("key"): r for r in data["health"] if isinstance(r, dict)}
    return [(rows.get(key), f"{commit}\t{when}\t{key}\t"
             + ("\t".join(cell(rows[key].get(c)) for c in columns) if key in rows else "(無此列)"))
            for key in keys]


def summary(key, seen):
    """`seen`:這個來源有列的那幾輪的健康列。"""
    abnormal = sum(r.get("status") not in NORMAL for r in seen)
    empty = sum(r.get("status") == "ok" and r.get("items") == 0 for r in seen)
    return f"{key}\t不正常 {abnormal}/{len(seen)} 輪\tok 但 0 筆 {empty} 輪"


def parse_args(argv):
    parser = argparse.ArgumentParser(description="逐輪列出來源的健康列(只讀 git 歷史)")
    parser.add_argument("keys", nargs="+", metavar="來源鍵")
    parser.add_argument("--all-fields", action="store_true", help="印健康列的全部欄(預設只印常用的 7 欄)")
    return parser.parse_args(argv)


def main(argv=None, *, cwd=None, stdout=sys.stdout, stderr=sys.stderr):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    cwd = Path(cwd or Path.cwd())
    available = health_columns()
    columns = available if args.all_fields else [c for c in DEFAULT_COLUMNS if c in available]
    print("\t".join(["提交", "時間(臺北)", "來源", *columns]), file=stdout)
    seen = {key: [] for key in args.keys}
    for commit, text in rounds(cwd):
        for key, (health, line) in zip(args.keys, lines(commit, text, args.keys, columns)):
            print(line, file=stdout)
            if health is not None:
                seen[key].append(health)
    print("", file=stdout)
    print("彙總", file=stdout)
    for key in args.keys:
        print(summary(key, seen[key]), file=stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
