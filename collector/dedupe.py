"""跨來源去重(SPEC §6.10、§7.1 第 14 步;只用標準函式庫)。

同一則情資被多個來源收錄時只留一張卡:
- 去重鍵:正規化後的非通用網址、(CVE,只限 `cisa_kev`／`euvd`／`nvd`)、(來源, 正規化標題,且日期相差在
  `incidentMergeDays` 天內;決議 E6)。通用網址(`claims.is_generic_url`)不當鍵,否則 99 筆宣稱會併成一張。
- 保留優先來源的卡(`SOURCE_PRECEDENCE`;不在表裡的來源同級,先出現的留下)。
- 被併入者:`sources` 依(名稱, 網址)併入;**不增加 `corroboration`**(同一事實被多方收錄 ≠ 獨立佐證);缺漏欄位補入;
  `tags`、`sourceTags` 聯集;id 記進 `mergedIds`(確認清單、升降級、事件與封存都把它當主卡的別名;決議 E5)。
- 有併入的主卡先剝衍生標籤,再以現行規則重判(決議 E1、E7;AC-D03 要求與直接以合併後內容判定相同)。

本模組屬判定層(決議 E3):它決定留下幾張卡與合併後的標籤,進而影響優先序與計數。不改動輸入。
"""
import re
from datetime import timedelta
from urllib.parse import urlsplit

from collector import claims, dates, judgment, rules_table as rt

SOURCE_PRECEDENCE = ("cisa_kev", "euvd", "nvd", "twcert", "psirt_msrc", "psirt_fortinet", "cisa_ics")
CVE_SOURCES = frozenset({"cisa_kev", "euvd", "nvd"})
FILL_FIELDS = ("cvss", "epss", "epssMeta", "kevDueDate", "kevRequiredAction", "assets", "cve")
TITLE_WINDOW = timedelta(days=rt.PARAMS["incidentMergeDays"])
_MISSING_VALUES = (None, "")
_RANK = {k: n for n, k in enumerate(SOURCE_PRECEDENCE)}


# 追蹤參數(M3 第 15 張;擁有者 2026-11-27 裁示,改決議 E2):同一篇文章帶不同的追蹤參數仍是同一篇。
# 只去掉這裡列的;其餘查詢參數照原樣保留(順序、重複、編碼都不動)。名稱不分大小寫
TRACKING_PREFIXES = ("utm_",)
TRACKING_NAMES = frozenset({"fbclid", "gclid", "dclid", "msclkid", "mc_cid", "mc_eid", "igshid"})


def _is_tracking(pair):
    name = pair.split("=", 1)[0].lower()
    return name.startswith(TRACKING_PREFIXES) or name in TRACKING_NAMES


def url_key(url):
    """去重用的網址(決議 E2):忽略協定、`www.`、主機大小寫、結尾斜線、片段與追蹤參數;其餘查詢字串與路徑大小寫保留。
    通用網址或無法使用的網址回傳 None。"""
    if not isinstance(url, str) or not url.strip() or claims.is_generic_url(url):
        return None
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")
    if not host:
        return None
    query = "&".join(pair for pair in parts.query.split("&") if pair and not _is_tracking(pair))
    return host + parts.path.rstrip("/") + (f"?{query}" if query else "")


def title_key(title):
    return re.sub(r"\W+", " ", title.lower()).strip() if isinstance(title, str) else ""


def exact_keys(item):
    """不帶時間條件的鍵:網址、CVE。"""
    keys = []
    url = url_key(item.get("url"))
    if url:
        keys.append(("url", url))
    if item.get("cve") and item.get("sourceKey") in CVE_SOURCES:
        keys.append(("cve", str(item["cve"]).upper()))
    return keys


def _title_of(item):
    """標題鍵與日期;沒有標題或日期讀不到時回傳 None(決議 E6)。"""
    title = title_key(item.get("title"))
    when = dates.parse_date(item.get("date")) if isinstance(item.get("date"), str) else None
    return ((item.get("sourceKey"), title), when) if title and when is not None else None


def _union(existing, extra):
    """保序聯集:`existing` 在前,`extra` 裡沒出現過的依序接在後面。"""
    out = list(existing or [])
    out += [x for x in extra or [] if x not in out]
    return out


def _absorb(primary, other):
    """把 `other` 併進 `primary`(就地改 `primary`,它是本模組自己的副本)。"""
    # 內容相同({name, url} 都一樣)才算同一個來源(同 darkweb_cross):兩家報導同一網址是兩個來源,KEV 卡的網址都是目錄首頁
    primary["sources"] = _union(primary.get("sources"), [s for s in other.get("sources") or [] if isinstance(s, dict)])
    primary["tags"] = _union(primary.get("tags"), other.get("tags"))
    # 被併入者的來源標籤與非衍生標籤進 sourceTags:重判剝衍生標籤時才不會被當成衍生標籤去掉
    source_tags = set(primary.get("sourceTags") or []) | set(other.get("sourceTags") or []) | \
        {t for t in other.get("tags") or [] if t not in judgment.DERIVED_TAGS}
    primary["sourceTags"] = sorted(source_tags)
    for key in FILL_FIELDS:
        if primary.get(key) in _MISSING_VALUES and other.get(key) not in _MISSING_VALUES:
            primary[key] = other[key]
    absorbed = [i for i in [other.get("id"), *(other.get("mergedIds") or [])] if i and i != primary.get("id")]
    primary["mergedIds"] = _union(primary.get("mergedIds"), absorbed)


def dedupe(items, judge):
    """§6.10:回傳去重後的清單(保留原順序)。`judge(項目) -> 判定後項目` 是重判函式,只用在有併入的主卡上,
    收到的項目已剝掉衍生標籤。"""
    order = sorted(range(len(items)), key=lambda n: _RANK.get(items[n].get("sourceKey"), len(_RANK)))   # 穩定排序
    kept, by_key, by_title, absorbed = {}, {}, {}, set()
    for n in order:
        it = items[n]
        keys, titled = exact_keys(it), _title_of(it)
        primary_idx = next((by_key[k] for k in keys if k in by_key), None)
        if primary_idx is None and titled:
            key, when = titled
            primary_idx = next((idx for seen, idx in by_title.get(key, []) if abs(when - seen) <= TITLE_WINDOW), None)
        if primary_idx is None:
            kept[n] = it
            primary_idx = n
        else:
            if primary_idx not in absorbed:
                kept[primary_idx] = dict(kept[primary_idx])
                absorbed.add(primary_idx)
            _absorb(kept[primary_idx], it)
        for k in keys:
            by_key.setdefault(k, primary_idx)      # 遞移:之後只對得上被併入者的鍵,也併進同一張
        if titled and primary_idx == n:            # 時間窗從主卡(首則)的日期起算,同 KPI 併件,不讓每週固定標題一路串下去
            by_title.setdefault(titled[0], []).append((titled[1], n))
    return [judge(judgment.strip_derived_tags(kept[n])) if n in absorbed else kept[n] for n in sorted(kept)]
