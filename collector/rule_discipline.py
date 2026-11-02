"""規則變更紀律檢查(SPEC §6.13、AC-C08、INV-71;只用標準函式庫)。

黃金檔版本紀律:相對基準分支,黃金檔內容(扣除 `rulesVersion`)有改動就必須遞增版本;
反之遞增版本也必須有內容變更(空遞增)。版本字串是 `YYYY-MM-DD` 加可選字母,字串比較即版本順序
(`2026-11-02` < `2026-11-02a` < `2026-11-02b` < `2026-11-03`)。

用法(在儲存庫根目錄執行):
    python3 -B -m collector.rule_discipline golden --base-ref origin/main [--golden tests/golden/rules-table.json]
結束碼: 0 通過; 1 有問題(逐行印在標準輸出); 2 用法錯誤、新版黃金檔不存在,或基準參照不存在。
基準參照裡沒有黃金檔視為「首次加入」,只檢查新版的版本格式。
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_GOLDEN = "tests/golden/rules-table.json"
_VERSION = re.compile(r"\d{4}-\d{2}-\d{2}[a-z]?")


def valid_version(text):
    """與 `rules_table.valid_version` 同義(本檔刻意不匯入它,讓檢查在任何舊版樹上都能獨立執行)。"""
    if not isinstance(text, str) or not _VERSION.fullmatch(text):
        return False
    import datetime
    try:
        datetime.date.fromisoformat(text[:10])
    except ValueError:
        return False
    return True


def _load(text, who):
    try:
        data = json.loads(text)
    except ValueError as exc:
        return None, [f"{who}黃金檔不是合法的 JSON:{exc}"]
    if not isinstance(data, dict):
        return None, [f"{who}黃金檔的頂層不是物件"]
    return data, []


def _content(data):
    return {key: value for key, value in data.items() if key != "rulesVersion"}


def version_problems(base_text, head_text):
    """基準黃金檔文字(沒有則 `None`)與新版黃金檔文字 → 問題清單(空表示通過)。"""
    head, problems = _load(head_text, "新版")
    if head is None:
        return problems
    if "rulesVersion" not in head:
        return ["新版黃金檔缺少 rulesVersion(格式 YYYY-MM-DD 加可選字母)"]
    new = head["rulesVersion"]
    if not valid_version(new):
        return [f"新版黃金檔的 rulesVersion {new!r} 格式不合法(需 YYYY-MM-DD 加可選字母)"]
    if base_text is None:
        return []                                                       # 首次加入:沒有可比較的基準
    base, problems = _load(base_text, "基準")
    if base is None:
        return problems
    old = base.get("rulesVersion")
    if not valid_version(old):
        return [f"基準黃金檔的 rulesVersion {old!r} 格式不合法,無法比較"]
    changed = _content(base) != _content(head)
    if changed and new == old:
        return [f"黃金檔內容有改動,但 rulesVersion 未遞增(仍是 {old})"]
    if changed and new < old:
        return [f"黃金檔內容有改動,但 rulesVersion 倒退(基準 {old} → 新版 {new})"]
    if not changed and new != old:
        return [f"空遞增:黃金檔內容沒有改動,但 rulesVersion 由 {old} 變成 {new}"]
    return []


def _git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m collector.rule_discipline", description="規則變更紀律檢查")
    sub = parser.add_subparsers(dest="command", required=True)
    golden = sub.add_parser("golden", help="黃金檔版本紀律(AC-C08)")
    golden.add_argument("--base-ref", required=True, help="基準 git 參照(例如 origin/main)")
    golden.add_argument("--golden", default=DEFAULT_GOLDEN, help="黃金檔路徑(相對於目前目錄)")
    args = parser.parse_args(argv)

    head_path = Path(args.golden)
    if not head_path.is_file():
        print(f"找不到新版黃金檔 {args.golden}", file=sys.stderr)
        return 2
    if _git("rev-parse", "--verify", "--quiet", f"{args.base_ref}^{{commit}}").returncode != 0:
        print(f"基準參照 {args.base_ref!r} 不存在(持續整合要先 fetch,或檢查名稱)", file=sys.stderr)
        return 2
    shown = _git("show", f"{args.base_ref}:./{args.golden}")
    base_text = shown.stdout if shown.returncode == 0 else None          # 參照裡沒有黃金檔 = 首次加入
    problems = version_problems(base_text, head_path.read_text(encoding="utf-8"))
    if problems:
        print("黃金檔版本紀律檢查失敗:")
        for problem in problems:
            print(f"- {problem}")
        return 1
    print("黃金檔版本紀律檢查通過")
    return 0


if __name__ == "__main__":
    sys.exit(main())
