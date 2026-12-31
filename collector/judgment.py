"""標籤、受害歸屬與事件語意(SPEC §6.1、§6.2、§6.3、INV-12;只用標準函式庫)。

`judge_tags(item, ctx)` 依內容導出 `matchedCompanies`、`sectors`、衍生標籤(`taiwan`/`ot`/`msft`/`ransom`/`vuln`)
與 `claimGroup`,回傳新項目(不改動輸入)。優先序、Admiralty、處置等判定在之後的票(第 9~13 張)。

**一輪只有一份監控名單**:`JudgmentContext` 持有唯一的 `Watchlist`,收集器的預先過濾(`news_relevant`)與判定共用它。

受害歸屬(§6.2,INV-12):
- leak-site 項目只以 `victimName` 比對;`victimName` 空白時**只看標題**,不得退回比對摘要(摘要是受害者簡介,常列客戶)。
- 新聞項目比對標題＋摘要＋資產;「提及監控名單公司」不等於「該公司遭駭」,須具受害語意(`is_incident`)。
  標題點名的公司才採信摘要的受害語意,且摘要採更嚴格門檻(出現漏洞情報或假設語氣片語即不採信)。
"""
import re
from dataclasses import dataclass

from collector import claims
from collector.source_ledger import Ledger
from collector.watchlist import Watchlist

# 衍生標籤:重判時剝除;來源預設標籤(`sourceTags`)與去重時併入的標籤不得剝除。
DERIVED_TAGS = frozenset({"vuln", "taiwan", "ot", "msft", "ransom", "company-verify"})
CHINA_MARKERS = ("in china", "china-based", "chinese company", "位於中國", "中國企業")


@dataclass(frozen=True)
class JudgmentContext:
    """一輪判定的脈絡。`watchlist` 是這一輪唯一的一份名單;`ledger` 是一輪開始時讀成的來源帳快照(§6.4.1)。

    兩者都必填:漏傳來源帳不能默默退成空帳(INV-50 的精神:缺私有輸入就該中止,而不是照樣發布)。"""
    watchlist: Watchlist
    ledger: Ledger


# ── 資安語意與新聞預先過濾 ────────────────────────────────────────────────

SECURITY_SEMANTIC_PAT = re.compile(
    r"cyber|(?<!life )hack(?!athons?\b)|breach|ransom|malware|spyware|stalkerware|infostealer|stealer\b|trojan|botnet|backdoor"
    r"|rootkit|\bwiper\b|phish|smish|vish|exploit|vulnerab|\bCVE-\d|zero[- ]day|0-day|\bDDoS\b"
    r"|denial[- ]of[- ]service|\bAPT ?\d*\b|espionage|threat actor|intrusion|compromis|data leak|leak site"
    r"|leaked data|stolen data|data theft|infosec|security (?:flaw|bug|incident|update|patch|advisory"
    r"|breach|researchers?|teams?|guidance)|\b(?:OT|ICS|IoT) security|dark ?web|darknet|extort|malicious"
    r"|credential|\bspy(?:ware|ing)\b"
    r"|資安|駭|網攻|網路攻擊|勒索|惡意程式|惡意軟體|漏洞|入侵|資料外洩|個資外洩|網路釣魚|釣魚郵件|零時差"
    r"|unauthori[sz]ed access|data exfiltration|資料外泄"
    r"|個資|竊取|後門|殭屍網路|阻斷服務|網路間諜|資通安全", re.I)


def news_relevant(text, watchlist, *, title=None):
    """經相關性過濾的新聞:須具資安語意,且命中監控名單/臺灣/OT/勒索關鍵字其一。

    `watchlist` 必須是判定所用的同一個物件(`ctx.watchlist`)。"""
    # 「LockBit claims attack on Foxconn」只有宣稱措辭與團體名，仍須交給 §6.3 複查。
    if not SECURITY_SEMANTIC_PAT.search(text):
        headline = text if title is None else title
        return claims.reports_group_attack(headline) and bool(watchlist.match(headline))
    return bool(
        watchlist.match(text) or watchlist.kw_hit(text, "taiwan")
        or watchlist.kw_hit(text, "ot") or watchlist.kw_hit(text, "ransom"))


# ── 標題層的語意樣式 ──────────────────────────────────────────────────────

VULN_TITLE_PAT = re.compile(r"CVE-\d{4}-\d+|vulnerabilit|漏洞|improper |buffer overflow|\bflaws?\b"
                            r"|zero-day|0-day|零時差", re.I)
# 標題層「具名對象遭害」語意,用於推翻 VULN_TITLE_PAT 的誤判(事件報導常一併點名被利用的漏洞)。
# 刻意收斂於「受害」措辭,不含 exploited/under attack 等漏洞情報用語。
BREACH_TITLE_PAT = re.compile(
    r"資料外泄|data exfiltration"
    r"|遭(?:到)?[^,。;、!?\n]{0,12}?(?:勒索|入侵|加密|竊取|外洩|駭|攻破|公布|網攻|攻擊|感染)"
    # 「被」須緊接加害動作,或「被 <某集團/駭客> … 攻擊」:「英業達被列為勒索集團潛在目標」不是事件
    r"|被(?:駭|入侵|加密|竊|勒索|網攻|攻擊|攻破)"
    r"|被[^,。;、!?\n]{0,10}?(?:集團|駭客|組織)[^,。;、!?\n]{0,6}?(?:攻擊|網攻|入侵|勒索|加密|竊|駭|攻破)"
    r"|受(?:到)?(?:駭|網攻|(?:網路|勒索軟體|勒索|駭客)?攻擊|勒索)|受害"
    r"|感染(?:勒索|惡意|病毒)|勒索(?:軟體|病毒)?(?:攻擊|事件|感染)|勒索病毒"
    r"|(?:資料|個資|客戶資料|營業秘密)(?:遭|被)?外洩|外洩事件|遭駭事件"
    r"|hit (?:by|with)|struck (?:by|with)|attacked by|crippled by|breached by"
    r"|(?:data|security)\s+breach|data (?:leak|theft|stolen)"
    r"|\bbreach(?:es|ed)?\b|(?<!life )\bhack(?:ed|s)?\b|\bstole\b|\bstolen\b|\bsteals?\b|\bextort"
    r"|cyber[- ]?attack|ransomware attack|(?:cyber)?security incident|\bcyber[- ]?incident|\bintrusion\b|\bcompromised\b"
    r"|(?:ransomware|malware) infection|infected (?:with|by) (?:ransomware|malware)"
    r"|\b(?:hackers?|attackers?|threat actors?|intruders?|cybercriminals?)\s+(?:\w+\s+){0,2}?"
    r"(?:accessed|gained (?:unauthori[sz]ed )?access|broke into|infiltrated)|unauthori[sz]ed access"
    r"|claims? (?:attack|breach|hack)|suffers? (?:a |an )?(?:cyber|ransom|attack|breach|outage)"
    r"|網路攻擊|資安事件|駭客入侵|入侵事件|個資外洩|資料外洩"
    r"|claim(?:s|ed)?\s+(?:responsibility|to have)|listed on .{0,20}leak site"
    r"|victim of|confirms? (?:breach|ransomware|cyber)|discloses? (?:a |an )?(?:cyber|security|ransomware|data)",
    re.I)
# 反例片語:漏洞「被勒索集團利用」是漏洞情報,不是該廠商遭駭。片語一律以「漏洞/產品」為主詞並涵蓋到子句結尾;
# 受害措辭全部落在這些片語內才不算事件(見 victim_semantics)。
_VULN_SUBJECT = r"(?:漏洞|弱點|缺陷|零時差|零日|0-?day|CVE-\d{4}-\d+)"
_VULN_SUBJECT_EN = r"(?:flaws?|vulnerabilit(?:y|ies)|bugs?|zero-days?|0-days?|CVE-\d{4}-\d+)"
# 「產品被利用」不等於「公司遭駭」:「Hackers exploit ASUS flaw to hack routers」受害者是使用者手上的設備,不是廠商本身。
# 刻意不含 servers/network/systems:「Hackers breach ASUS servers」是公司自己的伺服器遭入侵。
_PRODUCT_EN = (r"(?:routers?|devices?|phones?|smartphones?|handsets?|cameras?|webcams?|dvrs?|nvrs?|nas"
               r"|modems?|access points?|iot|motherboards?|chipsets?|firmware|drivers?|laptops?|tablets?|gpus?)")
_PRODUCT_ZH = r"(?:路由器|手機|攝影機|監視器|主機板|網通設備|網通裝置|物聯網設備|物聯網裝置|IoT ?裝置|NAS)"
PRODUCT_COMPROMISE_PAT = re.compile(
    r"\b" + _PRODUCT_EN + r"\b[^.;,]{0,40}?\b(?:hacked|compromised|hijacked|breached|infected|exploited"
    r"|taken over|enslaved|backdoored)\b"
    r"|\b(?:hack(?:s|ed|ing)?|compromis\w*|hijack\w*|breach\w*|infect\w*|takes? over|took over|enslav\w*"
    r"|control\w*|target\w*|exploit\w*|abus\w*)\s+(?:[\w.-]+\s+){0,3}?" + _PRODUCT_EN + r"\b"
    r"|" + _PRODUCT_ZH + r"[^,。;,;!?]{0,6}?[遭被受][^,。;,;!?]*", re.I)
BREACH_TITLE_EXCLUDE = re.compile(
    # 假設語氣的漏洞描述:「flaw could let attackers breach …」不是已發生的遭駭事件;
    # 「may have breached」是對已發生事件的保留說法,不在此列
    r"\b(?:could|may|might|can|allows?|lets?|enables?|would)\b(?!\s+have\b)[^.;]{0,40}?"
    r"\b(?:breach|hack|steal|compromise|hijack|take over|access|infiltrat|break into|encrypt|exfiltrat)\w*"
    r"|" + _VULN_SUBJECT + r"[^,。;,;!?]{0,12}?[遭被][^,。;,;!?]{0,10}?利用[^,。;,;!?]*"
    r"|\b" + _VULN_SUBJECT_EN + r"\b[^.;,]{0,30}?\bexploited\b[^.;,]*"
    # 中文假設/防範語氣:「漏洞恐讓駭客入侵」「籲盡速更新以免受害」;使用者(非公司)受害
    r"|(?:避免|以免|防止|免於|預防|防範|降低)[^,。;,;!?]*"
    r"|(?:讓|使|允許|導致)(?:駭客|攻擊者|遠端攻擊者|攻擊方|未經授權)[^,。;,;!?]{0,12}?"
    r"(?:入侵|駭|攻擊|竊取|外洩|勒索|控制|執行|存取)[^,。;,;!?]*"
    r"|(?:用戶|使用者|消費者|民眾|網友)[^,。;,;!?]{0,6}?(?:受害|遭駭|被駭|遭竊)[^,。;,;!?]*"
    r"|" + PRODUCT_COMPROMISE_PAT.pattern, re.I)


# 否認與預防僅作用於同一子句，後續另有證實時仍可成立。未核實的集團宣稱先由 §6.3 處理。
# 「failed to prevent」「could not block」「did not deny」是沒擋住或沒否認，事件仍成立；「denied service」不是否認。
_NOT_DONE = "".join(f"(?<!{w} )" for w in (
    "failed to", "failing to", "fails to", "fail to", "failure to", "unable to", "not", "n't", "n’t", "never"))
_NO_INCIDENT = re.compile(
    r"\b(?:" + _NOT_DONE + r"(?:denies|deny|denied(?! (?:service|access|entry)\b))"
    r"|no evidence of|no (?=(?:data |security )?breach)|(?:at|the|a) risk of"
    r"|not (?:suffer|experience|have suffered|(?:been )?(?:hacked|breached|compromised))"
    r"|" + _NOT_DONE + r"(?:prevent(?:s|ed|ing)?|avoid(?:s|ed|ing)?"
    r"|block(?:s|ed|ing)?(?= (?:a |an )?(?:ransomware|cyber))))\b"
    r"|否認|未遭|並未被|沒有遭|成功攔截|" + claims.UNCONFIRMED_PAT.pattern, re.I)
_NEGATED_SUFFIX = re.compile(r"\s+(?:(?:was|is) )?(?:denied by|not confirmed|prevention\b)", re.I)
_CLAUSE = re.compile(r"[，,。.;；!?！？\n]|\b(?:but|however|yet|after|following)\b|但(?:是)?|然而", re.I)


def victim_semantics(text):
    """text 有「具名對象遭害」的措辭,且至少一處不在漏洞情報/假設語氣片語之內。"""
    spans = [m.span() for m in BREACH_TITLE_EXCLUDE.finditer(text)]
    for denial in _NO_INCIDENT.finditer(text):
        boundary = _CLAUSE.search(text, denial.end())
        spans.append((denial.start(), boundary.start() if boundary else len(text)))
    for match in BREACH_TITLE_PAT.finditer(text):
        if any(s <= match.start() and match.end() <= e for s, e in spans):
            continue
        if _NEGATED_SUFFIX.match(text, match.end()):
            continue
        return True
    return False


# ── 臺灣關聯 ──────────────────────────────────────────────────────────────

def china_vs_taiwan(text, ctx):
    """回傳 `(內文含中國企業字樣, 內文含臺灣關鍵字)`。"""
    return any(m in text.lower() for m in CHINA_MARKERS), bool(ctx.watchlist.kw_hit(text, "taiwan"))


def country_conflict(victim_country, text_china, taiwan_keyword):
    """國別矛盾的內文部分:來源標受害者在臺灣,內文卻明寫中國企業,又無臺灣關鍵字(§6.4.2、決議 D-3)。

    評鑑還要另外確認「未命中監控名單、無獨立確認」才評 5;臺灣關聯只需要這一段。"""
    return victim_country == "TW" and bool(text_china) and not taiwan_keyword


def country_tw(item, text, ctx):
    """來源標記的受害者國別為臺灣,且內文未明寫為中國企業(與內文矛盾時不採信)。"""
    if item.get("victimCountry") != "TW":
        return False
    china, taiwan = china_vs_taiwan(text, ctx)
    return not country_conflict("TW", china, taiwan)


def item_text(item):
    return " ".join([item.get("title") or "", item.get("summary") or "", item.get("assets") or ""])


def taiwan_content(item, ctx):
    """內容本身是否涉臺:臺灣關鍵字、監控名單公司或受害者國別為 TW(**不看來源預設標籤**)。

    TWCERT/CC TVN 漏洞公告收錄的就是臺灣廠商產品,依定義涉臺;資安新聞頻道(轉載)則須看內容。"""
    if item.get("sourceKey") == "twcert":
        return True
    text = item_text(item)
    return bool(ctx.watchlist.kw_hit(text, "taiwan") or item.get("matchedCompanies") or country_tw(item, text, ctx))


# ── 事件語意 ──────────────────────────────────────────────────────────────

def is_incident(item, ctx):
    """是否為「具名對象遭害」的事件(而非僅提及該公司)。

    結構性受害者(leak-site 貼文、`victimName`)由來源欄位確立;其餘須標題具備受害語意。標題的受害語意只歸屬
    「標題本身點名」的對象;監控名單公司只出現在摘要時,標題須以產業別描述受害者(「Taiwanese chipmaker hit by
    ransomware」)才採信。摘要的受害語意僅在標題點名監控名單公司時採信,且任何漏洞情報或假設語氣片語出現即不採信。"""
    tags = set(item.get("tags") or [])
    if item.get("victimName") or "darkweb" in tags:
        return True
    if claims.is_news_claim(item, ctx.watchlist.match):
        return True                              # 宣稱即「點名的公司遭害」的主張(計未核實)
    title = item.get("title") or ""
    named = bool(ctx.watchlist.match(title))
    if victim_semantics(title):
        return named or not item.get("matchedCompanies") or bool(ctx.watchlist.sector_match(title, tw=True))
    summary = item.get("summary") or ""
    # 摘要的否認、預防與假設語氣只排除所在子句（victim_semantics）：事件報導常一併寫出防堵措施與被利用的漏洞。
    return (named and not _NO_INCIDENT.search(title) and not _NEGATED_SUFFIX.search(title)
            and victim_semantics(summary))


# ── 歸屬與標籤 ────────────────────────────────────────────────────────────

def attribute_companies(item, ctx):
    """受害歸屬(§6.2):回傳 `matchedCompanies`。"""
    if item.get("victimName"):
        return ctx.watchlist.match(item["victimName"], victim=True)
    if "darkweb" in (item.get("tags") or []):
        return ctx.watchlist.match(item.get("title") or "")       # 空白的受害者名稱:只看標題,不退回摘要
    return ctx.watchlist.match(item_text(item))


def victim_companies(item, ctx):
    """受害公司(INV-12):新聞項目只歸給**標題**點名的公司,標題未點名者才退回全部命中;leak-site 項目由
    `victimName` 結構性確立,取全部命中。順帶提及者(例如摘要裡的客戶)不是受害公司。

    `matchedCompanies` 保留所有命中(供顯示與臺灣關聯),進 KPI、歷史受害公司與確認比對的一律用這個函式。"""
    matched = item.get("matchedCompanies") or []
    if "darkweb" not in (item.get("tags") or []) and not item.get("victimName"):
        in_title = {c["id"] for c in ctx.watchlist.match(item.get("title") or "")}
        matched = [c for c in matched if c["id"] in in_title] or matched
    return matched


def victim_sectors(item, ctx):
    """產業別(KPI 用):只取受害公司與產業關鍵字,不取順帶提及者。回傳排序後的群組 id 清單。

    「Foxconn hit by ransomware」摘要順帶提到 Quanta 時,產業別只有 electronics,不得同時計入 big5。"""
    text = item_text(item)
    keyword_sectors = set(ctx.watchlist.sector_match(text, tw=country_tw(item, text, ctx)))
    return sorted({c["sector"] for c in victim_companies(item, ctx)} | keyword_sectors)


def judge_tags(item, ctx):
    """導出 `matchedCompanies`、`sectors`、衍生標籤與 `claimGroup`。回傳新項目,不改動輸入。"""
    it = dict(item)
    it["tags"] = list(item.get("tags") or [])
    title = it.get("title") or ""
    text = item_text(it)
    wl = ctx.watchlist
    it["matchedCompanies"] = attribute_companies(it, ctx)
    tw_country = country_tw(it, text, ctx)
    sectors = {m["sector"] for m in it["matchedCompanies"]} | set(wl.sector_match(text, tw=tw_country))
    it["sectors"] = sorted(sectors)
    if (wl.kw_hit(text, "taiwan") or it["matchedCompanies"] or tw_country) and "taiwan" not in it["tags"]:
        it["tags"].append("taiwan")
    if wl.kw_hit(text, "ot") and "ot" not in it["tags"]:
        it["tags"].append("ot")
    if "msft" not in it["tags"] and (it.get("sourceKey") == "psirt_msrc" or wl.kw_hit(text, "msft")):
        it["tags"].append("msft")
    if wl.kw_hit(text, "ransom") and "ransom" not in it["tags"]:
        it["tags"].append("ransom")
    # 漏洞類判定:漏洞公告不等於遭駭事件。遭駭事件的標題常一併點名「被利用的漏洞」,若僅憑標題含漏洞字樣就改判為
    # 漏洞公告,該事件會被降級並掉出 KPI —— 漏報比誤報危險。因此標題同時具備「事件」語意且有具名受害對象時,維持事件
    # 分類;純漏洞情報(無具名受害者)一律仍標 vuln。結構性受害者由來源欄位確立,不靠標題措辭推斷。
    # 須在 ransom 等衍生標籤之後判定:is_incident() 的新聞宣稱判斷會看 ransom 標籤。
    structural = bool(it.get("victimName") or "darkweb" in it["tags"])
    named_victim = structural or bool(it["matchedCompanies"])
    incident_title = named_victim and is_incident(it, ctx)
    # 「Thousands of ASUS routers hacked」:標題點名廠商、受害的是其產品 → 產品層級(比照漏洞)。
    # 結構性受害者的 is_incident 一定為真,incident_title 已擋下,所以這裡不必再排除它們。
    product_level = bool(wl.match(title)) and bool(PRODUCT_COMPROMISE_PAT.search(title))
    if "vuln" not in it["tags"] and (VULN_TITLE_PAT.search(title) or product_level) and not incident_title:
        it["tags"].append("vuln")
    it["claimGroup"] = claims.news_claim_group(title) if claims.is_news_claim(it, wl.match) else None
    return it


def strip_derived_tags(item):
    """剝除可由內容導出的標籤(保留 `sourceTags` 與非衍生標籤)。回傳新項目。

    重判前必須先剝除:`judge_tags` 只會追加標籤,舊規則加上的 `vuln` 等永遠去不掉。"""
    base = set(item.get("sourceTags") or [])
    out = dict(item)
    out["tags"] = [t for t in (item.get("tags") or []) if t not in DERIVED_TAGS or t in base]
    return out
