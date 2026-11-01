"""項目識別碼(SPEC §5.2 `id`;只用標準函式庫)。

沿用現行系統的雜湊(SHA-1 取前 16 個十六進位字元),使重製後的 id 與舊封存一致,
回放比對(§13.11)才不會把「id 不同」當成差異。這裡的雜湊只用來產生穩定識別碼,不涉及安全性。
"""
import hashlib


def make_id(*parts):
    return hashlib.sha1("||".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:16]
