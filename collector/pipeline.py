"""收集主流程(SPEC §7.1;§5.3~5.5;INV-30、INV-50;只用標準函式庫)。

    python3 -m collector.pipeline

順序(不得任意調換;細節與步驟編號見 `run_round` 的註解與 SPEC §7.1):載入私有輸入與監控名單(缺檔或損毀整輪中止)→
設定整輪期限 → 讀上一輪 `latest.json`、歷史(損毀中止)與封存,清理個資 → 遷移宣稱 id → 收集(關鍵來源先抓)→
EPSS 富化 → 固定健康列 → 記錄 `sourceTags`、回填無日期項目 → 建立判定脈絡 → 判定 → 延續 → 去重 → 升降級與 `isNew` →
排序 → 封存重判與寫回 → 更新歷史事件、KPI 與走勢 → 寫 `latest.json`、歷史、KEV 旗標快照 → 寫診斷檔與來源帳自動檔 →
**最後**寫 `run-status.json`。
"""
import argparse
import json
import re
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from collector import archive, cisa_ics, cisa_kev, confirmations, darkweb_cross, dates, epss, euvd, events, greynoise, judge_chain, judgment, news_rss
from collector import nvd, psirt, ransomlook, ransomware_live, rules_table as rt, source_contract as sc, source_ledger, twcert
from collector import dedupe, history, http_fetch, id_migration, kev_flags, rejudge, statistics_check, transition, write_gate
from collector import watchlist as watchlist_module
from collector.watchlist import Watchlist

SCHEMA_VERSION = 1
TIMEZONE = "Asia/Taipei"
PRIORITIES = ("P0", "P1", "P2", "P3")
CONFIDENCES = ("confirmed", "credible", "unverified")
DARKWEB_LIMIT = rt.PARAMS["darkwebDisplayLimit"]            # 附錄 B:顯示清單的暗網項目上限(§5.3、§6.12)
_FAR_FUTURE = datetime(2100, 1, 1, tzinfo=timezone.utc)
WARNING_MAX = 200
# 警示公開化(§5.5;沿用舊系統 `_public_msg` 的取代與截斷)
# 只移除 TLP 語境(§5.5「移除 TLP 字樣」):分隔字元與公開守門 `TLP_TEXT` 同口徑([\W_]{0,3}),後面接 TLP 的顏色字才算;
# 單獨的 RED、AMBER(如 Red Hat)與 TLP:REDACTED 保留;TLP 2.0 的 AMBER+STRICT 是一個標記,一併移除。
# 比對前做 NFKC(全形 ＴＬＰ 也認得),與公開守門同(M4 第 21 張)
_TLP_WORDS = re.compile(r"TLP[\W_]{0,3}(?:CLEAR|WHITE|GREEN|AMBER|RED|琥珀|紅|红|綠|绿|白)(?:[\W_]{0,3}STRICT)?(?![A-Za-z])", re.I)


def _timestamp(item):
    """判定後的項目一定有可解析的日期(收集器以 `to_iso` 寫入;回填的日期先驗證過)。"""
    return dates.parse_date(item["date"], now=_FAR_FUTURE).timestamp()


def order_items(items):
    """§7.1 第 16 步:先依日期新→舊,再依(優先序, −監控名單命中數, 臺灣相關優先)穩定排序。"""
    rank = {p: n for n, p in enumerate(PRIORITIES)}
    out = sorted(items, key=_timestamp, reverse=True)
    out.sort(key=lambda i: (rank[i["priority"]], -len(i.get("matchedCompanies") or []),
                            0 if "taiwan" in (i.get("tags") or []) else 1))
    return out


def cap_darkweb(ordered, limit=DARKWEB_LIMIT):
    """顯示清單的暗網項目只留排序最前的 `limit` 筆;其餘項目不受影響。"""
    out, dark = [], 0
    for item in ordered:
        if "darkweb" in (item.get("tags") or []):
            dark += 1
            if dark > limit:
                continue
        out.append(item)
    return out


@dataclass(frozen=True)
class Ranked:
    """排序後的判定清單。`full` 保留每一筆(封存、歷史、KPI、升降級用);`shown` 是 `full` 套暗網上限後的
    顯示清單(`latest.json` 用),依序是 `full` 的子序列(INV-24:暗網上限只作用於顯示清單)。"""
    full: list
    shown: list


def rank_items(judged):
    """§7.1 第 16 步:排序一次,同時給出完整清單與顯示清單。"""
    full = order_items(judged)
    return Ranked(full, cap_darkweb(full))


def _kpi_keys(watchlist):
    return ["ransomLeak", "unverified"] + [g["kpiKey"] for g in watchlist.meta]


def build_latest(run, ranked, now, watchlist):
    """組成 `latest.json` 的內容(尚未遮蔽;遮蔽在寫檔出口)。`ranked` 是 `rank_items()` 的結果。

    只用顯示清單 `ranked.shown`:`items` 與 `prioCounts`、`confCounts` 都以它為基準(暗網上限之後),
    計數才與畫面上的卡片對得上(INV-24)。完整清單 `ranked.full` 留給封存、歷史、KPI 與升降級。"""
    kpi_keys = _kpi_keys(watchlist)
    items = ranked.shown
    fresh = [i for i in items if i.get("isNew") is True]
    kev = run.health.get("cisa_kev")
    return {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": dates.to_taipei(now).isoformat(timespec="seconds"),
        "timezone": TIMEZONE,
        "rulesVersion": rt.RULES_VERSION,
        "kevCatalogTotal": kev.raw if kev and kev.raw is not None else 0,
        "kpis": dict.fromkeys(kpi_keys, 0),                                   # run_round 以 events.count 填入(§6.8)
        "trend": {"days": [], "series": {k: [] for k in kpi_keys}},           # run_round 以 events.trend 填入
        "prioCounts": {p: sum(1 for i in items if i.get("priority") == p) for p in PRIORITIES},
        "confCounts": {c: sum(1 for i in items if i.get("confidence") == c) for c in CONFIDENCES},
        "newCounts": {**{p: sum(1 for i in fresh if i.get("priority") == p) for p in ("P0", "P1")},
                      "total": len(fresh)},                                   # §6.9:只計顯示清單
        "runsSummary": [],                                                    # M2(歷史 runs)
        "items": list(items),
        "health": [h.to_dict() for h in run.health.values()],
        "nextRuns": [],                                                       # 排程在第 23 張
        "kpiWindowDays": rt.PARAMS["kpiWindowDays"],
        "staleAfterHours": rt.PARAMS["siteStaleHours"],                     # F-2:前端燈號的門檻,與站台看門狗同源
        "watchlistMeta": watchlist.meta,
    }


def public_warning(text):
    return re.sub(r"\s+", " ", _TLP_WORDS.sub("[已移除]", unicodedata.normalize("NFKC", str(text)))).strip()[:WARNING_MAX]


def build_run_status(run, stale, generated_at, extra_warnings=()):
    """組成 `run-status.json`:只含公開守門允許的鍵(G2);`generatedAt` 必須等於同輪 `latest.json`(INV-30)。

    `extra_warnings` 是不屬於任何來源的整輪警示(上一輪資料無法讀取、遮蔽失敗丟棄項目)。"""
    summary = sc.summarize(run, stale)
    return {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": generated_at,
        "sourcesOk": summary["sourcesOk"],
        "sourcesTotal": summary["sourcesTotal"],
        "sourcesUnconfigured": summary["sourcesUnconfigured"],
        "criticalErrors": summary["criticalErrors"],
        "criticalStale": summary["criticalStale"],
        "warnings": [public_warning(w) for w in [*summary["warnings"], *extra_warnings]],
    }


# ── 上一輪與前處理 ────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Previous:
    """上一輪 `latest.json` 讀回的結果。`items` 依原順序;`by_id` 同一 id 取第一筆(提交資料契約已擋重複 id);
    `generated_at` 是原檔的 `generatedAt` 字串,缺漏或不是字串時為 None。"""
    items: list = field(default_factory=list)
    by_id: dict = field(default_factory=dict)
    generated_at: str | None = None


def read_previous(path):
    """上一輪 `latest.json`。缺檔視為第一輪;損毀或型別錯亂視為空並回一條警示(不中止整輪)。

    回傳 `(Previous, 警示清單)`;只留帶字串 `id` 的物件項目(§5.2 型別容錯)。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data["items"]
        if not isinstance(items, list):
            raise TypeError("items 不是清單")
    except FileNotFoundError:
        return Previous(), []
    # 讀不到內容(壞位元組、讀取錯誤、巢狀過深)也照「損毀」處理:這個檔提交在 main 上,在這裡崩潰的話每一輪都會崩潰(M3 第 05 張)
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        return Previous(), [f"上一輪 latest.json 無法讀取({type(exc).__name__}),本輪不沿用上一輪資料"]
    kept = [i for i in items if isinstance(i, dict) and isinstance(i.get("id"), str)]
    by_id = {}
    for item in kept:
        by_id.setdefault(item["id"], item)
    generated_at = data.get("generatedAt")
    return Previous(kept, by_id, generated_at if isinstance(generated_at, str) else None), []


def _parsed(value):
    return dates.parse_date(value, now=_FAR_FUTURE) if isinstance(value, str) else None


def prepare_items(items, previous_by_id, archived_by_id=None):
    """記錄 `sourceTags`(來源預設標籤的副本);沒有 `corroboration` 的項目補 1(單一來源,§5.2),已有值(如暗網
    交叉比對的 1 或 2)不覆寫;無日期項目以上一輪同 id 的已知日期回填,取最早者(S-6)。

    `previous_by_id` 是 `Previous.by_id`(上一輪依 id 建的索引)。上一輪有重複 id 時取第一筆,第一筆的日期無效就不回填;
    M1 版本取的是「最後一筆有效日期」。這是有意的語意變更(M2 第 01 張),只在重複 id 時才有差別,
    而提交資料契約已擋下重複 id。

    `archived_by_id` 是合併前封存的最後判定(`archive.last_judgements`):上一輪沒有的無日期項目(來源失敗一輪、
    被暗網上限截掉)也回填封存裡的日期,上一輪與封存都有時取最早者,不因每輪蓋上當下時間而無限期留在 KPI 時間窗
    (INV-27;M2 第 07 張)。"""
    archived_by_id = archived_by_id or {}
    out = []
    for item in items:
        tags = item.get("tags") or []
        it = {"corroboration": 1, **item, "tags": list(tags), "sourceTags": tags}
        if it.get("dateInferred"):
            for known in (previous_by_id.get(it["id"]), archived_by_id.get(it["id"])):
                known_date = _parsed(known.get("date")) if known else None
                current = _parsed(it.get("date"))
                if known_date is not None and (current is None or known_date < current):
                    it["date"] = known["date"]
        out.append(it)
    return out


# ── 一整輪 ────────────────────────────────────────────────────────────────

ROOT = Path(__file__).resolve().parents[1]
DOCS = "docs"
LATEST = "docs/data/latest.json"
HISTORY = "docs/data/history.json"
RUN_STATUS = "docs/data/run-status.json"
FRESHNESS = "state/source-freshness.json"                 # M1 暫存的 S-10 新鮮度(lastKept、firstSeen);M2 起遷入歷史檔
KEV_FLAGS = "state/kev-ransom-flags.json"                 # KEV 勒索旗標快照(私有,§6.5.1;M2 第 11 張)
DIAGNOSTICS = "state/confirmation-diagnostics.json"       # 確認清單診斷(私有,§7.1 第 22 步)
SOURCE_DIAGNOSTICS = "state/source-diagnostics.json"      # 來源進度與 HTML 指紋(私有,§7.1 第 22 步;M4 第 17 張)
SOURCE_DIAGNOSTICS_MAX = 50                               # 每輪最多幾筆指紋:正常一輪頂多十幾筆,只防大量來源同時失敗(擁有者 2026-12-03 裁示)
CONFIRMATIONS = "confirmations/confirmed_incidents.json"
LEDGER_MANUAL = "state/source-ledger-manual.json"
LEDGER_AUTO = "state/source-ledger-auto.json"

# §7.1 第 7 步:其餘固定健康列。這兩個收集程式還沒有(M4 第 10 張),誠實標示「尚未實作」,不寫「需金鑰」
FIXED_UNCONFIGURED = (
    ("threatfox", 3, "abuse.ch ThreatFox IOC", "abuse.ch ThreatFox IOC feed"),
    ("otx", 3, "AlienVault OTX Pulse", "AlienVault OTX pulses"),
)
UNCONFIGURED_ERROR = "尚未實作介接(M4),本輪不收集"


class Abort(Exception):
    """私有輸入缺失或損毀(INV-50),或歷史檔損毀(INV-29):整輪中止,不寫任何檔案。"""


@dataclass
class RoundResult:
    latest: dict
    run_status: dict
    dropped: int = 0
    warnings: list = field(default_factory=list)
    # 確認清單的警示(列號、鍵名、未命中…):只進日誌,不進公開的 run-status.json(明細屬 confirmation-review,§11)
    private_warnings: list = field(default_factory=list)


def _read_state(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _run_entry(latest, summary):
    """輪次摘要(§5.7 `runs[]`;決議 H3、H4):各計數取自同輪 `latest.json`,`ok`/`total` 與 `run-status.json` 的
    `sourcesOk`/`sourcesTotal` 同口徑(`derived` 也算成功)。"""
    return {"ts": latest["generatedAt"], "kpis": latest["kpis"], "newCounts": latest["newCounts"],
            "prioCounts": latest["prioCounts"], "confCounts": latest["confCounts"],
            "ok": summary["sourcesOk"], "total": summary["sourcesTotal"]}


def _previous_of(previous, items):
    """遷移後的上一輪項目換回 `Previous`(M2 第 13 張);沒有改動時原物件照用。"""
    if items == previous.items:
        return previous
    by_id = {}
    for it in items:
        by_id.setdefault(it["id"], it)
    return Previous(items, by_id, previous.generated_at)


def _with_aliases(hist, aliases):
    """歷史的 `idAliases`:有要留的別名就設定,沒有就移除這個鍵(§5.7 可選)。"""
    out = {k: v for k, v in hist.items() if k != history.ID_ALIASES}
    return {**out, history.ID_ALIASES: aliases} if aliases else out


def _load_history(root):
    """第 3 步:讀歷史檔並遷入 M1 暫存的新鮮度(決議 H2)。歷史檔損毀時拋 `Abort`(INV-29、決議 H1)。

    回傳 `(歷史, 警示清單, 有沒有舊新鮮度檔)`;有舊檔時由 `_write_history` 在寫出歷史後刪除。"""
    try:
        hist, warnings = history.read_history(root / HISTORY)
    except history.HistoryCorrupt as exc:                                 # INV-29:不得以空白覆寫(決議 H1)
        raise Abort(str(exc)) from exc
    legacy_freshness = (root / FRESHNESS).exists()
    if legacy_freshness:
        hist = history.migrate_freshness(hist, _read_state(root / FRESHNESS))
    return hist, warnings, legacy_freshness


DUPLICATE_IDS_SHOWN = 5


def _unique_by_id(items):
    """同 id 只留第一筆;回傳 (留下的項目, 被丟掉的各筆的 id)。

    來源各自該去重;這裡是最後一道(M3 第 04 張、M2 報告 L2-12):提交資料契約遇到重複 id 會讓資料 PR 的驗證失敗,
    之後每一輪都卡住。丟掉的一定要進警示,否則來源模組的錯誤會被無聲無息地蓋過。"""
    seen, kept, repeated = set(), [], []
    for item in items:
        if item["id"] in seen:
            repeated.append(item["id"])
        else:
            seen.add(item["id"])
            kept.append(item)
    return kept, repeated


def _rejudge_warning(what, outcome, failed):
    """INV-16 的公開警示:筆數、例外型別與第一筆 id(id 是雜湊,封存與 latest 本來就公開);不放例外訊息。"""
    kinds = "、".join(dict.fromkeys(kind for _, kind in failed))
    return f"{what}重判失敗 {len(failed)} 筆,{outcome}({kinds};第一筆 {failed[0][0]})"


def _duplicate_warning(repeated):
    ids = list(dict.fromkeys(repeated))
    more = "…" if len(ids) > DUPLICATE_IDS_SHOWN else ""
    return f"duplicate-id: {len(repeated)} 筆項目 id 重複,只保留第一筆:" + "、".join(ids[:DUPLICATE_IDS_SHOWN]) + more


def _write_archive(stored, full, now, *, root, write, remove, rejudged=()):
    """第 17 步:本輪完整清單併入月封存(INV-24),寫出有變動的月份、刪除過期月份、寫出索引。
    `rejudged` 是封存重判(§7.2)改寫過的月份,即使沒有本輪項目進來也要寫出。

    回傳 `(丟棄筆數, 各月檔的大小)`:前者是寫出時因遮蔽失敗而丟棄的筆數(既有紀錄不經 `screen()`,寫出時才第一次遮蔽);
    後者是寫完、刪完之後 `archive.month_sizes()` 量到的(M4 第 44 張;筆數與索引同源)。"""
    merged = archive.merge(stored, full, now)
    dropped = 0
    for month in sorted(merged.dirty | set(rejudged)):
        month_report = write(root / DOCS / archive.month_path(month), {"items": merged.months[month]})
        dropped += month_report.dropped
        for reason in month_report.drop_reasons:          # 記的是字典鍵:沒寫出的紀錄也不算進索引
            merged.months[month].pop(reason["id"], None)
    # 保留天數:整月過期才刪(決議 D2);讀不了的月份過期也刪(不必等人工修復)。本輪項目歸到已過期的月份時會先寫後刪,
    # 結果正確;目前來源視窗最長 60 天(KEV),碰不到 120 天
    expired = archive.expired_months(set(merged.months) | stored.unreadable, now)
    for month in expired:
        remove(archive.month_path(month), root / DOCS)
    kept = {m: recs for m, recs in merged.months.items() if m not in expired}
    write(root / DOCS / archive.INDEX_PATH, archive.build_index(kept, now))
    return dropped, archive.month_sizes(root / DOCS, kept)


def _write_history(hist, *, root, write, remove_state, legacy_freshness):
    """第 21 步:寫出歷史檔(`events` 經遮蔽);有舊新鮮度檔時,寫出後才刪(決議 H7)。"""
    write(root / HISTORY, hist, items_key="events")
    if legacy_freshness:
        remove_state(FRESHNESS, root)


def run_round(root, fetch, now, *, write=write_gate.write_public_json, remove=write_gate.remove_public_file,
              remove_state=write_gate.remove_private_state, watchlist=None, monotonic=time.monotonic,
              environ=None, sleep=time.sleep):
    """跑一整輪並寫出檔案。私有輸入缺失或損毀、或歷史檔損毀時拋 `Abort`,此時一個檔案都不寫。"""
    root = Path(root)
    try:                                                                  # 第 0 步
        confirmation_set = confirmations.load_confirmations(root / CONFIRMATIONS, now)
        ledger = source_ledger.load_ledger(root / LEDGER_MANUAL, root / LEDGER_AUTO)
        watchlist = watchlist or Watchlist.load()       # 讀不了就中止:用空的名單判定會把所有項目判錯(M3 第 05 張)
    except (confirmations.ConfirmationError, source_ledger.LedgerError, watchlist_module.WatchlistError) as exc:
        raise Abort(str(exc)) from exc
    run = sc.Run(monotonic=monotonic, reserve_sec=sc.ENRICH_RESERVE_SEC)        # 第 1 步
    previous, warnings = read_previous(root / LATEST)                     # 第 3 步
    hist, history_warnings, legacy_freshness = _load_history(root)
    hist = {**hist, "events": history.scrub_events(hist["events"])}       # 第 2 步:事件標題同樣先清(M2 第 15 張)
    warnings += history_warnings                                          # 欄位型別錯誤:略過並警示,整輪照常
    stored = archive.read_months(root / DOCS)                             # 第 5 步
    warnings += stored.warnings
    # 第 2 步(M2 第 15 張;§10.3、AC-P02):既有封存裡以現行規則還會被遮到的月份,本輪一併重寫;遮蔽本身仍在寫檔出口。
    # §7.1 的字面寫「任何封存讀取之前」;要先讀到內容才能判斷,所以緊接在讀回之後(決議見 .scratch/m2-15/decisions.md)
    unclean_months, unclean_failed = archive.unclean_months(stored)
    if unclean_failed:
        warnings.append(f"privacy: 封存有 {unclean_failed} 筆紀錄無法清理,寫出時丟棄(已計入遮蔽失敗的丟棄數)")
    # 第 4 步(M2 第 13 張;§6.1、INV-26):上一輪、封存、歷史裡以舊規則產生的宣稱 id 遷到現行 id。要在封存的最後判定、
    # 升降級與 isNew 之前,否則規則一改,整批宣稱被判 NEW、同一宣稱在封存裡新舊兩筆
    # (§7.1 的字面把封存與歷史的遷移寫在第 17、18 步;提前到這裡是 §6.1 所需,決議見 .scratch/m2-13/decisions.md)
    # 已知限制:讀不了的月份不遷移(同舊系統),修復後下一輪才遷
    migrated = id_migration.migrate(previous.items, stored, hist["events"], hist.get(history.ID_ALIASES, {}))
    previous, stored, migrated_months = _previous_of(previous, migrated.items), migrated.stored, migrated.changed_months
    id_aliases = migrated.aliases
    hist = {**hist, "events": migrated.events}
    archived = archive.last_judgements(stored)                            # 合併前的封存:日期回填、升降級與 isNew 的基準

    diagnostics = _read_state(root / SOURCE_DIAGNOSTICS)
    saved = diagnostics.get("rssFallbacks")
    saved = saved if isinstance(saved, list) else []
    fallbacks = {}
    for src in (*news_rss.SOURCES, *twcert.SOURCES, *psirt.SOURCES):
        key = src.spec.key
        if len(src.urls) > 1:
            active = diagnostics.get("team82Fallback") is True if key == "research_team82" else key in saved
            fallbacks[key] = sc.EmptyFeedFallback(active, sc.overdue_before_round(src.spec, hist, now))
    run.feed_fallbacks = fallbacks

    kev_round = cisa_kev.KevFlagRound(*kev_flags.read(root / KEV_FLAGS), archived)    # §6.5.1:快照讀回(損毀當首次)
    items = list(run.collect(cisa_kev.SPEC, lambda ctx: cisa_kev.collect(ctx, sc.budgeted(fetch, ctx), now, flags=kev_round)))   # 第 6 步
    if kev_round.snapshot is None:                   # KEV 取得失敗:快照不動,已知翻轉自上一輪帶回,損毀警示改記整輪
        items += kev_round.carried(previous.by_id, now)
        if kev_round.problem:
            warnings.append(f"cisa_kev: {kev_round.problem}")
    # 關鍵來源先抓(M4 第 01 張):來源一個接一個,整輪預算不夠時被略過的是排在後面的——必須是非關鍵來源。
    # `tests/test_pipeline.py` 的 `test_critical_sources_are_collected_before_the_others` 鎖住;加來源時照這個原則放位置。
    by_critical = sorted(twcert.SOURCES, key=lambda src: not src.spec.critical)    # 穩定排序:TWCERT 公告在前、TWCERT 新聞在後
    for src in (s for s in by_critical if s.spec.critical):
        items += run.collect(src.spec, lambda ctx, src=src: twcert.collect(src, ctx, sc.budgeted(fetch, ctx), now))
    items += run.collect(nvd.SPEC, lambda ctx: nvd.collect(ctx, sc.budgeted(fetch, ctx), now, watchlist, environ=environ, sleep=sleep),
                         secrets=nvd.secrets(environ))                # 金鑰只是提速;有的話備註與錯誤訊息裡會被遮掉
    live = run.collect(ransomware_live.SPEC, lambda ctx: ransomware_live.collect(ctx, sc.budgeted(fetch, ctx), now))
    look = run.collect(ransomlook.SPEC, lambda ctx: ransomlook.collect(ctx, sc.budgeted(fetch, ctx), now))
    items += darkweb_cross.cross_round(run, live, look, darkweb_cross.prior_corroboration(previous.items, archived.values()))
    for src in (s for s in by_critical if not s.spec.critical):
        items += run.collect(src.spec, lambda ctx, src=src: twcert.collect(src, ctx, sc.budgeted(fetch, ctx), now))
    items += run.collect(cisa_ics.SPEC, lambda ctx: cisa_ics.collect(ctx, sc.budgeted(fetch, ctx), now))
    for src in psirt.SOURCES:
        items += run.collect(src.spec, lambda ctx, src=src: psirt.collect(src, ctx, sc.budgeted(fetch, ctx), now, watchlist))
    items += run.collect(euvd.SPEC, lambda ctx: euvd.collect(ctx, sc.budgeted(fetch, ctx), now))
    # GreyNoise 只回報組態狀態(富化未實作,M4 第 11 張)。排在新聞 RSS 之前:沒有金鑰時不發請求、不花時間,
    # 非關鍵來源全部不回應的最壞情形下也不會和排在最後的鏡像來源一起被略過、誤記 `error`
    # 不產生項目,所以不接回傳值;日後實作富化時要改成 `items += …`
    run.collect(greynoise.SPEC, lambda ctx: greynoise.collect(ctx, sc.budgeted(fetch, ctx), environ=environ),
                secrets=greynoise.secrets(environ))
    for src in news_rss.SOURCES:
        items += run.collect(src.spec, lambda ctx, src=src: news_rss.collect(
            src, ctx, sc.budgeted(fetch, ctx), now, watchlist, known=(previous.by_id, archived)))
    # 第 8 步:EPSS 富化(關鍵來源)。要先知道本輪有哪些 CVE,所以排在所有來源之後、判定之前;它的時間由 `reserve_sec` 保留
    # 本輪沒查成的 CVE 沿用上一輪的分數:查詢失敗的那一輪,靠 EPSS 撐住 P2 的卡才不會假降級
    run.collect(epss.SPEC, lambda ctx: epss.enrich(ctx, sc.budgeted(fetch, ctx), items, now=now, sleep=sleep,
                                                   previous=epss.previous_scores(previous.items)))
    slow = run.slow_warning()                                             # 最後一次抓取之後
    if slow:
        warnings.append(slow)
    for key, tier, zh, en in FIXED_UNCONFIGURED:                          # 第 7 步
        run.record_health(key, tier, zh, en, "unconfigured", error=UNCONFIGURED_ERROR)

    items = prepare_items(items, previous.by_id, archived)                # 第 9、10 步
    ctx = judgment.JudgmentContext(watchlist, ledger)                     # 第 11 步:只建立一次
    book = confirmations.ConfirmationBook(confirmation_set, ctx, id_aliases)
    status = {k: h.status for k, h in run.health.items()}
    judged = [judge_chain.judge_item(item, ctx, status, book) for item in items]   # 第 12 步
    # 第 13 步(§6.11):監控名單廠商的漏洞本輪沒列出時,自上一輪與封存延續 30 天;用本輪的 book 判定,
    # 加回者的確認命中才計入本輪。重判的是副本,上一輪物件不動(它是升降級的比較基準)
    def judge_with(this_book):
        return lambda it, keep: judge_chain.judge_item(it, ctx, status, this_book, keep_attribution=keep)
    carried, carry_failed = rejudge.carried(previous.by_id, archived, {i["id"] for i in judged}, judge_with(book), now,
                                            probe=judge_with(confirmations.ConfirmationBook(confirmation_set, ctx, id_aliases)))
    judged += carried
    if carry_failed:
        warnings.append(_rejudge_warning("延續", "本輪不延續", carry_failed))
    # 第 14 步(§6.10):跨來源去重,在升降級之前;有併入的主卡以本輪 book 重判(決議 E1)
    judged = dedupe.dedupe(judged, lambda it: judge_with(book)(it, False))
    judged, repeated = _unique_by_id(judged)              # 最後一道:寫出的 id 不得重複(M3 第 04 張)
    if repeated:
        warnings.append(_duplicate_warning(repeated))
    judged, screened = write_gate.screen(judged)          # 遮不了的項目先剔除,計數與上限才與寫出的檔案一致
    run.record_health("community", 7, "社群/未驗證訊號(人工複核佇列)", "Community / unverified signals", "derived",
                      items=sum(1 for i in judged if i.get("unverifiedClaim")),
                      error="單一來源未核實宣稱自動轉入本層人工複核")

    # S-10 新鮮度改讀歷史檔(M2 第 04 張);`update_stale` 的介面不改,在這裡換成它吃的 `{lastKept, firstSeen}` 再寫回
    state = {"lastKept": dict(hist["sourceLastKept"]), "firstSeen": dict(hist["sourceFirstSeen"])}
    progress = diagnostics.get("sourceDigests", {})
    if isinstance(progress, dict):
        state["sourceDigests"] = {k: v for k, v in progress.items()
                                  if k in run.health and isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v)}
    raw_clocks = diagnostics.get("sourceRaw")              # 原始 feed 的時鐘(M4 第 40 張);格式不對的項目由 update_stale 重建
    state["sourceRaw"] = ({k: v for k, v in raw_clocks.items() if k in run.health}
                          if isinstance(raw_clocks, dict) else {})
    stale = sc.update_stale(state, list(run.health.values()), now)
    hist = {**hist, "sourceLastKept": state["lastKept"], "sourceFirstSeen": state["firstSeen"]}
    judged = transition.apply(judged, previous.by_id, archived, now)      # 第 15 步
    # 第 17 步的 isNew 移到排序前算:它只看 id,與排序無關;排序後再算就得同時改 full 與 shown
    judged = transition.mark_new(judged, set(archived) | set(previous.by_id))
    ranked = rank_items(judged)                                           # 第 16 步:排序只做一次
    # 來源帳自動檔的下一版(§5.9;M3 第 10 張):在第一個寫檔之前算好(算不出來就整輪不寫),寫在診斷檔之後。
    # 依據是一輪開始時讀的那份自動檔與本輪的完整清單(INV-24,不是顯示清單);本輪判定用的仍是開始時的快照
    next_ledger_auto = source_ledger.next_auto(ledger.auto_data, ranked.full, run.health.values(), id_aliases)
    # §7.2:封存 120 天內的紀錄以現行規則重判(在升降級之後:比較基準是重判前的封存)。確認清單照常套用,
    # 但用另一本 book,命中不計入本輪診斷(§6.11 只有加回本輪清單者才算)
    months, rejudged, recent, archive_failed = rejudge.archive(
        stored, {i["id"] for i in ranked.full}, judge_with(confirmations.ConfirmationBook(confirmation_set, ctx, id_aliases)), now)
    if archive_failed:
        warnings.append(_rejudge_warning("封存", "沿用原判定", archive_failed))
    stored = archive.Loaded(months, stored.unreadable, stored.warnings)
    latest = build_latest(run, ranked, now, watchlist)
    # 第 18 步:以重判後的封存重驗歷史事件(§7.2),並以本輪完整清單(INV-24)更新;重判的封存紀錄已排除本輪的 id
    hist = {**hist, "events": events.update(hist["events"], [*recent, *ranked.full], ctx, now,
                                            current_ids={i["id"] for i in ranked.full})}
    latest["kpis"] = events.count(hist["events"], _kpi_keys(watchlist), now)
    latest["trend"] = events.trend(hist["events"], _kpi_keys(watchlist), now)          # 與 KPI 同一個窗口(AC-K07)
    run_status = build_run_status(run, stale, latest["generatedAt"], warnings)
    hist = history.record_run(hist, _run_entry(latest, run_status))   # 第 18 步
    latest["runsSummary"] = history.runs_summary(hist)
    hist = _with_aliases(hist, id_migration.persisted_aliases(id_aliases, confirmation_set))   # §5.7:只留確認引用的舊 id
    problems = statistics_check.violations(latest, hist, run_status)
    if not statistics_check.current_events_match(ranked.full, hist["events"], ctx, now):
        problems.append("events")
    if problems:
        raise Abort("統計不一致 " + ", ".join(problems))
    archive_dropped, archive_sizes = _write_archive(stored, ranked.full, now, root=root, write=write,   # 第 17 步
                                                    remove=remove, rejudged=rejudged | migrated_months | unclean_months)
    for oversize in archive.size_warnings(archive_sizes):                 # §11:只是警示,收集與發布照常(M4 第 44 張)
        warnings.append(oversize)
        run_status["warnings"].append(public_warning(oversize))
    report = write(root / LATEST, latest)                                 # 第 19 步
    _write_history(hist, root=root, write=write, remove_state=remove_state,   # 第 21 步
                   legacy_freshness=legacy_freshness)
    if kev_round.snapshot is not None:                                    # KEV 取得失敗時快照不動(AC-V02)
        write(root / KEV_FLAGS, kev_round.snapshot.to_json())
    dropped = screened.dropped + archive_dropped + report.dropped
    if dropped:
        warnings.append(f"{dropped} 個項目因遮蔽失敗被丟棄")
        run_status["warnings"].append(public_warning(warnings[-1]))
    write(root / DIAGNOSTICS, book.diagnostics(latest["generatedAt"]))     # 第 22 步(私有,不進 docs/)
    diagnostics = source_diagnostics(run, latest["generatedAt"], state.get("sourceDigests", {}), archive_sizes,
                                     state["sourceRaw"])
    active_keys = [k for k, mode in fallbacks.items() if mode.active]
    if "research_team82" in active_keys:
        diagnostics["team82Fallback"] = True
        active_keys = [k for k in active_keys if k != "research_team82"]
    if active_keys:
        diagnostics["rssFallbacks"] = active_keys
    write(root / SOURCE_DIAGNOSTICS, diagnostics)
    write(root / LEDGER_AUTO, next_ledger_auto)        # 與當輪資料同一次提交;人工檔只由分析師經 PR 改,這裡永不寫它
    write(root / RUN_STATUS, run_status)                                  # 第 23 步:最後
    return RoundResult(latest, run_status, dropped, warnings, book.warnings())


def source_diagnostics(run, generated_at, digests, archive_sizes, raw_clocks):
    """各來源最後的內容摘要值及本輪回 HTML 的嘗試的指紋(私有,只寫進 `state/`;M4 第 17 張)。每輪覆寫;沒有時是空清單。
    超過 `SOURCE_DIAGNOSTICS_MAX` 筆只留前面的,`truncated` 記捨去的筆數。

    `destinations` 是本輪值得看的抓取去向(經過重新導向、或連到的不是公開位址;M4 第 42 張第一階段,只記錄不拒絕),
    同樣的上限,捨去的筆數在 `destinationsTruncated`;`destinationsChecked` 是本輪的抓取次數——清單是空的時候,
    靠它分辨「都沒有異常」與「沒有量到」。`foreignLinks` 是取自回應、拿去抓、卻不在預期主機的網址(只有來源、協定、
    主機名稱;目前只有 `twcert` 的公告頁),同樣的上限。

    `sourceRaw` 是 `QUIET_DAYS_BY_CATEGORY` 裡各來源原始 feed 的指紋與上次有變化的時間(`update_stale` 的原始時鐘;
    M4 第 40 張),下一輪讀回。

    `archiveMonths` 是各月封存檔的筆數與位元組(`archive.month_sizes()`;M4 第 44 張),`archiveBytesTotal` 是位元組合計。"""
    marks = run.html_fingerprints
    routes = run.destinations
    return {"schemaVersion": 1, "generatedAt": generated_at,
            "sourceDigests": digests,
            "sourceRaw": raw_clocks,
            "truncated": max(0, len(marks) - SOURCE_DIAGNOSTICS_MAX),
            "htmlResponses": marks[:SOURCE_DIAGNOSTICS_MAX],
            "destinationsChecked": run.fetches,
            "destinationsTruncated": max(0, len(routes) - SOURCE_DIAGNOSTICS_MAX),
            "destinations": routes[:SOURCE_DIAGNOSTICS_MAX],
            "foreignLinks": run.foreign_links[:SOURCE_DIAGNOSTICS_MAX],
            "archiveMonths": list(archive_sizes),
            "archiveBytesTotal": sum(s["bytes"] for s in archive_sizes)}


# ── 命令列 ────────────────────────────────────────────────────────────────

def real_fetch(url, timeout=http_fetch.DEFAULT_TIMEOUT, time_left=None, auth_headers=None, expect=None):
    """`time_left` 是該來源的時間預算(`sc.budgeted` 帶進來),由底層在每次嘗試前強制(M3 第 03 張)。

    `expect`("feed"/"json")交給底層:回應是 HTML 時這次嘗試算失敗,才會改用瀏覽器標頭重試(M4 第 16 張)。
    不給時 HTML 照常回傳(抓公告頁等本來就是 HTML 的呼叫端)。"""
    return http_fetch.fetch(url, timeout=timeout, retries=2, browser_retry=True, time_left=time_left,
                            auth_headers=auth_headers, expect=expect)


def main(argv=None, *, root=ROOT, fetch=real_fetch, now=None, stdout=sys.stdout, stderr=sys.stderr):
    """結束碼:0 寫出完成(含有來源失敗,由 `criticalErrors` 反映);1 有項目因遮蔽失敗被丟棄;
    2 整輪中止(私有輸入、監控名單或歷史檔缺失、損毀;未寫任何檔案)。"""
    argparse.ArgumentParser(description="跑一輪收集並寫出 latest.json、history.json、月封存與 run-status.json").parse_args(argv)
    now = now or datetime.now(timezone.utc)
    try:
        result = run_round(root, fetch, now)
    except Abort as exc:
        print(f"整輪中止,未寫任何檔案:{exc}", file=stderr)
        return 2
    print(f"已寫出 {LATEST}:{len(result.latest['items'])} 筆", file=stdout)
    for w in result.private_warnings:                     # AC-R06:確認清單的警示寫進日誌
        print(f"確認清單警示:{w}", file=stderr)
    if result.run_status["criticalErrors"]:
        print("關鍵來源錯誤:" + "、".join(result.run_status["criticalErrors"]), file=stdout)
    if result.dropped:
        print(f"警告:{result.dropped} 個項目因遮蔽失敗被丟棄", file=stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
