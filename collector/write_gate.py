"""公開資料的唯一寫檔出口(SPEC §10.3、INV-44;只用標準函式庫,INV-70)。

專案內任何會被提交或發布的 JSON,都必須經 `write_public_json()` 寫出;它先遮蔽個資,
再原子寫入。`tests/test_write_gate.py` 會掃描 `collector/`,除本檔以外不得有直接寫檔的呼叫。

遮蔽失敗(拋例外)時,該項目被丟棄並計入 `WriteReport.dropped`,不會出現在任何檔案裡
(AC-G09);呼叫端必須把 `dropped` 轉成警示,不得靜默忽略。組裝計數與上限之前先用 `screen()` 剔除
遮不了的項目,寫出的檔案才自洽(例如 `prioCounts` 不會算到被丟棄的項目)。
"""
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from collector import pii, public_gate


@dataclass
class WriteReport:
    written: int = 0
    dropped: int = 0
    # 只記項目 id 與例外型別,不記內容(內容可能含個資,也不得進日誌)
    drop_reasons: list = field(default_factory=list)


_DROPPED = object()


def _mask_one(item, report, key=None):
    """遮蔽一個項目;失敗時計入 `report` 並回傳 `_DROPPED`(呼叫端略過它)。

    `drop_reasons` 記項目的 `id`;以 id 為鍵的字典則記字典的鍵(`key`),事後才查得到是哪一筆。"""
    try:
        return pii.mask_item(item)
    except Exception as exc:  # noqa: BLE001  任何失敗都必須丟棄該項目
        report.dropped += 1
        ident = key if key is not None else (item.get("id") if isinstance(item, dict) else None)
        report.drop_reasons.append({"id": ident if isinstance(ident, str) else None,
                                    "error": type(exc).__name__})
        return _DROPPED


def _try_mask(items, report):
    """逐項遮蔽;回傳 [(原項目, 遮蔽後項目)]。失敗者計入 `report` 並略過。"""
    pairs = [(item, masked) for item in items if (masked := _mask_one(item, report)) is not _DROPPED]
    report.written = len(pairs)
    return pairs


def _mask_items(items, report):
    """項目清單,或以 id 為鍵的項目字典(月封存的 `items`、歷史的 `events`);字典保留鍵的順序,遮不了的鍵移除。"""
    if isinstance(items, dict):
        out = {key: masked for key, item in items.items() if (masked := _mask_one(item, report, key)) is not _DROPPED}
        report.written = len(out)
        return out
    return [masked for _, masked in _try_mask(items, report)]


def screen(items):
    """預檢:回傳 `(遮得了的原始項目, WriteReport)`,不寫檔、也不回傳遮蔽後的內容。

    呼叫端在組裝計數與上限之前先剔除遮不了的項目,寫出的檔案才會自洽;遮蔽本身仍只發生在
    `write_public_json`(決議 N-7),判定與排序照舊使用原始內容。

    `items` 可以是清單或 `{id: 項目}` 字典(月封存、歷史事件);字典回傳同樣的鍵,遮不了的鍵移除,
    `WriteReport` 與 `write_public_json` 寫同一份字典時相同(M2 第 07 張)。"""
    report = WriteReport()
    if isinstance(items, dict):
        kept = {key: item for key, item in items.items() if _mask_one(item, report, key) is not _DROPPED}
        report.written = len(kept)
        return kept, report
    return [item for item, _ in _try_mask(items, report)], report


def write_public_json(path, payload, *, items_key="items"):
    """遮蔽後寫出公開 JSON。`payload` 是項目清單,或在 `items_key` 下有項目清單或 `{id: 項目}` 字典的字典
    (月封存用預設的 `items`;歷史用 `items_key="events"`)。

    回傳 `WriteReport`。寫入是原子的(同目錄暫存檔 + `os.replace`),失敗不留半截檔案。
    """
    report = WriteReport()
    if isinstance(payload, list):
        out = _mask_items(payload, report)
    elif isinstance(payload, dict):
        out = dict(payload)
        if isinstance(out.get(items_key), (list, dict)):
            out[items_key] = _mask_items(out[items_key], report)
    else:
        raise TypeError("payload 必須是 list 或 dict")
    # 先序列化再開檔:序列化失敗時不會動到既有檔案
    text = json.dumps(out, ensure_ascii=False, indent=2) + "\n"
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return report


# 保留天數(§5.1:月封存 120 天;INV-31:先制簡報 120 天)只能刪這兩種檔;樣式與公開守門的允許路徑同源。
# 樣式本身不含 `..`、`./` 與開頭的 `/`,所以越界、絕對路徑與空字串都不會命中;`re.ASCII` 讓 `\d` 不命中全形數字。
_REMOVABLE_PATHS = (re.compile(rf"data/archive/{public_gate.MONTH_PATTERN}\.json", re.ASCII),
                    re.compile(rf"data/preempt/{public_gate.DAY_PATTERN}\.json", re.ASCII))


def remove_public_file(rel, docs):
    """刪除 `docs/` 底下的一個月封存或先制簡報每日檔(保留天數用);刪除時回傳 True,檔案不存在回傳 False。

    `rel` 是相對於 `docs` 的 POSIX 路徑字串(例 `data/archive/2026-07.json`)。其他路徑一律拋 `ValueError`、不動任何檔案,
    包括 `latest.json`、索引檔這類公開守門允許、但不由保留天數管理的檔案;所在目錄經符號連結指到 `docs` 以外時也拒絕。
    目標是目錄時拋 `IsADirectoryError`,目錄不動。"""
    if not isinstance(rel, str) or not any(rx.fullmatch(rel) for rx in _REMOVABLE_PATHS):
        raise ValueError(f"不是可由保留天數刪除的路徑:{rel!r}")
    target = Path(docs) / rel
    if not target.parent.resolve().is_relative_to(Path(docs).resolve()):
        raise ValueError(f"所在目錄不在 docs 底下(符號連結越界):{rel!r}")
    try:
        os.remove(target)
    except FileNotFoundError:
        return False
    return True


# M1 暫存在私有狀態的來源新鮮度,遷入歷史檔後要刪掉(M2 第 04 張;決議 H2)。只認這一個檔,用字串完全比對:
# 不含 `..`、`./` 與開頭的 `/`,其他 state/ 檔(來源帳、診斷檔)與 docs/ 都不會命中。
_REMOVABLE_STATE = frozenset({"state/source-freshness.json"})


def remove_private_state(rel, root):
    """刪除儲存庫根目錄 `root` 底下、已遷入歷史檔的舊狀態檔;刪除時回傳 True,檔案不存在回傳 False。

    `rel` 是相對於 `root` 的 POSIX 路徑字串。其他路徑一律拋 `ValueError`、不動任何檔案。"""
    if rel not in _REMOVABLE_STATE:
        raise ValueError(f"不是可刪除的舊狀態檔:{rel!r}")
    try:
        os.remove(Path(root) / rel)
    except FileNotFoundError:
        return False
    return True
