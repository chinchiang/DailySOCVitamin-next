#!/usr/bin/env python3
"""變異驗證執行器:對一個檔案逐一套用「變異」,看測試是否變紅(殺死)。只用標準函式庫。

用法:
    python3 -B tools/mutrun.py <被變異檔> <測試模組,逗號分隔> <規格.json>
    例: python3 -B tools/mutrun.py collector/confirmations.py tests.test_rules_golden,tests.test_confirmations spec.json

規格是 `[名稱, 原字串, 新字串]` 的清單;每個原字串必須在被變異檔裡剛好出現一次。
流程: 預檢原字串 → 確認基線通過 → 逐一變異並跑指定測試模組 → 最後還原檔案並印出結果。
    殺死 N 存活 N
    存活: <名稱>        ← 每個存活的變異各一行

怎麼解讀:
  - 存活 = 測試抓不到。先分類:真缺口就補測試;等價變異(例如被前面規則先收走的多餘子條件)就刪多餘程式或重構,
    然後**整批**重跑。
  - 結束碼 2、印出「錨點須剛好出現一次 <名稱>:出現 N 次」:預檢沒過,整批沒跑、檔案沒動。0 次多半是重構後寫法變了;
    多次就把原字串加長到唯一。改寫規格後重跑。
  - 只跑新測試模組時存活的變異,先加上既有的測試模組重跑,確認是被既有測試覆蓋的,再判定是否為缺口。

使用坑(都踩過):
  - 同時只能跑一批。兩個同時改同一批檔案,基線會失敗;被中途終止就先用測試失敗訊息找出停在變異狀態的檔案,
    `git checkout -- <檔案>` 還原後再重跑。
  - 在背景跑時,直接把這個指令本身交給背景執行;**不要**在指令尾端加 `&`(外層一結束,子程序就被終止,
    檔案會停在變異狀態)。跑的期間不要提交或編輯被變異的檔案。
  - 不要用 `pkill -f`(樣式會比對到自己的 shell,殺掉自己)。找殘留程序用 `ps aux | grep "[m]utrun.py"`;
    注意自己這個指令的命令列若含 `mutrun.py` 字樣,也會被比對到,那不是殘留。
  - 正常結束與 Ctrl-C 會還原被變異檔;`kill -9` 不會。跑完用 `git status` 確認只剩你預期的改動。

副作用:執行測試的子程序把 `tests/` 放在 `PYTHONPATH` 最前面(比照 `unittest discover -s tests`,原有值接在後面),
所以 `tests/` 裡與其他模組同名者會先被匯入。每次執行前會清掉 `__pycache__`,並把 `docs/data/latest.json` 還原成啟動時的內容、刪除 `docs/` 下未追蹤的檔案
(測試可能會重產它們)。備份放在系統暫存目錄,重開機後消失,無妨。
"""
import atexit
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

if len(sys.argv) != 4:
    sys.exit(__doc__)

target, mods, specf = sys.argv[1], sys.argv[2].split(","), sys.argv[3]
orig = open(target, encoding="utf-8").read()
atexit.register(lambda: open(target, "w", encoding="utf-8").write(orig))

LATEST = "docs/data/latest.json"
backup_dir = tempfile.mkdtemp(prefix="mutbak-")
atexit.register(shutil.rmtree, backup_dir, True)
backup = os.path.join(backup_dir, "latest.json")
shutil.copy(LATEST, backup)


def clean():
    for d in glob.glob("**/__pycache__", recursive=True):
        shutil.rmtree(d, ignore_errors=True)
    shutil.copy(backup, LATEST)
    untracked = subprocess.run(["git", "ls-files", "--others", "--exclude-standard", "docs"],
                               capture_output=True, text=True).stdout.split()
    for f in untracked:
        os.remove(f)


# 比照 `unittest discover -s tests`:把 tests/ 放進匯入路徑,測試檔才能用裸名稱匯入同目錄的模組;原有的 PYTHONPATH 接在後面
TEST_ENV = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in ("tests", os.environ.get("PYTHONPATH")) if p)}


def run():
    clean()
    return subprocess.run([sys.executable, "-B", "-m", "unittest", *mods], capture_output=True, text=True,
                          env=TEST_ENV).returncode


spec = json.load(open(specf, encoding="utf-8"))
# 預檢:每個原字串必須剛好出現一次。0 次是寫法變了,多次會默默變異到第一處(測錯地方);不符就整批不跑、不動檔案
bad = [(name, orig.count(old)) for name, old, _ in spec if orig.count(old) != 1]
if bad:
    for name, n in bad:
        print(f"錨點須剛好出現一次 {name}:出現 {n} 次")
    print(f"{len(bad)} 個變異的原字串不是剛好出現一次,整批未執行;改寫規格(加長原字串使其唯一)後重跑")
    sys.exit(2)
open(target, "w", encoding="utf-8").write(orig)
assert run() == 0, "基線未通過"
killed = surv = 0
survivors = []
for name, old, new in spec:
    open(target, "w", encoding="utf-8").write(orig.replace(old, new, 1))
    if run() != 0:
        killed += 1
    else:
        surv += 1
        survivors.append(name)
open(target, "w", encoding="utf-8").write(orig)
clean()
print(f"殺死 {killed} 存活 {surv}")
for name in survivors:
    print("存活:", name)
