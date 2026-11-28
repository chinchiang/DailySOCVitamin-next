"""部署工作流程的安全性質(SPEC §3.5 R-1、§10.2、INV-41、INV-49;AC-G05)。

部署 job 持有 Pages 寫入權,所以:
  - 權限必須恰為 contents: read、pages: write、id-token: write,沒有其他;
  - 只能由 push 到 main 與手動觸發,嚴禁 pull_request / pull_request_target / workflow_run / schedule
    (不得執行 PR 分支帶入的程式);
  - 所有第三方動作以 40 位完整 SHA 固定;
  - 部署包路徑必須是守門後的暫存目錄 `${{ runner.temp }}/site`(R-1:不得打包儲存庫根目錄或 docs 以外的東西);
  - 步驟順序:公開守門與暫存 → 上傳前逐檔核對 → 上傳 → 部署(任何一步失敗,後面都不會執行);
  - 每次都從 main 取最新內容(INV-46),且只允許 main 上的工作流程定義部署;
  - 部署後核對在獨立的 verify job,只有 contents: read,且需要 deploy 成功(INV-49、INV-54);
  - 機密:deploy 與 verify 完全不得使用;只有 heartbeat job 可以,而且只能是 HEALTHCHECK_PING_URL
    (外部存活回報;權限為空、不簽出程式碼、只在部署成功後執行)。

只用標準函式庫(INV-70):以文字比對檢查。每項檢查都有「應通過」與「應失敗」的測試。
"""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT))
from collector import public_gate  # noqa: E402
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


ALERT_PERMISSIONS = {"contents: read", "issues: write"}
ALERT_INPUTS = {"DEPLOY_RESULT": "needs.deploy.result", "VERIFY_RESULT": "needs.verify.result",
                "LIVE": "needs.verify.outputs.live"}


def alert_violations(body: str, vblock: str) -> list:
    """M3 第 11 張(SPEC §11 `data-quality`、§7.4 第 3 步):部署失敗或部署後不一致要開單,但不得使部署失敗。

    - verify job 把部署後核對的結果寫成輸出 `live`(await-live 的 --github-output,步驟代號 live);
    - alert job:needs [deploy, verify]、if: always() 且只在 main、逾時 5 分鐘、權限恰為 contents: read 與 issues: write、
      不使用機密;先判定(collector.data_quality deploy)再開關單(tools/alert_issue.sh deploy-quality);
      判定的三個輸入經 env 由 needs.* 傳入;token 只在開關單的步驟;run: 不得直接內插 ${{ }}。
    """
    v = []
    if vblock:
        if not re.search(r"^      live: \$\{\{ steps\.live\.outputs\.live \}\}\s*$", vblock, re.M):
            v.append("verify 必須宣告輸出 live: ${{ steps.live.outputs.live }}")
        steps = re.split(r"^      - ", vblock, flags=re.M)[1:]
        owners = [s for s in steps if re.search(r"^\s+id: live\s*$", s, re.M)]
        if len(owners) != 1 or "await-live" not in owners[0] or '--github-output "$GITHUB_OUTPUT"' not in owners[0]:
            v.append("步驟代號 live 必須恰好標在 await-live 上,且帶 --github-output")
    block = _job_block(body, "alert")
    if not block:
        return v + ["找不到名為 alert 的 job"]
    if not re.search(r"^    needs: \[deploy, verify\]\s*$", block, re.M):
        v.append("alert 必須 needs: [deploy, verify]")
    if not re.search(r"^    if: always\(\) && github\.ref == 'refs/heads/main'\s*$", block, re.M):
        v.append("alert 必須是 if: always() && github.ref == 'refs/heads/main'")
    if not re.search(r"^    timeout-minutes: 5\s*$", block, re.M):
        v.append("alert 的逾時必須是 5 分鐘")
    pm = re.search(r"^    permissions:\n((?:      .*\n)+)", block, re.M)
    entries = {ln.strip() for ln in pm.group(1).splitlines()} if pm else set()
    if entries != ALERT_PERMISSIONS:
        v.append(f"alert 的權限必須恰為 {sorted(ALERT_PERMISSIONS)},實際 {sorted(entries)}")
    steps = re.split(r"^      - ", block, flags=re.M)[1:]
    for step in steps:
        if re.search(r"GITHUB_TOKEN|GH_TOKEN|github\.token", step) and "tools/alert_issue.sh" not in step:
            v.append("alert 的 token 只能出現在執行 tools/alert_issue.sh 的步驟")
        run = step.split("        run:", 1)[1] if "        run:" in step else ""
        if "${{" in run:
            v.append("alert 的 run: 不得直接內插 ${{ }}(只能經 env)")
    order = (("collector.data_quality deploy", "判定"), ("tools/alert_issue.sh deploy-quality", "開關告警單"))
    pos = [next((n for n, s in enumerate(steps) if key in s), -1) for key, _ in order]
    for (_, label), at in zip(order, pos):
        if at < 0:
            v.append(f"alert 缺少步驟:{label}")
    if all(at >= 0 for at in pos) and pos != sorted(pos):
        v.append("alert 的步驟順序必須是 判定 → 開關告警單")
    if all(at >= 0 for at in pos):
        if not re.search(r"^\s+id: state\s*$", steps[pos[0]], re.M) or '>> "$GITHUB_OUTPUT"' not in steps[pos[0]]:
            v.append("alert 的判定步驟必須是 id: state 並把輸出導向 $GITHUB_OUTPUT")
        for name in ("state", "detail"):
            if not re.search(rf"^\s+{name.upper()}: \$\{{\{{ steps\.state\.outputs\.{name} \}}\}}\s*$", steps[pos[1]], re.M):
                v.append(f"alert 的開單步驟必須取 steps.state.outputs.{name}")
    decide = steps[pos[0]] if pos[0] >= 0 else ""
    for name, source in ALERT_INPUTS.items():
        if not re.search(rf"^\s+{name}: \$\{{\{{ {re.escape(source)} \}}\}}\s*$", decide, re.M):
            v.append(f"alert 的判定步驟必須以 env 傳入 {name}: ${{{{ {source} }}}}")
    return v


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

    # 機密:持有 Pages 寫入權的 deploy 與讀取用的 verify 完全不得使用;只有 heartbeat 可用,且只能是存活回報網址
    hblock = _job_block(body, "heartbeat")
    outside = body.replace(hblock.rstrip("\n"), "") if hblock else body
    if re.search(r"\bsecrets\s*(\.|\[)", outside):
        v.append("使用了機密 (secrets)(只有 heartbeat job 可以)")
    if hblock:
        for name in re.findall(r"\bsecrets\.([A-Za-z0-9_]+)", hblock):
            if name != "HEALTHCHECK_PING_URL":
                v.append(f"heartbeat 只能使用 HEALTHCHECK_PING_URL,實際用了 {name}")
        if re.search(r"\bsecrets\s*\[", hblock):
            v.append("heartbeat 不得以索引方式取用機密")
        if not re.search(r"^    needs: deploy\s*$", hblock, re.M):
            v.append("heartbeat 必須 needs: deploy(部署成功才回報)")
        if not re.search(r"^    permissions: \{\}\s*$", hblock, re.M):
            v.append("heartbeat 的權限必須為 permissions: {}")
        if "actions/checkout" in hblock:
            v.append("heartbeat 不得簽出程式碼(不執行任何儲存庫程式)")
        if "continue-on-error: true" not in hblock:
            v.append("heartbeat 的回報步驟必須 continue-on-error: true(回報失敗只警示)")
        if not re.search(r"if: steps\.hc\.outputs\.configured == 'true'", hblock):
            v.append("回報步驟必須以 configured == 'true' 為條件(未設定時為跳過,不是成功)")
        if "略過外部存活回報" not in hblock:
            v.append("未設定時必須明確標示「略過外部存活回報」")
    else:
        v.append("找不到名為 heartbeat 的 job")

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

    v += alert_violations(body, vblock)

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

    def test_extra_permission(self):  # AC-G05
        self.assertCaught(self.mutate("      id-token: write\n", "      id-token: write\n      actions: write\n"), "權限必須恰為")

    def test_missing_permission(self):  # AC-G05
        self.assertCaught(self.mutate("      pages: write\n", ""), "權限必須恰為")

    def test_wider_contents_permission(self):
        self.assertCaught(self.mutate("      contents: read\n", "      contents: write\n"), "權限必須恰為")

    def test_default_permissions_must_be_empty(self):  # AC-G05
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

    def test_gate_step_cannot_be_removed(self):  # INV-41 發布前
        self.assertCaught(self.mutate("publisher stage", "echo stage"), "守門與暫存")

    def test_pre_upload_verification_cannot_be_removed(self):
        self.assertCaught(self.mutate("publisher verify", "echo verify"), "上傳前核對")

    def test_step_order_gate_then_verify_then_upload_then_deploy(self):  # INV-41 發布前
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

    def test_verify_job_must_run_live_check(self):  # INV-41 部署後
        self.assertCaught(self.mutate("await-live", "echo-live"), "await-live")

    def test_secret_usage(self):  # AC-G05
        self.assertCaught(self.mutate("    timeout-minutes: 10\n",
                                      "    timeout-minutes: 10\n    env:\n      T: ${{ secrets.TOKEN }}\n"), "機密")

    def test_checkout_must_not_persist_credentials(self):
        self.assertCaught(self.mutate("          persist-credentials: false\n", ""), "persist-credentials")

    def test_must_use_github_pages_environment(self):
        self.assertCaught(self.mutate("      name: github-pages\n", "      name: production\n"), "github-pages")


class HeartbeatMutationTest(unittest.TestCase):
    """外部存活回報(決議 D-5、AC-O10、INV-47)的結構檢查會抓到哪些破壞。"""

    def setUp(self):
        self.good = WORKFLOW.read_text(encoding="utf-8")

    def mutate(self, old, new):
        self.assertIn(old, self.good, f"測試前提不成立:找不到 {old!r}")
        return self.good.replace(old, new, 1)

    def assertCaught(self, text, keyword):
        found = violations(text)
        self.assertTrue(any(keyword in x for x in found), f"應偵測到「{keyword}」,實際 {found}")

    def test_deploy_job_must_not_use_secrets(self):  # AC-G05
        self.assertCaught(self.mutate("    timeout-minutes: 10\n    permissions:\n      contents: read\n      pages: write",
                                      "    timeout-minutes: 10\n    env:\n      T: ${{ secrets.HEALTHCHECK_PING_URL }}\n"
                                      "    permissions:\n      contents: read\n      pages: write"), "只有 heartbeat")

    def test_verify_job_must_not_use_secrets(self):
        self.assertCaught(self.mutate("          PAGE_URL: ${{", "          X: ${{ secrets.HEALTHCHECK_PING_URL }}\n          PAGE_URL: ${{"),
                          "只有 heartbeat")

    def test_heartbeat_may_only_use_its_own_secret(self):
        bad = self.good.replace("secrets.HEALTHCHECK_PING_URL", "secrets.GITHUB_TOKEN", 1)
        self.assertCaught(bad, "只能使用 HEALTHCHECK_PING_URL")

    def test_heartbeat_requires_deploy_success(self):
        h = self.good[self.good.index("  heartbeat:"):]
        self.assertCaught(self.good.replace(h, h.replace("    needs: deploy\n", "", 1)), "needs: deploy")

    def test_heartbeat_must_have_empty_permissions(self):
        self.assertCaught(self.mutate("    permissions: {}\n    steps:", "    permissions:\n      contents: read\n    steps:"),
                          "permissions: {}")

    def test_heartbeat_must_not_checkout(self):
        self.assertCaught(self.mutate("    steps:\n      - name: Check whether the heartbeat",
                                      "    steps:\n      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n"
                                      "        with:\n          persist-credentials: false\n          ref: main\n"
                                      "      - name: Check whether the heartbeat"), "簽出")

    def test_ping_failure_must_not_fail_the_job(self):
        self.assertCaught(self.mutate("        continue-on-error: true\n", ""), "continue-on-error")

    def test_ping_must_be_skipped_when_not_configured(self):
        self.assertCaught(self.mutate("        if: steps.hc.outputs.configured == 'true'\n", ""), "configured")

    def test_skip_must_be_announced(self):
        self.assertCaught(self.good.replace("略過外部存活回報", "x"), "略過外部存活回報")

    def test_secret_hygiene_lint_still_applies(self):
        """金鑰用法受共用檢查器約束:不得改成 echo 或當命令列參數。"""
        import workflow_lint
        self.assertEqual(workflow_lint.lint(self.good), [])
        bad = self.mutate("printf 'url = \"%s\"\\n' \"$HEALTHCHECK_PING_URL\" | curl",
                          "curl \"$HEALTHCHECK_PING_URL\" #")
        self.assertTrue(any("不被允許" in x for x in workflow_lint.lint(bad)))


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


def _analyst_ids() -> list:
    """docs/app.js 的值班分析師名單(第 25 張 F-13):站台圖片以它為準,不在這裡另抄一份。"""
    m = re.search(r"var ANALYSTS = \[([^\]]*)\]", (SITE / "app.js").read_text(encoding="utf-8"))
    return re.findall(r"'([a-z]+)'", m.group(1)) if m else []


# 三種吉祥物圖的尺寸(寬, 高);docs/app.js 的 MASCOT_SIZE 必須是同一組,<img> 的 width/height 取自它,版面才不會跳動
MASCOT_SIZES = {"avatar": (200, 200), "bust": (420, 369), "hero": (360, 588)}
SITE_ASSETS = sorted(f"assets/{a}-{k}.webp" for a in _analyst_ids() for k in MASCOT_SIZES)
SITE_PROGRAM_FILES = sorted(["app.js", "index.html", "style.css", *SITE_ASSETS])


def webp_size(path: Path):
    """讀 WebP 檔頭的寬高(VP8 / VP8L / VP8X);不是 WebP 回傳 None。"""
    b = path.read_bytes()[:30]
    if b[:4] != b"RIFF" or b[8:12] != b"WEBP":
        return None
    kind = b[12:16]
    if kind == b"VP8X":
        return 1 + int.from_bytes(b[24:27], "little"), 1 + int.from_bytes(b[27:30], "little")
    if kind == b"VP8 ":
        return int.from_bytes(b[26:28], "little") & 0x3FFF, int.from_bytes(b[28:30], "little") & 0x3FFF
    if kind == b"VP8L":
        bits = int.from_bytes(b[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    return None


def site_files(site: Path) -> list:
    """站台樹內所有檔案的相對路徑(排序;不含目錄)。"""
    return sorted(p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file())


def site_tree_violations(site: Path) -> list:
    """站台樹的形狀:`data/` 以外恰為前端程式檔;`data/` 底下由收集流程寫入(第 24 張起隨資料 PR 進 main),
    每個檔案都要在公開守門的路徑白名單內,且一定有 latest.json。回傳違規說明,空清單表示通過。
    白名單刻意直接取自 `public_gate.ALLOWED_PATHS`(與守門同一來源);白名單本身的正確性由 test_public_gate 負責。"""
    files = site_files(site)
    program = [f for f in files if not f.startswith("data/")]
    problems = []
    if program != SITE_PROGRAM_FILES:
        problems.append(f"data/ 以外應恰為 {SITE_PROGRAM_FILES},實際 {program}")
    problems += [f"{f} 不在公開守門的路徑白名單內" for f in files
                 if not any(rx.fullmatch(f) for rx in public_gate.ALLOWED_PATHS)]
    if "data/latest.json" not in files:
        problems.append("缺 data/latest.json")
    return problems


class SiteTreeTest(unittest.TestCase):
    """站台目前的內容(追蹤彈,M1 第 06 張;第 24 張起 data/ 隨收集更新):首頁、前端程式與資料檔;
    首頁不載入任何外部資源,且不被搜尋引擎收錄。"""

    def test_site_tree_has_the_expected_shape(self):
        self.assertEqual([], site_tree_violations(SITE))

    def tree(self, *files):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for f in files:
            (root / f).parent.mkdir(parents=True, exist_ok=True)
            (root / f).write_text("{}", encoding="utf-8")
        return root

    def test_a_collected_round_with_run_status_passes(self):            # 第一次真實資料提交(PR #60)的樹形
        self.assertEqual([], site_tree_violations(
            self.tree(*SITE_PROGRAM_FILES, "data/latest.json", "data/run-status.json")))

    def test_detector_catches_a_broken_tree(self):
        prog = tuple(SITE_PROGRAM_FILES)
        cases = {
            "白名單外的資料檔": (*prog, "data/latest.json", "data/x.json"),
            "白名單檔名多了後綴": (*prog, "data/latest.json", "data/latest.json.bak"),
            "缺 latest.json": (*prog, "data/run-status.json"),
            "多一個程式檔": (*prog, "extra.js", "data/latest.json"),
            "缺首頁": (*(f for f in prog if f != "index.html"), "data/latest.json"),
            "缺樣式表": (*(f for f in prog if f != "style.css"), "data/latest.json"),
            "少一張吉祥物圖": (*(f for f in prog if f != SITE_ASSETS[0]), "data/latest.json"),
            "多一張不在名單的圖": (*prog, "assets/extra-hero.webp", "data/latest.json"),
        }
        self.assertTrue(SITE_ASSETS[0].startswith("assets/"))                             # 前提:拿掉的確實是一張圖
        self.assertIn("app.js", cases["少一張吉祥物圖"])                                    # 前提:程式檔都還在
        for name, files in cases.items():
            with self.subTest(name):
                self.assertNotEqual([], site_tree_violations(self.tree(*files)))

    def test_latest_json_has_contract_fields(self):
        data = json.loads((SITE / "data" / "latest.json").read_text(encoding="utf-8"))
        self.assertEqual(1, data["schemaVersion"])
        self.assertRegex(data["generatedAt"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$")
        self.assertIsInstance(data["items"], list)

    def test_no_dotfiles_in_site_tree(self):
        """不放 .nojekyll:Actions 部署不跑 Jekyll,而 upload-pages-artifact 預設也不收點開頭的檔案。
        發布樹內任何點開頭的檔案或目錄都不該存在(部署包恰等於守門通過的樹,INV-51)。"""
        dots = [p.relative_to(SITE).as_posix() for p in SITE.rglob("*")
                if any(part.startswith(".") for part in p.relative_to(SITE).parts)]
        self.assertEqual([], dots)

    def test_mascot_assets_match_the_roster_and_sizes(self):            # 第 25 張 F-13、AC-F13
        self.assertEqual(len(_analyst_ids()), 7)                                            # 前提:名單解析得到
        self.assertEqual(len(SITE_ASSETS), 21)
        app = (SITE / "app.js").read_text(encoding="utf-8")
        for rel in SITE_ASSETS:
            with self.subTest(rel):
                kind = rel.rsplit("-", 1)[1].removesuffix(".webp")
                self.assertEqual(webp_size(SITE / rel), MASCOT_SIZES[kind])
        for kind, (w, h) in MASCOT_SIZES.items():
            with self.subTest(kind):
                self.assertRegex(app, rf"\b{kind}: \[{w}, {h}\]")                       # app.js 的 MASCOT_SIZE

    def test_webp_size_reads_the_three_header_kinds(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        f = Path(tmp.name) / "x.webp"
        hdr = b"RIFF\0\0\0\0WEBP"
        cases = {
            "VP8X": (hdr + b"VP8X" + bytes(8) + (199).to_bytes(3, "little") + (99).to_bytes(3, "little"), (200, 100)),
            "VP8 ": (hdr + b"VP8 " + bytes(10) + (420).to_bytes(2, "little") + (369).to_bytes(2, "little"), (420, 369)),
            "VP8L": (hdr + b"VP8L" + bytes(5) + ((359) | (587 << 14)).to_bytes(4, "little") + bytes(5), (360, 588)),
            "不是 WebP": (b"\x89PNG" + bytes(26), None),
        }
        for name, (data, want) in cases.items():
            with self.subTest(name):
                f.write_bytes(data)
                self.assertEqual(webp_size(f), want)

    def test_index_links_only_the_local_stylesheet(self):
        html = (SITE / "index.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"<link\b[^>]*>", html), ['<link rel="stylesheet" href="style.css">'])
        self.assertNotRegex(html, r"<style\b")                                         # 樣式只在 style.css

    def test_index_has_no_external_resources(self):
        html = (SITE / "index.html").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"""(?:src|href)\s*=\s*["']\s*(?:https?:)?//""", html, re.I))
        self.assertNotIn("@import", html)

    def test_index_loads_only_the_local_app_script(self):
        html = (SITE / "index.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"<script\b[^>]*>", html), ['<script src="app.js">'])    # 沒有行內腳本
        self.assertIn('<div id="app">', html)
        self.assertNotRegex(html, r"\son\w+\s*=")                                          # 沒有行內事件處理器

    def test_app_js_has_no_dangerous_sinks(self):
        js = (SITE / "app.js").read_text(encoding="utf-8")
        js = re.sub(r"(?s)/\*.*?\*/", "", js)                      # 只檢查程式碼,不看註解
        js = re.sub(r"(?m)(^|\s)//[^\n]*", "", js)
        for bad in ("eval(", "new Function", "document.write", "insertAdjacentHTML", "outerHTML", "XMLHttpRequest",
                    "setTimeout(\"", "javascript:"):
            self.assertNotIn(bad, js, bad)
        # 只有兩處,內容皆為繪製器已跳脫的輸出:render() 寫入外框(成功或失敗);封存搜尋打字時只改寫結果區(M2 第 21 張,
        # 同一個繪製器的 archiveParts;使用者打的關鍵字不進 HTML)
        self.assertEqual(re.findall(r"(\w+)\.innerHTML\s*=", js), ["target", "results"])
        self.assertEqual(js.count("innerHTML"), 2)
        # 只讀站內資料:抓取只經過 getJson 一處,每個呼叫的網址都以字面的 'data/ 開頭(M2 第 14 張起含月封存,
        # 月份另經 YYYY-MM 檢查)
        self.assertEqual(re.findall(r"win\.fetch\(([^,)]*)", js), ["url"])
        calls = re.findall(r"getJson\(([^)]*)\)", js)
        self.assertEqual(sorted(calls), sorted(["url", "'data/latest.json'", "'data/run-status.json'", "'data/archive/index.json'",
                                                "'data/archive/' + m + '.json'"]), calls)

    def test_index_is_noindex(self):
        html = (SITE / "index.html").read_text(encoding="utf-8")
        self.assertIn('name="robots" content="noindex"', html)


if __name__ == "__main__":
    unittest.main()


class DeployAlertJobTest(unittest.TestCase):
    """M3 第 11 張:部署告警的接線逐項改壞,檢查器都要抓到。"""

    def setUp(self):
        self.good = WORKFLOW.read_text(encoding="utf-8")

    def broken(self, old, new, expect):
        self.assertIn(old, self.good, f"測試前提不成立:找不到 {old!r}")
        found = violations(self.good.replace(old, new, 1))
        self.assertTrue(any(expect in f for f in found), f"應偵測到「{expect}」,實際 {found}")

    def test_the_job_and_its_conditions(self):
        self.broken("  alert:\n", "  alarm:\n", "找不到名為 alert 的 job")
        self.broken("    needs: [deploy, verify]", "    needs: [deploy]", "alert 必須 needs: [deploy, verify]")
        self.broken("    if: always() && github.ref == 'refs/heads/main'", "    if: failure() && github.ref == 'refs/heads/main'",
                    "alert 必須是 if: always()")                              # 只在失敗時跑就關不了單
        self.broken("    if: always() && github.ref == 'refs/heads/main'", "    if: always()", "alert 必須是 if: always()")
        self.broken("    timeout-minutes: 5\n", "    timeout-minutes: 15\n", "alert 的逾時必須是 5 分鐘")

    def test_permissions_and_token(self):
        self.broken("      issues: write\n", "      issues: write\n      pages: write\n", "alert 的權限必須恰為")
        self.broken("      issues: write\n", "", "alert 的權限必須恰為")
        self.broken("        run: python3 -m collector.data_quality deploy",
                    "        env:\n          GH_TOKEN: ${{ github.token }}\n        run: python3 -m collector.data_quality deploy",
                    "alert 的 token 只能出現在")
        self.broken('deploy-quality "$STATE" "$DETAIL"', 'deploy-quality "${{ steps.state.outputs.state }}" "$DETAIL"',
                    "alert 的 run: 不得直接內插")

    def test_steps_and_inputs(self):
        self.broken("python3 -m collector.data_quality deploy", "true", "alert 缺少步驟:判定")
        self.broken("bash tools/alert_issue.sh deploy-quality", "bash tools/alert_issue.sh data-quality", "alert 缺少步驟:開關告警單")
        for name, source in ALERT_INPUTS.items():
            with self.subTest(name=name):
                self.broken(f"          {name}: ${{{{ {source} }}}}\n", "", f"以 env 傳入 {name}:")
        self.broken("DEPLOY_RESULT: ${{ needs.deploy.result }}", "DEPLOY_RESULT: ${{ needs.verify.result }}", "以 env 傳入 DEPLOY_RESULT")

    def test_the_decision_reaches_the_issue_step(self):
        self.broken("        id: state\n", "", "alert 的判定步驟必須是 id: state")
        self.broken('python3 -m collector.data_quality deploy >> "$GITHUB_OUTPUT"', "python3 -m collector.data_quality deploy",
                    "alert 的判定步驟必須是 id: state")
        self.broken("STATE: ${{ steps.state.outputs.state }}", "STATE: failing", "alert 的開單步驟必須取 steps.state.outputs.state")
        self.broken("DETAIL: ${{ steps.state.outputs.detail }}", "DETAIL: x", "alert 的開單步驟必須取 steps.state.outputs.detail")

    def test_the_verify_job_reports_the_outcome(self):
        self.broken("      live: ${{ steps.live.outputs.live }}\n", "", "verify 必須宣告輸出 live")
        self.broken("        id: live\n", "", "步驟代號 live 必須恰好標在 await-live 上")
        self.broken('--expected "$EXPECTED_GENERATED_AT"\n          --github-output "$GITHUB_OUTPUT"\n',
                    '--expected "$EXPECTED_GENERATED_AT"\n', "步驟代號 live 必須恰好標在 await-live 上")

    def test_the_alert_job_uses_no_secrets(self):
        self.broken("          GH_TOKEN: ${{ github.token }}", "          GH_TOKEN: ${{ secrets.SOME_PAT }}", "使用了機密")

