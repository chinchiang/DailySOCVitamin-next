"""標籤、受害歸屬與事件語意(SPEC §6.1、§6.2、§6.3;INV-12;AC-R11、AC-R13、AC-R14)。"""
import copy
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import judgment as jd  # noqa: E402
from collector.judgment import JudgmentContext, judge_tags  # noqa: E402
from collector.source_ledger import Ledger  # noqa: E402
from collector.watchlist import Watchlist  # noqa: E402

WL = Watchlist.load()
EMPTY_LEDGER = Ledger({})
CTX = JudgmentContext(WL, EMPTY_LEDGER)


def news(title, summary=None, **extra):
    item = {"id": "n1", "title": title, "summary": title if summary is None else summary, "assets": "",
            "tags": [], "sourceKey": "news_bleeping", "tier": 6}
    item.update(extra)
    return item


def leak_site(victim, summary="", group="qilin", title=None, **extra):
    item = {"id": "d1", "title": title if title is not None else f"{victim} — claimed by {group}", "summary": summary,
            "assets": "", "tags": ["darkweb", "ransom", "leak"], "sourceKey": "ransomware_live", "tier": 5,
            "victimName": victim, "group": group}
    item.update(extra)
    return item


def ids(companies):
    return [c["id"] for c in companies]


class ContextTest(unittest.TestCase):
    def test_a_round_has_exactly_one_watchlist_shared_by_prefilter_and_judgment(self):
        ctx = JudgmentContext(Watchlist.load(), EMPTY_LEDGER)
        calls = []
        real = ctx.watchlist.match

        def spy(text, victim=False):
            calls.append(text)
            return real(text, victim=victim)
        with mock.patch.object(ctx.watchlist, "match", side_effect=spy):
            self.assertTrue(jd.news_relevant("Quanta hit by ransomware", ctx.watchlist))     # 預先過濾
            judged = judge_tags(news("Quanta hit by ransomware"), ctx)                      # 判定
        self.assertGreaterEqual(len(calls), 2)
        self.assertEqual(ids(judged["matchedCompanies"]), ["quanta"])
        # 兩邊換成另一份名單,結果會跟著變:證明它們讀的不是各自的全域
        other = JudgmentContext(Watchlist({"schemaVersion": 1, "groups": [
            {"id": "g", "kpiKey": "k", "zh": "群", "en": "G", "subsectors": [], "companies": [
                {"id": "zeta", "zh": "澤塔", "en": "Zeta", "aliases_zh": [], "aliases_en": ["zeta"], "domains": []}]}],
            "keywords": {"sector": {}, "msft": [], "taiwan": [], "ransom": ["ransomware"], "ot": [], "edge": []}}), EMPTY_LEDGER)
        self.assertEqual(ids(judge_tags(news("Quanta hit by ransomware"), other)["matchedCompanies"]), [])
        self.assertEqual(ids(judge_tags(news("Zeta hit by ransomware"), other)["matchedCompanies"]), ["zeta"])
        self.assertTrue(jd.news_relevant("Quanta breached by hackers", ctx.watchlist))
        self.assertFalse(jd.news_relevant("Quanta breached by hackers", other.watchlist))   # 另一份名單沒有 Quanta,關鍵字也不同

    def test_the_context_is_immutable(self):
        with self.assertRaises(Exception):
            CTX.watchlist = None


class NewsRelevanceTest(unittest.TestCase):
    def test_needs_security_semantics_and_a_relevance_signal(self):
        for text in ("Quanta hit by ransomware", "臺灣廠商遭勒索軟體攻擊", "Siemens PLC vulnerability exploited",
                     "Ransomware gang leaks data"):
            self.assertTrue(jd.news_relevant(text, WL), text)
        for text in ("Quanta unveils new server", "Cyber attack hits a French retailer", "", "今天天氣很好"):
            self.assertFalse(jd.news_relevant(text, WL), text)

    def test_each_relevance_signal_alone_is_enough(self):
        self.assertTrue(jd.news_relevant("Cyberattack disrupts Quanta production", WL))             # 名單 + cyber
        self.assertTrue(jd.news_relevant("Taiwan police arrest hackers", WL))                       # 只有臺灣關鍵字
        self.assertTrue(jd.news_relevant("Hackers target SCADA systems in Europe", WL))             # 只有 OT 關鍵字
        self.assertTrue(jd.news_relevant("Qilin ransomware hits a hospital", WL))                   # 只有勒索關鍵字
        self.assertFalse(jd.news_relevant("Hackers target a hospital", WL))

    def test_security_pattern_is_case_insensitive_and_bounded(self):
        self.assertTrue(jd.SECURITY_SEMANTIC_PAT.search("RANSOMWARE"))
        self.assertTrue(jd.SECURITY_SEMANTIC_PAT.search("CVE-2026-1234"))
        self.assertFalse(jd.SECURITY_SEMANTIC_PAT.search("a lovely day"))


class AttributionTest(unittest.TestCase):
    def test_summary_mention_is_not_the_victim_ac_r13(self):
        """AC-R13:標題「Foxconn hit by ransomware」,摘要順帶提及 Quanta → 受害公司只歸 Foxconn,KPI 不得同時計入電子五哥。"""
        item = judge_tags(news("Foxconn hit by ransomware",
                               "Foxconn hit by ransomware. Servers are assembled by Quanta and others."), CTX)
        self.assertEqual(sorted(ids(item["matchedCompanies"])), ["foxconn", "quanta"])      # 顯示用:全部命中
        self.assertEqual(ids(jd.victim_companies(item, CTX)), ["foxconn"])
        self.assertEqual(jd.victim_sectors(item, CTX), ["electronics"])                     # 不含 big5
        self.assertIn("big5", item["sectors"])                                              # 提及者仍在 sectors(顯示/範圍)

    def test_leak_site_victims_are_not_narrowed_to_the_title(self):
        joint = judge_tags(leak_site("Quanta Computer / Compal Electronics joint venture", title="Quanta JV — claimed by akira"), CTX)
        self.assertEqual(sorted(ids(joint["matchedCompanies"])), ["compal", "quanta"])
        self.assertEqual(sorted(ids(jd.victim_companies(joint, CTX))), ["compal", "quanta"])      # 由 victimName 結構性確立
        only_name = {"tags": [], "victimName": "x", "title": "Quanta statement",
                     "matchedCompanies": [{"id": "quanta", "sector": "big5"}, {"id": "compal", "sector": "big5"}]}
        self.assertEqual(ids(jd.victim_companies(only_name, CTX)), ["quanta", "compal"])          # 有 victimName 也不縮
        darkweb = dict(only_name, victimName=None, tags=["darkweb"])
        self.assertEqual(ids(jd.victim_companies(darkweb, CTX)), ["quanta", "compal"])

    def test_victim_sectors_include_keyword_sectors(self):
        item = judge_tags(news("Taiwan chipmaker hit by ransomware"), CTX)
        self.assertEqual(item["matchedCompanies"], [])
        self.assertEqual(jd.victim_sectors(item, CTX), ["semiconductor"])
        both = judge_tags(news("Taiwan chipmaker TSMC hit by ransomware"), CTX)
        self.assertEqual(jd.victim_sectors(both, CTX), ["semiconductor"])
        self.assertEqual(jd.victim_sectors(news("A chipmaker hit"), CTX), [])

    def test_sectors_are_sorted_deterministically(self):
        groups = [{"id": f"g{n}", "kpiKey": f"k{n}", "zh": "群", "en": "G", "subsectors": [], "companies": [
            {"id": f"c{n}", "zh": f"公司{n}", "en": f"Corp{n}", "aliases_zh": [], "aliases_en": [f"corp{n}"], "domains": []}]}
            for n in (8, 3, 6, 1, 7, 2, 5, 4)]
        ctx = JudgmentContext(Watchlist({"schemaVersion": 1, "groups": groups, "keywords": {
            "sector": {}, "msft": [], "taiwan": [], "ransom": ["ransomware"], "ot": [], "edge": []}}), EMPTY_LEDGER)
        text = " ".join(f"corp{n}" for n in (8, 3, 6, 1, 7, 2, 5, 4)) + " ransomware"
        self.assertEqual(judge_tags(news(text), ctx)["sectors"], [f"g{n}" for n in range(1, 9)])

    def test_victim_falls_back_to_all_hits_when_the_title_names_nobody(self):
        item = judge_tags(news("Taiwanese manufacturers hit by ransomware", "Quanta and Compal were affected."), CTX)
        self.assertEqual(ids(jd.victim_companies(item, CTX)), ["quanta", "compal"])

    def test_leak_site_description_never_matches_ac_r14(self):
        """AC-R14:Ransomware.live 貼文簡介列出「serving Foxconn and Quanta」,受害者是無關公司 → 不命中監控名單。"""
        item = judge_tags(leak_site("Totally Unrelated Co", summary="We serve customers like Foxconn and Quanta Computer.",
                                    title="Totally Unrelated Co — claimed by qilin"), CTX)
        self.assertEqual(item["matchedCompanies"], [])
        self.assertEqual(jd.victim_companies(item, CTX), [])
        self.assertNotIn("taiwan", item["tags"])

    def test_blank_victim_name_looks_only_at_the_title(self):
        for blank in ("", "   ", None):
            item = judge_tags(leak_site(blank, summary="serving Foxconn and Quanta", title="Mystery Co — claimed by akira"), CTX)
            self.assertEqual(item["matchedCompanies"], [], repr(blank))
        titled = judge_tags(leak_site("", summary="nobody", title="Quanta Computer — claimed by akira"), CTX)
        self.assertEqual(ids(titled["matchedCompanies"]), ["quanta"])

    def test_leak_site_victim_name_matches_by_name_alias_and_domain(self):
        for victim, want in (("Quanta Computer Inc.", ["quanta"]), ("quantatw.com", ["quanta"]), ("UMC", ["umc"]),
                             ("台積電", ["tsmc"]), ("Unrelated", [])):
            with self.subTest(victim=victim):
                self.assertEqual(ids(judge_tags(leak_site(victim), CTX)["matchedCompanies"]), want)

    def test_leak_site_victim_name_wins_over_a_misleading_title(self):
        item = judge_tags(leak_site("Unrelated", title="Quanta Computer — claimed by akira"), CTX)
        self.assertEqual(item["matchedCompanies"], [])

    def test_victim_aliases_are_not_used_for_news_full_text(self):
        self.assertEqual(judge_tags(news("UMC Health System hit by ransomware"), CTX)["matchedCompanies"], [])
        self.assertEqual(ids(judge_tags(news("UMC", "x"), CTX)["matchedCompanies"]), [])

    def test_unrelated_companies_are_not_attributed(self):
        item = judge_tags(news("Quanta Services named on a ransomware leak site"), CTX)
        self.assertEqual(item["matchedCompanies"], [])

    def test_sectors_come_from_matched_companies_and_keywords(self):
        item = judge_tags(news("Taiwan chipmaker hit by ransomware"), CTX)
        self.assertEqual((item["matchedCompanies"], item["sectors"]), ([], ["semiconductor"]))
        item = judge_tags(news("Quanta hit by ransomware"), CTX)
        self.assertEqual(item["sectors"], ["big5"])
        self.assertEqual(judge_tags(news("A chipmaker hit by ransomware"), CTX)["sectors"], [])        # 沒有臺灣關聯
        tw = judge_tags(leak_site("Unlisted Fab", summary="a semiconductor fab", victimCountry="TW"), CTX)
        self.assertEqual(tw["sectors"], ["semiconductor"])                                         # 結構化的 TW 國別


class TagsTest(unittest.TestCase):
    def tags(self, item):
        return judge_tags(item, CTX)["tags"]

    def test_source_default_tags_are_kept_and_derived_tags_added(self):
        t = self.tags(news("Quanta hit by ransomware", tags=["leak"]))
        self.assertEqual(t[0], "leak")
        self.assertTrue({"taiwan", "ransom"} <= set(t))

    def test_taiwan_tag(self):
        self.assertIn("taiwan", self.tags(news("臺灣廠商遭駭")))
        self.assertIn("taiwan", self.tags(news("Quanta hit")))
        self.assertNotIn("taiwan", self.tags(news("A French retailer hit by ransomware")))

    def test_source_default_taiwan_tag_does_not_establish_content_relevance(self):
        item = news("CISA updates Medusa ransomware guidance", tags=["taiwan"], sourceKey="twcert_news")
        self.assertFalse(jd.taiwan_content(item, CTX))                     # 來源預設標籤不算
        self.assertTrue(jd.taiwan_content(dict(item, title="臺灣廠商遭勒索"), CTX))
        self.assertTrue(jd.taiwan_content({"sourceKey": "twcert", "title": "x"}, CTX))       # TVN 依定義涉臺
        self.assertTrue(jd.taiwan_content({"title": "x", "victimCountry": "TW"}, CTX))
        self.assertTrue(jd.taiwan_content({"title": "x", "matchedCompanies": [{"id": "quanta"}]}, CTX))

    def test_every_china_marker_overrides_a_tw_country_tag(self):
        for marker in ("in China", "China-based", "a Chinese company", "位於中國的廠商", "中國企業"):
            with self.subTest(marker=marker):
                self.assertFalse(jd.country_tw({"victimCountry": "TW"}, f"Acme is {marker}", CTX))
        self.assertTrue(jd.country_tw({"victimCountry": "TW"}, "Acme is a supplier", CTX))
        self.assertTrue(jd.country_tw({"victimCountry": "TW"}, "Acme is China-based with Taiwan plants", CTX))   # 同時寫臺灣:採信
        self.assertEqual(jd.CHINA_MARKERS, ("in china", "china-based", "chinese company", "位於中國", "中國企業"))

    def test_country_tw_is_ignored_when_the_text_says_a_china_company(self):
        base = news("Acme Electronics hit", "Acme is a China-based supplier.", victimCountry="TW")
        self.assertNotIn("taiwan", self.tags(base))
        self.assertIn("taiwan", self.tags(dict(base, summary="Acme is a supplier.")))
        self.assertIn("taiwan", self.tags(dict(base, summary="Acme is a China-based supplier with Taiwan plants.")))
        self.assertFalse(jd.country_tw({"victimCountry": "US"}, "Taiwan", CTX))

    def test_ot_msft_ransom_tags(self):
        self.assertIn("ot", self.tags(news("Siemens SCADA flaw")))
        self.assertIn("msft", self.tags(news("Windows Server update")))
        self.assertIn("msft", self.tags(news("Patch Tuesday", sourceKey="psirt_msrc")))
        self.assertIn("ransom", self.tags(news("Qilin ransomware campaign")))
        self.assertNotIn("ransom", self.tags(news("Quarterly earnings")))

    def test_tags_are_not_duplicated_and_the_input_is_untouched(self):
        item = news("Quanta ransomware", tags=["taiwan", "ransom"])
        snapshot = copy.deepcopy(item)
        out = judge_tags(item, CTX)
        self.assertEqual(item, snapshot)
        self.assertEqual(len(out["tags"]), len(set(out["tags"])))
        self.assertIsNot(out["tags"], item["tags"])
        self.assertEqual(judge_tags(out, CTX)["tags"], out["tags"])                  # 冪等

    def test_missing_fields_do_not_crash(self):
        for item in ({}, {"title": None, "summary": None}, {"tags": None}, {"title": "x"}):
            out = judge_tags(item, CTX)
            self.assertEqual(out["matchedCompanies"], [])
            self.assertIsInstance(out["tags"], list)


class VulnTagTest(unittest.TestCase):
    """漏洞公告不等於遭駭事件;遭駭事件的標題常一併點名被利用的漏洞,不得因此降級。"""

    def test_breach_report_naming_the_exploited_flaw_stays_an_incident(self):
        for title in ("廣達電腦遭 Qilin 勒索,駭客利用 Fortinet 漏洞入侵",
                      "Quanta Computer hit by Qilin ransomware after exploiting CVE-2026-1234"):
            with self.subTest(title=title):
                item = judge_tags(news(title), CTX)
                self.assertNotIn("vuln", item["tags"])
                self.assertTrue(jd.is_incident(item, CTX))

    def test_pure_vulnerability_advisory_is_tagged_vuln(self):
        for title in ("ASUS 路由器漏洞遭勒索集團利用,籲盡速更新", "TSMC supplier software vulnerability CVE-2026-2222 patched",
                      "Critical Fortinet vulnerability being exploited in the wild",
                      "ASUS Control Center Flaw Allows Attackers to Gain Full Admin Control of the System"):
            with self.subTest(title=title):
                item = judge_tags(news(title), CTX)
                self.assertIn("vuln", item["tags"])
                self.assertFalse(jd.is_incident(item, CTX))

    def test_leak_site_claim_is_not_downgraded_by_a_cve_in_the_post_title(self):
        item = judge_tags(leak_site("Quanta Computer", title="Quanta Computer — 遭 clop 勒索集團公布於 leak site(CVE-2026-3333)",
                                    group="clop"), CTX)
        self.assertNotIn("vuln", item["tags"])

    def test_structural_victims_are_never_tagged_vuln_by_their_title(self):
        item = judge_tags(leak_site("Unrelated Co", title="Unrelated Co — claimed by clop (CVE-2026-3333)", group="clop"), CTX)
        self.assertEqual(item["matchedCompanies"], [])
        self.assertNotIn("vuln", item["tags"])
        routers = judge_tags(leak_site("Quanta Computer", title="Quanta Computer routers hacked — claimed by akira"), CTX)
        self.assertNotIn("vuln", routers["tags"])

    def test_product_level_compromise_is_treated_like_a_vulnerability(self):
        item = judge_tags(news("Thousands of ASUS routers hacked in botnet campaign"), CTX)
        self.assertIn("vuln", item["tags"])
        self.assertFalse(jd.is_incident(item, CTX))
        server = judge_tags(news("Hackers breach ASUS servers and steal source code"), CTX)
        self.assertNotIn("vuln", server["tags"])
        self.assertTrue(jd.is_incident(server, CTX))

    def test_product_level_needs_the_title_to_name_a_watchlist_company(self):
        generic = judge_tags(news("Botnet hijacked thousands of routers worldwide"), CTX)
        self.assertEqual(generic["matchedCompanies"], [])
        self.assertNotIn("vuln", generic["tags"])                         # 沒點名監控名單公司:不是「廠商產品」層級
        named = judge_tags(news("Botnet hijacked thousands of ASUS routers worldwide"), CTX)
        self.assertIn("vuln", named["tags"])
        summary_only = judge_tags(news("Botnet hijacked thousands of routers worldwide", "Most were ASUS models."), CTX)
        self.assertNotIn("vuln", summary_only["tags"])                    # 只有摘要點名也不算

    def test_vuln_source_tag_survives_and_is_not_duplicated(self):
        item = judge_tags(news("CVE-2026-1 in Windows", tags=["vuln"]), CTX)
        self.assertEqual(item["tags"].count("vuln"), 1)

    def test_no_named_victim_means_vuln_even_if_the_title_sounds_like_an_incident(self):
        item = judge_tags(news("Hackers breached through CVE-2026-9999 at a retailer"), CTX)
        self.assertIn("vuln", item["tags"])


class IncidentTest(unittest.TestCase):
    NOT_INCIDENTS = [
        "These near-mint ASUS Chromebook refurbs are only $145",
        "Taiwan Charges 9 Over Illegal AI Server Exports to China, Including Nvidia and Super Micro Staff",
        "ASUS Control Center Flaw Allows Attackers to Gain Full Admin Control of the System",
        "GEEKOM Mini PC Realtek LAN Driver Package Found Infected With Asruex Trojan",
    ]

    def test_mentions_are_not_incidents_even_when_the_summary_names_a_company(self):
        for title in self.NOT_INCIDENTS:
            with self.subTest(title=title):
                item = judge_tags(news(title, summary=title + " Servers were assembled by Wistron and ASUS partners."), CTX)
                self.assertTrue(item["matchedCompanies"] or item["sectors"], "fixture must be in watchlist scope")
                self.assertFalse(jd.is_incident(item, CTX))

    def test_real_breaches_count(self):
        for title in ("廣達電腦遭 Qilin 勒索軟體攻擊,產線受影響", "ASUS confirms data breach after hackers steal customer records",
                      "仁寶遭駭客利用 VPN 漏洞入侵,客戶資料外洩", "Taiwanese chipmaker hit by ransomware"):
            with self.subTest(title=title):
                self.assertTrue(jd.is_incident(judge_tags(news(title), CTX), CTX))

    def test_structural_victims_are_incidents(self):
        self.assertTrue(jd.is_incident(judge_tags(leak_site("Anything"), CTX), CTX))
        self.assertTrue(jd.is_incident({"tags": ["darkweb"], "title": "x"}, CTX))
        self.assertTrue(jd.is_incident({"victimName": "x", "title": "y"}, CTX))

    def test_summary_victim_semantics_need_a_title_naming_the_company_and_a_strict_summary(self):
        title_named = news("Quanta statement", "Quanta suffered a ransomware attack last week.")
        self.assertTrue(jd.is_incident(judge_tags(title_named, CTX), CTX))
        hypothetical = news("Quanta statement", "A flaw could let attackers breach servers at Quanta.")
        self.assertFalse(jd.is_incident(judge_tags(hypothetical, CTX), CTX))
        not_in_title = news("Telegram backdoor found", "The backdoor was a breach of trust; ASUS was mentioned in passing.")
        self.assertFalse(jd.is_incident(judge_tags(not_in_title, CTX), CTX))

    def test_a_news_claim_is_an_incident_claim(self):
        item = judge_tags(news("Qilin claims attack on Inventec"), CTX)
        self.assertTrue(jd.is_incident(item, CTX))

    def test_a_news_claim_alone_makes_it_an_incident_claim(self):
        item = judge_tags(news("Akira lists Inventec on its leak site"), CTX)
        self.assertFalse(jd.victim_semantics(item["title"]))                 # 標題本身沒有受害措辭
        self.assertTrue(jd.is_incident(item, CTX))                            # 但宣稱即「點名的公司遭害」的主張

    def test_title_with_victim_semantics_but_no_named_company_needs_a_sector_description(self):
        # 標題沒點名監控名單公司、摘要才提到 Realtek:不得因此成為 Realtek 遭駭
        item = judge_tags(news("Hackers breached a Taiwan supplier", "The malware abused vulnerable Realtek software."), CTX)
        self.assertEqual(ids(item["matchedCompanies"]), ["realtek"])
        self.assertFalse(jd.is_incident(item, CTX))
        sector = judge_tags(news("Taiwanese chipmaker hit by ransomware", "The malware abused vulnerable Realtek software."), CTX)
        self.assertTrue(jd.is_incident(sector, CTX))                          # 以產業別描述受害者:採信

    def test_exclusion_phrases(self):
        for text in ("Attackers could breach the network", "籲盡速更新避免遭駭", "華碩路由器遭駭", "Asus devices hacked worldwide",
                     "Flaw could let attackers breach servers"):
            self.assertFalse(jd.victim_semantics(text), text)
        for text in ("Acme may have breached customer data", "Acme might have been hacked"):      # 「may have」是對已發生事件的保留說法
            self.assertTrue(jd.victim_semantics(text), text)
        # 排除片語在前、真正的受害措辭在後:受害措辭不在片語之內,仍是事件
        self.assertTrue(jd.victim_semantics("Flaw could let attackers breach servers; Quanta hit by ransomware"))

    def test_victim_semantics_ignores_phrases_inside_vulnerability_intelligence(self):
        self.assertTrue(jd.victim_semantics("Quanta hit by ransomware"))
        self.assertFalse(jd.victim_semantics("Flaw could let attackers breach servers"))
        self.assertFalse(jd.victim_semantics("漏洞恐讓駭客入侵,籲盡速更新"))
        self.assertTrue(jd.victim_semantics("廣達遭勒索,漏洞已修補"))
        self.assertFalse(jd.victim_semantics(""))
        self.assertTrue(jd.victim_semantics("Acme may have breached its own rules and was hit by ransomware"))


class ClaimJudgmentTest(unittest.TestCase):
    def test_media_claim_is_recognised_ac_r11(self):
        """AC-R11:路透社報導「某集團宣稱入侵廣達」,標題無證實措辭 → 視為媒體轉述宣稱。"""
        item = judge_tags(news("Reuters: Qilin claims it hacked Quanta Computer", sourceKey="news_reuters"), CTX)
        self.assertEqual(ids(item["matchedCompanies"]), ["quanta"])
        self.assertEqual(item["claimGroup"], "qilin")
        self.assertTrue(jd.claims.is_leak_claim(item, CTX.watchlist.match))

    def test_media_claim_is_not_an_independent_confirmation(self):
        item = judge_tags(news("Qilin claims it hacked Quanta Computer"), CTX)
        for field in ("independentConfirmation", "confirmationSources", "claimStatus", "confirmationRetractions"):
            self.assertNotIn(field, item)                                                # 確認只來自確認清單

    def test_victim_statement_means_no_claim_group(self):
        item = judge_tags(news("Quanta confirms ransomware attack as Qilin claims data theft"), CTX)
        self.assertIsNone(item["claimGroup"])

    def test_non_claims_have_no_claim_group(self):
        self.assertIsNone(judge_tags(news("Quanta hit by ransomware"), CTX)["claimGroup"])
        self.assertIsNone(judge_tags(leak_site("Quanta Computer"), CTX)["claimGroup"])      # leak-site 不是媒體轉述
        self.assertEqual(judge_tags(news("A group claims attack on Inventec"), CTX)["claimGroup"], "")   # 認不出集團:未知

    def test_leak_site_claim_for_a_watchlist_company(self):
        item = judge_tags(leak_site("Quanta Computer"), CTX)
        self.assertTrue(jd.claims.is_leak_claim(item, CTX.watchlist.match))
        item = judge_tags(leak_site("Unrelated Co"), CTX)
        self.assertFalse(jd.claims.is_leak_claim(item, CTX.watchlist.match))

    def test_claim_identity_ignores_group_spelling(self):
        a = jd.claims.claim_id_of(judge_tags(leak_site("Quanta Computer", group="Storm"), CTX))
        b = jd.claims.claim_id_of(judge_tags(leak_site("Quanta Computer", group="storm"), CTX))
        c = jd.claims.claim_id_of(judge_tags(leak_site("Quanta Computer", group="inc ransom"), CTX))
        d = jd.claims.claim_id_of(judge_tags(leak_site("Quanta Computer", group="incransom"), CTX))
        self.assertEqual((a, c), (b, d))
        self.assertNotEqual(a, c)


class StripDerivedTagsTest(unittest.TestCase):
    def test_derived_tags_are_stripped_but_source_tags_stay(self):
        item = {"tags": ["kev", "vuln", "taiwan", "ot", "msft", "ransom", "company-verify", "exploited", "darkweb"],
                "sourceTags": ["kev", "vuln", "darkweb"]}
        out = jd.strip_derived_tags(item)
        self.assertEqual(out["tags"], ["kev", "vuln", "exploited", "darkweb"])
        self.assertEqual(item["tags"][1:3], ["vuln", "taiwan"])                              # 不改動輸入

    def test_without_source_tags_every_derived_tag_goes(self):
        self.assertEqual(jd.strip_derived_tags({"tags": ["vuln", "taiwan", "kev"]})["tags"], ["kev"])
        self.assertEqual(jd.strip_derived_tags({})["tags"], [])
        self.assertEqual(jd.strip_derived_tags({"tags": None})["tags"], [])

    def test_rejudging_does_not_keep_a_stale_vuln_tag(self):
        """舊規則加上的 vuln 滾出 feed 後重判,事件不得停留在漏洞公告。"""
        first = judge_tags(news("仁寶遭駭客利用 VPN 漏洞入侵,客戶資料外洩", tags=["vuln"]), CTX)    # 舊規則留下的 vuln
        self.assertIn("vuln", first["tags"])
        again = judge_tags(jd.strip_derived_tags(first), CTX)
        self.assertNotIn("vuln", again["tags"])

    def test_derived_tag_set_matches_the_spec(self):
        self.assertEqual(jd.DERIVED_TAGS, {"vuln", "taiwan", "ot", "msft", "ransom", "company-verify"})


if __name__ == "__main__":
    unittest.main()
