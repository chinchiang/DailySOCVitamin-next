"""儲存庫看門狗(M3 第 08 張;SPEC §10.2、§11;AC-P06、AC-G11)。

由 watchdog.yml 的 `repo` job 執行,一次判一項:

  visibility  儲存庫必須是 Private(它含程式、確認清單與來源帳;改為 Public 等同公開全部內容與 git 歷史)→ `repo-visibility` 單
  ruleset     線上的 `main` 規則集必須與 `.github/rulesets/main-require-pr-and-ci.json` 一致 → `ruleset-drift` 單
  pages       Pages 的來源必須是 GitHub Actions(否則發布會繞過公開守門)→ `ruleset-drift` 標籤下另一張單

輸出兩行給 GITHUB_OUTPUT:`state=failing|healthy|noop`、`detail=<單行說明>`;開單與關單由 tools/alert_issue.sh 做。
查詢失敗或回應看不懂時保留已知差異；沒有確認差異才回 `noop`（不開也不關單），另以 `::warning::` 寫到 stderr。
這與站台看門狗相反(那邊讀不到算 failing):這裡查的是設定,查不到多半是權杖或 API 的事,開一張「庫被公開了」的單會是誤報
(舊庫 2026-10 發生過)。

旁路名單只回給有 Administration 讀取權限的權杖;`GITHUB_TOKEN` 拿不到。擁有者 2026-11-26 裁示:
沒設 `RULESET_READ_TOKEN` 時其餘項目照常判,說明註明「本輪未比對旁路名單」並留警示;有設卻讀不到旁路名單時，已確認的差異仍告警，否則 `noop`。

比對邏輯沿用舊庫 `collector/alert_state.py` 的 `ruleset_drift`。本模組不參與項目的判定、回放不載入它。
環境變數:GH_REPO(必填)、GH_TOKEN(工作流程自己的權杖)、RULESET_READ_TOKEN(可空;有設時查規則集改用它)。
測試:tests/test_repo_guard.py。執行:GH_REPO=owner/repo GH_TOKEN=… python -m collector.repo_guard visibility|ruleset|pages
"""
import json
import os
import subprocess
import sys
from pathlib import Path

DEFINITION = Path(__file__).resolve().parents[1] / ".github" / "rulesets" / "main-require-pr-and-ci.json"
MODES = ("visibility", "ruleset", "pages")
GH_TIMEOUT_SEC = 30                    # job 逾時 5 分鐘;三項最多 5 次查詢
MAX_ERROR_CHARS = 300                  # 說明會進告警單與警示,不讓一段很長的錯誤撐爆
MAX_DIFFS = 10
NO_BYPASS = "本輪未比對旁路名單"
TOKEN_WARNING = "RULESET_READ_TOKEN 讀不到旁路名單，請確認權杖有效且具本庫 Administration: Read-only"
PARTIAL = "規則集比對不完整"
READ_TOKEN_ENV = "RULESET_READ_TOKEN"   # 只在查規則集的那一步由工作流程綁進環境(擁有者設的 fine-grained PAT)


def gh_api(path, *, run=subprocess.run, token=None):
    """`gh api <path>` → (解析後的 JSON, None) 或 (None, 單行錯誤說明)。

    憑證經環境變數 GH_TOKEN 交給 gh:`token` 有給就用它(只進子程序的環境,不上指令列),否則沿用目前環境的 GH_TOKEN。
    """
    child_env = {**os.environ, "GH_TOKEN": token} if token else None
    try:
        done = run(["gh", "api", path], capture_output=True, text=True, timeout=GH_TIMEOUT_SEC, env=child_env)
    except subprocess.TimeoutExpired:
        return None, "gh api 逾時"
    except OSError as exc:
        return None, f"無法執行 gh({type(exc).__name__})"
    if done.returncode != 0:
        reason = " ".join((done.stderr or "").split())[:MAX_ERROR_CHARS]
        return None, reason or f"gh api 失敗(結束碼 {done.returncode})"
    try:
        return json.loads(done.stdout), None
    except ValueError:
        return None, "回應不是 JSON"


# ── 可見性(AC-P06)──────────────────────────────────────────────────────────

def decide_visibility(private, error):
    """`private` 是 GET repos/{repo} 的 `private` 欄位。只有明確的 True/False 才下判斷。"""
    if error is None and private is True:
        return "healthy", "儲存庫是 Private"
    if error is None and private is False:
        return "failing", ("儲存庫不是 Private:程式、確認清單、來源帳與全部 git 歷史已可被公開存取。"
                           "請立即改回 Private,並評估這段期間可能外流的內容")
    return "noop", f"無法確認儲存庫是否為 Private({error or '回應沒有 private 欄位'}),本輪不開也不關單"


# ── 規則集(AC-G11)──────────────────────────────────────────────────────────
# 定義檔必須寫出全部參數(含預設值):線上多出定義檔沒寫的參數同樣視為漂移。
# 舊庫 2026-10-07 的事故:規則集在網頁上建立而不是匯入定義檔,旁路對象不同、網頁預設開啟的參數定義檔沒寫,排程收集被擋 28.6 小時。

def _rules_by_type(rules):
    return {r.get("type"): (r.get("parameters") or {}) for r in rules if isinstance(r, dict)} if isinstance(rules, list) else {}


def _actors(actors):
    rows = [a for a in actors if isinstance(a, dict)] if isinstance(actors, list) else []
    return sorted((str(a.get("actor_type")), str(a.get("actor_id")), str(a.get("bypass_mode"))) for a in rows)


def _show(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _other_rulesets(others):
    return [f"main 上另有生效中的規則集「{name}」,不在定義檔中" for name in others]


def ruleset_drift(definition, live, others):
    """回傳 (差異清單, 補充說明清單)。`live` 是 GET rulesets/{id} 的回應;`others` 是其他作用在 main 上的規則集名稱。"""
    diffs, notes = [], []
    for key in ("target", "enforcement", "conditions"):
        if not isinstance(live.get(key), type(definition.get(key))):
            notes.append(f"{key} 查詢失敗：欄位缺漏或格式異常")
        elif live[key] != definition.get(key):
            diffs.append(f"{key}:線上 {_show(live.get(key))} ≠ 定義檔 {_show(definition.get(key))}")
    if live.get("bypass_actors") is not None:              # 讀不到時 API 省略這個鍵;回 null 同樣當成讀不到
        have, want = _actors(live["bypass_actors"]), _actors(definition.get("bypass_actors"))
        if have != want or len(have) != len(live["bypass_actors"] if isinstance(live["bypass_actors"], list) else []):
            diffs.append(f"旁路對象:線上 {_show(live['bypass_actors'])} ≠ 定義檔 {_show(definition.get('bypass_actors'))}")
    else:
        notes.append(NO_BYPASS)
    rules = live.get("rules")
    if not isinstance(rules, list) or not all(
        isinstance(r, dict) and isinstance(r.get("type"), str) and isinstance(r.get("parameters", {}), dict)
        for r in rules
    ):
        notes.append("規則內容查詢失敗：rules 欄位缺漏或格式異常")
        return diffs + _other_rulesets(others), notes
    want, have = _rules_by_type(definition.get("rules")), _rules_by_type(rules)
    for kind in sorted(set(want) - set(have), key=str):
        diffs.append(f"線上缺少規則 {kind}")
    for kind in sorted(set(have) - set(want), key=str):
        diffs.append(f"線上多出規則 {kind}")
    for kind in sorted(set(want) & set(have), key=str):
        for k in sorted(set(want[kind]) | set(have[kind])):
            if k not in want[kind]:
                diffs.append(f"{kind}.{k}:線上 {_show(have[kind][k])},定義檔沒寫")
            elif k not in have[kind]:
                diffs.append(f"{kind}.{k}:定義檔 {_show(want[kind][k])},線上沒有")
            elif want[kind][k] != have[kind][k]:
                diffs.append(f"{kind}.{k}:線上 {_show(have[kind][k])} ≠ 定義檔 {_show(want[kind][k])}")
    diffs.extend(_other_rulesets(others))
    return diffs, notes


def fetch_ruleset(gh, repo, name):
    """列表決定目標 id。保留兩次獨立查詢各自的證據；只有明確缺少目標才回 live=None。"""
    listing, err = gh(f"repos/{repo}/rulesets")
    if err:
        return {"error": f"規則集列表查詢失敗:{err}"}
    if not isinstance(listing, list) or not all(
        isinstance(r, dict) and type(r.get("id")) is int and isinstance(r.get("name"), str) for r in listing
    ):
        return {"error": "規則集列表的回應不是預期的形狀"}
    target = next((r["id"] for r in listing if r["name"] == name), None)
    result = {}
    errors = []
    effective, err = gh(f"repos/{repo}/rules/branches/main")
    if err or not isinstance(effective, list) or not all(
        isinstance(r, dict) and type(r.get("ruleset_id")) is int for r in effective
    ):
        errors.append(f"main 的生效規則查詢失敗:{err or '回應格式異常'}")
    else:
        on_main = {r["ruleset_id"] for r in effective}
        result["others"] = [r["name"] for r in listing if r["id"] != target and r["id"] in on_main]
        result["applies"] = target in on_main

    if target is None:
        result["live"] = None
    else:
        live, err = gh(f"repos/{repo}/rulesets/{target}")
        if err or not isinstance(live, dict):
            errors.append(f"規則集 {target} 查詢失敗:{err or '回應格式異常'}")
        else:
            result["live"] = live
    if errors:
        result["error"] = "；".join(errors)
    return result


def decide_ruleset(definition, result, has_token):
    """已確認的差異優先告警；必要資料不全時不得判為恢復。"""
    if not isinstance(result, dict):
        return "noop", "規則集查詢結果不存在，本輪不開也不關單"
    if "live" in result and result["live"] is None:
        return "failing", (f"線上找不到規則集「{definition.get('name')}」:main 沒有受到保護。"
                           "請依 reports/emergency-runbook.md 的步驟匯入 .github/rulesets/main-require-pr-and-ci.json")
    live = result.get("live")
    others = result.get("others", [])
    error = result.get("error")
    if isinstance(live, dict):
        diffs, notes = ruleset_drift(definition, live, others)
    else:
        error = error or "規則集回應不是預期的形狀"
        diffs, notes = _other_rulesets(others), []
    if result.get("applies") is False:
        diffs.insert(0, f"規則集「{definition.get('name')}」沒有作用在 main 上(main 的生效規則裡沒有它)")
    # 原始 gh 診斷只供無法判定時的工作流程使用，不帶入告警單。
    if error:
        notes.append(error.partition(":")[0] if diffs else error)
    incomplete = any(note != NO_BYPASS for note in notes)
    if has_token and NO_BYPASS in notes:
        notes.append(TOKEN_WARNING)
    extra = f"({';'.join(notes)})" if notes else ""
    if incomplete and diffs:
        extra = "。" + PARTIAL + extra
    if diffs:
        shown = ";".join(diffs[:MAX_DIFFS]) + (f";…(共 {len(diffs)} 項)" if len(diffs) > MAX_DIFFS else "")
        return "failing", ("線上的 main 規則集與 .github/rulesets/main-require-pr-and-ci.json 不一致:" + shown + extra
                           + "。請把線上改回定義檔,或經 PR 修改定義檔")
    if incomplete or (has_token and NO_BYPASS in notes):
        return "noop", "無法完整比對規則集，本輪不開也不關單" + extra
    return "healthy", "線上的 main 規則集與定義檔一致" + extra


def decide_pages(build_type, error):
    """`build_type` 是 GET repos/{repo}/pages 的同名欄位;`workflow` 表示來源是 GitHub Actions。"""
    if error is not None or not isinstance(build_type, str):
        return "noop", f"無法確認 Pages 的來源({error or '回應沒有 build_type 欄位'}),本輪不開也不關單"
    if build_type == "workflow":
        return "healthy", "Pages 的來源是 GitHub Actions"
    return "failing", (f"Pages 的來源不是 GitHub Actions(build_type={build_type or '空值'}):"
                       "站台會直接從分支發布,繞過部署工作流程的公開守門。請到 Settings → Pages 把來源改回 GitHub Actions")


def _emit(key, value):
    line = f"{key}=" + " ".join(str(value).split())
    print(line.encode("utf-8", errors="replace").decode("utf-8"))


def _warn(title, text):
    print(f"::warning title={title}::" + " ".join(str(text).split()), file=sys.stderr)


def _field(reply, error, key):
    return (reply.get(key) if isinstance(reply, dict) else None), error


def _judge(mode, repo, env, gh, definition_path):
    if mode == "visibility":
        return decide_visibility(*_field(*gh(f"repos/{repo}"), "private"))
    if mode == "pages":
        return decide_pages(*_field(*gh(f"repos/{repo}/pages"), "build_type"))
    try:
        definition = json.loads(Path(definition_path).read_text(encoding="utf-8"))
        if not isinstance(definition, dict):
            raise ValueError("not an object")
    except (OSError, ValueError, RecursionError) as exc:
        return "noop", f"無法讀取規則集定義檔({type(exc).__name__}),本輪不開也不關單"
    return decide_ruleset(definition, fetch_ruleset(gh, repo, definition.get("name")), bool(_read_token(env)))


def _read_token(env):
    return env.get(READ_TOKEN_ENV, "").strip()


def main(argv=None, *, env=None, gh=None, run=subprocess.run, definition_path=DEFINITION):
    argv = sys.argv[1:] if argv is None else argv
    env = os.environ if env is None else env
    repo = env.get("GH_REPO", "").strip()
    if len(argv) != 1 or argv[0] not in MODES or not repo:
        print(f"用法: GH_REPO=owner/repo python -m collector.repo_guard {'|'.join(MODES)}", file=sys.stderr)
        return 2
    if gh is None:
        # 讀旁路名單的權杖只用在查規則集;另外兩項一律用工作流程自己的權杖(目前環境的 GH_TOKEN)
        token = _read_token(env) if argv[0] == "ruleset" else ""
        def gh(path):
            return gh_api(path, run=run, token=token or None)
    try:
        state, detail = _judge(argv[0], repo, env, gh, definition_path)
    except Exception as exc:        # noqa: BLE001 —— 看門狗自己出錯屬無法判定,不得開出誤報的單
        state, detail = "noop", f"儲存庫看門狗內部錯誤({type(exc).__name__}),本輪不開也不關單"
    if state == "noop":
        _warn("無法判定", detail)
    elif argv[0] == "ruleset" and PARTIAL in detail:
        _warn(PARTIAL, detail)
    elif NO_BYPASS in detail:
        if _read_token(env):
            _warn("未比對旁路名單", TOKEN_WARNING)
        else:
            _warn("未比對旁路名單", "GITHUB_TOKEN 讀不到旁路名單;設定 secret RULESET_READ_TOKEN"
                                   "(fine-grained PAT,只限本庫,Administration: Read-only)後才會比對")
    _emit("state", state)
    _emit("detail", detail)
    return 0


if __name__ == "__main__":
    sys.exit(main())
