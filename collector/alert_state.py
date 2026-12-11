"""收集失敗告警的判定(M3 第 01 張;SPEC §11 `collector-failure`;AC-O04、AC-O06、AC-O07)。

由 collect.yml 的 alert job 執行(`if: always()`,所以收集或提交失敗、逾時時它仍會跑)。輸入全部來自環境變數:
兩個 job 的結果(`needs.*.result`)、各步驟的結果、tools/commit_data.sh 寫出的原因代碼與保留資料的 PR、分支。
輸出兩行給 GITHUB_OUTPUT:`state=failing|healthy|noop`、`detail=<單行說明>`;開單與關單由 tools/alert_issue.sh 做。

排隊中被較新的排程取代的執行(AC-O06)整輪不會開始,alert job 也不會跑,所以這裡不必分辨;
會走到這裡的 `cancelled` 都是已經在 runner 上執行過的(逾時、執行中被取消),一律算失敗。
整輪連一個 job 都沒啟動(例如帳務封鎖)時沒有任何告警:由站台看門狗(第 02 張)與外部存活回報補。

本模組不參與判定、不寫檔;回放不載入它,所以不在 `rule_discipline.JUDGMENT_FILES`。
測試:tests/test_alert_state.py;步驟代號與 collect.yml 的對應由 tests/test_collect_workflow.py 鎖住。

執行:python -m collector.alert_state
"""
import os
import sys

# 步驟代號(collect.yml 的 step id)→ 該步驟失敗代表什麼;順序就是執行順序,第一個失敗的為準
COLLECT_STEPS = {
    "tests": "測試或編譯檢查沒有通過,沒有開始收集;本輪沒有採到資料",
    "collect": "收集中止或公開守門失敗,產物沒有上傳;本輪沒有採到資料",
    "upload": "資料已收集並通過公開守門,但上傳產物失敗,本輪資料沒有保存下來",
}
COMMIT_STEPS = {
    "gate": "提交前的公開守門失敗,資料沒有提交;本輪資料只在產物裡(保留 7 天)",
    "guard": "封存下限保護擋下(本輪產物缺少 main 上尚未到期的封存月份,或無法判定;原因見該步驟的日誌),資料沒有提交;本輪資料只在產物裡(保留 7 天)",
    "commit": "資料已採到並通過公開守門,但沒能合併進 main",
}
# tools/commit_data.sh 寫出的原因代碼 → 說明(腳本的每個失敗出口各一個;tests/test_commit_data.py 鎖住兩邊一致)
COMMIT_REASONS = {
    "config": "提交腳本的設定或 git 操作失敗(缺環境變數、git add 或 git commit 失敗)",
    "no-validation-run": "資料 PR 的驗證執行沒有出現",
    "approve-failed": "無法核准資料 PR 的驗證執行",
    "validation-failed": "資料 PR 的方法論驗證失敗",
    "validation-cancelled": "資料 PR 的驗證被較新的事件取消(例如有人改了 PR 說明),跟不到較新的那輪;看該 PR 最新的驗證,通過後手動合併即可",
    "validation-unfinished": "資料 PR 的驗證沒有在時限內結束(不是失敗);看它的結果,通過後手動合併該 PR 即可",
    "awaiting-approval": "資料 PR 的驗證停在等待核准(核准後一直沒有開始執行);到該 PR 核准驗證即可",
    "exhausted:rebase": "重試用盡;最後一次卡在對齊 main(衝突不自動解決)",
    "exhausted:push": "重試用盡;最後一次卡在推送分支",
    "exhausted:pr-create": "重試用盡;最後一次卡在開立 PR",
    "exhausted:merge-rejected": "重試用盡;最後一次是合併被拒",
}
FAILED = ("failure", "cancelled")
STOPPED = "逾時或被取消"


def _first_failed(steps, names):
    return next((name for name in names if steps.get(name) in FAILED), None)


def _kept(pr, branch):
    """保留資料的位置與恢復方式;沒有分支就不宣稱有東西留著。"""
    if pr:
        where = f"資料保留在 {pr}" + (f"(分支 {branch})" if branch else "")
        return f"{where};確認後合併即可恢復:gh pr merge {pr} --squash"
    if branch:
        return f"資料保留在分支 {branch}(沒有開成 PR)"
    return ""


def decide(collect_result, commit_result, steps, reason="", pr="", branch="", run_url=""):
    """回傳 (state, detail)。`steps` 是步驟代號 → 步驟結果。"""
    if collect_result == "skipped":
        return "noop", ""
    if collect_result == "success" and commit_result == "success":
        return "healthy", f"收集恢復正常:{run_url}"
    parts = []
    if collect_result != "success":
        step = _first_failed(steps, COLLECT_STEPS)
        if collect_result == "cancelled":
            parts.append(f"收集 job {STOPPED}")
        elif collect_result != "failure":
            parts.append(f"收集 job 的結果是沒見過的值「{collect_result}」")
        parts.append(COLLECT_STEPS[step] if step else "收集 job 失敗,但沒有任何步驟回報失敗")
    else:
        step = _first_failed(steps, COMMIT_STEPS)
        if commit_result == "cancelled":
            parts.append(f"提交 job {STOPPED}")
        elif commit_result != "failure":
            parts.append(f"收集成功,但提交 job 的結果是「{commit_result}」")
        if step:
            parts.append(COMMIT_STEPS[step])
        if reason:
            parts.append(COMMIT_REASONS.get(reason, f"原因代碼:{reason}"))
        kept = _kept(pr, branch)
        if kept:
            parts.append(kept)
        if not parts:
            parts.append("提交 job 失敗,但沒有任何有代號的步驟回報失敗(簽出、下載產物等前置步驟);本輪資料只在產物裡(保留 7 天)")
    return "failing", f"排程收集失敗:{run_url}。" + ";".join(parts)


def _emit(key, value):
    print(f"{key}=" + " ".join(str(value).split()))      # GITHUB_OUTPUT 一個鍵一行:值裡的換行一律壓成空白


def main(env=None):
    env = os.environ if env is None else env

    def get(name):
        return env.get(name, "").strip()

    steps = {name: get(f"STEP_{name.upper()}") for name in (*COLLECT_STEPS, *COMMIT_STEPS)}
    state, detail = decide(get("COLLECT_RESULT"), get("COMMIT_RESULT"), steps,
                           reason=get("REASON"), pr=get("PR"), branch=get("BRANCH"), run_url=get("RUN_URL"))
    _emit("state", state)
    _emit("detail", detail)
    return 0


if __name__ == "__main__":
    sys.exit(main())
