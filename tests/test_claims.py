"""宣稱的身分與判定(SPEC §6.3、§10.3、決議 N-7;AC-R11)。"""
import inspect
import itertools
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import claims, pii  # noqa: E402
from collector.ids import make_id  # noqa: E402


def leak(group, victim, **extra):
    rec = {"id": "x", "tags": ["darkweb", "ransom", "leak"], "group": group, "victimName": victim}
    rec.update(extra)
    return rec


class GroupNormalizationTest(unittest.TestCase):
    def test_pinned_vectors(self):
        for raw, want in (("Storm", "storm"), ("storm", "storm"), ("incransom", "inc"), ("inc ransom", "inc"),
                          ("INC Ransom", "inc"), ("lockbit3", "lockbit"), ("LockBit 3.0", "lockbit"),
                          ("lockbit", "lockbit"), ("Qilin Ransomware", "qilin"), ("Clop Group", "clop"),
                          ("threeam", "3am"), ("BlackCat", "alphv"), ("ALPHV BlackCat", "alphv"),
                          ("BoobaProject", "booba"), ("", ""), (None, ""), ("ab", "ab"), ("a1", "a1"),
                          ("Medusa", "medusa"), ("MedusaLocker", "medusalocker")):
            self.assertEqual(claims.norm_group(raw), want, raw)

    def test_similar_but_different_groups_stay_separate(self):
        self.assertNotEqual(claims.norm_group("medusa"), claims.norm_group("medusalocker"))
        self.assertNotEqual(claims.norm_group("qilin"), claims.norm_group("akira"))

    def test_trailing_digits_are_dropped_only_if_three_letters_remain(self):
        self.assertEqual(claims.norm_group("ab1"), "ab1")
        self.assertEqual(claims.norm_group("abc1"), "abc")
        self.assertEqual(claims.norm_group("abc22"), "abc")
        self.assertEqual(claims.norm_group("a12"), "a12")

    def test_suffix_only_names_are_kept(self):
        self.assertEqual(claims.norm_group("group"), "group")
        self.assertEqual(claims.norm_group("ransomware"), "ransomware")

    def test_third_party_types_do_not_raise(self):
        self.assertEqual(claims.norm_group({"name": "Storm"}), "storm")
        self.assertEqual(claims.norm_group(["Inc", "Ransom"]), "inc")
        self.assertEqual(claims.norm_group(5), "5")
        self.assertEqual(claims.norm_group({"x": 1}), "")


class ClaimIdentityTest(unittest.TestCase):
    def test_group_spelling_variants_share_one_id(self):
        for a, b in (("Storm", "storm"), ("incransom", "inc ransom"), ("INC Ransom", "incransom"),
                     ("lockbit3", "LockBit 3.0"), ("BlackCat", "alphv")):
            with self.subTest(a=a, b=b):
                self.assertEqual(claims.claim_id(a, "Acme Corp"), claims.claim_id(b, "Acme Corp"))
        self.assertNotEqual(claims.claim_id("medusa", "Acme Corp"), claims.claim_id("medusalocker", "Acme Corp"))

    def test_victim_spelling_variants_share_one_id(self):
        base = claims.claim_id("qilin", "Acme Corp")
        for variant in ("ACME CORP", "acme corp", "  Acme   Corp ", "Ａｃｍｅ　Ｃｏｒｐ", "Acme\tCorp"):
            self.assertEqual(claims.claim_id("qilin", variant), base, repr(variant))

    def test_different_victims_or_groups_get_different_ids(self):
        ids = {claims.claim_id(g, v) for g in ("qilin", "akira") for v in ("Acme Corp", "Beta Corp", "Acme")}
        self.assertEqual(len(ids), 6)

    def test_legal_form_suffixes_are_no_longer_stripped(self):
        """與舊系統不同(決議 N-7):身分共用遮蔽的正規化,「Acme Inc」與「Acme」遮罩不同,所以 id 也不同。"""
        self.assertNotEqual(pii.mask_victim_name("Acme Inc"), pii.mask_victim_name("Acme"))
        self.assertNotEqual(claims.claim_id("qilin", "Acme Inc"), claims.claim_id("qilin", "Acme"))

    def test_pinned_ids(self):
        import hashlib
        mask = "[受害者 已遮蔽#" + hashlib.sha256(b"acme corp").hexdigest()[:6] + "]"        # 遮罩:NFKC、小寫後取 SHA-256 前 6 碼
        self.assertEqual(pii.mask_victim_name("Acme Corp"), mask)
        expected = hashlib.sha1(f"rlive||qilin||{mask}".encode("utf-8")).hexdigest()[:16]   # 與舊系統相同的 id 雜湊
        self.assertEqual(claims.claim_id("qilin", "Acme Corp"), expected)
        self.assertEqual(claims.claim_id("qilin", "Acme Corp"), make_id("rlive", "qilin", mask))
        self.assertEqual(claims.claim_id("qilin", "Acme Corp"), "b826fdc7a0b1fea3")
        self.assertEqual(claims.claim_id("Storm", "トヨタ株式会社"), claims.claim_id("storm", "トヨタ株式会社"))

    def test_non_latin_names_are_kept_and_do_not_collide(self):
        names = ["サンプル株式会社", "トヨタ株式会社", "삼성전자", "Открыто для работы", "台積電", "Acme", "αβγ"]
        keys = [claims.victim_key(n) for n in names]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(all(keys))

    def test_empty_names_have_no_identity(self):
        for empty in ("", "   ", None, "　"):
            self.assertEqual(claims.victim_key(empty), "")
            self.assertIsNone(claims.claim_id("qilin", empty))

    def test_non_claim_records_have_no_claim_id(self):
        self.assertIsNone(claims.claim_id_of({"id": "abc", "tags": ["vuln"], "victimName": "x"}))
        self.assertIsNone(claims.claim_id_of({"id": "abc", "tags": ["darkweb"]}))
        self.assertIsNone(claims.claim_id_of({"id": "abc", "tags": ["darkweb"], "victimName": "  "}))
        self.assertIsNone(claims.claim_id_of("not a record"))
        self.assertIsNone(claims.claim_id_of(None))
        self.assertEqual(claims.claim_id_of(leak("Storm", "Acme")), claims.claim_id("storm", "Acme"))
        self.assertEqual(claims.claim_id_of(leak(None, "Acme")), claims.claim_id("", "Acme"))

    def test_third_party_field_types_do_not_raise(self):
        self.assertEqual(claims.victim_key({"name": "Acme Corp"}), claims.victim_key("Acme Corp"))
        self.assertEqual(claims.victim_key(None), "")
        self.assertEqual(claims.victim_key(12345), claims.victim_key("12345"))
        self.assertEqual(claims.victim_key(["Acme", "Corp"]), claims.victim_key("Acme Corp"))     # 清單以空白串接
        self.assertEqual(claims.victim_key(["Acme", None, "", "Corp"]), claims.victim_key("Acme Corp"))
        self.assertIsNotNone(claims.claim_id_of(leak("g", {"name": "Acme"})))


class SharedNormalizationWithMaskingTest(unittest.TestCase):
    """決議 N-7:宣稱身分的正規化與個資遮蔽共用同一個函式,同一宣稱不會因遮蔽前後而有兩個 id。"""

    CORPUS = ["Acme Corp", "ACME CORP", "acme corp", " Acme   Corp ", "Ａｃｍｅ Ｃｏｒｐ", "Acme Inc", "Acme", "acme",
              "台積電", "台積電 ", "サンプル株式会社", "トヨタ株式会社", "Открыто для работы", "Café Müller", "CAFÉ MÜLLER",
              "Café Müller", "Beta (Taiwan) Ltd.", "Beta Taiwan Ltd", "Z", "z"]

    def test_the_victim_key_is_the_mask_itself(self):
        for name in self.CORPUS:
            self.assertEqual(claims.victim_key(name), pii.mask_victim_name(name), name)

    def test_same_mask_if_and_only_if_same_claim_id(self):
        for a, b in itertools.combinations(self.CORPUS, 2):
            same_mask = pii.mask_victim_name(a) == pii.mask_victim_name(b)
            same_id = claims.claim_id("qilin", a) == claims.claim_id("qilin", b)
            self.assertEqual(same_mask, same_id, (a, b))

    def test_id_is_identical_before_and_after_masking(self):
        for name in self.CORPUS:
            masked = pii.mask_victim_name(name)
            self.assertEqual(claims.claim_id("qilin", name), claims.claim_id("qilin", masked), name)
            self.assertEqual(claims.claim_id("qilin", masked), claims.claim_id("qilin", pii.mask_victim_name(masked)))

    def test_record_id_survives_the_write_gate(self):
        """記錄經寫檔出口遮蔽後,依遮蔽後的欄位重算,得到同一個 id。"""
        rec = leak("Storm", "Acme  Corp")
        before = claims.claim_id_of(rec)
        masked = pii.mask_item(rec)
        self.assertNotIn("Acme", masked["victimName"])
        self.assertEqual(claims.claim_id_of(masked), before)

    def test_normalization_function_is_the_one_masking_uses(self):
        source = inspect.getsource(claims.victim_key)
        self.assertIn("pii.mask_victim_name", source)
        self.assertIn("pii.normalize_name", source)
        self.assertNotIn("re.sub", source)                      # 沒有自己的另一套正規化

    def test_names_that_normalize_to_nothing_do_not_get_a_mask_identity(self):
        self.assertEqual(pii.normalize_name(" 　 "), "")
        self.assertEqual(claims.victim_key(" 　 "), "")


class MaskedVictimTest(unittest.TestCase):
    def test_names_without_letters_or_digits_do_not_take_part_in_cross_matching(self):
        for name in ("**********", "????", "---", "😀😀", "[ ]", "…"):
            self.assertTrue(claims.is_masked_victim(name), name)
            self.assertIsNotNone(claims.claim_id("g", name), name)            # 仍有 id,但不得交叉比對
        for name in ("", None, "   "):
            self.assertTrue(claims.is_masked_victim(name))

    def test_identifiability_is_decided_after_normalization(self):
        # ㈱ 本身不是字母,NFKC 之後是「(株)」;遮罩也是以 NFKC 之後的名稱計算,所以判斷要一致
        self.assertEqual(pii.normalize_name("㈱"), "(株)")
        self.assertFalse(claims.is_masked_victim("㈱"))
        self.assertFalse(claims.is_masked_victim("①"))
        self.assertFalse(claims.is_masked_victim("Ａ"))
        self.assertTrue(claims.is_masked_victim("＊＊＊＊"))                      # 全形星號正規化後仍是符號

    def test_identifiable_names_do_take_part(self):
        for name in ("Acme", "台積電", "サンプル株式会社", "A", "7-Eleven", "Открыто для работы", pii.mask_victim_name("Acme")):
            self.assertFalse(claims.is_masked_victim(name), name)


# ── 媒體轉述宣稱 ──────────────────────────────────────────────────────────

class NewsClaimTest(unittest.TestCase):
    @staticmethod
    def watched(names):
        calls = []

        def match(title):
            calls.append(title)
            return [{"id": n} for n in names if n.lower() in title.lower()]
        match.calls = calls
        return match

    def test_attacker_claim_naming_a_watchlist_company_ac_r11(self):
        match = self.watched(["Inventec", "Quanta", "廣達"])
        for title in ("Qilin claims attack on Inventec", "LockBit claims it hacked Quanta",
                      "勒索集團宣稱入侵廣達", "Qilin lists Inventec on its leak site",
                      "Quanta allegedly breached by Akira", "Inventec appears on RansomHub leak site",
                      "Group says it hacked Inventec", "廣達被點名遭勒索", "Inventec 登上勒索集團暗網洩密網站",
                      "Medusa claimed to have stolen data from Quanta"):
            with self.subTest(title=title):
                self.assertTrue(claims.is_news_claim({"title": title, "tags": ["news"]}, match))

    def test_victim_statement_is_an_incident_report_not_a_claim(self):
        match = self.watched(["Pegatron", "和碩"])
        for title in ("Pegatron confirms ransomware attack as group claims data theft",
                      "和碩證實遭駭,集團聲稱竊取資料", "Pegatron discloses breach; Akira claims responsibility",
                      "Pegatron acknowledges incident, group claims attack", "和碩重大訊息:遭網路攻擊,集團宣稱得手"):
            with self.subTest(title=title):
                self.assertFalse(claims.is_news_claim({"title": title, "tags": ["news"]}, match))
                self.assertEqual(match.calls, [])                      # 措辭不成立時不得呼叫監控名單比對

    def test_non_attack_claims_and_unwatched_companies_are_not_claims(self):
        match = self.watched(["Inventec"])
        self.assertFalse(claims.is_news_claim({"title": "Inventec claims patent win", "tags": ["news"]}, match))
        self.assertFalse(claims.is_news_claim({"title": "LockBit claims attack on Acme", "tags": ["ransom"]}, match))
        self.assertFalse(claims.is_news_claim({"title": "Inventec announces new server", "tags": ["ransom"]}, match))

    def test_ransom_tag_alone_is_enough_attack_context(self):
        match = self.watched(["Inventec"])
        self.assertTrue(claims.is_news_claim({"title": "Group claims Inventec", "tags": ["ransom"]}, match))
        self.assertTrue(claims.is_news_claim({"title": "Group claims Inventec", "tags": ["leak"]}, match))
        self.assertFalse(claims.is_news_claim({"title": "Group claims Inventec", "tags": []}, match))

    def test_leak_site_records_are_not_news_claims(self):
        match = self.watched(["Inventec"])
        self.assertFalse(claims.is_news_claim({"title": "Qilin claims Inventec", "tags": ["darkweb"]}, match))
        self.assertEqual(match.calls, [])

    def test_missing_title_or_tags(self):
        match = self.watched(["Inventec"])
        for item in ({}, {"title": None}, {"title": ""}, {"tags": None}):
            self.assertFalse(claims.is_news_claim(item, match), item)

    def test_group_extraction(self):
        for title, want in (("LockBit 3.0 claims attack on Foxconn", "lockbit"), ("Play ransomware lists Acme", "play"),
                            ("INC Ransom claims Inventec", "inc"), ("Black Basta lists Quanta", "blackbasta"),
                            ("勒索集團 Qilin 宣稱入侵廣達", "qilin"), ("ALPHV BlackCat claims it", "alphv"),
                            ("Hunters International claims X", "hunters international".replace(" ", "")),
                            ("Fog gang lists Acme", "fog"), ("Royal group claims", "royal")):
            self.assertEqual(claims.news_claim_group(title), want, title)
        for title in ("Play Store app claims", "A group claims attack on Inventec", "", None, "Royal visit"):
            self.assertEqual(claims.news_claim_group(title), "", title)


class LeakClaimTest(unittest.TestCase):
    match = staticmethod(lambda title: [{"id": "inventec"}] if "Inventec" in title else [])

    def item(self, tags, title="x", companies=True, **kw):
        base = {"tags": tags, "title": title, "matchedCompanies": [{"id": "inventec"}] if companies else []}
        base.update(kw)
        return base

    def test_darkweb_ransom_or_leak_with_a_watchlist_hit(self):
        for tags in (["darkweb", "ransom"], ["darkweb", "leak"], ["darkweb", "ransom", "leak"]):
            self.assertTrue(claims.is_leak_claim(self.item(tags), self.match), tags)

    def test_no_watchlist_hit_is_never_a_leak_claim(self):
        self.assertFalse(claims.is_leak_claim(self.item(["darkweb", "ransom"], companies=False), self.match))
        self.assertFalse(claims.is_leak_claim({"tags": ["darkweb", "ransom"], "title": "x"}, self.match))
        self.assertFalse(claims.is_leak_claim(self.item(["darkweb", "ransom"], matchedCompanies=[]), self.match))

    def test_darkweb_alone_or_ransom_alone_is_not_enough(self):
        self.assertFalse(claims.is_leak_claim(self.item(["darkweb"]), self.match))
        self.assertFalse(claims.is_leak_claim(self.item(["ransom"], title="Inventec update"), self.match))
        self.assertFalse(claims.is_leak_claim(self.item([]), self.match))

    def test_news_claim_counts_as_a_leak_claim(self):
        self.assertTrue(claims.is_leak_claim(self.item(["ransom"], title="Qilin claims attack on Inventec"), self.match))
        self.assertFalse(claims.is_leak_claim(self.item(["ransom"], title="Inventec confirms attack; Qilin claims data"), self.match))

    def test_a_news_claim_is_recognised_but_is_not_an_independent_confirmation(self):
        """AC-R11:辨識出來,但不構成獨立確認(確認只來自確認清單,第 08 張)。"""
        item = self.item(["ransom"], title="Reuters: Qilin claims attack on Inventec")
        before = dict(item)
        self.assertTrue(claims.is_leak_claim(item, self.match))
        self.assertEqual(item, before)                                  # 判定不改動項目,也不會寫入任何確認欄位
        self.assertNotIn("independentConfirmation", item)
        self.assertNotIn("claimStatus", item)


class RansomWindowTest(unittest.TestCase):
    def test_window_is_fourteen_days_per_appendix_b(self):
        """附錄 B:`RANSOM_WINDOW_DAYS` = 14(勒索受害者清單視窗)。M3 第 15 張起取自規則表 `params.ransomWindowDays`(L2-10)。"""
        from collector import rules_table
        self.assertEqual(claims.RANSOM_WINDOW_DAYS, 14)
        self.assertEqual(rules_table.PARAMS["ransomWindowDays"], 14)


class GenericUrlTest(unittest.TestCase):
    """§6.10:通用網址(`ransomlook.io/recent`、`ransomware.live` 首頁)不得作為合併鍵(AC-D02)。"""

    def test_the_two_aggregator_pages_are_generic(self):
        for url in ("https://www.ransomlook.io/recent", "https://www.ransomware.live"):
            self.assertTrue(claims.is_generic_url(url), url)

    def test_spelling_variants_of_the_same_page_are_generic_too(self):
        for url in ("https://ransomlook.io/recent", "http://www.ransomlook.io/recent/", "https://WWW.RansomLook.io/Recent",
                    "https://www.ransomlook.io/recent?x=1#top", "https://www.ransomware.live/", "https://ransomware.live",
                    "  https://www.ransomware.live  ", "https://www.ransomware.live#top", "https://www.ransomlook.io/recent#x",
                    "https://www.ransomware.live?utm=1"):
            self.assertTrue(claims.is_generic_url(url), url)

    def test_per_claim_and_unrelated_urls_are_not_generic(self):
        for url in ("https://www.ransomware.live/id/QWNtZUBzdG9ybQ==", "https://www.ransomlook.io/group/storm",
                    "https://www.ransomlook.io/recentfoo", "https://example.com/recent", "", None, 42):
            self.assertFalse(claims.is_generic_url(url), url)

    def test_the_constant_lists_exactly_the_two_canonical_pages(self):
        self.assertEqual(set(claims.GENERIC_URLS), {"https://www.ransomlook.io/recent", "https://www.ransomware.live"})


if __name__ == "__main__":
    unittest.main()
