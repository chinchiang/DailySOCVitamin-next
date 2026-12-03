"""逐輪列出來源的健康列(M4 第 19 張;只讀 git 歷史、不連網、不動工作樹;只用標準函式庫)。

寫線上證據(連續幾輪、失敗輪數、換標頭有沒有用)之前先跑它,不要每次臨時寫掃描腳本。

用法(在本庫根目錄執行):
    python3 -B tools/health_history.py <來源鍵>…

每一個動到 `docs/data/latest.json` 的提交算一輪,由舊到新;每輪每個來源一行,欄位以 tab 分隔:
提交、時間(臺北)、來源鍵,接著是健康列的欄(預設 `DEFAULT_COLUMNS`)。值是 `None` 時印 `-`。
欄名取自 `collector.source_contract.Health.to_dict()`(健康列的單一來源),不另寫一份。
"""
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


def main(argv=None, *, cwd=None, stdout=sys.stdout, stderr=sys.stderr):
    keys = list(sys.argv[1:] if argv is None else argv)
    cwd = Path(cwd or Path.cwd())
    columns = [c for c in DEFAULT_COLUMNS if c in health_columns()]
    print("\t".join(["提交", "時間(臺北)", "來源", *columns]), file=stdout)
    for commit, text in rounds(cwd):
        data = json.loads(text)
        rows = {r.get("key"): r for r in data.get("health", [])}
        for key in keys:
            if key in rows:
                print("\t".join([commit, taipei(data["generatedAt"]), key, *(cell(rows[key].get(c)) for c in columns)]),
                      file=stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
