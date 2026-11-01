"""所有工作流程的衛生檢查(SPEC §10.2、INV-47、INV-49)。規則定義見 workflow_lint.py。

兩部分:
  1. 真正的工作流程檔必須通過(CI 把關的就是這一項);
  2. 每一項規則都有「把正確範本改壞一處,必須被抓到」的案例,以及「合法寫法不得誤報」的案例。
"""
import unittest
from pathlib import Path

import workflow_lint as wl

ROOT = Path(__file__).resolve().parents[1]

SHA = "0123456789abcdef0123456789abcdef01234567"

# 一個符合全部規則、且用到金鑰的最小範本(以合法的方式)
GOOD = f"""name: sample
on:
  push:
    branches: [main]
permissions: {{}}
jobs:
  ping:
    runs-on: ubuntu-latest
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@{SHA} # v1
        with:
          persist-credentials: false
      - name: Ping
        env:
          PING_URL: ${{{{ secrets.PING_URL }}}}
        run: |
          if [ -z "$PING_URL" ]; then
            echo "未設定,略過"
            exit 0
          fi
          if printf 'url = "%s"\\n' "$PING_URL" | curl -fsS -K -; then
            echo "已送出"
          fi
"""


class RealWorkflowsTest(unittest.TestCase):
    def test_at_least_one_workflow_exists(self):
        self.assertTrue(wl.workflow_files(ROOT), "找不到任何工作流程檔,檢查會空轉")

    def test_every_real_workflow_passes(self):
        for f in wl.workflow_files(ROOT):
            with self.subTest(workflow=f.name):
                self.assertEqual([], wl.lint(f.read_text(encoding="utf-8")))

    def test_dependabot_covers_actions(self):
        self.assertTrue((ROOT / ".github" / "dependabot.yml").is_file())


class SampleTest(unittest.TestCase):
    def test_good_sample_passes(self):
        self.assertEqual([], wl.lint(GOOD))

    def test_secret_names_are_found(self):
        self.assertEqual({"PING_URL"}, wl.secret_env_names(GOOD))

    def test_run_lines_include_multiline_blocks(self):
        self.assertTrue(any("printf" in x for x in wl.run_lines(GOOD)))


class CaughtTest(unittest.TestCase):
    def mutate(self, old: str, new: str) -> str:
        self.assertIn(old, GOOD, f"測試前提不成立:找不到 {old!r}")
        return GOOD.replace(old, new, 1)

    def assertCaught(self, text: str, keyword: str):
        found = wl.lint(text)
        self.assertTrue(any(keyword in x for x in found), f"應偵測到「{keyword}」,實際 {found}")

    # ---- 完整 SHA ----
    def test_action_pinned_by_tag(self):
        self.assertCaught(self.mutate(f"actions/checkout@{SHA}", "actions/checkout@v7"), "完整 SHA")

    def test_action_pinned_by_branch(self):
        self.assertCaught(self.mutate(f"actions/checkout@{SHA}", "actions/checkout@main"), "完整 SHA")

    def test_action_pinned_by_short_sha(self):
        self.assertCaught(self.mutate(f"actions/checkout@{SHA}", "actions/checkout@0123456"), "完整 SHA")

    def test_action_pinned_by_uppercase_sha_is_rejected(self):
        self.assertCaught(self.mutate(f"actions/checkout@{SHA}", f"actions/checkout@{SHA.upper()}"), "完整 SHA")

    def test_local_action_is_allowed(self):
        # 本機動作(./)不需要 SHA;放在 checkout 之前,不干擾 checkout 與它的 with:
        self.assertEqual([], wl.lint(self.mutate("      - uses: actions/checkout@",
                                                 "      - uses: ./.github/actions/x\n      - uses: actions/checkout@")))

    # ---- 權限 ----
    def test_missing_top_level_permissions(self):
        self.assertCaught(self.mutate("permissions: {}\n", ""), "permissions: {}")

    def test_top_level_not_empty(self):
        self.assertCaught(self.mutate("permissions: {}\n", "permissions:\n  contents: read\n"), "permissions: {}")

    def test_job_without_permissions(self):
        self.assertCaught(self.mutate("    permissions:\n      contents: read\n", ""), "未明確宣告 permissions")

    def test_write_all(self):
        self.assertCaught(self.mutate("    permissions:\n      contents: read\n", "    permissions: write-all\n"),
                          "write-all")

    # ---- 觸發 ----
    def test_pull_request_target(self):
        self.assertCaught(self.mutate("on:\n  push:\n", "on:\n  pull_request_target:\n  push:\n"), "pull_request_target")

    def test_workflow_run(self):
        self.assertCaught(self.mutate("on:\n  push:\n", "on:\n  workflow_run:\n  push:\n"), "workflow_run")

    # ---- checkout ----
    def test_checkout_persists_credentials(self):
        self.assertCaught(self.mutate("          persist-credentials: false\n", ""), "persist-credentials")

    # ---- 金鑰(INV-47) ----
    def test_secret_directly_in_run(self):
        self.assertCaught(self.mutate('          if [ -z "$PING_URL" ]; then\n',
                                      '          curl ${{ secrets.PING_URL }}\n          if [ -z "$PING_URL" ]; then\n'),
                          "直接寫在 run")

    def test_secret_bound_at_job_level(self):
        t = self.mutate("    permissions:\n      contents: read\n",
                        "    permissions:\n      contents: read\n    env:\n      JOB_SECRET: ${{ secrets.X }}\n")
        self.assertCaught(t, "job 或 workflow 層級")

    def test_secret_bound_at_workflow_level(self):
        t = self.mutate("permissions: {}\n", "permissions: {}\nenv:\n  WF_SECRET: ${{ secrets.X }}\n")
        self.assertCaught(t, "job 或 workflow 層級")

    def test_secret_echoed(self):
        self.assertCaught(self.mutate('echo "已送出"', 'echo "url=$PING_URL"'), "用法不被允許")

    def test_secret_in_command_line_argument(self):
        self.assertCaught(self.mutate("curl -fsS -K -", 'curl -fsS "$PING_URL"'), "用法不被允許")

    def test_secret_only_allowed_before_the_pipe(self):
        # 左邊的 printf 是合法的,右邊再用一次就是命令列參數
        self.assertCaught(self.mutate("| curl -fsS -K -; then", '| curl -fsS "${PING_URL}"; then'), "用法不被允許")

    def test_printf_without_pipe_is_not_allowed(self):
        self.assertCaught(self.mutate("""printf 'url = "%s"\\n' "$PING_URL" | curl -fsS -K -""",
                                      """printf 'url = "%s"\\n' "$PING_URL" """), "用法不被允許")

    def test_secret_written_to_github_output(self):
        self.assertCaught(self.mutate('echo "已送出"', 'echo "u=${PING_URL}" >> "$GITHUB_OUTPUT"'), "用法不被允許")

    def test_secret_in_step_summary(self):
        self.assertCaught(self.mutate('echo "已送出"', 'printf "%s" "$PING_URL" >> "$GITHUB_STEP_SUMMARY"'),
                          "用法不被允許")

    def test_shell_trace_enabled(self):
        self.assertCaught(self.mutate('          if [ -z "$PING_URL" ]; then\n',
                                      '          set -x\n          if [ -z "$PING_URL" ]; then\n'), "shell 追蹤")

    def test_shell_trace_hidden_in_combined_flags(self):
        for flags in ("set -ex", "set -euxo pipefail", "set -xe", "sh -xe ./a.sh"):
            with self.subTest(flags=flags):
                self.assertCaught(self.mutate('          if [ -z "$PING_URL" ]; then\n',
                                              f'          {flags}\n          if [ -z "$PING_URL" ]; then\n'),
                                  "shell 追蹤")

    def test_set_without_trace_flag_is_allowed(self):
        for flags in ("set -eu", "set -o pipefail", "set -euo pipefail"):
            with self.subTest(flags=flags):
                self.assertEqual([], wl.lint(self.mutate('          if [ -z "$PING_URL" ]; then\n',
                                                         f'          {flags}\n          if [ -z "$PING_URL" ]; then\n')))

    def test_bash_dash_x(self):
        self.assertCaught(self.mutate('          if [ -z "$PING_URL" ]; then\n',
                                      '          bash -x ./run.sh\n          if [ -z "$PING_URL" ]; then\n'), "shell 追蹤")

    def test_debug_variables(self):
        self.assertCaught(self.mutate("permissions: {}\n", "permissions: {}\nenv:\n  ACTIONS_STEP_DEBUG: true\n"),
                          "ACTIONS_")

    # ---- 不得誤報 ----
    def test_secret_text_in_comment_is_not_a_violation(self):
        self.assertEqual([], wl.lint(self.mutate("      - name: Ping\n",
                                                 "      # 這裡不使用 ${{ secrets.X }} 與 set -x\n      - name: Ping\n")))

    def test_unrelated_echo_is_not_a_violation(self):
        self.assertEqual([], wl.lint(self.mutate('echo "已送出"', 'echo "完成"')))

    def test_variable_with_similar_prefix_is_not_confused(self):
        t = self.mutate('echo "未設定,略過"', 'echo "$PING_URL_NAME"')
        self.assertEqual([], wl.lint(t))


if __name__ == "__main__":
    unittest.main()
