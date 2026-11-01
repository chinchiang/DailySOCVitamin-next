"""dependabot.yml 的內容(SPEC §10.2:Dependabot 只管 Actions 版本)。

本專案零 pip / npm 相依(INV-70),供應鏈攻擊面只剩 GitHub Actions,所以只更新 github-actions。
不自訂 labels:自訂標籤必須事先存在於儲存庫,否則每次開 PR 都報錯(原庫踩過)。
只用標準函式庫:以文字比對檢查,不解析 YAML。每項檢查都有「應通過」與「應失敗」的案例。
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ".github" / "dependabot.yml"


def strip_comments(text: str) -> str:
    return "\n".join(re.sub(r"(^|\s)#.*$", r"\1", line) for line in text.splitlines())


def problems(text: str) -> list:
    body = strip_comments(text)
    p = []
    if not re.search(r"^version:\s*2\s*$", body, re.M):
        p.append("version 必須是 2")
    ecos = re.findall(r"^\s*-\s*package-ecosystem:\s*[\"']?([\w-]+)[\"']?\s*$", body, re.M)
    if ecos != ["github-actions"]:
        p.append(f"只能更新 github-actions,實際 {ecos}")
    if not re.search(r"^    directory:\s*[\"']/[\"']\s*$", body, re.M):
        p.append('directory 必須是 "/"')
    if not re.search(r"^      interval:\s*[\"']weekly[\"']\s*$", body, re.M):
        p.append("更新頻率必須是 weekly")
    if re.search(r"^\s*labels\s*:", body, re.M):
        p.append("不得自訂 labels(標籤不存在時每次開 PR 都報錯)")
    if re.search(r"^\s*(?:target-branch|ignore|allow)\s*:", body, re.M):
        p.append("不得設定 target-branch / ignore / allow(會悄悄略過更新)")
    return p


class RealConfigTest(unittest.TestCase):
    def setUp(self):
        self.text = CONFIG.read_text(encoding="utf-8")

    def test_real_config_has_no_problems(self):
        self.assertEqual([], problems(self.text))

    def test_commit_message_prefix_matches_repository_convention(self):
        self.assertIn('prefix: "chore(deps)"', self.text)


class CheckerCatchesProblemsTest(unittest.TestCase):
    def setUp(self):
        self.good = CONFIG.read_text(encoding="utf-8")

    def mutate(self, old, new):
        self.assertIn(old, self.good, f"測試前提不成立:找不到 {old!r}")
        return self.good.replace(old, new, 1)

    def assertCaught(self, text, keyword):
        found = problems(text)
        self.assertTrue(any(keyword in x for x in found), f"應偵測到「{keyword}」,實際 {found}")

    def test_extra_ecosystem(self):
        extra = '  - package-ecosystem: "pip"\n    directory: "/"\n    schedule:\n      interval: "weekly"\n'
        self.assertCaught(self.good.rstrip("\n") + "\n" + extra, "只能更新 github-actions")

    def test_actions_ecosystem_missing(self):
        self.assertCaught(self.mutate('package-ecosystem: "github-actions"', 'package-ecosystem: "npm"'),
                          "只能更新 github-actions")

    def test_wrong_directory(self):
        self.assertCaught(self.mutate('directory: "/"', 'directory: "/docs"'), "directory")

    def test_interval_not_weekly(self):
        self.assertCaught(self.mutate('interval: "weekly"', 'interval: "monthly"'), "weekly")

    def test_custom_labels(self):
        self.assertCaught(self.mutate("    open-pull-requests-limit: 5\n",
                                      "    open-pull-requests-limit: 5\n    labels:\n      - security\n"), "labels")

    def test_ignore_rule(self):
        self.assertCaught(self.mutate("    open-pull-requests-limit: 5\n",
                                      "    open-pull-requests-limit: 5\n    ignore:\n      - dependency-name: \"*\"\n"),
                          "ignore")

    def test_version_wrong(self):
        self.assertCaught(self.mutate("version: 2", "version: 1"), "version")

    def test_labels_word_in_comment_is_not_a_violation(self):
        self.assertEqual([], problems(self.mutate("    open-pull-requests-limit: 5\n",
                                                  "    open-pull-requests-limit: 5\n    # labels: 不自訂\n")))


if __name__ == "__main__":
    unittest.main()
