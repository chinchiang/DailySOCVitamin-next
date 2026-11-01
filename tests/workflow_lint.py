"""所有工作流程共用的衛生檢查(SPEC §10.2、INV-47、INV-49、INV-53)。

只用標準函式庫(INV-70):以文字比對檢查,不解析 YAML。這個模組不是測試(檔名不以 test 開頭,
unittest 不會收集它),由 test_workflow_hygiene.py 匯入。

檢查項目(每個工作流程檔):
  1. 每個 `uses:` 都以 40 位完整 SHA 固定(本機動作 ./ 除外);
  2. 頂層 `permissions: {}`,且每個 job 都明確宣告 `permissions:`(不得 write-all / read-all);
  3. 不得以 pull_request_target / workflow_run 觸發(它們在持有機密的環境執行外部程式);
  4. 每個 actions/checkout 都設 `persist-credentials: false`;
  5. 金鑰(INV-47):
     a. `${{ secrets.* }}` 只能出現在 `env:` 綁定,不得直接寫進 `run:`;
     b. 綁定只能在「步驟層級」的 env(縮排 >= 10),不得綁在 job 或 workflow 層級(縮小暴露面);
     c. 綁定到金鑰的環境變數,在 `run:` 中只允許:`[ -z / -n "$VAR" ]` 測試,或 `printf ... "$VAR" ... |`
        經標準輸入交給下一個指令;禁止 echo、當命令列參數、寫入 GITHUB_OUTPUT / GITHUB_ENV / 步驟摘要;
     d. 禁止 `set -x`、`bash -x`、`sh -x` 與除錯用的 ACTIONS_*_DEBUG(會把展開後的值印進日誌)。
"""
import re
from pathlib import Path

PINNED = re.compile(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}")
FORBIDDEN_TRIGGERS = ("pull_request_target", "workflow_run")
SECRET_BINDING = re.compile(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*):\s*\$\{\{\s*secrets\.[A-Za-z0-9_]+\s*\}\}\s*$")
STEP_ENV_MIN_INDENT = 10  # steps 縮排 6、`env:` 縮排 8、其下的變數縮排 10


def strip_comments(text: str) -> str:
    return "\n".join(re.sub(r"(^|\s)#.*$", r"\1", line) for line in text.splitlines())


def workflow_files(root: Path) -> list:
    return sorted((root / ".github" / "workflows").glob("*.y*ml"))


def jobs(body: str) -> dict:
    """job 代號 → 該 job 的文字(不含 job 標頭行)。"""
    m = re.search(r"^jobs:\s*\n", body, re.M)
    if not m:
        return {}
    out, name, buf = {}, None, []
    for line in body[m.end():].splitlines():
        if line and not line.startswith(" "):
            break
        h = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if h:
            if name:
                out[name] = "\n".join(buf)
            name, buf = h.group(1), []
        elif name:
            buf.append(line)
    if name:
        out[name] = "\n".join(buf)
    return out


def run_lines(body: str) -> list:
    """所有 `run:` 的指令行(含多行區塊)。"""
    lines, out, i = body.splitlines(), [], 0
    while i < len(lines):
        m = re.match(r"^(\s*)(?:- )?run:\s*(.*)$", lines[i])
        if not m:
            i += 1
            continue
        key_indent = len(lines[i]) - len(lines[i].lstrip()) + (2 if lines[i].lstrip().startswith("- ") else 0)
        rest = m.group(2).strip()
        if rest in ("|", "|-", "|+", ">", ">-", ">+"):
            i += 1
            while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > key_indent):
                if lines[i].strip():
                    out.append(lines[i].strip())
                i += 1
        else:
            if rest:
                out.append(rest)
            i += 1
    return out


def secret_env_names(body: str) -> set:
    return {m.group(2) for ln in body.splitlines() if (m := SECRET_BINDING.match(ln))}


def lint(text: str) -> list:
    """回傳違規描述清單;空清單代表通過。"""
    body = strip_comments(text)
    v = []

    # 1. 完整 SHA
    for ln in body.splitlines():
        um = re.search(r"\buses:\s*(\S+)", ln)
        if um:
            ref = um.group(1).strip("'\"")
            if ref.startswith("./"):
                continue
            if not PINNED.fullmatch(ref):
                v.append(f"動作未以完整 SHA 固定: {ref}")

    # 2. 權限
    if not re.search(r"^permissions:\s*\{\}\s*$", body, re.M):
        v.append("頂層缺少 permissions: {}(預設權限必須為空)")
    if re.search(r"\b(?:write-all|read-all)\b", body):
        v.append("不得使用 write-all / read-all")
    for name, block in jobs(body).items():
        if not re.search(r"^    permissions:", block, re.M):
            v.append(f"job {name} 未明確宣告 permissions")

    # 3. 觸發
    for t in FORBIDDEN_TRIGGERS:
        if re.search(rf"(?m)^\s*{t}\s*:|\b{t}\b", body):
            v.append(f"不得以 {t} 觸發")

    # 4. checkout
    for m in re.finditer(r"actions/checkout@\S+", body):
        window = body[m.end(): m.end() + 200].split("\n      - ")[0]
        if "persist-credentials: false" not in window:
            v.append("checkout 未設定 persist-credentials: false")

    # 5. 金鑰
    runs = run_lines(body)
    for ln in runs:
        if re.search(r"\$\{\{\s*secrets\.", ln):
            v.append("金鑰直接寫在 run: 中(必須經 env: 綁定)")
        # 涵蓋 set -x、set -ex、set -euxo pipefail、bash -x、sh -xe 等寫法
        if re.search(r"(?:^|[\s;&|])(?:set|(?:ba)?sh)\s+-[A-Za-z]*x[A-Za-z]*\b", ln):
            v.append("run: 中啟用了 shell 追蹤 (-x),會把展開後的值印進日誌")
    if re.search(r"\bACTIONS_(?:STEP|RUNNER)_DEBUG\b", body):
        v.append("不得啟用 ACTIONS_*_DEBUG")
    for ln in body.splitlines():
        m = SECRET_BINDING.match(ln)
        if m and len(m.group(1)) < STEP_ENV_MIN_INDENT:
            v.append(f"金鑰 {m.group(2)} 綁在 job 或 workflow 層級;只能綁在步驟層級的 env")
    for name in sorted(secret_env_names(body)):
        ref = re.compile(r"\$\{?" + re.escape(name) + r"\}?\b")
        test_ok = re.compile(r"\[\s+-[zn]\s+\"?\$\{?" + re.escape(name) + r"\}?\"?\s+\]")
        for ln in runs:
            if not ref.search(ln):
                continue
            if test_ok.search(ln):
                continue
            if ln.lstrip().startswith(("printf", "if printf")) and "|" in ln:
                # 金鑰只能出現在第一個 | 之前(由 printf 經標準輸入交給下一個指令);
                # 管線右邊再出現就是被當成命令列參數,會出現在程序清單與日誌。
                if not ref.search(ln.split("|", 1)[1]):
                    continue
            v.append(f"金鑰變數 {name} 的用法不被允許(只能 [ -z/-n ] 測試,或 printf 後以 | 交給標準輸入): {ln[:60]}")
    return v
