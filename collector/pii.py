"""個資遮蔽(SPEC §10.3、INV-44;只用標準函式庫,INV-70)。

遮蔽 email、電話、內部主機名(`.local`/`.lan`/`.internal`/`.corp` 等)、私有 IPv4。
遮罩一律帶「原值的短雜湊」:`[email 已遮蔽#a1b2c3]`。同一個原值不論從哪個來源進來都得到
相同遮罩,所以兩個勒索聚合器對同一宣稱仍可交叉比對(AC-P01)。

受害者名稱(`victimName`)整個換成帶短雜湊的遮罩 `[受害者 已遮蔽#xxxxxx]`,雜湊取自「正規化後」
的名稱(NFKC、不分大小寫、空白收攏),所以兩個聚合器寫法不同的同一名稱仍得到同一遮罩。同一項目的
標題、摘要、說明裡出現的該名稱也換成同一遮罩,否則等於沒遮。

未命中監控名單(`matchedCompanies` 為空)的暗網項目,`summary` 整段換成空字串(AC-P13):簡介是受害者的
公司介紹,名稱變體、網域、所在地與行業都認得出是誰,逐項遮蔽補不完。目標是「站上不直接顯示」,不防從
公開聚合器以集團與日期反查(§10.3 已知限制)。

**對比對的影響(呼叫端必須遵守)**:遮蔽後的名稱無法再比對監控名單(名稱、別名、網域、
`victim_aliases`)、無法做兩聚合器的「部分相符」,也看不出是哪家公司。因此:
  1. 判定一律在記憶體內用原始名稱完成,遮蔽只能發生在寫檔出口(`write_gate`),不得在收集時就先遮;
  2. 命中監控名單的項目,公司身分由 `matchedCompanies`(監控名單本身就是公開設定)呈現;
  3. 落地的狀態檔只剩雜湊:下一輪只能做「完全相符」的比對,部分相符與重新比對監控名單做不到。

已發布的內容視為不可逆地公開(R-5),所以本模組必須在任何檔案寫入之前生效;
實際的寫檔出口在 `collector/write_gate.py`。

已知限制:短雜湊只有 24 位元,對「值域小」的原值(例如電話號碼)可被窮舉還原。這是規格
要求的取捨(要能交叉比對就必須是確定性函式);需要更強保護時應改用不公開的鹽值,
但那會讓不同部署的遮罩不一致,屬規格變更。
"""
import hashlib
import re
import unicodedata

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_HOST = re.compile(
    r"(?<![\w@.-])(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"(?:local|lan|internal|corp|intranet|localdomain|home\.arpa)(?![\w-]|\.\w)", re.I)
_PRIVATE_IP = re.compile(
    r"(?<![\d.])(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}"
    r"|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2}|169\.254(?:\.\d{1,3}){2})(?!\.?\d)")
_PHONE = re.compile(
    r"(?<![\w/.:#-])(?:\+\d{1,3}[ .-]?(?:\(\d{1,4}\)[ .-]?)?\d{1,4}|\(\d{1,4}\)[ .-]?\d{2,4}"
    r"|\d{2,4})(?:[ .-]\d{2,4}){1,5}(?![\w/:-]|\.\d)|(?<![\w/.:#-])\+\d{8,15}(?![\w/.-])")
# 日期、年份區間、IPv4 不是電話
_NOT_PHONE = re.compile(
    r"\d{4}[-./]\d{1,2}[-./]\d{1,2}|\d{1,2}[-./]\d{1,2}[-./]\d{4}|\d{1,3}(?:\.\d{1,3}){3}"
    r"|(?:19|20)\d\d\s?[-–]\s?(?:19|20)\d\d")

_LABELS = {"email": "email", "host": "內部主機名", "ip": "內部 IP", "phone": "電話", "victim": "受害者"}
HASH_LEN = 6


def normalize_name(name: str) -> str:
    """受害者名稱的比對用正規化:NFKC、不分大小寫、空白收攏。非拉丁文字原樣保留。"""
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


def _digest(kind: str, raw: str) -> str:
    # 電話只取數字,讓「+886 2 1234 5678」與「+886-2-1234-5678」得到同一個遮罩
    if kind == "phone":
        norm = "".join(c for c in raw if c.isdigit())
    elif kind == "victim":
        norm = normalize_name(raw)
    else:
        norm = raw.lower()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:HASH_LEN]


def _token(kind: str, raw: str) -> str:
    return f"[{_LABELS[kind]} 已遮蔽#{_digest(kind, raw)}]"


def _phone_sub(m: "re.Match") -> str:
    s = m.group(0)
    digits = sum(ch.isdigit() for ch in s)
    if not 8 <= digits <= 15 or _NOT_PHONE.fullmatch(s.strip("+ ")):
        return s
    return _token("phone", s)


def mask_text(text, *, phones: bool = True):
    """遮蔽字串中的個資。非字串或空字串原樣回傳。

    順序有意義:先 email,再主機名、私有 IP,最後電話(避免電話樣式吃掉 IP 的片段)。
    `phones=False` 用於受害者名稱與標題:名稱裡的數字多半不是電話。
    """
    if not isinstance(text, str) or not text:
        return text
    out = _EMAIL.sub(lambda m: _token("email", m.group(0)), text)
    out = _HOST.sub(lambda m: _token("host", m.group(0)), out)
    out = _PRIVATE_IP.sub(lambda m: _token("ip", m.group(0)), out)
    if phones:
        out = _PHONE.sub(_phone_sub, out)
    return out


_VICTIM_MASKED = re.compile(r"\[受害者 已遮蔽#[0-9a-f]{%d}\]" % HASH_LEN)


def mask_victim_name(name):
    """受害者名稱整個換成帶短雜湊的遮罩。已是遮罩者原樣回傳(冪等:狀態檔每輪都會重寫)。

    非字串、空白、正規化後為空者原樣回傳(規格 §6.3:空名稱不參與交叉比對)。
    """
    if not isinstance(name, str) or not normalize_name(name):
        return name
    if _VICTIM_MASKED.fullmatch(name.strip()):
        return name.strip()
    return _token("victim", name)


def _name_pattern(name: str):
    parts = [re.escape(p) for p in name.split()]
    if not parts:
        return None
    return re.compile(r"(?<!\w)" + r"\s+".join(parts) + r"(?!\w)", re.I)


# 暗網項目的網址白名單(§10.3;M2 第 22 張):每個聚合器只有一個「通用網址」可以落地。
# Ransomware.live 的逐筆網址是 base64(受害者名稱@集團),等於把名稱原樣帶出去;來源也可能改給受害者官網或 .onion 貼文。
# 所以不比對「哪些網址不行」,而是只留通用網址。值:(網域, 來源清單裡的名稱, 通用網址);通用網址與收集程式、
# `claims.GENERIC_URLS` 相同(`tests/test_pii_masking.py` 鎖住),本檔在最底層,不能反過來匯入它們。
_AGGREGATORS = {"ransomware_live": ("ransomware.live", "ransomware.live", "https://www.ransomware.live"),
                "ransomlook": ("ransomlook.io", "ransomlook", "https://www.ransomlook.io/recent")}
_DARKWEB_SOURCES = frozenset(_AGGREGATORS)
_FREE_TEXT = (("title", False), ("summary", True), ("description", True))


def mask_title(text):
    """標題的個資樣式遮蔽,規則與 `mask_item` 對 `title` 欄位用的相同(不遮電話:標題裡的數字多半不是電話)。
    歷史事件只留標題、認不出是不是暗網項目,讀回時用這個重新清理(M2 第 15 張)。"""
    return mask_text(text, phones=dict(_FREE_TEXT)["title"])


def is_darkweb_item(item) -> bool:
    """`tags` 含 `darkweb`,或主要來源是聚合器。`tags` 不是容器(數字、布林)時當成沒有標籤:公開守門會拿 `docs/` 裡
    每個 JSON 物件來問,不得因為別處的 `tags` 鍵型別不同而中斷;字串與字典照舊以 `in` 判斷(寧可多遮)。"""
    if not isinstance(item, dict):
        return False
    tags = item.get("tags")
    return (hasattr(tags, "__contains__") and "darkweb" in tags) or item.get("sourceKey") in _DARKWEB_SOURCES


def mask_item(item):
    """回傳遮蔽後的新項目(不改動輸入)。非暗網項目原樣回傳同一個物件。

    任何例外都往外拋:呼叫端(寫檔出口)必須把該項目丟棄,不得退回未遮蔽的版本(AC-G09)。
    """
    if not is_darkweb_item(item):
        return item
    out = dict(item)
    raw_name = out.get("victimName")
    pattern = None
    if isinstance(raw_name, str) and normalize_name(raw_name) \
            and not _VICTIM_MASKED.fullmatch(raw_name.strip()):
        pattern = _name_pattern(raw_name)
    mask = mask_victim_name(raw_name)
    if isinstance(raw_name, str):
        out["victimName"] = mask
    if isinstance(out.get("victimNorm"), str) and isinstance(raw_name, str):
        out["victimNorm"] = mask
    # 未命中監控名單者:簡介整段不落地(§10.3、AC-P13)。簡介是受害者的公司介紹,名稱變體、網域、
    # 地點與行業都足以認出是誰,逐項遮蔽補不完;命中者的身分本來就由 `matchedCompanies` 公開
    if not out.get("matchedCompanies") and isinstance(out.get("summary"), str):
        out["summary"] = ""
    for key, phones in _FREE_TEXT:
        if isinstance(out.get(key), str):
            text = out[key]
            if pattern is not None:
                text = pattern.sub(mask, text)
            out[key] = mask_text(text, phones=phones)
    out = _mask_urls(out)
    return out


def _aggregator_of(url, name=None):
    """網址或來源名稱指向哪個聚合器(來源鍵);都不是回 None。網域出現在網址任何位置都算(不分大小寫):
    少了 `www`、換通訊協定、子網域、被別的網站包一層的逐筆網址,一樣帶著名稱。"""
    text, label = url.casefold(), name.casefold() if isinstance(name, str) else ""
    return next((key for key, (domain, shown, _) in _AGGREGATORS.items() if domain in text or label == shown), None)


def has_unlisted_darkweb_url(item) -> bool:
    """暗網項目是否帶著白名單以外的網址(`mask_item` 還會改它的網址);非暗網項目一律 False。
    公開守門用它做寫檔出口之外的第二道檢查(§10.1 檢查 6;M2 第 22 張):規則只有 `_mask_urls` 一份。"""
    if not is_darkweb_item(item):
        return False
    urls = {key: item[key] for key in ("url", "sources") if key in item}
    return _mask_urls(dict(urls, sourceKey=item.get("sourceKey"))) != dict(urls, sourceKey=item.get("sourceKey"))


def _mask_urls(out):
    """暗網項目的網址只留聚合器的通用網址。空字串與非字串不動(沒有內容可洩漏)。

    - 指向聚合器的網址(項目的 `url`、來源清單的 `url`,或來源名稱就是聚合器):一律換成該聚合器的通用網址。
    - 主要來源就是聚合器的項目,`url` 不是聚合器的網址時(受害者官網、.onion 貼文)也換成通用網址。
    - 其他來源條目(去重併入的新聞連結)與「只帶 darkweb 標籤的新聞卡」自己的 `url` 不動(決議 Q2)。"""
    def generic(url, name=None, owner=None):
        if not isinstance(url, str) or not url:
            return url
        key = _aggregator_of(url, name) or owner
        return _AGGREGATORS[key][2] if key else url

    owner = out.get("sourceKey") if out.get("sourceKey") in _AGGREGATORS else None
    if "url" in out:
        out["url"] = generic(out["url"], owner=owner)
    if isinstance(out.get("sources"), list):
        out["sources"] = [dict(s, url=generic(s["url"], s.get("name"))) if isinstance(s, dict) and "url" in s else s
                          for s in out["sources"]]
    return out
