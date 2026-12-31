#!/usr/bin/env python3
"""機密樣式掃描(SPEC §10.2、INV-47;決議:自己寫掃描測試,不依賴平台的機密掃描)。

為什麼自己寫:寫這支工具時本庫是私有庫,平台機密掃描與推送保護需要付費授權(兩個私有庫的 API 回應都沒有
security_and_analysis 欄位)。儲存庫自 2026-12 起公開(SPEC §3.5、§10.2;M4 第 39 張),平台的 secret scanning 與
push protection 免費且必須開啟;這支工具留作第二道(樣式含平台不認得的 healthchecks 回報網址)。
只用標準函式庫(INV-70),由 `tests/test_secret_patterns.py` 在每次 PR 驗證時執行。

限制(必須知道):
  - 這是「合併前」的把關,不是「推送前」的把關:含機密的提交仍會先出現在遠端的 PR 分支上。
    若機密真的被推上去,必須視為已外洩並立即作廢重發,不能只靠刪提交。
  - 只掃目前檔案樹(已追蹤 + 未追蹤但未被忽略);不掃歷史提交。
  - 樣式是已知格式的啟發式,抓不到自訂格式或低熵密碼。

輸出紀律:發現的機密值絕不完整印出,只印路徑、行號、樣式名稱與前 4 個字元(INV-47)。
誤報可在該行加上註記 `secret-scan: allow`。

用法: python tools/secret_scan.py [根目錄]    # 有發現時結束碼為 1
"""
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ALLOW_MARK = "secret-scan: allow"
MAX_BYTES = 2 * 1024 * 1024

# (名稱, 樣式)。新增樣式時 tests/test_secret_patterns.py 會強制要求補上正反案例。
PATTERNS = (
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("github-fine-grained-pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{22,}\b")),
    ("aws-access-key-id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("private-key-block",
     re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY(?: BLOCK)?-----")),
    ("healthchecks-ping-url", re.compile(r"hc-ping\.com/[0-9A-Za-z_-]{8,}")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("stripe-live-key", re.compile(r"\b[sr]k_live_[0-9a-zA-Z]{24,}\b")),
    ("quoted-credential-assignment",
     re.compile(r"""(?i)\b(?:api[_-]?key|secret|token|passwd|password)\b\s*[:=]\s*['"][A-Za-z0-9/+_=-]{20,}['"]""")),
)


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    pattern: str
    preview: str  # 只含前 4 個字元與長度,不含完整機密

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.pattern} ({self.preview})"


def _preview(value: str) -> str:
    return f"{value[:4]}…共 {len(value)} 字元"


def scan_text(text: str, path: str = "<text>") -> list:
    findings = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if ALLOW_MARK in line:
            continue
        for name, rx in PATTERNS:
            for m in rx.finditer(line):
                findings.append(Finding(path, lineno, name, _preview(m.group(0))))
    return findings


def list_files(root: Path) -> list:
    """已追蹤與未追蹤但未被忽略的檔案(本機尚未 add 的新檔也要掃)。"""
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            capture_output=True, check=True,
        ).stdout.decode("utf-8", "surrogateescape")
        return sorted({root / p for p in out.split("\0") if p})
    except (OSError, subprocess.CalledProcessError):
        return sorted(p for p in root.rglob("*") if p.is_file() and ".git" not in p.relative_to(root).parts)


def scan_repo(root: Path) -> list:
    findings = []
    for p in list_files(root):
        try:
            if not p.is_file() or p.stat().st_size > MAX_BYTES:
                continue
            text = p.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue  # 二進位或無法讀取的檔案略過
        findings.extend(scan_text(text, str(p.relative_to(root))))
    return findings


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    root = Path(argv[0]).resolve() if argv else Path(__file__).resolve().parents[1]
    findings = scan_repo(root)
    for f in findings:
        print(f, file=sys.stderr)
    if findings:
        print(f"發現 {len(findings)} 處疑似機密。若為誤報,在該行加上註記 `{ALLOW_MARK}`;"
              "若為真機密,請視為已外洩並立即作廢重發。", file=sys.stderr)
        return 1
    print("機密樣式掃描: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
