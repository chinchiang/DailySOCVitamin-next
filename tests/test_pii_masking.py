"""個資遮蔽(SPEC §10.3、INV-44、AC-P01)。

測試用的假個資一律使用保留範圍(`example.com`、`.corp`、私有 IP、虛構電話)。
"""
import re
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import pii  # noqa: E402

MASK = re.compile(r"\[(email|內部主機名|內部 IP|電話|受害者) 已遮蔽#[0-9a-f]{6}\]")


class MaskKindsTest(unittest.TestCase):
    CASES = {
        "email": ("contact: jane.doe+hr@victim-corp.example.com ok", "jane.doe+hr@victim-corp.example.com"),
        "phone": ("call +886 2 2345 6789 now", "+886 2 2345 6789"),
        "host": ("domain controller dc01.sslf.corp is down", "dc01.sslf.corp"),
        "ip": ("pivot via 192.168.10.25 then", "192.168.10.25"),
    }

    def test_each_kind_is_masked_with_hash(self):
        for kind, (text, raw) in self.CASES.items():
            with self.subTest(kind=kind):
                out = pii.mask_text(text)
                self.assertNotIn(raw, out)
                self.assertRegex(out, MASK)

    def test_internal_host_suffixes(self):
        for suffix in ("local", "lan", "internal", "corp", "intranet", "localdomain", "home.arpa"):
            with self.subTest(suffix=suffix):
                out = pii.mask_text(f"see fileserver.{suffix} now")
                self.assertNotIn(suffix, out)
                self.assertIn("內部主機名 已遮蔽#", out)

    def test_private_ip_ranges(self):
        for ip in ("10.1.2.3", "172.16.0.9", "172.31.255.1", "192.168.0.1", "169.254.1.1"):
            with self.subTest(ip=ip):
                self.assertNotIn(ip, pii.mask_text(f"host {ip} up"))

    def test_non_str_and_empty_pass_through(self):
        for v in (None, "", 5, ["a@b.example.com"]):
            self.assertEqual(pii.mask_text(v), v)


class CrossMatchTest(unittest.TestCase):
    """AC-P01:同一個原值在不同來源得到相同遮罩。"""

    def test_same_value_same_mask_across_sources(self):
        a = pii.mask_text("leak: Jane@Victim.Example.com")
        b = pii.mask_text("貼文提到 jane@victim.example.com 的信箱")
        self.assertEqual(MASK.search(a).group(0), MASK.search(b).group(0))

    def test_phone_formatting_does_not_change_mask(self):
        a = pii.mask_text("+886 2 2345 6789")
        b = pii.mask_text("+886-2-2345-6789")
        self.assertEqual(a, b)

    def test_different_values_different_masks(self):
        a = pii.mask_text("a1@victim.example.com")
        b = pii.mask_text("a2@victim.example.com")
        self.assertNotEqual(a, b)

    def test_mask_is_deterministic(self):
        self.assertEqual(pii.mask_text("dc01.x.corp"), pii.mask_text("dc01.x.corp"))


class NoFalsePositiveTest(unittest.TestCase):
    """誤遮蔽測試:這些字串必須原樣保留。"""

    KEEP = [
        "published 2026-11-01 and updated 2026/10/31",
        "date 31.10.2026 reported",
        "range 2023-2024 campaign",
        "TLS 1.3 and HTTP/2",
        "version 4.2.1 of the agent",
        "public resolver 8.8.8.8 and 1.1.1.1",
        "CVE-2024-12345 exploited",
        "172.15.0.1 and 172.32.0.1 are public",
        "192.169.1.1 is public",
        "affected 17 641 users",   # 位數不足 8
        "ticket #12345678",
        "port 8443, 443, 22",
        "file report-v1.local-copy.txt",
        "scores 9.8 / 10",
    ]

    def test_kept_verbatim(self):
        for text in self.KEEP:
            with self.subTest(text=text):
                self.assertEqual(pii.mask_text(text), text)


# 命中監控名單:簡介才會落地,摘要相關的遮蔽規則以命中項目驗證(未命中者見 UnmatchedSummaryTest)

HIT = [{"sector": "big5", "id": "quanta", "zh": "廣達電腦", "en": "Quanta Computer", "ticker": "2382"}]

class MaskTitleTest(unittest.TestCase):
    """`mask_title` 與 `mask_item` 對 `title` 欄位用同一套規則(M2 第 15 張:清理規則不另寫一份)。"""

    def test_it_gives_what_mask_item_gives_for_the_title_of_a_darkweb_item(self):
        title = "leak: mail it@acme.corp, host dc01.acme.corp, 10.1.2.3, call +886 2 2345 6789"
        masked = pii.mask_item({"id": "x", "tags": ["darkweb"], "title": title, "matchedCompanies": [{"id": "q"}]})
        self.assertEqual(pii.mask_title(title), masked["title"])
        self.assertIn("+886 2 2345 6789", pii.mask_title(title))      # 標題不遮電話
        self.assertNotIn("it@acme.corp", pii.mask_title(title))

    def test_non_strings_come_back_as_they_are(self):
        self.assertIsNone(pii.mask_title(None))


class MaskItemTest(unittest.TestCase):
    def darkweb(self, **kw):
        base = {"id": "x1", "tags": ["darkweb"], "sourceKey": "ransomware_live",
                "victimName": "Acme srv.acme.local", "title": "Acme leaked",
                "summary": "contact a@acme.example.com tel +886 2 2345 6789", "matchedCompanies": HIT}
        base.update(kw)
        return base

    def test_fields_masked_and_input_untouched(self):
        item = self.darkweb()
        before = dict(item)
        out = pii.mask_item(item)
        self.assertEqual(item, before)
        self.assertNotIn("acme.local", out["victimName"])
        self.assertNotIn("a@acme", out["summary"])
        self.assertNotIn("2345 6789", out["summary"])

    def test_non_darkweb_item_is_not_touched(self):
        news = {"id": "n1", "tags": ["news"], "sourceKey": "bleeping",
                "summary": "write to press@example.com"}
        self.assertIs(pii.mask_item(news), news)

    def test_darkweb_detected_by_source_key_alone(self):
        item = {"id": "y", "sourceKey": "ransomlook", "summary": "a@b.example.com", "matchedCompanies": HIT}
        self.assertNotIn("a@b", pii.mask_item(item)["summary"])


class VictimNameMaskTest(unittest.TestCase):
    """受害者名稱整個換成帶短雜湊的遮罩(原值不得殘留)。"""

    def test_whole_name_replaced(self):
        for name in ("Acme Semiconductor Co., Ltd.", "台灣某某科技股份有限公司", "UMC", "Acme (a@acme.example.com)"):
            with self.subTest(name=name):
                out = pii.mask_victim_name(name)
                self.assertRegex(out, r"^\[受害者 已遮蔽#[0-9a-f]{6}\]$")
                self.assertNotIn(name, out)

    def test_same_company_written_differently_gets_same_mask(self):
        variants = ["Acme  Corp", "ACME CORP", "acme corp", " Acme Corp ", "Ａｃｍｅ Ｃｏｒｐ"]  # 含全形
        self.assertEqual(len({pii.mask_victim_name(v) for v in variants}), 1)

    def test_different_companies_get_different_masks(self):
        self.assertNotEqual(pii.mask_victim_name("Acme Corp"), pii.mask_victim_name("Acme Inc"))

    def test_chinese_names_are_distinguished(self):
        self.assertNotEqual(pii.mask_victim_name("國巨"), pii.mask_victim_name("華碩"))

    def test_idempotent(self):
        once = pii.mask_victim_name("Acme Corp")
        self.assertEqual(pii.mask_victim_name(once), once)
        item = {"id": "i", "tags": ["darkweb"], "victimName": "Acme Corp", "title": "Acme Corp claimed"}
        first = pii.mask_item(item)
        self.assertEqual(pii.mask_item(first), first)

    def test_empty_or_non_str_untouched(self):
        for v in ("", "   ", None, 7):
            self.assertEqual(pii.mask_victim_name(v), v)


RLIVE_HOME = "https://www.ransomware.live"             # SPEC §4.2 T5、§6.10:兩個聚合器的通用網址(手寫,不取自被測程式)
RLOOK_RECENT = "https://www.ransomlook.io/recent"
TOKEN = "QWNtZUBzdG9ybQ=="                              # base64("Acme@storm"):逐筆網址把受害者名稱原樣帶出去


class DarkwebUrlAllowlistTest(unittest.TestCase):
    """暗網項目的網址只能是聚合器的通用網址(M2 第 22 張;§10.3、AC-P10、R-5)。"""

    def claim(self, url, source="ransomware_live", **kw):
        return {"id": "c", "tags": ["darkweb", "ransom", "leak"], "sourceKey": source, "victimName": "Acme",
                "title": "Acme — leak", "url": url, "sources": [{"name": "Ransomware.live", "url": RLIVE_HOME}], **kw}

    def test_every_spelling_of_a_per_claim_page_becomes_the_home_page(self):
        for url in (f"https://www.ransomware.live/id/{TOKEN}", f"https://ransomware.live/id/{TOKEN}",
                    f"http://www.ransomware.live/id/{TOKEN}", f"HTTPS://WWW.Ransomware.Live/id/{TOKEN}",
                    f"//ransomware.live/id/{TOKEN}", f"ransomware.live/id/{TOKEN}",
                    f"https://api.ransomware.live/v2/victim/{TOKEN}",
                    f"https://web.archive.org/web/2026/https://www.ransomware.live/id/{TOKEN}"):
            with self.subTest(url=url):
                out = pii.mask_item(self.claim(url))
                self.assertEqual(out["url"], RLIVE_HOME)

    def test_a_url_that_is_not_the_aggregators_becomes_the_sources_generic_url(self):
        for source, generic in (("ransomware_live", RLIVE_HOME), ("ransomlook", RLOOK_RECENT)):
            for url in ("https://www.acme-widgets.example/about", "http://qilinabcdefgh.onion/post/acme", "acme", " "):
                with self.subTest(source=source, url=url):
                    self.assertEqual(pii.mask_item(self.claim(url, source))["url"], generic)

    def test_the_generic_urls_stay_as_they_are(self):
        for source, url in (("ransomware_live", RLIVE_HOME), ("ransomlook", RLOOK_RECENT)):
            with self.subTest(url=url):
                item = self.claim(url, source)
                self.assertEqual(pii.mask_item(item)["url"], url)
                self.assertEqual(pii.mask_item(pii.mask_item(item)), pii.mask_item(item))     # 冪等

    def test_a_missing_or_non_string_url_is_left_alone(self):
        for url in (None, "", 7):
            with self.subTest(url=url):
                self.assertEqual(pii.mask_item(self.claim(url))["url"], url)

    def test_source_entries_that_point_at_an_aggregator_get_its_generic_url(self):
        news = {"name": "iThome", "url": "https://www.ithome.com.tw/news/1"}
        out = pii.mask_item(self.claim(RLIVE_HOME, sources=[
            {"name": "Ransomware.live", "url": f"https://ransomware.live/id/{TOKEN}"},
            {"name": "RansomLook", "url": "https://www.ransomlook.io/group/qilin"},
            {"name": "RansomLook", "url": "http://qilinabcdefgh.onion/post/acme"},     # 名稱是聚合器、網址卻不是
            news, "not-a-dict"]))
        self.assertEqual(out["sources"], [{"name": "Ransomware.live", "url": RLIVE_HOME},
                                          {"name": "RansomLook", "url": RLOOK_RECENT},
                                          {"name": "RansomLook", "url": RLOOK_RECENT}, news, "not-a-dict"])

    def test_the_aggregator_is_recognised_from_the_url_itself_whatever_the_case_and_whoever_the_main_source_is(self):
        shouting = f"HTTPS://WWW.Ransomware.Live/id/{TOKEN}"
        out = pii.mask_item(self.claim(shouting, "ransomlook", sources=[{"name": "RL", "url": shouting}]))
        self.assertEqual(out["url"], RLIVE_HOME)             # 網址指向哪個聚合器就用它的通用網址,不是主要來源的
        self.assertEqual(out["sources"], [{"name": "RL", "url": RLIVE_HOME}])

    def test_a_news_card_that_only_carries_the_darkweb_tag_keeps_its_own_link(self):   # 決議 Q2:去重後標籤聯集
        article = "https://www.ithome.com.tw/news/2"
        card = {"id": "n", "tags": ["news", "darkweb"], "sourceKey": "news_ithome", "title": "某公司遭勒索", "url": article,
                "sources": [{"name": "iThome", "url": article},
                            {"name": "Ransomware.live", "url": f"https://www.ransomware.live/id/{TOKEN}"}]}
        out = pii.mask_item(card)
        self.assertEqual(out["url"], article)
        self.assertEqual(out["sources"], [{"name": "iThome", "url": article}, {"name": "Ransomware.live", "url": RLIVE_HOME}])

    def test_the_generic_urls_are_the_ones_the_collectors_and_the_dedupe_rule_use(self):
        from collector import claims, ransomlook, ransomware_live
        self.assertEqual((ransomware_live.HOME_URL, ransomlook.RECENT_PAGE_URL), (RLIVE_HOME, RLOOK_RECENT))
        self.assertEqual(set(claims.GENERIC_URLS), {RLIVE_HOME, RLOOK_RECENT})
        posted = datetime(2026, 11, 9, tzinfo=timezone.utc)
        for item in (ransomware_live.build_item({"victim": "Acme", "group": "storm"}, posted),
                     ransomlook.build_item({"post_title": "Acme", "group_name": "storm"}, posted)):
            masked = pii.mask_item(item)                     # 收集程式組出的項目,遮蔽後的網址都是通用網址
            self.assertIn(masked["url"], (RLIVE_HOME, RLOOK_RECENT))
            self.assertEqual(masked["sources"], item["sources"])


class VictimNameInOtherFieldsTest(unittest.TestCase):
    def item(self, **kw):
        base = {"id": "v", "tags": ["darkweb"], "sourceKey": "ransomware_live",
                "victimName": "Acme Corp", "victimNorm": "acme corp",
                "title": "Acme Corp listed by StormGroup",
                "summary": "ACME   corp, a supplier of widgets. Acmeology is unrelated.",
                "url": "https://www.ransomware.live/id/QWNtZUBzdG9ybQ==",
                "sources": [{"name": "RL", "url": "https://www.ransomware.live/id/QWNtZUBzdG9ybQ=="}],
                "matchedCompanies": HIT}
        base.update(kw)
        return base

    def test_name_removed_from_every_field(self):
        out = pii.mask_item(self.item())
        mask = pii.mask_victim_name("Acme Corp")
        self.assertEqual(out["victimName"], mask)
        self.assertEqual(out["victimNorm"], mask)
        self.assertEqual(out["title"], f"{mask} listed by StormGroup")
        self.assertIn(mask, out["summary"])
        self.assertNotRegex(out["summary"], r"(?i)acme\s+corp")
        self.assertIn("Acmeology", out["summary"])          # 詞的一部分不誤換
        self.assertNotIn("/id/", str(out))                  # 逐筆網址(base64 內含名稱)改回首頁
        self.assertEqual(out["url"], "https://www.ransomware.live")
        self.assertEqual(out["sources"][0]["url"], "https://www.ransomware.live")

    def test_title_and_name_share_one_mask(self):
        """兩個聚合器對同一宣稱:標題與名稱欄位的遮罩必須一致,才可交叉比對。"""
        a = pii.mask_item(self.item(sourceKey="ransomware_live"))
        b = pii.mask_item(self.item(sourceKey="ransomlook", victimName="ACME  CORP", title="ACME CORP leaked"))
        self.assertEqual(a["victimName"], b["victimName"])

    def test_empty_victim_name_leaves_title_alone(self):
        out = pii.mask_item(self.item(victimName="", title="Acme Corp listed"))
        self.assertEqual(out["victimName"], "")
        self.assertEqual(out["title"], "Acme Corp listed")

    def test_word_boundary_protects_longer_words(self):
        out = pii.mask_item(self.item(victimName="Acme", summary="Acmeology and Acme and xAcme"))
        self.assertEqual(out["summary"], f"Acmeology and {pii.mask_victim_name('Acme')} and xAcme")

    def test_name_with_regex_metacharacters(self):
        out = pii.mask_item(self.item(victimName="A+B (Holdings) [TW]", title="A+B (Holdings) [TW] listed"))
        self.assertNotIn("Holdings", out["title"])

    def test_non_darkweb_news_keeps_company_name(self):
        news = {"id": "n", "tags": ["news"], "victimName": "Acme Corp", "title": "Acme Corp hit"}
        self.assertIs(pii.mask_item(news), news)



class UnmatchedSummaryTest(unittest.TestCase):
    """AC-P13:未命中監控名單的暗網項目,簡介整段不落地;命中者保留遮蔽後的簡介(§10.3)。"""

    def item(self, **kw):
        base = {"id": "u", "tags": ["darkweb"], "sourceKey": "ransomware_live", "victimName": "David L Wade & Associates",
                "title": "David L Wade & Associates — 遭 qilin 勒索集團公布於 leak site",
                "summary": "David L. Wade and Associates, P.C. (dlwade.com) is an accounting firm based in Fort Wayne"}
        base.update(kw)
        return base

    def test_unmatched_darkweb_summary_becomes_empty(self):
        for matched in (None, []):
            with self.subTest(matchedCompanies=matched):
                kw = {} if matched is None else {"matchedCompanies": matched}
                self.assertEqual(pii.mask_item(self.item(**kw))["summary"], "")

    def test_matched_darkweb_summary_is_kept_with_name_and_pii_masked(self):
        out = pii.mask_item(self.item(victimName="Quanta Computer", matchedCompanies=HIT,
                                      summary="Quanta Computer hit; mail it@quanta.corp"))
        mask = pii.mask_victim_name("Quanta Computer")
        self.assertTrue(out["summary"].startswith(f"{mask} hit; mail [email 已遮蔽#"), out["summary"])

    def test_title_is_still_masked_when_the_summary_is_dropped(self):
        out = pii.mask_item(self.item())
        self.assertEqual(out["title"], f"{pii.mask_victim_name('David L Wade & Associates')} — 遭 qilin 勒索集團公布於 leak site")

    def test_dropping_is_idempotent_and_leaves_the_input_alone(self):
        item = self.item()
        before = dict(item)
        once = pii.mask_item(item)
        self.assertEqual(pii.mask_item(once), once)
        self.assertEqual(item, before)

    def test_news_summary_is_untouched(self):
        news = {"id": "n", "tags": ["news"], "summary": "Acme hit by ransomware"}
        self.assertIs(pii.mask_item(news), news)


if __name__ == "__main__":
    unittest.main()
