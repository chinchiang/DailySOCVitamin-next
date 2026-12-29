"""公開站台查核(M4 第 14 張;SPEC §13.11 第 5 點、§10.1):把站台提供的每個檔案抓下,確認與部署 artifact 位元組相同、
沒有私有特徵,且已知的私有路徑都回 404。

用法(兩步;第一步下載 artifact 需要登入 GitHub,所以放在工具外,工具本身只讀公開站台):
    gh run download <最近一次部署的執行編號> -n github-pages -D <目錄>      # 得到 <目錄>/artifact.tar
    python3 -B -m tools.audit_pages --artifact <目錄>/artifact.tar
  部署執行編號:`gh run list -w deploy-pages.yml -L 1`。artifact 只保留 1 天;每天兩輪收集都會重新部署。

為什麼以 artifact 為清單:Pages 由 Actions 部署,每次**整站替換**,站台提供的檔案就是最近一次部署的 artifact。
不必在部署那一版的 checkout 執行(比對對象是 artifact,不是本機 `docs/`);私有特徵與來源帳讀的是本機的 `state/`、
`confirmations/`、`collector/`,用目前的 `main` 即可。

查什麼(輸出的「特徵」列逐類寫出處與筆數,不印字串本身):
  - 每個檔案:與 artifact 不符;原始碼識別字(`collector/*.py` 含底線、10 字以上的函式與類別名稱,自動收集;
    另加 SPEC 舉例的舊系統 `classify_priority`,它在舊庫 `collector/collect.py`,新庫沒有);來源帳的 7 個欄位名;
    來源帳人工依據(8 字以上);`tools/secret_scan` 的機密樣式。
  - 公開守門 G1～G6 跑在**下載的內容**上(確認清單非白名單欄位、`state/` 與 `confirmations/` 的子物件比對都在 G4)。
  - 公開爬取的交叉核對:`index.html`、`app.js` 引用的路徑與封存索引的月份,都要在 artifact 裡。
  - 私有路徑探測(`PRIVATE_PROBES`):都要回 404。

結束碼:
    0  每個檔案都與 artifact 相同,而且沒有任何發現
    1  有發現(類別印在標準錯誤)
    2  查核未完成:artifact 讀不了或含特殊成員、缺 `data/latest.json`、任一檔案下載失敗(含 404)、
       私有路徑探測回 404 與 200 以外的狀態或網路錯誤、來源帳缺失或損毀

限制(必須知道):
  - 來源帳的**裸數字**不搜:公開資料裡到處都是,搜了沒有意義。SPEC §13.11 第 5 點寫明來源帳由整輪測試
    (`tests/test_pipeline.py` 的 `RoundTest`)保證;這裡查欄位名、人工依據與 G4 的子物件比對。
  - 短於 8 字的人工依據不做子字串比對(誤報太多;公開守門另以「整個相等」比對短字串)。
  - `app.js` 動態組出的路徑(如 `assets/<id>-<kind>.webp`)爬不到,由 artifact 清單涵蓋。
  - 機密樣式只認 `tools/secret_scan.PATTERNS` 的已知格式;M4 的四把來源金鑰(NVD 是 UUID、OTX 是 64 字十六進位等)
    沒有專屬格式可認,工具也讀不到金鑰值,所以**這四把金鑰外洩查不出來**。它們的防線在收集端:金鑰只放請求標頭、
    錯誤訊息遮蔽、curl 備援不繼承(`collector/http_fetch.py`)。
"""
import argparse
import ast
import hashlib
import http.client
import json
import posixpath
import re
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

from collector import public_gate
from collector.source_ledger import LedgerError, load_ledger
from tools.secret_scan import PATTERNS, scan_text

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://chinchiang.github.io/DailySOCVitamin-next/"
# SPEC §13.11 第 5 點舉的例子:舊系統(舊庫 `collector/collect.py`)的判定函式,新庫沒有,自動收集收不到,另外列
LEGACY_IDENTIFIERS = ("classify_priority",)
# 來源帳的欄位名(`collector/source_ledger.py` 讀寫的鍵)。裸數字不搜:公開資料裡到處都是,搜了沒有意義(決議 Q3)
LEDGER_FIELDS = ("runs_observed", "confirmed_claims", "confirmed_claim_ids", "contradicted_claims",
                 "confirmed_claims_adjustment", "manual_reliability", "manual_basis")
# 已知的私有路徑:站台必須回 404(決議 Q1)。`docs/index.html` 用來偵測「站台根目錄誤設成整個儲存庫」
PRIVATE_PROBES = ("state/source-ledger-manual.json", "state/source-ledger-auto.json", "state/source-diagnostics.json",
                  "state/confirmation-diagnostics.json", "state/kev-ransom-flags.json", "confirmations/confirmed_incidents.json", "collector/pipeline.py",
                  "tests/test_pipeline.py", "tools/audit_pages.py", ".git/config", ".github/workflows/collect.yml",
                  "SPEC.md", "AGENTS.md", "docs/index.html")
IDENTIFIER_MIN_LEN = 10   # 含底線、10 字以上的名稱不會是一般英文字;目前 `collector/` 有 264 個,`docs/` 命中 0


def artifact_files(path):
    """部署 artifact(`github-pages` 的 `artifact.tar`)的一般檔案 `{相對路徑: 位元組}`。

    Pages 每次部署整站替換,所以這就是站台提供的檔案清單。符號連結、硬連結、特殊檔案、絕對路徑或跳出根目錄的路徑
    一律拋 `ValueError`(查核未完成):部署流程不會產生它們,出現就代表 artifact 不是預期的那一份。"""
    files = {}
    try:
        with tarfile.open(path) as tar:
            for member in tar:
                rel = posixpath.normpath(member.name)
                if member.name.startswith("/") or rel == ".." or rel.startswith("../"):
                    raise ValueError(f"artifact 含跳出根目錄的路徑:{member.name}")
                if member.isdir():
                    continue
                if not member.isfile():
                    raise ValueError(f"artifact 含非一般檔案:{member.name}")
                if rel in (".", "") or rel in files:
                    raise ValueError(f"artifact 含指向根目錄或重複的路徑:{member.name}")
                files[rel] = tar.extractfile(member).read()
    except tarfile.TarError as exc:
        raise ValueError(f"artifact 讀不了:{type(exc).__name__}") from None
    return dict(sorted(files.items()))


def source_identifiers(folder):
    """原始碼識別字(決議 Q4):`folder/*.py` 裡含底線、`IDENTIFIER_MIN_LEN` 字以上的函式與類別名稱(含巢狀),排序去重。
    自動收集,改名或新增函式時不必另外維護清單。"""
    names = set()
    for path in sorted(Path(folder).glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if "_" in node.name.strip("_") and len(node.name) >= IDENTIFIER_MIN_LEN:
                    names.add(node.name)
    return sorted(names)


_PAGE_REF = re.compile(rb"""(?:href|src)\s*=\s*["']([^"'#?]+)""", re.I)
_SCRIPT_REF = re.compile(rb"""["']((?:data|assets)/[\w./-]+\.(?:json|webp|png|css|js))["']""")


def crawl(served):
    """從站台內容推出該有的路徑(決議 Q1 的交叉核對):`index.html` 的 `href`/`src`、`app.js` 裡完整的資料與圖片路徑,
    以及 `data/archive/index.json` 列出的月份。外部網址、錨點與 `data:` 不算。`app.js` 動態組出的路徑推不出來,
    由 artifact 清單涵蓋。"""
    paths = set()
    for ref in _PAGE_REF.findall(served.get("index.html", b"")):
        ref = ref.decode("utf-8", errors="replace").strip()
        if ref and ":" not in ref and not ref.startswith("/"):      # 「/x」與「//x」指向站台根目錄或別的主機
            paths.add(posixpath.normpath(ref))
    paths.update(ref.decode() for ref in _SCRIPT_REF.findall(served.get("app.js", b"")))
    try:
        index = json.loads(served.get("data/archive/index.json", b"{}"))
        months = [m["month"] for m in index.get("months", []) if isinstance(m, dict) and isinstance(m.get("month"), str)]
    except (ValueError, AttributeError, TypeError):     # 讀不了或形狀不對:交給公開守門與版本比對
        months = []
    paths.update(f"data/archive/{month}.json" for month in months if re.fullmatch(r"\d{4}-\d{2}", month))
    return sorted(paths)


def probe(status_of):
    """`status_of(路徑)` 回 HTTP 狀態碼。404 通過、200 是發現;其他狀態拋 `ValueError`(查核未完成),網路錯誤照原樣拋出。"""
    problems = []
    for rel in PRIVATE_PROBES:
        status = status_of(rel)
        if status == 200:
            problems.append((rel, "私有路徑可公開取得"))
        elif status != 404:
            raise ValueError(f"私有路徑探測回 {status}:{rel}")
    return problems


def manual_bases(root):
    """來源帳的人工依據(夠長、可做子字串比對者)。來源帳缺失或損毀拋 `LedgerError`。"""
    ledger = load_ledger(root / "state/source-ledger-manual.json", root / "state/source-ledger-auto.json")
    bases = (ledger.get(key).manual_basis for key in ledger.keys())
    return [b for b in bases if len(b) >= public_gate.MIN_SECRET_LEN]


def audit(root, files, download):
    """`files` 是部署 artifact 的 `{相對路徑: 位元組}`;逐檔下載站台的同一路徑比對。回傳 `[(路徑, 發現類別)]`。"""
    if "data/latest.json" not in files:
        raise ValueError("部署 artifact 缺少 data/latest.json")
    bases = manual_bases(root)
    identifiers = [*source_identifiers(root / "collector"), *LEGACY_IDENTIFIERS]
    problems, served = [], {}
    for rel, expected in files.items():
        content = served[rel] = download(rel)
        if content != expected:
            problems.append((rel, "與部署 artifact 不符"))
        text = content.decode("utf-8", errors="replace")
        if any(name in text for name in identifiers):
            problems.append((rel, "原始碼識別字"))
        if any(field in text for field in LEDGER_FIELDS):
            problems.append((rel, "來源帳欄位名"))
        if any(basis in text for basis in bases):
            problems.append((rel, "來源帳人工依據"))
        problems.extend((rel, f.pattern) for f in scan_text(text, rel))
    problems.extend((rel, "引用的檔案不在部署 artifact") for rel in crawl(served) if rel not in files)
    problems.extend(_gate(root, served))        # 決議 Q2:守門跑在站台實際提供的內容上
    return problems


def _gate(root, served):
    """公開守門 G1～G6:把站台下載的內容寫進暫存目錄再檢查(守門只吃目錄)。路徑已由 `artifact_files` 驗過。"""
    with tempfile.TemporaryDirectory() as temp:
        tree = Path(temp)
        for rel, content in served.items():
            (tree / rel).parent.mkdir(parents=True, exist_ok=True)
            (tree / rel).write_bytes(content)
        findings = public_gate.check_public_tree(tree, [root / d for d in public_gate.PRIVATE_DIRS])
    return [(finding.path, finding.check) for finding in findings]


def marker_summary(root):
    """各類特徵字串的 `(類別, 出處, 筆數)`(決議 Q5):只列筆數,不列字串本身。"""
    confirmations = root / "confirmations/confirmed_incidents.json"
    try:
        listed = json.loads(confirmations.read_text(encoding="utf-8")).get("confirmations", [])
    except (OSError, ValueError, AttributeError):
        listed = []
    entries = len(listed) if isinstance(listed, list) else 0
    private_json = sum(1 for d in public_gate.PRIVATE_DIRS for _ in (root / d).rglob("*.json")) if root.is_dir() else 0
    return [
        ("原始碼識別字", "collector/*.py", len(source_identifiers(root / "collector"))),
        ("原始碼識別字(舊系統,SPEC §13.11)", "舊庫 collector/collect.py", len(LEGACY_IDENTIFIERS)),
        ("來源帳欄位名", "collector/source_ledger.py", len(LEDGER_FIELDS)),
        ("來源帳人工依據(8 字以上)", "state/source-ledger-manual.json", len(manual_bases(root))),
        ("確認清單(公開守門 G4)", "confirmations/confirmed_incidents.json", entries),
        ("私有目錄子物件(公開守門 G4)", "state/、confirmations/", private_json),
        ("機密樣式", "tools/secret_scan.py", len(PATTERNS)),
        ("私有路徑探測(須 404)", "站台", len(PRIVATE_PROBES)),
    ]


def _open(rel):
    return urllib.request.urlopen(SITE + quote(rel), timeout=30)


def fetch(rel):
    with _open(rel) as response:
        return response.read()


def fetch_status(rel):
    """私有路徑探測用:回 HTTP 狀態碼(404 等錯誤狀態不拋例外);網路錯誤照原樣拋出。"""
    try:
        with _open(rel) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code


def main(argv=None, root=ROOT, download=fetch, status_of=fetch_status):
    parser = argparse.ArgumentParser(description="公開站台查核(M4 第 14 張)")
    parser.add_argument("--artifact", required=True, help="部署 artifact 的 artifact.tar(gh run download <部署執行> -n github-pages)")
    args = parser.parse_args(argv)
    try:
        files = artifact_files(args.artifact)
        problems = audit(root, files, download) + probe(status_of)
        summary = marker_summary(root)
        crawled = crawl(files)
    except (OSError, ValueError, LedgerError, http.client.HTTPException, SyntaxError) as exc:
        print(f"公開面查核未完成:{exc}", file=sys.stderr)
        return 2
    for rel, content in files.items():
        print(hashlib.sha256(content).hexdigest(), rel)
    for kind, origin, count in summary:
        print("特徵", kind, origin, count)
    print(f"爬取 {len(crawled)}(都在 artifact 裡才算通過)")
    for rel, reason in problems:
        print(rel, reason, file=sys.stderr)
    print(f"檔案 {len(files)}；異常 {len(problems)}")
    return int(bool(problems))


if __name__ == "__main__":
    sys.exit(main())
