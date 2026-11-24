"""提交前的封存下限保護(M3 第 04 張;M2 報告 L2-11;SPEC §7.4 提交 job)。

提交 job 先刪掉整個 `docs/data/archive/` 再下載本輪產物,收集端依保留天數刪掉的月份才會跟著提交。
反過來,產物若少了封存目錄或少了月份(上傳路徑出錯、收集端的錯誤),缺的月份也會被當成「刪除」提交並自動合併;
資料 PR 的驗證只查索引與月份檔彼此一致,兩邊一起少就查不出來。

這裡在提交前比對:**main 上尚未到期的月份檔,本輪產物都要有**。到期的判準與收集端相同(`archive.expired_months`),
時間取本輪 `latest.json` 的 `generatedAt`(收集端判到期用的就是它),不看提交當下的時鐘。只檢查月份,不檢查筆數
(個資清理與重判會正常地讓筆數變少;擁有者 2026-11-24 裁示)。

不解析外部 feed、不寫檔;基準是 HEAD 上的月份檔(`git ls-tree`;工作目錄已被產物蓋過)。
結束碼:0 通過(或 main 上還沒有封存);1 缺月份,或基準、本輪時間讀不出來(無法判定時一律擋下)。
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
_MONTH_FILE = re.compile(rf"({public_gate.MONTH_PATTERN})\.json", re.ASCII)


class GuardError(Exception):
    """基準或本輪資料讀不出來:無法判定,一律擋下。"""


def missing_months(base_months, new_months, now):
    """main 上尚未到期、但本輪產物沒有的月份(由舊到新)。"""
    expected = set(base_months) - set(archive.expired_months(base_months, now))
    return sorted(expected - set(new_months))


def base_months(root, *, run=subprocess.run):
    """main(HEAD)上現有的封存月份檔。沒有任何月份檔時回傳空清單;讀不了(不是儲存庫、git 失敗)丟 `GuardError`。

    基準是**月份檔本身**,不是索引:索引若與檔案不一致(人工編輯、衝突解壞),收集端下一輪會自己重建,
    以索引為基準反而會把每一輪都擋下。"""
    def git(*args):
        return run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8")

    if git("rev-parse", "--verify", "--quiet", "HEAD").returncode != 0:
        raise GuardError("讀不到 HEAD(不是 git 儲存庫,或還沒有任何提交)")
    listed = git("ls-tree", "--name-only", "HEAD", f"docs/{archive.ARCHIVE_DIR}/")
    if listed.returncode != 0:
        raise GuardError("git ls-tree 失敗,無法確認 main 上有哪些封存月份")
    names = (line.rsplit("/", 1)[-1] for line in listed.stdout.splitlines())
    return [m.group(1) for m in map(_MONTH_FILE.fullmatch, names) if m]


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


def main(*, root=ROOT, stdout=sys.stdout, base=base_months):
    root = Path(root)
    try:
        months = base(root)
        if not months:
            print("封存下限保護:main 上還沒有封存,略過", file=stdout)
            return 0
        missing = missing_months(months, _present_months(root), _round_time(root))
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
