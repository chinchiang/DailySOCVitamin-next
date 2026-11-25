"""收集 job 的入口(第 23 張;SPEC §7.4、§10.1;只用標準函式庫,不寫檔)。

    python3 -m collector.collect_job

跑一輪主流程(`collector.pipeline`)→ 依結束碼決定 → 對寫出的 `docs/` 跑公開守門,並以 GitHub 工作流程指令
(`::warning` / `::error`)標示結果。工作流程據本程式的結束碼決定要不要上傳資料(守門通過才上傳)。

| 主流程結束碼 | 意義 | 本程式 |
|---|---|---|
| 0 | 寫出完成(來源失敗由 `criticalErrors` 反映) | 跑守門 |
| 1 | 有項目因遮蔽失敗被丟棄,其餘照常寫出 | `::warning`,照樣跑守門 |
| 2 | 私有輸入缺失或損毀,或歷史檔損毀(INV-29),整輪中止,未寫任何檔案 | `::error`,不跑守門,結束碼 2 |
| 其他 | 非預期 | `::error`,不跑守門,原樣傳回 |

守門失敗時每一項一行 `::error`(只有檢查編號與路徑,§10.1 的輸出紀律),結束碼 1。
"""
import sys
from pathlib import Path

from collector import pipeline, public_gate

ROOT = Path(__file__).resolve().parents[1]


_ESCAPES = str.maketrans({"%": "%25", "\r": "%0D", "\n": "%0A"})


def _escape(message):
    """工作流程指令的訊息:% 與換行要跳脫,否則被截斷或被當成另一道指令。"""
    return str(message).translate(_ESCAPES)


def _command(kind, title, message, stdout):
    print(f"::{kind} title={title}::{_escape(message)}", file=stdout)


def main(*, run=pipeline.main, gate=public_gate.check_public_tree, root=ROOT, stdout=sys.stdout, stderr=sys.stderr):
    root = Path(root)
    code = run([], root=root, stdout=stdout, stderr=stderr)
    if code == 1:
        _command("warning", "遮蔽丟棄", "有項目因遮蔽失敗被丟棄,其餘照常寫出(筆數見上方日誌)", stdout)
    elif code == 2:
        _command("error", "收集中止", "私有輸入、監控名單或歷史檔缺失、損毀,整輪中止,未寫任何檔案(原因見上方日誌)", stdout)
        return 2
    elif code != 0:
        _command("error", "收集失敗", f"主流程以非預期的結束碼 {code} 結束,不跑守門", stdout)
        return code
    findings = gate(root / "docs", [root / d for d in public_gate.PRIVATE_DIRS])
    for finding in findings:
        _command("error", "公開守門失敗", finding, stdout)
    if findings:
        return 1
    print("公開守門:通過", file=stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
