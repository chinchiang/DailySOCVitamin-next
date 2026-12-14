"""來源 `nvd`:NVD 近日發布的重大漏洞(SPEC §4.2 T1、§4.3;M4 第 05 張)。關鍵來源。只用標準函式庫。

查 NVD REST API「近 3 天發布」的 CVE,只看 CVSS ≥ 9(`params.cvssCritical`)。擁有者 2026-11-29 裁示,兩項都照舊系統:
  - **個別列出**的只有命中邊界設備/OT 關鍵字或監控名單公司的,由新到舊最多 10 筆(`params.nvdCap`);其餘只算進彙總數字。
    (2026-11-29 的真實回應:3 天 874 筆、CVSS ≥ 9 的 64 筆、其中命中的 7 筆。)
  - **彙總卡每天一張**:「NVD:近 3 日新增 N 筆 CVSS≥9.0 重大漏洞」,id 含臺北的日期(與舊封存相同);NVD 是連續發布,沒有「一批」。

分頁(SPEC §4.2):API 依發布時間由舊到新回傳,單頁 2,000 筆。首頁之後依 `totalResults` 由新到舊再抓,最多 4 頁;
頁與頁之間沒金鑰等 6 秒、有 `NVD_API_KEY` 等 0.6 秒(NIST 的速率限制)。頁數上限、時間預算或單頁失敗造成的缺頁,保住已取得的
(最新的優先)並在健康表備註「覆蓋率偏低」——不記全綠,也不讓已取得的頁作廢。備註的結論寫在最前面(健康表只留前 300 字)。
已知限制:`http_fetch` 對單頁的重試(含換瀏覽器標頭再試)不受頁間等待約束,一頁遇到限速時短時間內會多打幾次;目前 3 天的量一頁就取完。

金鑰只是提速:沒有照常收集。金鑰放在 `apiKey` 標頭(只送給原來源,跨來源轉址不轉送,由 `http_fetch` 負責);不進網址、日誌與輸出
(`secrets()` 交給 `Run.collect` 遮蔽)。

失敗的界線:首頁抓不到、不是 JSON、沒有 `vulnerabilities` 清單、有資料卻沒有任何一筆帶 CVE 編號或可讀的日期 → 來源失敗。
NVD 沒有第二個端點,所以沒有備援網址。回應超過 10 MB 由 `http_fetch` 拒收(一頁 2,000 筆約 6 MB)。

分數取 CVSS v4.0、v3.1、v3.0 各筆評分的最高值,不分 NVD 自評或通報單位自評(新發布的 CVE 多半只有後者);v2 不算。
被駁回(`vulnStatus = Rejected`)的不算。查詢時間用 UTC(舊系統用臺北時間並標 +08:00,是同一段時間)。
"""
import os
import time
from datetime import timedelta
from urllib.parse import urlencode

from collector import dates, rules_table as rt, source_contract as sc
from collector.ids import make_id

SPEC = sc.SourceSpec("nvd", 1, "NVD 國家漏洞資料庫(CVSS≥9)", "NVD critical CVEs (CVSS≥9)")
BASE_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
DETAIL_URL = "https://nvd.nist.gov/vuln/detail/"
SEARCH_URL = "https://nvd.nist.gov/vuln/search"
KEY_ENV = "NVD_API_KEY"
WINDOW_DAYS = rt.PARAMS["nvdWindowDays"]
CAP = rt.PARAMS["nvdCap"]
CRITICAL = rt.PARAMS["cvssCritical"]
PAGE_SIZE = 2000                  # API 的上限
MAX_EXTRA_PAGES = 4               # 首頁之外最多再抓幾頁(共 10,000 筆,遠高於 3 天的發布量)
INTERVAL_SEC = 6                  # 沒有金鑰:每 30 秒 5 次
KEYED_INTERVAL_SEC = 0.6          # 有金鑰:每 30 秒 50 次
PAGE_TIMEOUT_SEC = 60
SUMMARY_MAX = 400
SOURCE_NAME = "NVD"
_METRICS = ("cvssMetricV40", "cvssMetricV31", "cvssMetricV30")
_STAMP = "%Y-%m-%dT%H:%M:%S.000+00:00"


def api_key(environ=None):
    return (os.environ if environ is None else environ).get(KEY_ENV, "").strip()


def secrets(environ=None):
    """交給 `Run.collect(…, secrets=…)`:備註與錯誤訊息裡的金鑰會被遮掉。"""
    key = api_key(environ)
    return (key,) if key else ()


def query_url(now, start_index=0):
    params = {"pubStartDate": (now - timedelta(days=WINDOW_DAYS)).astimezone(dates.UTC).strftime(_STAMP),
              "pubEndDate": now.astimezone(dates.UTC).strftime(_STAMP), "resultsPerPage": PAGE_SIZE}
    if start_index:
        params["startIndex"] = start_index
    return f"{BASE_URL}?{urlencode(params)}"


def _is_page(data):
    return isinstance(data, dict) and isinstance(data.get("vulnerabilities"), list)


def score_of(cve):
    """CVSS v4.0/v3.1/v3.0 各筆評分的最高分;沒有可用的分數就是 None。"""
    metrics = cve.get("metrics") if isinstance(cve.get("metrics"), dict) else {}
    best = None
    for key in _METRICS:
        for entry in metrics.get(key) if isinstance(metrics.get(key), list) else []:
            data = entry.get("cvssData") if isinstance(entry, dict) else None
            score = data.get("baseScore") if isinstance(data, dict) else None
            if isinstance(score, (int, float)) and not isinstance(score, bool) and 0 <= score <= 10:
                best = float(score) if best is None else max(best, float(score))
    return best


def _description(cve):
    rows = cve.get("descriptions") if isinstance(cve.get("descriptions"), list) else []
    return next((d["value"].strip() for d in rows if isinstance(d, dict) and d.get("lang") == "en" and isinstance(d.get("value"), str)), "")


def collect(ctx, fetch, now, watchlist, *, environ=None, sleep=time.sleep):
    """來源函式(交給 `Run.collect`)。`fetch(url, timeout=…, auth_headers=…, expect=…)` 回傳有 `.body` 與 `.status` 的物件。"""
    key = api_key(environ)
    interval = KEYED_INTERVAL_SEC if key else INTERVAL_SEC
    extra = {"auth_headers": {"apiKey": key}} if key else {}

    get = sc.tracked(fetch, ctx, expect="json")

    def page(start_index):
        response = get(query_url(now, start_index), timeout=ctx.budget.timeout(PAGE_TIMEOUT_SEC), **extra)
        return sc.parse_json_body(bytes(response.body), _is_page)

    first = page(0)
    rows = list(first["vulnerabilities"])
    reported = first.get("totalResults")
    readable = isinstance(reported, int) and not isinstance(reported, bool) and reported >= len(rows)
    total = reported if readable else len(rows)
    if readable and total and not rows:
        raise sc.SourceFailure("bad_shape", f"NVD 回報 {total} 筆,首頁卻是空的")
    starts = list(range(len(rows), total, PAGE_SIZE))
    missing, failures = 0, []
    for n, start in enumerate(reversed(starts)):                  # API 由舊到新排:從最後一頁(最新)往回抓
        if n >= MAX_EXTRA_PAGES or ctx.budget.exhausted() or ctx.budget.left() < interval:
            missing = len(starts) - n
            break
        sleep(interval)
        try:
            rows.extend(page(start)["vulnerabilities"])
        except Exception as exc:  # noqa: BLE001 —— 單頁失敗不讓已取得的頁作廢
            failures.append(f"startIndex {start}:{type(exc).__name__}: {exc}")
    # 結論放最前面:健康表與 run-status 只留備註的前幾百字,逐頁的錯誤訊息很長時不能把「覆蓋率偏低」擠掉
    if failures:
        ctx.note(f"覆蓋率偏低:NVD 回報 {total} 筆,{len(failures)} 頁取得失敗,部分 CVE 可能缺漏")
    if missing:
        ctx.note(f"覆蓋率偏低:NVD 回報 {total} 筆,{missing} 頁未取得(頁數上限或時間預算);已先取最新的幾頁")
    if not readable and len(rows) >= PAGE_SIZE:
        ctx.note(f"覆蓋率偏低:首頁已滿 {PAGE_SIZE} 筆但讀不到總筆數,無法分頁")
    for failure in failures:
        ctx.note(failure)
    ctx.raw = total

    cves = {}
    for row in rows:
        cve = row.get("cve") if isinstance(row, dict) else None
        if isinstance(cve, dict) and isinstance(cve.get("id"), str) and cve["id"].startswith("CVE-"):
            cves.setdefault(cve["id"], cve)                       # 分頁之間總數變動時同一筆可能出現兩次
    if rows and not cves:
        raise sc.SourceFailure("bad_shape", f"{len(rows)} 筆資料都沒有 CVE 編號")
    sc.require_parseable_dates(list(cves.values()), lambda cve: cve.get("published"), now=now)

    critical = []
    for cve in cves.values():
        score = score_of(cve)
        if score is not None and score >= CRITICAL and cve.get("vulnStatus") != "Rejected":
            critical.append((cve, score, dates.parse_date(cve.get("published"), now=now)))
    critical.sort(key=lambda entry: (entry[2] is None, -(entry[2].timestamp() if entry[2] else 0)))   # 由新到舊;日期讀不到的排最後
    matched = [entry for entry in critical if _relevant(entry[0], watchlist)]
    if len(matched) > CAP:
        ctx.truncated = len(matched) - CAP
        ctx.note(f"命中邊界設備/OT/監控名單的重大漏洞超過上限 {CAP} 筆,只列最新的 {CAP} 筆(另有 {ctx.truncated} 筆只計入彙總)")
    items = [_item(cve, score, when, now) for cve, score, when in matched[:CAP]]
    if critical:
        ctx.progress = [(cve["id"], score, cve.get("published")) for cve, score, _ in critical]
        items.append(_summary_card(len(critical), now))
    return items


def _summary(cve):
    return _description(cve)[:SUMMARY_MAX].strip()


def _relevant(cve, watchlist):
    text = f"{cve['id']} {_summary(cve)}"                         # 與項目帶出去的文字相同:判定層只看得到這一段
    return bool(watchlist.kw_hit(text, "edge") or watchlist.kw_hit(text, "ot") or watchlist.match(text))


def _item(cve, score, when, now):
    url = DETAIL_URL + cve["id"]
    return {
        "id": make_id("nvd", cve["id"]),                         # 與舊系統相同
        "date": dates.to_iso(when or now),
        "dateInferred": when is None,
        "title": f"{cve['id']} — CVSS {score:.1f} 重大漏洞",
        "summary": _summary(cve),
        "url": url,
        "tier": SPEC.tier,
        "sourceKey": SPEC.key,
        "sources": [{"name": SOURCE_NAME, "url": url}],
        "tags": ["vuln"],
        "cve": cve["id"],
        "cvss": score,
    }


def _summary_card(count, now):
    return {
        "id": make_id("nvd-summary", dates.to_taipei(now).strftime("%Y-%m-%d")),      # 每個臺北日一張(與舊系統相同)
        "date": dates.to_iso(now),
        "dateInferred": False,
        "title": f"NVD:近 {WINDOW_DAYS} 日新增 {count} 筆 CVSS≥{CRITICAL:.1f} 重大漏洞",
        "summary": "彙總項。個別列出者為命中邊界設備/OT/監控名單關鍵字之項目;其餘請至 NVD 查詢。",
        "url": SEARCH_URL,
        "tier": SPEC.tier,
        "sourceKey": SPEC.key,
        "sources": [{"name": SOURCE_NAME, "url": SEARCH_URL}],
        "tags": ["vuln", "summary"],
    }
