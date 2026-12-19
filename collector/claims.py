"""宣稱(leak-site 宣稱與媒體轉述宣稱)的身分與判定(SPEC §6.3、§10.3、決議 N-7;只用標準函式庫)。

**宣稱身分只看(正規化集團名,正規化受害者名)**:
- 集團名正規化(`norm_group`):`Storm`＝`storm`、`incransom`＝`inc ransom`、`lockbit3`＝`LockBit 3.0`。
- 受害者名稱的正規化**與個資遮蔽共用同一個函式**(`pii.mask_victim_name`,它本身建立在 `pii.normalize_name`
  上):`victim_key()` 就是遮罩本身。因此
    * 寫法不同但遮罩相同的名稱(大小寫、全形半形、空白)得到同一個宣稱 id;
    * 遮罩不同的名稱得到不同的宣稱 id;
    * 遮蔽前後的名稱得到**同一個** id(遮罩是冪等的),同一宣稱不會因為寫檔出口遮蔽而變成兩個 id。
  代價(規格已接受):遮罩只有 24 位元雜湊,同一集團下兩個不同受害者碰撞的機率極低但不為零;
  與舊系統不同,法律形式後綴(Inc、Corp、Ltd)**不再被剝除**——「Acme Inc」與「Acme」是兩個宣稱 id;
  同一輪記憶體內的跨聚合器比對仍可部分相符(第 18 張),不受此影響。
- 受害者名稱正規化後為空者沒有宣稱 id;名稱不含任何字母或數字的(如 `**********`)有 id,但
  `is_masked_victim()` 為真,**不參與**交叉比對(否則兩個不同受害者會被「交叉核實」)。

**媒體轉述宣稱**:標題含集團宣稱措辭(claims/lists/宣稱/點名…)且無受害者證實措辭,並點名監控名單公司。
它被辨識出來,但**不構成獨立確認**(確認只來自確認清單,第 08 張)。

`leak_claim` ＝ 監控名單命中 ∧((含 ransom/leak 標籤 ∧ 含 darkweb 標籤)∨ 媒體轉述宣稱)。

本檔不讀檔、不寫檔、不讀時間,import 時沒有副作用;監控名單比對由呼叫端傳入。
"""
import re

from collector import pii, rules_table as rt
from collector.ids import make_id

RANSOM_WINDOW_DAYS = rt.PARAMS["ransomWindowDays"]        # 附錄 B:勒索受害者清單視窗;兩個聚合器共用

# 聚合器的首頁／列表頁不是單一項目的網址(§6.10):RansomLook 不提供逐筆貼文網址,單源項目一律落在 /recent;
# 以此去重會把不同受害者的宣稱併成一張卡(AC-D02)。這兩個網址不得作為合併鍵。
GENERIC_URLS = ("https://www.ransomlook.io/recent", "https://www.ransomware.live")
_GENERIC_KEYS = frozenset(u.split("://", 1)[1].removeprefix("www.") for u in GENERIC_URLS)


def is_generic_url(url):
    """網址是否為通用網址。忽略通訊協定、`www.`、大小寫、結尾斜線、查詢字串與片段;非字串回 False。"""
    if not isinstance(url, str):
        return False
    rest = url.strip().split("://", 1)[-1].split("#", 1)[0].split("?", 1)[0]
    return rest.rstrip("/").lower().removeprefix("www.") in _GENERIC_KEYS

_GROUP_ALIASES = {"threeam": "3am", "blackcat": "alphv", "alphvblackcat": "alphv", "boobaproject": "booba"}
_GROUP_SUFFIXES = ("ransomware", "group", "team", "gang", "ransom")


def _text(v):
    """第三方欄位強制轉為字串:清單以空白串接,物件取 name/title/value/text,其餘型別一律 str();None 為空字串。"""
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, (list, tuple)):
        return " ".join(s for s in (_text(x) for x in v) if s)
    if isinstance(v, dict):
        for k in ("name", "title", "value", "text"):
            if isinstance(v.get(k), (str, int, float)):
                return str(v[k])
        return ""
    return str(v)


def norm_group(name):
    """集團名正規化:小寫英數、去版本號(lockbit3 / lockbit 3.0)與 ransomware/group 等後綴。

    只收同一集團的既知別名;MedusaLocker 與 Medusa 等名稱相近但不同的集團不得合併。"""
    g = re.sub(r"[^a-z0-9]", "", _text(name).lower())
    for suffix in _GROUP_SUFFIXES:
        if g.endswith(suffix) and len(g) > len(suffix):
            g = g[:-len(suffix)]
    g = _GROUP_ALIASES.get(g, g)
    base = re.sub(r"\d+$", "", g)
    return base if len(base) >= 3 else g


def victim_key(name):
    """受害者在宣稱身分中的鍵。就是個資遮蔽的遮罩(同一個函式、同一個正規化),冪等。空名稱回傳空字串。"""
    name = _text(name)
    if not pii.normalize_name(name):
        return ""
    return pii.mask_victim_name(name)


def is_masked_victim(name):
    """受害者名稱沒有任何字母或數字(如 `**********`、emoji):不可辨識,不得參與交叉比對。

    已是遮罩者(寫檔之後才看到的名稱)無從判斷原名;遮罩本身含字母與數字,所以自然視為可辨識:跨輪只做完全相符(§10.3)。"""
    key = pii.normalize_name(_text(name))
    return not any(ch.isalnum() for ch in key)


def claim_id(group, victim_name):
    """leak-site 宣稱的 id,不分聚合器。同一宣稱只由其中一個聚合器收到時,也必須沿用同一 id。"""
    key = victim_key(victim_name)
    if not key:
        return None
    return make_id("rlive", norm_group(group), key)


def is_leak_claim_record(rec):
    return isinstance(rec, dict) and "darkweb" in (rec.get("tags") or []) and bool(_text(rec.get("victimName")).strip())


def claim_id_of(rec):
    """記錄依現行規則應有的宣稱 id;非 leak-site 宣稱或缺受害者名稱者回傳 None。"""
    if not is_leak_claim_record(rec):
        return None
    return claim_id(rec.get("group") or "", rec["victimName"])


# ── 媒體轉述宣稱 ──────────────────────────────────────────────────────────

_EN_WORD_START, _EN_WORD_END = r"(?<![A-Za-z0-9_])", r"(?![A-Za-z0-9_])"

# 攻擊/外洩字眼(判定 history 事件是否「明確不是事件」時也用)
POSSIBLE_INCIDENT_PAT = re.compile(
    r"attack|hack|breach|ransom|stole|stolen|leak|compromis|intrusion|incident|extort|outage"
    r"|攻擊|駭|入侵|外洩|勒索|竊|資安事件", re.I)
# 媒體轉述的「宣稱」:「LockBit claims attack on Foxconn」「Qilin lists Inventec on its leak site」「勒索集團宣稱入侵英業達」
# 與 leak-site 貼文同為未經受害者證實的說法;受害者本身的證實/揭露(「和碩證實遭駭,集團聲稱竊取資料」)
# 則是事件報導,不在此列。
_NEWS_CLAIM_PAT = re.compile(
    r"\bclaim(?:s|ed|ing)?\b|\balleg(?:es|ed|edly)\b"
    r"|\b(?:list(?:s|ed|ing)?|add(?:s|ed|ing)?|name[sd]?|naming|post(?:s|ed|ing)?)\b[^.;]{0,40}?\bleak site"
    r"|\bappears? on\b[^.;]{0,30}?\bleak site"
    r"|\bsays? it (?:hacked|breached|stole|attacked)"
    r"|宣稱|聲稱|自稱|揚言|點名|公布於|貼出|列入[^,。;]{0,6}?(?:受害|名單)|列為受害"
    r"|登上[^,。;]{0,10}?(?:暗網|外洩網站|洩密網站|leak site)", re.I)
# 否定式的「證實」不能把攻擊者單方宣稱提升為事件報導。
UNCONFIRMED_PAT = re.compile(
    r"\b(?:not|never|no|hasn['’]t|haven['’]t|didn['’]t|won['’]t|cannot|yet to)\s+"
    r"(?:(?:yet|been|officially|independently)\s+)*(?:confirm|disclos|acknowledg)\w*"
    r"|(?:未|沒有|無法|不)(?:獲得?|被|經|能|予以|正式|公司|官方)*(?:證實|承認|坦承)", re.I)
_VICTIM_STATEMENT_PAT = re.compile(
    r"\b(?:confirm|disclos|acknowledg)\w*|\bsays (?:hackers|attackers|it was|it has been)"
    r"|\breports? (?:a |an )?(?:cyber|ransomware|security|data)|證實|坦承|承認|重訊|重大訊息", re.I)
# 新聞宣稱的集團名:只收辨識度高的集團名;與英文常用字同形者(Play、Royal、Embargo…)須後接 ransomware/gang/group
_CLAIM_GROUPS = ("lockbit", "akira", "qilin", "ransomhub", "cl0p", "clop", "medusa", "black ?basta", "bianlian",
                 "8base", "hunters international", "inc ?ransom", "rhysida", "dragonforce", "safepay", "nightspire",
                 "killsec", "the ?gentlemen", "interlock", "crypto24", "devman", "world ?leaks", "arkana", "3am",
                 "blackcat", "alphv", "morpheus", "orova", "deadlock", "krybit", "sinobi", "money message",
                 "blacksuit", "noescape", "trigona", "cactus", "hellcat", "brain ?cipher", "space bears", "funksec",
                 "ransomexx", "vice society", "cicada3301", "everest")
_CLAIM_GROUPS_COMMON = ("play", "royal", "embargo", "termite", "chaos", "nova", "kraken", "lynx", "fog", "beast",
                        "warlock", "agenda")
_CLAIM_GROUP_PAT = re.compile(
    _EN_WORD_START + r"(" + "|".join(_CLAIM_GROUPS) + r")\d*(?:\.\d)?" + _EN_WORD_END
    + r"|" + _EN_WORD_START + r"(" + "|".join(_CLAIM_GROUPS_COMMON) + r")\s+(?:ransomware|gang|group|集團)", re.I)


def news_claim_group(title):
    """新聞宣稱標題中的勒索集團(正規化);認不出時回傳空字串(未知,不是無)。"""
    m = _CLAIM_GROUP_PAT.search(title or "")
    return norm_group(m.group(1) or m.group(2)) if m else ""


def reports_group_attack(title):
    """初篩的資安語意。即使同一標題也有受害者證實，仍應收錄。"""
    return bool(_NEWS_CLAIM_PAT.search(title) and POSSIBLE_INCIDENT_PAT.search(title) and news_claim_group(title))


def is_news_claim(item, match_watchlist):
    """非 leak-site 管道(新聞)轉述加害者的宣稱,且標題點名監控名單公司、無受害者證實措辭。

    `match_watchlist(標題) -> 命中的公司`;措辭判定都成立後才呼叫,其成本只落在少數候選上。"""
    tags = set(item.get("tags") or [])
    if "darkweb" in tags:
        return False
    title = item.get("title") or ""
    if not _NEWS_CLAIM_PAT.search(title) or _VICTIM_STATEMENT_PAT.search(UNCONFIRMED_PAT.sub(" ", title)):
        return False
    if not ({"ransom", "leak"} & tags or POSSIBLE_INCIDENT_PAT.search(title)):
        return False                             # 「Inventec claims patent win」不是攻擊宣稱
    return bool(match_watchlist(title))


def is_leak_claim(item, match_watchlist):
    """`leak_claim`(§6.3):監控名單命中 ∧((含 ransom/leak 標籤 ∧ 含 darkweb 標籤)∨ 媒體轉述宣稱)。"""
    if not item.get("matchedCompanies"):
        return False
    tags = set(item.get("tags") or [])
    if {"ransom", "leak"} & tags and "darkweb" in tags:
        return True
    return is_news_claim(item, match_watchlist)


def is_unverified_claim(item, match_watchlist):
    """未核實宣稱(`unverifiedClaim`,先制簡報只讀此欄位):leak-site 宣稱或媒體轉述宣稱,且尚未經確認清單獨立確認。

    雙聚合器交叉只證明貼文存在,仍是未核實;媒體轉述宣稱不論優先序走哪條規則(含帶 `vuln` 標籤者)皆同。
    項目須已套用確認清單(`independentConfirmation`)。"""
    if item.get("independentConfirmation") is True:
        return False
    return "darkweb" in (item.get("tags") or []) or is_news_claim(item, match_watchlist)
