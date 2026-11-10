"""來源 `ransomware_live`:Ransomware.live 勒索受害者監控(SPEC §4.2 T5;只用標準函式庫)。

**網址**:逐筆網址是 `https://www.ransomware.live/id/` + base64(「受害者名稱@集團」),以**原始**名稱與集團名組出。
它等於把名稱原樣放進網址,所以寫檔出口遮蔽時會改回首頁(`pii.mask_item`);收集時不遮蔽(§10.3)。
**收集時不遮蔽** `victimName`:監控名單比對與宣稱歸屬要用原始內容。
"""
import base64
from datetime import timedelta

from collector import claims, dates, source_contract as sc

HOME_URL = "https://www.ransomware.live"
RECENT_API_URL = "https://api.ransomware.live/v2/recentvictims"
TAIWAN_API_URL = "https://api.ransomware.live/v2/countryvictims/TW"

SPEC = sc.SourceSpec("ransomware_live", 5, "Ransomware.live 勒索受害者監控", "Ransomware.live leak-site monitor")


def _text(value):
    return claims._text(value)


def claim_url(victim, group):
    """逐筆頁面網址。"""
    token = base64.b64encode(f"{victim}@{group}".encode("utf-8")).decode("ascii")
    return f"{HOME_URL}/id/{token}"


def build_item(rec, posted):
    victim = _text(rec.get("victim")).strip()
    group = _text(rec.get("group")).strip()
    return {
        "id": claims.claim_id(group, victim),
        "date": dates.to_iso(posted),
        "dateInferred": False,
        "title": f"{victim} — 遭 {group} 勒索集團公布於 leak site",
        "summary": _text(rec.get("description"))[:300],
        "url": _text(rec.get("url")).strip() or claim_url(victim, group),
        "tier": 5,
        "sourceKey": "ransomware_live",
        "sources": [{"name": "Ransomware.live", "url": HOME_URL}],
        "tags": ["darkweb", "ransom", "leak"],
        "victimName": victim,
        "victimCountry": _text(rec.get("country")).strip().upper() or None,
        "group": claims.norm_group(group),
    }


def _victim_list(data):
    """回應可以是清單,或 `{"victims": [...]}`;其他形狀回 `None`。"""
    if isinstance(data, dict):
        data = data.get("victims")
    return data if isinstance(data, list) else None


def _posted_text(rec):
    """日期欄位依序取第一個非空的:discovered、published、attackdate。"""
    return rec.get("discovered") or rec.get("published") or rec.get("attackdate")


def _claim_id(rec):
    return claims.claim_id(_text(rec.get("group")), _text(rec.get("victim")))


def _parse_listing(body):
    """只問「解析得出來嗎」:未來日期也算解析得出來,所以這裡不需要 `now`。"""
    data = sc.parse_json_body(body, lambda d: _victim_list(d) is not None)
    rows = [r for r in _victim_list(data) if isinstance(r, dict)]
    return sc.require_parseable_dates(rows, _posted_text)


def collect(ctx, fetch, now):
    """來源函式(交給 `Run.collect`)。`fetch(url)` 回傳有 `.body` 與 `.status` 的物件。"""
    def tracked_fetch(url):
        response = fetch(url)
        ctx.http = getattr(response, "status", None)
        return response

    rows, _ = sc.fetch_with_fallback([RECENT_API_URL], tracked_fetch, _parse_listing)
    # 最新清單只涵蓋約 4~5 天:排程延遲或斷輪時,窗口內的臺灣受害者會整批漏收。以國別端點補收;
    # 失敗只記備註,不影響主清單(HTTP 狀態只記主清單的)。
    try:
        tw_rows, _ = sc.fetch_with_fallback([TAIWAN_API_URL], fetch, _parse_listing)
    except Exception as exc:  # noqa: BLE001
        ctx.note(f"臺灣受害者補充查詢(countryvictims/TW)失敗,僅有最新清單:{exc}")
        tw_rows = []
    cutoff = now - timedelta(days=claims.RANSOM_WINDOW_DAYS)
    entries, seen, tw_in_window, listed = [], set(), 0, []
    for rec in rows:
        posted = dates.parse_date(_posted_text(rec), now=now)
        if posted is not None:
            listed.append(posted)
        claim = _claim_id(rec)
        if posted is not None and claim is not None:          # 沒有受害者名稱就不是宣稱
            entries.append((rec, posted))
            seen.add(claim)
    for rec in tw_rows:
        rec = {**rec, "country": rec.get("country") or "TW"}
        posted = dates.parse_date(_posted_text(rec), now=now)
        if posted is None:
            continue
        tw_in_window += posted >= cutoff
        claim = _claim_id(rec)
        if claim is not None and claim not in seen:           # 同一宣稱同時在兩個清單時,保留最新清單的紀錄
            seen.add(claim)
            entries.append((rec, posted))
    # 涵蓋期只看最新清單(含窗口外者):國別端點回臺灣全期紀錄,算進來會把涵蓋期誤判得很長
    ctx.coverage = min(listed, default=None)
    result = sc.finalize_items(entries, date_of=lambda e: e[1], cutoff=cutoff)
    # 國別端點回臺灣全期紀錄:raw 只計窗口內者,與保留筆數同一口徑
    result.raw = len(rows) + tw_in_window
    kept = ctx.apply(result)
    return [build_item(rec, posted) for rec, posted in kept]
