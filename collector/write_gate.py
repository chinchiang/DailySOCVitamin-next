"""公開資料的唯一寫檔出口(SPEC §10.3、INV-44;只用標準函式庫,INV-70)。

專案內任何會被提交或發布的 JSON,都必須經 `write_public_json()` 寫出;它先遮蔽個資,
再原子寫入。`tests/test_write_gate.py` 會掃描 `collector/`,除本檔以外不得有直接寫檔的呼叫。

遮蔽失敗(拋例外)時,該項目被丟棄並計入 `WriteReport.dropped`,不會出現在任何檔案裡
(AC-G09);呼叫端必須把 `dropped` 轉成警示,不得靜默忽略。組裝計數與上限之前先用 `screen()` 剔除
遮不了的項目,寫出的檔案才自洽(例如 `prioCounts` 不會算到被丟棄的項目)。
"""
import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from collector import pii


@dataclass
class WriteReport:
    written: int = 0
    dropped: int = 0
    # 只記項目 id 與例外型別,不記內容(內容可能含個資,也不得進日誌)
    drop_reasons: list = field(default_factory=list)


def _try_mask(items, report):
    """逐項遮蔽;回傳 [(原項目, 遮蔽後項目)]。失敗者計入 `report` 並略過。"""
    pairs = []
    for item in items:
        try:
            pairs.append((item, pii.mask_item(item)))
        except Exception as exc:  # noqa: BLE001  任何失敗都必須丟棄該項目
            report.dropped += 1
            ident = item.get("id") if isinstance(item, dict) else None
            report.drop_reasons.append({"id": ident if isinstance(ident, str) else None,
                                        "error": type(exc).__name__})
    report.written = len(pairs)
    return pairs


def _mask_items(items, report):
    return [masked for _, masked in _try_mask(items, report)]


def screen(items):
    """預檢:回傳 `(遮得了的原始項目, WriteReport)`,不寫檔、也不回傳遮蔽後的內容。

    呼叫端在組裝計數與上限之前先剔除遮不了的項目,寫出的檔案才會自洽;遮蔽本身仍只發生在
    `write_public_json`(決議 N-7),判定與排序照舊使用原始內容。"""
    report = WriteReport()
    return [item for item, _ in _try_mask(items, report)], report


def write_public_json(path, payload, *, items_key="items"):
    """遮蔽後寫出公開 JSON。`payload` 是項目清單,或在 `items_key` 下有項目清單的字典。

    回傳 `WriteReport`。寫入是原子的(同目錄暫存檔 + `os.replace`),失敗不留半截檔案。
    """
    report = WriteReport()
    if isinstance(payload, list):
        out = _mask_items(payload, report)
    elif isinstance(payload, dict):
        out = dict(payload)
        if isinstance(out.get(items_key), list):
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
