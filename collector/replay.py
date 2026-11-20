"""回放差異工具(SPEC §6.13、決議 V-2;AC-C02;只用標準函式庫)。

同一批輸入分別跑舊(基準)、新兩版判定層,逐項列出判定欄位的差異。
一「筆」差異＝一個至少有一個判定欄位不同的項目(與 §13.11 的「258 筆」同義);細節逐欄位列出。
兩種輸入:
- 固定輸入(預設;持續整合的說明內文檢查用這個):各版以 `judge_chain.judge_batch` 判定。
- 封存模式(`--archive`,M2 第 16 張):各版以 `rejudge.record` 重判月封存的每一筆,另比 `transitionStatus`
  (封存原判定 → 重判結果)與 KPI(30 天窗口結束在 `--now`,預設是封存裡最新的項目日期)。

用法(在要比對的程式碼樹根目錄執行):
    python3 -B -m collector.replay --base-ref origin/main      # 舊版取自 git 參照
    python3 -B -m collector.replay --base-root /path/to/old    # 舊版是一個含 collector/ 的目錄
    [--inputs 固定輸入.json]   # 預設 tests/fixtures/replay_inputs.json
    python3 -B -m collector.replay --archive docs/data/archive --base-ref origin/main [--watchlist 名單.json] [--now ISO 8601]

輸出第一行固定是 `回放差異筆數:N`(拉取請求說明內文要附同一行,持續整合核對 AC-C09),其後每個有差異的項目一行;
封存模式另有 `KPI 差異:M` 段落(不計入 N)。同一組輸入跑兩次,輸出位元組相同(§13.11 第 2 點)。
結束碼: 0 完成(差異筆數不影響結束碼); 2 用法錯誤、基準參照不存在或封存讀不了; 3 任一版無法執行(例如基準分支還沒有 judge_chain)。
"""

import argparse
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime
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

# 封存模式(M2 第 16 張):在「一版程式碼樹」裡逐筆以該版的 `rejudge.record` 重判封存紀錄,`transitionStatus` 以該版的
# `transition.status` 比較紀錄原判定與重判結果,KPI 以該版的 `events` 建事件、計數。確認清單與來源狀態一律為空,兩版吃同一份,
# 差異只來自判定規則與名單。`watchlist` 為 null 時用該版自己的名單。
# 這段程式碼在「另一版」的程式碼樹裡執行,必須自成一體:KPI 鍵的組法(同 `pipeline._kpi_keys`)與判定脈絡(同
# `judge_chain.judge_batch`)刻意寫在這裡,不呼叫新版才有的輔助函式。
_ARCHIVE_DRIVER = """
import json, sys
from datetime import datetime
root = sys.argv[1]
sys.path.insert(0, root)
try:
    from collector import confirmations, events, judge_chain, judgment, rejudge, transition
    from collector.source_ledger import Ledger
    from collector.watchlist import Watchlist
except (ImportError, AttributeError) as exc:
    print(json.dumps({"unavailable": "缺少封存回放需要的模組(%s: %s)" % (type(exc).__name__, exc)}))
    sys.exit(0)
payload = json.load(sys.stdin)                          # 輸入走標準輸入,不落地成檔案
wl = Watchlist(payload["watchlist"]) if payload["watchlist"] is not None else Watchlist.load()
ctx = judgment.JudgmentContext(wl, Ledger({}))
parsed = confirmations.parse_confirmations({"schemaVersion": confirmations.SCHEMA_VERSION, "confirmations": []},
                                           judge_chain.FIXED_NOW)
book = confirmations.ConfirmationBook(parsed, ctx)
judge = lambda it, keep: judge_chain.judge_item(it, ctx, {}, book, keep_attribution=keep)
items = {}
for rec in payload["records"]:
    new, _ = rejudge.record(rec, judge)
    new = {**new, "transitionStatus": transition.status((rec.get("priority"), rec.get("confidence")),
                                                        (new.get("priority"), new.get("confidence")))}
    items[rec["id"]] = new
now = datetime.fromisoformat(payload["now"])
keys = ["ransomLeak", "unverified"] + [g["kpiKey"] for g in wl.meta]
kpis = events.count(events.update({}, list(items.values()), ctx, now), keys, now)
print(json.dumps({"items": items, "kpis": kpis}, ensure_ascii=False, default=str))
"""


def _run_driver(driver, root, *args, stdin=None):
    """在程式碼樹 `root` 的隔離子程序裡跑驅動程式碼;崩潰時回傳 `{"unavailable": 原因}`(最後一行錯誤訊息)。"""
    done = subprocess.run([sys.executable, "-I", "-B", "-c", driver, str(root), *args], input=stdin,
                          capture_output=True, text=True, encoding="utf-8", timeout=RUN_TIMEOUT_SECONDS)
    if done.returncode != 0:
        last = done.stderr.strip().splitlines()[-1:] or ["(無錯誤訊息)"]
        return {"unavailable": f"判定執行失敗:{last[0]}"}
    return json.loads(done.stdout)


def judge_tree(root, inputs_path):
    """在程式碼樹 `root` 裡判定固定輸入。回傳 `{"items": {id: 項目}}`,或 `{"unavailable": 原因}`。"""
    return _run_driver(_DRIVER, root, str(inputs_path))


def latest_date(records):
    """封存裡最新的項目日期(KPI 窗口的「今天」,第 16 張決議 P1);讀不了的日期略過。"""
    found = []
    for rec in records:
        try:
            found.append(datetime.fromisoformat(rec.get("date")))
        except (TypeError, ValueError):
            continue
    if not found:
        raise ArchiveError("封存裡沒有讀得到的項目日期,無法決定 KPI 窗口;請用 --now 指定")
    return max(found)


def rejudge_tree(records, root, *, watchlist, now):
    """在程式碼樹 `root` 裡重判封存紀錄並算 KPI。回傳 `{"items": {id: 重判結果}, "kpis": {鍵: 件數}}`,
    或 `{"unavailable": 原因}`。`watchlist` 為 None 時用該版自己的名單;`now` 是 KPI 窗口的「今天」。"""
    payload = json.dumps({"records": records, "watchlist": watchlist, "now": now.isoformat()}, ensure_ascii=False)
    return _run_driver(_ARCHIVE_DRIVER, root, stdin=payload)


def replay_archive(records, base_root, head_root, *, watchlist=None, now=None):
    """同一批封存紀錄分別在舊、新兩版重判,回傳 `{"count", "diffs", "kpis"}`;任一版無法執行時回傳 `{"unavailable": ...}`。
    `watchlist` 是名單資料(兩版都用它;None 表示各版用自己的),`now` 是 KPI 窗口的「今天」(None 表示封存裡最新的項目日期)。"""
    now = now or latest_date(records)
    base, head = (rejudge_tree(records, root, watchlist=watchlist, now=now) for root in (base_root, head_root))
    unavailable = {side: result["unavailable"] for side, result in (("base", base), ("head", head)) if "unavailable" in result}
    if unavailable:
        return {"unavailable": unavailable, "kpis": None}           # "kpis" 標明封存模式:報告也寫 KPI 無法比對
    diffs = diff_items(base["items"], head["items"])
    return {"count": len(diffs), "diffs": diffs, "kpis": diff_kpis(base["kpis"], head["kpis"])}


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
REPLAY_FIELDS = ("priority", "priorityRule", "admiralty", "confidence", "action", "owner", "sla", "transitionStatus")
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


def field_changes(old, new):
    """兩邊的比對欄位 `{欄位: 值}` → 有差異的欄位 `{欄位: [舊, 新]}`;只在一邊有的欄位,另一邊記 None。"""
    return {name: [old.get(name), new.get(name)] for name in {**old, **new} if old.get(name) != new.get(name)}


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
            changes = field_changes(replay_fields(before[item_id]), replay_fields(after[item_id]))
            if changes:
                out.append({"id": item_id, "changes": changes})
    return out


def diff_kpis(before, after):
    """兩版的 `{KPI 鍵: 件數}` → `[{"key", "before", "after"}]`,依鍵排序;只在一邊有的鍵,另一邊記 None(AC-C02)。"""
    return [{"key": k, "before": before.get(k), "after": after.get(k)}
            for k in sorted(set(before) | set(after)) if before.get(k) != after.get(k)]


def _show(value):
    return "(無)" if value is None else str(value)


def format_report(result):
    """`replay()` 的結果 → 報告文字。第一行固定是 `回放差異筆數:N`(無法比對時 N 寫成「無法比對」)。"""
    if "unavailable" in result:
        names = {"base": "基準版", "head": "新版"}
        lines = ["回放差異筆數:無法比對"]
        lines += [f"- {names[side]}:{reason}" for side, reason in sorted(result["unavailable"].items())]
        if "kpis" in result:                                    # 封存模式(M2 第 20 張審查):作者照抄 KPI 行到說明內文
            lines.append("KPI 差異:無法比對")
        return "\n".join(lines) + "\n"
    lines = [f"回放差異筆數:{result['count']}"]
    for entry in result["diffs"]:
        parts = [f"{field} {_show(old)} → {_show(new)}" for field, (old, new) in sorted(entry["changes"].items())]
        lines.append(f"- {entry['id']}: " + "; ".join(parts))
    if "kpis" in result:                                        # 封存模式:KPI 一律另列(0 也印);第一行的 N 只計項目(§13.11 的口徑)
        kpis = result["kpis"]
        lines.append(f"KPI 差異:{len(kpis)}")
        lines += [f"- {k['key']}: {_show(k['before'])} → {_show(k['after'])}" for k in kpis]
    return "\n".join(lines) + "\n"


class ArchiveError(Exception):
    """封存輸入讀不了(目錄不存在、沒有月份、某月損毀或有壞紀錄)。必須明確失敗,不能默默少比幾筆。"""


_MONTH_FILE = re.compile(r"\d{4}-\d{2}\.json", re.ASCII)


def read_archive(folder):
    """封存目錄(`docs/data/archive/` 的形狀:`YYYY-MM.json` 各為 `{"items": {id: 紀錄}}`)→ 全部紀錄,
    依月份、再依 id 排序(兩版吃同一份、順序固定)。比主流程的 `archive.read_months` 嚴格:任何讀不了的月份或紀錄都直接報錯。"""
    folder = Path(folder)
    months = sorted(p for p in folder.iterdir() if _MONTH_FILE.fullmatch(p.name)) if folder.is_dir() else []
    if not months:
        raise ArchiveError(f"{folder} 底下沒有月封存(YYYY-MM.json)")
    out = []
    for path in months:
        try:
            items = json.loads(path.read_text(encoding="utf-8"))["items"]
            if not isinstance(items, dict):
                raise TypeError("items 不是 {id: 紀錄} 字典")
        except (ValueError, TypeError, KeyError) as exc:
            raise ArchiveError(f"封存 {path.stem} 無法讀取({type(exc).__name__})") from exc
        bad = sorted(k for k, rec in items.items() if not isinstance(rec, dict) or rec.get("id") != k)
        if bad:
            raise ArchiveError(f"封存 {path.stem} 有 {len(bad)} 筆紀錄不是物件或鍵與 id 不符(例如 {bad[0]})")
        out += [items[k] for k in sorted(items)]
    return out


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
    parser.add_argument("--archive", help="封存模式:月封存目錄(例如 docs/data/archive);給了就不用 --inputs")
    parser.add_argument("--watchlist", help="封存模式:兩版都用這份名單(JSON);沒給時各版用自己的")
    parser.add_argument("--now", help="封存模式:KPI 窗口的「今天」(ISO 8601);沒給時用封存裡最新的項目日期")
    parser.add_argument("--head-root", default=str(head_default), help="新版程式碼樹(預設 本檔所在的程式碼樹)")
    base = parser.add_mutually_exclusive_group(required=True)
    base.add_argument("--base-root", help="舊版:含 collector/ 的目錄")
    base.add_argument("--base-ref", help="舊版:git 參照(例如 origin/main)")
    args = parser.parse_args(argv)
    if not args.archive and (args.watchlist or args.now):
        parser.error("--watchlist、--now 只能和 --archive 一起用")
    now = None
    if args.now:
        try:
            now = datetime.fromisoformat(args.now)
        except ValueError:
            parser.error(f"--now 不是 ISO 8601 時間:{args.now!r}")
    try:
        records = read_archive(args.archive) if args.archive else None
        if records is not None:
            now = now or latest_date(records)
        watchlist = json.loads(Path(args.watchlist).read_text(encoding="utf-8")) if args.watchlist else None
    except (ArchiveError, OSError, ValueError) as exc:
        print(f"封存模式的輸入讀不了:{exc}", file=sys.stderr)
        return 2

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
        result = (replay_archive(records, base_root, head_root, watchlist=watchlist, now=now) if records is not None
                  else replay(inputs, base_root, head_root))
    sys.stdout.write(format_report(result))
    return 3 if "unavailable" in result else 0


if __name__ == "__main__":
    sys.exit(main())
