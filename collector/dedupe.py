"""跨來源去重(SPEC §6.10、§7.1 第 14 步;只用標準函式庫)。

同一則情資被多個來源收錄時只留一張卡:
- 去重鍵:正規化後的非通用網址、(CVE,只限 `cisa_kev`／`euvd`／`nvd`)、(來源, 正規化標題)。
  通用網址(`claims.is_generic_url`:`ransomlook.io/recent`、`ransomware.live` 首頁)不當鍵,否則 99 筆宣稱會併成一張。
- 保留優先來源的卡(`SOURCE_PRECEDENCE`;不在表裡的來源同級,先出現的留下)。
- 被併入者:`sources` 依(名稱, 網址)併入;**不增加 `corroboration`**(同一事實被多方收錄 ≠ 獨立佐證);缺漏欄位補入;
  `tags`、`sourceTags` 聯集;id 記進 `mergedIds`。
- 有併入的主卡一律以現行規則重判(決議 E1;AC-D03 要求與直接以合併後內容判定相同)。

本模組屬判定層(決議 E3):它決定留下幾張卡與合併後的標籤,進而影響優先序與計數。不改動輸入。
"""
import re
from urllib.parse import urlsplit

from collector import claims, judgment

SOURCE_PRECEDENCE = ("cisa_kev", "euvd", "nvd", "twcert", "psirt_msrc", "psirt_fortinet", "cisa_ics")
CVE_SOURCES = frozenset({"cisa_kev", "euvd", "nvd"})
FILL_FIELDS = ("cvss", "epss", "epssMeta", "kevDueDate", "kevRequiredAction", "assets", "cve")
_EMPTY = (None, "")
_RANK = {k: n for n, k in enumerate(SOURCE_PRECEDENCE)}


def url_key(url):
    """去重用的網址(決議 E2):忽略協定、`www.`、主機大小寫、結尾斜線與片段;查詢字串與路徑大小寫保留。
    通用網址或無法使用的網址回傳 None。"""
    if not isinstance(url, str) or not url.strip() or claims.is_generic_url(url):
        return None
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")
    if not host:
        return None
    return host + parts.path.rstrip("/") + (f"?{parts.query}" if parts.query else "")


def title_key(title):
    return re.sub(r"\W+", " ", title.lower()).strip() if isinstance(title, str) else ""


def keys_of(item):
    keys = []
    url = url_key(item.get("url"))
    if url:
        keys.append(("url", url))
    if item.get("cve") and item.get("sourceKey") in CVE_SOURCES:
        keys.append(("cve", str(item["cve"]).upper()))
    title = title_key(item.get("title"))
    if title:
        keys.append(("title", item.get("sourceKey"), title))
    return keys


def _absorb(primary, other):
    """把 `other` 併進 `primary`(就地改 `primary`,它是本模組自己的副本)。"""
    # (名稱, 網址) 相同才算同一個來源(同 darkweb_cross):兩家報導同一網址是兩個來源,KEV 卡的網址都是目錄首頁
    have = {(s.get("name"), s.get("url")) for s in primary.get("sources") or [] if isinstance(s, dict)}
    sources = list(primary.get("sources") or [])
    for src in other.get("sources") or []:
        if isinstance(src, dict) and (src.get("name"), src.get("url")) not in have:
            sources.append(src)
            have.add((src.get("name"), src.get("url")))
    primary["sources"] = sources
    tags = list(primary.get("tags") or [])
    tags += [t for t in other.get("tags") or [] if t not in tags]
    primary["tags"] = tags
    # 被併入者的來源標籤與非衍生標籤進 sourceTags:日後重判剝衍生標籤時才不會被當成衍生標籤去掉
    base = set(primary.get("sourceTags") or []) | set(other.get("sourceTags") or []) | \
        {t for t in other.get("tags") or [] if t not in judgment.DERIVED_TAGS}
    primary["sourceTags"] = sorted(base)
    for key in FILL_FIELDS:
        if primary.get(key) in _EMPTY and other.get(key) not in _EMPTY:
            primary[key] = other[key]
    merged = list(primary.get("mergedIds") or [])
    for iid in [other.get("id"), *(other.get("mergedIds") or [])]:
        if iid and iid != primary.get("id") and iid not in merged:
            merged.append(iid)
    primary["mergedIds"] = merged


def dedupe(items, judge):
    """§6.10:回傳去重後的清單(保留原順序)。`judge(項目) -> 判定後項目` 是重判函式,只用在有併入的主卡上。"""
    order = sorted(range(len(items)), key=lambda n: _RANK.get(items[n].get("sourceKey"), len(_RANK)))   # 穩定排序
    kept, by_key, absorbed = {}, {}, set()
    for n in order:
        it = items[n]
        keys = keys_of(it)
        home = next((by_key[k] for k in keys if k in by_key), None)
        if home is None:
            kept[n] = it
            for k in keys:
                by_key[k] = n
            continue
        if home not in absorbed:
            kept[home] = dict(kept[home])
            absorbed.add(home)
        _absorb(kept[home], it)
        for k in keys:
            by_key.setdefault(k, home)       # 遞移:之後只對得上被併入者的鍵,也併進同一張
    return [judge(kept[n]) if n in absorbed else kept[n] for n in sorted(kept)]
