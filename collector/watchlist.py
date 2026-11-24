"""監控名單載入與公司比對(SPEC §5.8、§6.2;只用標準函式庫,INV-70)。

監控名單是組態(`collector/watchlist.json`),不是程式。群組數量不限,每個群組對應一項 KPI(`kpiKey`);
預設資料集是電子五哥、半導體 18 家、電子製造 18 家。增刪公司與群組由擁有者決定;名單與本檔屬判定層
(`rule_discipline.JUDGMENT_FILES`),改動的拉取請求要附三節與回放差異筆數,但不遞增 `RULES_VERSION`
(M2 第 09 張,決議 M2-Q4～Q6)。**一輪只有一份監控名單**:收集器的預先過濾與判定共用同一個
`Watchlist` 物件(由 `judgment.JudgmentContext` 持有)。

比對規則(沿用既有行為,A 級):
- 英文別名以 ASCII 英數字界定字詞邊界(緊貼中文字亦可比對);比對前先遮蔽 `en_exclude`/`en_exclude_regex`
  (同名他國公司或刊物,如 Quanta Services)。
- 中文別名以子字串比對,比對前先遮蔽 `zh_exclude`(中文常用詞中含別名者,如「東南亞科技」含「南亞科」)。
- `victim=True`(leak-site 受害者名稱)另認官方網域(含子網域)與整名相符的正式名/縮寫(`victim_aliases`);
  `victim_aliases` **不得**用於新聞全文比對。

本檔不使用 `.replace()`(專案的寫檔出口掃描會把它當成寫檔呼叫)。
"""
import json
import re
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent / "watchlist.json"
RESERVED_KPI_KEYS = frozenset({"ransomLeak", "unverified"})
KEYWORD_KEYS = ("sector", "msft", "taiwan", "ransom", "ot", "edge")

EN_WORD_START, EN_WORD_END = r"(?<![A-Za-z0-9_])", r"(?![A-Za-z0-9_])"
_ASCII_W = "A-Za-z0-9_"

# ccTLD 下的二級公共後綴(company.com.tw 的可註冊網域是 company.com.tw,不是 com.tw)
_SLD_LABELS = {"com", "net", "org", "edu", "gov", "co", "ac", "or", "ne", "go", "idv", "mil"}
_HOST_PAT = re.compile(r"(?<![a-z0-9-])((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63})(?![a-z0-9-])")
_LEGAL_FORMS = re.compile(r"\b(?:inc|incorporated|corp|corporation|co|ltd|limited|llc|plc)\b")


def ascii_regex(pattern):
    """把名單內手寫 regex 的 \\b \\B \\w \\W \\d 改為 ASCII 語意(與前端 JS 及 EN_WORD 一致)。

    Python 的 \\b 依 Unicode 判斷:「Novatek遭駭」中 Novatek 後接中文字時 Python 不認為是字詞邊界、JS 認為是,
    兩邊比對結果不一致。\\s 維持 Unicode 語意(JS 亦然)。"""
    out, i, in_class = [], 0, False
    while i < len(pattern):
        ch = pattern[i]
        if ch == "\\" and i + 1 < len(pattern):
            nxt = pattern[i + 1]
            if not in_class and nxt == "b":
                out.append(f"(?:(?<![{_ASCII_W}])(?=[{_ASCII_W}])|(?<=[{_ASCII_W}])(?![{_ASCII_W}]))")
            elif not in_class and nxt == "B":
                out.append(f"(?:(?<=[{_ASCII_W}])(?=[{_ASCII_W}])|(?<![{_ASCII_W}])(?![{_ASCII_W}]))")
            elif nxt == "w":
                out.append(_ASCII_W if in_class else f"[{_ASCII_W}]")
            elif nxt == "W" and not in_class:
                out.append(f"[^{_ASCII_W}]")
            elif nxt == "d":
                out.append("0-9" if in_class else "[0-9]")
            else:
                out.append(pattern[i:i + 2])
            i += 2
            continue
        if ch == "[" and not in_class:
            in_class = True
        elif ch == "]" and in_class:
            in_class = False
        out.append(ch)
        i += 1
    return "".join(out)


def registrable_domain(host):
    """可註冊網域:取最後兩層;ccTLD 的二級公共後綴(.com.tw、.co.jp …)取最後三層。"""
    labels = [x for x in str(host or "").lower().strip(".").split(".") if x]
    if len(labels) < 2:
        return ""
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in _SLD_LABELS:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def victim_domains(name):
    """受害者名稱中出現的可註冊網域(leak-site 常以 quantatw.com、LARGAN.COM.TW 發布)。"""
    return {registrable_domain(h) for h in _HOST_PAT.findall(str(name or "").lower())} - {""}


def whole_name(s):
    """受害者名稱整名比對用:小寫、標點轉空白、去法律形式後綴(inc/corp/co/ltd…)。

    刻意不去 technology/group 等字:「ASE Technology」縮成「ase」會與無關的 ASE 混淆。
    這只用於監控名單的整名比對;宣稱身分的正規化另見 `claims.victim_key`(與個資遮蔽共用)。"""
    n = re.sub(r"[^a-z0-9一-鿿 ]", " ", str(s or "").lower())
    n = _LEGAL_FORMS.sub(" ", n)
    return re.sub(r"\s+", " ", n).strip()


def validate(data):
    """名單結構檢查(§5.8)。回傳問題清單,空表示通過。"""
    problems = []
    if not isinstance(data, dict):
        return ["名單不是物件"]
    if data.get("schemaVersion") != 1:
        problems.append("schemaVersion 必須為 1")
    groups = data.get("groups")
    if not isinstance(groups, list) or not groups:
        return problems + ["groups 必須是至少一個群組的清單"]
    kpi_keys, group_ids, company_ids = set(), set(), set()
    for g in groups:
        gid = g.get("id") if isinstance(g, dict) else None
        if not isinstance(gid, str) or not gid:
            problems.append("群組缺少 id")
            continue
        if gid in group_ids:
            problems.append(f"群組 id 重複:{gid}")
        group_ids.add(gid)
        kpi = g.get("kpiKey")
        if not isinstance(kpi, str) or not kpi:
            problems.append(f"{gid}:缺少 kpiKey")
        elif kpi in RESERVED_KPI_KEYS:
            problems.append(f"{gid}:kpiKey 不得為保留字 {kpi}")
        elif kpi in kpi_keys:
            problems.append(f"{gid}:kpiKey 重複 {kpi}")
        kpi_keys.add(kpi)
        for field in ("zh", "en"):
            if not isinstance(g.get(field), str) or not g[field]:
                problems.append(f"{gid}:缺少 {field}")
        companies = g.get("companies")
        if not isinstance(companies, list):
            problems.append(f"{gid}:companies 必須是清單")
            continue
        for c in companies:
            cid = c.get("id") if isinstance(c, dict) else None
            if not isinstance(cid, str) or not cid:
                problems.append(f"{gid}:公司缺少 id")
                continue
            if cid in company_ids:
                problems.append(f"公司 id 重複:{cid}")
            company_ids.add(cid)
            for field in ("zh", "en"):
                if not isinstance(c.get(field), str) or not c[field].strip():
                    problems.append(f"{cid}:缺少 {field}")
            for field in ("aliases_zh", "aliases_en", "zh_exclude", "en_exclude", "en_exclude_regex", "domains",
                          "victim_aliases"):
                v = c.get(field, [])
                if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                    problems.append(f"{cid}:{field} 必須是字串清單")
    for g in groups:
        if isinstance(g, dict):
            gid, targets = g.get("id"), g.get("suppressKeywordOnly", [])
            if not isinstance(targets, list) or not all(isinstance(t, str) for t in targets):
                problems.append(f"{gid}:suppressKeywordOnly 必須是字串清單")
                continue
            for target in targets:
                if target == gid:
                    problems.append(f"{gid}:suppressKeywordOnly 不得指向自己")
                elif target not in group_ids:
                    problems.append(f"{gid}:suppressKeywordOnly 指向不存在的群組 {target}")
    kw = data.get("keywords")
    if not isinstance(kw, dict):
        return problems + ["keywords 必須是物件"]
    for key in KEYWORD_KEYS:
        if key not in kw:
            problems.append(f"keywords 缺少 {key}")
        elif key == "sector":
            if not isinstance(kw[key], dict):
                problems.append("keywords.sector 必須是物件")
            else:
                for gid, spec in kw[key].items():
                    if gid not in group_ids:
                        problems.append(f"keywords.sector 指向不存在的群組 {gid}")
                    if not (isinstance(spec, dict) and isinstance(spec.get("en"), list) and isinstance(spec.get("zh"), list)):
                        problems.append(f"keywords.sector.{gid} 必須有 en 與 zh 清單")
        elif not isinstance(kw[key], list) or not all(isinstance(x, str) for x in kw[key]):
            problems.append(f"keywords.{key} 必須是字串清單")
    return problems


def _compile(data):
    companies = []
    for g in data["groups"]:
        for c in g["companies"]:
            pats = [re.compile(EN_WORD_START + re.escape(a) + EN_WORD_END, re.I) for a in c.get("aliases_en", [])]
            # en_exclude:同名他國公司或刊物(Quanta Services、Quanta Magazine)。比對前先遮蔽這些片語,避免短別名
            # 造成跨公司誤判;若同一則另有明確別名(如 "Quanta Computer")仍會命中,不損失召回率。
            excl = [re.escape(x) for x in c.get("en_exclude", []) if str(x).strip()]
            # en_exclude_regex:別名同時是英文常用詞時(如 GIGABYTE 與「500 gigabytes of data」)
            excl += [ascii_regex(x) for x in c.get("en_exclude_regex", []) if str(x).strip()]
            # zh_exclude:中文常用詞中含別名的片語。中文別名以子字串比對、沒有字詞邊界可用,只能逐一列出遮蔽。
            zh_excl = sorted((x for x in c.get("zh_exclude", []) if str(x).strip()), key=len, reverse=True)
            # 受害者名稱專用:官方網域與「整名相符」的正式名/縮寫。縮寫不放進全文別名:新聞的
            # 「UMC Health System」不是聯電。
            names = {whole_name(n) for n in [c["en"], c["zh"], *c.get("victim_aliases", [])]} - {""}
            domains = {registrable_domain(d) for d in c.get("domains", [])} - {""}
            companies.append({"group": g["id"], "c": c, "en_pats": pats, "zh_aliases": c.get("aliases_zh", []),
                              "zh_excl": zh_excl, "en_excl": re.compile("|".join(excl), re.I) if excl else None,
                              "victim_names": names, "domains": domains})
    return companies


def _member(company):
    """`watchlistMeta.members` 的一筆:id、中英名稱與子產業(沒有子產業就不帶);比對用欄位不外流。"""
    row = {"id": company["id"], "zh": company["zh"], "en": company["en"]}
    if company.get("sub"):
        row["sub"] = company["sub"]
    return row


class WatchlistError(Exception):
    """監控名單檔讀不了或解析不了。訊息會進日誌,不帶路徑與檔案內容。"""


class Watchlist:
    """監控名單與其比對規則。編譯結果與關鍵字快取屬於物件本身,以另一份名單建立的物件不會沿用本份的快取。"""

    def __init__(self, data):
        problems = validate(data)
        if problems:
            raise ValueError("監控名單不合格:" + ";".join(problems[:5]))
        self.data = data
        self._companies = _compile(data)
        self._kw_cache = {}
        self._sector_pats = {}
        # 公司 id / 正式名 / 別名(小寫)→ id;供人工確認清單以簡稱登錄(第 08 張)
        self.name_to_id = {
            str(n).strip().lower(): w["c"]["id"]
            for w in self._companies
            for n in [w["c"]["id"], w["c"]["zh"], w["c"]["en"], *w["c"].get("aliases_zh", []),
                      *w["c"].get("aliases_en", []), *w["c"].get("victim_aliases", [])]
            if str(n).strip()
        }

    @classmethod
    def load(cls, path=None):
        """讀監控名單檔。讀不了或解析不了丟 `WatchlistError`(訊息不帶路徑):用空的名單判定會把所有項目判錯,
        所以呼叫端(整輪)應中止,不得以空名單繼續(M3 第 05 張;與確認清單、來源帳一致,INV-50)。"""
        try:
            data = json.loads(Path(path or DEFAULT_PATH).read_text(encoding="utf-8"))
        except OSError as exc:
            raise WatchlistError(f"監控名單無法讀取({type(exc).__name__})") from None
        except (ValueError, RecursionError) as exc:           # 壞位元組(UnicodeDecodeError 是 ValueError)也在這裡
            raise WatchlistError(f"監控名單無法解析({type(exc).__name__})") from None
        try:
            return cls(data)
        except ValueError as exc:                             # 是 JSON 但內容不合格(`validate` 的訊息,不含檔案內容以外的東西)
            raise WatchlistError(str(exc)) from None

    @property
    def meta(self):
        """供 `watchlistMeta` 使用:群組、KPI 鍵、子產業與名稱;前端文字一律讀這裡,不寫死。

        `members` 是群組分頁「監控範圍」的公司名單(M2 第 10 張):只帶 id、中英名稱與子產業,
        別名、排除詞、網域等比對用欄位不外流。"""
        return [{"id": g["id"], "kpiKey": g["kpiKey"], "zh": g["zh"], "en": g["en"],
                 "subsectors": list(g.get("subsectors", [])), "companies": len(g["companies"]),
                 "members": [_member(c) for c in g["companies"]]}
                for g in self.data["groups"]]

    def match(self, text, victim=False):
        """回傳 `[{sector, id, zh, en, ticker?, sub?}]`;`sector` 是群組 id。

        `victim=True`(leak-site 受害者名稱):另認官方網域(含子網域)與整名相符的正式名/縮寫。"""
        hits = []
        text = str(text or "")
        low = text.lower()
        doms = victim_domains(text) if victim else set()
        whole = whole_name(text) if victim else ""
        for w in self._companies:
            scope = w["en_excl"].sub(lambda m: " " * len(m.group(0)), low) if w["en_excl"] else low
            zh_scope = text
            for phrase in w["zh_excl"]:
                zh_scope = ("　" * len(phrase)).join(zh_scope.split(phrase))
            # 非受害者模式時 doms 與 whole 都是空的,所以網域與整名比對只在 victim=True 時有作用
            hit = any(p.search(scope) for p in w["en_pats"]) or any(a in zh_scope for a in w["zh_aliases"]) \
                or bool(doms & w["domains"] or whole in w["victim_names"])
            if hit:                                                   # 公司 id 由 validate() 保證唯一,不會重複命中
                c = w["c"]
                hit_row = {"sector": w["group"], "id": c["id"], "zh": c["zh"], "en": c["en"]}
                if c.get("ticker"):
                    hit_row["ticker"] = c["ticker"]
                if c.get("sub"):
                    hit_row["sub"] = c["sub"]
                hits.append(hit_row)
        return hits

    def kw_hit(self, text, key):
        """ASCII 關鍵字以字詞邊界比對(避免 'ics' 誤中 'electronics'),中日韓字串以子字串比對。"""
        if key not in KEYWORD_KEYS or key == "sector":
            raise KeyError(f"不是關鍵字表:{key}")
        if key not in self._kw_cache:
            ascii_kws, cjk_kws = [], []
            for k in self.data["keywords"][key]:
                (ascii_kws if k.isascii() else cjk_kws).append(k)
            pat = re.compile(EN_WORD_START + "(?:" + "|".join(re.escape(k) for k in ascii_kws) + ")" + EN_WORD_END,
                             re.I) if ascii_kws else None
            self._kw_cache[key] = (pat, cjk_kws)
        pat, cjk_kws = self._kw_cache[key]
        if pat and pat.search(text):
            return True
        return any(k in text for k in cjk_kws)

    def sector_match(self, text, tw=False):
        """一般性產業關鍵字(需同時具臺灣關聯)。`tw=True`:臺灣關聯已由結構化欄位確立(leak-site 受害者國別為 TW)。"""
        if not tw and not self.kw_hit(text, "taiwan"):
            return []
        out = []
        for sector, kws in self.data["keywords"]["sector"].items():
            pat = self._sector_pats.get(sector)
            if pat is None:
                words = [re.escape(k) for k in kws["en"] if str(k).strip()]
                pat = self._sector_pats[sector] = re.compile(
                    EN_WORD_START + "(?:" + "|".join(words) + ")" + EN_WORD_END, re.I) \
                    if words else re.compile(r"(?!x)x")
            # 英文以字詞邊界比對(子字串比對曾使 "odmx" 命中 "odm"),中文維持子字串
            if pat.search(text) or any(k in text for k in kws["zh"]):
                out.append(sector)
        return out
