"""確認清單覆核的看門狗(M3 第 09 張;SPEC §7.1 第 22 步、§11;AC-G07)。

由 watchdog.yml 的 `repo` job 執行。讀 `state/confirmation-diagnostics.json`——每輪由 collector.confirmations 寫出、隨資料 PR
提交到 main 的私有檔——有任何一種診斷就開 `confirmation-review` 單:

  unmatched        有效確認本輪未命中任何項目(多半是 match 寫錯,或事件已滾出保留視窗)
  auditIncomplete  撤回缺 retracted_reason 或有效的 retracted_at(稽核軌跡不完整)
  legacyIds        仍以遷移前的舊 id 登錄(已套用,但該改用現行 id)

兩種呼叫:
  python -m collector.confirmation_review        給 GITHUB_OUTPUT 的兩行:`state=failing|healthy`、`detail=<單行,只有筆數>`
  python -m collector.confirmation_review body   只印多行的明細(擁有者 2026-11-26 裁示:列完整明細;每種最多 MAX_ROWS_PER_KIND 筆)
明細由工作流程以 shell 導向暫存檔,開單腳本從檔案讀(環境變數 BODY_FILE)。**不經 GITHUB_OUTPUT 與環境變數傳遞**:
Actions 會把步驟的環境變數印在日誌開頭。本模組自己不寫檔;診斷內容不得出現在任何 `docs/` 檔案(AC-G07)。

檔案不存在 → healthy(還沒跑過收集);**讀不了或看不懂 → failing 並寫明原因**(票項明訂):看不懂不能當成沒事。
本模組不匯入判定層、不參與項目的判定、回放不載入它。
測試:tests/test_confirmation_review.py。
"""
import json
import re
import sys
from pathlib import Path

DIAGNOSTICS_PATH = Path(__file__).resolve().parents[1] / "state" / "confirmation-diagnostics.json"
# (診斷檔的鍵, 標題, 說明)。順序就是單裡的順序
KINDS = (
    ("unmatched", "未命中任何項目", "有效的確認這一輪沒有命中任何項目:多半是 match 寫錯,或事件已滾出保留視窗。"),
    ("auditIncomplete", "撤回缺稽核欄位", "撤回的列缺 retracted_reason 或有效的 retracted_at:稽核軌跡不完整。"),
    ("legacyIds", "仍以舊 id 登錄", "match.id 是遷移前的舊 id(或已在去重時併入其他卡):確認仍已套用,請改為 currentId 的現行 id。"),
)
REQUIRED = ("unmatched",)              # 另外兩個清單是第 09 張才加的:舊形狀的診斷檔沒有它們,當成空的
# 內文最後是 gh 的一個命令列參數(Linux 單一參數上限 131072 位元組),也受 issue 內文 65536 字元的限制:
# 3 種 × 30 筆 × 300 字 × 每字最多 4 位元組 ≈ 108 KB,留有餘裕(tests 鎖住最壞情況)
MAX_ROWS_PER_KIND = 30
MAX_ROW_CHARS = 300
STAMP = re.compile(r"[0-9T:+.Z-]{1,40}")       # generatedAt 會進單的內文:只接受時間格式的字元
HOW_TO_FIX = "處理方式:經 PR 修改 `confirmations/confirmed_incidents.json`;下一輪收集後診斷清空,本單會自動關閉。"


def read(path):
    """回傳 (內容, 錯誤種類)。檔案不存在是 (None, None);讀不到是 (None, 例外的種類)。"""
    try:
        return Path(path).read_text(encoding="utf-8"), None
    except FileNotFoundError:
        return None, None
    except (OSError, UnicodeDecodeError) as exc:
        return None, type(exc).__name__


def _damaged(reason):
    detail = f"確認清單診斷檔無法判讀:{reason}"
    return "failing", detail, (f"{detail}。\n\n`state/confirmation-diagnostics.json` 每輪由收集寫出;看不懂它就無法知道確認清單有沒有待覆核的項目。"
                               "請檢查這個檔與最近一輪收集的日誌。")


def _row(row):
    """一筆診斷 → 一行。內容是人填的比對條件:整筆放進一對反引號,反引號與換行都跳脫掉,標記語法不會生效。"""
    index = row.get("index")
    rest = {k: v for k, v in row.items() if k != "index"}
    text = "\\u0060".join(json.dumps(rest, ensure_ascii=False, sort_keys=True, default=str).split("`"))   # 反引號 → JSON 跳脫
    if len(text) > MAX_ROW_CHARS:
        text = text[:MAX_ROW_CHARS] + "…"
    return f"- #{index if isinstance(index, int) and not isinstance(index, bool) else '?'} `{text}`"


def decide(text, error):
    """回傳 (state, 單行說明, 多行內文)。`text` 是診斷檔的內容(None 表示檔案不存在);`error` 不是 None 表示讀不到。"""
    if error is not None:
        return _damaged(f"讀不到({error})")
    if text is None:
        return "healthy", "沒有診斷檔(還沒有收集寫出 state/confirmation-diagnostics.json)", ""
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return _damaged("不是 JSON")
    if not isinstance(data, dict):
        return _damaged("不是物件")
    groups = []
    for key, title, about in KINDS:
        if key in REQUIRED and key not in data:
            return _damaged(f"缺少 {key}")
        rows = data.get(key, [])
        if not isinstance(rows, list):
            return _damaged(f"{key} 不是清單")
        if not all(isinstance(r, dict) for r in rows):
            return _damaged(f"{key} 的內容不是物件")
        groups.append((title, about, rows))
    stamp = data.get("generatedAt")
    stamp = stamp if isinstance(stamp, str) and STAMP.fullmatch(stamp) else "不明"
    total = sum(len(rows) for _, _, rows in groups)
    if not total:
        return "healthy", f"確認清單沒有待覆核的項目(診斷檔 generatedAt {stamp})", ""
    counts = "、".join(f"{title} {len(rows)}" for title, _, rows in groups if rows)
    detail = f"確認清單有 {total} 筆待覆核:{counts}(診斷檔 generatedAt {stamp})"
    # 內文不含產生時間:開單腳本以內文是否改變決定要不要留言,每輪都變的值會讓它每輪留言
    parts = [f"確認清單有 {total} 筆待覆核(`#` 後面是清單裡的序號,從 0 起算)。"]
    for title, about, rows in groups:
        if not rows:
            continue
        lines = [_row(r) for r in rows[:MAX_ROWS_PER_KIND]]
        if len(rows) > MAX_ROWS_PER_KIND:
            lines.append(f"…另有 {len(rows) - MAX_ROWS_PER_KIND} 筆,見 `state/confirmation-diagnostics.json`")
        parts.append(f"### {title}({len(rows)})\n{about}\n" + "\n".join(lines))
    parts.append(HOW_TO_FIX)
    return "failing", detail, "\n\n".join(parts)


def _single(key, value):
    line = f"{key}=" + " ".join(str(value).split())
    print(line.encode("utf-8", errors="replace").decode("utf-8"))


def main(argv=None, *, path=DIAGNOSTICS_PATH):
    argv = sys.argv[1:] if argv is None else argv
    if argv not in ([], ["body"]):
        print("用法: python -m collector.confirmation_review [body]", file=sys.stderr)
        return 2
    try:
        state, detail, body = decide(*read(path))
    except Exception as exc:        # noqa: BLE001 —— 看門狗自己出錯也要開單,不能讓步驟失敗而跳過告警
        state, detail, body = _damaged(f"看門狗內部錯誤({type(exc).__name__})")
    if argv:
        if body:
            print(body.encode("utf-8", errors="replace").decode("utf-8"))
        return 0
    _single("state", state)
    _single("detail", detail)
    return 0


if __name__ == "__main__":
    sys.exit(main())
