"""提交前的封存下限保護(M3 第 04 張;M2 報告 L2-11;SPEC §7.4 提交 job)。

提交 job 先刪掉整個 `docs/data/archive/` 再下載本輪產物,收集端依保留天數刪掉的月份才會跟著提交。
反過來,產物若少了封存目錄或少了月份(上傳路徑出錯、收集端的錯誤),缺的月份也會被當成「刪除」提交並自動合併;
資料 PR 的驗證只查索引與月份檔彼此一致,兩邊一起少就查不出來。

這裡在提交前比對:**main 上尚未到期的月份,本輪產物都要有**。到期的判準與收集端相同(`archive.expired_months`),
時間取本輪 `latest.json` 的 `generatedAt`(收集端判到期用的就是它),不看提交當下的時鐘。只檢查月份,不檢查筆數
(個資清理與重判會正常地讓筆數變少;擁有者 2026-11-24 裁示)。

不解析外部 feed、不寫檔;基準以 `git show HEAD:…` 讀(工作目錄已被產物蓋過)。
結束碼:0 通過(或 main 上還沒有封存);1 缺月份,或基準、本輪時間讀不出來(不得當成沒有封存而放行)。
測試:tests/test_commit_guard.py。執行:python -m collector.commit_guard
"""
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from collector import archive, public_gate

ROOT = Path(__file__).resolve().parents[1]
INDEX_IN_REPO = f"docs/{archive.INDEX_PATH}"
_MONTH = re.compile(public_gate.MONTH_PATTERN, re.ASCII)
_MONTH_FILE = re.compile(rf"({public_gate.MONTH_PATTERN})\.json", re.ASCII)


class GuardError(Exception):
    """基準或本輪資料讀不出來:無法判定,一律擋下。"""


def missing_months(base_months, new_months, now):
    """main 上尚未到期、但本輪產物沒有的月份(由舊到新)。"""
    expected = set(base_months) - set(archive.expired_months(base_months, now))
    return sorted(expected - set(new_months))


def index_months(text):
    """`archive/index.json` 的內容 → 月份清單。格式不對就丟 `GuardError`。"""
    try:
        rows = json.loads(text)["months"]
        months = [row["month"] for row in rows]
    except (ValueError, TypeError, KeyError) as exc:
        raise GuardError(f"main 上的封存索引無法解析({type(exc).__name__})") from None
    if not all(isinstance(m, str) and _MONTH.fullmatch(m) for m in months):
        raise GuardError("main 上的封存索引含有不是月份的值")
    return months


def read_base(root):
    """main 上的封存索引內容;還沒有這個檔時回傳 None。其他失敗(不是儲存庫、git 壞了)丟 `GuardError`。"""
    def git(*args):
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8")

    if git("rev-parse", "--verify", "--quiet", "HEAD").returncode != 0:
        raise GuardError("讀不到 HEAD(不是 git 儲存庫,或還沒有任何提交)")
    listed = git("ls-tree", "--name-only", "HEAD", "--", INDEX_IN_REPO)
    if listed.returncode != 0:
        raise GuardError("git ls-tree 失敗,無法確認 main 上有沒有封存索引")
    if not listed.stdout.strip():
        return None
    shown = git("show", f"HEAD:{INDEX_IN_REPO}")
    if shown.returncode != 0:
        raise GuardError("git show 失敗,讀不出 main 上的封存索引")
    return shown.stdout


def _round_time(root):
    try:
        stamp = json.loads((root / "docs" / "data" / "latest.json").read_text(encoding="utf-8"))["generatedAt"]
        now = datetime.fromisoformat(stamp)
    except (OSError, ValueError, TypeError, KeyError):
        raise GuardError("讀不出本輪 latest.json 的 generatedAt,無法判定哪些月份到期") from None
    if now.tzinfo is None:
        raise GuardError("本輪 latest.json 的 generatedAt 不帶時區,無法判定哪些月份到期")
    return now


def _present_months(root):
    folder = root / "docs" / archive.ARCHIVE_DIR
    names = (path.name for path in folder.iterdir()) if folder.is_dir() else ()
    return [m.group(1) for m in map(_MONTH_FILE.fullmatch, names) if m]


def main(*, root=ROOT, stdout=sys.stdout, base=read_base):
    root = Path(root)
    try:
        text = base(root)
        if text is None:
            print("封存下限保護:main 上還沒有封存,略過", file=stdout)
            return 0
        missing = missing_months(index_months(text), _present_months(root), _round_time(root))
    except GuardError as exc:
        print(f"::error title=封存下限保護::{exc};不提交", file=stdout)
        return 1
    if missing:
        print("::error title=封存下限保護::本輪產物缺少 main 上尚未到期的封存月份:" + "、".join(missing)
              + ";不提交(產物保留 7 天)", file=stdout)
        return 1
    print("封存下限保護:通過", file=stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
