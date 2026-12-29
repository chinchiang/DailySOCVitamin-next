#!/usr/bin/env python3
"""公開守門(SPEC §10.1 檢查 1–4 與 6、INV-40/41/42;只用標準函式庫,INV-70)。

對 `docs/` 發布樹做五項檢查,任一失敗即以結束碼 1 結束,工作流程據此不提交、不部署:

  G1 路徑白名單   docs/ 只允許 index.html、style.css、app.js、assets/**、已知模式的 data/**;
                  不含 .nojekyll,任何點開頭的檔案或目錄一律失敗(見下方「為什麼沒有 .nojekyll」);
                  符號連結(檔案或目錄)一律失敗(Pages 打包會解參照,可夾帶 docs/ 以外的內容)
  G2 鍵名白名單   data/run-status.json 的頂層只能有已知鍵
  G3 標記掃描     標記類鍵名(tlp、marking、classification、distribution、handling、sensitivity…)
                  之下出現 AMBER/RED/GREEN 或 Internal/Confidential 等分級值;程式與頁面檔出現
                  「TLP 語境」的受限顏色。比對前做 NFKC、解 HTML 實體、JS／URL／CSS 跳脫並折疊
                  同形字母(西里爾、希臘、小型大寫),反覆至不再變化(`_clean`,G4 共用)
  G4 私有比對     docs/ 的檔案或 JSON 子物件,與私有目錄(confirmations/、state/)的內容位元組相同、
                  正規化 JSON 相同或子物件重疊即失敗;確認清單的「非白名單欄位的值」(note、
                  retracted_reason…)不得出現在 docs/ 的任何檔案(§10.4):8 字以上比子字串,2–7 字只比
                  JSON 字串值或鍵名整值相等;`match` 的 id/company/group/cve 必等於公開資料,不比(AC-P14)
  G6 暗網網址白名單  docs/ 的 JSON 裡,暗網項目(判斷同寫檔出口:`pii.is_darkweb_item`)的 `url` 與來源清單的
                  網址只能是聚合器的通用網址(§10.3;M2 第 22 張)。逐筆網址內含受害者名稱,寫檔出口會換掉;這是它漏掉
                  時的第二道,規則與寫檔出口同一份(`pii.has_unlisted_darkweb_url`)。編號跟著 §10.1 的檢查表:
                  檢查 5 是部署後核對,不在本檔

「私有」在本檔指「不上站台」:儲存庫自 2026-12 起公開(SPEC §3.5;M4 第 39 張),`confirmations/`、`state/` 在庫內可讀,
G4 守的是站台與庫內的分界(站台不顯示確認清單的備註、來源帳與診斷),不是保密。

輸出紀律:失敗訊息只列檢查編號、路徑與筆數,絕不印出被比對的私有內容或網址。

已知限制:
  - 不折疊數字與 leet 寫法(`4MBER`);同形字母只收三類,完整 Unicode confusables 不在範圍內;
  - 2–7 字的機密值嵌在較長字串裡(「撤回:誤認」)或出現在頁面檔時抓不到,靠 confirmations.py 不輸出這些欄位保證;
  - 子物件比對有長度下限(MIN_SUB_LEN),避免 `{"schemaVersion":1}` 這類兩邊都有的小物件誤報;
    因此小於下限的私有小物件外洩不會被抓到;
  - G2 只檢查頂層鍵名,不檢查 warnings[] 內部結構;
  - 只比對私有 JSON 的結構與字串值,不比對二進位檔的片段。

用法: python3 collector/public_gate.py [docs目錄] [私有目錄 ...]   # 預設 docs、confirmations、state
結束碼: 0 通過;1 守門失敗;2 用法或環境錯誤(例如 docs 目錄不存在)
"""
import hashlib
import html
import json
import re
import sys
import unicodedata
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not __package__:                 # 以 `python3 collector/public_gate.py` 直接執行(緊急手冊的用法)時,套件不在匯入路徑上
    sys.path.insert(0, str(ROOT))

from collector import pii  # noqa: E402
# docs/ 以外的私有目錄(§10.1 檢查 4 的比對對象);守門的各個呼叫端都從這裡取,新增私有目錄只改一處
PRIVATE_DIRS = ("confirmations", "state")

CHECK_NAMES = {"G1": "路徑白名單", "G2": "鍵名白名單", "G3": "標記掃描", "G4": "私有比對", "G6": "暗網網址白名單"}

# ── G1 ───────────────────────────────────────────────────────────────────
# 為什麼沒有 .nojekyll:Pages 來源是 GitHub Actions,由工作流程自己決定怎麼建置,本庫沒有 Jekyll 步驟,
# deploy-pages 原樣發布部署包;而 upload-pages-artifact 預設(include-hidden-files: false)本來就排除
# 所有點開頭的檔案,.nojekyll 從未進過部署包。白名單不收點開頭的路徑,和工作流程的預設行為互相印證:
# 部署包恰等於守門通過的樹(INV-51)。日後若改成推送到公開庫的發布器(§3.5),.nojekyll 屬發布器的責任。
_SEG = r"[\w-][\w.-]*"
_MONTH = r"[0-9]{4}-(?:0[1-9]|1[0-2])"           # [0-9] 而不是 \d:共用樣式本身只收半形,不靠使用端加 re.ASCII
_DAY = _MONTH + r"-(?:0[1-9]|[12][0-9]|3[01])"
# 月份、日期的檔名樣式;寫檔出口的保留天數刪檔(write_gate.remove_public_file)共用同一組,樣式只有一個來源
MONTH_PATTERN, DAY_PATTERN = _MONTH, _DAY
# re.ASCII(M2 第 19 張):沒有它,`\w` 也命中中文與全形字母(月份、日期已用 `[0-9]`,不受旗標影響)。整條都加,`assets` 檔名也只收 ASCII 英數字、`_`、`-`、`.`(決議 Q1):公開白名單越窄越好,
# 全形字母看起來像半形、容易混淆;目前 docs/ 的檔名全是 ASCII。日後要發布非 ASCII 檔名,在這裡明確放寬。
ALLOWED_PATHS = [re.compile(p, re.ASCII) for p in (
    r"index\.html", r"style\.css", r"app\.js",
    rf"assets(?:/{_SEG})+",
    r"data/(?:latest|history|watchlist|run-status|preempt-latest)\.json",
    rf"data/archive/(?:index|{_MONTH})\.json",
    rf"data/preempt/(?:index|{_DAY})\.json",
)]

# ── G2 ───────────────────────────────────────────────────────────────────
RUN_STATUS_PATH = "data/run-status.json"
RUN_STATUS_KEYS = frozenset({
    "schemaVersion", "generatedAt", "sourcesOk", "sourcesTotal", "sourcesUnconfigured",
    "criticalErrors", "criticalStale", "warnings",
})

# ── G3 ───────────────────────────────────────────────────────────────────
MARKING_TOKENS = frozenset({
    "marking", "markings", "classification", "classifications", "distribution", "handling",
    "sensitivity", "sensitivities", "caveat", "caveats", "releasability", "dissemination",
})
MARKING_CJK = ("密等", "密級", "密级", "分級", "分级", "機密", "机密", "標記", "标记")
# TLP 語境:TLP 之後隔 0–3 個非字母數字字元再接受限顏色。(?![A-Za-z]) 讓 TLP:REDACTED 不被誤擋
TLP_TEXT = re.compile(r"TLP[\W_]{0,3}(?:AMBER|RED|琥珀|紅|红)(?![A-Za-z])", re.I)
# 標記類欄位的受限值。拉丁字詞以「前後不是字母」為界(REDACTED 不命中),並允許直接接在 TLP 後
RESTRICTED_VALUE = re.compile(
    r"(?:(?<![A-Za-z])|(?<=TLP))"
    r"(?:AMBER|RED|GREEN|CONFIDENTIAL|RESTRICTED|SECRET|PRIVATE|INTERNAL|PROPRIETARY|SENSITIVE"
    r"|LIMITED|NOFORN)(?![A-Za-z])"
    r"|(?<![非不])(?:琥珀|紅|红|機密|机密|密件|限閱|限阅|內部|内部|敏感|不公開|不公开|非公開|非公开)",
    re.I)
TEXT_EXT = frozenset({".html", ".htm", ".js", ".mjs", ".css", ".svg", ".xml", ".txt", ".md"})

_JS_ESC = re.compile(r"\\x([0-9A-Fa-f]{2})|\\u\{([0-9A-Fa-f]{1,6})\}|\\u([0-9A-Fa-f]{4})")
# CSS 跳脫:`\` 加 1–6 位十六進位(可帶一個空白),或 `\` 加非十六進位字元(`\T` 即 `T`)
_CSS_ESC = re.compile(r"\\([0-9A-Fa-f]{1,6})[ \t\n]?|\\([^0-9A-Fa-f\r\n])")
_URL_ESC = re.compile(r"(?:%[0-9A-Fa-f]{2})+")
_TAG = re.compile(r"<[^<>]{0,500}>")
DECODE_ROUNDS = 3     # 多層包裝(實體 → URL → CSS…)最多解幾輪

# 同形字母:西里爾、希臘、小型大寫中長得像拉丁字母者(NFKC 不處理這三類)。只收字母,
# 不收數字與 leet(`4MBER`、`R3D`):那不是同形字,折疊後誤報風險高。`HomoglyphTableTest` 鎖住這個範圍
HOMOGLYPHS = {
    # 西里爾
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T",
    "Х": "X", "У": "Y", "І": "I", "Ј": "J", "Ѕ": "S", "Ԁ": "D", "Ԛ": "Q", "Ԝ": "W",
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s",
    "ԁ": "d", "ԛ": "q", "ԝ": "w", "һ": "h", "ӏ": "l",
    # 希臘
    "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O",
    "Ρ": "P", "Τ": "T", "Υ": "Y", "Χ": "X", "ο": "o", "ν": "v", "ι": "i", "κ": "k", "ρ": "p", "υ": "u",
    # 小型大寫
    "ᴀ": "A", "ʙ": "B", "ᴄ": "C", "ᴅ": "D", "ᴇ": "E", "ɢ": "G", "ʜ": "H", "ɪ": "I", "ᴊ": "J", "ᴋ": "K",
    "ʟ": "L", "ᴍ": "M", "ɴ": "N", "ᴏ": "O", "ᴘ": "P", "ʀ": "R", "ᴛ": "T", "ᴜ": "U", "ᴠ": "V", "ᴡ": "W",
    "ʏ": "Y", "ᴢ": "Z",
}
_HOMOGLYPH_TABLE = str.maketrans(HOMOGLYPHS)


def _norm(s: str) -> str:
    """NFKC(全形→半形),並去除格式字元(零寬空白、軟連字號等)。"""
    s = unicodedata.normalize("NFKC", s)
    return "".join(ch for ch in s if unicodedata.category(ch) != "Cf")


def _chr(code: str) -> str:
    try:
        cp = int(code, 16)
        return "" if 0xD800 <= cp <= 0xDFFF else chr(cp)
    except (ValueError, OverflowError):
        return ""


def _unescape(s: str) -> str:
    """HTML 實體(&#58;、&colon;,含雙重編碼)、JS 跳脫(\\x41、\\u0041、\\u{41})、URL 跳脫(%3A;`+` 不當空白)
    與 CSS 跳脫(\\41 、\\T)。"""
    for _ in range(2):
        s = html.unescape(s)
    s = _JS_ESC.sub(lambda m: _chr(m.group(1) or m.group(2) or m.group(3)), s)
    s = _URL_ESC.sub(lambda m: urllib.parse.unquote(m.group(0)), s)
    return _CSS_ESC.sub(lambda m: _chr(m.group(1)) if m.group(1) else m.group(2), s)


def _clean(s: str) -> str:
    """比對前的正規化(G3、G4 共用):反覆 NFKC、解跳脫、折疊同形字母,直到不再變化,最多 `DECODE_ROUNDS` 輪。"""
    for _ in range(DECODE_ROUNDS):
        out = _norm(_unescape(_norm(s))).translate(_HOMOGLYPH_TABLE)
        if out == s:
            break
        s = out
    return s


def _key_tokens(key: str) -> list:
    k = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", _norm(str(key)))
    return [t for t in re.split(r"[^0-9a-z]+", k.lower()) if t]


def _is_marking_key(key: str) -> bool:
    k = _clean(str(key))
    return ("tlp" in k.lower() or any(t in MARKING_TOKENS for t in _key_tokens(k))
            or any(w in k for w in MARKING_CJK))


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _strings(v)


def _marking_hit(node, under_marking=False) -> bool:
    if isinstance(node, dict):
        for k, v in node.items():
            if TLP_TEXT.search(_clean(str(k))):
                return True
            if _marking_hit(v, under_marking or _is_marking_key(k)):
                return True
        return False
    if isinstance(node, list):
        return any(_marking_hit(v, under_marking) for v in node)
    if isinstance(node, str) and under_marking:
        return bool(RESTRICTED_VALUE.search(_clean(node)))
    return False


# ── G4 ───────────────────────────────────────────────────────────────────
# §10.4:確認清單可進入公開輸出的欄位。其值本來就會出現在 docs/,不能當作洩漏
CONFIRMATION_PUBLIC_KEYS = frozenset({
    "evidence_type", "evidence_urls", "confirmed_at", "confirmed_by", "status", "retracted_at",
    "independentConfirmation", "claimStatus", "confirmationSources", "confirmationRetractions",
    "auditIncomplete",
})
MIN_SUB_LEN = 32      # JSON 子物件(正規化後)的長度下限,低於此不比對
MIN_FILE_BYTES = 32   # 整檔位元組比對的大小下限
MIN_SECRET_LEN = 8    # 非白名單欄位的字串值:此長度以上做子字串比對,所有檔案都掃
MIN_SHORT_SECRET_LEN = 2  # 介於兩者之間者只比對 docs/ JSON 字串值或鍵名「整個相等」(中文說明常短於 8 字);1 字不比


def _canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _h(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def _subobjects(node, skip_keys=frozenset()):
    """產生 node 內所有非空 dict/list 子物件(含自身);skip_keys 之下的值不下探。"""
    if isinstance(node, dict):
        if node:
            yield node
        for k, v in node.items():
            if k not in skip_keys:
                yield from _subobjects(v, skip_keys)
    elif isinstance(node, list):
        if node:
            yield node
        for v in node:
            yield from _subobjects(v, skip_keys)


# `match` 的已知鍵:要生效就必須等於公開資料(項目 id、CVE、監控名單公司、卡片上的集團),
# 其值出現在 docs/ 不是洩漏(AC-P14)。未知鍵不參與比對,值照樣當機密;整個物件被複製仍由子物件比對擋下
MATCH_PUBLIC_KEYS = frozenset({"id", "company", "group", "cve"})


def _secret_strings(node):
    """確認清單中,非白名單欄位的字串值。"""
    if isinstance(node, dict):
        for k, v in node.items():
            if k in CONFIRMATION_PUBLIC_KEYS:
                continue
            if k == "match" and isinstance(v, dict):
                v = {mk: mv for mk, mv in v.items() if mk not in MATCH_PUBLIC_KEYS}
            yield from _secret_strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _secret_strings(v)
    elif isinstance(node, str):
        yield node


def _fold(s: str) -> str:
    return " ".join(_clean(s).casefold().split())


# ── 守門本體 ─────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Finding:
    check: str
    path: str
    detail: str = ""

    def __str__(self) -> str:
        tail = f" {self.detail}" if self.detail else ""
        return f"{self.check} {CHECK_NAMES[self.check]} 失敗:{self.path}{tail}"


def _safe(path: str) -> str:
    # 路徑可能由攻擊者控制(檔名),避免控制字元污染日誌
    return "".join(c if c.isprintable() else "?" for c in path)


def _load_json(path: Path):
    try:
        return json.loads(path.read_bytes().decode("utf-8")), True
    except (ValueError, OSError):
        return None, False


def _list_files(root: Path):
    """(相對路徑, Path, 是否為符號連結),不跟進符號連結目錄。"""
    stack = [root]
    while stack:
        d = stack.pop()
        for p in sorted(d.iterdir()):
            rel = p.relative_to(root).as_posix()
            if p.is_symlink():
                yield rel, p, True
            elif p.is_dir():
                stack.append(p)
            elif p.is_file():
                yield rel, p, False


class _Private:
    """私有目錄的指紋:整檔位元組、正規化 JSON、子物件,以及確認清單的非白名單字串值。"""

    def __init__(self, dirs):
        self.file_hashes = {}      # sha256(bytes) -> 私有檔相對路徑
        self.json_hashes = {}      # sha256(正規化 JSON,含子物件) -> 私有檔相對路徑
        self.secrets = []          # 確認清單非白名單欄位的值(已 fold),子字串比對
        self.short_secrets = set()  # 同上但較短者,只做整值相等比對
        for d in dirs:
            d = Path(d)
            if not d.is_dir():
                continue
            for rel, p, is_link in _list_files(d):
                if is_link:
                    continue
                label = f"{d.name}/{rel}"
                data = p.read_bytes()
                if len(data) >= MIN_FILE_BYTES:
                    self.file_hashes.setdefault(hashlib.sha256(data).hexdigest(), label)
                obj, ok = _load_json(p)
                if not ok:
                    continue
                is_conf = d.name == "confirmations"
                skip = CONFIRMATION_PUBLIC_KEYS if is_conf else frozenset()
                text = _canon(obj)
                if len(text) >= MIN_SUB_LEN:
                    self.json_hashes.setdefault(_h(text), label)
                for sub in _subobjects(obj, skip):
                    t = _canon(sub)
                    if len(t) >= MIN_SUB_LEN:
                        self.json_hashes.setdefault(_h(t), label)
                if is_conf:
                    for s in _secret_strings(obj):
                        f = _fold(s)
                        if len(f) >= MIN_SECRET_LEN:
                            self.secrets.append(f)
                        elif len(f) >= MIN_SHORT_SECRET_LEN:
                            self.short_secrets.add(f)


def _unlisted_darkweb_urls(node) -> int:
    """JSON 裡帶著白名單以外網址的暗網項目筆數;項目在哪一層都算(`latest.json` 的清單、月封存的字典、先制簡報的巢狀)。"""
    if isinstance(node, dict):
        return int(pii.has_unlisted_darkweb_url(node)) + sum(_unlisted_darkweb_urls(v) for v in node.values())
    if isinstance(node, list):
        return sum(_unlisted_darkweb_urls(v) for v in node)
    return 0


def check_public_tree(docs, private_dirs=()):
    """回傳 `Finding` 清單;空清單代表通過。docs 必須是存在的目錄。"""
    docs = Path(docs)
    findings = []
    private = _Private(private_dirs)
    for rel, p, is_link in _list_files(docs):
        shown = _safe(rel)
        if is_link:
            findings.append(Finding("G1", shown, "(符號連結)"))
            continue
        if not any(rx.fullmatch(rel) for rx in ALLOWED_PATHS):
            findings.append(Finding("G1", shown))
        raw = p.read_bytes()
        obj, is_json = (None, False)
        if rel.endswith(".json"):
            obj, is_json = _load_json(p)
            if not is_json:
                findings.append(Finding("G3", shown, "(無法解析為 JSON)"))
        text = raw.decode("utf-8", "replace")

        if rel == RUN_STATUS_PATH:
            if not is_json or not isinstance(obj, dict):
                findings.append(Finding("G2", shown, "(必須是 JSON 物件)"))
            else:
                extra = sorted(set(obj) - RUN_STATUS_KEYS)
                if extra:
                    findings.append(Finding("G2", shown, f"(白名單外鍵名 {len(extra)} 個)"))

        if is_json:
            if _marking_hit(obj):
                findings.append(Finding("G3", shown))
            unlisted = _unlisted_darkweb_urls(obj)
            if unlisted:
                findings.append(Finding("G6", shown, f"({unlisted} 個暗網項目)"))
        elif p.suffix.lower() in TEXT_EXT:
            base = _clean(text)
            if TLP_TEXT.search(base) or TLP_TEXT.search(_TAG.sub("", base)):
                findings.append(Finding("G3", shown))

        # G4
        if len(raw) >= MIN_FILE_BYTES and hashlib.sha256(raw).hexdigest() in private.file_hashes:
            findings.append(Finding("G4", shown, f"(位元組與 {private.file_hashes[hashlib.sha256(raw).hexdigest()]} 相同)"))
        elif is_json:
            hit = None
            for sub in _subobjects(obj):
                t = _canon(sub)
                if len(t) >= MIN_SUB_LEN and _h(t) in private.json_hashes:
                    hit = private.json_hashes[_h(t)]
                    break
            if hit:
                findings.append(Finding("G4", shown, f"(與 {hit} 的內容重疊)"))
        if private.secrets:
            haystacks = [_fold(text)]
            if is_json:
                haystacks.append(_fold("\n".join(_strings(obj))))
            if any(s in h for s in private.secrets for h in haystacks):
                findings.append(Finding("G4", shown, "(含確認清單非白名單欄位的值)"))
                continue
        if is_json and private.short_secrets and {_fold(s) for s in _strings(obj)} & private.short_secrets:
            findings.append(Finding("G4", shown, "(含確認清單非白名單欄位的值)"))
    return findings


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    docs = Path(args[0]) if args else ROOT / "docs"
    private = [Path(a) for a in args[1:]] if len(args) > 1 else [ROOT / d for d in PRIVATE_DIRS]
    if not docs.is_dir():
        print(f"公開守門:找不到發布樹目錄 {_safe(str(docs))}", file=sys.stderr)
        return 2
    findings = check_public_tree(docs, private)
    for f in findings:
        print(f)
    if findings:
        print(f"公開守門失敗:{len(findings)} 項(不得提交或部署)", file=sys.stderr)
        return 1
    print("公開守門:通過")
    return 0


if __name__ == "__main__":
    sys.exit(main())
