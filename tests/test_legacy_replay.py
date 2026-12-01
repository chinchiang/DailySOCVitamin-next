"""舊封存回放(M2 第 17 張;SPEC §13.11 第 1 點、AC-W02;M1 遺留 L1-01)。

舊系統寫在封存裡的判定 → 新系統重判,逐筆歸類差異:§13.11 預期差異 (a)/(b)、屬 M3/M4 來源、需說明。
"""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import legacy_replay  # noqa: E402
from test_replay import archived_records  # noqa: E402

# §13.11 第 1 點 (a):ThreatFox/OTX 彙總卡
CHANGES_A = {"action": ["HUNT", "T-04"], "owner": ["SOC L2(Detection Queue)", "SOC → IT 基礎架構"],
             "sla": ["本週", "24h"], "assessment.action": ["僅記錄", "建議納入日報"]}
# §13.11 第 1 點 (b):5787050de02e8b8b(Intron Technology Holdings)
CHANGES_B = {"admiralty": ["D3", "D5"], "confidence": ["credible", "unverified"],
             "priorityRule": ["R-RESEARCH", "R-UNVERIFIED"], "assessment.verify": ["需人工覆核", "未核實"],
             "assessment.twLevel": ["高", "無"], "assessment.twNoteZh": ["來源標記受害者位於臺灣", ""],
             "assessment.twNoteEn": ["Source tags victim located in Taiwan", ""],
             "assessment.action": ["僅記錄", "需交叉驗證"]}
INTRON = "5787050de02e8b8b"


def entry(item_id, changes):
    return {"id": item_id, "changes": {k: list(v) for k, v in changes.items()}}


class ClassifyTest(unittest.TestCase):
    def test_threatfox_and_otx_cards_with_exactly_the_listed_changes_are_expected_difference_a(self):
        for source in ("threatfox", "otx"):
            with self.subTest(source=source):
                got = legacy_replay.classify(entry("x", CHANGES_A), {"id": "x", "sourceKey": source})
                self.assertEqual(got, legacy_replay.EXPECTED_A)

    def test_threatfox_card_with_other_changes_needs_explaining(self):    # 決議 Q4(inventory 第 4 點)
        extra = {**CHANGES_A, "priority": ["P3", "P2"]}
        wrong_value = {**CHANGES_A, "sla": ["本週", "72h"]}
        missing = {k: v for k, v in CHANGES_A.items() if k != "owner"}
        wrong_old = {**CHANGES_A, "action": ["T-01", "T-04"]}
        for changes in (extra, wrong_value, missing, wrong_old):
            with self.subTest(changes=sorted(changes)):
                got = legacy_replay.classify(entry("x", changes), {"id": "x", "sourceKey": "threatfox"})
                self.assertEqual(got, legacy_replay.EXPLAIN)

    def test_intron_with_exactly_the_listed_changes_is_expected_difference_b(self):
        got = legacy_replay.classify(entry(INTRON, CHANGES_B), {"id": INTRON, "sourceKey": "ransomware_live"})
        self.assertEqual(got, legacy_replay.EXPECTED_B)

    def test_intron_notes_must_be_cleared_and_other_fields_must_match(self):
        not_cleared = {**CHANGES_B, "assessment.twNoteZh": ["來源標記受害者位於臺灣", "其他說明"]}
        extra = {**CHANGES_B, "action": ["T-05", "T-03"]}
        for changes in (not_cleared, extra):
            with self.subTest(changes=sorted(changes)):
                got = legacy_replay.classify(entry(INTRON, changes), {"id": INTRON, "sourceKey": "ransomware_live"})
                self.assertEqual(got, legacy_replay.EXPLAIN)

    def test_same_changes_on_another_core_card_need_explaining(self):
        got = legacy_replay.classify(entry("y", CHANGES_B), {"id": "y", "sourceKey": "ransomware_live"})
        self.assertEqual(got, legacy_replay.EXPLAIN)

    def test_cards_from_sources_outside_m1_are_m4_sources(self):
        # 分類跟著 `news_rss.SOURCES` 走:M4 第 08 張接上的 RSS 來源(cert_jpcert、research_unit42、ot_securityweek、news_csn…)
        # 與第 09 張接上的鏡像來源(cert_enisa、research_dragos、ot_darkreading…)從此算「目前收集的來源」;
        # 依裁示不收的 news_reuters 仍屬這一類。nvd、psirt、euvd、cisa_ics 的歸類留給第 13 張更新。
        for source in ("nvd", "psirt_msrc", "euvd", "cisa_ics", "news_reuters", None):
            with self.subTest(source=source):
                got = legacy_replay.classify(entry("z", {"priority": ["P2", "P1"]}), {"id": "z", "sourceKey": source})
                self.assertEqual(got, legacy_replay.M4_SOURCE)
        for source in ("cert_enisa", "research_dragos", "ot_darkreading", "research_team82"):
            with self.subTest(source=source):
                got = legacy_replay.classify(entry("z", {"priority": ["P2", "P1"]}), {"id": "z", "sourceKey": source})
                self.assertEqual(got, legacy_replay.EXPLAIN)

    def test_cards_from_core_sources_need_explaining(self):
        core = ("cisa_kev", "twcert", "twcert_news", "ransomware_live", "ransomlook", "news_bleeping", "news_therecord",
                "news_hackernews", "news_securityweek", "news_databreaches",
                "cert_jpcert", "research_unit42", "ot_securityweek", "news_csn")                # M4 第 08 張起也在收
        for source in core:
            with self.subTest(source=source):
                got = legacy_replay.classify(entry("z", {"priority": ["P2", "P1"]}), {"id": "z", "sourceKey": source})
                self.assertEqual(got, legacy_replay.EXPLAIN)


class ComparedFieldsTest(unittest.TestCase):
    def test_compared_fields_are_the_judgment_fields_and_assessment_keys_without_transition_status(self):
        record = {"id": "x", "title": "t", "sourceKey": "cisa_kev", "tags": ["vuln"], "priority": "P1",
                  "priorityRule": "R-KEV", "admiralty": "A2", "confidence": "confirmed", "action": "T-01",
                  "owner": "SOC → IT 基礎架構", "sla": "24h", "transitionStatus": "升級",
                  "assessment": {"confLevel": "高", "twLevel": "無"}}
        self.assertEqual(legacy_replay.compared_fields(record), {
            "priority": "P1", "priorityRule": "R-KEV", "admiralty": "A2", "confidence": "confirmed", "action": "T-01",
            "owner": "SOC → IT 基礎架構", "sla": "24h", "assessment.confLevel": "高", "assessment.twLevel": "無"})

    def test_missing_fields_are_compared_as_none(self):
        self.assertEqual(legacy_replay.compared_fields({"id": "x"}), {
            "priority": None, "priorityRule": None, "admiralty": None, "confidence": None, "action": None,
            "owner": None, "sla": None})


def cli(*args):
    return subprocess.run([sys.executable, "-B", str(ROOT / "tools" / "legacy_replay.py"), *args],
                          capture_output=True, text=True, encoding="utf-8", timeout=300)


class CommandLineTest(unittest.TestCase):
    """命令列端到端:小型封存＋舊系統 `latest.json`,在新庫自己的程式碼樹重判。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        # 現行規則判過一次的紀錄(重判沒有差異),再改寫成「舊系統」的判定
        records = {r["id"]: r for r in archived_records()}
        tf = records["ioc-threatfox"]
        tf.pop("iocStats")                                      # 舊封存沒有 iocStats(§13.11:故不會出現 T-06)
        tf.update(action="HUNT", owner="SOC L2(Detection Queue)", sla="本週")
        tf["assessment"] = {**tf["assessment"], "action": "僅記錄"}
        records["kev-edge"]["priority"] = "P3"                  # 核心來源 → 需說明
        records["research"].update(priority="P1", sourceKey="news_reuters")      # 不收的來源(M4 第 09 張裁示)→ 屬 M3/M4 來源
        records["leak-verify"]["transitionStatus"] = "(舊系統的值)"   # 不比
        # 舊封存缺 sourceTags:cisa_ics 的 ot 只能照舊系統的表補回(內文沒有 OT 字樣),補了就不產生差異
        records["ot-advisory"].update(title="Vendor advisory 2026-001", summary="")
        records["ot-advisory"].pop("sourceTags", None)
        self.archive = self.tmp / "archive"
        self.archive.mkdir()
        (self.archive / "2026-08.json").write_text(json.dumps({"items": records}, ensure_ascii=False), encoding="utf-8")
        self.latest = self.tmp / "latest.json"
        self.latest.write_text(json.dumps({"generatedAt": "2026-08-11T12:00:00+08:00",
                                           "kpis": {"ransomLeak": 99, "big5": 0, "semi": 0, "ems": 0, "unverified": 1}}),
                               encoding="utf-8")

    def run_tool(self):
        return cli("--archive", str(self.archive), "--legacy-latest", str(self.latest))

    def test_a_darkweb_record_with_a_raw_name_goes_through_real_rejudging_without_leaking(self):
        """M2 第 24 張:帶原名的舊暗網紀錄走真實的重判與比對(不用替身)——差異的新舊值、標準輸出與錯誤輸出都不含原文。"""
        data = json.loads((self.archive / "2026-08.json").read_text(encoding="utf-8"))
        data["items"]["dark-raw"] = raw_dark(priority="P0", action="(舊)", owner="(舊)", sla="(舊)", admiralty="A1", confidence="confirmed",
                                             assessment={"verify": "(舊)", "twLevel": "(舊)", "action": "(舊)"})
        (self.archive / "2026-08.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        result = self.run_tool()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("- dark-raw [ransomware_live]: ", result.stdout)   # 前提:那筆確實被重判、差異列在報告裡
        for raw in RAW_STRINGS:
            self.assertNotIn(raw, result.stdout + result.stderr)

    def test_report_lists_each_difference_under_its_class_and_the_kpi_differences(self):
        done = self.run_tool()
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = done.stdout.splitlines()
        self.assertEqual(lines[0], "回放差異筆數:3")
        self.assertIn(f"- {legacy_replay.EXPECTED_A}:1", lines)
        self.assertIn(f"- {legacy_replay.EXPECTED_B}:0", lines)
        self.assertNotIn(f"## {legacy_replay.EXPECTED_B}", lines)          # 沒有差異的類別不列標題
        self.assertIn(f"- {legacy_replay.M4_SOURCE}:1", lines)
        self.assertIn(f"- {legacy_replay.EXPLAIN}:1", lines)
        section = {}
        for line in lines:
            if line.startswith("## "):
                current = line[3:]
            elif line.startswith("- ") and ":" in line and "[" in line:
                section.setdefault(current, []).append(line[2:].split(" ", 1)[0])
        self.assertEqual(section, {legacy_replay.EXPECTED_A: ["ioc-threatfox"], legacy_replay.M4_SOURCE: ["research"],
                                   legacy_replay.EXPLAIN: ["kev-edge"]})
        self.assertIn("- kev-edge [cisa_kev]: priority P3 → P1", lines)
        self.assertNotIn("leak-verify", done.stdout)
        self.assertNotIn("ot-advisory", done.stdout)
        self.assertIn("補上 sourceTags:20 筆", lines)          # 固定資料 20 筆都沒有或是空的 sourceTags(quanta-hit 是 [])
        kpi = lines.index(next(line for line in lines if line.startswith("KPI 差異:")))
        # 窗口內遭勒索的監控名單公司:英業達(incident-confirmed、leak-confirmed)、鴻海精密(watch-hit、leak-verify)、
        # 廣達電腦(quanta-hit);同一公司在合併天數內算一件 → 3
        self.assertIn("- ransomLeak: 99 → 3", lines[kpi + 1:])

    def test_kpi_window_ends_at_the_legacy_generated_at_unless_now_is_given(self):
        def ransom_leak(done):
            return next(line for line in done.stdout.splitlines() if line.startswith("- ransomLeak: "))
        default = ransom_leak(self.run_tool())
        later = ransom_leak(cli("--archive", str(self.archive), "--legacy-latest", str(self.latest),
                                "--now", "2027-06-01T00:00:00+08:00"))
        self.assertNotEqual(default, "- ransomLeak: 99 → 0", "前提:generatedAt 的窗口內有勒索外洩")
        self.assertEqual(later, "- ransomLeak: 99 → 0")              # 窗口移到一年後,固定資料的事件都在窗口外

    def test_head_tree_without_the_judgment_modules_fails_with_exit_code_3(self):
        empty = self.tmp / "empty-tree"
        (empty / "collector").mkdir(parents=True)
        done = cli("--archive", str(self.archive), "--legacy-latest", str(self.latest), "--head-root", str(empty))
        self.assertEqual(done.returncode, 3, done.stderr)
        self.assertEqual(done.stdout, "")

    def test_two_runs_are_byte_identical(self):              # §13.11 第 2 點
        self.assertEqual(self.run_tool().stdout, self.run_tool().stdout)

    def test_unreadable_archive_fails_with_exit_code_2(self):
        (self.archive / "2026-09.json").write_text("{", encoding="utf-8")
        self.assertEqual(self.run_tool().returncode, 2)
        missing = cli("--archive", str(self.tmp / "nope"), "--legacy-latest", str(self.latest))
        self.assertEqual(missing.returncode, 2)

    def test_legacy_latest_without_a_kpi_dict_fails_with_exit_code_2(self):
        no_kpis = self.tmp / "no-kpis.json"
        no_kpis.write_text("{}", encoding="utf-8")
        self.assertEqual(cli("--archive", str(self.archive), "--legacy-latest", str(no_kpis)).returncode, 2)
        list_kpis = self.tmp / "list-kpis.json"
        list_kpis.write_text(json.dumps({"generatedAt": "2026-08-11T12:00:00+08:00", "kpis": []}), encoding="utf-8")
        self.assertEqual(cli("--archive", str(self.archive), "--legacy-latest", str(list_kpis)).returncode, 2)



# ── M2 第 24 張:判定用原文,報告只拿得到遮蔽過的紀錄(§10.3、AC-P02)──
RAW_NAME = "Acme Precision Tooling GmbH"
RAW_MAIL = "john.doe@acme-tooling.example"
RAW_STRINGS = (RAW_NAME, "Acme Precision", RAW_MAIL, "QWNtZQ")


def raw_dark(**over):
    """舊封存格式的暗網紀錄:原名在名稱、標題、簡介與網址裡,簡介另有電子郵件。"""
    return {"id": "dark-raw", "sourceKey": "ransomware_live", "tags": ["darkweb", "ransom", "leak"],
            "sourceTags": ["darkweb", "ransom", "leak"], "victimName": RAW_NAME, "group": "lockbit",
            "title": f"{RAW_NAME} — 遭 lockbit 勒索集團公布於 leak site",
            "summary": f"{RAW_NAME} is a tooling maker in Taiwan. Contact {RAW_MAIL}",
            "url": "https://www.ransomware.live/id/QWNtZQ==", "priority": "P2", "priorityRule": "R-TW-RANSOM-CONTEXT",
            "date": "2026-08-10T01:00:00+00:00", **over}


NEWS = {"id": "news-1", "sourceKey": "news_ithome", "tags": [], "title": "一般新聞 " + RAW_NAME, "summary": "", "priority": "P3"}


class ReportRecordsTest(unittest.TestCase):
    def test_darkweb_records_are_masked_and_other_records_are_passed_through(self):
        dark = raw_dark()
        out, failed = legacy_replay.for_report([dark, NEWS])
        self.assertEqual(failed, 0)
        self.assertEqual([r["id"] for r in out], ["dark-raw", "news-1"])
        self.assertEqual(out[0]["sourceKey"], "ransomware_live")
        dumped = json.dumps(out[0], ensure_ascii=False)
        for raw in RAW_STRINGS:
            self.assertNotIn(raw, dumped)
        self.assertIn("已遮蔽", out[0]["title"])                  # 前提:確實遮蔽了,不是把欄位丟掉
        self.assertIs(out[1], NEWS)                              # 非暗網項目不動(新聞標題裡的公司名是公開報導)
        self.assertEqual(dark["victimName"], RAW_NAME)           # 不改輸入:重判用的還是原文

    def test_a_record_that_cannot_be_masked_keeps_only_its_id_and_source(self):
        with mock.patch.object(legacy_replay.pii, "mask_item", side_effect=ValueError("boom")):
            out = legacy_replay.for_report([raw_dark(), raw_dark(id="dark-2")])
        self.assertEqual(out, ([{"id": "dark-raw", "sourceKey": "ransomware_live"}, {"id": "dark-2", "sourceKey": "ransomware_live"}], 2))


class MaskedReportFlowTest(unittest.TestCase):
    """`main()`:重判拿到原文(結果才與舊報告相同),產生報告的函式只拿到遮蔽過的紀錄。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.latest = Path(tmp.name) / "latest.json"
        self.latest.write_text(json.dumps({"generatedAt": "2026-08-11T12:00:00+08:00", "kpis": {}}), encoding="utf-8")
        self.judged = []

        def rejudge(records, root, watchlist=None, now=None):
            self.judged = records
            return {"items": {r["id"]: {**r, "priority": "P1"} for r in records}, "kpis": {}}
        for name, value in (("read_archive", lambda path: [raw_dark(), {**NEWS, "title": "一般新聞"}]), ("rejudge_tree", rejudge)):
            patcher = mock.patch.object(legacy_replay.replay, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_main(self):
        out, self.err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(self.err):
            code = legacy_replay.main(["--archive", "unused", "--legacy-latest", str(self.latest)])
        self.assertEqual(code, 0)
        return out.getvalue()

    def test_unmaskable_records_are_counted_on_stderr_without_their_content(self):
        self.run_main()
        self.assertEqual(self.err.getvalue(), "")                # 都遮得了:不警示
        with mock.patch.object(legacy_replay.pii, "mask_item", side_effect=ValueError(RAW_NAME)):
            text = self.run_main()
        self.assertEqual(self.err.getvalue(), "警示:2 筆紀錄遮蔽失敗,報告只保留它們的 id 與來源\n")
        self.assertIn("- dark-raw [ransomware_live]: priority P2 → P1", text)   # 報告照常產生
        for raw in RAW_STRINGS:
            self.assertNotIn(raw, text + self.err.getvalue())

    def test_rejudging_gets_the_raw_records(self):
        self.run_main()
        dark = next(r for r in self.judged if r["id"] == "dark-raw")
        self.assertEqual(dark["victimName"], RAW_NAME)
        self.assertIn(RAW_MAIL, dark["summary"])

    def test_the_current_report_format_prints_no_raw_text(self):
        """現行格式本來就不印名稱:這是格式的回歸防護;守住遮蔽的是下一個測試。"""
        text = self.run_main()
        self.assertIn("- dark-raw [ransomware_live]: priority P2 → P1", text)    # 前提:那筆暗網紀錄確實在報告裡
        for raw in RAW_STRINGS:
            self.assertNotIn(raw, text)

    def test_a_report_that_also_prints_titles_names_and_summaries_still_has_no_raw_text(self):
        """日後有人讓報告多印標題、名稱、簡介或網址:印出來的也只會是遮蔽後的。"""
        def leaky(records, diffs, kpis, filled):
            return "\n".join(f"{r.get('title')}|{r.get('victimName')}|{r.get('summary')}|{r.get('url')}" for r in records) + "\n"
        with mock.patch.object(legacy_replay, "format_report", leaky):
            text = self.run_main()
        self.assertIn("已遮蔽", text)                             # 前提:暗網紀錄的標題有印出來
        for raw in RAW_STRINGS:
            self.assertNotIn(raw, text)


if __name__ == "__main__":
    unittest.main()
