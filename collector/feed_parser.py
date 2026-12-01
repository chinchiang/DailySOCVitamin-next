"""feed 解析器:RSS 2.0、RSS 1.0(RDF)、Atom(SPEC §3.3、S-4、AC-S03、AC-Z03;只用標準函式庫)。

`parse_feed()` 回傳 `FeedResult`,失敗拋 `FeedError`(`reason` 說明原因,呼叫端據此改用備援):
- `too_large`:超過 `MAX_RESPONSE_BYTES`。
- `dtd`:根元素之前出現 `<!DOCTYPE`/`<!ENTITY`(防 XXE 與實體膨脹,一律拒絕;不展開、不回傳實體內容)。
- `bad_root`:沒有合法根元素(`rss`/`rdf`/`feed`)。注意「合法的空 feed」會回傳零筆項目,不是失敗。
- `malformed`:XML 壞掉,正規式備援也撈不出任何項目。

先修復非法字元(XML 1.0 不允許的控制字元)、裸 `&`、HTML 具名實體(`&nbsp;` → 字元參照),
再交給標準函式庫的 XML 解析;仍失敗才用正規式備援(`FeedResult.used_fallback = True`)。
日期不在此解析(`published` 保留原字串,交給 `collector.dates`)。
"""
import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from html.entities import name2codepoint

MAX_RESPONSE_BYTES = 10 * 1024 * 1024
MAX_ITEMS = 5000


class FeedError(Exception):
    def __init__(self, reason, message=""):
        super().__init__(message or reason)
        self.reason = reason


@dataclass
class FeedResult:
    kind: str                       # rss / rdf / atom
    items: list = field(default_factory=list)
    used_fallback: bool = False


_BOM = {b"\xef\xbb\xbf": "utf-8", b"\xff\xfe\x00\x00": "utf-32-le", b"\x00\x00\xfe\xff": "utf-32-be",
        b"\xff\xfe": "utf-16-le", b"\xfe\xff": "utf-16-be"}
_ENC_DECL = re.compile(rb"^\s*<\?xml[^>]*?encoding\s*=\s*[\"']([A-Za-z0-9._-]+)[\"']", re.I)
_ILLEGAL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿\ud800-\udfff]")
_BARE_AMP = re.compile(r"&(?!(?:[A-Za-z][A-Za-z0-9]*|#[0-9]+|#[xX][0-9A-Fa-f]+);)")
_NAMED_ENTITY = re.compile(r"&([A-Za-z][A-Za-z0-9]*);")
_XML_ENTITIES = {"amp", "lt", "gt", "quot", "apos"}
_DTD = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.I)
_ROOT_TAG = re.compile(r"<\s*(rss|rdf:rdf|rdf|feed)(?=[\s>/])", re.I)


def _decode(data):
    if isinstance(data, str):
        return data
    for bom, enc in _BOM.items():
        if data.startswith(bom):
            return data[len(bom):].decode(enc, errors="replace")
    enc = "utf-8"
    m = _ENC_DECL.match(data[:200])
    if m:
        enc = m.group(1).decode("ascii", "ignore")
    try:
        return data.decode(enc, errors="replace")
    except LookupError:
        return data.decode("utf-8", errors="replace")


def _fix_entity(m):
    name = m.group(1)
    if name in _XML_ENTITIES:
        return m.group(0)
    cp = name2codepoint.get(name)
    return f"&#{cp};" if cp is not None else f"&amp;{name};"   # 未定義的實體當字面文字,不讓 XML 解析失敗


def _repair(text):
    text = _ILLEGAL.sub("", text)
    text = _BARE_AMP.sub("&amp;", text)
    return _NAMED_ENTITY.sub(_fix_entity, text)


def _local(tag):
    return tag.rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


def _text(elem):
    return "".join(elem.itertext()).strip() if elem is not None else ""


def _first(elem, *names):
    for child in elem:
        if _local(child.tag) in names:
            return child
    return None


def _entry(elem, kind):
    link = ""
    if kind == "atom":
        for child in elem:
            if _local(child.tag) == "link" and child.get("rel", "alternate") == "alternate" and child.get("href"):
                link = child.get("href").strip()
                break
    else:
        link = _text(_first(elem, "link"))
    ident = _text(_first(elem, "guid", "id"))
    if not link and kind != "atom" and ident.startswith(("http://", "https://")):
        link = ident
    summary = _first(elem, "encoded", "description", "summary", "content")
    published = _first(elem, "pubdate", "date", "published", "updated", "issued")
    return {
        "title": _text(_first(elem, "title")),
        "link": link,
        "summary": _text(summary),
        "published": _text(published),
        "id": ident,
        # RSS 的 <source>:轉載時的原出處名稱(Google News 鏡像每則都有)。Atom 的 <source> 是一整個 feed 的中繼資料,不取
        "source": "" if kind == "atom" else _text(_first(elem, "source")),
        "categories": [t for t in (_text(c) for c in elem if _local(c.tag) in ("category", "subject")) if t],
    }


_KINDS = {"rss": "rss", "rdf": "rdf", "rdf:rdf": "rdf", "feed": "atom"}
_ITEM_TAG = {"rss": "item", "rdf": "item", "atom": "entry"}


def _check_dtd_and_root(text):
    """回傳 root 種類;含 DTD 或沒有合法根元素就拋 `FeedError`。"""
    root = _ROOT_TAG.search(text)
    dtd = _DTD.search(text)
    if dtd and (root is None or dtd.start() < root.start()):
        raise FeedError("dtd", "拒絕含 DOCTYPE/ENTITY 宣告的 XML")
    if root is None:
        raise FeedError("bad_root", "找不到合法的根元素(rss/rdf/feed)")
    return _KINDS[root.group(1).lower()]


def _find_block(text, low, name, start=0):
    """線性掃描 `<name ...>內容</name>`;回傳 (內容, 之後的位置, 內容起點的前綴) 或 None。

    用 `find` 而不用 `.*?`,避免大量未閉合標籤造成二次方時間的惡意輸入。
    """
    m = re.compile(rf"<((?:[A-Za-z0-9]+:)?){name}(?=[\s>/])[^>]*>", re.I).search(text, start)
    if not m:
        return None
    close = low.find(f"</{m.group(1).lower()}{name}", m.end())
    if close < 0:
        return None
    end = text.find(">", close)
    return text[m.end():close], (end + 1 if end >= 0 else len(text)), m.group(0)


def _regex_fallback(text, kind):
    tag = _ITEM_TAG[kind]
    low = text.lower()
    items, pos = [], 0
    while len(items) < MAX_ITEMS:
        found = _find_block(text, low, tag, pos)
        if not found:
            break
        body, pos, _ = found
        body_low = body.lower()

        def grab(*names):
            for n in names:
                got = _find_block(body, body_low, n.lower())
                if got:
                    val = re.sub(r"^\s*<!\[CDATA\[(.*?)\]\]>\s*$", r"\1", got[0], flags=re.S)
                    return html.unescape(val).strip()
            return ""
        link = grab("link")
        if not link:
            mm = re.search(r"<link\b[^>]*\bhref\s*=\s*[\"']([^\"']+)[\"']", body, re.I)
            link = html.unescape(mm.group(1)).strip() if mm else ""
        items.append({"title": grab("title"), "link": link,
                      "summary": grab("encoded", "description", "summary", "content"),
                      "published": grab("pubDate", "date", "published", "updated", "issued"),
                      "id": grab("guid", "id"), "categories": []})
    return items


def parse_feed(data, *, max_bytes=MAX_RESPONSE_BYTES):
    if len(data) > max_bytes:
        raise FeedError("too_large", f"超過 {max_bytes} 位元組")
    text = _decode(data).lstrip("﻿")
    kind = _check_dtd_and_root(text)
    text = _repair(text)
    try:
        root = ET.fromstring(text)
    except (ET.ParseError, ValueError, RecursionError):
        items = _regex_fallback(text, kind)
        if not items:
            raise FeedError("malformed", "XML 格式錯誤且備援撈不到項目") from None
        return FeedResult(kind, items, used_fallback=True)
    actual = _KINDS.get(_local(root.tag))
    if actual is None:
        raise FeedError("bad_root", "根元素不是 rss/rdf/feed")
    tag = _ITEM_TAG[actual]
    items = []
    for elem in root.iter():
        if _local(elem.tag) == tag:
            items.append(_entry(elem, actual))
            if len(items) >= MAX_ITEMS:
                break
    return FeedResult(actual, items)
