"""整串判定(SPEC §6.4~6.7、§6.13;只用標準函式庫)。

把判定層的各步驟依固定順序接起來,回放差異工具(`collector/replay.py`)與日後的管線組裝共用:

    judge_tags → ConfirmationBook.apply → admiralty.rate → priority.judge_priority
    → sop.assign → assessment.assess

順序不能調換:確認清單要先於評鑑與優先序(獨立確認影響兩者),處置對映要在優先序之後,
評估欄位最後(它讀前面所有結果)。不改動輸入。
"""
from datetime import datetime, timezone

from collector import admiralty, assessment, confirmations, judgment, priority, sop
from collector.source_ledger import Ledger
from collector.watchlist import Watchlist

# 批次判定時確認清單的「現在」固定,固定輸入才不會隨執行時間而變(確認時點不得在未來)
FIXED_NOW = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)


def _stored_attribution(judged, item):
    out = {**judged, "matchedCompanies": list(item.get("matchedCompanies") or []), "sectors": list(item.get("sectors") or [])}
    if out["matchedCompanies"] and "taiwan" not in out["tags"]:
        out["tags"] = [*out["tags"], "taiwan"]
    return out


def judge_item(item, ctx, source_status, book, *, keep_attribution=False):
    """回傳補齊判定欄位的新項目。

    `source_status` 是這一輪各來源的狀態 `{sourceKey: 狀態}`(必傳,漏傳會讓失敗的來源顯示成 OK);
    `book` 是這一輪的 `confirmations.ConfirmationBook`(沒有確認時傳空清單的 book)。

    `keep_attribution=True`:重判封存的暗網紀錄用(§7.2、決議 N-7)。受害者名稱已遮罩、無法再比對名單,
    沿用紀錄裡的 `matchedCompanies`、`sectors`(與它們帶出的 `taiwan` 標籤),其餘判定照常重算。"""
    judged = judgment.judge_tags(item, ctx)
    if keep_attribution:
        judged = _stored_attribution(judged, item)
    judged = book.apply(judged)
    judged = admiralty.rate(judged, ctx)
    judged = priority.judge_priority(judged, ctx)
    judged = sop.assign(judged, ctx)
    return assessment.assess(judged, ctx, source_status)


def judge_batch(inputs):
    """固定輸入 → `{id: 判定後項目}`(回放差異工具在舊、新兩版各自的程式碼樹裡呼叫它)。

    `inputs` 是 `{"confirmations": [...], "sourceStatus": {...}, "items": [...]}`
    (見 `tests/fixtures/replay_inputs.json`)。用本程式碼樹自己的監控名單、確認清單解析與判定層。"""
    ctx = judgment.JudgmentContext(Watchlist.load(), Ledger({}))
    parsed = confirmations.parse_confirmations(
        {"schemaVersion": confirmations.SCHEMA_VERSION, "confirmations": inputs.get("confirmations", [])}, FIXED_NOW)
    book = confirmations.ConfirmationBook(parsed, ctx)
    status = inputs.get("sourceStatus", {})
    return {item["id"]: judge_item(item, ctx, status, book) for item in inputs["items"]}
