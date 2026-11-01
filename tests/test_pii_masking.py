"""個資遮蔽(SPEC §10.3、INV-44、AC-P01)。

測試用的假個資一律使用保留範圍(`example.com`、`.corp`、私有 IP、虛構電話)。
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import pii  # noqa: E402

MASK = re.compile(r"\[(email|內部主機名|內部 IP|電話) 已遮蔽#[0-9a-f]{6}\]")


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

    def test_victim_name_with_embedded_pii(self):
        out = pii.mask_victim_name("Acme (admin@acme.example.com) srv.acme.local")
        self.assertNotIn("admin@acme", out)
        self.assertNotIn("acme.local", out)
        self.assertTrue(out.startswith("Acme ("))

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


class MaskItemTest(unittest.TestCase):
    def darkweb(self, **kw):
        base = {"id": "x1", "tags": ["darkweb"], "sourceKey": "ransomware_live",
                "victimName": "Acme srv.acme.local", "title": "Acme leaked",
                "summary": "contact a@acme.example.com tel +886 2 2345 6789"}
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
        item = {"id": "y", "sourceKey": "ransomlook", "summary": "a@b.example.com"}
        self.assertNotIn("a@b", pii.mask_item(item)["summary"])


if __name__ == "__main__":
    unittest.main()
