"""公開站台查核(M4 第 14 張):把站台上的檔案逐一抓下,確認與本機部署樹位元組相同、且沒有私有特徵。

用法:在**對應部署版本**的 checkout 根目錄執行(本機樹不是部署那一版,每個檔案都會回報雜湊不符)
    python3 -B -m tools.audit_pages

結束碼:
    0  每個檔案都與本機相同,而且沒有任何發現
    1  有發現:雜湊不符、原始碼識別字、來源帳人工依據、機密樣式,或本機公開守門(G1～G6)的發現
    2  查核未完成:下載失敗(含任一檔案 404)、本機樹缺 `data/latest.json` 或含符號連結等特殊檔案、來源帳缺失或損毀

輸出只有路徑、雜湊與發現類別,不印命中的內容。

限制(必須知道):
  - 檔案清單取自本機 `docs/`。站台上有、本機樹沒有的檔案(例如沒清掉的舊封存月)查不到。
  - 公開守門(確認清單私有欄位、`state/` 子物件比對)只對本機樹跑,不對下載內容跑。
    下載內容與本機位元組相同時,守門結果也適用於下載檔;不同時一律回報雜湊不符(結束碼 1)。
  - 來源帳人工依據短於 `public_gate.MIN_SECRET_LEN` 的不做子字串比對(誤報太多;本機守門另以「整個相等」比對短字串)。
  - 原始碼識別字寫死在 `SOURCE_MARKERS`:`classify_priority` 是 SPEC §13.11 第 5 點舉的例子(`collector/collect.py`),
    另兩個是 `collector/priority.py` 的函式定義。改名時要一起更新。
"""
import hashlib
import sys
import urllib.request
from pathlib import Path
from urllib.parse import quote

from collector import public_gate
from collector.source_ledger import LedgerError, load_ledger
from publisher.tree import hash_tree
from tools.secret_scan import scan_text

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://chinchiang.github.io/DailySOCVitamin-next/"
SOURCE_MARKERS = ("classify_priority", "def judge_priority(", "def priority_facts(")


def manual_bases(root):
    """來源帳的人工依據(夠長、可做子字串比對者)。來源帳缺失或損毀拋 `LedgerError`。"""
    ledger = load_ledger(root / "state/source-ledger-manual.json", root / "state/source-ledger-auto.json")
    bases = (ledger.get(key).manual_basis for key in ledger.keys())
    return [b for b in bases if len(b) >= public_gate.MIN_SECRET_LEN]


def audit(root, download):
    """回傳 (本機部署樹 {路徑: 雜湊}, [(路徑, 發現類別)])。"""
    docs = root / "docs"
    expected = hash_tree(docs)
    if "data/latest.json" not in expected:
        raise ValueError("部署版本缺少 data/latest.json")
    bases = manual_bases(root)
    problems = []
    for rel, digest in expected.items():
        if len(digest) != 64:
            raise ValueError("部署樹含特殊檔案")
        content = download(rel)
        if hashlib.sha256(content).hexdigest() != digest:
            problems.append((rel, "部署版本雜湊不符"))
        text = content.decode("utf-8", errors="replace")
        if any(marker in text for marker in SOURCE_MARKERS):
            problems.append((rel, "原始碼識別字"))
        if any(basis in text for basis in bases):
            problems.append((rel, "來源帳人工依據"))
        problems.extend((rel, f.pattern) for f in scan_text(text, rel))
    # 部署檔與本機位元組相同時,本機公開守門的結果也適用於下載檔。任何雜湊差異都會使驗收失敗。
    findings = public_gate.check_public_tree(docs, [root / d for d in public_gate.PRIVATE_DIRS])
    problems.extend((finding.path, finding.check) for finding in findings)
    return expected, problems


def fetch(rel):
    with urllib.request.urlopen(SITE + quote(rel), timeout=30) as response:
        return response.read()


def main(root=ROOT, download=fetch):
    try:
        expected, problems = audit(root, download)
    except (OSError, ValueError, LedgerError) as exc:
        print(f"公開面查核未完成:{exc}", file=sys.stderr)
        return 2
    for rel, digest in expected.items():
        print(digest, rel)
    for rel, reason in problems:
        print(rel, reason, file=sys.stderr)
    print(f"檔案 {len(expected)}；異常 {len(problems)}")
    return int(bool(problems))


if __name__ == "__main__":
    sys.exit(main())
