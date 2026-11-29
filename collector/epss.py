"""`epss` 富化:替帶 CVE 的項目查 FIRST EPSS(SPEC §4.2 T3、§7.1 第 8 步;M4 第 06 張)。關鍵來源。只用標準函式庫。

它不產生項目,而是在**判定之前**替本輪收集到的、帶 `cve` 的項目(不只 KEV)補上 `epss`(0～1,四位小數)與
`epssMeta{scoreDate, modelVersion, source}`;規則 `R-EPSS-HIGH`(EPSS ≥ `params.epssHigh` → P2)靠它。
查不到分數的項目 `epss` **留空**(不是 0),照常判定。

FIRST 的 API 回應只有 `cve`、`epss`、`percentile`、`date`,**沒有模型版本**:`modelVersion` 照實標「未取得」
(舊系統用寫死的常數,會過期)。

查詢:CVE 去重後每 100 個一批,批與批之間等 1 秒(沿用舊系統)。2026-11-29 的實測:線上 85 個 CVE 一批查完、0.3 秒、取得 83 個。

失敗的界線:單批失敗(抓不到、不是預期的結構)不讓其他批作廢;每一批都失敗 → 來源失敗;有回資料列卻沒有一列讀得懂(欄位改名)→ 來源失敗。
降級(狀態仍是 ok,健康表與 run-status 備註):部分批失敗、時間預算用完有批沒查、格式異常的列、
以及**覆蓋率低於 `params.epssMinCoverage`**(每批都回 200 卻只帶回少數 CVE;缺 EPSS 的 CVE 進不了 `R-EPSS-HIGH`,等於預測軌靜默停擺)。

健康表:原始筆數是查詢的 CVE 數,項目數是取得分數的 CVE 數。
"""
import time

from collector import rules_table as rt, source_contract as sc

SPEC = sc.SourceSpec("epss", 3, "FIRST EPSS 利用機率", "FIRST EPSS Exploit Prediction")
BASE_URL = "https://api.first.org/data/v1/epss"
MIN_COVERAGE = rt.PARAMS["epssMinCoverage"]
BATCH_SIZE = 100
BATCH_INTERVAL_SEC = 1
REQUEST_TIMEOUT_SEC = 30
MODEL_VERSION_UNKNOWN = "未取得"
SOURCE_NAME = "FIRST EPSS API"


def _cve_of(item):
    cve = item.get("cve")
    return cve.strip().upper() if isinstance(cve, str) and cve.strip() else None


def _is_reply(data):
    return isinstance(data, dict) and isinstance(data.get("data"), list)


def _score(value):
    """`"0.930340000"` → 0.9303;不是 0～1 的數字就是 None。"""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        score = float(value)
    except ValueError:
        return None
    return round(score, 4) if 0 <= score <= 1 else None


def enrich(ctx, fetch, items, *, now, sleep=time.sleep):
    """來源函式(交給 `Run.collect`)。就地替 `items` 補 `epss`、`epssMeta`;回傳取得的 `[{cve, epss}]`(只供健康表計數)。"""
    cves = list(dict.fromkeys(c for c in (_cve_of(i) for i in items) if c))
    ctx.raw = len(cves)                                          # 沒有 CVE 時下面一批都沒有:不發請求、回空清單
    wanted = set(cves)
    batches = [cves[n:n + BATCH_SIZE] for n in range(0, len(cves), BATCH_SIZE)]
    got, failed, skipped, bad_rows, seen_rows = {}, [], 0, 0, 0
    for n, batch in enumerate(batches):
        if ctx.budget.exhausted():
            skipped += 1
            continue
        if n:
            sleep(BATCH_INTERVAL_SEC)
        try:
            response = fetch(f"{BASE_URL}?cve={','.join(batch)}", timeout=ctx.budget.timeout(REQUEST_TIMEOUT_SEC))
            ctx.http = getattr(response, "status", None)
            rows = sc.parse_json_body(bytes(response.body), _is_reply)["data"]
        except Exception as exc:  # noqa: BLE001 —— 單批失敗不讓其他批作廢
            failed.append(f"{type(exc).__name__}: {exc}")
            continue
        seen_rows += len(rows)
        for row in rows:
            cve = row.get("cve").strip().upper() if isinstance(row, dict) and isinstance(row.get("cve"), str) else None
            score = _score(row.get("epss")) if cve else None
            if score is None:
                bad_rows += 1
            elif cve in wanted:
                date = row.get("date") if isinstance(row.get("date"), str) and row["date"].strip() else now.strftime("%Y-%m-%d")
                got[cve] = (score, date.strip())
    attempted = len(batches) - skipped
    if attempted and len(failed) == attempted:
        raise sc.SourceFailure("bad_shape", f"{attempted} 批查詢全部失敗:{failed[0]}")
    if seen_rows and seen_rows == bad_rows:
        raise sc.SourceFailure("bad_shape", f"{seen_rows} 列回應都沒有可讀的 cve 與 epss 欄位")
    if len(got) < len(cves) * MIN_COVERAGE:                       # 結論放前面:健康表只留備註的前幾百字
        ctx.note(f"覆蓋率偏低:只有 {len(got)}/{len(cves)} 個 CVE 取得 EPSS({len(got) / len(cves):.0%},低於 {MIN_COVERAGE:.0%})")
    if skipped:
        ctx.note(f"超過時間預算,{skipped}/{len(batches)} 批未查詢")
    if failed:
        ctx.note(f"{len(failed)}/{len(batches)} 批查詢失敗,該批 CVE 沒有 EPSS:{failed[0]}")
    if bad_rows:
        ctx.note(f"{bad_rows} 筆回應格式異常,已略過")
    for item in items:
        hit = got.get(_cve_of(item))
        if hit:
            item["epss"] = hit[0]
            item["epssMeta"] = {"scoreDate": hit[1], "modelVersion": MODEL_VERSION_UNKNOWN, "source": SOURCE_NAME}
    return [{"cve": cve, "epss": score} for cve, (score, _) in got.items()]
