"""外部存活回報的行為測試(SPEC §4.3、§11、決議 D-5;AC-O10、INV-47)。

把 deploy-pages.yml 的 heartbeat job 裡的 `run:` 腳本原樣取出,用 bash 以 GitHub 預設的旗標
(`bash --noprofile --norc -eo pipefail`)真的執行,以假的 `curl` 攔截,驗證:
  - 回報網址只經標準輸入交給 curl,不在命令列、不在任何輸出;
  - 未設定時不呼叫 curl,並明確寫出「略過外部存活回報」(警示與步驟摘要);
  - 回報失敗時腳本以非零結束(由 continue-on-error 轉成警示,不使部署失敗),輸出同樣不含網址。
步驟是否執行,取自工作流程裡的 `if:` 條件,所以條件被改壞時這裡也會失敗。
"""
import os
import re
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "deploy-pages.yml"
SECRET = "https://hc-ping.example.invalid/" + "0123abcd-ef01-2345-6789-abcdef012345"
FAKE_CURL = """#!/bin/sh
# 假 curl:記錄命令列與標準輸入,結束碼由 FAKE_CURL_RC 決定
printf '%s\\n' "$@" > "$FAKE_DIR/curl.args"
cat > "$FAKE_DIR/curl.stdin"
touch "$FAKE_DIR/curl.called"
exit "${FAKE_CURL_RC:-0}"
"""


def heartbeat_steps():
    """回傳 {步驟名稱: {"if": 條件或 None, "run": 腳本, "coe": continue-on-error}}。"""
    text = WORKFLOW.read_text(encoding="utf-8")
    block = text[text.index("\n  heartbeat:"):]
    steps = {}
    for chunk in re.split(r"\n      - ", block)[1:]:
        name = re.match(r"name: (.+)", chunk).group(1).strip()
        cond = re.search(r"^        if: (.+)$", chunk, re.M)
        m = re.search(r"^        run: (\|\n)?(.*?)(?=\Z)", chunk, re.M | re.S)
        raw = m.group(2) if m else ""
        lines = raw.splitlines()
        script = "\n".join(ln[10:] if ln.startswith(" " * 10) else ln.strip() for ln in lines) if m and m.group(1) \
            else raw.strip()
        steps[name] = {"if": cond.group(1).strip() if cond else None, "run": script,
                       "coe": "continue-on-error: true" in chunk}
    return steps


class HeartbeatRunner(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        (self.dir / "bin").mkdir()
        curl = self.dir / "bin" / "curl"
        curl.write_text(FAKE_CURL)
        curl.chmod(curl.stat().st_mode | stat.S_IXUSR)
        self.steps = heartbeat_steps()

    def step(self, keyword):
        found = [k for k in self.steps if keyword in k]
        self.assertEqual(len(found), 1, f"找不到唯一的步驟 {keyword!r}:{list(self.steps)}")
        return self.steps[found[0]]

    def sh(self, script, secret=None, curl_rc=0, outputs=None):
        env = {"PATH": f"{self.dir / 'bin'}:/usr/bin:/bin", "FAKE_DIR": str(self.dir), "FAKE_CURL_RC": str(curl_rc),
               "GITHUB_OUTPUT": str(self.dir / "gh_output"), "GITHUB_STEP_SUMMARY": str(self.dir / "summary")}
        if secret is not None:
            env["HEALTHCHECK_PING_URL"] = secret
        proc = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script],
                              env=env, capture_output=True, text=True, cwd=self.dir,
                              stdin=subprocess.DEVNULL, timeout=20)
        return proc

    def read(self, name):
        p = self.dir / name
        return p.read_text() if p.exists() else ""

    def condition_holds(self, cond, configured, ping_failed=False):
        """只支援工作流程目前用到的三種條件;出現別的寫法就失敗,逼人更新這個測試。"""
        if cond is None:
            return True
        if cond == "steps.hc.outputs.configured == 'true'":
            return configured
        if cond == "steps.hc.outputs.configured != 'true'":
            return not configured
        if cond == "steps.ping.outcome == 'failure'":
            return ping_failed
        self.fail(f"測試不認得的條件:{cond}")

    def run_job(self, secret, curl_rc=0):
        """依工作流程的順序與 if 條件,實際執行 heartbeat job 的各步驟。"""
        ran, results = [], {}
        hc = self.step("Check whether")
        results["hc"] = self.sh(hc["run"], secret)
        configured = "configured=true" in self.read("gh_output")
        ping_failed = False
        for name, st in self.steps.items():
            if name == next(k for k in self.steps if "Check whether" in k):
                continue
            if not self.condition_holds(st["if"], configured, ping_failed):
                continue
            proc = self.sh(st["run"], secret, curl_rc)
            ran.append(name)
            results[name] = proc
            if "Send external heartbeat" in name and proc.returncode != 0:
                self.assertTrue(st["coe"], "回報步驟失敗時必須是 continue-on-error")
                ping_failed = True
        return ran, results, configured


class WhenConfiguredTest(HeartbeatRunner):
    def test_ping_is_sent_via_stdin_only_and_url_never_printed(self):
        ran, results, configured = self.run_job(SECRET)
        self.assertTrue(configured)
        self.assertEqual([n for n in ran if "Send external heartbeat" in n], ["Send external heartbeat"])
        self.assertFalse(any("Note skipped" in n for n in ran), "已設定時不得出現略過說明")
        self.assertTrue((self.dir / "curl.called").exists())
        self.assertEqual(self.read("curl.stdin").strip(), f'url = "{SECRET}"')
        self.assertNotIn(SECRET, self.read("curl.args"), "網址不得出現在命令列")
        self.assertIn("-K\n-", self.read("curl.args"), "必須用 -K - 從標準輸入讀設定")
        for name, proc in results.items():
            self.assertNotIn(SECRET, proc.stdout + proc.stderr, f"{name} 的輸出洩漏了網址")
        self.assertNotIn(SECRET, self.read("summary") + self.read("gh_output"))
        self.assertIn("外部存活回報已送出", results["Send external heartbeat"].stdout)

    def test_ping_failure_exits_nonzero_warns_and_leaks_nothing(self):
        ran, results, _ = self.run_job(SECRET, curl_rc=22)
        self.assertNotEqual(results["Send external heartbeat"].returncode, 0)
        self.assertNotIn("外部存活回報已送出", results["Send external heartbeat"].stdout, "失敗時不得宣稱已送出")
        warn = [n for n in ran if "Warn that" in n]
        self.assertEqual(len(warn), 1)
        self.assertIn("::warning", results[warn[0]].stdout)
        for proc in results.values():
            self.assertNotIn(SECRET, proc.stdout + proc.stderr)

    def test_no_step_prints_url_even_with_special_characters(self):
        weird = "https://hc-ping.example.invalid/a%b$c`d\\e"
        ran, results, _ = self.run_job(weird)
        self.assertEqual(self.read("curl.stdin").strip(), f'url = "{weird}"')
        for proc in results.values():
            self.assertNotIn("a%b", proc.stdout + proc.stderr)


class WhenNotConfiguredTest(HeartbeatRunner):
    def assertSkippedLoudly(self, secret):
        ran, results, configured = self.run_job(secret)
        self.assertFalse(configured)
        self.assertFalse((self.dir / "curl.called").exists(), "未設定時不得呼叫 curl")
        self.assertFalse(any("Send external heartbeat" in n for n in ran), "回報步驟必須被跳過,而不是『成功』")
        note = [n for n in ran if "Note skipped" in n]
        self.assertEqual(len(note), 1)
        out = results[note[0]].stdout
        self.assertIn("::warning", out)
        self.assertIn("略過外部存活回報", out)
        self.assertIn("略過外部存活回報", self.read("summary"))
        self.assertIn("HEALTHCHECK_PING_URL", self.read("summary"))
        self.assertEqual(results[note[0]].returncode, 0)

    def test_unset_variable(self):
        self.assertSkippedLoudly(None)

    def test_empty_secret(self):
        """Actions 對不存在的機密會展開成空字串。"""
        self.assertSkippedLoudly("")


class StructureTest(HeartbeatRunner):
    def test_expected_steps_exist_in_order(self):
        names = list(self.steps)
        self.assertEqual(len(names), 4, names)
        self.assertIn("Check whether", names[0])
        self.assertIn("Send external heartbeat", names[1])
        self.assertIn("Warn that", names[2])
        self.assertIn("Note skipped", names[3])

    def test_ping_step_is_conditional_and_tolerant(self):
        st = self.step("Send external heartbeat")
        self.assertEqual(st["if"], "steps.hc.outputs.configured == 'true'")
        self.assertTrue(st["coe"])

    def test_the_decision_step_never_calls_curl(self):
        self.assertNotIn("curl", self.step("Check whether")["run"])


if __name__ == "__main__":
    unittest.main()
