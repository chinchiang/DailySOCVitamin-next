"""`epss` 富化:替帶 CVE 的項目查 FIRST EPSS(SPEC §4.2 T3、§7.1 第 8 步;M4 第 06 張)。關鍵來源。只用標準函式庫。

它不產生項目,而是在**判定之前**替本輪收集到的、帶 `cve` 的項目(不只 KEV)補上 `epss`(0～1,四位小數)與
`epssMeta{scoreDate, modelVersion, source}`;規則 `R-EPSS-HIGH`(EPSS ≥ `params.epssHigh` → P2)靠它。
FIRST 有回應但沒有該 CVE 時,項目的 `epss` **留空**(不是 0),照常判定。
本輪**沒查成**的 CVE(整體失敗、該批失敗、該批沒輪到)沿用上一輪同一個 CVE 的分數(`scoreDate` 看得出是舊的):
否則查詢失敗的那一輪,靠 EPSS 撐住 P2 的卡會整批假降級、下一輪又假升級(M4 第 06 張的審查發現)。

FIRST 的 API 回應只有 `cve`、`epss`、`percentile`、`date`,**沒有模型版本**:`modelVersion` 照實標「未取得」
(舊系統用寫死的常數,會過期)。

查詢:只查格式正確的 CVE 編號(`CVE-年-至少四位數`;項目的 `cve` 來自外部 feed,帶空白、逗號、`&` 的值拼進網址會讓整批失敗
或把別的參數帶進請求;不合的不查並備註)。CVE 去重後每 100 個一批,批與批之間等 1 秒(沿用舊系統)。2026-11-29 的實測:線上 85 個 CVE 一批查完、0.3 秒、取得 83 個。

失敗的界線:單批失敗(抓不到、不是預期的結構)不讓其他批作廢;每一批都失敗 → 來源失敗;有回資料列卻沒有一列讀得懂(欄位改名)→ 來源失敗。
降級(狀態仍是 ok,健康表與 run-status 備註):部分批失敗、時間預算用完有批沒查、格式異常的列、
以及**覆蓋率低於 `params.epssMinCoverage`**(每批都回 200 卻只帶回少數 CVE;缺 EPSS 的 CVE 進不了 `R-EPSS-HIGH`,等於預測軌靜默停擺)。

健康表:原始筆數是查詢的 CVE 數,項目數是取得分數的 CVE 數。
"""
import re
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
_CVE = re.compile(r"CVE-[0-9]{4}-[0-9]{4,19}\Z")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


def _cve_text(item):
    cve = item.get("cve")
    return cve.strip().upper() if isinstance(cve, str) and cve.strip() else None


def _cve_of(item):
    """項目的 CVE 編號(大寫);沒有或格式不對就是 None。"""
    cve = _cve_text(item)
    return cve if cve and _CVE.match(cve) else None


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


def previous_scores(items):
    """上一輪的項目 → `{CVE: {"epss", "epssMeta"}}`(只收分數與 meta 都像樣的),給 `enrich(previous=…)` 沿用。"""
    out = {}
    for item in items:
        cve = _cve_of(item) if isinstance(item, dict) else None
        score = item.get("epss") if cve else None
        if isinstance(score, (int, float)) and not isinstance(score, bool) and 0 <= score <= 1 and isinstance(item.get("epssMeta"), dict):
            out[cve] = {"epss": score, "epssMeta": dict(item["epssMeta"])}
    return out


def enrich(ctx, fetch, items, *, now, sleep=time.sleep, previous=None):
    """來源函式(交給 `Run.collect`)。就地替 `items` 補 `epss`、`epssMeta`;回傳取得的 `[{cve, epss}]`(只供健康表計數)。
    `previous` 是 `previous_scores(上一輪的項目)`:本輪沒查成的 CVE 沿用它。"""
    cves = list(dict.fromkeys(c for c in (_cve_of(i) for i in items) if c))
    malformed = len({t for t in (_cve_text(i) for i in items) if t and not _CVE.match(t)})
    ctx.raw = len(cves)                                          # 沒有 CVE 時下面一批都沒有:不發請求、回空清單
    score_dates = []
    batches = [cves[n:n + BATCH_SIZE] for n in range(0, len(cves), BATCH_SIZE)]
    got, unasked, failed, skipped, bad_rows = {}, set(), [], 0, 0
    get = sc.tracked(fetch, ctx, expect="json")
    for n, batch in enumerate(batches):
        if ctx.budget.exhausted():
            skipped += 1
            unasked.update(batch)
            continue
        if n:
            sleep(BATCH_INTERVAL_SEC)
        try:
            response = get(f"{BASE_URL}?cve={','.join(batch)}", timeout=ctx.budget.timeout(REQUEST_TIMEOUT_SEC))
            rows = sc.parse_json_body(bytes(response.body), _is_reply)["data"]
        except Exception as exc:  # noqa: BLE001 —— 單批失敗不讓其他批作廢
            failed.append(f"{type(exc).__name__}: {exc}")
            unasked.update(batch)
            continue
        before = len(got)
        for row in rows:
            cve = row.get("cve").strip().upper() if isinstance(row, dict) and isinstance(row.get("cve"), str) else None
            score = _score(row.get("epss")) if cve else None
            if score is None:
                bad_rows += 1
            elif cve in batch:
                date = row.get("date").strip() if isinstance(row.get("date"), str) else ""
                if _DATE.match(date):
                    score_dates.append(date)
                got[cve] = (score, date if _DATE.match(date) else now.strftime("%Y-%m-%d"))
        if rows and len(got) == before:
            failed.append("非空回應沒有符合本批查詢的有效 EPSS 分數")
            unasked.update(batch)
    # 查詢清單與推定日期會逐輪改變，優先用來源實際提供的最新評分日期。
    ctx.progress = [max(score_dates)] if score_dates else [(k, v[0]) for k, v in got.items()]
    carried = {cve: (previous or {}).get(cve) for cve in unasked}
    carried = {cve: old for cve, old in carried.items()
               if isinstance(old, dict) and _score(old.get("epss")) is not None and not isinstance(old.get("epss"), str)
               and isinstance(old.get("epssMeta"), dict)}
    for item in items:                                            # 失敗時也先填:沒查成的沿用上一輪,判定才不會跟著查詢的成敗擺盪
        cve = _cve_of(item)
        if cve in got:
            item["epss"] = got[cve][0]
            item["epssMeta"] = {"scoreDate": got[cve][1], "modelVersion": MODEL_VERSION_UNKNOWN, "source": SOURCE_NAME}
        elif cve in carried:
            item["epss"] = carried[cve]["epss"]
            item["epssMeta"] = dict(carried[cve]["epssMeta"])
    attempted = len(batches) - skipped
    if attempted and len(failed) == attempted:
        raise sc.SourceFailure("bad_shape", f"{attempted} 批查詢全部失敗:{failed[0]}")
    if cves and len(got) < len(cves) * MIN_COVERAGE:              # 結論放前面:健康表只留備註的前幾百字
        ctx.note(f"覆蓋率偏低:只有 {len(got)}/{len(cves)} 個 CVE 取得 EPSS({len(got) / len(cves):.0%},低於 {MIN_COVERAGE:.0%})")
    if skipped:
        ctx.note(f"超過時間預算,{skipped}/{len(batches)} 批未查詢")
    if failed:
        ctx.note(f"{len(failed)}/{len(batches)} 批查詢失敗,該批 CVE 沒有新的 EPSS:{failed[0]}")
    if carried:
        ctx.note(f"{len(carried)} 個沒查成的 CVE 沿用上一輪的分數")
    if bad_rows:
        ctx.note(f"{bad_rows} 筆回應格式異常,已略過")
    if malformed:
        ctx.note(f"{malformed} 個 CVE 編號格式不對,未查詢")
    return [{"cve": cve, "epss": score} for cve, (score, _) in got.items()]
