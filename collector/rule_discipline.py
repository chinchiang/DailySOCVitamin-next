"""規則變更紀律檢查(SPEC §6.13、AC-C08、INV-71;只用標準函式庫)。

黃金檔版本紀律:相對基準分支,黃金檔內容(扣除 `rulesVersion`)有改動就必須遞增版本;
反之遞增版本也必須有內容變更(空遞增)。版本字串是 `YYYY-MM-DD` 加可選字母,字串比較即版本順序
(`2026-11-02` < `2026-11-02a` < `2026-11-02b` < `2026-11-03`)。

用法(在儲存庫根目錄執行):
    python3 -B -m collector.rule_discipline golden --base-ref origin/main [--golden tests/golden/rules-table.json]
    python3 -B -m collector.rule_discipline body --event "$GITHUB_EVENT_PATH" --base-ref origin/main
結束碼: 0 通過(或不適用); 1 有問題(逐行印在標準輸出); 2 用法錯誤、檔案不存在(事件檔或說明內文檔)、事件檔不是拉取請求事件,或基準參照不存在。
基準參照裡沒有黃金檔視為「首次加入」,只檢查新版的版本格式。

說明內文檢查(`body`)只在改動判定層檔案(`JUDGMENT_FILES`)時適用:說明內文要有「變更內容」「還原方式」
「連帶影響的項目」三節,並附一行 `回放差異筆數:N`(N 等於 `collector.replay` 固定輸入回放的實際輸出;基準版無法比對時寫
`回放差異筆數:無法比對`)與一行 `KPI 差異:N`(N 等於封存回放的 KPI 差異鍵數,封存取自基準參照的 `docs/data/archive/`;
無法比對時寫 `KPI 差異:無法比對`;M2 第 20 張)。說明內文在持續整合取自事件內容檔(`--event`),本機開 PR 前取自說明內文檔
(`--body-file`),兩者跑同一套真實回放;不經過 API、也不經過 shell 表達式,所以不需要任何權限且沒有指令注入的風險。
"""
import argparse
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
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


# 判定層相關檔案(§6.13 的適用範圍):改動它們的拉取請求,說明內文要附變更內容、還原方式、連帶影響與回放差異筆數
JUDGMENT_FILES = frozenset({
    "collector/rules_table.py", "collector/admiralty.py", "collector/priority.py", "collector/sop.py",
    "collector/assessment.py", "collector/confirmations.py", "collector/judgment.py", "collector/claims.py",
    "collector/judge_chain.py", "collector/transition.py", "collector/events.py", "tests/golden/rules-table.json",
    "collector/watchlist.json", "collector/watchlist.py",       # 監控名單與比對邏輯(M2 第 09 張,決議 M2-Q5)
    "collector/kev_flags.py",                                   # KEV 勒索旗標翻轉(M2 第 11 張,決議 F2)
    "collector/dedupe.py",                                      # 跨來源去重(M2 第 12 張,決議 E3)
    # M2 第 23 張:回放會載入、改了就可能改變回放結果的底層模組(以實際載入清單找出,見 REPLAY_LOADED_EXEMPT)
    "collector/rejudge.py",                                     # 封存重判:封存回放逐筆呼叫 rejudge.record
    "collector/pii.py",                                         # mask_victim_name 就是宣稱 id 的鍵;事件標題的遮蔽
    "collector/dates.py",                                       # 日期解析決定項目進出各個時間窗
    "collector/ids.py",                                         # make_id:事件、去重、確認清單都以 id 比對
    "collector/source_ledger.py",                               # 來源可靠度的人工覆蓋進 Admiralty 評鑑
    # 回放量不到、但直接改變判定輸入(同 dedupe.py、kev_flags.py 的先例:三節照寫,兩行計數照實填)
    "collector/darkweb_cross.py",                               # 雙聚合器交叉決定 corroboration(M2 第 23 張)
    "collector/epss.py",                                        # EPSS 富化決定 R-EPSS-HIGH 的輸入(M4 第 06 張)
})
# 回放會載入、卻不必列入 JUDGMENT_FILES 的模組,及理由(M2 第 23 張)。`tests/test_pr_body_check.py` 實際執行回放的匯入,
# 要求載入的每個 collector 模組都在 JUDGMENT_FILES 或這張表;判定層多匯入一個模組時,要在兩者之一表態
REPLAY_LOADED_EXEMPT = {
    "collector/write_gate.py": "只因 confirmations 寫診斷檔而被載入;回放路徑不寫檔,它不參與判定",
    "collector/public_gate.py": "只因 write_gate 引用它的路徑樣式而被載入;它不參與判定",
}
SECTIONS = ("變更內容", "還原方式", "連帶影響的項目")
COUNT_PREFIX = "回放差異筆數"
KPI_PREFIX = "KPI 差異"
UNAVAILABLE_TEXT = "無法比對"
_HEADING = re.compile(r"#{1,6}[ \t]+(\S.*?)[ \t]*")
COUNT_COMMAND = "python3 -B -m collector.replay --base-ref origin/main"
KPI_COMMAND = "python3 -B -m collector.replay --archive docs/data/archive --base-ref origin/main"
# 封存取自基準參照(第 20 張決議 Q1);資料 PR 每天合併,本機與 CI 不同時多半是本機的 origin/main 舊了
KPI_HINT = "(封存取自基準參照:本機先 git fetch、分支跟上 origin/main 再重跑)"


def changed_judgment_files(paths):
    """變更檔案清單 → 其中屬於判定層的檔案(排序)。"""
    return sorted(path for path in set(paths) if path in JUDGMENT_FILES)


def _sections(body):
    """說明內文 → `{標題: 內容}`。標題是 1~6 個 `#` 開頭的行;程式碼區塊(```)裡的行一律是內容,不是標題。"""
    sections, current, in_fence = {}, None, False
    for line in body.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        elif not in_fence:
            heading = _HEADING.fullmatch(line)
            if heading:
                current = heading.group(1)
                sections.setdefault(current, "")
                continue
        if current is not None:
            sections[current] += line + "\n"
    return sections


def _content_without_count_lines(content):
    return "\n".join(line for line in content.splitlines() if not line.startswith((COUNT_PREFIX, KPI_PREFIX)))


def _actual_count(result):
    return UNAVAILABLE_TEXT if "unavailable" in result else str(result["count"])


def _actual_kpis(result):
    return UNAVAILABLE_TEXT if "unavailable" in result else str(len(result["kpis"]))


def _line_problems(text, prefix, label, actual, command, mismatch_hint=""):
    """說明內文裡 `prefix:N` 這一行(恰好一行、行首開始;N 是數字或「無法比對」)與實際值 `actual` 的核對。"""
    lines = [line for line in text.splitlines() if line.startswith(prefix)]
    if not lines:
        return [f"說明內文缺少 `{prefix}:N` 這一行(工具實際輸出 {actual};也可貼上 `{command}` 輸出的那一行)"]
    if len(lines) > 1:
        return [f"`{prefix}` 出現 {len(lines)} 行,必須恰好一行"]
    matched = re.fullmatch(prefix + r"[:：][ \t]*(\d+|" + UNAVAILABLE_TEXT + r")[ \t]*", lines[0])
    if not matched:
        return [f"`{prefix}` 這一行格式不合法:{lines[0]!r}(要寫成 {prefix}:數字 或 {prefix}:{UNAVAILABLE_TEXT})"]
    if matched.group(1) != actual:
        return [f"說明內文宣告的{label}是 {matched.group(1)},工具實際輸出 {actual}{mismatch_hint}"]
    return []


def body_problems(body, changed_files, get_replay, get_kpis):
    """拉取請求說明內文檢查(AC-C01、AC-C09)。沒改到判定層檔案就不適用(回傳空清單,也不執行回放)。

    `get_replay` 是不帶參數的函式,回傳 `replay.replay()`(固定輸入)的結果;`get_kpis` 回傳 `replay.replay_archive()`
    (封存)的結果,只取其中的 KPI 差異(M2 第 20 張)。兩者都只在適用時才各呼叫一次。"""
    if not changed_judgment_files(changed_files):
        return []
    text = body if isinstance(body, str) else ""
    problems = []
    sections = _sections(text)
    for name in SECTIONS:
        if name not in sections:
            problems.append(f"說明內文缺少「{name}」一節(標題要寫成 ## {name})")
        elif not _content_without_count_lines(sections[name]).strip():      # 緊接在最後一節下面的兩行筆數不算內容
            problems.append(f"「{name}」一節沒有內容")
    problems += _line_problems(text, COUNT_PREFIX, "回放差異筆數", _actual_count(get_replay()), COUNT_COMMAND)
    problems += _line_problems(text, KPI_PREFIX, " KPI 差異", _actual_kpis(get_kpis()), KPI_COMMAND, KPI_HINT)
    return problems


def _git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8")


def _ref_exists(ref):
    return _git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").returncode == 0


def _golden_command(args):
    head_path = Path(args.golden)
    if not head_path.is_file():
        print(f"找不到新版黃金檔 {args.golden}", file=sys.stderr)
        return 2
    if not _ref_exists(args.base_ref):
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


ARCHIVE_DIR = "docs/data/archive"


class ArchiveUnavailable(Exception):
    """基準參照的封存讀不了(沒有封存、月封存損毀)。必須明確失敗,不能默默當成沒有 KPI 差異。"""


def read_base_archive(repo, ref, dest):
    """git 參照 `ref` 的 `docs/data/archive/`(展開到 `dest`)→ 全部封存紀錄(`replay.read_archive` 的結果)。"""
    from collector import replay
    done = subprocess.run(["git", "-C", str(repo), "archive", "--format=tar", ref, ARCHIVE_DIR], capture_output=True)
    if done.returncode != 0:
        raise ArchiveUnavailable(f"基準參照 {ref} 沒有封存 {ARCHIVE_DIR}(先 fetch 再重跑,或檢查基準參照)")
    with tarfile.TarFile(fileobj=io.BytesIO(done.stdout)) as tar:      # 只讀取:展開基準參照的封存
        tar.extractall(dest, filter="data")
    try:
        return replay.read_archive(Path(dest) / ARCHIVE_DIR)
    except replay.ArchiveError as exc:
        raise ArchiveUnavailable(f"基準參照 {ref} 的封存讀不了:{exc}") from exc


class BodyUnavailable(Exception):
    """讀不到說明內文(檔案不存在、事件檔損毀或不是拉取請求事件);訊息說明原因。"""


def _read_body(args):
    """說明內文:`--body-file` 直接讀檔(本機開 PR 前用);`--event` 取 GitHub 事件內容的 pull_request.body(CI 用)。
    PR 沒寫說明時 GitHub 給 null,回傳 None(由 `body_problems` 判定缺漏)。讀不到時拋 `BodyUnavailable`。"""
    if args.body_file:
        try:
            return Path(args.body_file).read_text(encoding="utf-8")
        except OSError as exc:
            raise BodyUnavailable(f"讀不到說明內文檔 {args.body_file}:{exc}") from exc
    try:
        event = json.loads(Path(args.event).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BodyUnavailable(f"讀不到事件檔 {args.event}:{exc}") from exc
    pull_request = event.get("pull_request") if isinstance(event, dict) else None
    if not isinstance(pull_request, dict):
        raise BodyUnavailable("事件內容沒有 pull_request:這個檢查只用於拉取請求事件(工作流程步驟要加 if 守衛)")
    return pull_request.get("body")


def _body_command(args):
    try:
        body = _read_body(args)
    except BodyUnavailable as exc:
        print(exc, file=sys.stderr)
        return 2
    if not _ref_exists(args.base_ref):
        print(f"基準參照 {args.base_ref!r} 不存在(持續整合要先 fetch,或檢查名稱)", file=sys.stderr)
        return 2
    diff = _git("diff", "--name-only", "-z", f"{args.base_ref}...HEAD")        # -z:中文檔名不被引號轉義
    if diff.returncode != 0:
        print(f"無法列出 {args.base_ref}...HEAD 的變更檔案:{diff.stderr.strip()}", file=sys.stderr)
        return 2
    changed = [name for name in diff.stdout.split("\0") if name]
    head_root = Path.cwd()
    inputs = args.inputs or str(head_root / "tests" / "fixtures" / "replay_inputs.json")
    shown = {}
    with tempfile.TemporaryDirectory() as tmp:
        def get_replay():
            from collector import replay                # 延後匯入:只有適用時才需要,golden 子命令不依賴它
            result = replay.replay(inputs, replay.export_ref(head_root, args.base_ref, Path(tmp) / "fixed"), head_root)
            shown["count"] = replay.format_report(result).splitlines()[0]
            return result

        def get_kpis():
            # 封存取自基準參照(第 20 張決議 Q1):與基準版程式碼同一個參照,本機 fetch 之後與 CI 用的是同一份
            from collector import replay
            records = read_base_archive(head_root, args.base_ref, Path(tmp) / "archive")
            try:
                now = replay.latest_date(records)                # KPI 窗口:基準封存裡最新的項目日期
            except replay.ArchiveError as exc:
                raise ArchiveUnavailable(f"基準參照 {args.base_ref} 的封存沒有讀得到的項目日期,無法決定 KPI 窗口") from exc
            result = replay.replay_archive(records, replay.export_ref(head_root, args.base_ref, Path(tmp) / "archive-base"),
                                           head_root, now=now)
            shown["kpi"] = f"{KPI_PREFIX}:{_actual_kpis(result)}"
            return result

        try:
            problems = body_problems(body, changed, get_replay, get_kpis)
        except ArchiveUnavailable as exc:
            print(exc, file=sys.stderr)
            return 2
    if problems:
        print("說明內文檢查失敗:")
        for problem in problems:
            print(f"- {problem}")
        return 1
    if not changed_judgment_files(changed):
        print("未改動判定層檔案,不適用說明內文檢查")
    else:
        print(f"說明內文檢查通過({shown['count']};{shown['kpi']})")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m collector.rule_discipline", description="規則變更紀律檢查")
    sub = parser.add_subparsers(dest="command", required=True)
    golden = sub.add_parser("golden", help="黃金檔版本紀律(AC-C08)")
    golden.add_argument("--base-ref", required=True, help="基準 git 參照(例如 origin/main)")
    golden.add_argument("--golden", default=DEFAULT_GOLDEN, help="黃金檔路徑(相對於目前目錄)")
    body = sub.add_parser("body", help="規則變更的拉取請求說明內文(AC-C01、AC-C09)")
    source = body.add_mutually_exclusive_group(required=True)
    source.add_argument("--event", help="GitHub 事件內容檔(工作流程的 $GITHUB_EVENT_PATH)")
    source.add_argument("--body-file", help="說明內文檔(本機開 PR 前檢查;跑的是同一套真實回放)")
    body.add_argument("--base-ref", required=True, help="基準 git 參照(例如 origin/main)")
    body.add_argument("--inputs", help="回放用的固定輸入(預設 tests/fixtures/replay_inputs.json)")
    args = parser.parse_args(argv)
    return _golden_command(args) if args.command == "golden" else _body_command(args)


if __name__ == "__main__":
    sys.exit(main())
