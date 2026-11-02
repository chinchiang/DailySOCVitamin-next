"""回放差異工具(SPEC §6.13、決議 V-2;AC-C02 的最小版;只用標準函式庫)。

同一批固定輸入分別跑舊(基準)、新兩版判定層,逐項列出判定欄位的差異。
一「筆」差異＝一個至少有一個判定欄位不同的項目(與 §13.11 的「258 筆」同義);細節逐欄位列出。
以封存為輸入的完整回放屬 M2(`AC-C02` 完整版);`transitionStatus` 與 KPI 鍵屬 M2(§6.8、§6.9)。

用法(在要比對的程式碼樹根目錄執行):
    python3 -B -m collector.replay --base-ref origin/main      # 舊版取自 git 參照
    python3 -B -m collector.replay --base-root /path/to/old    # 舊版是一個含 collector/ 的目錄
    [--inputs 固定輸入.json]   # 預設 tests/fixtures/replay_inputs.json

輸出第一行固定是 `回放差異筆數:N`(拉取請求說明內文要附同一行,持續整合核對 AC-C09),其後每個有差異的項目一行。
結束碼: 0 完成(差異筆數不影響結束碼); 2 用法錯誤或基準參照不存在; 3 任一版無法執行(例如基準分支還沒有 judge_chain)。
"""

import argparse
import io
import json
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

# 在「一版程式碼樹」裡跑固定輸入的子程序。獨立程序、隔離模式(-I):該版的 `collector` 才不會被這個程序自己的
# `collector` 蓋掉;舊版可能根本沒有 `replay.py`,所以驅動程式碼放在這裡,只靠該版的 `judge_chain.judge_batch`。
_DRIVER = """
import json, sys
root, inputs_path = sys.argv[1], sys.argv[2]
sys.path.insert(0, root)
try:
    from collector import judge_chain
    batch = judge_chain.judge_batch
except (ImportError, AttributeError) as exc:
    print(json.dumps({"unavailable": "沒有可用的 collector.judge_chain.judge_batch(%s: %s)" % (type(exc).__name__, exc)}))
    sys.exit(0)
with open(inputs_path, encoding="utf-8") as f:
    inputs = json.load(f)
print(json.dumps({"items": batch(inputs)}, ensure_ascii=False, default=str))
"""
RUN_TIMEOUT_SECONDS = 120


def judge_tree(root, inputs_path):
    """在程式碼樹 `root` 裡判定固定輸入。回傳 `{"items": {id: 項目}}`,或 `{"unavailable": 原因}`。"""
    done = subprocess.run([sys.executable, "-I", "-B", "-c", _DRIVER, str(root), str(inputs_path)],
                          capture_output=True, text=True, encoding="utf-8", timeout=RUN_TIMEOUT_SECONDS)
    if done.returncode != 0:
        last = done.stderr.strip().splitlines()[-1:] or ["(無錯誤訊息)"]
        return {"unavailable": f"判定執行失敗:{last[0]}"}
    return json.loads(done.stdout)


def replay(inputs_path, base_root, head_root):
    """同一批固定輸入分別在舊(`base_root`)、新(`head_root`)兩版跑,回傳 `{"count", "diffs"}`。

    任一版無法執行(例如基準分支還沒有 `judge_chain`)就回傳 `{"unavailable": {"base"/"head": 原因}}`,不崩潰。"""
    base, head = judge_tree(base_root, inputs_path), judge_tree(head_root, inputs_path)
    unavailable = {side: result["unavailable"] for side, result in (("base", base), ("head", head)) if "unavailable" in result}
    if unavailable:
        return {"unavailable": unavailable}
    diffs = diff_items(base["items"], head["items"])
    return {"count": len(diffs), "diffs": diffs}


# 判定層輸出、要逐項比對的欄位(票與 §6.13);`assessment` 下的每個鍵都比(含日後新增的鍵)
REPLAY_FIELDS = ("priority", "priorityRule", "admiralty", "confidence", "action", "owner", "sla")
ASSESSMENT = "assessment"

# 判定層另外寫入、但**不**逐項比對的欄位,及理由。判定層新增輸出欄位時,必須納入 REPLAY_FIELDS 或在這裡寫明理由
# (tests/test_replay.py 的 FieldCoverageTest 會檢查)。
# 寫成「欄位, 理由」的成對資料(只是列出欄位名稱,不是對項目的寫入;確認欄位寫入掃描只放行規則表的字典字面值)。
NOT_REPLAYED = dict([
    ("admiraltyBasis", "評鑑的說明文字;評鑑結果變動會反映在 admiralty、confidence"),
    ("tags", "標籤是判定的中間量;變動的影響會反映在 priority、priorityRule、action"),
    ("matchedCompanies", "監控名單歸屬的中間量;影響會反映在 priority、action"),
    ("sectors", "產業別的中間量;影響會反映在 assessment.twLevel"),
    ("claimGroup", "宣稱集團的中間量;影響會反映在 priorityRule"),
    ("claimStatus", "宣稱狀態的中間量;影響會反映在 priorityRule"),
    ("unverifiedClaim", "未核實宣稱的中間量;影響會反映在 priorityRule"),
    ("independentConfirmation", "確認清單套用結果的中間量;影響會反映在 admiralty、priorityRule"),
    ("confirmationSources", "含確認證據網址等私有內容(INV-52),不放進會貼到拉取請求的報告"),
    ("confirmationRetractions", "含撤回稽核狀態等私有內容(INV-52),不放進會貼到拉取請求的報告"),
])


def replay_fields(item):
    """項目 → 要比對的欄位 `{欄位: 值}`;`assessment.*` 攤平成 `assessment.<鍵>`。"""
    fields = {name: item.get(name) for name in REPLAY_FIELDS}
    assessed = item.get(ASSESSMENT)
    if isinstance(assessed, dict):
        for key, value in assessed.items():
            fields[f"{ASSESSMENT}.{key}"] = value
    return fields


def diff_items(before, after):
    """`{id: 判定後項目}` 兩邊比對 → `[{"id", "changes": {欄位: [舊, 新]}}]`,依 id 排序;沒有差異的項目不列。

    只在一邊出現的項目以欄位 `(項目)` 標示 `["有", "無"]` 或 `["無", "有"]`。"""
    out = []
    for item_id in sorted(set(before) | set(after)):
        if item_id not in after:
            out.append({"id": item_id, "changes": {"(項目)": ["有", "無"]}})
        elif item_id not in before:
            out.append({"id": item_id, "changes": {"(項目)": ["無", "有"]}})
        else:
            old, new = replay_fields(before[item_id]), replay_fields(after[item_id])
            changes = {name: [old.get(name), new.get(name)] for name in {**old, **new} if old.get(name) != new.get(name)}
            if changes:
                out.append({"id": item_id, "changes": changes})
    return out


def _show(value):
    return "(無)" if value is None else str(value)


def format_report(result):
    """`replay()` 的結果 → 報告文字。第一行固定是 `回放差異筆數:N`(無法比對時 N 寫成「無法比對」)。"""
    if "unavailable" in result:
        names = {"base": "基準版", "head": "新版"}
        lines = ["回放差異筆數:無法比對"]
        lines += [f"- {names[side]}:{reason}" for side, reason in sorted(result["unavailable"].items())]
        return "\n".join(lines) + "\n"
    lines = [f"回放差異筆數:{result['count']}"]
    for entry in result["diffs"]:
        parts = [f"{field} {_show(old)} → {_show(new)}" for field, (old, new) in sorted(entry["changes"].items())]
        lines.append(f"- {entry['id']}: " + "; ".join(parts))
    return "\n".join(lines) + "\n"


class RefError(Exception):
    """基準參照不存在。必須明確失敗,不能默默當成「沒有差異」。"""


def export_ref(repo, ref, dest):
    """把 git 參照 `ref` 的 `collector/` 展開到 `dest`。該參照沒有 `collector/` 時回傳空目錄(之後會判為無法比對)。"""
    found = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
                           capture_output=True, text=True)
    if found.returncode != 0:
        raise RefError(f"基準參照 {ref!r} 不存在(持續整合要先 fetch,或檢查名稱)")
    archive = subprocess.run(["git", "-C", str(repo), "archive", "--format=tar", ref, "collector"], capture_output=True)
    if archive.returncode == 0:
        with tarfile.TarFile(fileobj=io.BytesIO(archive.stdout)) as tar:   # 只讀取:展開基準版的檔案
            tar.extractall(dest, filter="data")
    return Path(dest)


def main(argv=None):
    head_default = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(prog="python -m collector.replay", description="回放差異工具(舊、新兩版判定層)")
    parser.add_argument("--inputs", help="固定輸入 JSON(預設 tests/fixtures/replay_inputs.json)")
    parser.add_argument("--head-root", default=str(head_default), help="新版程式碼樹(預設 本檔所在的程式碼樹)")
    base = parser.add_mutually_exclusive_group(required=True)
    base.add_argument("--base-root", help="舊版:含 collector/ 的目錄")
    base.add_argument("--base-ref", help="舊版:git 參照(例如 origin/main)")
    args = parser.parse_args(argv)

    head_root = Path(args.head_root)
    inputs = args.inputs or str(head_root / "tests" / "fixtures" / "replay_inputs.json")
    with tempfile.TemporaryDirectory() as tmp:
        if args.base_ref:
            try:
                base_root = export_ref(head_root, args.base_ref, tmp)
            except RefError as exc:
                print(str(exc), file=sys.stderr)
                return 2
        else:
            base_root = Path(args.base_root)
        result = replay(inputs, base_root, head_root)
    sys.stdout.write(format_report(result))
    return 3 if "unavailable" in result else 0


if __name__ == "__main__":
    sys.exit(main())
