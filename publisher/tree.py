"""發布樹的指紋:逐檔雜湊,用來證明「部署包 == 守門通過的樹」(SPEC §10.1、INV-51、AC-G10)。

只用標準函式庫(INV-70)。符號連結與特殊檔案不跟進、不讀內容,以標記值記錄,
讓核對時一定看得出差異(守門 G1 本來就拒絕符號連結,這裡是第二道)。
"""
import hashlib
import os
from pathlib import Path

SYMLINK = "<symlink>"
SPECIAL = "<special>"


def hash_tree(root) -> dict:
    """回傳 {相對路徑(posix): sha256 十六進位字串 | SYMLINK | SPECIAL}。包含點開頭的檔案。"""
    root = Path(root)
    out = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        base = Path(dirpath)
        # os.walk 會把指向目錄的符號連結列在 dirnames,但不會進入;要自己記下來
        for d in list(dirnames):
            p = base / d
            if p.is_symlink():
                out[p.relative_to(root).as_posix()] = SYMLINK
                dirnames.remove(d)
        for f in filenames:
            p = base / f
            rel = p.relative_to(root).as_posix()
            if p.is_symlink():
                out[rel] = SYMLINK
            elif p.is_file():
                out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
            else:
                out[rel] = SPECIAL
    return dict(sorted(out.items()))


def diff_trees(expected: dict, actual: dict) -> dict:
    """比較兩份指紋,回傳 {missing, extra, changed}(皆為排序後的路徑清單,不含內容)。"""
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    changed = sorted(p for p in set(expected) & set(actual) if expected[p] != actual[p])
    return {"missing": missing, "extra": extra, "changed": changed}


def safe_path(path: str) -> str:
    """路徑可能出自攻擊者控制的檔名;避免控制字元污染日誌。"""
    return "".join(c if c.isprintable() else "?" for c in path)
