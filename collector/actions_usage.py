"""Actions 用量實測與提醒(M3 第 14 張;SPEC §11、決議 N-4;AC-O09)。

由 watchdog.yml 的 `repo` job 執行(每 6 小時):加總本庫連續 30 天的 Actions 用量,超過提醒門檻就開 `data-quality` 標籤的用量提醒單。

擁有者 2026-11-26 裁示:
  - **算法**:各 job 的執行時間無條件進位到整分鐘再加總。私有庫按 job 計費、不足一分鐘算一分鐘,這樣算最接近帳單;
    本庫的 job 都在 Linux 執行機上(倍率 1)。被略過的 job 不計;還沒跑完的 job 等它完成才計。
  - **只算本庫**:工作流程自己的權杖讀不到別的庫。舊庫並行期間(到 M5 完成,SPEC §15.4)的用量由擁有者從帳務頁人工記錄。
  - 門檻在 `rules_table.PARAMS`:`actionsBudgetMinutes`、`actionsAlertMinutes`、`actionsWindowDays`。

輸出兩行給 GITHUB_OUTPUT:`state=failing|healthy|noop`、`detail=<單行說明>`;開單與關單由 tools/alert_issue.sh 做。
各工作流程的執行次數與分鐘數寫到 stderr(日誌),供每月實測記錄。
**取不到資料不等於超量**:任何一個請求失敗、回應看不懂、某個 job 的時間不可信、超過時限,一律 `noop`(只警示,不開也不關單)。
不以部分資料下判斷:少算會漏報。

本模組不參與項目的判定、回放不載入它。環境變數:GH_REPO(必填)、GH_TOKEN(工作流程自己的權杖,需 `actions: read`)。
測試:tests/test_actions_usage.py。執行:GH_REPO=owner/repo GH_TOKEN=… python -m collector.actions_usage
"""
import math
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from collector import rules_table as rt
from collector.repo_guard import gh_api

BUDGET = rt.PARAMS["actionsBudgetMinutes"]
ALERT_AT = rt.PARAMS["actionsAlertMinutes"]
WINDOW_DAYS = rt.PARAMS["actionsWindowDays"]
PER_PAGE = 100
LIST_CAP = 1000                 # 帶篩選條件的執行列表最多回 1,000 筆;所以一天查一次,單日超過就拿不全
WORKERS = 8                     # 各次執行的 job 並行查詢
DEADLINE_SEC = 150              # repo job 逾時 5 分鐘,還有其他步驟;查不完就算無法判定
TOP_ROWS = 3
UNNAMED = "(未命名)"


class UsageError(Exception):
    """用量資料不可信或取不全:整體算無法判定。"""


def _time(value):
    if not isinstance(value, str):
        raise UsageError("job 的時間不是字串")
    try:
        parsed = datetime.fromisoformat(value)        # Python 3.11 起認得結尾的 Z(CI 與執行機都是 3.12)
    except ValueError:
        raise UsageError("job 的時間格式看不懂") from None
    if parsed.tzinfo is None:
        raise UsageError("job 的時間沒有時區")
    return parsed


def _finished(job):
    """job 完成的時間;還沒完成回傳 None。"""
    if not isinstance(job, dict):
        raise UsageError("job 不是物件")
    return None if job.get("completed_at") is None else _time(job["completed_at"])


def billable_minutes(job):
    """一個 job 的計費分鐘:不足一分鐘算一分鐘;被略過的與還沒完成的是 0。時間不可信拋 `UsageError`。"""
    done = _finished(job)
    if done is None or job.get("conclusion") == "skipped":
        return 0
    seconds = (done - _time(job.get("started_at"))).total_seconds()
    if seconds < 0:
        raise UsageError("job 的完成時間早於開始時間")
    return max(1, math.ceil(seconds / 60))


def summarize(jobs, now, days=WINDOW_DAYS):
    """加總完成時間落在 `now` 往前 `days` 天內的 job。回傳 `(總分鐘, [(工作流程, 執行次數, 分鐘), …])`,分鐘多的在前。"""
    since = now - timedelta(days=days)
    minutes, runs = {}, {}
    for job in jobs:
        done = _finished(job)
        cost = billable_minutes(job)
        if cost == 0 or not since <= done <= now:
            continue
        name = job.get("workflow_name")
        name = name if isinstance(name, str) and name else UNNAMED
        minutes[name] = minutes.get(name, 0) + cost
        runs.setdefault(name, set()).add(job.get("run_id"))
    rows = sorted(((name, len(runs[name]), cost) for name, cost in minutes.items()), key=lambda row: (-row[2], row[0]))
    return sum(minutes.values()), rows


def decide(total, rows, error):
    """回傳 `(state, 單行說明)`。嚴格大於提醒門檻才 failing(剛好等於不提醒,AC-O09)。"""
    if error or total is None:
        return "noop", f"無法取得 Actions 用量({error or '沒有資料'}),本輪不開也不關單"
    summary = f"近 {WINDOW_DAYS} 天 Actions 用量 {total} 分鐘(提醒門檻 {ALERT_AT}、預算 {BUDGET};各 job 進位到整分鐘後加總,只算本庫)"
    if total <= ALERT_AT:
        return "healthy", summary
    top = "、".join(f"{name} {cost}" for name, _, cost in rows[:TOP_ROWS])
    over = ",已超過預算" if total > BUDGET else ""
    return "failing", f"{summary}{over};用量最多的工作流程:{top}"


# ── 取資料 ──────────────────────────────────────────────────────────────────

def _pages(gh, path, key, check):
    """讀完一個分頁列表。回傳 `(項目清單, None)` 或 `(None, 錯誤)`。"""
    items, page = [], 1
    while True:
        check()
        reply, error = gh(f"{path}&per_page={PER_PAGE}&page={page}")
        if error:
            return None, error
        rows = reply.get(key) if isinstance(reply, dict) else None
        total = reply.get("total_count") if isinstance(reply, dict) else None
        if not isinstance(rows, list) or isinstance(total, bool) or not isinstance(total, int):
            return None, f"回應的形狀不對({key})"
        if total > LIST_CAP:
            return None, f"單一查詢有 {total} 筆,超過 API 回得出來的 {LIST_CAP} 筆"
        items += rows
        if len(items) >= total:
            return items, None
        if not rows:
            return None, f"列表沒有讀完({key}:{len(items)}/{total})"
        page += 1


def fetch_jobs(gh, repo, now, days=WINDOW_DAYS, *, clock=time.monotonic):
    """取本庫近 `days` 天所有執行的 job。回傳 `(job 清單, None)` 或 `(None, 錯誤)`;任何一步失敗都不回部分資料。

    執行列表一天查一次(避開單次查詢 1,000 筆的上限),往前多查一天:執行在視窗前建立、job 在視窗內完成的也要算到。
    """
    started = clock()

    def check():
        if clock() - started > DEADLINE_SEC:
            raise UsageError(f"超過時限 {DEADLINE_SEC} 秒")

    try:
        run_ids = []
        for back in range(days + 2):
            day = (now - timedelta(days=back)).strftime("%Y-%m-%d")
            runs, error = _pages(gh, f"repos/{repo}/actions/runs?created={day}..{day}", "workflow_runs", check)
            if error:
                return None, error
            for run in runs:
                run_id = run.get("id") if isinstance(run, dict) else None
                if isinstance(run_id, bool) or not isinstance(run_id, int):
                    return None, "回應的形狀不對(執行沒有 id)"
                run_ids.append(run_id)
        jobs = []
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            try:
                for found, error in pool.map(
                        lambda run_id: _pages(gh, f"repos/{repo}/actions/runs/{run_id}/jobs?filter=all", "jobs", check),
                        dict.fromkeys(run_ids)):
                    if error:
                        return None, error
                    jobs += found
            finally:
                pool.shutdown(wait=True, cancel_futures=True)
        return jobs, None
    except UsageError as exc:
        return None, str(exc)


# ── 進入點 ──────────────────────────────────────────────────────────────────

def _emit(key, value):
    line = f"{key}=" + " ".join(str(value).split())
    print(line.encode("utf-8", errors="replace").decode("utf-8"))


def _judge(repo, gh, now):
    jobs, error = fetch_jobs(gh, repo, now)
    if error:
        return decide(None, [], error)
    try:
        total, rows = summarize(jobs, now)
    except UsageError as exc:
        return decide(None, [], str(exc))
    for name, runs, cost in rows:
        print(f"Actions 用量:{name}:{runs} 次執行、{cost} 分鐘", file=sys.stderr)
    return decide(total, rows, None)


def main(argv=None, *, env=None, gh=None, now=None, run=subprocess.run):
    argv = sys.argv[1:] if argv is None else argv
    env = os.environ if env is None else env
    repo = env.get("GH_REPO", "").strip()
    if argv or not repo:
        print("用法: GH_REPO=owner/repo python -m collector.actions_usage", file=sys.stderr)
        return 2
    if gh is None:
        def gh(path):
            return gh_api(path, run=run)
    try:
        state, detail = _judge(repo, gh, datetime.now(timezone.utc) if now is None else now)
    except Exception as exc:        # noqa: BLE001 —— 量測自己出錯屬無法判定,不得開出誤報的單
        state, detail = "noop", f"Actions 用量量測內部錯誤({type(exc).__name__}),本輪不開也不關單"
    if state == "noop":
        print("::warning title=無法取得 Actions 用量::" + " ".join(detail.split()), file=sys.stderr)
    _emit("state", state)
    _emit("detail", detail)
    return 0


if __name__ == "__main__":
    sys.exit(main())
