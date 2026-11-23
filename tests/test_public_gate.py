"""公開守門(SPEC §10.1 檢查 1–4、6;INV-40/41/42;AC-P03、P04、P05、P10、P14、AC-G03、G13)。

每項檢查都有「應失敗」與「應通過」的案例。私有內容一律是測試現場組出的假資料。
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import public_gate as gate  # noqa: E402

NOTE = "internal review: the claim was confirmed by phone with the CISO of the victim"
RETRACT = "retracted because the screenshot was fabricated by a broker"


class TreeCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.docs = self.base / "docs"
        self.docs.mkdir()
        self.conf = self.base / "confirmations"
        self.state = self.base / "state"
        self.conf.mkdir()
        self.state.mkdir()

    def put(self, rel, content, root=None):
        p = (root or self.docs) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, (dict, list)):
            content = json.dumps(content, ensure_ascii=False)
        if isinstance(content, str):
            content = content.encode("utf-8")
        p.write_bytes(content)
        return p

    def run_gate(self):
        return gate.check_public_tree(self.docs, [self.conf, self.state])

    def checks(self):
        return sorted({f.check for f in self.run_gate()})

    def assertPasses(self):
        self.assertEqual([str(f) for f in self.run_gate()], [])

    def assertFails(self, check):
        self.assertIn(check, self.checks())


class EmptyTreeTest(TreeCase):
    def test_empty_tree_passes(self):
        self.assertPasses()

    def test_placeholder_site_passes(self):
        self.put("index.html", "<!doctype html><title>x</title>")
        self.assertPasses()

    def test_real_repository_passes(self):
        self.assertEqual(gate.check_public_tree(ROOT / "docs", [ROOT / "confirmations", ROOT / "state"]), [])


class G1PathTest(TreeCase):
    def test_allowed_paths_pass(self):
        for rel in ("index.html", "style.css", "app.js", "assets/logo.png", "assets/fonts/a.woff2",
                    "data/latest.json", "data/history.json", "data/watchlist.json", "data/preempt-latest.json",
                    "data/archive/index.json", "data/archive/2026-10.json",
                    "data/preempt/index.json", "data/preempt/2026-10-31.json"):
            with self.subTest(rel=rel):
                self.put(rel, "{}" if rel.endswith(".json") else "x")
        self.assertPasses()

    def test_run_status_allowed(self):
        self.put("data/run-status.json", {"generatedAt": "t", "schemaVersion": 1})
        self.assertPasses()

    def test_disallowed_paths_fail(self):
        for rel in ("secret.txt", "Index.html", "data/other.json", "data/archive/2026-13.json",
                    "data/archive/2026-1.json", "data/latest.json.bak", "state/x.json", "collector/a.py",
                    ".env", ".github/w.yml", ".nojekyll", "assets/.hidden", ".well-known/x", "data/expii/r.json", "data/preempt/2026-02-32.json"):
            with self.subTest(rel=rel):
                self.put(rel, "x")
                self.assertFails("G1")
                (self.docs / rel).unlink()

    def test_month_and_day_files_with_non_ascii_digits_fail(self):        # M2 第 19 張(§10.1 G1)
        # 月份與日期的十位數本來就是字面的 0/1/2/3,樣式裡的 \d 只在年份四碼與日期個位數:那兩處才是缺口
        for rel in ("data/archive/２０２６-11.json",              # 年份全形
                    "data/archive/٢٠٢٦-10.json",                 # 年份阿拉伯－印度數字
                    "data/preempt/२०२६-10-31.json",              # 年份天城文數字
                    "data/preempt/2026-10-1５.json",             # 日期個位數全形
                    "data/archive/２０２６-１１.json",            # 全形(月份字面本來就擋)
                    "data/archive/٢٠٢٦-١١.json",                 # 阿拉伯－印度數字
                    "data/archive/२०२६-११.json",                 # 天城文數字
                    "data/archive/2026-１1.json",                # 半形與全形混用
                    "data/preempt/2026-10-３1.json",             # 日期部分全形
                    "data/preempt/２０２６-１０-３１.json"):
            with self.subTest(rel=rel):
                self.put(rel, "{}")
                self.assertEqual([(f.check, f.path) for f in self.run_gate()], [("G1", rel)])
                (self.docs / rel).unlink()

    def test_shared_month_and_day_patterns_take_ascii_digits_even_without_the_ascii_flag(self):
        # 寫檔出口、封存讀取也用這兩個樣式字串:使用端忘了 re.ASCII 也不能收 Unicode 數字(審查 Standards 2)
        for pattern, ok, bad in ((gate.MONTH_PATTERN, "2026-11", "２０２６-11"), (gate.DAY_PATTERN, "2026-10-15", "2026-10-1５")):
            with self.subTest(bad=bad):
                self.assertIsNotNone(re.fullmatch(pattern, ok))
                self.assertIsNone(re.fullmatch(pattern, bad))

    def test_asset_names_with_non_ascii_characters_fail(self):           # 決議 Q1:assets 也只收 ASCII
        for rel in ("assets/吉祥物.webp", "assets/ａｎｉｔａ.webp", "assets/fonts/字型.woff2"):
            with self.subTest(rel=rel):
                self.put(rel, "x")
                self.assertEqual([(f.check, f.path) for f in self.run_gate()], [("G1", rel)])
                (self.docs / rel).unlink()

    def test_symlink_file_fails(self):
        outside = self.put("secret.json", {"a": 1}, root=self.base)
        os.symlink(outside, self.docs / "data.json")
        self.assertFails("G1")

    def test_symlink_dir_fails(self):
        outside = self.base / "outside"
        outside.mkdir()
        self.put("x.txt", "x", root=outside)
        os.symlink(outside, self.docs / "assets")
        self.assertFails("G1")


class G2KeyTest(TreeCase):
    """AC-P05:run-status.json 白名單外的鍵名使守門失敗。"""

    def test_known_keys_pass(self):
        self.put("data/run-status.json", {k: 0 for k in gate.RUN_STATUS_KEYS})
        self.assertPasses()

    def test_unknown_key_fails(self):
        self.put("data/run-status.json", {"generatedAt": "t", "internalNote": "x"})
        self.assertFails("G2")

    def test_non_object_or_broken_fails(self):
        for body in ("[1,2]", "{not json", '"str"'):
            with self.subTest(body=body):
                self.put("data/run-status.json", body)
                self.assertFails("G2")

    def test_other_files_may_have_other_keys(self):
        self.put("data/latest.json", {"anything": 1, "items": []})
        self.assertPasses()


class G3MarkingTest(TreeCase):
    """AC-P03:全形、HTML 實體、\\u 跳脫等基本寫法(進階規避見 G3EvasionTest)。"""

    def test_clean_values_pass(self):
        self.put("data/latest.json", {
            "tlp": "CLEAR", "marking": "TLP:CLEAR", "classification": "public",
            "items": [{"summary": "REDACTED by a red team; Internal Revenue; green energy; TLP:CLEAR"}]})
        self.put("index.html", "<p>TLP:CLEAR · REDACTED · red team</p>")
        self.assertPasses()

    def test_restricted_values_under_marking_keys_fail(self):
        cases = [{"tlp": "AMBER"}, {"tlp": "TLP:AMBER+STRICT"}, {"Marking": "Confidential"},
                 {"dataClassification": "Internal"}, {"handling_caveat": ["x", "RED"]},
                 {"meta": {"distribution": {"level": "GREEN"}}}, {"sensitivity": "機密"},
                 {"tlp": "ＡＭＢＥＲ"}, {"tlp": "\\u0041MBER"}, {"tlp": "AMBER"}]
        for obj in cases:
            with self.subTest(obj=obj):
                self.put("data/latest.json", obj)
                self.assertFails("G3")

    def test_json_escape_in_raw_text_fails(self):
        self.put("data/latest.json", '{"tlp": "\\u0041MBER"}')
        self.assertFails("G3")

    def test_tlp_in_key_name_fails(self):
        self.put("data/latest.json", {"TLP:AMBER": 1})
        self.assertFails("G3")

    def test_tlp_text_in_page_fails(self):
        cases = ["TLP:AMBER", "TLP: RED", "TLP-AMBER", "TLP_RED_STRICT", "ＴＬＰ：ＡＭＢＥＲ",
                 "TLP&#58;AMBER", "TLP&colon;AMBER", "TLP:&#x41;MBER", "TLP:<b>AMBER</b>"]
        for text in cases:
            with self.subTest(text=text):
                self.put("index.html", f"<p>{text}</p>")
                self.assertFails("G3")

    def test_tlp_text_in_script_fails(self):
        for text in ('var x = "TLP:\\x41MBER";', 'var x = "TLP:\\u0041MBER";', 'var x = "TLP:\\u{41}MBER";'):
            with self.subTest(text=text):
                self.put("app.js", text)
                self.assertFails("G3")

    def test_unparseable_json_fails(self):
        self.put("data/latest.json", "{broken")
        self.assertFails("G3")

    def test_intel_free_text_may_quote_tlp_words(self):
        """情資摘要內文引用「TLP:RED」不應讓整站部署失敗(只有標記類欄位與程式頁面檔會被擋)。"""
        self.put("data/latest.json", {"items": [{"summary": "report marked TLP:RED leaked"}]})
        self.assertPasses()


class G3EvasionTest(TreeCase):
    """AC-P03:同形字母(西里爾、希臘、小型大寫)、URL 跳脫、CSS 跳脫與多層混用都要抓到(§10.1 檢查 3)。"""

    EVASIONS = {
        "西里爾": "ТLР:АМВЕR", "希臘": "ΤLΡ:ΑΜΒΕR", "小型大寫": "ᴛʟᴘ:ᴀᴍʙᴇʀ",
        "URL": "TLP%3AAMBER", "雙重 URL": "TLP%253AAMBER",
        "CSS 十六進位": "\\54 LP:AMBER", "CSS 字元": "\\T\\L\\P:RED", "混用": "&#x54;LP%3A\\41 MBER",
    }

    def test_each_evasion_in_a_page_fails(self):
        for name, text in self.EVASIONS.items():
            for rel, body in (("index.html", f"<p>{text}</p>"), ("app.js", f"const s = '{text}';"),
                              ("style.css", f".x::after {{ content: '{text}'; }}")):
                with self.subTest(name=name, rel=rel):
                    self.put(rel, body)
                    self.assertFails("G3")
                    (self.docs / rel).unlink()

    def test_each_evasion_under_a_marking_key_fails(self):
        for name, value in {"希臘值": "ΑΜΒΕR", "URL 值": "%43ONFIDENTIAL", "CSS 值": "\\52 ED",
                            "小型大寫值": "ᴀᴍʙᴇʀ"}.items():
            with self.subTest(name=name):
                self.put("data/latest.json", {"items": [{"tlp": value}]})
                self.assertFails("G3")
        self.put("data/latest.json", {"items": [{"сlassification": "CONFIDENTIAL"}]})   # 鍵名的 с 是西里爾
        self.assertFails("G3")

    def test_leet_and_ordinary_text_are_not_folded(self):
        self.put("index.html", "<p>TLP:4MBER R3D build 100%3A</p><p>Привет, мир. Ελληνικά.</p>")
        self.put("app.js", "const re = /\\d+\\s\\b/; const u = encodeURIComponent('a b');")
        self.put("data/latest.json", {"items": [{"title": "CISA 引用 ТLР:АМВЕR 的新聞標題", "tlp": "CLEAR"}]})
        self.assertPasses()


class HomoglyphTableTest(unittest.TestCase):
    """對照表只能把西里爾、希臘、小型大寫中長得像拉丁字母者對成單一 ASCII 字母;數字與 leet 不得加入。"""

    def test_keys_are_from_the_three_scripts_and_values_are_ascii_letters(self):
        import unicodedata
        bad = []
        for k, v in gate.HOMOGLYPHS.items():
            name = unicodedata.name(k, "")
            if not (name.startswith(("CYRILLIC", "GREEK")) or "SMALL CAPITAL" in name) or k.isascii():
                bad.append(f"{k!r} {name}")
            if not (len(v) == 1 and v.isascii() and v.isalpha()):
                bad.append(f"{k!r} -> {v!r}")
        self.assertEqual(bad, [])
        self.assertGreaterEqual(len(gate.HOMOGLYPHS), 60)


class G4PrivateOverlapTest(TreeCase):
    """AC-P04 位元組/正規化/子物件重疊;AC-G03 note;AC-G13 retracted_reason。"""

    CONF = {"confirmations": [{"id": "c1", "claim": "victim-a|storm", "status": "confirmed",
                               "evidence_type": "VICTIM_STATEMENT",
                               "evidence_urls": ["https://victim.example.com/statement-2026-10"],
                               "confirmed_at": "2026-10-30", "confirmed_by": "SOC-A", "note": NOTE}]}
    STATE = {"flags": {"CVE-2026-0001": {"ransom": True, "since": "2026-10-01"},
                       "CVE-2026-0002": {"ransom": False, "since": "2026-10-02"}}}

    def setUp(self):
        super().setUp()
        self.put("confirmed_incidents.json", self.CONF, root=self.conf)
        self.put("kev-ransom-flags.json", self.STATE, root=self.state)

    def test_unrelated_public_data_passes(self):
        self.put("data/latest.json", {"schemaVersion": 1, "items": [{"id": "a", "title": "something else"}]})
        self.assertPasses()

    def test_byte_identical_copy_fails(self):
        self.put("data/latest.json", (self.state / "kev-ransom-flags.json").read_bytes())
        self.assertFails("G4")

    def test_non_json_byte_identical_copy_fails(self):
        """非 JSON 的私有檔(沒有結構可比)只能靠位元組比對。"""
        blob = bytes(range(256)) * 2
        self.put("snapshot.bin", blob, root=self.state)
        self.put("assets/blob.bin", blob)
        self.assertFails("G4")
        self.put("assets/blob.bin", blob[:-1] + b"!")
        self.assertPasses()

    def test_reserialised_copy_fails(self):
        """重新排序、縮排後位元組不同,但正規化後相同。"""
        reordered = {"flags": dict(reversed(list(self.STATE["flags"].items())))}
        self.put("data/latest.json", json.dumps(reordered, indent=4))
        self.assertFails("G4")

    def test_embedded_subobject_fails(self):
        self.put("data/latest.json", {"items": [], "extra": {"deep": [self.STATE["flags"]["CVE-2026-0001"]
                                                                    | {"pad": "x" * 10}]}})
        # 該子物件與私有的不同(多了 pad),不應命中
        self.assertPasses()
        self.put("data/latest.json", {"items": [], "extra": {"deep": [self.STATE["flags"]]}})
        self.assertFails("G4")

    def test_confirmation_entry_copied_fails(self):
        self.put("data/latest.json", {"cards": [self.CONF["confirmations"][0]]})
        self.assertFails("G4")

    def test_whitelisted_fields_may_appear(self):
        entry = self.CONF["confirmations"][0]
        public = {k: entry[k] for k in ("evidence_type", "evidence_urls", "confirmed_at", "confirmed_by", "status")}
        self.put("data/latest.json", {"items": [{"id": "a", "confirmation": public}]})
        self.assertPasses()

    def test_note_text_anywhere_fails(self):
        for rel, body in (("data/latest.json", {"items": [{"summary": NOTE}]}),
                          ("index.html", f"<p>{NOTE}</p>"),
                          ("app.js", f"const n = '{NOTE.upper()}';"),
                          ("data/history.json", {"x": NOTE.replace(" ", "  ")})):
            with self.subTest(rel=rel):
                self.put(rel, body)
                self.assertFails("G4")
                (self.docs / rel).unlink()

    def test_note_text_with_unicode_escapes_fails(self):
        escaped = "".join(f"\\u{ord(c):04x}" for c in "internal review")
        self.put("data/latest.json", '{"summary": "' + escaped + ': the claim was confirmed by phone with the CISO of the victim"}')
        self.assertFails("G4")

    def test_retracted_reason_fails(self):
        conf = json.loads(json.dumps(self.CONF))
        conf["confirmations"][0].update(status="retracted", retracted_at="2026-10-31", retracted_reason=RETRACT)
        self.put("confirmed_incidents.json", conf, root=self.conf)
        self.put("data/latest.json", {"items": [{"summary": RETRACT}]})
        self.assertFails("G4")
        self.put("data/latest.json", {"items": [{"claimStatus": "retracted", "retracted_at": "2026-10-31"}]})
        self.assertPasses()

    def test_url_encoded_note_in_a_link_fails(self):
        from urllib.parse import quote
        self.put("data/latest.json", {"items": [{"url": "https://example.com/search?q=" + quote(NOTE)}]})
        self.assertFails("G4")

    def test_small_shared_objects_do_not_false_positive(self):
        self.put("data/latest.json", {"schemaVersion": 1, "items": [], "short": "TW"})
        self.put("state/small.json", {"schemaVersion": 1, "items": []}, root=self.base)
        self.assertPasses()

    def test_missing_private_dirs_are_fine(self):
        self.put("data/latest.json", {"items": []})
        self.assertEqual(gate.check_public_tree(self.docs, [self.base / "nope"]), [])


class G4ConfirmationMatchTest(TreeCase):
    """AC-P14:`match` 的已知鍵(id、company、group、cve)要生效就必須等於公開資料,其值出現在 docs/ 不是洩漏。"""

    MATCH = {"company": "Quanta Computer", "group": "ransomhub", "id": "rlive-0123456789abcdef", "cve": "CVE-2026-12345"}

    def confirm(self, match):
        self.put("confirmed_incidents.json", {"confirmations": [
            {"match": match, "status": "confirmed", "evidence_type": "VICTIM_STATEMENT",
             "evidence_urls": ["https://example.com/statement"], "confirmed_at": "2026-11-09",
             "confirmed_by": "CSIRT-A1", "note": NOTE}]}, root=self.conf)

    def test_known_match_values_may_appear_in_public_data(self):
        self.confirm(self.MATCH)
        self.put("data/latest.json", {"items": [
            {"id": "rlive-0123456789abcdef", "cve": "CVE-2026-12345", "group": "ransomhub",
             "matchedCompanies": [{"id": "quanta", "en": "Quanta Computer"}]}]})
        self.assertPasses()

    def test_unknown_match_keys_are_still_private(self):
        self.confirm({"company": "quanta", "備註": "analyst heard it from a broker channel"})
        self.put("data/latest.json", {"items": [{"summary": "analyst heard it from a broker channel"}]})
        self.assertFails("G4")

    def test_the_whole_match_object_copied_still_fails(self):
        self.confirm({"company": "Quanta Computer", "group": "ransomhub"})
        self.put("data/latest.json", {"items": [{"match": {"group": "ransomhub", "company": "Quanta Computer"}}]})
        self.assertFails("G4")


class G4ShortSecretTest(TreeCase):
    """2~7 字的非白名單欄位值:只比對 docs/ 的 JSON 字串值或鍵名是否「整個相等」(§10.1 檢查 4、AC-G13)。"""

    def confirm(self, **row):
        base = {"match": {"company": "quanta"}, "status": "confirmed", "evidence_type": "VICTIM_STATEMENT",
                "evidence_urls": ["https://example.com/s"], "confirmed_at": "2026-11-09", "confirmed_by": "CSIRT-A1"}
        self.put("confirmed_incidents.json", {"confirmations": [{**base, **row}]}, root=self.conf)

    def test_a_short_note_as_a_whole_json_value_or_key_fails(self):
        self.confirm(note="官網公告")
        for body in ({"items": [{"summary": "官網公告"}]}, {"items": [{"官網公告": True}]}):
            with self.subTest(body=body):
                self.put("data/latest.json", body)
                self.assertFails("G4")

    def test_a_short_retracted_reason_as_a_whole_value_fails(self):                    # AC-G13
        self.confirm(status="retracted", retracted_at="2026-11-10", retracted_reason="誤認")
        self.put("data/latest.json", {"items": [{"claimStatus": "retracted", "reason": "誤認"}]})
        self.assertFails("G4")

    def test_comparison_ignores_case_width_and_spacing(self):
        self.confirm(note="CISO ok")
        self.put("data/latest.json", {"items": [{"x": "  ｃｉｓｏ   OK "}]})
        self.assertFails("G4")

    def test_a_short_secret_inside_longer_text_or_a_page_passes(self):
        self.confirm(note="官網公告", retracted_reason="誤認")
        self.put("data/latest.json", {"items": [{"title": "某公司經官網公告確認遭駭"}, {"title": "誤認為釣魚"}]})
        self.put("index.html", "<p>官網公告</p>")
        self.assertPasses()

    def test_one_character_values_are_not_compared(self):
        self.confirm(note="x")
        self.put("data/latest.json", {"items": [{"tag": "x"}]})
        self.assertPasses()

    def test_the_failure_message_does_not_show_the_secret(self):
        self.confirm(note="官網公告")
        self.put("data/latest.json", {"items": [{"summary": "官網公告"}]})
        self.assertNotIn("官網公告", "\n".join(str(f) for f in self.run_gate()))


class G6DarkwebUrlTest(TreeCase):
    """檢查 6:暗網項目的網址只能是聚合器的通用網址(M2 第 22 張;§10.1、§10.3)。寫檔出口漏掉時的第二道。"""

    HOME, RECENT = "https://www.ransomware.live", "https://www.ransomlook.io/recent"
    PER_CLAIM = "https://ransomware.live/id/QWNtZUBzdG9ybQ=="        # 少了 www 的逐筆網址:base64("Acme@storm")

    def claim(self, iid="c1", url=None, source="ransomware_live", **kw):
        return {"id": iid, "sourceKey": source, "tags": ["darkweb", "ransom", "leak"], "title": "[受害者 已遮蔽#a1b2c3] — leak",
                "url": url or self.HOME, "sources": [{"name": "Ransomware.live", "url": self.HOME}], **kw}

    def test_generic_urls_pass_in_latest_and_in_a_month_archive(self):
        news = {"id": "n1", "sourceKey": "news_ithome", "tags": ["news"], "url": "https://www.ithome.com.tw/news/1"}
        self.put("data/latest.json", {"items": [self.claim(), self.claim("c2", self.RECENT, "ransomlook"), news]})
        self.put("data/archive/2026-11.json", {"items": {"c1": self.claim()}})
        self.assertPasses()

    def test_a_per_claim_url_fails_wherever_the_item_is(self):
        cases = {"data/latest.json": {"items": [self.claim(url=self.PER_CLAIM)]},
                 "data/archive/2026-11.json": {"items": {"c1": self.claim(url=self.PER_CLAIM)}},
                 "data/preempt/2026-11-09.json": {"watch": [{"card": self.claim(url=self.PER_CLAIM)}]}}
        for rel, payload in cases.items():
            with self.subTest(rel=rel):
                (self.docs / "data").exists() and shutil.rmtree(self.docs / "data")
                self.put(rel, payload)
                self.assertEqual([(f.check, f.path, f.detail) for f in self.run_gate()], [("G6", rel, "(1 個暗網項目)")])

    def test_a_victim_site_an_onion_link_or_a_leaking_source_entry_fails(self):
        bad = [self.claim("c1", "https://www.acme-widgets.example/about"),
               self.claim("c2", "http://qilinabcdefgh.onion/post/acme", "ransomlook"),
               self.claim("c3", sources=[{"name": "Ransomware.live", "url": self.PER_CLAIM}]),
               self.claim("c4")]                                                    # 這一筆是好的,不計入
        self.put("data/latest.json", {"items": bad})
        self.assertEqual([(f.check, f.detail) for f in self.run_gate()], [("G6", "(3 個暗網項目)")])

    def test_objects_with_a_tags_key_of_any_type_do_not_break_the_gate(self):   # 守門會走過 docs/ 每個 JSON 節點
        self.put("data/latest.json", {"items": [{"id": "a", "tags": 5}, {"id": "b", "tags": None}, {"id": "c", "tags": "darkweb"},
                                                {"id": "d", "tags": {"darkweb": 1}}], "meta": {"tags": True}})
        self.assertPasses()

    def test_the_finding_does_not_show_the_url(self):               # 輸出紀律:只有檢查編號、路徑與筆數
        self.put("data/latest.json", {"items": [self.claim(url=self.PER_CLAIM)]})
        [finding] = self.run_gate()
        self.assertNotIn("QWNtZUBzdG9ybQ", str(finding))
        self.assertEqual(gate.CHECK_NAMES["G6"], "暗網網址白名單")


class ScriptModeTest(TreeCase):
    def test_the_gate_still_runs_as_a_plain_script_from_another_directory(self):
        # 緊急手冊(reports/emergency-runbook.md)的用法是 `python3 collector/public_gate.py`;守門匯入 `collector.pii` 之後也要能跑
        script = Path(gate.__file__).resolve()
        self.put("data/latest.json", {"items": [{"id": "c", "sourceKey": "ransomware_live",
                                                "url": "https://ransomware.live/id/QWNtZUBzdG9ybQ=="}]})
        done = subprocess.run([sys.executable, "-B", str(script), str(self.docs)], cwd=self.base, capture_output=True,
                              text=True, check=False)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("G6 暗網網址白名單 失敗:data/latest.json (1 個暗網項目)", done.stdout + done.stderr)


class OutputDisciplineTest(TreeCase):
    """失敗訊息只列檢查編號與路徑,不得印出私有內容(INV-47 精神)。"""

    def test_cli_exit_codes_and_no_private_content(self):
        self.put("confirmed_incidents.json", {"c": [{"note": NOTE, "status": "confirmed"}]}, root=self.conf)
        self.put("kev.json", {"secretKey": "SECRET-VALUE-0123456789-ABCDEF", "more": "x" * 40}, root=self.state)
        self.put("data/latest.json", {"items": [{"summary": NOTE}], "leak": {"secretKey": "SECRET-VALUE-0123456789-ABCDEF",
                                                                           "more": "x" * 40}})
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = gate.main([str(self.docs), str(self.conf), str(self.state)])
        self.assertEqual(code, 1)
        shown = out.getvalue() + err.getvalue()
        self.assertIn("G4", shown)
        self.assertIn("data/latest.json", shown)
        for secret in (NOTE, "SECRET-VALUE", "CISO", "xxxxxxxx"):
            self.assertNotIn(secret, shown)

    def test_cli_passes_with_zero(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(gate.main([str(self.docs), str(self.conf), str(self.state)]), 0)

    def test_cli_missing_docs_is_usage_error(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(gate.main([str(self.base / "nope")]), 2)

    def test_control_characters_in_filenames_are_sanitised(self):
        self.put("bad\x1b[31mname.txt", "x")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            gate.main([str(self.docs)])
        self.assertNotIn("\x1b", out.getvalue())


if __name__ == "__main__":
    unittest.main()
