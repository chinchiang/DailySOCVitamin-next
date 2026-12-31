"""資料品質告警的判定(M3 第 11 張;SPEC §11 `data-quality`、§7.4 部署後核對、INV-30)。

收集「成功」不代表資料可用:全部來源失敗時收集的結束碼仍是 0,照樣提交與部署,收集失敗告警(alert_state)判為正常。
這裡另外判兩件事,各開各的 `data-quality` 單(tools/alert_issue.sh 的 `data-quality`、`deploy-quality`):

- `site`:由 watchdog.yml 每 6 小時執行。以**公開站台**上的 `latest.json` 與 `run-status.json` 判定(§11:判準是公開的產出)。
  條件照 §11 的表:關鍵來源錯誤;來源長期沒有新資料或收到成功回應後處理失敗;可用來源比例低於 `PARAMS["minSourceRatio"]`;
  `run-status.json` 沒有跟上本輪(INV-30);`privacy:`(封存個資清理失敗)、`duplicate-id:`(來源產生重複 id)與 `archive-size:`(月封存檔超過門檻)警示。
  `latest.json` 讀不到 → `noop`(站台看門狗 site_watchdog 會開單);`run-status.json` 讀不到或格式不符 → 開單。
- `deploy`:由 deploy-pages.yml 的 alert job 執行。部署失敗、或部署後站台的 `generatedAt` 沒有變成剛部署的 → 開單。

輸出兩行給 GITHUB_OUTPUT:`state=failing|healthy|noop`、`detail=<單行說明>`。本模組不參與判定、不寫檔;回放不載入它。
測試:tests/test_data_quality.py。執行:python -m collector.data_quality site|deploy
"""
import json
import os
import sys

from collector import rules_table as rt
from collector import site_watchdog

MIN_SOURCE_RATIO = rt.PARAMS["minSourceRatio"]
# run-status 的 warnings 是字串;以這些前綴開頭的才算資料品質問題,其餘(來源備註、改用備援…)不算
QUALITY_WARNING_PREFIXES = ("privacy:", "duplicate-id:", "source-stale:", "source-invalid:", "archive-size:")
WARNING_SHOWN = 160
MISMATCH = "run-status.json 沒有跟上本輪"


class _Unjudgeable(Exception):
    pass


def _count(status, key):
    value = status.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise _Unjudgeable(key)
    return value


def _strings(status, key):
    value = status.get(key)
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise _Unjudgeable(key)
    return value


def problems(latest, status):
    """回傳問題清單(空清單 = 資料品質正常)。兩個參數是已解析的物件;欄位缺漏或型別不對丟 `_Unjudgeable`。"""
    if not isinstance(latest, dict) or not isinstance(status, dict):
        raise _Unjudgeable("不是物件")
    stamp, status_stamp = latest.get("generatedAt"), status.get("generatedAt")     # 後者缺漏時就是「沒有跟上本輪」
    ok, total, unconfigured = (_count(status, k) for k in ("sourcesOk", "sourcesTotal", "sourcesUnconfigured"))
    errors, stale, warnings = (_strings(status, k) for k in ("criticalErrors", "criticalStale", "warnings"))
    usable = total - unconfigured
    if usable < 0:
        raise _Unjudgeable("sourcesUnconfigured")
    found = []
    if status_stamp != stamp:
        found.append(f"{MISMATCH}(generatedAt {status_stamp} ≠ latest.json 的 {stamp})")
    if errors:
        found.append("關鍵來源錯誤:" + "、".join(errors))
    if stale:
        found.append("關鍵來源長期沒有新資料:" + "、".join(stale))
    if usable == 0:
        found.append(f"沒有可用來源(總數 {total}、未設定 {unconfigured})")
    elif ok / usable < MIN_SOURCE_RATIO:
        found.append(f"可用來源比例 {ok}/{usable} = {ok / usable:.0%},低於門檻 {MIN_SOURCE_RATIO:.0%}")
    found += [w[:WARNING_SHOWN] for w in warnings if w.startswith(QUALITY_WARNING_PREFIXES)]
    return found


def _stamp_of(text):
    """`latest.json` 內容 → 它的 `generatedAt`;讀不到、不是物件或沒有這個欄位時回傳 None。"""
    try:
        data = json.loads(text)
    except (TypeError, ValueError, RecursionError):
        return None
    stamp = data.get("generatedAt") if isinstance(data, dict) else None
    return stamp if isinstance(stamp, str) else None


def decide(latest_text, status_text):
    """`site` 模式:兩個參數是公開站台兩個檔的內容(讀不到時為 None)。

    `latest.json` 讀不到 → `noop`(站台看門狗會開「站台過期」的單)。`latest.json` 讀得到但 `run-status.json`
    讀不到或格式不符 → `failing`:它缺席時公開守門不會擋,若當成 `noop`,這種狀態會永遠沒有人知道。"""
    if _stamp_of(latest_text) is None:
        return "noop", ""
    try:
        found = problems(json.loads(latest_text), json.loads(status_text))
    except (TypeError, ValueError, RecursionError, _Unjudgeable) as exc:
        reason = f"欄位 {exc} 缺漏或型別不符" if isinstance(exc, _Unjudgeable) else "讀不到或不是 JSON"
        return "failing", f"資料品質異常:公開站台的 run-status.json {reason},無法確認資料品質"
    if found:
        return "failing", "資料品質異常:" + ";".join(found)
    return "healthy", "資料品質恢復正常"


def decide_deploy(deploy_result, verify_result, live, run_url):
    """`deploy` 模式:`deploy`、`verify` 兩個 job 的結果與部署後核對的輸出(`matched`/`timeout`)。"""
    if deploy_result == "skipped":
        return "noop", ""
    if deploy_result != "success":
        return "failing", f"部署失敗(deploy job 的結果是 {deploy_result or '空的'});站台維持上一份,下一次觸發會部署完整的樹:{run_url}"
    if verify_result == "success" and live == "matched":
        return "healthy", f"部署完成,公開站台已是剛部署的資料:{run_url}"
    if verify_result == "success" and live == "timeout":
        return "failing", f"部署後核對逾時:公開站台的 generatedAt 沒有變成剛部署的那一份:{run_url}"
    return "failing", f"部署後核對沒有完成(verify job 的結果是 {verify_result or '空的'},核對輸出是「{live}」):{run_url}"


def _emit(key, value):
    line = f"{key}=" + " ".join(str(value).split())       # GITHUB_OUTPUT 一個鍵一行:值裡的換行壓成空白
    print(line.encode("utf-8", errors="replace").decode("utf-8"))


def _read_pair(read, url):
    return read(url)[0], read(_sibling(url, "run-status.json"))[0]


def _sibling(url, name):
    """同一個目錄下的另一個檔:…/data/latest.json → …/data/run-status.json。"""
    return url.rsplit("/", 1)[0] + "/" + name


def main(argv=None, env=None, *, read=site_watchdog.read_site):
    argv = sys.argv[1:] if argv is None else argv
    env = os.environ if env is None else env
    if argv == ["site"]:
        url = env.get("SITE_URL", "").strip()        # 沒設或讀不到時兩個內容都是 None → noop
        state, detail = decide(*_read_pair(read, url))
        if state == "failing" and MISMATCH in detail:      # 兩次讀取之間剛好有一次部署落地:再讀一次才算數
            state, detail = decide(*_read_pair(read, url))
    elif argv == ["deploy"]:
        state, detail = decide_deploy(*(env.get(k, "").strip() for k in ("DEPLOY_RESULT", "VERIFY_RESULT", "LIVE", "RUN_URL")))
    else:
        print("用法: python -m collector.data_quality site|deploy", file=sys.stderr)
        return 2
    _emit("state", state)
    _emit("detail", detail)
    return 0


if __name__ == "__main__":
    sys.exit(main())
