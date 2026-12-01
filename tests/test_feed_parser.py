"""feed 解析器與網頁轉文字(SPEC S-4、AC-S03、AC-Z03)。"""
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector.feed_parser import MAX_ITEMS, FeedError, parse_feed  # noqa: E402
from collector.html_text import html_to_text  # noqa: E402

RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:dc="http://purl.org/dc/elements/1.1/">
<channel><title>T</title>
<item><title>First &amp; best</title><link>http://x.example/1</link><guid>g1</guid>
<pubDate>Sun, 01 Nov 2026 10:00:00 GMT</pubDate><category>a</category><category>b</category>
<description><![CDATA[<p>Hello <b>world</b></p>]]></description></item>
<item><title>Second</title><guid isPermaLink="true">http://x.example/2</guid><dc:date>2026-11-02T00:00:00Z</dc:date>
<content:encoded>full text</content:encoded></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>A</title>
<entry><title>E1</title><link rel="self" href="http://a/self"/><link rel="alternate" href="http://a/1"/>
<id>urn:1</id><updated>2026-11-01T00:00:00Z</updated><summary>sum</summary><category term="x"/></entry>
<entry><title>E2</title><link href="http://a/2"/><id>urn:2</id><published>2026-11-02T00:00:00Z</published>
<content type="html">&lt;p&gt;body&lt;/p&gt;</content></entry></feed>"""

RDF = b"""<?xml version="1.0"?><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
xmlns="http://purl.org/rss/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/">
<channel rdf:about="http://r"><title>R</title></channel>
<item rdf:about="http://r/1"><title>R1</title><link>http://r/1</link><dc:date>2026-11-01T00:00:00Z</dc:date>
<description>d</description></item></rdf:RDF>"""


class FormatsTest(unittest.TestCase):
    def test_rss(self):
        r = parse_feed(RSS)
        self.assertEqual((r.kind, len(r.items), r.used_fallback), ("rss", 2, False))
        a, b = r.items
        self.assertEqual(a["title"], "First & best")
        self.assertEqual((a["link"], a["id"], a["published"]), ("http://x.example/1", "g1", "Sun, 01 Nov 2026 10:00:00 GMT"))
        self.assertEqual((a["summary"], a["categories"]), ("<p>Hello <b>world</b></p>", ["a", "b"]))
        self.assertEqual(b["link"], "http://x.example/2")          # 以永久連結型 guid 補 link
        self.assertEqual((b["published"], b["summary"]), ("2026-11-02T00:00:00Z", "full text"))

    def test_atom(self):
        r = parse_feed(ATOM)
        self.assertEqual((r.kind, len(r.items)), ("atom", 2))
        self.assertEqual(r.items[0]["link"], "http://a/1")          # 取 alternate,不取 self
        self.assertEqual((r.items[0]["id"], r.items[0]["published"], r.items[0]["summary"]),
                         ("urn:1", "2026-11-01T00:00:00Z", "sum"))
        self.assertEqual(r.items[1]["link"], "http://a/2")
        self.assertEqual(r.items[1]["summary"], "<p>body</p>")

    def test_rdf(self):
        r = parse_feed(RDF)
        self.assertEqual((r.kind, len(r.items)), ("rdf", 1))
        self.assertEqual((r.items[0]["title"], r.items[0]["published"]), ("R1", "2026-11-01T00:00:00Z"))

    def test_str_input_and_utf16_and_latin1(self):
        self.assertEqual(len(parse_feed(RSS.decode()).items), 2)
        utf16 = RSS.decode().replace('encoding="UTF-8"', 'encoding="UTF-16"').encode("utf-16")
        self.assertEqual(len(parse_feed(utf16).items), 2)
        latin = '<?xml version="1.0" encoding="ISO-8859-1"?><rss><channel><item><title>caf\xe9</title></item></channel></rss>'
        self.assertEqual(parse_feed(latin.encode("latin-1")).items[0]["title"], "caf\xe9")
        self.assertEqual(len(parse_feed(b"\xef\xbb\xbf" + RSS).items), 2)

    def test_chinese_content(self):
        r = parse_feed("<rss><channel><item><title>資安事件通報</title></item></channel></rss>".encode())
        self.assertEqual(r.items[0]["title"], "資安事件通報")


class RootAndEmptyTest(unittest.TestCase):
    def test_valid_empty_feed_is_not_a_failure(self):
        for body in (b"<rss><channel><title>t</title></channel></rss>", b'<feed xmlns="http://www.w3.org/2005/Atom"/>'):
            with self.subTest(body=body):
                r = parse_feed(body)
                self.assertEqual(r.items, [])

    def test_missing_root_is_reported_not_empty_list(self):
        for body in (b"<html><body>captcha</body></html>", b"<div><item><title>x</title></item></div>",
                     b'{"items": []}', b"", b"   ", b"plain text", b"<?xml version='1.0'?>", b"<channel><item/></channel>"):
            with self.subTest(body=body[:30]), self.assertRaises(FeedError) as cm:
                parse_feed(body)
            self.assertEqual(cm.exception.reason, "bad_root")

    def test_wrong_root_after_wellformed_parse(self):
        with self.assertRaises(FeedError) as cm:
            parse_feed(b"<div><rss></rss></div>")
        self.assertEqual(cm.exception.reason, "bad_root")


class HostileInputTest(unittest.TestCase):
    def reason(self, body, **kw):
        with self.assertRaises(FeedError) as cm:
            parse_feed(body, **kw)
        return cm.exception

    def test_dtd_and_entities_rejected_without_leaking(self):
        evil = [
            b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]><rss><channel><item><title>&x;</title></item></channel></rss>',
            b'<!DOCTYPE lolz [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]><rss><channel><item><title>&b;</title></item></channel></rss>',
            b'<!doctype rss><rss></rss>', b'<!DOCTYPE\nrss><rss/>', b'<!ENTITY a "b"><rss/>',
            b'<?xml version="1.0"?><!-- c --><!DOCTYPE rss SYSTEM "http://evil.example/x.dtd"><rss/>',
            '<!DOCTYPE r [<!ENTITY x "y">]><rss/>'.encode("utf-16"),
            b'<!DOCTYPE r [<!ENTITY x "y">]>',                       # 連根元素都沒有
        ]
        for body in evil:
            with self.subTest(body=body[:40]):
                err = self.reason(body)
                self.assertEqual(err.reason, "dtd")
                self.assertNotIn("root:", str(err))
                self.assertNotIn("passwd", str(err))

    def test_doctype_text_inside_content_is_not_a_dtd(self):
        body = b"<rss><channel><item><title>x</title><description><![CDATA[<!DOCTYPE html><html>]]></description></item></channel></rss>"
        self.assertEqual(parse_feed(body).items[0]["summary"], "<!DOCTYPE html><html>")

    def test_oversize(self):
        self.assertEqual(self.reason(b"x" * 101, max_bytes=100).reason, "too_large")
        self.assertEqual(len(parse_feed(RSS, max_bytes=len(RSS)).items), 2)
        self.assertEqual(self.reason(RSS, max_bytes=len(RSS) - 1).reason, "too_large")

    def test_illegal_characters_repaired(self):
        body = b"<rss><channel><item><title>a\x00b\x0bc\x1fd</title><link>http://x</link></item></channel></rss>"
        r = parse_feed(body)
        self.assertEqual(r.items[0]["title"], "abcd")
        self.assertFalse(r.used_fallback)
        self.assertEqual(parse_feed("<rss><item><title>a\ud800b￾</title></item></rss>").items[0]["title"], "ab")

    def test_bare_ampersand_and_html_entities_repaired(self):
        body = b"<rss><channel><item><title>AT&T &nbsp;caf&eacute; &copy; &#169; &#x41; &unknown; a & b</title></item></channel></rss>"
        r = parse_feed(body)
        self.assertFalse(r.used_fallback)
        self.assertEqual(r.items[0]["title"], "AT&T \xa0caf\xe9 \xa9 \xa9 A &unknown; a & b")

    def test_malformed_uses_regex_fallback(self):
        body = (b"<rss><channel><item><title>one &amp; more</title><link>http://x/1</link><pubDate>d1</pubDate></item>"
                b"<item><title><![CDATA[two & <b>]]></title><link>http://x/2</link></item><item><title>cut")
        r = parse_feed(body)
        self.assertTrue(r.used_fallback)
        self.assertEqual([i["title"] for i in r.items], ["one & more", "two & <b>"])
        self.assertEqual(r.items[0]["published"], "d1")

    def test_rss_source_is_the_original_publisher_and_atom_source_is_not_read(self):
        """RSS 的 <source> 是轉載時的原出處(Google News 鏡像每則都有);Atom 的 <source> 是一整個 feed 的中繼資料,不取。"""
        rss = b'<rss><channel><item><title>t - Dragos</title><link>http://a/1</link><source url="https://www.dragos.com">Dragos</source></item>' \
              b"<item><title>u</title><link>http://a/2</link></item></channel></rss>"
        self.assertEqual([e["source"] for e in parse_feed(rss).items], ["Dragos", ""])
        atom = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>t</title><link href="http://a/1"/>' \
               b"<source><title>Other feed</title></source></entry></feed>"
        self.assertEqual([e["source"] for e in parse_feed(atom).items], [""])

    def test_malformed_atom_fallback_reads_href(self):
        body = b'<feed><entry><title>t</title><link rel="alternate" href="http://a/1?x=1&amp;y=2"/></entry><entry><title>x'
        r = parse_feed(body)
        self.assertEqual((r.kind, r.items[0]["link"]), ("atom", "http://a/1?x=1&y=2"))

    def test_malformed_without_items_is_failure(self):
        for body in (b"<rss><channel><item><title>unfinished", b"<rss><<<>>>&&&", b"<rss><channel></rss>"):
            with self.subTest(body=body):
                self.assertEqual(self.reason(body).reason, "malformed")

    def test_deep_nesting_does_not_crash(self):
        body = b"<rss>" + b"<a>" * 20000 + b"x" + b"</a>" * 20000 + b"</rss>"
        try:
            parse_feed(body)
        except FeedError:
            pass

    def test_pathological_inputs_run_in_linear_time(self):
        for payload in (b"<rss>" + b"<item>" * 200000, b"<rss>" + b"<item><title>" * 100000 + b"</item>",
                        b"<rss><item>" + b"<title>x" * 100000 + b"</item>"):
            start = time.time()
            try:
                parse_feed(payload)
            except FeedError:
                pass
            self.assertLess(time.time() - start, 3)

    def test_item_cap(self):
        body = b"<rss><channel>" + b"<item><title>a</title></item>" * (MAX_ITEMS + 10) + b"</channel></rss>"
        self.assertEqual(len(parse_feed(body).items), MAX_ITEMS)
        broken = b"<rss><channel>" + b"<item><title>a</title></item>" * (MAX_ITEMS + 10) + b"<item>"
        self.assertEqual(len(parse_feed(broken).items), MAX_ITEMS)

    def test_random_garbage_never_raises_anything_but_feed_error(self):
        import random
        rng = random.Random(7)
        alphabet = b"<>/&;![]-?=\"' abrssitemfeedntry\x00\xff\n"
        for _ in range(300):
            blob = bytes(rng.choice(alphabet) for _ in range(rng.randint(0, 200)))
            for variant in (blob, b"<rss>" + blob, b"<feed>" + blob + b"</feed>"):
                try:
                    parse_feed(variant)
                except FeedError:
                    pass


class HtmlTextTest(unittest.TestCase):
    def test_strips_tags_scripts_styles_comments(self):
        html = ('<html><head><title>T</title><style>p{color:red}</style></head><body><!-- hidden -->'
                '<p>Hello <b>big</b> world</p><script>alert("x")</script><noscript>ns</noscript>'
                '<iframe src="http://e">f</iframe><svg><text>s</text></svg>tail</body></html>')
        self.assertEqual(html_to_text(html), "Hello big world\ntail")

    def test_style_and_script_outside_head_are_dropped(self):
        self.assertEqual(html_to_text("a<style>p{color:red}</style>b<script>x()</script>c"), "abc")

    def test_whitespace_around_newlines_collapsed(self):
        self.assertEqual(html_to_text("a  \n   b \t c"), "a\nb c")

    def test_block_tags_become_newlines_and_entities_decoded(self):
        self.assertEqual(html_to_text("<p>a</p><p>b</p><ul><li>x</li><li>y</li></ul>a&nbsp;&amp;&#65;<br>c"),
                         "a\nb\nx\ny\na &A\nc")

    def test_output_has_no_tags_for_hostile_markup(self):
        hostile = ['<script>alert(1)</script>', '<img src=x onerror=alert(1)>', '<a href="javascript:alert(1)">l</a>',
                   '<div <script>x</script>>', '<scr<script>ipt>alert(1)</script>', '<<b>b>', '<p>' * 5000,
                   '<script>never closed', '<style>never closed', '<!--never closed', '<![CDATA[ <script>x</script> ]]>',
                   '<a title="<script>">t</a>', '</p></div></body>']
        for h in hostile:
            with self.subTest(h=h[:30]):
                out = html_to_text(h)
                self.assertNotIn("<script", out.lower())
                self.assertNotIn("onerror", out)
                self.assertNotIn("javascript:", out)

    def test_escaped_markup_comes_back_as_literal_text(self):
        self.assertEqual(html_to_text("&lt;script&gt;alert(1)&lt;/script&gt;"), "<script>alert(1)</script>")

    def test_control_chars_removed_whitespace_collapsed(self):
        self.assertEqual(html_to_text("a\x00b\x07c   \t d\n\n\n\n\ne"), "abc d\ne")

    def test_non_string_and_limits(self):
        for v in (None, 5, b"x", ["a"]):
            self.assertEqual(html_to_text(v), "")
        self.assertEqual(html_to_text("abcdef", max_len=3), "abc")
        self.assertEqual(html_to_text("<p>中文 <b>測試</b></p>"), "中文 測試")

    def test_skip_depth_never_negative(self):
        self.assertEqual(html_to_text("</script></style>visible"), "visible")


if __name__ == "__main__":
    unittest.main()
