"""Actions 用量實測與提醒(M3 第 14 張;SPEC §11、決議 N-4;AC-O09)。

由 watchdog.yml 的 `repo` job 執行:加總本庫連續 30 天的 Actions 用量,超過提醒門檻就開 `data-quality` 標籤的用量提醒單。

M4 第 39 張(擁有者 2026-12-29 裁示):儲存庫公開後標準執行機不計費,`watchdog.yml` 只執行量測、不再接開單腳本;
本模組的判定與輸出不變(日後改用計費的執行機或改回私有庫時,把開單步驟接回即可)。

擁有者 2026-11-26 裁示:
  - **算法**:各 job 的執行時間無條件進位到整分鐘再加總。私有庫按 job 計費、不足一分鐘算一分鐘,這樣算最接近帳單;
    本庫的 job 都在 Linux 執行機上(倍率 1)。被略過的、還沒跑完的、沒有實際執行的(排隊中就被取消)不計;同一個 job 只算一次。
  - **只算本庫**:工作流程自己的權杖讀不到別的庫。舊庫並行期間(到 M5 完成,SPEC §15.4)的用量由擁有者從帳務頁人工記錄。
  - **一天量一次、避開收集時段**:量一次要對每個執行各查一次(幾百個請求),而權杖的 API 額度每小時有上限、全庫共用
    (2026-11-28 看門狗第 19 次執行的日誌回報上限 5,000;程式只看剩餘數,不看上限)。
    排程觸發時只在 UTC 18 點之後的那一輪量(離 00:23、11:23 兩次收集最遠);手動觸發一律量;其他觸發(push)不量。
    量之前先查剩餘額度,列完執行後再算一次:查完會低於保留量(200)就不量。
  - **時限與並行**(M4 第 02 張):查詢最多 `DEADLINE_SEC` 秒、`WORKERS` 個並行;量得出來但耗時超過時限一半時另留一則警示。
    收到「接近時限」的警示時:執行次數再長下去會量不出來(只會變成「無法取得」,不會誤開單)。可再放寬時限(上限是 `repo` job 的
    逾時減去約一分鐘),或改成單一 job 的工作流程不逐次查 job。另一個上限是 GitHub 的次級速率限制:連續查滿一分鐘時並行數愈高愈
    容易碰到;碰到時 `gh` 回錯誤 → 這一輪不量、留警示,沒有重試。
  - **超過預算時留言一次**:輸出第三行 `level`(空、`near-budget`、`over-budget`)給開單腳本當指紋,級別改變才留言。
  - 門檻在 `rules_table.PARAMS`:`actionsBudgetMinutes`、`actionsAlertMinutes`、`actionsWindowDays`。

輸出三行給 GITHUB_OUTPUT:`state=failing|healthy|noop`、`detail=<單行說明>`、`level=<級別>`;開單與關單由 tools/alert_issue.sh 做。
各工作流程的執行次數與分鐘數、本輪的請求數與剩餘額度寫到 stderr(日誌),供每月實測記錄。
**取不到資料不等於超量**:任何一個請求失敗、回應看不懂、某個 job 的資料看不懂、超過時限、本次執行不在列到的執行裡,
一律 `noop`(只警示,不開也不關單)。不以部分資料下判斷:少算會漏報。不量的輪次也是 `noop`,但不留警示。

本模組不參與項目的判定、回放不載入它。環境變數:GH_REPO(必填)、GH_TOKEN(工作流程自己的權杖,需 `actions: read`)、
GITHUB_EVENT_NAME、GITHUB_RUN_ID(執行機自帶;沒有就當手動、不做自我檢查)。
測試:tests/test_actions_usage.py。執行:GH_REPO=owner/repo GH_TOKEN=… python -m collector.actions_usage
"""
import math
import os
import subprocess
import sys
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from collector import rules_table as rt
from collector.repo_guard import gh_api

BUDGET = rt.PARAMS["actionsBudgetMinutes"]
ALERT_AT = rt.PARAMS["actionsAlertMinutes"]
WINDOW_DAYS = rt.PARAMS["actionsWindowDays"]
PER_PAGE = 100
LIST_CAP = 1000                 # 帶篩選條件的執行列表最多回 1,000 筆;所以一天查一次,單日超過就拿不全
# 量一次的請求數約等於視窗內的執行次數(2026-11-28 基準:453 次執行、487 個請求、8 個並行約 60 秒)。
# M4 第 02 張把並行數與時限各放寬一倍:以基準的速度,時間上可量到約兩千五百次執行(可能先碰到次級速率限制,見檔頭)。
WORKERS = 16                    # 各次執行的 job 並行查詢
DEADLINE_SEC = 180              # repo job 逾時 5 分鐘,這是最後一組步驟(前面四組判定約十幾秒);查不完就算無法判定
TOP_ROWS = 3
UNNAMED = "(未命名)"
MEASURE_FROM_HOUR_UTC = 18      # 排程的看門狗每 6 小時一輪(常延遲幾分鐘):18 點之後、隔天 0 點之前的那一輪才量
QUOTA_RESERVE = 200             # 量完至少要留這麼多 API 額度給收集、部署與告警(額度全庫共用)
MANUAL_EVENTS = ("workflow_dispatch", "")   # 手動觸發;本機執行沒有事件名稱
NEAR, OVER = "near-budget", "over-budget"


class UsageError(Exception):
    """用量資料看不懂或取不全:整體算無法判定。"""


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


def _span(job):
    """`(完成時間, 執行秒數)`。還沒完成 → `(None, None)`;完成了但沒有實際執行(沒有開始時間,或開始晚於完成)→ `(完成時間, None)`。"""
    if not isinstance(job, dict):
        raise UsageError("job 不是物件")
    if job.get("completed_at") is None:
        return None, None
    done = _time(job["completed_at"])
    if job.get("started_at") is None:
        return done, None
    seconds = (done - _time(job["started_at"])).total_seconds()
    return done, (seconds if seconds >= 0 else None)


def never_ran(job):
    """完成了、不是被略過,但沒有實際執行:排隊中就被取消、沒分到執行機的 job。不計費。"""
    done, seconds = _span(job)
    return done is not None and seconds is None and job.get("conclusion") != "skipped"


def billable_minutes(job):
    """一個 job 的計費分鐘:不足一分鐘算一分鐘;被略過的、還沒完成的、沒有實際執行的是 0。資料看不懂拋 `UsageError`。"""
    _, seconds = _span(job)
    if seconds is None or job.get("conclusion") == "skipped":
        return 0
    return max(1, math.ceil(seconds / 60))


def summarize(jobs, now, days=WINDOW_DAYS):
    """加總完成時間落在 `now` 往前 `days` 天內的 job。

    回傳 `(總分鐘, [(工作流程, 執行次數, 分鐘), …], 沒有實際執行的 job 數)`,分鐘多的在前。同一個 job(以 `id`)只算一次。
    """
    since = now - timedelta(days=days)
    minutes, runs, seen, idle = {}, {}, set(), 0
    for job in jobs:
        try:
            done, _ = _span(job)
            cost, unused = billable_minutes(job), never_ran(job)
        except UsageError as exc:
            where = f"(執行 {job.get('run_id')}、job {job.get('id')})" if isinstance(job, dict) else ""
            raise UsageError(f"{exc}{where}") from None
        if done is None or not since <= done <= now:
            continue
        job_id = job.get("id")
        if isinstance(job_id, (int, str)) and not isinstance(job_id, bool):
            if job_id in seen:
                continue
            seen.add(job_id)
        idle += unused
        if cost == 0:
            continue
        name = job.get("workflow_name")
        name = name if isinstance(name, str) and name else UNNAMED
        minutes[name] = minutes.get(name, 0) + cost
        runs.setdefault(name, set()).add(job.get("run_id"))
    rows = sorted(((name, len(runs[name]), cost) for name, cost in minutes.items()), key=lambda row: (-row[2], row[0]))
    return sum(minutes.values()), rows, idle


def level(total):
    """用量的級別:空字串(門檻以內或沒有資料)、接近預算、超過預算。開單腳本以它當指紋,級別改變才留言。"""
    if total is None or total <= ALERT_AT:
        return ""
    return OVER if total > BUDGET else NEAR


def decide(total, rows, error):
    """回傳 `(state, 單行說明)`。嚴格大於提醒門檻才 failing(剛好等於不提醒,AC-O09)。"""
    if error or total is None:
        return "noop", f"無法取得 Actions 用量({error or '沒有資料'}),本輪不開也不關單"
    summary = f"近 {WINDOW_DAYS} 天 Actions 用量 {total} 分鐘(提醒門檻 {ALERT_AT}、預算 {BUDGET};各 job 進位到整分鐘後加總,只算本庫)"
    if not level(total):
        return "healthy", summary
    top = "、".join(f"{name} {cost}" for name, _, cost in rows[:TOP_ROWS])
    over = ",已超過預算" if level(total) == OVER else ""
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


def fetch_jobs(gh, repo, now, days=WINDOW_DAYS, *, clock=time.monotonic, must_include=None, quota_left=None):
    """取本庫近 `days` 天所有執行的 job。回傳 `(job 清單, None)` 或 `(None, 錯誤)`;任何一步失敗都不回部分資料。

    執行列表一天查一次(避開單次查詢 1,000 筆的上限),往前多查一天:執行在視窗前建立、job 在視窗內完成的也要算到。
    `must_include`:本次執行的編號;它一定在今天的列表裡,不在就代表列表沒有涵蓋到該涵蓋的範圍,不下判斷。
    `quota_left`:開始前的剩餘 API 額度;列完執行就知道還要幾個請求(每個執行至少一個),查完會動到保留量就不展開。
    """
    started = clock()
    listing = []

    def listed(path):
        listing.append(path)
        return gh(path)

    def check():
        if clock() - started > DEADLINE_SEC:
            raise UsageError(f"超過時限 {DEADLINE_SEC} 秒")

    def jobs_of(run_id):
        return _pages(gh, f"repos/{repo}/actions/runs/{run_id}/jobs?filter=all", "jobs", check)

    try:
        run_ids = []
        for back in range(days + 2):
            day = (now - timedelta(days=back)).strftime("%Y-%m-%d")
            runs, error = _pages(listed, f"repos/{repo}/actions/runs?created={day}..{day}", "workflow_runs", check)
            if error:
                return None, error
            for run in runs:
                run_id = run.get("id") if isinstance(run, dict) else None
                if isinstance(run_id, bool) or not isinstance(run_id, int):
                    return None, "回應的形狀不對(執行沒有 id)"
                run_ids.append(run_id)
        if must_include is not None and must_include not in run_ids:
            return None, f"列到的執行裡沒有本次執行({must_include}):列表沒有涵蓋到應有的範圍"
        wanted = list(dict.fromkeys(run_ids))
        if quota_left is not None and quota_left - len(listing) - len(wanted) < QUOTA_RESERVE:
            return None, (f"還要 {len(wanted)} 個請求,剩餘額度約 {quota_left - len(listing)} 個,查完會低於保留量 {QUOTA_RESERVE}:"
                          "這一輪不量,把額度留給收集與告警")
        jobs = []
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            # Python 3.12 的 pool.map 先排入整份清單，首筆錯誤可能到最後才被讀到。
            # 依原順序取回，每成功一筆才補一筆，最多只有 WORKERS 筆尚未檢查。
            pending = deque(pool.submit(jobs_of, run_id) for run_id in wanted[:WORKERS])
            remaining = iter(wanted[WORKERS:])
            while pending:
                found, error = pending.popleft().result()
                if error:
                    return None, error
                jobs += found
                run_id = next(remaining, None)
                if run_id is not None:
                    pending.append(pool.submit(jobs_of, run_id))
        return jobs, None
    except UsageError as exc:
        return None, str(exc)


def slow(seconds):
    """量得出來、但耗時已超過時限的一半:執行次數再長下去會量不出來,先提醒。"""
    return seconds > DEADLINE_SEC / 2


def quota(gh):
    """`(剩餘額度, 上限, None)` 或 `(None, None, 錯誤)`。查 `rate_limit` 本身不計額度。"""
    reply, error = gh("rate_limit")
    if error:
        return None, None, error
    core = (reply.get("resources") or {}).get("core") if isinstance(reply, dict) else None
    remaining, limit = (core.get("remaining"), core.get("limit")) if isinstance(core, dict) else (None, None)
    if not isinstance(remaining, int):
        return None, None, "額度查詢的回應看不懂"
    return remaining, limit, None          # 上限只用來寫進日誌,不參與判斷


def should_measure(event, now):
    """排程觸發時只在一天的最後一輪量;手動觸發(與本機執行)一律量;其他觸發(規則集定義檔變更的 push)不量——
    那與用量無關,而且可能落在收集時段。"""
    if event == "schedule":
        return now.hour >= MEASURE_FROM_HOUR_UTC
    return event in MANUAL_EVENTS


# ── 進入點 ──────────────────────────────────────────────────────────────────

def _emit(key, value):
    line = f"{key}=" + " ".join(str(value).split())
    print(line.encode("utf-8", errors="replace").decode("utf-8"))


def _log(text):
    print(text, file=sys.stderr)


def _judge(repo, gh, now, run_id, clock=time.monotonic):
    """回傳 `(state, 說明, 級別)`。"""
    remaining, limit, error = quota(gh)
    if error:
        return (*decide(None, [], error), "")
    if remaining < QUOTA_RESERVE + WINDOW_DAYS + 2:
        return (*decide(None, [], f"API 剩餘額度 {remaining}/{limit},連列出執行都會低於保留量 {QUOTA_RESERVE}:這一輪不量"), "")
    calls = []

    def counted(path):
        calls.append(path)
        return gh(path)

    started = clock()
    jobs, error = fetch_jobs(counted, repo, now, clock=clock, must_include=run_id, quota_left=remaining)
    elapsed = clock() - started
    took = round(elapsed)
    _log(f"Actions 用量:本輪發了 {len(calls)} 個請求、耗時 {took} 秒(查詢前剩餘額度 {remaining}/{limit})")
    if error:
        return (*decide(None, [], error), "")
    if slow(elapsed):
        _log(f"::warning title=Actions 用量量測接近時限::量一次花了 {took} 秒,時限 {DEADLINE_SEC} 秒;"
             "執行次數再增加會量不出來(見 collector/actions_usage.py 檔頭)")
    try:
        total, rows, idle = summarize(jobs, now)
    except UsageError as exc:
        return (*decide(None, [], str(exc)), "")
    for name, runs, cost in rows:
        _log(f"Actions 用量:{name}:{runs} 次執行、{cost} 分鐘")
    if idle:
        _log(f"Actions 用量:另有 {idle} 個 job 沒有實際執行(排隊中就被取消),不計")
    return (*decide(total, rows, None), level(total))


def main(argv=None, *, env=None, gh=None, now=None, run=subprocess.run, clock=time.monotonic):
    argv = sys.argv[1:] if argv is None else argv
    env = os.environ if env is None else env
    repo = env.get("GH_REPO", "").strip()
    if argv or not repo:
        print("用法: GH_REPO=owner/repo python -m collector.actions_usage", file=sys.stderr)
        return 2
    if gh is None:
        def gh(path):
            return gh_api(path, run=run)
    now = datetime.now(timezone.utc) if now is None else now
    run_id = env.get("GITHUB_RUN_ID", "").strip()
    quiet = False
    try:
        if should_measure(env.get("GITHUB_EVENT_NAME", ""), now):
            state, detail, grade = _judge(repo, gh, now, int(run_id) if run_id.isdigit() else None, clock)
        else:
            quiet = True
            state, detail, grade = "noop", f"這一輪不量 Actions 用量(一天量一次:排程在 UTC {MEASURE_FROM_HOUR_UTC} 點之後的那一輪,或手動觸發)", ""
    except Exception as exc:        # noqa: BLE001 —— 量測自己出錯屬無法判定,不得開出誤報的單
        state, detail, grade = "noop", f"Actions 用量量測內部錯誤({type(exc).__name__}),本輪不開也不關單", ""
    if state == "noop" and not quiet:
        _log("::warning title=無法取得 Actions 用量::" + " ".join(detail.split()))
    _emit("state", state)
    _emit("detail", detail)
    _emit("level", grade)
    return 0


if __name__ == "__main__":
    sys.exit(main())
