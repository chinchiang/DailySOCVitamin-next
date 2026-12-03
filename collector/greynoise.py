"""來源 `greynoise`:正確回報「未設定」(SPEC §4.2 T3、§4.3;M4 第 11 張)。非關鍵來源。只用標準函式庫。

擁有者 2026-11-29 決定不訂 GreyNoise 付費方案(社群方案沒有 CVE 端點),富化不實作,留到有付費方案時另開票。
本模組只回報組態狀態,不產生項目。
"""
import os

from collector import http_fetch, source_contract as sc

SPEC = sc.SourceSpec("greynoise", 3, "GreyNoise 掃描噪音過濾", "GreyNoise noise filter")
KEY_ENV = "GREYNOISE_API_KEY"
CANARY_CVE = "CVE-2024-3400"     # PAN-OS;GreyNoise 一定有紀錄,所以 404 代表方案不含 CVE 端點,不是查無資料
CANARY_URL = f"https://api.greynoise.io/v3/cves/{CANARY_CVE}"
REQUEST_TIMEOUT_SEC = 30
COMMUNITY_STATUSES = (402, 403, 404)     # 社群方案打 CVE 端點的回應(SPEC §4.2:視為 `unconfigured`)
NO_KEY = f"未設定 {KEY_ENV};擁有者 2026-11-29 決定不訂付費方案(社群方案沒有 CVE 端點),富化未實作"


def api_key(environ=None):
    return (os.environ if environ is None else environ).get(KEY_ENV, "").strip()


def secrets(environ=None):
    """交給 `Run.collect(…, secrets=…)`:備註與錯誤訊息裡的金鑰會被遮掉。"""
    key = api_key(environ)
    return (key,) if key else ()


class KeyRejected(Exception):
    """金絲雀查詢回 401:記 `error`(不是 `unconfigured`),要擁有者更新金鑰。類別名稱會出現在健康列,一眼看出是金鑰被拒。"""


def collect(ctx, fetch, *, environ=None):
    key = api_key(environ)
    if not key:
        raise sc.Unconfigured(NO_KEY)
    get = sc.tracked(fetch, ctx, expect="json")
    try:
        get(CANARY_URL, timeout=ctx.budget.timeout(REQUEST_TIMEOUT_SEC), auth_headers={"key": key})
    except http_fetch.FetchError as err:
        if err.status == 401:
            raise KeyRejected(f"金鑰無效或已過期,請更新 {KEY_ENV}(金絲雀查詢 HTTP 401)") from None
        if err.status in COMMUNITY_STATUSES:
            raise sc.Unconfigured("金鑰有效但為社群方案,沒有 CVE 端點;富化需付費方案"
                                  f"(擁有者 2026-11-29 決定不訂),未實作(金絲雀查詢 HTTP {err.status})") from None
        raise
    raise sc.Unconfigured("金鑰可用 CVE 端點,但富化未實作")       # 富化留到有付費方案時另開票;不記 `ok`,免得看起來有資料
