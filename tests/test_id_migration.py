"""宣稱 id 遷移(M2 第 13 張;INV-26、INV-32、§5.7 `idAliases`、§6.1、§7.1 第 4、17 步)。

正規化規則改變時,上一輪、封存、歷史中以舊規則產生的 leak-site 宣稱 id 遷到現行 id,別名表記下對應。
舊規則以「集團名沒有正規化」模擬:`make_id("rlive", "threeam", 受害者)`;現行規則把 threeam 正規化成 3am。
"""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import archive, claims, confirmations, id_migration  # noqa: E402
from collector.ids import make_id  # noqa: E402

VICTIM = "Acme Widgets"
KEY = claims.victim_key(VICTIM)
OLD = make_id("rlive", "threeam", KEY)          # 舊規則:集團名照原樣
NEW = make_id("rlive", "3am", KEY)              # 現行規則:threeam → 3am


A = {"name": "Ransomware.live", "url": "https://www.ransomware.live/a"}
B = {"name": "RansomLook", "url": "https://www.ransomlook.io/b"}


def leak(iid=OLD, **kw):
    return {"id": iid, "title": f"{VICTIM} — 遭 threeam 勒索集團公布於 leak site", "tags": ["darkweb", "ransom", "leak"],
            "victimName": VICTIM, "group": "threeam", "sourceKey": "ransomware_live", **kw}


class MigrateRecordsTest(unittest.TestCase):
    def test_a_claim_with_an_old_rule_id_moves_to_the_current_id_and_the_alias_is_recorded(self):
        assert OLD != NEW, "測試前提:新舊規則的 id 不同"
        records, aliases = id_migration.migrate_records([leak()])
        self.assertEqual([r["id"] for r in records], [NEW])
        self.assertEqual(aliases, {OLD: NEW})

    def test_records_already_on_the_current_id_and_non_claims_are_left_alone(self):
        news = {"id": "news-1", "title": "x", "tags": ["vuln"], "sourceKey": "news_bleeping"}
        current = leak(NEW)
        records, aliases = id_migration.migrate_records([current, news])
        self.assertEqual((records, aliases), ([current, news], {}))

    def test_the_input_records_are_not_modified(self):
        original = leak()
        id_migration.migrate_records([original])
        self.assertEqual(original["id"], OLD)

    def test_old_and_new_records_of_the_same_claim_become_one(self):              # 審查 Spec 1;INV-26
        old = leak(firstSeen="2026-10-01T08:00:00+08:00", corroboration=2, sources=[A])
        new = leak(NEW, group="3am", firstSeen="2026-10-02T08:00:00+08:00", corroboration=1, sources=[B])
        records, _ = id_migration.migrate_records([new, old])
        self.assertEqual([(r["id"], r["corroboration"], r["sources"]) for r in records], [(NEW, 2, [A, B])])


def stored(months):
    return archive.Loaded(months, set(), [])


class MigrateArchiveTest(unittest.TestCase):
    def test_an_old_id_record_is_rekeyed_in_its_month_and_the_month_is_reported(self):
        got, changed, aliases = id_migration.migrate_archive(stored({"2026-10": {OLD: leak(), "x": {"id": "x"}}}))
        self.assertEqual(sorted(got.months["2026-10"]), sorted([NEW, "x"]))
        self.assertEqual(got.months["2026-10"][NEW]["id"], NEW)
        self.assertEqual((changed, aliases), ({"2026-10"}, {OLD: NEW}))

    def test_old_and_new_records_of_the_same_claim_in_one_month_become_one(self):     # INV-26;決議 Q2
        old = leak(firstSeen="2026-10-01T08:00:00+08:00", lastSeen="2026-10-03T08:00:00+08:00",
                   date="2026-10-01T00:00:00+08:00", corroboration=2, sources=[A], admiralty="D3")
        new = leak(NEW, group="3am", firstSeen="2026-10-02T08:00:00+08:00", lastSeen="2026-10-05T08:00:00+08:00",
                   date="2026-10-02T00:00:00+08:00", corroboration=1, sources=[B], admiralty="D4", mergedIds=["m1"])
        got, _, _ = id_migration.migrate_archive(stored({"2026-10": {OLD: old, NEW: new}}))
        self.assertEqual(list(got.months["2026-10"]), [NEW])
        rec = got.months["2026-10"][NEW]
        self.assertEqual({k: rec.get(k) for k in ("id", "corroboration", "sources", "firstSeen", "lastSeen", "date",
                                                  "mergedIds", "admiralty", "group")},
                         {"id": NEW, "corroboration": 2, "sources": [A, B], "firstSeen": "2026-10-01T08:00:00+08:00",
                          "lastSeen": "2026-10-05T08:00:00+08:00", "date": "2026-10-01T00:00:00+08:00",
                          "mergedIds": ["m1"], "admiralty": "D3", "group": "threeam"})   # 其餘欄位以較早首見者為準

    def test_missing_times_and_an_earlier_date_on_the_later_record_are_handled(self):   # 決議 Q2 的邊界
        # 舊 id 那筆沒有 firstSeen(讀回時可能是 None)、只有 lastSeen,日期卻比較早
        old = leak(firstSeen=None, lastSeen="2026-10-06T08:00:00+08:00", date="2026-10-01T00:00:00+08:00", admiralty="D3")
        new = leak(NEW, group="3am", firstSeen="2026-10-02T08:00:00+08:00", date="2026-10-05T00:00:00+08:00", admiralty="D4")
        got, _, _ = id_migration.migrate_archive(stored({"2026-10": {OLD: old, NEW: new}}))
        rec = got.months["2026-10"][NEW]
        self.assertEqual({k: rec.get(k) for k in ("admiralty", "firstSeen", "lastSeen", "date")},
                         {"admiralty": "D4",                            # 沒有首見時間的那筆不當基準
                          "firstSeen": "2026-10-02T08:00:00+08:00",
                          "lastSeen": "2026-10-06T08:00:00+08:00",       # 只有另一筆有:取它的
                          "date": "2026-10-01T00:00:00+08:00"})          # date 取早,不論哪筆首見較早

    def test_the_same_claim_in_two_months_is_kept_in_the_earliest_month_only(self):      # INV-27
        new = leak(NEW, group="3am", firstSeen="2026-09-30T08:00:00+08:00", corroboration=1, sources=[B])
        old = leak(firstSeen="2026-10-02T08:00:00+08:00", corroboration=2, sources=[A])
        got, changed, _ = id_migration.migrate_archive(stored({"2026-09": {NEW: new}, "2026-10": {OLD: old}}))
        self.assertEqual((list(got.months["2026-09"]), got.months["2026-10"]), ([NEW], {}))
        self.assertEqual(got.months["2026-09"][NEW]["corroboration"], 2)
        self.assertEqual(changed, {"2026-09", "2026-10"})

    def test_an_archive_already_on_current_ids_is_unchanged(self):                       # 冪等
        months = {"2026-10": {NEW: leak(NEW, group="3am")}}
        got, changed, aliases = id_migration.migrate_archive(stored(months))
        self.assertEqual((got.months, changed, aliases), (months, set(), {}))


def event(date, title="t"):
    return {"date": date, "kinds": ["unverified"], "title": title, "priority": "P3", "companies": []}


class MigrateEventsTest(unittest.TestCase):
    def test_event_keys_follow_the_aliases_and_other_events_are_kept(self):
        got = id_migration.migrate_events({OLD: event("2026-10-02"), "x": event("2026-10-01")}, {OLD: NEW})
        self.assertEqual(got, {NEW: event("2026-10-02"), "x": event("2026-10-01")})

    def test_when_both_keys_exist_the_earlier_event_day_is_kept(self):               # 決議 Q3
        for old_day, new_day, kept in (("2026-10-01", "2026-10-03", "舊"), ("2026-10-05", "2026-10-03", "新")):
            with self.subTest(old_day=old_day, new_day=new_day):
                got = id_migration.migrate_events({OLD: event(old_day, "舊"), NEW: event(new_day, "新")}, {OLD: NEW})
                self.assertEqual(list(got), [NEW])
                self.assertEqual(got[NEW]["title"], kept)

    def test_alias_chains_are_followed_to_the_current_id(self):                      # 規則改了不只一次
        got = id_migration.migrate_events({"oldest": event("2026-10-02")}, {"oldest": OLD, OLD: NEW})
        self.assertEqual(list(got), [NEW])

    def test_the_input_events_are_not_modified(self):
        events = {OLD: event("2026-10-02")}
        id_migration.migrate_events(events, {OLD: NEW})
        self.assertEqual(list(events), [OLD])


def confirmation_set(*match_ids, status="confirmed"):
    rows = [{"match": {"id": mid}, "status": status, "evidence_type": "VICTIM_STATEMENT",
             "evidence_urls": ["https://example.com/statement"], "confirmed_at": "2026-10-01T09:00:00+08:00",
             "confirmed_by": "CSIRT-A1", **({"retracted_at": "2026-10-02T09:00:00+08:00", "retracted_reason": "r"}
                                            if status == "retracted" else {})} for mid in match_ids]
    return confirmations.parse_confirmations({"schemaVersion": 1, "confirmations": rows},
                                             datetime(2026, 11, 2, tzinfo=timezone.utc))


class PersistedAliasesTest(unittest.TestCase):
    """§5.7:`history.idAliases` 只保留確認/撤回列實際引用的舊 id;值追到現行 id。"""

    def test_only_old_ids_referenced_by_a_confirmation_or_retraction_are_kept(self):
        aliases = {OLD: NEW, "unreferenced": "z", "retracted-old": "r-new"}
        both = confirmation_set(OLD)
        both.retractions += confirmation_set("retracted-old", status="retracted").retractions
        self.assertEqual(both.warnings, [], "前提:確認與撤回列都有效")
        self.assertEqual(id_migration.persisted_aliases(aliases, both), {OLD: NEW, "retracted-old": "r-new"})

    def test_values_are_resolved_to_the_current_id(self):
        got = id_migration.persisted_aliases({"oldest": OLD, OLD: NEW}, confirmation_set("oldest"))
        self.assertEqual(got, {"oldest": NEW})

    def test_nothing_referenced_means_an_empty_table(self):
        self.assertEqual(id_migration.persisted_aliases({OLD: NEW}, confirmation_set()), {})


class MigrateTest(unittest.TestCase):
    """整輪的入口 `migrate`:最終別名表確定後,`mergedIds` 與歷史事件都沿它遷移(審查 Spec 2、3)。"""

    def test_merged_ids_in_the_previous_round_and_the_archive_follow_the_aliases(self):
        card = {"id": "news-1", "title": "x", "tags": [], "mergedIds": [OLD, "other"]}   # 去重時併入了舊 id 的宣稱
        got = id_migration.migrate([dict(card)], stored({"2026-09": {"news-1": dict(card)}, "2026-10": {OLD: leak()}}),
                                   {}, {})
        self.assertEqual(got.items[0]["mergedIds"], [NEW, "other"])
        self.assertEqual(got.stored.months["2026-09"]["news-1"]["mergedIds"], [NEW, "other"])
        self.assertEqual(got.changed_months, {"2026-09", "2026-10"})

    def test_a_rule_reverted_to_an_earlier_one_leaves_no_alias_cycle(self):
        # 上一次遷移是 NEW → OLD(記在歷史的 idAliases),這次規則改回來:OLD → NEW
        got = id_migration.migrate([], stored({"2026-10": {OLD: leak()}}), {OLD: event("2026-10-02")}, {NEW: OLD})
        self.assertEqual(got.aliases, {OLD: NEW})
        self.assertEqual(list(got.events), [NEW])

    def test_a_self_referencing_alias_read_back_from_history_is_dropped(self):    # 不把 {x: x} 寫回去
        got = id_migration.migrate([], stored({}), {}, {"x": "x", OLD: NEW})
        self.assertEqual(got.aliases, {OLD: NEW})

    def test_existing_alias_chains_are_kept(self):
        got = id_migration.migrate([], stored({"2026-10": {OLD: leak()}}), {}, {"oldest": OLD})
        self.assertEqual(got.aliases, {"oldest": OLD, OLD: NEW})

    def test_state_already_on_current_ids_is_unchanged(self):                      # 冪等
        months = {"2026-10": {NEW: leak(NEW, group="3am", mergedIds=["x"])}}
        got = id_migration.migrate([leak(NEW, group="3am")], stored(months), {NEW: event("2026-10-02")}, {OLD: NEW})
        self.assertEqual((got.stored.months, got.changed_months, list(got.events), got.aliases),
                         (months, set(), [NEW], {OLD: NEW}))


if __name__ == "__main__":
    unittest.main()
