"""部署工作流程的安全性質(SPEC §3.5 R-1、§10.2、INV-49)。

部署 job 持有 Pages 寫入權,所以:
  - 權限必須恰為 contents: read、pages: write、id-token: write,沒有其他;
  - 只能由 push 到 main 與手動觸發,嚴禁 pull_request / pull_request_target / workflow_run / schedule
    (不得執行 PR 分支帶入的程式);
  - 所有第三方動作以 40 位完整 SHA 固定;
  - 部署包路徑必須是守門後的暫存目錄 `${{ runner.temp }}/site`(R-1:不得打包儲存庫根目錄或 docs 以外的東西);
  - 步驟順序:公開守門與暫存 → 上傳前逐檔核對 → 上傳 → 部署(任何一步失敗,後面都不會執行);
  - 每次都從 main 取最新內容(INV-46),且只允許 main 上的工作流程定義部署;
  - 部署後核對在獨立的 verify job,只有 contents: read,且需要 deploy 成功(INV-49、INV-54)。

只用標準函式庫(INV-70):以文字比對檢查。每項檢查都有「應通過」與「應失敗」的測試。
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "deploy-pages.yml"
SITE = ROOT / "docs"
EXPECTED_PERMISSIONS = {"contents: read", "pages: write", "id-token: write"}
VERIFY_PERMISSIONS = {"contents: read"}
UPLOAD_PATH = "${{ runner.temp }}/site"
ALLOWED_TRIGGERS = {"push", "workflow_dispatch"}


def strip_comments(text: str) -> str:
    return "\n".join(re.sub(r"(^|\s)#.*$", r"\1", line) for line in text.splitlines())


def _job_block(body: str, job: str) -> str:
    m = re.search(rf"^  {re.escape(job)}:\n((?:    .*\n|\n)*)", body + "\n", re.M)
    return m.group(1) if m else ""


def violations(text: str) -> list:
    body = strip_comments(text)
    v = []

    m = re.search(r"^on:\n((?:  .*\n|\n)+)", body + "\n", re.M)
    if not m:
        v.append("找不到 on: 區塊")
    else:
        triggers = set(re.findall(r"^  ([a-z_]+):", m.group(1), re.M))
        if triggers != ALLOWED_TRIGGERS:
            v.append(f"觸發必須恰為 {sorted(ALLOWED_TRIGGERS)},實際 {sorted(triggers)}")
        if not re.search(r"^    branches: \[main\]\s*$", m.group(1), re.M):
            v.append("push 觸發必須限定 branches: [main]")

    if not re.search(r"^permissions:\s*\{\}\s*$", body, re.M):
        v.append("頂層缺少 permissions: {}(預設權限必須為空)")

    block = _job_block(body, "deploy")
    if not block:
        v.append("找不到名為 deploy 的 job")
    else:
        pm = re.search(r"^    permissions:\n((?:      .*\n)+)", block, re.M)
        entries = {ln.strip() for ln in pm.group(1).splitlines()} if pm else set()
        if entries != EXPECTED_PERMISSIONS:
            v.append(f"deploy 的權限必須恰為 {sorted(EXPECTED_PERMISSIONS)},實際 {sorted(entries)}")
        if not re.search(r"^    environment:\n      name: github-pages\s*$", block, re.M):
            v.append("deploy 必須使用 github-pages 環境")

    if re.search(r"\bsecrets\s*(\.|\[)", body):
        v.append("使用了機密 (secrets)")

    for ln in body.splitlines():
        um = re.search(r"\buses:\s*(\S+)", ln)
        if um and not re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", um.group(1)):
            v.append(f"動作未以完整 SHA 固定: {um.group(1)}")

    # 去掉註解後行尾會留空白,所以 @<編號> 後允許空白再換行
    if not re.search(r"upload-pages-artifact@\S+[ \t]*\n\s+with:\n\s+path: \$\{\{ runner\.temp \}\}/site\s*$", body, re.M):
        v.append(f"部署包路徑必須是 {UPLOAD_PATH}")

    if block:
        if not re.search(r"^    if: github\.ref == 'refs/heads/main'\s*$", block, re.M):
            v.append("deploy 必須限定 if: github.ref == 'refs/heads/main'")
        order = [("publisher stage", "守門與暫存"), ("publisher verify", "上傳前核對"),
                 ("upload-pages-artifact@", "上傳"), ("deploy-pages@", "部署")]
        pos = [block.find(key) for key, _ in order]
        for (key, label), at in zip(order, pos):
            if at < 0:
                v.append(f"deploy 缺少步驟:{label}")
        if all(at >= 0 for at in pos) and pos != sorted(pos):
            v.append("deploy 的步驟順序必須是 守門與暫存 → 上傳前核對 → 上傳 → 部署")

    vblock = _job_block(body, "verify")
    if not vblock:
        v.append("找不到名為 verify 的 job")
    else:
        if not re.search(r"^    needs: deploy\s*$", vblock, re.M):
            v.append("verify 必須 needs: deploy")
        vm = re.search(r"^    permissions:\n((?:      .*\n)+)", vblock, re.M)
        ventries = {ln.strip() for ln in vm.group(1).splitlines()} if vm else set()
        if ventries != VERIFY_PERMISSIONS:
            v.append(f"verify 的權限必須恰為 {sorted(VERIFY_PERMISSIONS)},實際 {sorted(ventries)}")
        if "await-live" not in vblock:
            v.append("verify 缺少部署後核對步驟 await-live")

    for m in re.finditer(r"actions/checkout@\S+", body):
        window = body[m.end(): m.end() + 200].split("\n      - ")[0]
        if "persist-credentials: false" not in window:
            v.append("checkout 未設定 persist-credentials: false")
        if not re.search(r"^\s+ref: main\s*$", window, re.M):
            v.append("checkout 必須指定 ref: main(每次從 main 取最新,INV-46)")
    return v


class RealWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_real_workflow_has_no_violations(self):
        self.assertEqual([], violations(self.text))

    def test_concurrency_group_is_pages(self):
        self.assertIn("group: pages", self.text)
        self.assertIn("cancel-in-progress: false", self.text)


class CheckerCatchesViolationsTest(unittest.TestCase):
    def setUp(self):
        self.good = WORKFLOW.read_text(encoding="utf-8")

    def mutate(self, old: str, new: str) -> str:
        self.assertIn(old, self.good, f"測試前提不成立:找不到 {old!r}")
        return self.good.replace(old, new, 1)

    def assertCaught(self, text: str, keyword: str):
        found = violations(text)
        self.assertTrue(any(keyword in x for x in found), f"應偵測到「{keyword}」,實際 {found}")

    def test_pull_request_trigger(self):
        self.assertCaught(self.mutate("on:\n  push:\n", "on:\n  pull_request:\n  push:\n"), "觸發必須恰為")

    def test_pull_request_target_trigger(self):
        self.assertCaught(self.mutate("  workflow_dispatch:\n", "  workflow_dispatch:\n  pull_request_target:\n"),
                          "觸發必須恰為")

    def test_schedule_trigger(self):
        self.assertCaught(self.mutate("  workflow_dispatch:\n", "  workflow_dispatch:\n  schedule:\n    - cron: '0 0 * * *'\n"),
                          "觸發必須恰為")

    def test_push_not_limited_to_main(self):
        self.assertCaught(self.mutate("    branches: [main]\n", "    branches: [main, dev]\n"), "branches")

    def test_extra_permission(self):
        self.assertCaught(self.mutate("      id-token: write\n", "      id-token: write\n      actions: write\n"), "權限必須恰為")

    def test_missing_permission(self):
        self.assertCaught(self.mutate("      pages: write\n", ""), "權限必須恰為")

    def test_wider_contents_permission(self):
        self.assertCaught(self.mutate("      contents: read\n", "      contents: write\n"), "權限必須恰為")

    def test_default_permissions_must_be_empty(self):
        self.assertCaught(self.mutate("permissions: {}\n", "permissions:\n  contents: read\n"), "permissions: {}")

    def test_unpinned_action_by_tag(self):
        self.assertCaught(self.mutate("actions/deploy-pages@368f82528645a54fb793d4d04e342629a3f51346",
                                      "actions/deploy-pages@v5"), "完整 SHA")

    def test_short_sha_is_not_enough(self):
        self.assertCaught(self.mutate("actions/configure-pages@45bfe0192ca1faeb007ade9deae92b16b8254a0d",
                                      "actions/configure-pages@45bfe01"), "完整 SHA")

    def test_artifact_path_must_be_the_staged_dir(self):
        for bad in (".", "docs", "${{ github.workspace }}"):
            with self.subTest(path=bad):
                self.assertCaught(self.mutate(f"          path: {UPLOAD_PATH}\n", f"          path: {bad}\n"), "部署包路徑")

    def test_checkout_must_pin_main(self):
        self.assertCaught(self.mutate("          ref: main\n", "", ), "ref: main")

    def test_deploy_must_be_limited_to_main_ref(self):
        self.assertCaught(self.mutate("    if: github.ref == 'refs/heads/main'\n", ""), "refs/heads/main")

    def test_gate_step_cannot_be_removed(self):
        self.assertCaught(self.mutate("publisher stage", "echo stage"), "守門與暫存")

    def test_pre_upload_verification_cannot_be_removed(self):
        self.assertCaught(self.mutate("publisher verify", "echo verify"), "上傳前核對")

    def test_step_order_gate_then_verify_then_upload_then_deploy(self):
        gate = self.good.index("      - name: Public gate and stage publish tree")
        verify = self.good.index("      - name: Verify staged artifact equals the gated tree")
        configure = self.good.index("      - uses: actions/configure-pages")
        swapped = self.good[:gate] + self.good[verify:configure] + self.good[gate:verify] + self.good[configure:]
        self.assertNotEqual(swapped, self.good)
        self.assertCaught(swapped, "步驟順序")

    def test_verify_job_must_be_read_only(self):
        vblock = self.good[self.good.index("  verify:"):]
        bad = self.good.replace(vblock, vblock.replace("      contents: read\n", "      contents: read\n      pages: write\n", 1))
        self.assertCaught(bad, "verify 的權限")

    def test_verify_job_must_need_deploy(self):
        self.assertCaught(self.mutate("    needs: deploy\n", ""), "needs: deploy")

    def test_verify_job_must_run_live_check(self):
        self.assertCaught(self.mutate("await-live", "echo-live"), "await-live")

    def test_secret_usage(self):
        self.assertCaught(self.mutate("    timeout-minutes: 10\n",
                                      "    timeout-minutes: 10\n    env:\n      T: ${{ secrets.TOKEN }}\n"), "機密")

    def test_checkout_must_not_persist_credentials(self):
        self.assertCaught(self.mutate("          persist-credentials: false\n", ""), "persist-credentials")

    def test_must_use_github_pages_environment(self):
        self.assertCaught(self.mutate("      name: github-pages\n", "      name: production\n"), "github-pages")


class ArtifactScopeTest(unittest.TestCase):
    """部署包範圍:不得開啟 include-hidden-files,否則點開頭的檔案會進入部署包,
    使「部署包恰等於守門通過的樹」多一條只靠守門白名單才能擋住的路徑(INV-51)。"""

    def test_hidden_files_not_included(self):
        body = strip_comments(WORKFLOW.read_text(encoding="utf-8"))
        self.assertNotRegex(body, r"include-hidden-files")

    def test_detector_catches_the_flag(self):
        text = WORKFLOW.read_text(encoding="utf-8").replace(
            f"          path: {UPLOAD_PATH}\n", f"          path: {UPLOAD_PATH}\n          include-hidden-files: true\n")
        self.assertRegex(strip_comments(text), r"include-hidden-files")


class PlaceholderSiteTest(unittest.TestCase):
    """佔位站台:首頁加一份空的 latest.json;首頁不載入任何外部資源,且不被搜尋引擎收錄。"""

    def test_site_tree_is_exactly_the_placeholder(self):
        files = sorted(p.relative_to(SITE).as_posix() for p in SITE.rglob("*") if p.is_file())
        self.assertEqual(["data/latest.json", "index.html"], files)

    def test_empty_latest_json_has_contract_fields(self):
        data = json.loads((SITE / "data" / "latest.json").read_text(encoding="utf-8"))
        self.assertEqual(1, data["schemaVersion"])
        self.assertRegex(data["generatedAt"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$")
        self.assertEqual([], data["items"])

    def test_no_dotfiles_in_site_tree(self):
        """不放 .nojekyll:Actions 部署不跑 Jekyll,而 upload-pages-artifact 預設也不收點開頭的檔案。
        發布樹內任何點開頭的檔案或目錄都不該存在(部署包恰等於守門通過的樹,INV-51)。"""
        dots = [p.relative_to(SITE).as_posix() for p in SITE.rglob("*")
                if any(part.startswith(".") for part in p.relative_to(SITE).parts)]
        self.assertEqual([], dots)

    def test_index_has_no_external_resources(self):
        html = (SITE / "index.html").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"""(?:src|href)\s*=\s*["']\s*(?:https?:)?//""", html, re.I))
        self.assertNotIn("@import", html)

    def test_index_is_noindex(self):
        html = (SITE / "index.html").read_text(encoding="utf-8")
        self.assertIn('name="robots" content="noindex"', html)


if __name__ == "__main__":
    unittest.main()
