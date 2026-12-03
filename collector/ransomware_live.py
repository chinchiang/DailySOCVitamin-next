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
TAIWAN = "TW"                                                   # 臺灣的國別代碼(臺灣補收清單與補國別都用它)
TAIWAN_API_URL = f"https://api.ransomware.live/v2/countryvictims/{TAIWAN}"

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


def _blank(value):
    """缺值:沒有、`None`、空字串或只有空白。第三方欄位型別不定,先轉字串再判斷。"""
    return not _text(value).strip()


def _tw_record(rec):
    """countryvictims 端點的欄位名稱與 recentvictims 不同(2026-11-11 實測):受害者是 `post_title`、集團是
    `group_name`。對成 recentvictims 的名稱後走同一條路;舊名稱(`victim`、`group`)仍優先接受。
    國別缺漏時補 TW;`post_url` 是 .onion,不採用(逐筆網址照舊由名稱與集團組出)。"""
    def first(*keys):
        return next((rec.get(k) for k in keys if not _blank(rec.get(k))), None)
    return {**rec,
            "victim": first("victim", "post_title"),
            "group": first("group", "group_name"),
            "country": TAIWAN if _blank(rec.get("country")) else rec.get("country")}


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
    get = sc.tracked(fetch, ctx, expect="json")

    rows, _ = sc.fetch_with_fallback([RECENT_API_URL], get, _parse_listing)
    # 最新清單只涵蓋約 4~5 天:排程延遲或斷輪時,窗口內的臺灣受害者會整批漏收。以國別端點補收;
    # 失敗只記備註,不影響主清單(HTTP 狀態只記主清單的;抓取層的備援說明照樣進備註)。
    try:
        tw_rows, _ = sc.fetch_with_fallback([TAIWAN_API_URL], sc.tracked(fetch, ctx, expect="json", record_http=False),
                                          _parse_listing)
    except Exception as exc:  # noqa: BLE001
        ctx.note(f"臺灣受害者補充查詢(countryvictims/TW)失敗,僅有最新清單:{exc}")
        tw_rows = []
    cutoff = now - timedelta(days=claims.RANSOM_WINDOW_DAYS)
    entries, tw_in_window, listed, relisted = [], 0, [], 0
    recent_at = {}                                            # 宣稱 id → 該宣稱在 entries 的位置
    for rec in rows:
        posted = dates.parse_date(_posted_text(rec), now=now)
        if posted is not None:
            listed.append(posted)
        claim = _claim_id(rec)
        if posted is None or claim is None:                   # 沒有受害者名稱就不是宣稱
            continue
        if claim not in recent_at:
            recent_at[claim] = len(entries)
            entries.append((rec, posted))
            continue
        # 同一宣稱在最新清單重複列出:只留一筆(兩筆同 id 會讓資料 PR 的驗證失敗而卡住收集;M3 第 04 張)。
        # 留日期較新的(重新上架的宣稱仍在視窗內),同時間留先出現的;位置不動。留下的那筆缺國別時,用被併掉那筆的補
        relisted += 1
        at = recent_at[claim]
        kept, dropped = (entries[at], (rec, posted)) if posted <= entries[at][1] else ((rec, posted), entries[at])
        if _blank(kept[0].get("country")) and not _blank(dropped[0].get("country")):
            kept = ({**kept[0], "country": dropped[0].get("country")}, kept[1])
        entries[at] = kept
    if relisted:
        ctx.note(f"最新清單有 {relisted} 筆重複列出的宣稱,已各併成一筆(保留日期較新者)")
    seen = set()                                              # 只記補充清單自己加進來的(主清單的在 recent_at)
    tw_nameless = 0
    for rec in tw_rows:
        rec = _tw_record(rec)
        posted = dates.parse_date(_posted_text(rec), now=now)
        if posted is None:
            continue
        tw_in_window += posted >= cutoff
        claim = _claim_id(rec)
        tw_nameless += claim is None and posted >= cutoff
        if claim in recent_at:                                # 同一宣稱同時在兩個清單時,保留最新清單的紀錄,
            kept, kept_at = entries[recent_at[claim]]         # 只在它缺國別時補 TW(已有的國別保留)
            if _blank(kept.get("country")):
                entries[recent_at[claim]] = ({**kept, "country": TAIWAN}, kept_at)
        elif claim is not None and claim not in seen:
            seen.add(claim)
            entries.append((rec, posted))
    if tw_nameless:                                           # 欄位名稱改變時才不會無聲無息地一筆都收不到
        ctx.note(f"臺灣補收 {tw_nameless} 筆缺受害者名稱,已略過")
    # 涵蓋期只看最新清單(含窗口外者):國別端點回臺灣全期紀錄,算進來會把涵蓋期誤判得很長
    ctx.coverage = min(listed, default=None)
    result = sc.finalize_items(entries, date_of=lambda e: e[1], cutoff=cutoff)
    # 國別端點回臺灣全期紀錄:raw 只計窗口內者,與保留筆數同一口徑
    result.raw = len(rows) + tw_in_window
    kept = ctx.apply(result)
    return [build_item(rec, posted) for rec, posted in kept]
