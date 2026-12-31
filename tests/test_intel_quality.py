"""M4-35 固定合成標題，非真實事件。標籤依 SPEC §4.2、§6.2～6.8 事先指定。"""
import unittest
from datetime import timedelta

from collector import events, judgment, news_rss
from test_events import CTX, judged, news
from test_news_rss import collected, entry, primary, rss

# True = 應收錄的新聞，False = 不相關。含負例才能觀察初篩誤報。
FEED = {
    "LockBit claims attack on Foxconn": True,
    "Qilin claims attack on Inventec": True,
    "BianLian claims attack on Quanta": True,
    "LockBit claims attack on Foxconn, Foxconn confirms cyber incident": True,
    "Quanta allegedly breached by Akira": True,
    "Foxconn discloses unauthorized access": True,
    "Quanta reports unauthorised access": True,
    "Quanta confirms data exfiltration": True,
    "廣達證實資料外泄": True,
    "廣達證實資料外洩": True,
    "TSMC Arizona hit by ransomware": True,
    "臺積電遭駭客入侵": True,
    "PLC vulnerability disclosed": True,
    "Critical vulnerabilities in PLC firmware": True,
    "OT security advisory": True,
    "SCADA vulnerability patched": True,
    "Taiwan police arrest hackers": True,
    "Quanta hackathon attracts talent": False,
    "Taiwan hackathon": False,
    "Taiwan life hacks for commuters": False,
    "Quanta claims patent win": False,
    "Qilin wins an award": False,
    "Everest climber claims bear attack": False,
    "Quanta claims victory after price attack": False,
    "Taiwan electronics expo": False,
    "Hackers target a French retailer": False,
    "Example PLC reports a software vulnerability": False,
    "Webinar on ransomware attacks in Taiwan": False,
}

# 「需複查」與「已發生」分開，避免用 P1 代替受害事實。
INCIDENT = {
    "Quanta denies data breach": False,
    "Quanta has not confirmed a data breach": False,
    "廣達尚未證實遭駭": False,
    "Quanta data breach not confirmed": False,
    "廣達否認遭駭": False,
    "Quanta was not hacked": False,
    "Quanta did not suffer a data breach": False,
    "Quanta confirms no data breach": False,
    "Quanta hackathon": False,
    "Quanta life hacks for commuters": False,
    "廣達澄清未遭駭客入侵": False,
    "Quanta found no evidence of a data breach": False,
    "Quanta warns customers to prevent ransomware attacks": False,
    "ASUS patches flaw to prevent data breach": False,
    "Quanta issues tips to avoid a cyberattack": False,
    "ASUS routers hacked worldwide": False,
    "廣達發布防範勒索攻擊指南": False,
    "Quanta may have been hacked": True,
    "Quanta confirms data breach": True,
    "廣達證實資料外泄": True,
    "Quanta confirms data exfiltration": True,
    "Quanta suffers cyber attack": True,
    "TSMC Arizona hit by ransomware": True,
    "廣達遭勒索軟體攻擊": True,
    "Quanta denies data breach but confirms unauthorized access": True,
    "廣達否認資料外洩，但證實遭駭": True,
    "Quanta hit by ransomware despite efforts to prevent attacks": True,
    # 「沒擋住」是已發生，不是預防；「denied service」不是否認。
    "Quanta failed to prevent data breach, regulator says": True,
    "Quanta fined for failing to block ransomware attack that leaked data": True,
    "Quanta unable to prevent ransomware attack": True,
    "Quanta fails to prevent ransomware attack": True,
    "Auditors say Quanta systems fail to block ransomware attack": True,
    "Quanta fined over failure to prevent data breach": True,
    "Quanta cannot block ransomware attack on its servers": True,
    "Quanta never denied the data breach": True,
    "Quanta couldn’t prevent data breach": True,
    "Quanta didn't block a ransomware attack in time": True,
    "Quanta customers denied service as hackers breach network": True,
    "Quanta did not deny the data breach": True,
}

CLAIMS = {
    "LockBit claims attack on Foxconn": True,
    "Qilin claims attack on Inventec; company has not confirmed it": True,
    "LockBit claims breach of Foxconn; no confirmation yet": True,
    "勒索集團宣稱入侵廣達，廣達尚未證實": True,
    "勒索集團宣稱入侵廣達，消息未獲證實": True,
    "Qilin claims attack on Inventec; company has yet to confirm": True,
    "Foxconn denies breach after LockBit claims attack": True,
    "Pegatron confirms breach after Akira claims attack": False,
    "和碩證實遭駭，集團聲稱竊取資料": False,
    "Qilin claims breach of Quanta; Quanta confirms it": False,
}


def collect_title(title, **kw):
    key = "news_bleeping"
    health, items = collected(key, {primary(key): rss(entry(title, **kw))})
    assert health.status == "ok", health.status
    return items


def as_incident(title):
    item = judged(news(title))
    return item["priorityRule"] == "R-WATCH-HIT", bool(events.event_kinds(item, CTX))


class IntelQualityTest(unittest.TestCase):
    def test_raw_feed(self):
        for title, want in FEED.items():
            with self.subTest(title=title):
                self.assertEqual(bool(collect_title(title)), want)

    def test_watch_priority_and_kpi(self):
        for title, want in INCIDENT.items():
            with self.subTest(title=title):
                self.assertEqual(as_incident(title), (want, want))

    def test_claims_through_rss(self):
        for title, claim in CLAIMS.items():
            with self.subTest(title=title):
                self.assertEqual(len(items := collect_title(title)), 1)
                item = judged(items[0])
                self.assertEqual(item["priorityRule"], "R-COMPANY-VERIFY" if claim else "R-WATCH-HIT")
                self.assertEqual(events.event_kinds(item, CTX) == ["unverified"], claim)

    def test_summary_cannot_override_denial_or_promote_vulnerability(self):
        for title, summary in (
                ("Quanta denies data breach", "Hackers stole customer data according to rumors."),
                ("Quanta statement", "A vulnerability puts data at risk of a data breach."),
                ("Quanta statement", "廣達否認遭駭。")):
            with self.subTest(title=title):
                item = judged(news(title, summary))
                self.assertFalse(judgment.is_incident(item, CTX))
                self.assertEqual(events.event_kinds(item, CTX), [])

    def test_confirmed_summary_survives_prevention_and_vulnerability_wording(self):
        for summary in (
                "Quanta confirmed a ransomware attack hit its servers and took systems offline to prevent further spread.",
                "Quanta confirmed a ransomware attack on its servers after attackers exploited a vulnerability in its VPN.",
                "Quanta was hit by ransomware. The company denied paying a ransom.",
                "廣達證實遭駭，已關閉系統。公司否認支付贖金。"):
            with self.subTest(summary=summary):
                item = judged(news("Quanta issues statement on IT systems", summary))
                self.assertTrue(judgment.is_incident(item, CTX))

    def test_markup_and_unrelated_summary_cannot_supply_a_claim(self):
        self.assertFalse(collect_title("Quanta market update", summary='<a href="https://example.org/hack">stock</a>'))
        self.assertFalse(collect_title("Quanta market update", summary="Qilin claims attack on another company."))
        self.assertTrue(collect_title("Quanta statement", summary="<p>Unauthorized access confirmed</p>"))

    def test_age_and_research_filters(self):
        self.assertFalse(collect_title("LockBit claims attack on Foxconn", age=timedelta(days=100)))
        for title in ("PLC vulnerability", "OT security advisory", "廣達證實資料外泄", "Foxconn discloses unauthorized access"):
            self.assertFalse(news_rss.is_marketing(title, research=True), title)
        self.assertTrue(news_rss.is_marketing("Webinar on PLC vulnerability", research=True))

    def test_separate_event_from_denial_blocking_or_prevention(self):
        for title, want in (
                ("Quanta denies paying ransom after data breach", True),
                ("Quanta denies data theft after cyberattack", True),
                ("Quanta data breach denied by company", False),
                ("Quanta blocks ransomware attack", False),
                ("Quanta publishes data breach prevention guide", False),
                ("Quanta blocked access after a data breach", True),
                ("Quanta suffers data breach but blocks ransomware attack", True),
                ("廣達成功攔截勒索攻擊", False),
                ("廣達遭駭但否認資料外洩", True)):
            with self.subTest(title=title):
                self.assertEqual(as_incident(title), (want, want))

    def test_confirming_victim_does_not_disqualify_original_claim_from_collection(self):
        [item] = collect_title("Qilin claims attack on Inventec; Inventec confirms attack")
        self.assertEqual(judged(item)["priorityRule"], "R-WATCH-HIT")

    def test_priority_boundaries_and_dual_aggregator(self):
        from test_priority import kev_item, leak_item, vuln_item
        for raw, level, rule in (
                (kev_item(True), "P0", "R-KEV-RANSOM"),
                (kev_item(False), "P1", "R-KEV"),
                (leak_item(corroboration=2), "P1", "R-COMPANY-VERIFY"),
                (vuln_item("VPN vulnerability", cvss=9.0), "P2", "R-CVSS-EDGE"),
                (vuln_item("VPN vulnerability", cvss=8.99), "P3", "R-RESEARCH"),
                (vuln_item("Printer flaw", epss=0.5), "P2", "R-EPSS-HIGH"),
                (vuln_item("Printer flaw", epss=0.499), "P3", "R-RESEARCH")):
            with self.subTest(rule=rule, level=level):
                card = judged(raw)
                self.assertEqual((card["priority"], card["priorityRule"]), (level, rule))
                self.assertFalse(card["independentConfirmation"])
                self.assertEqual(events.event_kinds(card, CTX), ["unverified"] if "darkweb" in raw["tags"] else [])

    def test_storage_unit_is_not_a_taiwanese_manufacturer(self):
        for unit in ("per-gigabyte licensing", "per gigabyte", "per‑gigabyte fees", "500-gigabyte file"):
            with self.subTest(unit=unit):
                title = "Security researchers compare " + unit
                self.assertEqual(collect_title(title), [])
                card = judged(news(title))
                self.assertFalse(card["matchedCompanies"])
                self.assertNotIn("taiwan", card["tags"])
        for title in ("GIGABYTE confirms breach", "Developer GIGABYTE confirms breach",
                      "GIGABYTE confirms breach affecting a 500-gigabyte file"):
            with self.subTest(title=title):
                self.assertEqual(as_incident(title), (True, True))
