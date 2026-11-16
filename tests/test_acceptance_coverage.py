"""M1 驗收代號的覆蓋檢查(第 28 張回顧第 4 項):SPEC §15.1 M1 列的每個代號,在 `tests/` 至少出現一次。

找得到代號不代表測試內容真的驗證了它,那仍靠審查;這裡只擋「代號整個沒人測」與「豁免表過期」。
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = (ROOT / "SPEC.md").read_text(encoding="utf-8")

# 一串的開頭:AC-R05 / INV-41(前面不能緊接英數字,後面不能再接數字)
_RUN_START = re.compile(r"(?<![A-Za-z0-9])(?:AC-([A-Z])|INV-)(\d\d)(?!\d)")
# 串的延續:、R06 / ~R14 / ～14,或 INV 串裡的 、INV-06;帶別的前綴(如 AC-Z03)不算延續,另起一串
_RUN_NEXT = re.compile(r"\s*([、,~～])\s*(AC-[A-Z]|INV-|[A-Z])?(\d\d)(?!\d)")
# 測試方法名稱:test_ac_a09_… / test_inv_01_…
_NAME = re.compile(r"(?<![a-z0-9])(?:ac_([a-z])|inv_)(\d\d)(?![0-9a-z])")


def codes_mentioned(text):
    """文字裡提到的驗收代號(字面、測試名稱、範圍與串列三種寫法)。"""
    found = set()
    for m in _RUN_START.finditer(text):
        letter = m.group(1)
        prefix = f"AC-{letter}" if letter else "INV-"
        prev = int(m.group(2))
        found.add(f"{prefix}{prev:02d}")
        pos = m.end()
        while (n := _RUN_NEXT.match(text, pos)):
            op, own, num = n.group(1), n.group(2), int(n.group(3))
            if own and own != prefix and own != letter:
                break
            found.update(f"{prefix}{k:02d}" for k in (range(prev + 1, num + 1) if op in "~～" else [num]))
            prev, pos = num, n.end()
    for m in _NAME.finditer(text):
        found.add((f"AC-{m.group(1).upper()}" if m.group(1) else "INV-") + m.group(2))
    return found


# 「核心來源的 AC-S」無法從文字展開:§15.1 M4 列把「其餘 AC-S」劃給 M4,M1 不含的是 OTX 金鑰(S06)與
# ThreatFox(S15)(舊庫票 28 的範圍)
_M4_SOURCES = {"AC-S06", "AC-S15"}


def _family(spec, letter):
    """§13 表格裡某一族的全部代號,例如 AC-R → AC-R01～R35。"""
    return set(re.findall(rf"^\| (AC-{letter}\d\d) \|", spec, re.M))


def m1_codes(spec):
    """SPEC §15.1 分期表 M1 列「完成標準」欄展開成的代號集合。"""
    row = re.search(r"^\| \*\*M1 核心\*\* \|.*\| ([^|]+) \|$", spec, re.M).group(1)
    row = re.sub(r"（[^）]*）", "", row)                     # 括號內是註記(如 AC-A 的拆分),不是範圍
    codes, prefix = set(), None
    for token in (t.strip() for t in re.split(r"[、；;]", row)):
        if token == "核心來源的 AC-S":
            codes |= _family(spec, "S") - _M4_SOURCES
            continue
        m = re.fullmatch(r"(?:(AC-[A-Z]|INV-))?(\d\d)?(?:～[A-Z]?(\d\d))?", token)
        if not m or not (m.group(1) or m.group(2)):
            raise ValueError(f"看不懂 M1 列的這一段:{token!r}")
        prefix = m.group(1) or prefix
        if not m.group(2):                                    # 整族,如 AC-R
            codes |= _family(spec, prefix[-1])
            continue
        lo, hi = int(m.group(2)), int(m.group(3) or m.group(2))
        codes |= {f"{prefix}{n:02d}" for n in range(lo, hi + 1)}
    return codes


class M1ScopeTest(unittest.TestCase):
    """T1:從 SPEC §15.1 M1 列展開範圍。總數 138 取自 M1 驗收報告與舊庫票 28(獨立來源)。"""

    def test_the_m1_row_expands_to_the_138_codes_of_the_acceptance_report(self):
        codes = m1_codes(SPEC)
        self.assertEqual(len(codes), 138)
        for code in ("INV-01", "INV-13", "INV-40", "INV-71", "AC-R35", "AC-A10", "AC-A17", "AC-G13", "AC-C01", "AC-C03",
                     "AC-C09", "AC-S01", "AC-S14", "AC-Z04", "AC-P14", "AC-N08"):
            self.assertIn(code, codes)
        for code in ("INV-14", "INV-39", "INV-45", "INV-55", "AC-C02", "AC-S06", "AC-S15", "AC-F01", "AC-T01", "AC-G14"):
            self.assertNotIn(code, codes)


class CodesMentionedTest(unittest.TestCase):
    """T2:認得測試裡標代號的三種寫法。"""

    def test_literal_codes(self):
        self.assertEqual(codes_mentioned("見 AC-R05 與 INV-41。"), {"AC-R05", "INV-41"})

    def test_test_method_names(self):
        self.assertEqual(codes_mentioned("def test_ac_a09_manual(self):\n def test_inv_01_rule(self):"),
                         {"AC-A09", "INV-01"})

    def test_ranges_and_lists(self):
        self.assertEqual(codes_mentioned("(AC-R15~R18、R27、R31～R32;INV-01~03、INV-06)"),
                         {"AC-R15", "AC-R16", "AC-R17", "AC-R18", "AC-R27", "AC-R31", "AC-R32",
                          "INV-01", "INV-02", "INV-03", "INV-06"})

    def test_a_following_code_with_its_own_prefix_starts_a_new_run(self):
        self.assertEqual(codes_mentioned("(SPEC S-4、AC-S03、AC-Z03)"), {"AC-S03", "AC-Z03"})
        self.assertEqual(codes_mentioned("AC-A01~A16、AC-R27"), {f"AC-A{n:02d}" for n in range(1, 17)} | {"AC-R27"})

    def test_lookalikes_are_not_codes(self):
        self.assertEqual(codes_mentioned("AC-R1 AC-R100 INV-140 XAC-R05 test_ac_r050 ac_r05x"), set())


if __name__ == "__main__":
    unittest.main()
