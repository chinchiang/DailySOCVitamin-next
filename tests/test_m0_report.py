"""M0 驗收報告的結構檢查(第 08 張)。

報告本身是人寫的文件,這裡只防止它悄悄失去必要的內容:十項驗收項都在、遺留問題段落存在且
不是空的、報告不在 docs/(否則會進入部署包)。內容的真偽靠報告附錄的重現指令。
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports" / "m0-acceptance.md"

CHECKLIST = (
    "儲存庫為 Private、公開站台可存取",
    "空內容可通過守門並部署",
    "`INV-43` 儲存庫 Private,`Pages` 來源是 `Actions`",
    "`INV-44` 個資遮蔽先於任何資料寫入",
    "`INV-45` `main` 不得直推、合併前驗證必須通過",
    "`INV-47` 金鑰不出現在日誌、命令列或網址",
    "`INV-49` 部署 job 權限僅限三項,不持有跨儲存庫憑證",
    "`INV-53` 拉取請求驗證不使用機密",
    "§15.3 的 M0 驗證前提全部勾選",
    "整理一份 M0 完成報告,列出遺留問題",
)


class M0ReportTest(unittest.TestCase):
    def setUp(self):
        self.text = REPORT.read_text(encoding="utf-8")

    def test_report_is_not_in_the_published_tree(self):
        self.assertFalse(str(REPORT).startswith(str(ROOT / "docs")))
        self.assertFalse(list((ROOT / "docs").rglob("m0-acceptance*")))

    def test_every_acceptance_item_is_listed_once_with_a_result(self):
        table = self.text.split("## 2. 驗收清單逐項結果")[1].split("## 3. 證據")[0]
        for item in CHECKLIST:
            rows = [ln for ln in table.splitlines() if ln.startswith("|") and item in ln]
            self.assertEqual(len(rows), 1, f"驗收項應恰出現一次:{item}")
            self.assertRegex(rows[0], r"通過|部分通過|未達成", f"缺少結果:{item}")

    def test_open_issues_section_is_present_and_not_empty(self):
        section = self.text.split("## 5. 遺留問題")[1].split("## 6.")[0]
        ids = re.findall(r"^\| (L-\d+) \|", section, re.M)
        self.assertTrue(ids, "遺留問題不得為空;若真的沒有,必須明寫「無」")
        self.assertEqual(ids, sorted(set(ids)), "編號必須唯一且遞增")

    def test_conclusion_counts_match_the_table(self):
        table = self.text.split("## 2. 驗收清單逐項結果")[1].split("## 3. 證據")[0]
        results = re.findall(r"^\| \d+ \| .*? \| (\*{0,2}[^|]+?\*{0,2}) \|", table, re.M)
        passed = sum(1 for r in results if r.strip("* ") == "通過")
        partial = sum(1 for r in results if r.strip("* ") == "部分通過")
        self.assertEqual(passed + partial, len(CHECKLIST))
        self.assertIn(f"{len(CHECKLIST)} 項中 {passed} 項通過、{partial} 項部分通過", self.text)

    def test_inv45_evidence_file_exists_and_covers_the_three_attempts(self):
        """第 5 項宣稱通過,所以原始輸出必須在,且三種嘗試與對照組都有被拒或成功的紀錄。"""
        ev = (ROOT / "reports" / "evidence" / "inv45-direct-push-probe.md").read_text(encoding="utf-8")
        self.assertIn("reports/evidence/inv45-direct-push-probe.md", self.text)
        for needle in ("對照組:推送到 scratch/ctrl", "[new branch]", "實驗 1:直推 probe/direct",
                       "Changes must be made through a pull request", "Cannot delete this branch",
                       "Cannot force-push to this branch", "GH013", "[remote rejected]"):
            self.assertIn(needle, ev, f"存檔缺少:{needle}")
        self.assertGreaterEqual(ev.count("[結束碼 1]"), 4, "直推、刪除、兩種強制推送都應是結束碼 1")
        self.assertIn("ba0349dc4efcba31598be3afda3ab388f0408127", ev)

    def test_l05_records_the_branch_deletion_setting_with_before_and_after(self):
        """L-05 (a) 標為已解決時,必須附設定前後的值,並寫明清理改用 refs/pull/N/head 驗證。"""
        row = next(ln for ln in self.text.splitlines() if ln.startswith("| L-05 |"))
        self.assertIn("delete_branch_on_merge", row)
        self.assertIn("(a) `delete_branch_on_merge` — **已解決**", row)
        self.assertRegex(row, r"設定前 `false`.*設定後 `true`")
        self.assertIn("refs/pull/N/head", row)
        self.assertIn("git merge-tree", row)
        # 另兩小項沒有被誤標為已解決
        for pending in ("sha_pinning_required", "Dependabot 安全性警示停用"):
            part = row.split(pending)[1].split("—")[1].split("(")[0] if "—" in row.split(pending)[1] else ""
            self.assertIn("仍待決定", part, f"{pending} 不應被標為已解決")

    def test_l02_bypass_probe_evidence_covers_each_claim(self):
        """L-02 旁路探針的存檔:每個宣稱都要有對應的原始輸出,且沒有洩漏。"""
        ev = (ROOT / "reports" / "evidence" / "l02-pull-request-bypass-probe.md").read_text(encoding="utf-8")
        for needle in ("pull_requests_only",                        # 旁路能力
                       "Changes must be made through a pull request",  # 直推被拒
                       "Cannot delete this branch",                   # 刪除被拒
                       "Cannot force-push to this branch",            # 強制推送被拒
                       "\"mergeable_state\":\"blocked\"",             # 紅燈
                       "HTTP/2.0 200 OK",                             # 旁路合併成功
                       "Pull Request successfully merged",
                       "\"result\":\"bypass\"",                      # 稽核紀錄
                       "scratch/pr-head 在遠端的行數: 0",              # 自動刪除分支
                       "main 與探針開始前完全相同(45b6ecc)"):
            self.assertIn(needle, ev, f"存檔缺少:{needle}")
        self.assertGreaterEqual(ev.count("[remote rejected]"), 3, "直推、刪除、強制推送都應被拒")
        self.assertIn("操作失誤", ev, "第 1 次失敗的嘗試必須如實標註")
        self.assertNotRegex(ev, r"(?i)ghp_|github_pat_|hc-ping")

    def test_l03_records_the_pause_and_its_fragility_without_claiming_resolution(self):
        """L-03:check 已被擁有者暫停(自述),但暫停預設會被下一次 ping 解除。不得宣稱已解決,也不得隱瞞這點。"""
        row = next(ln for ln in self.text.splitlines() if ln.startswith("| L-03 |"))
        self.assertNotRegex(row, r"^\| L-03 \| 已解決", "暫停不是解決:通知未驗證、且可能被恢復")
        self.assertIn("已緩解,但脆弱", row)
        self.assertNotIn("暫停很穩", row)
        for needle in ("暫停", "但暫停很脆弱", "擁有者自述", "我看不到儀表板", "離開暫停狀態", "sticky",
                       "HEALTHCHECK_PING_URL", "docs/**", "publisher/**", "deploy-pages.yml",
                       "16 小時後又會響", "仍未驗證", "暫停期間無法驗證"):
            self.assertIn(needle, row, f"L-03 缺少:{needle}")

    def test_l03_deploy_trigger_claim_matches_the_real_workflow(self):
        """L-03 說『哪些變更會觸發部署(也就是送出存活回報)』,必須和實際的工作流程一致。"""
        wf = (ROOT / ".github" / "workflows" / "deploy-pages.yml").read_text(encoding="utf-8")
        paths = wf.split("paths:")[1].split("workflow_dispatch:")[0]
        for p in ('"docs/**"', '"publisher/**"', '".github/workflows/deploy-pages.yml"'):
            self.assertIn(p, paths, f"部署觸發路徑少了 {p},L-03 的說明需要同步修改")
        for p in ("reports/", "tests/"):
            self.assertNotIn(p, paths, f"{p} 不應觸發部署;若觸發了,L-03『只改 reports/、tests/ 不會觸發』就不成立")
        self.assertIn("heartbeat:", wf)
        self.assertIn("needs: deploy", wf.split("heartbeat:")[1])

    def test_item9_stays_partial_and_explains_why(self):
        """第 9 項:暫停 check 沒有增加證據,仍是部分通過;原因必須寫在 §3.8。"""
        table = self.text.split("## 2. 驗收清單逐項結果")[1].split("## 3. 證據")[0]
        row = next(ln for ln in table.splitlines() if ln.startswith("| 9 |"))
        self.assertIn("**部分通過**", row)
        sec = self.text.split("### 3.8")[1].split("## 4.")[0]
        hc = next(ln for ln in sec.splitlines() if "`healthchecks.io` 帳號與 check 已建立" in ln)
        for needle in ("**部分**", "我看不到儀表板", "擁有者自述", "尚未驗證", "暫停", "不增加任何證據", "sticky"):
            self.assertIn(needle, hc, f"§3.8 缺少:{needle}")

    def test_probe_table_has_all_five_stages(self):
        for stage in ("A 對照", "B 實驗", "C 復原", "D 實驗", "E 復原"):
            self.assertIn(f"| {stage} |", self.text)

    def test_l02_row_records_the_applied_put_with_evidence(self):
        """L-02 已對線上套用:列上必須是完全已解決,附 PUT 的證據、讀回結果與限制,不得再留『待套用』。"""
        row = next(ln for ln in self.text.splitlines() if ln.startswith("| L-02 |"))
        self.assertRegex(row, r"^\| L-02 \| 已解決 \|", "狀態欄必須是『已解決』,不得帶『待套用』之類的限定")
        self.assertNotIn("待套用", row)
        self.assertNotIn("尚未套用", row)
        for needle in ("pull_requests_only", "PUT", "df63d3e", "19:01:54",
                       "reports/evidence/l02-main-ruleset-before.json",
                       "reports/evidence/l02-main-ruleset-after.json",
                       "reports/evidence/l02-main-ruleset-put.md",
                       "reports/evidence/l02-pull-request-bypass-probe.md"):
            self.assertIn(needle, row, f"L-02 缺少:{needle}")
        self.assertIn("沒有對 `main` 做真實的直推測試", row, "限制必須如實寫明")
        self.assertIn("仍未實測", row, "停用視窗對正式規則集本身未實測,必須如實寫明")
        self.assertNotIn("待套用", self.text, "報告任何地方都不該再說『待套用』")
        self.assertNotIn("線上仍是 `always`", self.text)

    def test_l02_before_after_snapshots_are_consistent(self):
        """前後兩份 JSON 是 PUT 的證據:只能差旁路模式(與 updated_at),且後者是 pull_requests_only。"""
        ev = ROOT / "reports" / "evidence"
        b = json.loads((ev / "l02-main-ruleset-before.json").read_text(encoding="utf-8"))
        a = json.loads((ev / "l02-main-ruleset-after.json").read_text(encoding="utf-8"))
        self.assertEqual((b["id"], a["id"]), (26299446, 26299446))
        self.assertEqual(b["bypass_actors"][0]["bypass_mode"], "always")
        self.assertEqual(a["bypass_actors"][0]["bypass_mode"], "pull_request")
        self.assertEqual((b["current_user_can_bypass"], a["current_user_can_bypass"]), ("always", "pull_requests_only"))
        for k in ("name", "target", "enforcement", "conditions", "rules"):
            self.assertEqual(a[k], b[k], f"{k} 不該被這次 PUT 改動")
        self.assertEqual(a["enforcement"], "active")
        self.assertEqual(b["bypass_actors"][0]["actor_id"], a["bypass_actors"][0]["actor_id"])
        self.assertEqual(b["created_at"], a["created_at"])
        self.assertNotEqual(b["updated_at"], a["updated_at"])
        rec = (ev / "l02-main-ruleset-put.md").read_text(encoding="utf-8")
        for needle in ("[PUT 結束碼 0]", "RESULT=OK", "pull_requests_only", "不是檔案重導向的原始輸出", "存檔時重新讀回"):
            self.assertIn(needle, rec)

    def test_report_never_contains_a_complete_fake_secret(self):
        """報告談到假金鑰,但不得把它整串寫出來(否則機密掃描會掃到,也違反 INV-47 的精神)。"""
        self.assertNotIn("FAKEFAKEFAKE", self.text)


if __name__ == "__main__":
    unittest.main()
