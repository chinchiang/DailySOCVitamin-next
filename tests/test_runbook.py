"""緊急作業手冊(reports/emergency-runbook.md)的檢查。

手冊裡有一支「暫時停用規則集」的腳本。它一旦寫錯,後果是 main 的保護停在關閉狀態而沒人發現,
所以這裡把腳本從手冊原樣取出,用假的 `gh` 實際執行,驗證手冊承諾的每一個行為。
這些測試不碰 GitHub:假的 `gh` 只讀固定資料、把收到的請求寫進記錄檔(INV-53:測試只用固定資料)。
"""
import json
import os
import re
import signal
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNBOOK = ROOT / "reports" / "emergency-runbook.md"
RULESET_ID = "26299446"
WRITABLE = {"name", "target", "conditions", "rules", "bypass_actors", "enforcement"}

FAKE_GH = """#!/bin/sh
# 假的 gh:GET 回傳固定資料;PUT 把請求本體記下來。可用環境變數注入失敗。
echo "gh $*" >> "$LOG"
case "$*" in
  *"-X PUT"*)
    n=$(cat "$COUNT" 2>/dev/null || echo 0); n=$((n+1)); echo "$n" > "$COUNT"
    body=$(cat); printf 'BODY %s\\n' "$body" >> "$LOG"
    [ "$GH_FAIL_PUT_ALL" = "1" ] && exit 1
    [ "$GH_FAIL_PUT_NUM" = "$n" ] && exit 1
    exit 0 ;;
  *)
    [ "$GH_FAIL_GET" = "1" ] && exit 1
    cat "$FIXTURE"; exit 0 ;;
esac
"""


def fixture(enforcement="active"):
    return {"id": int(RULESET_ID), "name": "main-require-pr-and-ci", "target": "branch",
            "enforcement": enforcement,
            "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
            "rules": [{"type": "deletion"}, {"type": "non_fast_forward"},
                      {"type": "required_status_checks", "parameters": {"required_status_checks": [
                          {"context": "test", "integration_id": 15368}]}}],
            "bypass_actors": [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "pull_request"}],
            "current_user_can_bypass": "pull_requests_only", "node_id": "RRS_x", "source": "o/r",
            "source_type": "Repository", "created_at": "t", "updated_at": "t", "_links": {}}


def window_script() -> str:
    m = re.search(r"<!-- window-script:start -->\s*```bash\n(.*?)```\s*<!-- window-script:end -->",
                  RUNBOOK.read_text(encoding="utf-8"), re.S)
    assert m, "手冊裡找不到停用視窗腳本的標記"
    return m.group(1)


class WindowScriptTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.d = Path(self._tmp.name)
        (self.d / "bin").mkdir()
        gh = self.d / "bin" / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(gh.stat().st_mode | stat.S_IXUSR)
        (self.d / "window.sh").write_text(window_script())
        self.log, self.count = self.d / "log", self.d / "count"
        self.write_fixture()

    def write_fixture(self, enforcement="active"):
        (self.d / "fixture.json").write_text(json.dumps(fixture(enforcement)))

    def env(self, **extra):
        e = {"PATH": f"{self.d / 'bin'}:{os.environ['PATH']}", "TMPDIR": str(self.d), "LOG": str(self.log),
             "COUNT": str(self.count), "FIXTURE": str(self.d / "fixture.json"), "HOME": str(self.d)}
        e.update(extra)
        return e

    def run_window(self, *cmd, **extra_env):
        return subprocess.run(["bash", str(self.d / "window.sh"), *cmd], env=self.env(**extra_env),
                              capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)

    def events(self):
        """依序回傳記錄:('PUT', 本體) 或 ('MID',)。"""
        out = []
        if not self.log.exists():
            return out
        for ln in self.log.read_text(encoding="utf-8").splitlines():
            if ln.startswith("BODY "):
                out.append(("PUT", json.loads(ln[5:])))
            elif ln == "MID":
                out.append(("MID",))
        return out

    def mid(self, rc=0):
        return ["sh", "-c", f'echo MID >> "$LOG"; exit {rc}']

    # ── 正常路徑 ─────────────────────────────────────────────
    def test_disable_then_command_then_restore(self):
        p = self.run_window(*self.mid())
        self.assertEqual(p.returncode, 0, p.stderr)
        ev = self.events()
        self.assertEqual([e[0] for e in ev], ["PUT", "MID", "PUT"], "順序必須是 停用 → 命令 → 恢復")
        self.assertEqual(ev[0][1]["enforcement"], "disabled")
        self.assertEqual(ev[2][1]["enforcement"], "active")
        self.assertIn("規則集已恢復為 active", p.stdout)

    def test_request_body_has_only_writable_fields_and_changes_only_enforcement(self):
        self.run_window(*self.mid())
        fx = fixture()
        for kind, body in (e for e in self.events() if e[0] == "PUT"):
            self.assertEqual(set(body), WRITABLE, "請求本體只能含可寫欄位")
            for k in ("name", "target", "conditions", "rules", "bypass_actors"):
                self.assertEqual(body[k], fx[k], f"{k} 不得被改動")

    def test_restore_uses_the_original_enforcement_value(self):
        self.run_window(*self.mid())
        self.assertEqual(self.events()[-1][1]["enforcement"], fixture()["enforcement"])

    def test_backup_file_holds_the_original_ruleset(self):
        p = self.run_window(*self.mid())
        path = re.search(r"備份 (\S+?)\);", p.stdout).group(1)
        self.assertEqual(json.loads(Path(path).read_text(encoding="utf-8"))["id"], int(RULESET_ID))

    # ── 失敗路徑 ─────────────────────────────────────────────
    def test_command_failure_still_restores_and_propagates_exit_code(self):
        p = self.run_window(*self.mid(rc=3))
        self.assertEqual(p.returncode, 3)
        self.assertEqual([e[0] for e in self.events()], ["PUT", "MID", "PUT"])
        self.assertEqual(self.events()[-1][1]["enforcement"], "active")

    def test_backup_failure_never_disables(self):
        p = self.run_window(*self.mid(), GH_FAIL_GET="1")
        self.assertEqual(p.returncode, 1)
        self.assertEqual(self.events(), [], "備份失敗時不得停用,也不得執行命令")
        self.assertIn("備份失敗", p.stderr)

    def test_refuses_when_ruleset_is_not_active(self):
        self.write_fixture("disabled")
        p = self.run_window(*self.mid())
        self.assertEqual(p.returncode, 1)
        self.assertEqual(self.events(), [], "規則集本來就不是 active 時,不得停用、不得『恢復』、不得執行命令")
        self.assertIn("不是 active", p.stderr)

    def test_no_command_is_a_usage_error_without_touching_github(self):
        p = self.run_window()
        self.assertEqual(p.returncode, 2)
        self.assertFalse(self.log.exists(), "沒給命令時不得呼叫 gh")

    def test_failed_disable_does_not_run_the_command_and_attempts_restore(self):
        p = self.run_window(*self.mid(), GH_FAIL_PUT_NUM="1")
        self.assertEqual(p.returncode, 1)
        ev = self.events()
        self.assertNotIn("MID", [e[0] for e in ev])
        self.assertEqual([e[1]["enforcement"] for e in ev if e[0] == "PUT"], ["disabled", "active"])

    def test_failed_restore_is_loud_and_names_the_backup(self):
        p = self.run_window(*self.mid(), GH_FAIL_PUT_NUM="2")
        self.assertEqual(p.returncode, 0, "命令本身成功,結束碼仍反映命令")
        self.assertIn("恢復失敗", p.stderr)
        self.assertIn("手冊 §5", p.stderr)
        self.assertRegex(p.stderr, r"備份在 \S+ruleset-26299446\.\S+\.json")

    def test_sigterm_during_the_command_still_restores(self):
        proc = subprocess.Popen(["bash", str(self.d / "window.sh"), "sleep", "2"], env=self.env(),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                stdin=subprocess.DEVNULL)
        for _ in range(50):                      # 等到已經停用
            if any(e[0] == "PUT" for e in self.events()):
                break
            time.sleep(0.1)
        proc.send_signal(signal.SIGTERM)
        proc.communicate(timeout=20)
        puts = [e[1]["enforcement"] for e in self.events() if e[0] == "PUT"]
        self.assertEqual(puts, ["disabled", "active"], "收到 SIGTERM 時也必須恢復")


class RunbookContentTest(unittest.TestCase):
    def setUp(self):
        self.text = RUNBOOK.read_text(encoding="utf-8")

    def test_not_in_the_published_tree(self):
        self.assertTrue(str(RUNBOOK).startswith(str(ROOT / "reports")))
        self.assertFalse(list((ROOT / "docs").rglob("emergency-runbook*")))

    def test_all_five_scenarios_have_a_section(self):
        for s in ("S1", "S2", "S3", "S4", "S5"):
            self.assertRegex(self.text, rf"(?m)^### {s}:", f"缺少情境 {s}")
        for needle in ("帳務封鎖", "假紅燈", "改寫 `main` 歷史"):
            self.assertIn(needle, self.text)

    def test_required_commands_are_present(self):
        for needle in ("-X PUT repos/$R/pulls/$N/merge -f merge_method=squash", '-f sha="$SHA"',
                       "rulesets/rule-suites",                                   # 旁路合併與稽核
                       '"enforcement"', "disabled",                              # 暫時停用
                       "-X PUT repos/$R/rulesets/$RID --input .github/rulesets/main-require-pr-and-ci.json",  # 還原
                       "-X POST repos/$R/rulesets",                              # 重建
                       "git push --force-with-lease origin main"):               # 改寫歷史
            self.assertIn(needle, self.text, f"缺少指令:{needle}")

    def test_ruleset_id_matches_the_rest_of_the_repo(self):
        self.assertIn(RULESET_ID, self.text)
        self.assertIn(RULESET_ID, (ROOT / "reports" / "m0-acceptance.md").read_text(encoding="utf-8"))

    def test_bypass_merge_command_matches_the_one_that_was_tested(self):
        """手冊用的合併呼叫,必須是探針實測過的那一種(squash + 綁定頭提交,無額外參數)。"""
        ev = (ROOT / "reports" / "evidence" / "l02-pull-request-bypass-probe.md").read_text(encoding="utf-8")
        self.assertIn("merge_method=squash", ev)
        self.assertIn("-f sha=", ev)
        self.assertIn("HTTP/2.0 200 OK", ev)

    def test_unverified_items_are_not_hidden(self):
        """手冊必須誠實標示『未實測』。對正式規則集:整份取代已實測;停用與恢復仍未實測,不得被混為一談。"""
        table = self.text.split("## 2. 指令的驗證狀態")[1].split("## 3.")[0]
        self.assertIn("未實測", table)
        put_row = next(ln for ln in table.splitlines() if "對正式規則集送出" in ln)
        self.assertIn("已實測", put_row)
        self.assertNotIn("未實測", put_row)
        self.assertIn("整份取代", put_row)
        self.assertIn("reports/evidence/l02-main-ruleset-put.md", put_row)
        window_row = next(ln for ln in table.splitlines() if "對正式規則集做停用與恢復" in ln)
        self.assertIn("未實測", window_row, "停用視窗對 26299446 本身沒做過,不得標成已實測")
        self.assertIn("臨時規則集", window_row)
        self.assertIn("已用**假的 `gh`** 實測", table)

    def test_runbook_no_longer_describes_the_live_ruleset_as_always(self):
        """旁路已於 2026-11-01 套用 pull_request;手冊不得再把線上說成 always 或『尚未套用』。"""
        for stale in ("`PUT` 尚未套用", "線上仍是 `always`", "目前線上旁路仍是", "請自律", "存在中的漂移"):
            self.assertNotIn(stale, self.text, f"過時說法仍在:{stale}")
        self.assertIn("已於 2026-11-01 套用", self.text)
        self.assertIn("reports/evidence/l02-main-ruleset-put.md", self.text)
        self.assertTrue((ROOT / "reports" / "evidence" / "l02-main-ruleset-before.json").exists())
        self.assertTrue((ROOT / "reports" / "evidence" / "l02-main-ruleset-after.json").exists())

    def test_never_bypass_list_covers_secret_scan_and_public_gate(self):
        sec = self.text.split("絕對不要旁路的紅燈")[1].split("## 1.")[0]
        self.assertIn("機密掃描", sec)
        self.assertIn("公開守門", sec)

    def test_no_secret_like_text(self):
        self.assertNotRegex(self.text, r"(?i)ghp_|github_pat_|hc-ping\.")

    def test_drill_findings_are_written_back_into_the_runbook(self):
        """2026-11-01 演練的發現必須留在手冊裡,而且不能寫錯名稱。"""
        self.assertIn("reports/evidence/runbook-window-drill.md", self.text)
        self.assertNotIn("rules-suites", self.text, "端點名稱是 rule-suites")
        # 發現 1:停用視窗內的操作不會出現在 rule-suites
        self.assertRegex(self.text, r"停用視窗內的操作不會出現在 `rule-suites`")
        self.assertIn("事故紀錄", self.text.split("## 7. 事後")[1])
        # 發現 3:定義檔的範圍是預設分支,不可 PUT 到別的 id
        self.assertIn("RID` 只能是 `26299446`", self.text)
        self.assertIn("~DEFAULT_BRANCH", self.text)
        # 發現 2:靜音
        self.assertIn("--input .github/rulesets/main-require-pr-and-ci.json >/dev/null", self.text)
        # 已被實測取代的推論,不得再標成未實測
        table = self.text.split("## 2. 指令的驗證狀態")[1].split("## 3.")[0]
        row = next(ln for ln in table.splitlines() if "規則集停用後,強制推送確實成功" in ln)
        self.assertIn("已實測", row)
        row = next(ln for ln in table.splitlines() if "重建被刪除的規則集" in ln)
        self.assertIn("已實測", row)

    def test_drill_evidence_covers_each_claim(self):
        """宣稱必須有『原始輸出』支撐:不能只出現在我寫的摘要裡,所以逐項只在『## 原始輸出』之後找。"""
        ev = (ROOT / "reports" / "evidence" / "runbook-window-drill.md").read_text(encoding="utf-8")
        self.assertEqual(ev.count("\n## 原始輸出\n"), 1)
        raw = ev.split("\n## 原始輸出\n")[1]
        for needle in ("+ 08e3e22...64dfb7d HEAD -> probe/drill (forced update)",  # 停用視窗內強制推送成功
                       "規則集已停用(備份", "規則集已恢復為 active",                  # 腳本的輸出
                       "[腳本結束碼 3]",                                           # 命令失敗保留結束碼
                       "規則集目前不是 active(是 disabled)", "[腳本結束碼 1]",        # 非 active 拒絕
                       "全部相同",                                                 # 恢復後逐欄位相同
                       "新 id = 26307943;舊 id = 26307895;是否不同: 是",            # 重建 id 變
                       "兩份完整 JSON(含 updated_at)是否逐欄位相同: 是",             # 正式規則集未被動
                       "參數含正式規則集 id 的呼叫: 0",
                       "main 與演練開始前完全相同(08e3e22)"):
            self.assertIn(needle, raw, f"原始輸出缺少:{needle}")
        self.assertGreaterEqual(raw.count("! [remote rejected]"), 2, "對照組與恢復後對照組都應被擋")
        self.assertGreaterEqual(raw.count("Cannot force-push to this branch"), 2)
        # 護欄:完整的拒絕訊息與結束碼 99 都要有(存檔時重跑的那一節在『原始輸出』之前)
        guard = ev.split("## 護欄的事前實測")[1].split("\n## 原始輸出\n")[0]
        self.assertIn("GUARD: 拒絕觸碰正式規則集 26299446(演練只能動臨時規則集)", guard)
        self.assertIn("[結束碼 99]", guard)
        self.assertNotRegex(ev, r"(?i)ghp_|github_pat_|hc-ping")

    def test_documents_the_known_gaps_of_the_drift_check(self):
        # 看門狗的漂移檢查已上線(watchdog.yml);手冊要寫明它的空窗:每 6 小時才比對、沒設 RULESET_READ_TOKEN 不比對旁路名單
        self.assertNotIn("沒有漂移檢查", self.text)
        gap = next(line for line in self.text.splitlines() if line.startswith("- **漂移檢查有空窗**"))   # §8 已知限制
        self.assertIn("每 6 小時", gap)
        self.assertIn("`ruleset-drift`", gap)
        self.assertIn("沒設 `RULESET_READ_TOKEN` 時", gap)
        self.assertIn("SIGKILL", self.text)


if __name__ == "__main__":
    unittest.main()
