"""站台過期看門狗(M3 第 02 張;SPEC §11、R-3、INV-54;AC-O05、AC-O07、AC-G06)。

由 watchdog.yml 每 6 小時執行。判準是**公開站台**上 `latest.json` 的 `generatedAt`——是產出,不是流程有沒有跑:
排程根本沒被觸發、或資料已合併但部署一直失敗時,收集工作流程自己的 alert job(collector/alert_state.py)都不會知道。
舊庫讀的是庫內的 `docs/data/latest.json`,看不出「已合併但沒部署」;這裡一律經 HTTPS 讀公開站台。

輸出兩行給 GITHUB_OUTPUT:`state=failing|healthy`、`detail=<單行說明>`;開單與關單由 tools/alert_issue.sh 做。
讀不到(取不到、不是 JSON、缺 `generatedAt`、不帶時區)一律算 `failing`:無法確認新鮮度時不得當成新鮮。

門檻在 `rules_table.PARAMS["siteStaleHours"]`。本模組不參與判定、回放不載入它。
測試:tests/test_site_watchdog.py。執行:SITE_URL=https://… python -m collector.site_watchdog
"""
import json
import os
import sys
import urllib.parse
from datetime import datetime, timezone

from collector import http_fetch
from collector import rules_table as rt

STALE_HOURS = rt.PARAMS["siteStaleHours"]


def decide(text, error, now):
    """回傳 (state, detail)。`text` 是公開站台 latest.json 的內容;`error` 不是 None 表示沒取到。"""
    if error is not None:
        return "failing", f"無法確認公開站台的新鮮度:取不到 latest.json({error})"
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return "failing", "無法確認公開站台的新鮮度:latest.json 不是 JSON"
    if not isinstance(data, dict):
        return "failing", "無法確認公開站台的新鮮度:latest.json 不是物件"
    stamp = data.get("generatedAt")
    if not isinstance(stamp, str) or not stamp:
        return "failing", "無法確認公開站台的新鮮度:latest.json 缺少 generatedAt"
    try:
        when = datetime.fromisoformat(stamp)
    except ValueError:
        return "failing", f"無法確認公開站台的新鮮度:generatedAt 無法解析({stamp})"
    if when.tzinfo is None:
        return "failing", f"無法確認公開站台的新鮮度:generatedAt 不帶時區({stamp})"
    hours = (now - when).total_seconds() / 3600
    if hours > STALE_HOURS:
        return "failing", f"公開站台超過 {STALE_HOURS} 小時沒有新資料:generatedAt {stamp},已 {hours:.1f} 小時"
    note = "(時間在未來,請檢查收集端的時鐘)" if hours < 0 else f",{hours:.1f} 小時前"
    return "healthy", f"公開站台的資料在 {STALE_HOURS} 小時內:generatedAt {stamp}{note}"


def read_site(url, *, fetch=http_fetch.fetch, now=None):
    """讀公開站台的 latest.json,回傳 (內容, 錯誤說明);恰有一個不是 None。只接受 https。"""
    if urllib.parse.urlsplit(url).scheme != "https":
        return None, "站台網址必須是 https"
    now = now or datetime.now(timezone.utc)
    buster = f"{'&' if '?' in url else '?'}cb={int(now.timestamp())}"       # 避開 Pages 的 CDN 快取
    try:
        return fetch(url + buster, expect="json").body.decode("utf-8", errors="replace"), None
    except Exception as exc:        # noqa: BLE001 —— 看門狗自己不得因為讀不到而崩潰;原因進告警單
        return None, " ".join(str(exc).split()) or type(exc).__name__


def _emit(key, value):
    print(f"{key}=" + " ".join(str(value).split()))      # GITHUB_OUTPUT 一個鍵一行:值裡的換行一律壓成空白


def main(env=None, *, read=read_site, now=None):
    env = os.environ if env is None else env
    now = now or datetime.now(timezone.utc)
    url = env.get("SITE_URL", "").strip()
    if not url:
        state, detail = "failing", "看門狗沒有設定 SITE_URL,無法檢查公開站台"
    else:
        state, detail = decide(*read(url, now=now), now)
        detail = f"{detail}({url})"
    _emit("state", state)
    _emit("detail", detail)
    return 0


if __name__ == "__main__":
    sys.exit(main())
