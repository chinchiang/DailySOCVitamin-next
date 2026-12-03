"""來源 `ransomware_live`(SPEC §4.2 T5、§4.1 S-9/S-10/S-11)。全部用固定資料,不連外網。"""
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import claims, http_fetch, ransomware_live as rlive, source_contract as sc  # noqa: E402

UTC = timezone.utc
NOW = datetime(2026, 10, 31, 12, 0, tzinfo=UTC)
HOME = "https://www.ransomware.live"
RECENT_API = "https://api.ransomware.live/v2/recentvictims"


def victim(name="Acme Corp", group="Storm", discovered="2026-10-30 10:00:00", **extra):
    rec = {"victim": name, "group": group, "discovered": discovered, "description": "leaked data", "country": "tw"}
    rec.update(extra)
    return rec


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status = body, status


def fetcher(table):
    """`table` 是 {網址: 回應內容};內容可為 bytes、例外,或 Resp。未列網址會丟 KeyError(測試漏設定)。"""
    calls = []

    def fetch(url, **kw):
        calls.append(url)
        v = table[url]
        if isinstance(v, Exception):
            raise v
        return v if hasattr(v, "body") else Resp(v)
    fetch.calls = calls
    return fetch


def body(*rows):
    return json.dumps(list(rows)).encode()


def run_collect(fetch, now=NOW):
    run = sc.Run()
    items = run.collect(rlive.SPEC, lambda ctx: rlive.collect(ctx, fetch, now))
    return run, items


class RecentVictimsItemTest(unittest.TestCase):
    def test_a_victim_becomes_a_darkweb_claim_item_with_a_per_claim_url(self):
        fetch = fetcher({RECENT_API: body(victim("Acme Corp", "Storm", "2026-10-30 10:00:00"))})
        run, items = run_collect(fetch)
        self.assertEqual(fetch.calls[0], RECENT_API)
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item["sourceKey"], "ransomware_live")
        self.assertEqual(item["tier"], 5)
        self.assertEqual(item["tags"], ["darkweb", "ransom", "leak"])
        self.assertEqual(item["sources"], [{"name": "Ransomware.live", "url": HOME}])
        self.assertEqual(item["victimName"], "Acme Corp")                  # 收集時不遮蔽(§10.3)
        self.assertEqual(item["group"], "storm")                           # §5.2:正規化集團名
        self.assertEqual(item["victimCountry"], "TW")
        self.assertEqual(item["date"], "2026-10-30T10:00:00+00:00")        # 帶時區的來源時間以 UTC 解讀
        self.assertIs(item["dateInferred"], False)
        self.assertEqual(item["summary"], "leaked data")
        self.assertEqual(item["id"], claims.claim_id("Storm", "Acme Corp"))
        self.assertEqual(item["url"], f"{HOME}/id/QWNtZSBDb3JwQFN0b3Jt")   # base64("Acme Corp@Storm"),依原始集團名
        self.assertFalse(claims.is_generic_url(item["url"]))               # 逐筆網址可作去重依據
        self.assertEqual(item["title"], "Acme Corp — 遭 Storm 勒索集團公布於 leak site")   # 標題用原始集團名
        health = run.health["ransomware_live"].to_dict()
        self.assertEqual((health["status"], health["items"], health["raw"], health["http"]), ("ok", 1, 1, 200))
        self.assertEqual((health["key"], health["tier"]), ("ransomware_live", 5))

    def test_summary_is_cut_at_exactly_300_characters(self):
        rows = body(victim("A", discovered="2026-10-30 10:00:00", description="x" * 300),
                    victim("B", discovered="2026-10-30 09:00:00", description="y" * 301))
        _, items = run_collect(fetcher({RECENT_API: rows, TW_API: body()}))
        self.assertEqual([len(i["summary"]) for i in items], [300, 300])
        self.assertEqual(items[1]["summary"], "y" * 300)

    def test_surrounding_whitespace_is_stripped_from_names_country_and_url(self):
        rows = body(victim("  Padded Co \t", "  Storm  ", country="  tw ", url="  https://www.ransomware.live/id/X  "))
        _, items = run_collect(fetcher({RECENT_API: rows, TW_API: body()}))
        self.assertEqual(items[0]["victimName"], "Padded Co")
        self.assertEqual(items[0]["title"], "Padded Co — 遭 Storm 勒索集團公布於 leak site")
        self.assertEqual((items[0]["victimCountry"], items[0]["url"]), ("TW", f"{HOME}/id/X"))

    def test_country_is_none_when_the_api_gives_none(self):
        no_key = {"victim": "A", "group": "g", "discovered": "2026-10-30 10:00:00"}
        rows = body(no_key, victim("B", discovered="2026-10-30 09:00:00", country=None),
                    victim("C", discovered="2026-10-30 08:00:00", country=""))
        _, items = run_collect(fetcher({RECENT_API: rows, TW_API: body()}))
        self.assertEqual([i["victimCountry"] for i in items], [None, None, None])

    def test_the_url_the_api_gives_is_kept_and_non_ascii_names_encode_as_utf8(self):
        given = f"{HOME}/id/OTHER"
        rows = body(victim("Acme Corp", "Storm", url=given),
                    victim("台積電 Foo", "LockBit 3.0", "2026-10-30 09:00:00"))
        _, items = run_collect(fetcher({RECENT_API: rows}))
        self.assertEqual([i["url"] for i in items],
                         [given, f"{HOME}/id/5Y+w56mN6Zu7IEZvb0BMb2NrQml0IDMuMA=="])


class WindowTest(unittest.TestCase):
    def test_window_is_fourteen_days_inclusive_and_raw_counts_everything_received(self):
        """視窗起點 = 2026-10-17 12:00 UTC:恰在起點上的保留,早 1 秒的捨棄(S-5);`raw` 是過濾前的總數。"""
        rows = body(victim("Edge In", discovered="2026-10-17 12:00:00"),
                    victim("Edge Out", discovered="2026-10-17 11:59:59"),
                    victim("Fresh", discovered="2026-10-31 11:00:00"),
                    victim("Old", discovered="2026-09-01 09:00:00"))
        run, items = run_collect(fetcher({RECENT_API: rows}))
        self.assertEqual([i["victimName"] for i in items], ["Fresh", "Edge In"])     # 由新到舊
        health = run.health["ransomware_live"].to_dict()
        self.assertEqual((health["items"], health["raw"]), (2, 4))


TW_API = "https://api.ransomware.live/v2/countryvictims/TW"


def tw_victim(name="Taiwan Co", group="Storm", discovered="2026-10-25 08:00:00", **extra):
    """countryvictims 端點的紀錄。欄位名稱與 recentvictims 不同(2026-11-11 實測):受害者是 `post_title`、
    集團是 `group_name`,另有 `published`、`website`;不帶逐筆網址(`post_url` 是 .onion)。值都是虛構的。"""
    rec = {"post_title": name, "group_name": group, "discovered": discovered, "published": discovered,
           "description": "tw data", "activity": "Manufacturing", "website": "example.com.tw",
           "post_url": "http://abc.onion/x", "data_size": None, "ransom": None}
    rec.update(extra)
    return rec


class TaiwanSupplementTest(unittest.TestCase):
    """最新清單只涵蓋約 4~5 天;另以 `countryvictims/TW` 補收窗口內的臺灣受害者(排程延遲時不漏收)。"""

    def collect(self, recent, tw):
        return run_collect(fetcher({RECENT_API: recent, TW_API: tw}))

    def test_a_taiwan_victim_missing_from_the_recent_list_is_added_with_country_tw(self):
        run, items = self.collect(body(victim("Fresh", discovered="2026-10-30 10:00:00")), body(tw_victim("Taiwan Co")))
        self.assertEqual([i["victimName"] for i in items], ["Fresh", "Taiwan Co"])
        added = items[1]
        self.assertEqual(added["victimCountry"], "TW")                            # 缺 country 時補 TW
        self.assertEqual(added["url"], f"{HOME}/id/VGFpd2FuIENvQFN0b3Jt")         # base64("Taiwan Co@Storm");不用 .onion
        self.assertEqual(run.health["ransomware_live"].status, "ok")

    def test_old_field_names_win_when_both_are_present(self):
        rec = tw_victim("New Name", "qilin")
        rec.update(victim="Old Name", group="akira")
        _, items = self.collect(body(victim("Fresh")), body(rec))
        self.assertEqual([(i["victimName"], i["group"]) for i in items][1], ("Old Name", "akira"))

    def test_blank_old_field_names_fall_back_to_the_new_ones(self):
        rec = tw_victim("Real Co", "qilin")
        rec.update(victim="   ", group=" ")                                       # 舊名稱只有空白
        _, items = self.collect(body(victim("Fresh")), body(rec))
        self.assertEqual([(i["victimName"], i["group"]) for i in items], [("Fresh", "storm"), ("Real Co", "qilin")])

    def test_a_blank_country_in_the_taiwan_list_becomes_tw(self):
        _, items = self.collect(body(victim("Fresh")), body(tw_victim("Blank Co", country="   ")))
        self.assertEqual([(i["victimName"], i["victimCountry"]) for i in items], [("Fresh", "TW"), ("Blank Co", "TW")])

    def test_the_older_victim_and_group_field_names_are_still_accepted(self):
        legacy = {"victim": "Legacy Co", "group": "Storm", "discovered": "2026-10-25 08:00:00"}
        _, items = self.collect(body(victim("Fresh")), body(legacy))
        self.assertEqual([(i["victimName"], i["group"], i["victimCountry"]) for i in items][1], ("Legacy Co", "storm", "TW"))

    def test_taiwan_posts_skipped_for_lacking_a_victim_name_are_reported(self):
        """窗口內、缺受害者名稱而略過的臺灣紀錄要留備註:欄位名稱改變時才不會無聲無息地一筆都收不到。"""
        nameless = [tw_victim(post_title=""), tw_victim("x", discovered="2026-10-24 08:00:00", post_title=None),
                    tw_victim("Old", discovered="2026-01-01 08:00:00", post_title="")]       # 窗口外的不計
        run, items = self.collect(body(victim("Fresh")), body(tw_victim("Kept"), *nameless))
        self.assertEqual([i["victimName"] for i in items], ["Fresh", "Kept"])
        self.assertIn("臺灣補收 2 筆缺受害者名稱,已略過", run.health["ransomware_live"].to_dict()["degraded"])

    def test_no_skip_note_when_every_taiwan_post_has_a_name(self):
        run, items = self.collect(body(victim("Fresh")), body(tw_victim("Kept")))
        self.assertEqual([i["victimName"] for i in items], ["Fresh", "Kept"])           # 前提:臺灣清單確實讀到了
        self.assertNotIn("缺受害者名稱", run.health["ransomware_live"].to_dict()["degraded"] or "")

    def test_the_same_claim_in_both_lists_is_one_item_and_keeps_the_recent_list_record(self):
        recent = body(victim("Taiwan Co", "Storm", "2026-10-30 10:00:00", url=f"{HOME}/id/FROM-RECENT"))
        run, items = self.collect(recent, body(tw_victim("Taiwan Co", "Storm", "2026-10-30 10:00:00")))
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["url"], f"{HOME}/id/FROM-RECENT")
        self.assertEqual(run.health["ransomware_live"].items, 1)

    def test_a_claim_in_both_lists_gets_tw_when_the_recent_record_has_no_country(self):
        """同一宣稱兩份清單都有:保留最新清單的紀錄(網址、日期、簡介),只在它缺國別時補 TW。"""
        tw = body(tw_victim("Taiwan Co", "Storm", "2026-10-29 08:00:00"))
        for missing in ({"country": ""}, {"country": None}, {}, {"country": "   "}):
            with self.subTest(missing=missing):
                rec = victim("Taiwan Co", "Storm", "2026-10-30 10:00:00", url=f"{HOME}/id/FROM-RECENT", description="recent text")
                rec.pop("country")
                rec.update(missing)
                _, items = self.collect(body(rec), tw)
                [item] = items
                self.assertEqual((item["victimCountry"], item["url"], item["date"][:10], item["summary"]),
                                 ("TW", f"{HOME}/id/FROM-RECENT", "2026-10-30", "recent text"))

    def test_a_recent_duplicate_of_a_taiwan_claim_is_one_item_with_tw(self):
        """M3 第 04 張:主清單重複列出的宣稱先併成一筆(見 RecentDuplicateTest),再由臺灣清單補國別。"""
        first, second = victim("Taiwan Co", "Storm", "2026-10-30 10:00:00"), victim("Taiwan Co", "Storm", "2026-10-30 09:00:00")
        first.pop("country")
        second.pop("country")
        _, items = self.collect(body(first, second), body(tw_victim("Taiwan Co", "Storm")))
        self.assertEqual([i["victimCountry"] for i in items], ["TW"])

    def test_a_country_the_recent_record_already_has_is_kept_even_if_the_claim_is_in_the_taiwan_list(self):
        tw = body(tw_victim("Taiwan Co", "Storm"))
        for given, want in (("TW", "TW"), ("us", "US")):
            with self.subTest(given=given):
                _, [item] = self.collect(body(victim("Taiwan Co", "Storm", country=given)), tw)
                self.assertEqual(item["victimCountry"], want)

    def test_a_recent_record_without_country_and_not_in_the_taiwan_list_stays_without_country(self):
        rec = victim("Elsewhere Co")
        rec.pop("country")
        _, items = self.collect(body(rec), body(tw_victim("Taiwan Co")))
        self.assertEqual([(i["victimName"], i["victimCountry"]) for i in items], [("Elsewhere Co", None), ("Taiwan Co", "TW")])

    def test_raw_counts_only_taiwan_posts_inside_the_window(self):
        """國別端點回臺灣全期紀錄:健康列的 raw 只計窗口內者,與保留筆數同一口徑(不顯示「327 → 103」)。"""
        tw = body(tw_victim("In 1", discovered="2026-10-25 08:00:00"), tw_victim("In 2", discovered="2026-10-20 08:00:00"),
                  tw_victim("Out", discovered="2026-01-01 08:00:00"))
        run, items = self.collect(body(victim("Fresh")), tw)
        health = run.health["ransomware_live"].to_dict()
        self.assertEqual([i["victimName"] for i in items], ["Fresh", "In 1", "In 2"])
        self.assertEqual((health["items"], health["raw"]), (3, 3))

    def test_a_failed_supplement_only_leaves_a_note_with_the_cause_and_the_main_list_stays(self):
        for label, tw, cause in (("timeout", http_fetch.FetchError("timeout", "連線逾時"), "連線逾時"),
                                 ("html", b"<!DOCTYPE html><html>captcha</html>", "HTML"),
                                 ("not a list", json.dumps({"x": 1}).encode(), "結構不符"),
                                 ("no dates", body(tw_victim("A", discovered="n/a")), "可解析的日期")):
            with self.subTest(label):
                run, items = self.collect(body(victim("Fresh")), tw)
                health = run.health["ransomware_live"].to_dict()
                self.assertEqual((health["status"], health["items"]), ("ok", 1))
                self.assertIn("countryvictims/TW", health["degraded"])
                self.assertIn(cause, health["degraded"])

    def test_the_http_status_recorded_is_the_main_lists_not_the_supplements(self):
        fetch = fetcher({RECENT_API: Resp(body(victim("Fresh")), 200), TW_API: Resp(body(tw_victim()), 203)})
        run, _ = run_collect(fetch)
        self.assertEqual(run.health["ransomware_live"].http, 200)

    def test_a_taiwan_post_exactly_at_the_window_start_counts_and_one_second_earlier_does_not(self):
        tw = body(tw_victim("Edge In", discovered="2026-10-17 12:00:00"),
                  tw_victim("Edge Out", discovered="2026-10-17 11:59:59"))
        run, items = self.collect(body(victim("Fresh")), tw)
        self.assertEqual([i["victimName"] for i in items], ["Fresh", "Edge In"])
        self.assertEqual(run.health["ransomware_live"].raw, 2)

    def test_duplicates_inside_the_supplement_list_collapse_to_one_item(self):
        tw = body(tw_victim("Taiwan Co", "Storm", "2026-10-25 08:00:00"),
                  tw_victim("TAIWAN CO", "storm", "2026-10-24 08:00:00"))
        _, items = self.collect(body(victim("Fresh")), tw)
        self.assertEqual([i["victimName"] for i in items], ["Fresh", "Taiwan Co"])

    def test_a_country_the_supplement_record_already_has_is_kept_and_missing_ones_become_tw(self):
        tw = body(tw_victim("With Country", discovered="2026-10-25 08:00:00", country="de"),
                  tw_victim("Without", discovered="2026-10-24 08:00:00"),
                  tw_victim("Blank", discovered="2026-10-23 08:00:00", country=""))
        _, items = self.collect(body(victim("Fresh")), tw)
        self.assertEqual([(i["victimName"], i["victimCountry"]) for i in items],
                         [("Fresh", "TW"), ("With Country", "DE"), ("Without", "TW"), ("Blank", "TW")])

    def test_when_the_main_list_fails_the_source_is_an_error_even_if_taiwan_has_data(self):
        fetch = fetcher({RECENT_API: b"<!DOCTYPE html><html>captcha</html>", TW_API: body(tw_victim())})
        run, items = run_collect(fetch)
        health = run.health["ransomware_live"].to_dict()
        self.assertEqual((items, health["status"]), ([], "error"))
        self.assertEqual(fetch.calls, [RECENT_API])                                # 主清單失敗就不必補收


class RecentDuplicateTest(unittest.TestCase):
    """M3 第 04 張(M2 報告 L2-12):同一宣稱(同集團、同受害者 → 同一個宣稱 id)在最新清單出現兩次時只留一筆。

    否則會產生兩筆同 id 的項目;兩筆網址不同時去重不會合併,資料 PR 的驗證(項目 id 重複)失敗而卡住收集。
    保留日期較新的一筆(擁有者 2026-11-24 裁示:重新上架的宣稱仍留在視窗內;封存另外保留較早的首見日期)。
    """

    def collect(self, *rows, tw=()):
        return run_collect(fetcher({RECENT_API: body(*rows), TW_API: body(*tw)}))

    def test_the_later_of_two_listings_is_kept_whichever_comes_first(self):
        old = victim("Acme Corp", "Storm", "2026-10-28 10:00:00", url=f"{HOME}/id/OLD", description="old text")
        new = victim("Acme Corp", "Storm", "2026-10-30 10:00:00", url=f"{HOME}/id/NEW", description="new text")
        for rows in ((old, new), (new, old)):
            with self.subTest(first=rows[0]["url"]):
                _, items = self.collect(*rows)
                [item] = items
                self.assertEqual((item["date"][:10], item["url"], item["summary"]), ("2026-10-30", f"{HOME}/id/NEW", "new text"))

    def test_spelling_differences_that_give_the_same_claim_id_are_the_same_claim(self):
        a, b = victim("Acme Corp", "Storm", "2026-10-29 10:00:00"), victim("ACME CORP", "storm", "2026-10-30 10:00:00")
        self.assertEqual(claims.claim_id("Storm", "Acme Corp"), claims.claim_id("storm", "ACME CORP"))    # 前提
        _, items = self.collect(a, b)
        self.assertEqual([i["victimName"] for i in items], ["ACME CORP"])

    def test_on_the_same_timestamp_the_first_listed_is_kept(self):
        a = victim("Acme Corp", "Storm", "2026-10-30 10:00:00", url=f"{HOME}/id/FIRST")
        b = victim("Acme Corp", "Storm", "2026-10-30 10:00:00", url=f"{HOME}/id/SECOND")
        _, [item] = self.collect(a, b)
        self.assertEqual(item["url"], f"{HOME}/id/FIRST")

    def test_the_kept_listing_takes_a_country_only_the_dropped_one_had(self):
        old = victim("Acme Corp", "Storm", "2026-10-28 10:00:00", country="de")
        new = victim("Acme Corp", "Storm", "2026-10-30 10:00:00")
        new.pop("country")
        _, [item] = self.collect(old, new)
        self.assertEqual((item["date"][:10], item["victimCountry"]), ("2026-10-30", "DE"))

    def test_the_kept_listing_keeps_its_own_country(self):
        old = victim("Acme Corp", "Storm", "2026-10-28 10:00:00", country="de")
        new = victim("Acme Corp", "Storm", "2026-10-30 10:00:00", country="us")
        _, [item] = self.collect(old, new)
        self.assertEqual(item["victimCountry"], "US")

    def test_an_old_listing_does_not_hide_a_fresh_relisting(self):
        """較早那筆在視窗外、重新上架的在視窗內:宣稱照樣顯示。"""
        _, items = self.collect(victim("Acme Corp", "Storm", "2026-09-01 10:00:00"),
                                victim("Acme Corp", "Storm", "2026-10-30 10:00:00"))
        self.assertEqual([i["date"][:10] for i in items], ["2026-10-30"])

    def test_other_claims_are_untouched(self):
        """輸出依日期新到舊排(來源外殼的排序),所以這裡不比順序。"""
        _, items = self.collect(victim("A Co"), victim("B Co", discovered="2026-10-28 10:00:00"), victim("C Co"),
                                victim("B Co", discovered="2026-10-29 10:00:00"))
        self.assertEqual(sorted((i["victimName"], i["date"][:10]) for i in items),
                         [("A Co", "2026-10-30"), ("B Co", "2026-10-29"), ("C Co", "2026-10-30")])

    def test_the_merge_is_noted_with_a_count_and_raw_still_counts_every_row(self):
        run, items = self.collect(victim("A Co"), victim("A Co", discovered="2026-10-29 10:00:00"),
                                  victim("A Co", discovered="2026-10-28 10:00:00"), victim("B Co"))
        health = run.health["ransomware_live"]
        self.assertEqual(len(items), 2)
        self.assertEqual(health.raw, 4)
        self.assertTrue(any("2 筆" in n and "重複" in n for n in health.notes), health.notes)

    def test_without_duplicates_there_is_no_note(self):
        run, _ = self.collect(victim("A Co"), victim("B Co"))
        self.assertEqual(run.health["ransomware_live"].notes, [])

    def test_the_coverage_still_spans_every_listed_row(self):
        """涵蓋期看清單裡每一筆(含被併掉的),雙聚合器交叉用。"""
        run = sc.Run()
        seen = {}

        def collect(ctx):
            out = rlive.collect(ctx, fetcher({RECENT_API: body(victim("A Co", discovered="2026-10-30 10:00:00"),
                                                              victim("A Co", discovered="2026-10-26 10:00:00")),
                                              TW_API: body()}), NOW)
            seen["coverage"] = ctx.coverage
            return out

        run.collect(rlive.SPEC, collect)
        self.assertEqual(seen["coverage"].date().isoformat(), "2026-10-26")


class ResponseShapeTest(unittest.TestCase):
    def test_a_victims_wrapper_object_is_accepted_for_both_endpoints(self):
        wrap = lambda *rows: json.dumps({"victims": list(rows)}).encode()          # noqa: E731
        run, items = run_collect(fetcher({RECENT_API: wrap(victim("Fresh")), TW_API: wrap(tw_victim("Taiwan Co"))}))
        self.assertEqual([i["victimName"] for i in items], ["Fresh", "Taiwan Co"])
        self.assertEqual(run.health["ransomware_live"].notes, [])

    def test_wrapper_without_a_victims_list_is_still_a_shape_error(self):
        for raw in (json.dumps({"victims": "x"}).encode(), json.dumps({"data": []}).encode(), b"42"):
            with self.subTest(raw):
                run, items = run_collect(fetcher({RECENT_API: raw, TW_API: body()}))
                self.assertEqual((items, run.health["ransomware_live"].status), ([], "error"))
                self.assertIn("結構不符", run.health["ransomware_live"].error)

    def test_date_comes_from_discovered_then_published_then_attackdate(self):
        rows = body({"victim": "A", "group": "g", "discovered": "2026-10-30 10:00:00", "published": "2026-10-29 10:00:00"},
                    {"victim": "B", "group": "g", "published": "2026-10-29 09:00:00", "attackdate": "2026-10-01 00:00:00"},
                    {"victim": "C", "group": "g", "attackdate": "2026-10-28 08:00:00"},
                    {"victim": "D", "group": "g", "discovered": "", "published": None, "attackdate": "2026-10-27 07:00:00"})
        _, items = run_collect(fetcher({RECENT_API: rows, TW_API: body()}))
        self.assertEqual([(i["victimName"], i["date"][:19]) for i in items],
                         [("A", "2026-10-30T10:00:00"), ("B", "2026-10-29T09:00:00"),
                          ("C", "2026-10-28T08:00:00"), ("D", "2026-10-27T07:00:00")])


    def test_a_list_whose_rows_only_have_published_or_attackdate_is_not_a_date_error(self):
        rows = body({"victim": "A", "group": "g", "published": "2026-10-29 10:00:00"},
                    {"victim": "B", "group": "g", "attackdate": "2026-10-28 10:00:00"})
        run, items = run_collect(fetcher({RECENT_API: rows, TW_API: body()}))
        self.assertEqual((run.health["ransomware_live"].status, [i["victimName"] for i in items]), ("ok", ["A", "B"]))

    def test_posts_dated_in_the_future_are_dropped_in_both_lists(self):
        """相對於注入的 `now`(2026-10-31 12:00 UTC),14:00 UTC 超出容忍的 1 小時。"""
        recent = body(victim("Fresh"), victim("Future Main", discovered="2026-10-31 14:00:00"))
        tw = body(tw_victim("Future TW", discovered="2026-10-31 14:00:00"))
        run, items = run_collect(fetcher({RECENT_API: recent, TW_API: tw}))
        self.assertEqual([i["victimName"] for i in items], ["Fresh"])
        self.assertEqual(run.health["ransomware_live"].raw, 2)               # 補收的未來日期不計入窗口內的臺灣筆數


class HostileRowTest(unittest.TestCase):
    """第三方欄位型別錯誤只影響該筆,不得拖垮整批(§7.3、§5.2 欄位型別容錯);兩個端點行為一致。"""

    def rows(self):
        return [
            "just a string", 42, None, ["list"],                                    # 非物件的元素
            victim(12345, "Storm", "2026-10-30 09:00:00"),                          # 數字名稱 → "12345"
            victim("", "Storm", "2026-10-30 08:00:00"),                             # 沒有受害者名稱:不是宣稱
            victim(None, "Storm", "2026-10-30 07:00:00"),
            victim("   ", "Storm", "2026-10-30 06:30:00"),
            victim("No Group Co", None, "2026-10-30 06:00:00"),                     # 缺集團名
            victim({"name": "Dict Co"}, ["Storm", "Gang"], "2026-10-30 05:00:00"),  # 巢狀型別
            victim("Bad Date Co", discovered={"x": 1}),                             # 日期型別錯誤:只丟該筆
            victim("Desc Co", description=["a", "b"], discovered="2026-10-30 04:00:00"),
        ]

    def test_bad_rows_are_dropped_or_coerced_one_by_one_in_both_endpoints(self):
        want = ["Good Co", "12345", "No Group Co", "Dict Co", "Desc Co"]
        good = victim("Good Co", discovered="2026-10-30 10:00:00")
        # 臺灣清單的三筆無名紀錄(""、None、"   ")要留備註;最新清單的無名紀錄照舊不出聲
        for label, recent, tw, notes in (("recent", body(good, *self.rows()), body(), []),
                                         ("taiwan", body(good), body(*self.rows()), ["臺灣補收 3 筆缺受害者名稱,已略過"])):
            with self.subTest(label):
                run, items = run_collect(fetcher({RECENT_API: recent, TW_API: tw}))
                health = run.health["ransomware_live"]
                self.assertEqual(health.status, "ok")
                self.assertEqual(health.notes, notes)
                self.assertEqual([i["victimName"] for i in items], want)
                self.assertTrue(all(isinstance(i["id"], str) and len(i["id"]) == 16 for i in items))
                self.assertEqual(items[-1]["summary"], "a b")

    def test_empty_names_do_not_swallow_each_other_or_real_claims_through_deduplication(self):
        rows = body(victim("", "Storm", "2026-10-30 08:00:00"), victim("", "Storm", "2026-10-30 07:00:00"),
                    victim("Real Co", "Storm", "2026-10-30 06:00:00"))
        _, items = run_collect(fetcher({RECENT_API: rows, TW_API: body(tw_victim("", "Storm"))}))
        self.assertEqual([i["victimName"] for i in items], ["Real Co"])


if __name__ == "__main__":
    unittest.main()
