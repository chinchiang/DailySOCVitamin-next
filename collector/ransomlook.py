"""來源 `ransomlook`:RansomLook 勒索受害者監控(SPEC §4.2 T5、§4.1 S-9;只用標準函式庫)。

**時間戳**:API 的 `discovered` 是**不帶時區的盧森堡當地時間**(2026-10-05 對照 ransomware.live 同一宣稱的
UTC 時間,眾數差 +2~3 小時),以 UTC 解讀會讓宣稱時間晚於執行時間。已帶時區者照原樣採用。

**網址**:API 不提供逐筆貼文網址,項目一律落在 `/recent`;它是通用網址,不得作為合併鍵(`claims.is_generic_url`)。
**收集時不遮蔽** `victimName`:監控名單比對與宣稱歸屬要用原始內容,遮蔽留給寫檔出口(§10.3)。
"""
from datetime import timedelta

from collector import claims, dates, source_contract as sc

RECENT_API_URL = "https://www.ransomlook.io/api/recent/200"
RECENT_PAGE_URL = "https://www.ransomlook.io/recent"

SPEC = sc.SourceSpec("ransomlook", 5, "RansomLook 勒索受害者監控", "RansomLook leak-site monitor")


def parse_discovered(value, *, now=None):
    """`discovered` 欄位 → 帶時區(UTC)的 `datetime`;空值、無法解析、未來日期回 `None`。

    無時區的文字以盧森堡時間(歐盟夏令時間)解讀。春季不存在的那一小時視為夏令時間;秋季重複的那一小時
    文字無從區分,固定取第一次(夏令時間)。
    """
    return dates.parse_date(value, naive_tz=dates.LUXEMBOURG, now=now)


def _text(value):
    return claims._text(value)


def build_item(rec, posted):
    victim = _text(rec.get("post_title")).strip()
    group = _text(rec.get("group_name")).strip()
    return {
        "id": claims.claim_id(group, victim),
        "date": dates.to_iso(posted),
        "dateInferred": False,
        "title": f"{victim} — 遭 {group} 勒索集團公布於 leak site",
        "summary": _text(rec.get("description"))[:300],
        "url": RECENT_PAGE_URL,
        "tier": 5,
        "sourceKey": "ransomlook",
        "sources": [{"name": "RansomLook", "url": RECENT_PAGE_URL}],
        "tags": ["darkweb", "ransom", "leak"],
        "victimName": victim,
        "group": claims.norm_group(group),
    }


def _parse_listing(body):
    """回應 → 貼文(dict)清單。非清單、HTML、有資料列卻沒有任何可解析日期,都算該網址失敗(S-4、AC-S04)。
    只問「解析得出來嗎」:未來日期也算解析得出來,所以這裡不需要時區與 `now`。"""
    data = sc.parse_json_body(body, lambda d: isinstance(d, list))
    rows = [r for r in data if isinstance(r, dict)]
    return sc.require_parseable_dates(rows, lambda r: r.get("discovered"))


def collect(ctx, fetch, now):
    """來源函式(交給 `Run.collect`)。`fetch(url)` 回傳有 `.body` 與 `.status` 的物件。"""
    def tracked_fetch(url):
        response = fetch(url)
        ctx.http = getattr(response, "status", None)
        return response

    rows, _ = sc.fetch_with_fallback([RECENT_API_URL], tracked_fetch, _parse_listing)
    entries, listed = [], []
    for rec in rows:
        posted = parse_discovered(rec.get("discovered"), now=now)
        if posted is not None:
            listed.append(posted)
        if posted is not None and claims.victim_key(_text(rec.get("post_title"))):   # 沒有受害者名稱就不是宣稱
            entries.append((rec, posted))
    ctx.coverage = min(listed, default=None)      # 本輪清單涵蓋期(含窗口外者),雙聚合器交叉用
    cutoff = now - timedelta(days=claims.RANSOM_WINDOW_DAYS)
    result = sc.finalize_items(entries, date_of=lambda e: e[1], cutoff=cutoff)
    result.raw = len(rows)
    kept = ctx.apply(result)
    return [build_item(rec, posted) for rec, posted in kept]
