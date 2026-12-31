"""月封存(SPEC §5.1、§5.2 `firstSeen`/`lastSeen`、§7.2;INV-24、INV-27;M2 第 03 張)。

全部用固定資料,不連外網、不動 `docs/`。
"""
import json
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import archive  # noqa: E402

UTC = timezone.utc
NOW = datetime(2026, 11, 10, 4, 0, tzinfo=UTC)
NOW_ISO = "2026-11-10T12:00:00+08:00"
LEGACY = ROOT / "tests" / "fixtures" / "legacy_archive_2026-10.json"   # 舊系統 2026-10 封存的三筆(暗網那筆已遮蔽)


def stored(months, unreadable=()):
    """`merge()` 的輸入:像 `read_months()` 讀回的結果。"""
    return archive.Loaded(months, set(unreadable), [])


def item(iid, date="2026-11-09T08:00:00+08:00", **extra):
    return {"id": iid, "date": date, "title": f"項目 {iid}", "corroboration": 1,
            "sources": [{"name": "src", "url": f"https://example.com/{iid}"}], **extra}


class MergeTest(unittest.TestCase):
    def test_a_new_item_lands_in_its_month_with_first_and_last_seen_set_to_this_round(self):
        merged = archive.merge(stored({}), [item("a")], NOW)
        self.assertEqual(merged.months, {"2026-11": {"a": {**item("a"), "firstSeen": NOW_ISO, "lastSeen": NOW_ISO}}})
        self.assertEqual(merged.dirty, {"2026-11"})

    def test_an_item_seen_again_is_merged_keeping_first_seen_and_updating_last_seen(self):
        earlier = "2026-11-09T12:00:00+08:00"
        months = {"2026-11": {"a": {**item("a"), "firstSeen": earlier, "lastSeen": earlier}}}
        merged = archive.merge(stored(months), [item("a")], NOW)
        self.assertEqual(list(merged.months["2026-11"]), ["a"])
        record = merged.months["2026-11"]["a"]
        self.assertEqual((record["firstSeen"], record["lastSeen"]), (earlier, NOW_ISO))

    def test_merging_keeps_the_highest_corroboration_the_union_of_sources_and_the_earlier_date(self):   # §7.2、D5
        earlier = "2026-11-09T12:00:00+08:00"
        a, b, c = ({"name": n, "url": f"https://example.com/{n}"} for n in ("a", "b", "c"))
        months = {"2026-11": {"x": {"id": "x", "date": "2026-11-08T08:00:00+08:00", "title": "舊標題", "priority": "P1",
                                    "corroboration": 2, "sources": [a, b], "firstSeen": earlier, "lastSeen": earlier}}}
        current = {"id": "x", "date": "2026-11-09T08:00:00+08:00", "title": "新標題", "priority": "P2",
                   "corroboration": 1, "sources": [{"name": "b 的另一個名稱", "url": b["url"]}, c]}
        merged = archive.merge(stored(months), [current], NOW)
        self.assertEqual(merged.months["2026-11"]["x"], {
            "id": "x", "date": "2026-11-08T08:00:00+08:00", "title": "新標題", "priority": "P2",
            "corroboration": 2, "sources": [a, b, c], "firstSeen": earlier, "lastSeen": NOW_ISO})

    def test_merged_ids_are_a_union_across_rounds(self):                      # M2 第 12 張決議 E5④
        months = {"2026-11": {"x": {**item("x"), "mergedIds": ["a", "b"], "firstSeen": NOW_ISO, "lastSeen": NOW_ISO}}}
        merged = archive.merge(stored(months), [{**item("x"), "mergedIds": ["b", "c"]}], NOW)
        self.assertEqual(merged.months["2026-11"]["x"]["mergedIds"], ["a", "b", "c"])
        plain = archive.merge(stored(months), [item("x")], NOW)
        self.assertEqual(plain.months["2026-11"]["x"]["mergedIds"], ["a", "b"], "本輪沒有併入時保留既有的")

    def test_fields_only_the_archived_record_has_are_kept_and_this_round_overrides_the_rest(self):   # D5 補充
        earlier = "2026-11-09T12:00:00+08:00"
        months = {"2026-11": {"x": {**item("x", title="舊標題", mergedIds=["y"], kevDueDate="2026-11-30"),
                                    "firstSeen": earlier, "lastSeen": earlier}}}
        record = archive.merge(stored(months), [item("x", title="新標題")], NOW).months["2026-11"]["x"]
        self.assertEqual((record["mergedIds"], record["kevDueDate"], record["title"]), (["y"], "2026-11-30", "新標題"))

    def test_first_seen_is_the_earlier_and_last_seen_the_later_even_when_the_stored_times_are_ahead(self):   # §7.2
        ahead = "2026-11-11T00:00:00+08:00"          # 時鐘偏移或回放:既有紀錄比本輪還晚
        months = {"2026-11": {"x": {**item("x"), "firstSeen": ahead, "lastSeen": ahead}}}
        record = archive.merge(stored(months), [item("x")], NOW).months["2026-11"]["x"]
        self.assertEqual((record["firstSeen"], record["lastSeen"]), (NOW_ISO, ahead))

    def test_an_archived_dateless_item_seen_again_next_month_stays_in_its_original_month(self):   # INV-27
        october = "2026-10-30T12:00:00+08:00"
        months = {"2026-10": {"d": {**item("d", date=october, dateInferred=True),
                                    "firstSeen": october, "lastSeen": october}}}
        merged = archive.merge(stored(months), [item("d", date=NOW_ISO, dateInferred=True)], NOW)
        self.assertEqual(list(merged.months), ["2026-10"])
        record = merged.months["2026-10"]["d"]
        self.assertEqual((record["date"], record["firstSeen"], record["lastSeen"]), (october, october, NOW_ISO))
        self.assertEqual(merged.dirty, {"2026-10"})

    def test_an_id_already_in_several_months_is_merged_into_the_earliest_one(self):   # 與舊系統一致
        sept, octo = "2026-09-30T12:00:00+08:00", "2026-10-01T12:00:00+08:00"
        months = {"2026-10": {"a": {**item("a", date=octo), "firstSeen": octo, "lastSeen": octo}},
                  "2026-09": {"a": {**item("a", date=sept), "firstSeen": sept, "lastSeen": sept}}}
        merged = archive.merge(stored(months), [item("a")], NOW)
        self.assertEqual(merged.dirty, {"2026-09"})
        self.assertEqual(merged.months["2026-09"]["a"]["lastSeen"], NOW_ISO)
        self.assertEqual(merged.months["2026-10"]["a"]["lastSeen"], octo)

    def test_the_month_is_taken_in_taipei_time(self):   # 決議 D4
        cases = (("2026-10-31T17:00:00Z", "2026-11"),            # 臺北 11/01 01:00
                 ("2026-10-31T15:59:59Z", "2026-10"),            # 臺北 10/31 23:59:59
                 ("2026-11-01T00:30:00+08:00", "2026-11"))
        for date, month in cases:
            with self.subTest(date=date):
                self.assertEqual(list(archive.merge(stored({}), [item("a", date=date)], NOW).months), [month])

    def test_items_of_an_unreadable_month_are_not_archived_this_round(self):   # 決議 D3:不以空殼覆寫損毀的月份
        merged = archive.merge(stored({}, unreadable={"2026-11"}),
                               [item("oct", date="2026-10-01T08:00:00+08:00"), item("nov")], NOW)
        self.assertEqual(list(merged.months), ["2026-10"])
        self.assertEqual(merged.dirty, {"2026-10"})


class UncleanMonthsTest(unittest.TestCase):
    """哪些既有月份要重寫才會乾淨(M2 第 15 張;§10.3、AC-P02):判斷用的就是寫檔出口的 `pii.mask_item`。"""

    RAW = {"id": "c1", "date": "2026-10-05T12:00:00+08:00", "sourceKey": "ransomlook", "victimName": "Acme Widgets Ltd",
           "title": "Acme Widgets Ltd — leak", "summary": "about Acme Widgets Ltd"}

    def test_only_the_months_holding_a_record_the_gate_would_still_change_are_reported(self):
        vuln = item("v1", sourceKey="cisa_kev", title="CVE mail a@b.corp")          # 不是暗網項目:寫檔出口不動它
        masked = archive.pii.mask_item(dict(self.RAW, id="c0"))                      # 已經遮過的暗網紀錄
        loaded = stored({"2026-09": {"c0": masked}, "2026-10": {"c1": self.RAW, "c0": masked}, "2026-11": {"v1": vuln}})
        snapshot = json.loads(json.dumps(loaded.months))
        self.assertEqual(archive.unclean_months(loaded), ({"2026-10"}, 0))
        self.assertEqual(loaded.months, snapshot)                                    # 只判斷,不改呼叫端的物件

    def test_a_record_that_cannot_be_masked_counts_and_marks_its_month_for_the_write_gate_to_drop(self):   # AC-G09
        real = archive.pii.mask_item

        def mask(rec):
            if rec["id"] == "c2":
                raise RuntimeError("boom")
            return real(rec)

        masked = real(self.RAW)
        loaded = stored({"2026-10": {"c2": dict(masked, id="c2"), "c1": masked}, "2026-11": {"c1": masked}})
        with mock.patch.object(archive.pii, "mask_item", side_effect=mask):
            self.assertEqual(archive.unclean_months(loaded), ({"2026-10"}, 1))


class LastJudgementsTest(unittest.TestCase):
    """升降級的比較基準(§6.9「封存的最後判定」;M2 第 05 張預設做法第 4 點)。"""

    def test_every_archived_id_is_indexed_and_the_earliest_month_wins_as_merge_keeps_updating_it(self):
        # `merge()` 把已封存的 id 併進最早的月份(INV-27),所以最早月份那筆才是最後判定;較晚月份那筆不再更新。
        # 月份刻意由新到舊放進字典(`read_months()` 是由舊到新):結果不得依賴字典的插入順序
        months = {"2026-10": {"a": item("a", priority="P2")},
                  "2026-09": {"a": item("a", priority="P1"), "b": item("b", priority="P3")}}
        got = archive.last_judgements(stored(months))
        self.assertEqual({k: v["priority"] for k, v in got.items()}, {"a": "P1", "b": "P3"})


class ExpiredMonthsTest(unittest.TestCase):
    def test_only_months_that_ended_more_than_120_days_ago_expire(self):   # §5.1、決議 D2
        # NOW 是臺北 11/10 12:00;往前 120 天是臺北 7/13 12:00。6 月整月都在那之前,7 月還有幾天在保留期內
        self.assertEqual(archive.expired_months(["2026-11", "2026-07", "2026-06", "2026-05"], NOW),
                         ["2026-05", "2026-06"])

    def test_a_month_expires_exactly_when_its_last_moment_is_120_days_old(self):
        # 6 月結束於臺北 7/1 00:00;再過 120 天是臺北 10/29 00:00
        june_end_plus_120 = datetime(2026, 10, 28, 16, 0, tzinfo=UTC)
        self.assertEqual(archive.expired_months(["2026-06"], june_end_plus_120), ["2026-06"])
        self.assertEqual(archive.expired_months(["2026-06"], june_end_plus_120 - timedelta(seconds=1)), [])

    def test_december_ends_at_the_start_of_next_year(self):
        jan_1_plus_120 = datetime(2026, 4, 30, 16, 0, tzinfo=UTC)          # 臺北 2026-05-01 00:00
        self.assertEqual(archive.expired_months(["2025-12", "2026-01"], jan_1_plus_120), ["2025-12"])
        self.assertEqual(archive.expired_months(["2025-12"], jan_1_plus_120 - timedelta(seconds=1)), [])


class ReadMonthsTest(unittest.TestCase):
    def setUp(self):
        self.docs = Path(tempfile.mkdtemp()) / "docs"
        self.addCleanup(shutil.rmtree, self.docs.parent)
        self.dir = self.docs / "data" / "archive"
        self.dir.mkdir(parents=True)

    def test_a_legacy_month_reads_back_and_can_be_merged(self):   # 相容舊格式:缺 dateInferred、sourceTags 的紀錄
        shutil.copy(LEGACY, self.dir / "2026-10.json")
        (self.dir / "index.json").write_text('{"months": [], "updatedAt": "x"}', encoding="utf-8")
        legacy = json.loads(LEGACY.read_text(encoding="utf-8"))["items"]
        loaded = archive.read_months(self.docs)
        self.assertEqual(list(loaded.months), ["2026-10"])
        self.assertEqual(loaded.months["2026-10"], legacy)
        self.assertEqual((loaded.unreadable, loaded.warnings), (set(), []))   # 索引檔不是月份,不算損毀
        kev_id = "a620eeace452abb7"
        merged = archive.merge(loaded, [item(kev_id, date=legacy[kev_id]["date"])], NOW)
        self.assertEqual(merged.months["2026-10"][kev_id]["firstSeen"], legacy[kev_id]["firstSeen"])
        self.assertEqual(merged.dirty, {"2026-10"})

    def test_a_month_whose_content_cannot_be_read_is_unreadable_and_the_others_still_read(self):   # M3 第 05 張(L2-09)
        import unreadable
        for kind in unreadable.KINDS:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp) / "data" / "archive"
                folder.mkdir(parents=True)
                (folder / "2026-10.json").write_text('{"items": {"a": {"id": "a"}}}', encoding="utf-8")
                unreadable.make(folder / "2026-09.json", kind)
                loaded = archive.read_months(Path(tmp))
                self.assertEqual(loaded.unreadable, {"2026-09"})
                self.assertEqual(set(loaded.months), {"2026-10"})
                [warning] = loaded.warnings
                self.assertIn("封存 2026-09 無法讀取", warning)

    def test_a_damaged_month_is_reported_unreadable_and_the_others_still_read(self):   # 決議 D3
        good = {"a": {**item("a", date="2026-10-01T08:00:00+08:00"), "firstSeen": NOW_ISO, "lastSeen": NOW_ISO}}
        for name, text in (("不是 JSON", "{broken"), ("頂層不是字典", "[]"), ("items 不是字典", '{"items": []}')):
            with self.subTest(damage=name):
                (self.dir / "2026-10.json").write_text(json.dumps({"items": good}), encoding="utf-8")
                (self.dir / "2026-11.json").write_text(text, encoding="utf-8")
                loaded = archive.read_months(self.docs)
                self.assertEqual(loaded.months, {"2026-10": good})
                self.assertEqual(loaded.unreadable, {"2026-11"})
                self.assertEqual(len(loaded.warnings), 1)
                self.assertIn("2026-11", loaded.warnings[0])

    def test_a_month_file_named_with_full_width_digits_is_not_read(self):   # 只認半形數字(同刪檔出口)
        # 月份段是字面的 0、1,只有 `\d` 的年份會命中全形數字
        (self.dir / "２０２６-10.json").write_text(json.dumps({"items": {}}), encoding="utf-8")
        loaded = archive.read_months(self.docs)
        self.assertEqual((loaded.months, loaded.unreadable, loaded.warnings), ({}, set(), []))

    def write_month(self, month, records):
        (self.dir / f"{month}.json").write_text(json.dumps({"items": records}, ensure_ascii=False), encoding="utf-8")

    def test_a_missing_or_non_string_first_seen_falls_back_to_last_seen_then_to_this_round(self):   # §5.2 型別容錯
        last = "2026-10-02T12:00:00+08:00"
        october = "2026-10-01T08:00:00+08:00"
        self.write_month("2026-10", {"a": item("a", date=october, lastSeen=last),
                                     "b": item("b", date=october, firstSeen=123, lastSeen=last),
                                     "c": item("c", date=october)})
        loaded = archive.read_months(self.docs)
        self.assertEqual([loaded.months["2026-10"][i].get("firstSeen") for i in "abc"], [last, last, None])
        merged = archive.merge(loaded, [item(i, date=october) for i in "abc"], NOW)
        self.assertEqual([merged.months["2026-10"][i]["firstSeen"] for i in "abc"], [last, last, NOW_ISO])

    def test_a_corroboration_that_is_not_an_integer_of_at_least_one_reads_back_as_one(self):   # §5.2 型別容錯
        october = "2026-10-01T08:00:00+08:00"
        values = {"ok": 2, "str": "2", "bool": True, "zero": 0, "float": 2.5, "null": None}
        self.write_month("2026-10", {k: item(k, date=october, corroboration=v) for k, v in values.items()})
        loaded = archive.read_months(self.docs)
        self.assertEqual({k: (type(r["corroboration"]), r["corroboration"]) for k, r in loaded.months["2026-10"].items()},
                         {k: (int, 2 if k == "ok" else 1) for k in values})   # 連型別一起比:True == 1

    def test_broken_sources_are_dropped_and_the_rest_still_merge(self):   # §5.2 型別容錯
        october = "2026-10-01T08:00:00+08:00"
        ok = {"name": "ok", "url": "https://example.com/ok"}
        self.write_month("2026-10", {"list": item("list", date=october, sources=[ok, "bad", None, 3]),
                                     "str": item("str", date=october, sources="https://example.com/x"),
                                     "null": item("null", date=october, sources=None)})
        loaded = archive.read_months(self.docs)
        self.assertEqual({k: r["sources"] for k, r in loaded.months["2026-10"].items()},
                         {"list": [ok], "str": [], "null": []})
        merged = archive.merge(loaded, [item("list", date=october)], NOW)
        self.assertEqual(merged.months["2026-10"]["list"]["sources"], [ok, *item("list")["sources"]])

    def test_a_record_that_is_not_a_dict_or_whose_key_is_not_its_id_is_dropped_with_a_warning(self):
        october = "2026-10-01T08:00:00+08:00"
        records = {"ok": item("ok", date=october), "list": [1], "text": "x",
                   "other": item("not-other", date=october), "no-id": {"date": october}}
        self.write_month("2026-10", records)
        loaded = archive.read_months(self.docs)
        self.assertEqual(list(loaded.months["2026-10"]), ["ok"])
        self.assertEqual(loaded.unreadable, set())
        self.assertEqual(len(loaded.warnings), 1)
        self.assertIn("2026-10", loaded.warnings[0])
        self.assertIn("4", loaded.warnings[0])

class MonthSizesTest(unittest.TestCase):
    """M4 第 44 張:各月封存檔的筆數與位元組(只量、不改)。"""

    def setUp(self):
        self.docs = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.docs, ignore_errors=True)
        self.folder = self.docs / "data" / "archive"
        self.folder.mkdir(parents=True)

    def put(self, name, text):
        (self.folder / name).write_bytes(text.encode("utf-8"))

    def test_bytes_are_the_file_size_on_disk_and_months_are_sorted(self):
        self.put("2026-12.json", '{"items": {"a": {"id": "a", "title": "臺灣"}}}\n')
        self.put("2026-11.json", '{"items": {}}')
        sizes = archive.month_sizes(self.docs, {"2026-12": {"a": {}, "b": {}}, "2026-11": {}})
        self.assertEqual(sizes, [{"month": "2026-11", "count": 0, "bytes": 13},
                                 {"month": "2026-12", "count": 2, "bytes": 49}])     # 45 個字元;「臺灣」是 6 個位元組

    def test_file_not_in_months_is_listed_with_unknown_count(self):
        self.put("2026-10.json", "不是 JSON")          # 讀不了、本輪沒改寫的月份:檔案還在,大小照量
        self.put("2026-12.json", "{}")
        self.assertEqual(archive.month_sizes(self.docs, {"2026-12": {"a": {}}}),
                         [{"month": "2026-10", "count": None, "bytes": 11}, {"month": "2026-12", "count": 1, "bytes": 2}])

    def test_only_month_files_count(self):
        for name in ("index.json", "2026-12.json.tmp", "notes.txt", "2026-13.json", "２０２６-12.json"):
            self.put(name, "x" * 100)
        (self.folder / "2026-09.json").mkdir()            # 同名的目錄不是月檔
        self.assertEqual(archive.month_sizes(self.docs, {}), [])

    def test_month_without_file_is_not_listed(self):
        self.put("2026-12.json", "{}")
        self.assertEqual([s["month"] for s in archive.month_sizes(self.docs, {"2026-12": {}, "2026-08": {"a": {}}})], ["2026-12"])

    def test_a_file_that_cannot_be_measured_is_skipped_and_the_rest_is_kept(self):
        """量測只是警示用:量不到某個檔(被刪、權限、I/O 錯誤)不得讓整輪中止。"""
        self.put("2026-11.json", "{}")
        self.put("2026-12.json", "{}{}")
        real = Path.stat

        def stat(path, **kw):
            if path.name == "2026-11.json" and stat.armed:
                raise PermissionError("讀不到")
            return real(path, **kw)
        stat.armed = False
        with mock.patch.object(Path, "is_file", lambda path: path.name.startswith("2026-")), \
                mock.patch.object(Path, "stat", stat):
            stat.armed = True
            sizes = archive.month_sizes(self.docs, {"2026-11": {}, "2026-12": {}})
        self.assertEqual(sizes, [{"month": "2026-12", "count": 0, "bytes": 4}])

    def test_a_folder_that_cannot_be_listed_gives_empty_list(self):
        self.put("2026-12.json", "{}")
        with mock.patch.object(Path, "iterdir", side_effect=PermissionError("讀不到")):
            self.assertEqual(archive.month_sizes(self.docs, {"2026-12": {}}), [])

    def test_missing_folder_gives_empty_list(self):
        self.assertEqual(archive.month_sizes(self.docs / "nowhere", {"2026-12": {}}), [])


class SizeWarningsTest(unittest.TestCase):
    def test_warns_only_strictly_above_the_limit(self):
        at, over = {"month": "2026-11", "count": 1, "bytes": 1000}, {"month": "2026-12", "count": 1, "bytes": 1001}
        self.assertEqual(archive.size_warnings([at], limit=1000), [])
        self.assertEqual(len(archive.size_warnings([at, over], limit=1000)), 1)
        self.assertEqual(archive.size_warnings([], limit=0), [])
        self.assertEqual(len(archive.size_warnings([over], limit=0)), 1)        # 門檻 0 是 0,不是「沒給」

    def test_wording_names_the_file_its_size_and_the_limit(self):
        sizes = [{"month": "2027-03", "count": 9000, "bytes": 21_440_000}, {"month": "2027-04", "count": None, "bytes": 20_000_001}]
        self.assertEqual(archive.size_warnings(sizes, limit=20_000_000),
                         ["archive-size: 2027-03.json 21.4 MB,超過 20.0 MB(9000 筆)",
                          "archive-size: 2027-04.json 20.0 MB,超過 20.0 MB"])

    def test_default_limit_comes_from_the_rules_table(self):
        from collector import rules_table
        limit = rules_table.PARAMS["archiveMonthWarnBytes"]
        self.assertEqual(limit, 20_000_000)
        self.assertEqual(archive.MONTH_WARN_BYTES, limit)
        one = lambda n: archive.size_warnings([{"month": "2026-12", "count": 1, "bytes": n}])   # noqa: E731
        self.assertEqual((len(one(limit)), len(one(limit + 1))), (0, 1))


if __name__ == "__main__":
    unittest.main()
