"""M4 第 14 張。從對應部署版本的 checkout 執行 python3 -B -m tools.audit_pages。"""
import hashlib
import json
import sys
import tempfile
import urllib.request
from pathlib import Path
from urllib.error import URLError
from urllib.parse import quote

from collector import public_gate
from publisher.tree import hash_tree
from tools.secret_scan import PATTERNS

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://chinchiang.github.io/DailySOCVitamin-next/"
SOURCE_MARKERS = ("classify_priority", "def judge_priority(", "def priority_facts(")


def audit(root, download):
    docs = root / "docs"
    expected = hash_tree(docs)
    if "data/latest.json" not in expected:
        raise ValueError("部署版本缺少 data/latest.json")
    ledger = json.loads((root / "state/source-ledger-manual.json").read_bytes())
    bases = [row["manual_basis"].strip() for row in ledger["sources"].values()
             if isinstance(row.get("manual_basis"), str) and row["manual_basis"].strip()]
    problems = []
    with tempfile.TemporaryDirectory() as folder:
        tree = Path(folder)
        for rel, digest in expected.items():
            if len(digest) != 64:
                raise ValueError("部署樹含特殊檔案")
            content = download(rel)
            dest = tree / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
            if hashlib.sha256(content).hexdigest() != digest:
                problems.append((rel, "部署版本雜湊不符"))
            text = content.decode("utf-8", errors="replace")
            if any(marker in text for marker in SOURCE_MARKERS):
                problems.append((rel, "原始碼識別字"))
            if any(basis in text for basis in bases):
                problems.append((rel, "來源帳人工依據"))
            for label, pattern in PATTERNS:
                if pattern.search(text):
                    problems.append((rel, label))
        findings = public_gate.check_public_tree(tree, [root / d for d in public_gate.PRIVATE_DIRS])
        problems.extend((finding.path, finding.check) for finding in findings)
    return expected, problems


def fetch(rel):
    with urllib.request.urlopen(SITE + quote(rel), timeout=30) as response:
        return response.read()


def main():
    try:
        expected, problems = audit(ROOT, fetch)
    except (OSError, URLError, ValueError) as exc:
        print(f"公開面查核未完成：{exc}", file=sys.stderr)
        return 2
    for rel, digest in expected.items():
        print(digest, rel)
    for rel, reason in problems:
        print(rel, reason, file=sys.stderr)
    print(f"檔案 {len(expected)}；異常 {len(problems)}")
    return int(bool(problems))


if __name__ == "__main__":
    sys.exit(main())
