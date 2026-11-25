"""「讀不到內容」的三種壞檔(M3 第 05 張;M2 報告 L2-09),給各讀檔點的測試共用。

- 非 UTF-8 位元組:`UnicodeDecodeError`(是 `ValueError` 的子類別,但發生在 `read_text()`,不在解析那一步);
- 極深的巢狀 JSON:`RecursionError`(不是 `ValueError`);
- 該路徑是個目錄:`IsADirectoryError`(`OSError`),代表各種讀取錯誤。
"""
KINDS = ("非 UTF-8", "深層巢狀", "是目錄")


def make(path, kind):
    """把 `path` 弄成指定的壞檔;回傳 `path`。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    if kind == "非 UTF-8":
        path.write_bytes(b"\xff\xfe{ \xc3\x28")
    elif kind == "深層巢狀":
        path.write_bytes(b"[" * 200000)
    elif kind == "是目錄":
        path.mkdir()
    else:
        raise ValueError(kind)
    return path
