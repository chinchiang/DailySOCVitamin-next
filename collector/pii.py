"""個資遮蔽(SPEC §10.3、INV-44;只用標準函式庫,INV-70)。

遮蔽 email、電話、內部主機名(`.local`/`.lan`/`.internal`/`.corp` 等)、私有 IPv4。
遮罩一律帶「原值的短雜湊」:`[email 已遮蔽#a1b2c3]`。同一個原值不論從哪個來源進來都得到
相同遮罩,所以兩個勒索聚合器對同一宣稱仍可交叉比對(AC-P01)。

已發布的內容視為不可逆地公開(R-5),所以本模組必須在任何檔案寫入之前生效;
實際的寫檔出口在 `collector/write_gate.py`。

已知限制:短雜湊只有 24 位元,對「值域小」的原值(例如電話號碼)可被窮舉還原。這是規格
要求的取捨(要能交叉比對就必須是確定性函式);需要更強保護時應改用不公開的鹽值,
但那會讓不同部署的遮罩不一致,屬規格變更。
"""
import hashlib
import re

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

_LABELS = {"email": "email", "host": "內部主機名", "ip": "內部 IP", "phone": "電話"}
HASH_LEN = 6


def _digest(kind: str, raw: str) -> str:
    # 電話只取數字,讓「+886 2 1234 5678」與「+886-2-1234-5678」得到同一個遮罩
    norm = "".join(c for c in raw if c.isdigit()) if kind == "phone" else raw.lower()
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


def mask_victim_name(name):
    """受害者名稱:遮蔽其中夾帶的 email、主機名、私有 IP;不遮電話(名稱中的數字多半不是電話)。"""
    return mask_text(name, phones=False)


_DARKWEB_SOURCES = frozenset({"ransomware_live", "ransomlook"})
_TEXT_FIELDS = (("victimName", mask_victim_name),
                ("title", lambda s: mask_text(s, phones=False)),
                ("summary", mask_text),
                ("description", mask_text))


def is_darkweb_item(item) -> bool:
    return isinstance(item, dict) and (
        "darkweb" in (item.get("tags") or []) or item.get("sourceKey") in _DARKWEB_SOURCES)


def mask_item(item):
    """回傳遮蔽後的新項目(不改動輸入)。非暗網項目原樣回傳同一個物件。

    任何例外都往外拋:呼叫端(寫檔出口)必須把該項目丟棄,不得退回未遮蔽的版本(AC-G09)。
    """
    if not is_darkweb_item(item):
        return item
    out = dict(item)
    for key, fn in _TEXT_FIELDS:
        if isinstance(out.get(key), str):
            out[key] = fn(out[key])
    return out
