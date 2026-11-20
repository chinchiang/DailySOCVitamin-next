"""回放差異工具(SPEC §6.13、決議 V-2;AC-C02 的最小版;M1 第 15 張)。

一「筆」差異＝一個至少有一個判定欄位不同的項目(與 §13.11 的「258 筆」同義);細節逐欄位列出。
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collector import judge_chain, replay  # noqa: E402


def out_item(**kw):
    item = {"id": "a", "title": "t", "priority": "P2", "priorityRule": "R-EPSS-HIGH", "admiralty": "B3",
            "confidence": "credible", "action": "HUNT", "owner": "SOC L2(Detection Queue)", "sla": "本週",
            "assessment": {"confLevel": "中", "verify": "需人工覆核", "twLevel": "無", "twNoteZh": "", "twNoteEn": "",
                           "action": "需交叉驗證", "srcHealth": "OK"}}
    item.update(kw)
    return item


class DiffItemsTest(unittest.TestCase):
    def test_identical_outputs_have_no_differences(self):
        side = {"a": out_item()}
        self.assertEqual(replay.diff_items(side, copy.deepcopy(side)), [])

    def test_an_assessment_key_on_one_side_only_is_listed_with_none_on_the_other(self):   # 新版拿掉或新增評估鍵
        before, after = {"a": out_item()}, {"a": out_item()}
        del after["a"]["assessment"]["srcHealth"]
        after["a"]["assessment"]["newKey"] = "x"
        self.assertEqual(replay.diff_items(before, after), [
            {"id": "a", "changes": {"assessment.srcHealth": ["OK", None], "assessment.newKey": [None, "x"]}}])

    def test_changed_fields_are_listed_per_field_with_before_and_after(self):
        before = {"a": out_item()}
        after = {"a": out_item(priority="P3", priorityRule="R-RESEARCH")}
        after["a"]["assessment"]["action"] = "僅記錄"
        self.assertEqual(replay.diff_items(before, after), [
            {"id": "a", "changes": {"priority": ["P2", "P3"], "priorityRule": ["R-EPSS-HIGH", "R-RESEARCH"],
                                    "assessment.action": ["需交叉驗證", "僅記錄"]}}])

    def test_every_replayed_field_is_compared(self):
        flat_fields = ["priority", "priorityRule", "admiralty", "confidence", "action", "owner", "sla"]
        for field in flat_fields:
            after = {"a": out_item(**{field: "X"})}
            got = replay.diff_items({"a": out_item()}, after)
            self.assertEqual([list(d["changes"]) for d in got], [[field]], field)
        for key in ["confLevel", "verify", "twLevel", "twNoteZh", "twNoteEn", "action", "srcHealth"]:
            after = {"a": out_item()}
            after["a"]["assessment"][key] = "X"
            got = replay.diff_items({"a": out_item()}, after)
            self.assertEqual([list(d["changes"]) for d in got], [[f"assessment.{key}"]], key)

    def test_transition_status_is_compared_when_present(self):              # §6.13 差異欄位含 transitionStatus;M2 第 16 張
        got = replay.diff_items({"a": out_item(transitionStatus="ONGOING")}, {"a": out_item(transitionStatus="ESCALATED")})
        self.assertEqual(got, [{"id": "a", "changes": {"transitionStatus": ["ONGOING", "ESCALATED"]}}])

    def test_a_new_assessment_key_is_compared_too(self):
        after = {"a": out_item()}
        after["a"]["assessment"]["brandNew"] = "v"
        self.assertEqual(replay.diff_items({"a": out_item()}, after),
                         [{"id": "a", "changes": {"assessment.brandNew": [None, "v"]}}])

    def test_fields_outside_the_judgment_layer_are_ignored(self):
        self.assertEqual(replay.diff_items({"a": out_item()}, {"a": out_item(title="changed")}), [])

    def test_items_present_on_one_side_only_are_reported(self):
        got = replay.diff_items({"a": out_item(), "b": out_item(id="b")}, {"a": out_item(), "c": out_item(id="c")})
        self.assertEqual(got, [{"id": "b", "changes": {"(項目)": ["有", "無"]}},
                               {"id": "c", "changes": {"(項目)": ["無", "有"]}}])

    def test_results_are_sorted_by_id(self):
        before = {k: out_item(id=k) for k in ("b", "a", "c")}
        after = {k: out_item(id=k, priority="P3") for k in ("b", "a", "c")}
        self.assertEqual([d["id"] for d in replay.diff_items(before, after)], ["a", "b", "c"])


FIXTURE = ROOT / "tests" / "fixtures" / "replay_inputs.json"


def load_inputs():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class ReplayInputsTest(unittest.TestCase):
    """固定輸入必須涵蓋全部規則,否則「兩版相同差異為 0」可能只是空轉。"""

    @classmethod
    def setUpClass(cls):
        cls.outputs = judge_chain.judge_batch(load_inputs())
        cls.golden = json.loads((ROOT / "tests" / "golden" / "rules-table.json").read_text(encoding="utf-8"))

    def test_inputs_are_plain_fixed_data_with_unique_ids(self):
        data = load_inputs()
        self.assertEqual(set(data), {"confirmations", "sourceStatus", "items"})
        ids = [i["id"] for i in data["items"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_priority_rule_is_hit_by_some_input(self):
        wanted = {row["id"] for row in self.golden["priorityRules"]}
        self.assertEqual({o["priorityRule"] for o in self.outputs.values()}, wanted)

    def test_every_assignable_sop_code_is_hit_by_some_input(self):
        wanted = {row["code"] for row in self.golden["sop"]}
        self.assertEqual({o["action"] for o in self.outputs.values()}, wanted)

    def test_inputs_spread_over_every_priority_and_confidence_level(self):
        self.assertEqual({o["priority"] for o in self.outputs.values()}, {"P0", "P1", "P2", "P3"})
        self.assertEqual({o["confidence"] for o in self.outputs.values()}, {"confirmed", "credible", "unverified"})

    def test_a_health_failure_is_present_so_the_status_column_is_exercised(self):
        self.assertIn("Error", {o["assessment"]["srcHealth"] for o in self.outputs.values()})
        self.assertIn("OK", {o["assessment"]["srcHealth"] for o in self.outputs.values()})


class FieldCoverageTest(unittest.TestCase):
    """判定層日後新增輸出欄位卻忘了納入回放,測試要失敗(SPEC §6.13:欄位涵蓋判定層全部輸出)。"""

    @classmethod
    def setUpClass(cls):
        inputs = load_inputs()
        out = judge_chain.judge_batch(inputs)
        cls.touched = set()                       # 判定層新增或改動的頂層欄位
        for item in inputs["items"]:
            judged = out[item["id"]]
            cls.touched |= set(judged) - set(item)
            cls.touched |= {k for k in item if k in judged and judged[k] != item[k]}

    def test_every_touched_field_is_replayed_or_explicitly_excluded(self):
        covered = set(replay.REPLAY_FIELDS) | {replay.ASSESSMENT} | set(replay.NOT_REPLAYED)
        self.assertEqual(sorted(self.touched - covered), [])

    def test_the_exclusion_list_is_honest(self):
        self.assertEqual(set(replay.NOT_REPLAYED) & (set(replay.REPLAY_FIELDS) | {replay.ASSESSMENT}), set())
        self.assertEqual(sorted(set(replay.NOT_REPLAYED) - self.touched), [])         # 沒有過期的排除項
        for field, reason in replay.NOT_REPLAYED.items():
            self.assertTrue(reason.strip(), field)

    def test_confirmation_evidence_is_never_part_of_the_report(self):
        for private in ("confirmationSources", "confirmationRetractions"):
            self.assertIn(private, replay.NOT_REPLAYED)


def copy_tree(dest, edit=None, drop=()):
    """把 `collector/` 複製成一個獨立的程式碼樹(當作「舊」或「新」一版);可改一個檔案或拿掉某些檔案。"""
    shutil.copytree(ROOT / "collector", dest / "collector", ignore=shutil.ignore_patterns("__pycache__"))
    for name in drop:
        (dest / "collector" / name).unlink()
    if edit:
        name, old, new = edit
        path = dest / "collector" / name
        text = path.read_text(encoding="utf-8")
        assert old in text, f"測試前提不成立:{name} 裡找不到 {old!r}"
        path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return dest


class ReplayTwoVersionsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_two_identical_versions_have_zero_differences(self):
        self.assertEqual(replay.replay(FIXTURE, ROOT, copy_tree(self.tmp / "same")), {"count": 0, "diffs": []})

    def test_deliberately_changing_one_rule_gives_exactly_the_expected_difference(self):
        # epssHigh 0.5 → 0.9:只有 epss = 0.6 的 `epss-high` 掉出規則 9(P2 → P3,保底規則);
        # 評估欄位隨之:P2 ∧ cred 3 → 「需交叉驗證」;P3 ∧ cred 3 → 「僅記錄」(附錄 E assessment.action 第 6、9 列)
        head = copy_tree(self.tmp / "head", edit=("rules_table.py", '"epssHigh": 0.5', '"epssHigh": 0.9'))
        self.assertEqual(replay.replay(FIXTURE, ROOT, head), {"count": 1, "diffs": [
            {"id": "epss-high", "changes": {"priority": ["P2", "P3"], "priorityRule": ["R-EPSS-HIGH", "R-RESEARCH"],
                                            "assessment.action": ["需交叉驗證", "僅記錄"]}}]})

    def test_one_change_that_touches_two_items_gives_exactly_two_entries(self):
        # cvssCritical 9.0 → 9.6:`cvss-edge`(9.5)與 `tvn-critical`(9.1)都掉出規則
        head = copy_tree(self.tmp / "head", edit=("rules_table.py", '"cvssCritical": 9.0', '"cvssCritical": 9.6'))
        got = replay.replay(FIXTURE, ROOT, head)
        self.assertEqual(got["count"], 2)
        self.assertEqual(got["diffs"], [
            {"id": "cvss-edge", "changes": {"priority": ["P2", "P3"], "priorityRule": ["R-CVSS-EDGE", "R-RESEARCH"],
                                            "assessment.action": ["需交叉驗證", "僅記錄"]}},
            {"id": "tvn-critical", "changes": {"priority": ["P2", "P3"], "priorityRule": ["R-TVN-CRITICAL", "R-RESEARCH"],
                                               "assessment.action": ["建議納入日報", "僅記錄"]}}])

    def test_a_version_without_the_judge_chain_cannot_be_compared(self):
        # 這張自己的 PR 就是這種情況:基準分支還沒有 judge_chain
        base = copy_tree(self.tmp / "base", drop=("judge_chain.py",))
        got = replay.replay(FIXTURE, base, ROOT)
        self.assertEqual(list(got), ["unavailable"])
        self.assertEqual(list(got["unavailable"]), ["base"])
        self.assertIn("judge_chain", got["unavailable"]["base"])

    def test_a_crash_while_judging_is_reported_as_unavailable_not_as_a_traceback(self):
        head = copy_tree(self.tmp / "head", edit=("judge_chain.py", "    status = inputs.get(\"sourceStatus\", {})\n",
                                                   "    raise RuntimeError(\"boom\")\n    status = {}\n"))
        got = replay.replay(FIXTURE, ROOT, head)
        self.assertEqual(list(got), ["unavailable"])
        self.assertEqual(list(got["unavailable"]), ["head"])
        self.assertIn("判定執行失敗", got["unavailable"]["head"])
        self.assertIn("boom", got["unavailable"]["head"])

    def test_either_side_can_be_the_unavailable_one(self):
        head = copy_tree(self.tmp / "head", drop=("judge_chain.py",))
        got = replay.replay(FIXTURE, ROOT, head)
        self.assertEqual(list(got["unavailable"]), ["head"])
        both = replay.replay(FIXTURE, head, head)
        self.assertEqual(sorted(both["unavailable"]), ["base", "head"])


class ReadArchiveTest(unittest.TestCase):
    """封存輸入(`docs/data/archive/` 形狀的目錄;M2 第 16 張)。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def month(self, name, items):
        (self.dir / f"{name}.json").write_text(json.dumps({"items": items}), encoding="utf-8")

    def test_every_record_of_every_month_is_read_in_month_then_id_order(self):
        self.month("2026-10", {"b": {"id": "b"}, "a": {"id": "a"}})
        self.month("2026-09", {"z": {"id": "z"}})
        (self.dir / "index.json").write_text("{}", encoding="utf-8")               # 索引不是月份
        self.assertEqual([r["id"] for r in replay.read_archive(self.dir)], ["z", "a", "b"])

    def test_many_months_come_out_in_month_order_whatever_the_file_order(self):
        for name in ("2026-07", "2026-11", "2026-05", "2026-09", "2026-06", "2026-10", "2026-08"):   # 刻意打亂寫入順序
            self.month(name, {name: {"id": name}})
        self.assertEqual([r["id"] for r in replay.read_archive(self.dir)],
                         ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"])

    def test_items_that_are_not_an_id_keyed_dict_fail_loudly(self):
        self.month("2026-10", [{"id": "a"}])
        with self.assertRaises(replay.ArchiveError):
            replay.read_archive(self.dir)

    def test_an_unreadable_month_or_record_fails_loudly(self):                # 不得默默當成「沒有差異」
        self.month("2026-10", {"a": {"id": "a"}})
        (self.dir / "2026-11.json").write_text("{broken", encoding="utf-8")
        with self.assertRaises(replay.ArchiveError) as caught:
            replay.read_archive(self.dir)
        self.assertIn("2026-11", str(caught.exception))
        (self.dir / "2026-11.json").write_text(json.dumps({"items": {"x": {"id": "y"}}}), encoding="utf-8")
        with self.assertRaises(replay.ArchiveError):
            replay.read_archive(self.dir)

    def test_an_empty_or_missing_directory_fails_loudly(self):
        with self.assertRaises(replay.ArchiveError):
            replay.read_archive(self.dir)
        with self.assertRaises(replay.ArchiveError):
            replay.read_archive(self.dir / "nope")


class DiffKpisTest(unittest.TestCase):
    """KPI 鍵與數值的差異(AC-C02;M2 第 16 張)。"""

    def test_only_keys_whose_values_differ_are_listed_sorted_by_key(self):
        got = replay.diff_kpis({"unverified": 2, "big5": 1, "semi": 0}, {"unverified": 3, "big5": 1, "semi": 0})
        self.assertEqual(got, [{"key": "unverified", "before": 2, "after": 3}])

    def test_many_keys_come_out_sorted_whatever_the_input_order(self):     # 決定性(§13.11 第 2 點)
        keys = ["zeta", "alpha", "mu", "beta", "omega", "kappa", "delta", "eta"]
        got = replay.diff_kpis({k: 0 for k in keys}, {k: 1 for k in reversed(keys)})
        self.assertEqual([d["key"] for d in got], sorted(keys))

    def test_a_key_on_one_side_only_is_listed_with_none_on_the_other(self):   # 名單改了群組
        got = replay.diff_kpis({"ems": 1, "big5": 0}, {"big5": 0, "pcb": 2})
        self.assertEqual(got, [{"key": "ems", "before": 1, "after": None}, {"key": "pcb", "before": None, "after": 2}])


def archived_records():
    """封存回放的輸入:固定輸入以現行規則判過一次(不含確認清單),再加一筆監控名單公司遭勒索的新聞(讓 KPI 有數字)。"""
    inputs = json.loads(FIXTURE.read_text(encoding="utf-8"))
    quanta = {"id": "quanta-hit", "title": "Quanta hit by ransomware attack", "summary": "", "url": "https://example.com/q",
              "assets": "", "tags": [], "sourceTags": [], "sourceKey": "news_ithome", "tier": 4,
              "date": "2026-08-10T01:00:00+00:00", "corroboration": 1, "sources": []}
    judged = judge_chain.judge_batch({**inputs, "confirmations": [], "items": [*inputs["items"], quanta]})
    return [{**it, "firstSeen": it["date"], "lastSeen": it["date"]} for _, it in sorted(judged.items())]


class ReplayArchiveTest(unittest.TestCase):
    """以月封存為輸入的回放(M2 第 16 張;§6.13、AC-C02;第 06 張第 5 項)。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.records = archived_records()

    def test_two_identical_versions_have_no_item_or_kpi_differences(self):
        got = replay.replay_archive(self.records, ROOT, copy_tree(self.tmp / "same"))
        self.assertEqual(got, {"count": 0, "diffs": [], "kpis": []})

    def test_records_a_rule_change_would_rewrite_are_listed_with_their_transition(self):   # 第 06 張第 5 項、§6.13
        # epssHigh 0.5 → 0.9:封存裡 epss = 0.6 的 `epss-high` 重判後 P2 → P3(同固定輸入模式的案例);
        # 舊版重判結果與封存原判定相同(ONGOING),新版是降級(DE-ESCALATED)
        head = copy_tree(self.tmp / "head", edit=("rules_table.py", '"epssHigh": 0.5', '"epssHigh": 0.9'))
        got = replay.replay_archive(self.records, ROOT, head)
        self.assertEqual((got["count"], got["kpis"]), (1, []))
        self.assertEqual(got["diffs"], [{"id": "epss-high", "changes": {
            "priority": ["P2", "P3"], "priorityRule": ["R-EPSS-HIGH", "R-RESEARCH"],
            "assessment.action": ["需交叉驗證", "僅記錄"], "transitionStatus": ["ONGOING", "DE-ESCALATED"]}}])


ACME = {"id": "acmechip", "zh": "艾克米晶片", "en": "Acme Chip Works", "sub": "foundry", "aliases_zh": ["艾克米晶片"],
        "aliases_en": ["acme chip works"], "domains": []}


def with_acme(watchlist):
    return {**watchlist, "groups": [{**g, "companies": [*g["companies"], ACME]} if g["id"] == "semiconductor" else g
                                    for g in watchlist["groups"]]}


class ReplayArchiveKpiAndWatchlistTest(unittest.TestCase):
    """封存回放的 KPI 差異與名單注入(AC-C02;票第 2、3 項)。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        acme = {"id": "acme-hit", "title": "Acme Chip Works hit by ransomware attack", "summary": "", "url": "https://example.com/a",
                "assets": "", "tags": ["ransom"], "sourceTags": [], "sourceKey": "news_ithome", "tier": 4,
                "date": "2026-08-09T01:00:00+00:00", "corroboration": 1, "sources": [], "priority": "P3",
                "priorityRule": "R-RESEARCH", "confidence": "credible", "firstSeen": "x", "lastSeen": "x"}
        self.records = [*archived_records(), acme]
        self.default = json.loads((ROOT / "collector" / "watchlist.json").read_text(encoding="utf-8"))

    def test_records_are_rejudged_the_way_the_archive_is_not_judged_as_stored(self):   # 同 rejudge.record:剝衍生標籤、暗網沿用歸屬
        # 新版把 R-WATCH-HIT、R-COMPANY-VERIFY 都降成 P2。正確重判時:
        # - stale-vuln(廣達遭勒索,封存帶著舊規則的 vuln)剝掉 vuln 後走 R-WATCH-HIT → 出現差異
        # - masked-claim(遮罩的暗網宣稱,封存記著英業達)沿用歸屬後走 R-COMPANY-VERIFY → 出現差異
        quanta = next(r for r in self.records if r["id"] == "quanta-hit")
        stale = {**quanta, "id": "stale-vuln", "tags": [*quanta["tags"], "vuln"]}
        masked = "[受害者 已遮蔽#abc123]"
        claim = {"id": "masked-claim", "title": f"{masked} — claimed by qilin", "summary": "", "assets": "",
                 "url": "https://www.ransomware.live", "tags": ["darkweb", "ransom", "leak", "taiwan"],
                 "sourceTags": ["darkweb", "ransom", "leak"], "sourceKey": "ransomware_live", "victimName": masked,
                 "group": "qilin", "date": "2026-08-10T01:00:00+00:00", "corroboration": 1, "sources": [],
                 "matchedCompanies": [{"sector": "big5", "id": "inventec", "zh": "英業達", "en": "Inventec"}], "sectors": ["big5"],
                 "priority": "P1", "priorityRule": "R-COMPANY-VERIFY", "confidence": "unverified", "firstSeen": "x", "lastSeen": "x"}
        head = copy_tree(self.tmp / "head", edit=("rules_table.py", '"R-WATCH-HIT", "P1"', '"R-WATCH-HIT", "P2"'))
        rules = head / "collector" / "rules_table.py"
        rules.write_text(rules.read_text(encoding="utf-8").replace('"R-COMPANY-VERIFY", "P1"', '"R-COMPANY-VERIFY", "P2"', 1),
                         encoding="utf-8")
        got = replay.replay_archive([stale, claim], ROOT, head)
        self.assertEqual({d["id"]: d["changes"].get("priority") for d in got["diffs"]},
                         {"stale-vuln": ["P1", "P2"], "masked-claim": ["P1", "P2"]})

    def test_a_kpi_that_changes_between_versions_is_listed(self):
        # 新版不再把勒索/外洩標籤計入 ransomLeak。封存裡的 ransomLeak 事件:incident-confirmed(英業達)、
        # watch-hit(鴻海)、quanta-hit(廣達),三家公司各一件 → 3 變 0
        head = copy_tree(self.tmp / "head", edit=("events.py", 'kinds = {RANSOM_LEAK} if tags & {"ransom", "leak"} else set()',
                                                   "kinds = set()"))
        got = replay.replay_archive(self.records, ROOT, head)
        self.assertEqual(got["kpis"], [{"key": "ransomLeak", "before": 3, "after": 0}])

    def test_the_kpi_window_ends_at_the_given_now(self):                     # 第 16 張決議 P1
        head = copy_tree(self.tmp / "head", edit=("events.py", 'kinds = {RANSOM_LEAK} if tags & {"ransom", "leak"} else set()',
                                                   "kinds = set()"))
        self.assertTrue(replay.replay_archive(self.records, ROOT, head)["kpis"], "前提:預設窗口(最新項目日期)有 KPI 差異")
        later = datetime(2026, 10, 19, 4, 0, tzinfo=timezone.utc)                   # 封存的項目都在 8 月:窗口外
        self.assertEqual(replay.replay_archive(self.records, ROOT, head, now=later)["kpis"], [])

    def test_a_version_missing_the_modules_cannot_be_compared(self):
        base = copy_tree(self.tmp / "base", drop=("rejudge.py",))
        got = replay.replay_archive(self.records, base, ROOT)
        self.assertIn("rejudge", got["unavailable"]["base"])
        lines = replay.format_report(got).splitlines()
        # 封存模式無法比對時,KPI 行也寫明無法比對(作者照抄這一行到說明內文;M2 第 20 張審查)
        self.assertEqual((lines[0], lines[-1]), ("回放差異筆數:無法比對", "KPI 差異:無法比對"))

    def test_each_version_uses_its_own_watchlist_unless_one_is_given(self):   # 票第 3 項
        head = copy_tree(self.tmp / "head")
        (head / "collector" / "watchlist.json").write_text(json.dumps(with_acme(self.default), ensure_ascii=False), encoding="utf-8")
        own = replay.replay_archive(self.records, ROOT, head)
        self.assertEqual([d["id"] for d in own["diffs"]], ["acme-hit"], "前提:新版的名單多一家公司,重判結果不同")
        given = replay.replay_archive(self.records, ROOT, head, watchlist=with_acme(self.default))
        self.assertEqual((given["count"], given["kpis"]), (0, []), "指定名單時兩版都用它")


class FormatReportTest(unittest.TestCase):
    def test_count_line_comes_first_and_each_item_has_one_line(self):
        result = {"count": 2, "diffs": [
            {"id": "a", "changes": {"priority": ["P2", "P3"], "assessment.action": ["需交叉驗證", "僅記錄"]}},
            {"id": "b", "changes": {"(項目)": ["有", "無"], "sla": [None, "24h"]}}]}
        self.assertEqual(replay.format_report(result),
                         "回放差異筆數:2\n"
                         "- a: assessment.action 需交叉驗證 → 僅記錄; priority P2 → P3\n"
                         "- b: (項目) 有 → 無; sla (無) → 24h\n")

    def test_kpi_differences_follow_the_items_and_do_not_change_the_count(self):   # AC-C02;M2 第 16 張
        result = {"count": 1, "diffs": [{"id": "a", "changes": {"priority": ["P2", "P1"]}}],
                  "kpis": [{"key": "big5", "before": 1, "after": 2}, {"key": "pcb", "before": None, "after": 3}]}
        self.assertEqual(replay.format_report(result),
                         "回放差異筆數:1\n"
                         "- a: priority P2 → P1\n"
                         "KPI 差異:2\n"
                         "- big5: 1 → 2\n"
                         "- pcb: (無) → 3\n")

    def test_archive_mode_always_states_the_kpi_count_even_when_zero(self):   # 審查後:分得出「比過沒差」與「沒比」
        self.assertEqual(replay.format_report({"count": 0, "diffs": [], "kpis": []}), "回放差異筆數:0\nKPI 差異:0\n")

    def test_zero_differences_is_a_single_line(self):
        self.assertEqual(replay.format_report({"count": 0, "diffs": []}), "回放差異筆數:0\n")

    def test_unavailable_says_why_per_side(self):
        text = replay.format_report({"unavailable": {"base": "沒有 judge_chain"}})
        self.assertEqual(text, "回放差異筆數:無法比對\n- 基準版:沒有 judge_chain\n")

    def test_unavailable_archive_mode_also_states_the_kpi_line(self):       # M2 第 20 張審查
        text = replay.format_report({"unavailable": {"base": "沒有 rejudge"}, "kpis": None})
        self.assertEqual(text, "回放差異筆數:無法比對\n- 基準版:沒有 rejudge\nKPI 差異:無法比對\n")


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}).stdout.strip()


def cli(cwd, *args):
    return subprocess.run([sys.executable, "-B", "-m", "collector.replay", *args], cwd=cwd, capture_output=True,
                          text=True, encoding="utf-8")


class ReplayCliTest(unittest.TestCase):
    """用暫存的真實 git 庫驗證 `--base-ref`:第一個提交是舊版,第二個提交把 epssHigh 改成 0.9。"""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.repo = Path(cls._tmp.name)
        git(cls.repo, "init", "-q", "-b", "main")
        copy_tree(cls.repo)
        git(cls.repo, "add", "-A")
        git(cls.repo, "commit", "-q", "-m", "舊版")
        rules = cls.repo / "collector" / "rules_table.py"
        rules.write_text(rules.read_text(encoding="utf-8").replace('"epssHigh": 0.5', '"epssHigh": 0.9', 1), encoding="utf-8")
        git(cls.repo, "commit", "-q", "-am", "新版:epssHigh 0.9")
        cls.inputs = str(FIXTURE)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_base_ref_prints_the_expected_report(self):
        done = cli(self.repo, "--inputs", self.inputs, "--base-ref", "HEAD~1")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "回放差異筆數:1\n"
                                      "- epss-high: assessment.action 需交叉驗證 → 僅記錄; "
                                      "priority P2 → P3; priorityRule R-EPSS-HIGH → R-RESEARCH\n")

    def test_same_ref_means_zero_differences(self):
        done = cli(self.repo, "--inputs", self.inputs, "--base-ref", "HEAD")
        self.assertEqual((done.returncode, done.stdout), (0, "回放差異筆數:0\n"))

    def test_base_root_works_without_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = copy_tree(Path(tmp) / "base")
            done = cli(self.repo, "--inputs", self.inputs, "--base-root", str(base))
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertTrue(done.stdout.startswith("回放差異筆數:1\n"))

    def test_an_unknown_ref_fails_loudly_instead_of_passing(self):
        done = cli(self.repo, "--inputs", self.inputs, "--base-ref", "no-such-ref")
        self.assertEqual(done.returncode, 2)
        self.assertIn("基準參照", done.stderr)
        self.assertEqual(done.stdout, "")

    def test_a_base_without_the_judge_chain_is_reported_as_not_comparable(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            git(repo, "init", "-q", "-b", "main")
            copy_tree(repo, drop=("judge_chain.py",))
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", "還沒有 judge_chain 的舊版")
            shutil.copy(ROOT / "collector" / "judge_chain.py", repo / "collector" / "judge_chain.py")
            done = cli(repo, "--inputs", self.inputs, "--base-ref", "HEAD")
            self.assertEqual(done.returncode, 3, done.stderr)
            self.assertTrue(done.stdout.startswith("回放差異筆數:無法比對\n- 基準版:"), done.stdout)
            self.assertIn("judge_chain", done.stdout)

    def test_a_ref_that_has_no_collector_directory_at_all_is_not_comparable(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            git(repo, "init", "-q", "-b", "main")
            (repo / "README").write_text("還沒有 collector", encoding="utf-8")
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", "最早的基準:沒有 collector")
            copy_tree(repo)
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", "加入 collector")
            done = cli(repo, "--inputs", self.inputs, "--base-ref", "HEAD~1")
            self.assertEqual(done.returncode, 3, done.stderr)
            self.assertTrue(done.stdout.startswith("回放差異筆數:無法比對\n- 基準版:"), done.stdout)

    def test_inputs_default_to_the_committed_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = copy_tree(Path(tmp) / "base")
            done = cli(ROOT, "--base-root", str(base))
            self.assertEqual((done.returncode, done.stdout), (0, "回放差異筆數:0\n"), done.stderr)

    def archive_dir(self):
        folder = Path(tempfile.mkdtemp(dir=self.repo.parent))
        self.addCleanup(shutil.rmtree, folder, True)
        records = archived_records()
        (folder / "2026-08.json").write_text(json.dumps({"items": {r["id"]: r for r in records}}, ensure_ascii=False),
                                             encoding="utf-8")
        return folder

    def test_archive_mode_lists_rewritten_records_and_is_byte_identical_across_runs(self):   # 票第 1、4 項;第 06 張第 5 項
        folder = self.archive_dir()
        first = cli(self.repo, "--archive", str(folder), "--base-ref", "HEAD~1")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stdout, "回放差異筆數:1\n"
                                       "- epss-high: assessment.action 需交叉驗證 → 僅記錄; priority P2 → P3; "
                                       "priorityRule R-EPSS-HIGH → R-RESEARCH; transitionStatus ONGOING → DE-ESCALATED\n"
                                       "KPI 差異:0\n")
        again = cli(self.repo, "--archive", str(folder), "--base-ref", "HEAD~1")
        self.assertEqual(again.stdout.encode("utf-8"), first.stdout.encode("utf-8"))

    def test_archive_mode_hands_the_watchlist_file_to_both_versions(self):   # 票第 3 項
        folder = self.archive_dir()
        wl = folder / "watchlist.json"
        wl.write_text((self.repo / "collector" / "watchlist.json").read_text(encoding="utf-8"), encoding="utf-8")
        same = cli(self.repo, "--archive", str(folder), "--base-ref", "HEAD~1", "--watchlist", str(wl))
        self.assertEqual(same.returncode, 0, same.stderr)
        self.assertTrue(same.stdout.startswith("回放差異筆數:1\n"), "同一份名單:結果同預設")
        wl.write_text("{}", encoding="utf-8")                                   # 兩版都拿到這份壞名單 → 都無法判定
        broken = cli(self.repo, "--archive", str(folder), "--base-ref", "HEAD~1", "--watchlist", str(wl))
        self.assertEqual(broken.returncode, 3, broken.stdout)
        self.assertTrue(broken.stdout.startswith("回放差異筆數:無法比對\n- 基準版:"), broken.stdout)
        self.assertIn("- 新版:", broken.stdout)

    def test_archive_mode_uses_the_given_now_for_the_kpi_window(self):      # 決議 P1
        folder = Path(tempfile.mkdtemp(dir=self.repo.parent))
        self.addCleanup(shutil.rmtree, folder, True)
        undated = [{**r, "date": None} for r in archived_records()]             # 沒有日期:只能靠 --now 決定窗口
        (folder / "2026-08.json").write_text(json.dumps({"items": {r["id"]: r for r in undated}}, ensure_ascii=False),
                                             encoding="utf-8")
        self.assertEqual(cli(self.repo, "--archive", str(folder), "--base-ref", "HEAD").returncode, 2, "前提:沒有 --now 時失敗")
        done = cli(self.repo, "--archive", str(folder), "--base-ref", "HEAD", "--now", "2026-10-19T12:00:00+08:00")
        self.assertEqual((done.returncode, done.stdout), (0, "回放差異筆數:0\nKPI 差異:0\n"), done.stderr)

    def test_archive_mode_usage_errors_exit_with_2(self):
        folder = self.archive_dir()
        for args in (["--watchlist", "x.json"], ["--now", "2026-10-19T00:00:00+08:00"]):             # 只有封存模式才能用
            with self.subTest(args=args):
                self.assertEqual(cli(self.repo, "--inputs", self.inputs, "--base-ref", "HEAD", *args).returncode, 2)
        bad_now = cli(self.repo, "--archive", str(folder), "--base-ref", "HEAD", "--now", "昨天")
        self.assertEqual(bad_now.returncode, 2)
        (folder / "2026-09.json").write_text("{broken", encoding="utf-8")
        broken = cli(self.repo, "--archive", str(folder), "--base-ref", "HEAD")
        self.assertEqual(broken.returncode, 2)
        self.assertIn("2026-09", broken.stderr)
        self.assertEqual(broken.stdout, "", "讀不了的封存不得印出看似正常的報告")
        undated = Path(tempfile.mkdtemp(dir=self.repo.parent))
        self.addCleanup(shutil.rmtree, undated, True)
        (undated / "2026-08.json").write_text(json.dumps({"items": {"a": {"id": "a", "date": None}}}), encoding="utf-8")
        nodate = cli(self.repo, "--archive", str(undated), "--base-ref", "HEAD")
        self.assertEqual((nodate.returncode, nodate.stdout), (2, ""))
        self.assertIn("--now", nodate.stderr)

    def test_usage_errors_exit_with_2(self):
        self.assertEqual(cli(self.repo, "--inputs", self.inputs).returncode, 2)                      # 沒給基準
        both = cli(self.repo, "--inputs", self.inputs, "--base-ref", "HEAD", "--base-root", str(self.repo))
        self.assertEqual(both.returncode, 2)                                                          # 兩個都給


if __name__ == "__main__":
    unittest.main()
