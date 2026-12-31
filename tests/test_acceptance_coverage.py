"""驗收代號的覆蓋檢查(M1 第 28 張回顧第 4 項;M2 第 18 張;M3 第 16 張):SPEC §15.1 M1、M2、M3 列的每個代號,在 `tests/` 至少出現一次。

找得到代號不代表測試內容真的驗證了它,那仍靠審查;這裡只擋「代號整個沒人測」與「豁免表過期」。
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = (ROOT / "SPEC.md").read_text(encoding="utf-8")

# 一串的開頭:AC-R05 / INV-41(前面不能緊接英數字,後面不能再接數字)
_RUN_START = re.compile(r"(?<![A-Za-z0-9])(?:AC-([A-Z])|INV-)(\d\d)(?!\d)")
# 串的延續:、R06 / /42 / ~R14 / ～14,或 INV 串裡的 、INV-06;帶別的前綴(如 AC-Z03)不算延續,另起一串
_RUN_NEXT = re.compile(r"\s*([、/~～])\s*(AC-[A-Z]|INV-|[A-Z])?(\d\d)(?!\d)")
# 測試方法名稱:test_ac_a09_… / test_inv_01_…
_NAME = re.compile(r"(?<![a-z0-9])(?:ac_([a-z])|inv_)(\d\d)(?![0-9a-z])")


def _code(prefix, n):
    """("AC-R", 5) → "AC-R05";("INV-", 41) → "INV-41"。"""
    return f"{prefix}{int(n):02d}"


def codes_mentioned(text):
    """文字裡提到的驗收代號(字面、測試名稱、範圍、串列與斜線串列)。"""
    found = set()
    for m in _RUN_START.finditer(text):
        letter = m.group(1)
        prefix = f"AC-{letter}" if letter else "INV-"
        prev = int(m.group(2))
        found.add(_code(prefix, prev))
        pos = m.end()
        while (n := _RUN_NEXT.match(text, pos)):
            op, run_prefix, num = n.group(1), n.group(2), int(n.group(3))
            if run_prefix and run_prefix != prefix and run_prefix != letter:
                break
            found.update(_code(prefix, k) for k in (range(prev + 1, num + 1) if op in "~～" else [num]))
            prev, pos = num, n.end()
    for m in _NAME.finditer(text):
        found.add(_code(f"AC-{m.group(1).upper()}" if m.group(1) else "INV-", m.group(2)))
    return found


# 「核心來源的 AC-S」無法從文字展開:§15.1 M4 列把「其餘 AC-S」劃給 M4,M1 不含的是 OTX 金鑰(S06)與
# ThreatFox(S15)(舊庫票 28 的範圍),以及 M4 第 40 張新增的 S16～S18(經相關性過濾的新聞的原始時鐘)
_M4_SOURCES = {"AC-S06", "AC-S15", "AC-S16", "AC-S17", "AC-S18"}


def _family(spec, letter):
    """§13 表格裡某一族的全部代號,例如 AC-R → AC-R01～R35。"""
    return set(re.findall(rf"^\| (AC-{letter}\d\d) \|", spec, re.M))


def m1_codes(spec):
    """SPEC §15.1 分期表 M1 列「完成標準」欄展開成的代號集合。"""
    return phase_codes(spec, "M1 核心")


def phase_codes(spec, phase):
    """SPEC §15.1 分期表某一列(以第一欄的粗體名稱指定,例 "M2 狀態與群組")「完成標準」欄展開成的代號集合。
    找不到那一列時拋 ValueError:列名改了卻回空集合,覆蓋檢查會靜靜地什麼都不查。"""
    # 貪婪的 .* 讓分組落在最後一欄(完成標準)
    found = re.search(rf"^\| \*\*{re.escape(phase)}\*\* \|.*\| ([^|]+) \|$", spec, re.M)
    if not found:
        raise ValueError(f"SPEC §15.1 分期表找不到這一列:{phase!r}")
    row = found.group(1)
    row = re.sub(r"（[^）]*）", "", row)                     # 括號內是註記(如 AC-A 的拆分),不是範圍
    codes, prefix = set(), None
    for token in (t.strip() for t in re.split(r"[、；;]", row)):
        if token == "核心來源的 AC-S":
            codes |= _family(spec, "S") - _M4_SOURCES
            continue
        # 每段的寫法:整族 AC-R;單一 AC-C01、70(沿用前一段的前綴);範圍 INV-01～13、40～44、AC-G01～G13
        m = re.fullmatch(r"(?:(AC-[A-Z]|INV-))?(\d\d)?(?:～[A-Z]?(\d\d))?", token)
        if not m or not (m.group(1) or m.group(2)):
            raise ValueError(f"看不懂 {phase} 列的這一段:{token!r}")
        prefix = m.group(1) or prefix
        if not m.group(2):                                    # 整族,如 AC-R
            codes |= _family(spec, prefix[-1])
            continue
        lo, hi = int(m.group(2)), int(m.group(3) or m.group(2))
        codes |= {_code(prefix, n) for n in range(lo, hi + 1)}
    return codes


class M1ScopeTest(unittest.TestCase):
    """T1:從 SPEC §15.1 M1 列展開範圍。M1 驗收報告與舊庫票 28(獨立來源)的總數是 138;
    M4 第 39 張撤銷 AC-P06(儲存庫公開,不再檢查可見性),現行範圍是 137。"""

    def test_the_m1_row_expands_to_the_138_codes_of_the_acceptance_report_minus_the_withdrawn_one(self):
        codes = m1_codes(SPEC)
        self.assertEqual(len(codes), 138 - 1)
        self.assertNotIn("AC-P06", codes, "AC-P06 已撤銷:SPEC §13 的那一列加了刪除線,不再算進 AC-P 這一族")
        self.assertIn("AC-P05", codes)
        self.assertIn("AC-P07", codes)
        for code in ("INV-01", "INV-13", "INV-40", "INV-71", "AC-R35", "AC-A10", "AC-A17", "AC-G13", "AC-C01", "AC-C03",
                     "AC-C09", "AC-S01", "AC-S14", "AC-Z04", "AC-P14", "AC-N08"):
            self.assertIn(code, codes)
        for code in ("INV-14", "INV-39", "INV-45", "INV-55", "AC-C02", "AC-S06", "AC-S15", "AC-F01", "AC-T01", "AC-G14"):
            self.assertNotIn(code, codes)

    def test_a_bare_number_takes_the_prefix_before_it(self):
        spec = "| **M1 核心** | 範圍 | INV-01～02、05；AC-G03、07 |\n"
        self.assertEqual(m1_codes(spec), {"INV-01", "INV-02", "INV-05", "AC-G03", "AC-G07"})


class M2ScopeTest(unittest.TestCase):
    """M2 第 18 張:從 SPEC §15.1 M2 列展開範圍。總數 41 取自 M1 驗收報告 §9 列的各族筆數
    (AC-T 6、AC-K 9、AC-W 3、AC-V 6、AC-D 3、AC-C02)加上 INV-20～32 的 13 個(獨立來源,手算)。"""

    def test_the_m2_row_expands_to_41_codes(self):
        codes = phase_codes(SPEC, "M2 狀態與群組")
        self.assertEqual(len(codes), 6 + 9 + 3 + 6 + 3 + 1 + 13)
        for code in ("AC-T01", "AC-T06", "AC-K09", "AC-W03", "AC-V06", "AC-D03", "AC-C02", "INV-20", "INV-32"):
            self.assertIn(code, codes)
        for code in ("AC-C01", "AC-C03", "INV-19", "INV-33", "AC-F01", "AC-R01", "AC-P02", "AC-O01"):
            self.assertNotIn(code, codes)

    def test_an_unknown_phase_row_is_an_error_not_an_empty_scope(self):
        with self.assertRaises(ValueError):
            phase_codes(SPEC, "M9 不存在")

    def test_notes_in_full_width_brackets_on_the_row_are_not_part_of_the_scope(self):
        spec = "| **M2 狀態與群組** | 範圍 | AC-C02；INV-20～22（INV-20、21 於 M1 完成；INV-31 屬 M5，見 AC-X01） |\n"
        self.assertEqual(phase_codes(spec, "M2 狀態與群組"), {"AC-C02", "INV-20", "INV-21", "INV-22"})


class M3ScopeTest(unittest.TestCase):
    """M3 第 16 張:從 SPEC §15.1 M3 列展開範圍。總數 17 是手算的:AC-O02～O10 九個、AC-F03～F08 六個、AC-A10 與 AC-A12。
    AC-O01(先制簡報等衍生元件拋例外)依擁有者 2026-11-28 的裁示移到 M5:那個元件 M5 才有。"""

    def test_the_m3_row_expands_to_17_codes(self):
        codes = phase_codes(SPEC, "M3 營運")
        self.assertEqual(len(codes), 9 + 6 + 2)
        self.assertEqual(codes, {"AC-O02", "AC-O03", "AC-O04", "AC-O05", "AC-O06", "AC-O07", "AC-O08", "AC-O09", "AC-O10",
                                 "AC-F03", "AC-F04", "AC-F05", "AC-F06", "AC-F07", "AC-F08", "AC-A10", "AC-A12"})

    def test_ac_o01_belongs_to_m5_with_the_preemptive_brief(self):
        self.assertEqual(phase_codes(SPEC, "M5"), {"AC-X01", "AC-X02", "AC-O01"})


class CodesMentionedTest(unittest.TestCase):
    """T2:認得測試裡標代號的各種寫法。"""

    def test_literal_codes(self):
        self.assertEqual(codes_mentioned("見 AC-R05 與 INV-41。"), {"AC-R05", "INV-41"})

    def test_test_method_names(self):
        self.assertEqual(codes_mentioned("def test_ac_a09_manual(self):\n def test_inv_01_rule(self):"),
                         {"AC-A09", "INV-01"})

    def test_ranges_and_lists(self):
        self.assertEqual(codes_mentioned("(AC-R15~R18、R27、R31～R32;INV-01~03、INV-06)"),
                         {"AC-R15", "AC-R16", "AC-R17", "AC-R18", "AC-R27", "AC-R31", "AC-R32",
                          "INV-01", "INV-02", "INV-03", "INV-06"})

    def test_slash_lists(self):
        self.assertEqual(codes_mentioned("(SPEC §10.1;INV-40/41/42;AC-P03)"), {"INV-40", "INV-41", "INV-42", "AC-P03"})

    def test_a_following_code_with_its_own_prefix_starts_a_new_run(self):
        self.assertEqual(codes_mentioned("(SPEC S-4、AC-S03、AC-Z03)"), {"AC-S03", "AC-Z03"})
        self.assertEqual(codes_mentioned("AC-A01~A16、AC-R27"), {f"AC-A{n:02d}" for n in range(1, 17)} | {"AC-R27"})

    def test_lookalikes_are_not_codes(self):
        self.assertEqual(codes_mentioned("AC-R1 AC-R100 INV-140 XAC-R05 test_ac_r050 ac_r05x xac_r05"), set())
        self.assertEqual(codes_mentioned("AC-R01、R100;INV-01~140"), {"AC-R01", "INV-01"})

# 沒有自動化測試的 M1 代號:每一項寫明為什麼、證據在哪裡
EXEMPT = {
    "AC-P08": "人工項目:直推、強制推送、刪除 main 被拒的線上探針(reports/evidence/inv45-direct-push-probe.md)",
    "AC-P12": "人工項目:管理員經拉取請求旁路的線上探針(reports/evidence/l02-pull-request-bypass-probe.md)",
}


# 不掃描的測試檔:本檔(範例字串與 EXEMPT 會讓每個代號看起來都有人測);檢查報告格式的測試(報告會列出代號,
# 算進來等於讓 reports/ 計入覆蓋)
_NOT_SCANNED = {Path(__file__).resolve(), ROOT / "tests" / "test_m0_report.py"}


def tests_text():
    """tests/ 下測試檔的內容(排除 _NOT_SCANNED)。"""
    files = sorted(ROOT.glob("tests/**/*.py")) + sorted(ROOT.glob("tests/**/*.js"))
    return "\n".join(f.read_text(encoding="utf-8") for f in files if f.resolve() not in _NOT_SCANNED)


def uncovered(codes, text, exempt):
    """範圍內、測試文字沒提到、也不在豁免表的代號(排序後)。"""
    return sorted(set(codes) - codes_mentioned(text) - set(exempt))


class UncoveredTest(unittest.TestCase):
    """覆蓋檢查的核心運算,用假資料驗:漏掉的代號要被列出來,有測試或已豁免的不列。"""

    def test_a_code_that_is_neither_tested_nor_exempt_is_reported(self):
        scope = {"AC-T01", "AC-T02", "AC-T03", "INV-31"}
        self.assertEqual(uncovered(scope, "def test_x(self):  # AC-T01", {"INV-31": "延後"}), ["AC-T02", "AC-T03"])
        self.assertEqual(uncovered(scope, "AC-T01～T03", {"INV-31": "延後"}), [])
        self.assertEqual(uncovered(scope, "AC-T01～T03", {}), ["INV-31"])


class M1CoverageTest(unittest.TestCase):
    """T3:M1 每個代號在 tests/ 找得到,或列在 EXEMPT;EXEMPT 不得過期。"""

    def test_every_m1_code_is_mentioned_in_tests_or_exempt(self):
        self.assertIn("import unittest", tests_text(), "前提:確實讀到了 tests/ 的測試檔")
        missing = uncovered(m1_codes(SPEC), tests_text(), EXEMPT)
        self.assertEqual(missing, [], "這些 M1 代號在 tests/ 找不到,也不在 EXEMPT")

    def test_exemptions_are_in_scope_and_still_untested(self):
        out_of_scope = sorted(set(EXEMPT) - m1_codes(SPEC))
        self.assertEqual(out_of_scope, [], "EXEMPT 有不在 M1 範圍的代號")
        now_tested = sorted(set(EXEMPT) & codes_mentioned(tests_text()))
        self.assertEqual(now_tested, [], "這些代號已經有測試,請從 EXEMPT 移除")


# M2 範圍內沒有自動化測試的代號(M2 第 18 張)
M2_EXEMPT = {
    "INV-31": "延後到 M5:先制簡報每日歸檔(`preempt/`)保留 120 天;實體屬 M5(§15.1 M5 列、§8.1)",
}


class M2CoverageTest(unittest.TestCase):
    """M2 每個代號在 tests/ 找得到,或列在 M2_EXEMPT;M2_EXEMPT 不得過期。"""

    def test_every_m2_code_is_mentioned_in_tests_or_exempt(self):
        self.assertIn("import unittest", tests_text(), "前提:確實讀到了 tests/ 的測試檔")
        scope = phase_codes(SPEC, "M2 狀態與群組")
        self.assertIn("AC-T01", scope, "前提:確實展開出 M2 的範圍")
        missing = uncovered(scope, tests_text(), M2_EXEMPT)
        self.assertEqual(missing, [], "這些 M2 代號在 tests/ 找不到,也不在 M2_EXEMPT")

    def test_exemptions_are_in_scope_and_still_untested(self):
        out_of_scope = sorted(set(M2_EXEMPT) - phase_codes(SPEC, "M2 狀態與群組"))
        self.assertEqual(out_of_scope, [], "M2_EXEMPT 有不在 M2 範圍的代號")
        now_tested = sorted(set(M2_EXEMPT) & codes_mentioned(tests_text()))
        self.assertEqual(now_tested, [], "這些代號已經有測試,請從 M2_EXEMPT 移除")


# M3 範圍內沒有自動化測試的代號(M3 第 16 張)
M3_EXEMPT = {
    "AC-O08": "人工項目:兩個部署競爭時站台資料不倒退,要兩次部署真的重疊才驗得到;以設計(部署的 concurrency 群組、"
              "部署後核對 generatedAt)與執行紀錄佐證(擁有者 2026-11-26 裁示;M3 完成報告的「人工項目」)",
}


class M3CoverageTest(unittest.TestCase):
    """M3 每個代號在 tests/ 找得到,或列在 M3_EXEMPT;M3_EXEMPT 不得過期。"""

    def test_every_m3_code_is_mentioned_in_tests_or_exempt(self):
        self.assertIn("import unittest", tests_text(), "前提:確實讀到了 tests/ 的測試檔")
        scope = phase_codes(SPEC, "M3 營運")
        self.assertIn("AC-O02", scope, "前提:確實展開出 M3 的範圍")
        missing = uncovered(scope, tests_text(), M3_EXEMPT)
        self.assertEqual(missing, [], "這些 M3 代號在 tests/ 找不到,也不在 M3_EXEMPT")

    def test_exemptions_are_in_scope_and_still_untested(self):
        out_of_scope = sorted(set(M3_EXEMPT) - phase_codes(SPEC, "M3 營運"))
        self.assertEqual(out_of_scope, [], "M3_EXEMPT 有不在 M3 範圍的代號")
        now_tested = sorted(set(M3_EXEMPT) & codes_mentioned(tests_text()))
        self.assertEqual(now_tested, [], "這些代號已經有測試,請從 M3_EXEMPT 移除")


if __name__ == "__main__":
    unittest.main()
