"""監控名單載入與公司比對(SPEC §5.8、§6.2;INV-12)。"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import watchlist as wl  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

DATA = json.loads(wl.DEFAULT_PATH.read_text(encoding="utf-8"))
W = Watchlist(DATA)


def ids(hits):
    return [h["id"] for h in hits]


def company(cid):
    return next(c for g in DATA["groups"] for c in g["companies"] if c["id"] == cid)


def mini(**company_fields):
    c = {"id": "acme", "zh": "艾克美", "en": "Acme", "aliases_zh": [], "aliases_en": ["acme"], "domains": []}
    c.update(company_fields)
    return {"schemaVersion": 1,
            "groups": [{"id": "g", "kpiKey": "k", "zh": "群", "en": "G", "subsectors": [], "companies": [c]}],
            "keywords": {"sector": {}, "msft": [], "taiwan": ["taiwan", "臺灣"], "ransom": [], "ot": [], "edge": []}}


class DefaultDatasetTest(unittest.TestCase):
    def test_shape_matches_the_spec_default_dataset(self):
        groups = {g["id"]: g for g in DATA["groups"]}
        self.assertEqual({k: len(v["companies"]) for k, v in groups.items()},
                         {"big5": 5, "semiconductor": 18, "electronics": 18})
        self.assertEqual([g["kpiKey"] for g in DATA["groups"]], ["big5", "semi", "ems"])
        self.assertEqual(groups["big5"]["suppressKeywordOnly"], ["electronics"])
        self.assertEqual([c["id"] for c in groups["big5"]["companies"]], ["quanta", "compal", "wistron", "inventec", "pegatron"])
        self.assertEqual(len(groups["semiconductor"]["subsectors"]), 5)
        self.assertEqual(len(groups["electronics"]["subsectors"]), 4)
        self.assertEqual(wl.validate(DATA), [])

    def test_ids_unique_and_every_company_has_a_name_in_both_languages(self):
        all_ids = [c["id"] for g in DATA["groups"] for c in g["companies"]]
        self.assertEqual(len(all_ids), len(set(all_ids)))
        self.assertEqual(len(all_ids), 41)
        for g in DATA["groups"]:
            for c in g["companies"]:
                self.assertTrue(c["zh"] and c["en"] and c["aliases_en"] and c["aliases_zh"] and c["domains"], c["id"])

    def test_keyword_tables_are_present_and_nonempty(self):
        kw = DATA["keywords"]
        for key in ("msft", "taiwan", "ransom", "ot", "edge"):
            self.assertTrue(kw[key], key)
        self.assertEqual(set(kw["sector"]), {"semiconductor", "electronics"})

    def test_meta_is_what_the_frontend_reads(self):
        meta = W.meta
        self.assertEqual([m["id"] for m in meta], ["big5", "semiconductor", "electronics"])
        self.assertEqual({k: v for k, v in meta[0].items() if k != "members"},
                         {"id": "big5", "kpiKey": "big5", "zh": "電子五哥", "en": "Big Five ODMs", "subsectors": [], "companies": 5})
        self.assertEqual(meta[1]["subsectors"][0], {"id": "foundry", "zh": "晶圓代工", "en": "Foundry"})

    def test_meta_lists_each_group_s_members_in_list_order_with_names_and_subsector_only(self):   # 第 10 張 D3
        meta = W.meta
        self.assertEqual([m["id"] for m in meta[0]["members"]], ["quanta", "compal", "wistron", "inventec", "pegatron"])
        self.assertEqual(meta[0]["members"][0], {"id": "quanta", "zh": "廣達電腦", "en": "Quanta Computer"})   # 五哥沒有子產業
        self.assertEqual(meta[1]["members"][0], {"id": "tsmc", "zh": "台積電", "en": "TSMC", "sub": "foundry"})
        self.assertEqual([len(m["members"]) for m in meta], [m["companies"] for m in meta])

    def test_only_one_default_path_and_load_equals_constructor(self):
        self.assertEqual(wl.DEFAULT_PATH.name, "watchlist.json")
        self.assertEqual(Watchlist.load().data, W.data)


class SharedCasesTest(unittest.TestCase):
    """案例與舊系統、前端共用(tests/fixtures/watchlist_cases.json)。"""

    def test_shared_cases(self):
        cases = json.loads((ROOT / "tests" / "fixtures" / "watchlist_cases.json").read_text(encoding="utf-8"))["cases"]
        self.assertGreaterEqual(len(cases), 30)
        for case in cases:
            with self.subTest(text=case["text"]):
                self.assertEqual(case["ids"], ids(W.match(case["text"])))

    def test_zh_exclude_never_masks_the_full_company_name(self):
        for g in DATA["groups"]:
            for c in g["companies"]:
                for phrase in (x for x in c.get("zh_exclude", []) if x.strip()):
                    with self.subTest(company=c["id"], phrase=phrase):
                        self.assertNotIn(phrase, c["zh"])
                        self.assertTrue(any(a in phrase for a in c["aliases_zh"]), f"{phrase!r} 不含任何別名")


class AliasTest(unittest.TestCase):
    def test_same_name_foreign_company_does_not_match(self):
        for text in ("Quanta Services named on a ransomware leak site", "Quanta Magazine covers post-quantum cryptography"):
            with self.subTest(text=text):
                self.assertEqual([], W.match(text))

    def test_genuine_quanta_references_still_match(self):
        for text in ("Quanta Computer confirms a security incident", "Quanta hit by Qilin ransomware", "廣達遭勒索軟體攻擊"):
            with self.subTest(text=text):
                self.assertEqual(["quanta"], ids(W.match(text)))

    def test_mixed_mention_keeps_the_watchlist_company(self):
        self.assertEqual(["quanta"], ids(W.match("Quanta Services and Quanta Computer both filed reports")))

    def test_english_alias_boundaries_are_ascii(self):
        self.assertEqual(["asus"], ids(W.match("ASUS遭駭")))               # 緊貼中文字也算邊界
        self.assertEqual([], W.match("Wasuste"))
        self.assertEqual(["asus"], ids(W.match("asus.")))

    def test_hit_rows_have_the_spec_fields(self):
        hit = W.match("TSMC supply chain")[0]
        self.assertEqual(hit, {"sector": "semiconductor", "id": "tsmc", "zh": "台積電", "en": "TSMC", "ticker": "2330",
                               "sub": "foundry"})
        self.assertEqual(W.match("Quanta")[0], {"sector": "big5", "id": "quanta", "zh": "廣達電腦", "en": "Quanta Computer",
                                                  "ticker": "2382"})

    def test_no_duplicates_and_empty_inputs(self):
        self.assertEqual(ids(W.match("Quanta Quanta 廣達 Quanta Computer")), ["quanta"])
        for empty in ("", None, 0, [], "   "):
            self.assertEqual(W.match(empty), [], repr(empty))

    def test_order_follows_the_dataset(self):
        self.assertEqual(ids(W.match("Pegatron and Quanta and Compal")), ["quanta", "compal", "pegatron"])


class VictimMatchingTest(unittest.TestCase):
    def test_official_domains_including_subdomains_and_cctld_suffixes(self):
        for name in ("quantatw.com", "QUANTATW.COM", "mail.quantatw.com", "https://www.quantatw.com/news"):
            with self.subTest(name=name):
                self.assertEqual(["quanta"], ids(W.match(name, victim=True)))
        self.assertEqual(["novatek"], ids(W.match("NOVATEK.COM.TW", victim=True)))          # .com.tw 取三層
        self.assertEqual([], W.match("quantatw.com"))                      # 新聞全文不認網域
        self.assertEqual([], W.match("notquantatw.com", victim=True))

    def test_whole_name_abbreviations_only_for_victims(self):
        self.assertEqual(["umc"], ids(W.match("UMC", victim=True)))
        self.assertEqual(["umc"], ids(W.match("UMC Inc.", victim=True)))     # 法律形式後綴不影響整名相符
        self.assertEqual([], W.match("UMC Health System", victim=True))      # 不是整名相符
        self.assertEqual([], W.match("UMC Health System"))                   # 新聞全文:縮寫不是別名
        msi = [c for g in DATA["groups"] for c in g["companies"] if "MSI" in c.get("victim_aliases", [])]
        self.assertTrue(msi)
        self.assertEqual([msi[0]["id"]], ids(W.match("MSI", victim=True)))
        self.assertEqual([], W.match("MSI released a new laptop"))

    def test_victim_aliases_are_never_used_for_full_text_news_matching(self):
        for g in DATA["groups"]:
            for c in g["companies"]:
                for alias in c.get("victim_aliases", []):
                    if alias.lower() in {a.lower() for a in c["aliases_en"]} or alias in c["aliases_zh"]:
                        continue                                              # 本來就是全文別名的不在此限
                    with self.subTest(company=c["id"], alias=alias):
                        self.assertNotIn(c["id"], ids(W.match(f"{alias} announced a new product")))


class HelpersTest(unittest.TestCase):
    def test_registrable_domain(self):
        for host, want in (("www.quantatw.com", "quantatw.com"), ("a.b.largan.com.tw", "largan.com.tw"),
                           ("example.co.jp", "example.co.jp"), ("example.com", "example.com"), ("localhost", ""),
                           ("", ""), (None, ""), (".example.com.", "example.com"), ("a.b.c.d.example.org", "example.org")):
            self.assertEqual(wl.registrable_domain(host), want, host)

    def test_second_level_suffix_only_applies_under_a_two_letter_cctld(self):
        self.assertEqual(wl.registrable_domain("a.com.org"), "com.org")          # org 不是 ccTLD
        self.assertEqual(wl.registrable_domain("a.com.tw"), "a.com.tw")
        self.assertEqual(wl.registrable_domain("a.org.uk"), "a.org.uk")
        self.assertEqual(wl.registrable_domain("a.co.jp"), "a.co.jp")
        self.assertEqual(wl.registrable_domain("a.b.edu.tw"), "b.edu.tw")
        self.assertEqual(wl.registrable_domain("a.ac.jp"), "a.ac.jp")
        self.assertEqual(wl.registrable_domain("a.gov.net"), "gov.net")

    def test_victim_domains(self):
        self.assertEqual(wl.victim_domains("see mail.quantatw.com and LARGAN.COM.TW"), {"quantatw.com", "largan.com.tw"})
        self.assertEqual(wl.victim_domains("no host here"), set())
        self.assertEqual(wl.victim_domains(None), set())

    def test_whole_name(self):
        self.assertEqual(wl.whole_name("UMC, Inc."), "umc")
        self.assertEqual(wl.whole_name("ASE Technology Holding"), "ase technology holding")   # 刻意不去 technology
        self.assertEqual(wl.whole_name("聯電 股份有限公司"), "聯電 股份有限公司")
        self.assertEqual(wl.whole_name(None), "")
        self.assertEqual(wl.whole_name("A   B\tC"), "a b c")                                  # 空白收攏
        self.assertEqual(wl.whole_name("  Acme,   Inc  "), "acme")

    def test_ascii_regex_makes_word_boundaries_ascii(self):
        import re
        pat = re.compile(wl.ascii_regex(r"\blng\b"), re.I)
        self.assertTrue(pat.search("Novatek遭駭 lng終端"))               # Python 預設的 \b 會認為這裡不是邊界
        self.assertFalse(pat.search("lngs"))
        self.assertEqual(wl.ascii_regex(r"[\w]\d\W"), "[A-Za-z0-9_][0-9][^A-Za-z0-9_]")
        self.assertEqual(wl.ascii_regex(r"\Bab"), r"(?:(?<=[A-Za-z0-9_])(?=[A-Za-z0-9_])|(?<![A-Za-z0-9_])(?![A-Za-z0-9_]))ab")
        self.assertEqual(wl.ascii_regex(r"a\.b\\"), r"a\.b\\")
        self.assertEqual(wl.ascii_regex("trailing\\"), "trailing\\")

    def test_en_exclude_regex_uses_ascii_semantics(self):
        self.assertEqual([], ids(W.match("500 gigabytes of data stolen")))
        self.assertEqual(["gigabyte"], ids(W.match("GIGABYTE confirms breach")))
        self.assertEqual([], ids(W.match("Russia's Novatek LNG project")))
        self.assertEqual([], ids(W.match("Novatek遭駭 lng終端")))     # ASCII 語意:lng 後接中文字仍是字詞邊界,所以被排除
        self.assertEqual(["novatek"], ids(W.match("Novatek遭駭")))


class KeywordTest(unittest.TestCase):
    def test_ascii_keywords_use_word_boundaries_and_cjk_use_substrings(self):
        self.assertTrue(W.kw_hit("OT security for ICS networks", "ot"))        # ics 以字詞邊界比對
        self.assertFalse(W.kw_hit("Taiwan electronics expo", "ot"))        # 'ics' 不得誤中 'electronics'
        self.assertTrue(W.kw_hit("臺灣廠商遭駭", "taiwan"))
        self.assertTrue(W.kw_hit("A TAIWAN company", "taiwan"))
        self.assertFalse(W.kw_hit("", "taiwan"))
        self.assertTrue(W.kw_hit("Fortinet FortiGate VPN flaw", "edge"))
        self.assertFalse(W.kw_hit("payment gateway outage", "edge"))
        self.assertTrue(W.kw_hit("Windows Server patch", "msft") or W.kw_hit("Microsoft Exchange", "msft"))

    def test_unknown_or_non_list_keys_raise(self):
        for key in ("sector", "nope", "", None):
            with self.assertRaises(KeyError):
                W.kw_hit("x", key)

    def test_sector_keywords_need_taiwan_unless_structurally_established(self):
        self.assertEqual(W.sector_match("A semiconductor foundry was hit by ransomware"), [])
        self.assertEqual(W.sector_match("A Taiwan semiconductor foundry was hit"), ["semiconductor"])
        self.assertEqual(W.sector_match("A semiconductor foundry was hit", tw=True), ["semiconductor"])
        self.assertEqual(W.sector_match("臺灣晶片大廠遭攻擊"), ["semiconductor"])
        self.assertEqual(W.sector_match("Taiwan odmx plant"), [])          # 英文以字詞邊界,'odmx' 不中 'odm'
        self.assertEqual(W.sector_match("Taiwan ODM maker hit"), ["electronics"])
        self.assertEqual(W.sector_match("Taiwan news", tw=False), [])

    def test_caches_belong_to_the_object(self):
        other = Watchlist(mini())
        self.assertTrue(W.kw_hit("臺灣", "taiwan"))
        self.assertTrue(other.kw_hit("taiwan", "taiwan"))
        self.assertFalse(other.kw_hit("SCADA", "ot"))
        self.assertTrue(W.kw_hit("SCADA", "ot"))


class ValidateTest(unittest.TestCase):
    def mutate(self, fn):
        data = json.loads(json.dumps(DATA))
        fn(data)
        return wl.validate(data)

    def test_good_dataset_has_no_problems(self):
        self.assertEqual(wl.validate(DATA), [])
        self.assertEqual(wl.validate(mini()), [])

    def test_each_kind_of_problem_is_reported(self):
        cases = {
            "schemaVersion 必須為 1": lambda d: d.__setitem__("schemaVersion", 2),
            "groups 必須是至少一個群組的清單": lambda d: d.__setitem__("groups", []),
            "群組缺少 id": lambda d: d["groups"][0].pop("id"),
            "群組 id 重複:big5": lambda d: d["groups"][1].__setitem__("id", "big5"),
            "big5:缺少 kpiKey": lambda d: d["groups"][0].pop("kpiKey"),
            "big5:kpiKey 不得為保留字 ransomLeak": lambda d: d["groups"][0].__setitem__("kpiKey", "ransomLeak"),
            "big5:kpiKey 不得為保留字 unverified": lambda d: d["groups"][0].__setitem__("kpiKey", "unverified"),
            "semiconductor:kpiKey 重複 big5": lambda d: d["groups"][1].__setitem__("kpiKey", "big5"),
            "big5:缺少 zh": lambda d: d["groups"][0].pop("zh"),
            "big5:companies 必須是清單": lambda d: d["groups"][0].__setitem__("companies", {}),
            "big5:公司缺少 id": lambda d: d["groups"][0]["companies"][0].pop("id"),
            "公司 id 重複:quanta": lambda d: d["groups"][0]["companies"][1].__setitem__("id", "quanta"),
            "quanta:缺少 en": lambda d: d["groups"][0]["companies"][0].__setitem__("en", "  "),
            "quanta:aliases_en 必須是字串清單": lambda d: d["groups"][0]["companies"][0].__setitem__("aliases_en", "quanta"),
            "quanta:domains 必須是字串清單": lambda d: d["groups"][0]["companies"][0].__setitem__("domains", [1]),
            "big5:suppressKeywordOnly 指向不存在的群組 nope": lambda d: d["groups"][0].__setitem__("suppressKeywordOnly", ["nope"]),
            "big5:suppressKeywordOnly 必須是字串清單": lambda d: d["groups"][0].__setitem__("suppressKeywordOnly", "electronics"),
            "big5:suppressKeywordOnly 不得指向自己": lambda d: d["groups"][0].__setitem__("suppressKeywordOnly", ["big5"]),
            "keywords 必須是物件": lambda d: d.__setitem__("keywords", []),
            "keywords 缺少 edge": lambda d: d["keywords"].pop("edge"),
            "keywords.taiwan 必須是字串清單": lambda d: d["keywords"].__setitem__("taiwan", "taiwan"),
            "keywords.sector 必須是物件": lambda d: d["keywords"].__setitem__("sector", []),
            "keywords.sector 指向不存在的群組 nope": lambda d: d["keywords"]["sector"].__setitem__("nope", {"en": [], "zh": []}),
            "keywords.sector.electronics 必須有 en 與 zh 清單": lambda d: d["keywords"]["sector"].__setitem__("electronics", {"en": []}),
        }
        for want, fn in cases.items():
            with self.subTest(want):
                self.assertIn(want, self.mutate(fn))

    def test_non_dict_is_rejected(self):
        for bad in (None, [], "x", 5):
            self.assertEqual(wl.validate(bad), ["名單不是物件"])

    def test_constructor_refuses_a_bad_dataset(self):
        with self.assertRaises(ValueError) as cm:
            Watchlist({"schemaVersion": 1, "groups": []})
        self.assertIn("監控名單不合格", str(cm.exception))

    def test_name_to_id_for_manual_confirmations(self):
        self.assertEqual(W.name_to_id["quanta"], "quanta")
        self.assertEqual(W.name_to_id["廣達"], "quanta")
        self.assertEqual(W.name_to_id["umc"], "umc")
        self.assertEqual(W.name_to_id["quanta computer"], "quanta")
        self.assertEqual(W.name_to_id["micro-star"], "msi")                     # victim_aliases 也能登錄確認


class GenericGroupsTest(unittest.TestCase):
    """群組數量不限、名稱不寫死(§5.8):換一份名單,比對與 meta 跟著變。"""

    def test_a_different_dataset_changes_everything(self):
        other = Watchlist(mini(aliases_en=["acme"], domains=["acme.example"], victim_aliases=["ACM"]))
        self.assertEqual(ids(other.match("Acme hit by ransomware")), ["acme"])
        self.assertEqual(ids(other.match("ACM", victim=True)), ["acme"])
        self.assertEqual(ids(other.match("acme.example", victim=True)), ["acme"])
        self.assertEqual(other.match("Quanta"), [])
        self.assertEqual(other.meta, [{"id": "g", "kpiKey": "k", "zh": "群", "en": "G", "subsectors": [], "companies": 1,
                                       "members": [{"id": "acme", "zh": "艾克美", "en": "Acme"}]}])   # 別名、網域不外流
        self.assertEqual(other.match("Acme")[0]["sector"], "g")

    def test_english_aliases_match_case_insensitively_even_if_written_in_capitals(self):
        other = Watchlist(mini(aliases_en=["ACME Corp"]))
        self.assertEqual(ids(other.match("acme corp was hit")), ["acme"])
        self.assertEqual(ids(other.match("Acme CORP was hit")), ["acme"])

    def test_zh_exclude_masks_longest_phrases_first(self):
        other = Watchlist(mini(aliases_en=[], aliases_zh=["甲"], zh_exclude=["乙", "甲乙丙"]))   # 短的排在前面,仍要先遮蔽長的
        self.assertEqual(other.match("甲乙丙"), [])
        self.assertEqual(ids(other.match("甲乙")), ["acme"])

    def test_zh_exclude_does_not_glue_the_neighbours_together(self):
        other = Watchlist(mini(aliases_en=[], aliases_zh=["甲乙"], zh_exclude=["丙"]))
        self.assertEqual(other.match("甲丙乙"), [])                  # 遮掉「丙」後不得變成「甲乙」而誤中
        self.assertEqual(ids(other.match("甲乙")), ["acme"])

    def test_en_exclude_and_zh_exclude(self):
        other = Watchlist(mini(aliases_en=["acme"], aliases_zh=["艾克"], en_exclude=["acme services"], zh_exclude=["艾克斯"]))
        self.assertEqual(other.match("Acme Services Ltd"), [])
        self.assertEqual(ids(other.match("Acme Services and Acme")), ["acme"])
        self.assertEqual(other.match("艾克斯公司"), [])
        self.assertEqual(ids(other.match("艾克遭駭")), ["acme"])


if __name__ == "__main__":
    unittest.main()
