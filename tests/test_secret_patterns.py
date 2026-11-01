"""機密樣式掃描器的測試(決議:自己寫掃描測試;SPEC §10.2、INV-47)。

測試用的「假金鑰」一律在執行期用字串串接組出來:原始碼裡不得出現任何連續的金鑰樣式,
否則掃描器會掃到自己的測試檔(也會讓真正的掃描失去意義)。

四件事:
  1. 目前的儲存庫是乾淨的(這是 CI 真正把關的那一項);
  2. 每個樣式都有「應命中」與「近似但不該命中」的案例(新增樣式就必須補案例);
  3. 回報不得洩漏機密值;
  4. 整合:在暫時的 git 儲存庫裡,已追蹤與未追蹤的檔案都掃得到,被忽略的不掃。
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import secret_scan  # noqa: E402

# 樣式名稱 → 應命中的假金鑰(執行期組出,原始碼中不連續)
POSITIVE = {
    "github-token": "gh" + "p_" + "a" * 36,
    "github-fine-grained-pat": "github" + "_pat_" + "A" * 22 + "_" + "B" * 30,
    "aws-access-key-id": "AK" + "IA" + "ABCDEFGHIJKLMNOP",
    "private-key-block": "-----BEGIN " + "RSA PRIVATE KEY" + "-----",
    "healthchecks-ping-url": "https://hc-ping" + ".com/" + "1234abcd-12ab-34cd-56ef-1234567890ab",
    "slack-token": "xo" + "xb-" + "1234567890-abcdefghij",
    "google-api-key": "AI" + "za" + "A" * 35,
    "stripe-live-key": "sk_" + "live_" + "a" * 24,
    "quoted-credential-assignment": 'api_key = "' + "A" * 24 + '"',
}

# 近似但不該命中:太短、缺關鍵片段、只是在談論它們
NEGATIVE = {
    "github-token": ["gh" + "p_short", "ghp 是 GitHub 個人存取權杖的前綴", "gh" + "p_" + "a" * 35],
    "github-fine-grained-pat": ["github" + "_pat_" + "A" * 21],
    "aws-access-key-id": ["AK" + "IA" + "ABC", "AK" + "IA" + "ABCDEFGHIJKLMNO"],
    "private-key-block": ["BEGIN " + "PRIVATE KEY 標頭", "-----BEGIN " + "CERTIFICATE-----"],
    "healthchecks-ping-url": ["https://hc-ping" + ".com", "https://hc-ping" + ".com/short", "healthchecks.io"],
    "slack-token": ["xo" + "xb-short"],
    "google-api-key": ["AI" + "za" + "A" * 34],
    "stripe-live-key": ["sk_" + "test_" + "a" * 24, "sk_" + "live_" + "a" * 23],
    "quoted-credential-assignment": ['password = "changeme"', 'token = os.environ["TOKEN"]',
                                     'api_key = "' + "A" * 19 + '"'],
}


def names(findings):
    return {f.pattern for f in findings}


class RepoIsCleanTest(unittest.TestCase):
    def test_current_tree_has_no_secrets(self):
        findings = secret_scan.scan_repo(ROOT)
        self.assertEqual([], [str(f) for f in findings])


class EveryPatternHasCasesTest(unittest.TestCase):
    def test_positive_cases_cover_exactly_the_patterns(self):
        self.assertEqual({n for n, _ in secret_scan.PATTERNS}, set(POSITIVE),
                         "新增或移除樣式時,必須同步更新 POSITIVE 案例")

    def test_negative_cases_cover_exactly_the_patterns(self):
        self.assertEqual({n for n, _ in secret_scan.PATTERNS}, set(NEGATIVE),
                         "新增或移除樣式時,必須同步更新 NEGATIVE 案例")

    def test_pattern_names_are_unique(self):
        ns = [n for n, _ in secret_scan.PATTERNS]
        self.assertEqual(len(ns), len(set(ns)))


class PatternBehaviourTest(unittest.TestCase):
    def test_each_positive_sample_is_detected_by_its_own_pattern(self):
        for name, sample in POSITIVE.items():
            with self.subTest(pattern=name):
                self.assertIn(name, names(secret_scan.scan_text(f"x = {sample}\n", "t.txt")))

    def test_each_negative_sample_is_not_detected_by_its_own_pattern(self):
        for name, samples in NEGATIVE.items():
            for s in samples:
                with self.subTest(pattern=name, sample=s[:20]):
                    self.assertNotIn(name, names(secret_scan.scan_text(s + "\n", "t.txt")))

    def test_secret_in_the_middle_of_a_line_and_on_later_lines(self):
        text = "第一行沒事\n" + "前綴 " + POSITIVE["github-token"] + " 後綴\n第三行也沒事\n"
        f = secret_scan.scan_text(text, "doc.md")
        self.assertEqual([("doc.md", 2, "github-token")], [(x.path, x.line, x.pattern) for x in f])

    def test_two_secrets_on_one_line_are_both_reported(self):
        text = POSITIVE["github-token"] + " " + POSITIVE["aws-access-key-id"] + "\n"
        self.assertEqual({"github-token", "aws-access-key-id"}, names(secret_scan.scan_text(text)))


class AllowMarkerTest(unittest.TestCase):
    def test_marker_suppresses_only_its_own_line(self):
        s = POSITIVE["github-token"]
        text = f"{s}  # {secret_scan.ALLOW_MARK}\n{s}\n"
        f = secret_scan.scan_text(text, "a.txt")
        self.assertEqual([2], [x.line for x in f])


class ReportDoesNotLeakTest(unittest.TestCase):
    def test_finding_never_contains_the_full_secret(self):
        for name, sample in POSITIVE.items():
            with self.subTest(pattern=name):
                for f in secret_scan.scan_text(sample + "\n", "t.txt"):
                    text = str(f)
                    matched = secret_scan.PATTERNS[[n for n, _ in secret_scan.PATTERNS].index(f.pattern)][1] \
                        .search(sample).group(0)
                    if len(matched) > 8:
                        self.assertNotIn(matched, text)
                        self.assertNotIn(matched[4:], text)


@unittest.skipUnless(shutil.which("git"), "需要 git")
class GitIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="secret-scan-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.git("init", "-q")
        (self.tmp / ".gitignore").write_text("ignored/\n", encoding="utf-8")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.tmp), *args], check=True, capture_output=True)

    def write(self, rel, content):
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")

    def test_tracked_untracked_found_ignored_and_binary_skipped(self):
        secret = POSITIVE["github-token"]
        self.write("tracked.txt", secret + "\n")
        self.git("add", "tracked.txt")
        self.write("untracked.txt", secret + "\n")           # 尚未 add,本機提交前就要抓到
        self.write("ignored/secret.txt", secret + "\n")      # 被忽略,不會被提交,不掃
        (self.tmp / "blob.bin").write_bytes(b"\xff\xfe\x00" + secret.encode())  # 非 UTF-8,略過
        self.write("clean.txt", "沒有機密\n")
        found = sorted({f.path for f in secret_scan.scan_repo(self.tmp)})
        self.assertEqual(["tracked.txt", "untracked.txt"], found)

    def test_clean_repo_returns_no_findings(self):
        self.write("a.txt", "hello\n")
        self.assertEqual([], secret_scan.scan_repo(self.tmp))


class CliTest(unittest.TestCase):
    def run_cli(self, root: Path):
        return subprocess.run([sys.executable, str(ROOT / "tools" / "secret_scan.py"), str(root)],
                              capture_output=True, text=True)

    def test_exit_code_is_nonzero_when_secret_found_and_output_has_no_value(self):
        tmp = Path(tempfile.mkdtemp(prefix="secret-scan-cli-"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        secret = POSITIVE["github-token"]
        (tmp / "leak.txt").write_text(secret + "\n", encoding="utf-8")
        r = self.run_cli(tmp)
        self.assertEqual(1, r.returncode)
        self.assertIn("github-token", r.stderr)
        self.assertNotIn(secret, r.stderr + r.stdout)

    def test_exit_code_is_zero_on_clean_tree(self):
        tmp = Path(tempfile.mkdtemp(prefix="secret-scan-cli-"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        (tmp / "ok.txt").write_text("沒有機密\n", encoding="utf-8")
        r = self.run_cli(tmp)
        self.assertEqual(0, r.returncode)


if __name__ == "__main__":
    unittest.main()
