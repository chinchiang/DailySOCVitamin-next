"""來源契約外殼(SPEC §4.1 S-1~S-5、S-10、S-11;只用標準函式庫,INV-70)。

每個來源實作 `fn(ctx) -> list[dict]`,由 `Run.collect(spec, fn)` 包裝執行:
- S-1:每個來源恰好記一列健康(`Run.record_health`;第二次呼叫拋 `DuplicateHealth`)。
- S-2:來源丟出任何 `Exception` 只讓該來源記為 `error`,其他來源照常;錯誤文字經金鑰遮蔽並截短。
- S-3:狀態四值 ok / error / unconfigured / derived;缺金鑰(`MissingSecret`)或 `Unconfigured` → unconfigured。
- S-4:`fetch_with_fallback()` 依序嘗試主網址與備援;HTML、缺合法根元素、DTD、超過 10 MB、
  結構化來源有資料列卻沒有任何可解析日期,都算「該網址失敗」並換下一個;feed 來源的備援回空的 feed 也算
  (`fetch_feed` 傳 `accept_backup`,M4 第 23 張);備援使用原因寫進備註,
  全部失敗才拋 `AllUrlsFailed`(來源記 `error`)。
- S-5:`finalize_items()` 先依日期排序、過濾視窗與條件,之後才截斷;`raw` 是過濾前的原始筆數,
  `truncated` 是超出上限的筆數。
- S-10:`stale_threshold()` 與 `update_stale()`:狀態 ok 但連續 N 天「保留 0 筆或內容未變」記「已 N 天無新資料」。
- S-11:`summarize()` 彙總關鍵來源的 `error`(`criticalErrors`)與逾 stale(`criticalStale`),
  供之後寫入 `run-status.json`。
- 整輪 540 秒與逐來源時間預算(`Budget`、`Run`):用盡後後續來源不再執行並標示降級,已收集的保留。

時鐘一律可注入(`monotonic`、`now`),測試不需要真的等待。本檔不寫檔。
"""
import hashlib
import json
import time
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timezone

from collector import dates, feed_parser, http_fetch, rules_table as rt

STATUSES = ("ok", "error", "unconfigured", "derived")
RUN_BUDGET_SEC = 540
DEFAULT_SOURCE_BUDGET_SEC = 120
# 逐來源預算(秒);沿用現行系統的數值(SPEC §4.2 備註)。未列者見 `source_budget_sec`:關鍵來源用預設,其餘用短預算
SOURCE_BUDGET_SEC = {"twcert": 120, "euvd": 120, "cisa_ics": 120, "greynoise": 60,
                     "nvd": 150, "epss": 90}
# 一次抓取最多用掉來源剩餘預算的這個比例:主網址不回應時,備援網址才還有時間(M3 第 03 張)
CALL_SHARE = 0.5
CRITICAL_SOURCES = frozenset({"cisa_kev", "twcert", "ransomware_live", "ransomlook", "nvd", "epss"})
ENRICH_RESERVE_SEC = SOURCE_BUDGET_SEC["epss"]      # 判定前的富化(EPSS)排在所有來源之後:替它保留自己的預算(M4 第 06 張)
# 非關鍵且沒有明列的來源(新聞、研究、鏡像類)的預算:它們正常不到 1 秒(2026-11 實測),而來源是一個接一個抓的——
# 每個都給 120 秒的話,五個同時卡到底就吃光整輪的 540 秒(M4 第 01 張)。關鍵來源沒明列時仍用 DEFAULT_SOURCE_BUDGET_SEC。
# 注意 CALL_SHARE:一次抓取最多用剩餘預算的一半,所以 30 秒實際上是「主網址最多 15 秒、第二個網址最多 7.5 秒」——
# 主網址超過 15 秒才回應的來源這一輪會記為失敗(下一輪再試)。
NONCRITICAL_SOURCE_BUDGET_SEC = 30
# 抓取用掉整輪預算的這個比例以上時,在 run-status 留警示(M4 第 01 張)
SLOW_RUN_SHARE = 0.5
SLOW_RUN_TOP = 3


def source_budget_sec(key):
    """來源的時間預算(秒):明列的照表;關鍵來源 `DEFAULT_SOURCE_BUDGET_SEC`;其餘 `NONCRITICAL_SOURCE_BUDGET_SEC`。"""
    if key in SOURCE_BUDGET_SEC:
        return SOURCE_BUDGET_SEC[key]
    return DEFAULT_SOURCE_BUDGET_SEC if key in CRITICAL_SOURCES else NONCRITICAL_SOURCE_BUDGET_SEC

# S-10:key 對門檻(天);類別 "filtered_news" = 經相關性過濾的新聞,"mirror_research" = 只靠 Google News 鏡像的研究類
STALE_DAYS_BY_KEY = rt.PARAMS["sourceStaleDaysByKey"]
STALE_DAYS_BY_CATEGORY = rt.PARAMS["sourceStaleDaysByCategory"]
DEFAULT_STALE_DAYS = rt.PARAMS["sourceStaleDays"]
# M4 第 40 張:這些類別另看「原始 feed 有沒有變」;值是「原始在變、卻沒有新的保留內容」可以持續的天數
QUIET_DAYS_BY_CATEGORY = rt.PARAMS["sourceQuietDaysByCategory"]

ERROR_MAX = 200
NOTE_MAX = 300

REASON_LABELS = {
    "html": "回應是 HTML 頁面而非預期格式",
    "bad_root": "feed 缺少合法根元素",
    "dtd": "XML 含 DTD/ENTITY 宣告",
    "too_large": "回應超過 10 MB",
    "malformed": "XML 格式錯誤",
    "no_parseable_dates": "有資料列但沒有任何可解析的日期",
    "bad_json": "JSON 無法解析",
    "bad_shape": "JSON 結構不符",
    "bad_entries": "feed 沒有任何具標題及識別碼的項目",
    "timeout": "連線逾時",
    "network": "連線失敗",
    "http": "HTTP 錯誤",
    "redirect": "重新導向異常",
    "config": "請求設定不合法",
    "budget": "抓取的時間額度用盡",
    "empty_backup": "備援回空的 feed",
}


class SourceFailure(Exception):
    """某個網址的內容不合格(S-4):呼叫端應換備援。`reason` 為 REASON_LABELS 的鍵。"""

    def __init__(self, reason, message=""):
        super().__init__(message or reason)
        self.reason = reason


class AllUrlsFailed(Exception):
    """主網址與備援皆失敗。`reasons` 依序是各網址的失敗原因。"""

    def __init__(self, reasons):
        super().__init__("所有網址皆失敗:" + "、".join(reasons))
        self.reasons = list(reasons)


class Unconfigured(Exception):
    """缺組態或尚未實作;訊息要說明如何取得(S-7)。"""


class DuplicateHealth(Exception):
    """同一來源第二次記健康列(S-1 要求恰好一次)。"""


def scrub_text(text, secrets):
    for s in secrets or ():
        if s:
            text = "***".join(text.split(s))
    return text


# ── 健康列 ────────────────────────────────────────────────────────────────

@dataclass
class Health:
    key: str
    tier: str
    name_zh: str
    name_en: str
    status: str
    items: int = 0
    raw: int = None
    truncated: int = None
    ms: int = 0
    http: int = None
    error: str = ""
    notes: list = field(default_factory=list)
    category: str = None
    stale_days: int = None
    last_data: str = None
    outage_days: int = None   # 逾期後仍失敗，供告警判斷，維持 error 狀態
    digest: str = None        # 私有進度指紋，不進 to_dict
    prior_format_digest: str = None   # 鏡像進度格式升級時，供舊指紋比對
    raw_digest: str = None    # 私有:本輪原始 feed 的指紋(過濾與視窗之前;M4 第 40 張),不進 to_dict
    stale_reason: str = None  # 私有:逾期的原因是原始內容沒變("raw")或太久沒有新的保留內容("quiet");其他來源是 None
    quiet_days: int = None    # 私有:原始內容在變、沒有新的保留內容的天數(超過類別門檻、未達 quiet 門檻時才有)

    def to_dict(self):
        return {
            "key": self.key, "tier": self.tier, "name_zh": self.name_zh, "name_en": self.name_en,
            "status": self.status, "items": self.items, "raw": self.raw, "truncated": self.truncated,
            "ms": self.ms, "http": self.http, "error": (self.error or "")[:ERROR_MAX],
            "degraded": " ; ".join(self.notes)[:NOTE_MAX], "staleDays": self.stale_days,
            "lastData": self.last_data,
        }


@dataclass(frozen=True)
class SourceSpec:
    key: str
    tier: str
    name_zh: str
    name_en: str
    category: str = None

    @property
    def critical(self):
        return self.key in CRITICAL_SOURCES


# ── 時間預算 ──────────────────────────────────────────────────────────────

class Budget:
    """單一來源的時間預算,同時受整輪期限約束。逐筆請求前檢查 `exhausted()`,逾時值用 `timeout()` 收斂。"""

    def __init__(self, key, *, run_deadline=None, monotonic=time.monotonic, seconds=None):
        self._mono = monotonic
        self.deadline = monotonic() + (source_budget_sec(key) if seconds is None else seconds)
        if run_deadline is not None:
            self.deadline = min(self.deadline, run_deadline)

    def left(self):
        return self.deadline - self._mono()

    def exhausted(self):
        return self.left() <= 0

    def timeout(self, default):
        return max(5, min(default, int(self.left()) + 1))

    def share(self, fraction):
        """回傳「這一次抓取還剩幾秒」的函式:從現在起最多 `fraction`(≤ 1)的剩餘預算,所以不會超過來源自己的剩餘。"""
        deadline = self._mono() + self.left() * fraction
        return lambda: deadline - self._mono()


@dataclass
class EmptyFeedFallback:
    """#293 逾 S-10 門檻後持續嘗試備援，直到主查詢重新收錄資料。"""
    active: bool
    overdue: bool


class SourceContext:
    """傳給來源函式的上下文:預算、備註與計數。來源不直接記健康列。"""

    def __init__(self, spec, budget, secrets):
        self.spec = spec
        self.budget = budget
        self.secrets = list(secrets)
        self.notes = []
        self.fallback = None
        self.used_backup = False
        self.prior_format_digest = None
        self.progress = None   # 可由來源提供不含本輪產生值的進度證據
        self.raw_progress = None   # 可由來源提供原始 feed 的識別碼(過濾與視窗之前);S-10 用來分辨來源停了或只是沒有相關內容
        self.raw = None
        self.truncated = None
        self.http = None
        self.html_fingerprints = []  # 本來源回 HTML 的嘗試的指紋(`tracked` 收;私有診斷,M4 第 17 張)
        self.destinations = []      # 本來源值得看的抓取去向(`budgeted` 收;私有診斷,M4 第 42 張)
        self.fetches = 0            # 本來源經 `budgeted` 抓了幾次(有沒有留下去向紀錄都算)
        self.foreign_links = []     # 取自回應、要拿去抓、卻不在預期主機的網址(`foreign_link` 記;私有診斷,M4 第 42 張)
        self.derived = False
        self.coverage = None        # 本輪清單最舊一筆的時間(只有勒索聚合器設定;雙聚合器交叉用,§7.3)

    def note(self, text):
        self.notes.append(scrub_text(str(text), self.secrets))

    def foreign_link(self, url, host):
        """`url` 是從回應裡取出、接下來要抓的網址;不是 `https://<host>`(埠沒寫或 443)就記一筆
        (只記協定、主機名稱與埠,同樣的只記一次;讀不懂的網址三者都記成空的)。
        回傳是否在預期的主機上。M4 第 42 張第一階段只記錄:呼叫端照樣抓。"""
        try:
            p = urllib.parse.urlsplit(url)
            seen = (p.scheme, p.hostname or "", p.port)        # `urlsplit` 的協定與 `hostname` 已是小寫;埠不合法時丟 ValueError
        except ValueError:
            seen = ("", "", None)
        if seen in (("https", host, None), ("https", host, 443)):
            return True
        mark = {"source": self.spec.key, "scheme": seen[0], "host": seen[1], "port": seen[2]}
        if mark not in self.foreign_links:
            self.foreign_links.append(mark)
        return False

    def apply(self, result):
        """套用 `finalize_items()` 的結果並回傳保留的項目。"""
        self.raw = result.raw
        self.truncated = result.truncated
        return result.items


def budgeted(fetch, ctx):
    """把來源的時間預算綁到抓取函式上(M3 第 03 張;M2 報告 L2-08)。

    回傳的函式照樣是 `fetch(url, **kwargs)`,多帶一個 `time_left`;由 `http_fetch.fetch` 在每次嘗試前強制
    (逾時不超過剩餘、用完不再連線、重試之間也檢查)。來源模組不必各自記得傳預算。

    每個來源的抓取都經過這裡,所以也在這裡數抓取次數、收抓取層回報的去向紀錄(`http_fetch.route_mark`;M4 第 42 張):
    加上來源鍵、網址清掉本輪金鑰,同一來源相同的只留一筆。只記錄,不影響抓取結果。
    """
    def keep(routes):
        for mark in routes:
            try:
                mark = {**mark, "source": ctx.spec.key,
                        "url": scrub_text(mark["url"], ctx.secrets), "final": scrub_text(mark["final"], ctx.secrets)}
            except (TypeError, KeyError, AttributeError):       # 只是診斷紀錄:格式不對的那一筆不留,不得影響抓取的結果
                continue
            if mark not in ctx.destinations:
                ctx.destinations.append(mark)

    def bounded(url, **kwargs):
        ctx.fetches += 1
        try:
            response = fetch(url, time_left=ctx.budget.share(CALL_SHARE), **kwargs)
        except Exception as exc:
            keep(getattr(exc, "routes", ()))
            raise
        keep(getattr(response, "routes", ()))
        return response
    return bounded


# ── 整輪 ──────────────────────────────────────────────────────────────────

class Run:
    def __init__(self, *, budget_sec=RUN_BUDGET_SEC, monotonic=time.monotonic, reserve_sec=0):
        self._mono = monotonic
        self.started = monotonic()
        self.budget_sec = budget_sec
        self.deadline = self.started + budget_sec
        self.reserve_sec = reserve_sec           # 留給判定前富化的秒數:非關鍵來源不得用到(M4 第 06 張)
        self.feed_fallbacks = {}
        self.health = {}
        self.degraded = False
        self.skipped = []
        self.coverage = {}          # {來源鍵: 本輪清單最舊時間或 None};只收成功的來源,不進健康列
        self.html_fingerprints = []  # 各來源回 HTML 的嘗試的指紋,依執行順序;寫進私有診斷檔,不進健康列(M4 第 17 張)
        self.destinations = []      # 各來源值得看的抓取去向,依執行順序;寫進私有診斷檔,不進健康列(M4 第 42 張)
        self.fetches = 0            # 整輪經 `budgeted` 的抓取次數
        self.foreign_links = []     # 各來源取自回應、不在預期主機的待抓網址(只有協定與主機名稱)

    def exhausted(self):
        return self._mono() >= self.deadline

    def slow_warning(self):
        """從這一輪開始(含讀上一輪資料)到現在,用掉整輪預算的 `SLOW_RUN_SHARE` 以上 → 一則警示(用了幾秒、最慢的幾個來源);否則 None。
        要在**最後一次抓取之後**呼叫:M4 加上判定前的富化(EPSS 等)時,呼叫點要跟著移到富化之後,否則它們不會被算進來。
        來源是一個接一個抓的:這則警示是「再多卡一兩個來源,排在後面的就會被略過」的預告。"""
        spent = self._mono() - self.started
        if spent <= self.budget_sec * SLOW_RUN_SHARE:
            return None
        slowest = sorted(self.health.values(), key=lambda h: (-h.ms, h.key))[:SLOW_RUN_TOP]
        return (f"fetch-slow: 本輪到抓取結束已用 {round(spent)} 秒(整輪預算 {self.budget_sec} 秒);最慢:"
                + "、".join(f"{h.key} {round(h.ms / 1000)} 秒" for h in slowest))

    def record_health(self, key, tier, name_zh, name_en, status, items=0, ms=0, error=None, http=None,
                      raw=None, truncated=None, notes=None, category=None):
        if status not in STATUSES:
            raise ValueError(f"狀態必須是 {STATUSES} 之一:{status!r}")
        if key in self.health:
            raise DuplicateHealth(f"{key} 已記過健康列")
        h = Health(key, tier, name_zh, name_en, status, items, raw, truncated, ms, http,
                   (error or "")[:ERROR_MAX], list(notes or []), category)
        self.health[key] = h
        return h

    def collect(self, spec, fn, *, secrets=()):
        """執行一個來源,保證恰好記一列健康並回傳項目清單(失敗時為空清單)。"""
        if spec.key in self.health:
            raise DuplicateHealth(f"{spec.key} 已記過健康列")
        # 替富化保留的時間只擋非關鍵來源:整輪剩下的若只夠富化,排在後面的非關鍵來源直接略過;關鍵來源照常用到期限
        deadline = self.deadline - (0 if spec.key in CRITICAL_SOURCES else self.reserve_sec)
        if self._mono() >= deadline:
            self.degraded = True
            self.skipped.append(spec.key)
            reserved = not self.exhausted()
            self._record(spec, "error", [], 0,
                         error=("整輪時間預算只剩保留給富化的部分,本輪未執行此來源" if reserved else "整輪時間預算用盡,本輪未執行此來源"),
                         notes=["整輪預算只剩保留給富化的部分,未執行" if reserved else "整輪預算用盡,未執行"])
            return []
        ctx = SourceContext(spec, Budget(spec.key, run_deadline=deadline, monotonic=self._mono), secrets)
        ctx.fallback = self.feed_fallbacks.get(spec.key)
        start = self._mono()
        status, error, items, digest = "ok", "", [], None
        try:
            out = fn(ctx)
            items = [] if out is None else out
            if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
                raise TypeError("來源必須回傳項目(dict)的清單")
            if items and not ctx.derived:
                digest = progress_digest(items, ctx.progress)
                if ctx.fallback and not ctx.used_backup:
                    ctx.fallback.active = False
            if ctx.derived:
                status = "derived"
        except http_fetch.MissingSecret as exc:
            status, error, items = "unconfigured", str(exc), []
        except Unconfigured as exc:
            status, error, items = "unconfigured", str(exc), []
        except Exception as exc:  # noqa: BLE001  S-2:任何例外只影響該來源
            status, items = "error", []
            error = scrub_text(f"{type(exc).__name__}: {exc}", ctx.secrets)
        except BaseException as exc:
            ms = int((self._mono() - start) * 1000)
            self._record(spec, "error", [], ms, error=f"{type(exc).__name__}(執行被中斷)", ctx=ctx)
            raise
        ms = int((self._mono() - start) * 1000)
        if self.exhausted():
            self.degraded = True
            ctx.note("整輪預算在此來源執行中用盡,後續來源不再執行")
        self._record(spec, status, items, ms, error=error, ctx=ctx)
        if status == "ok":           # 失敗的來源即使設過涵蓋期也不採用:它的缺席屬未知(§7.3)
            self.health[spec.key].digest = digest
            self.health[spec.key].prior_format_digest = ctx.prior_format_digest
            if ctx.raw_progress is not None:
                self.health[spec.key].raw_digest = raw_digest(ctx.raw_progress)
            self.coverage[spec.key] = ctx.coverage
        return items

    def _record(self, spec, status, items, ms, *, error="", notes=None, ctx=None):
        if ctx is not None:
            self.html_fingerprints.extend(ctx.html_fingerprints)
            self.destinations.extend(ctx.destinations)
            self.fetches += ctx.fetches
            self.foreign_links.extend(ctx.foreign_links)
        return self.record_health(
            spec.key, spec.tier, spec.name_zh, spec.name_en, status, items=len(items), ms=ms, error=error,
            http=ctx.http if ctx else None, raw=ctx.raw if ctx else None,
            truncated=ctx.truncated if ctx else None, notes=(ctx.notes if ctx else notes), category=spec.category)

    def run_all(self, sources):
        """依序執行 `[(spec, fn), ...]`,回傳 `{key: items}`。"""
        return {spec.key: self.collect(spec, fn) for spec, fn in sources}


# ── S-4 網址層級的失敗與備援 ──────────────────────────────────────────────

def classify_failure(exc):
    if isinstance(exc, (http_fetch.FetchError,)):
        return exc.kind
    if isinstance(exc, (feed_parser.FeedError, SourceFailure)):
        return exc.reason
    return "unexpected"


def reason_label(reason):
    return REASON_LABELS.get(reason, f"未預期的錯誤({reason})")


def fetch_with_fallback(urls, fetch, parse, *, note=None, accept_backup=None):
    """依序嘗試 `urls`:`parse(fetch(url).body)` 成功即回傳 `(結果, 使用的網址序號)`。

    `fetch(url)` 回傳有 `.body` 的物件(例如 `http_fetch.Response`);`parse(body)` 不合格時丟
    `SourceFailure`/`FeedError`。缺金鑰(`MissingSecret`)不換網址,直接往外丟。
    `accept_backup(結果)` 只對備援(序號 > 0)呼叫,不合格時丟 `SourceFailure`,接著試下一個(M4 第 23 張)。
    用了備援就呼叫 `note(原因)`;全部失敗丟 `AllUrlsFailed`。
    """
    reasons = []
    for index, url in enumerate(urls):
        try:
            response = fetch(url)
            result = parse(response.body)
            if index > 0 and accept_backup is not None:
                accept_backup(result)
        except http_fetch.MissingSecret:
            raise
        except Exception as exc:  # noqa: BLE001
            reasons.append(classify_failure(exc))
            continue
        if index > 0 and note:
            note(f"改用備援網址 #{index}:主網址失敗,原因:{reason_label(reasons[0])}")
        return result, index
    raise AllUrlsFailed([reason_label(r) for r in reasons])


def tracked(fetch, ctx, *, expect, record_http=True):
    """來源模組的抓取包裝(M4 第 16 張):回傳 `get(url, **kwargs)`,其餘參數(例如 `timeout`)照轉。

    - 每次抓取帶 `expect`("feed"/"json";`None` 表示不檢查,例如 CSV):回 HTML 時 `http_fetch` 才會算這次失敗、
      改用瀏覽器標頭重試(S-4)。
    - `record_http` 為真時,`ctx.http` 記最後一次回應的狀態碼;回 HTML 而失敗時也記。這次抓取回過 HTML、之後才以別的錯誤
      失敗時(換標頭後逾時、時間額度用盡…),記錯誤本身的狀態碼,沒有就記最後一筆 HTML 指紋的;其他失敗照舊不記。
      補充性的查詢(例如勒索聚合器的臺灣補收)給 `False`,健康表只記主清單的狀態碼。
    - 抓取層回 HTML 的指紋(`html_seen`)加上來源鍵、`title` 清掉本輪金鑰後收進 `ctx.html_fingerprints`(私有診斷,M4 第 17 張)。
    - 抓取層的備援說明(例如「改用瀏覽器標頭備援」)一律寫進健康表備註,附上去除查詢字串的網址(AC-S01);
      同一條只寫一次——分頁、分批的來源每次都換標頭時,重複的備註會把健康表只留的前幾百字(例如「覆蓋率偏低」)擠掉。
    """
    def keep(seen):
        ctx.html_fingerprints.extend({**mark, "source": ctx.spec.key, "title": scrub_text(mark["title"], ctx.secrets)}
                                     for mark in seen)

    def get(url, **kwargs):
        try:
            response = fetch(url, expect=expect, **kwargs)
        except http_fetch.FetchError as err:
            keep(err.html_seen)
            if record_http and err.kind == "html" and err.status is not None:
                ctx.http = err.status
            elif record_http and err.html_seen:          # 這次抓取回過 HTML:錯誤本身的狀態碼優先,否則取最後一筆指紋的
                ctx.http = err.status if err.status is not None else err.html_seen[-1]["status"]
            raise
        keep(getattr(response, "html_seen", ()))
        if record_http:
            ctx.http = getattr(response, "status", None)
        for text in getattr(response, "notes", ()):
            line = f"{text}:{http_fetch.safe_url(url)}"
            if line not in ctx.notes:
                ctx.note(line)
        return response
    return get


def fetch_feed(urls, fetch, ctx, *, parse=None, **fetch_kw):
    """feed 來源的共用抓取:經 `tracked(expect="feed")` 依序試 `urls`,回傳 `(feed, 使用的網址序號)`;
    失敗丟 `AllUrlsFailed`。`parse` 預設是 `parse_feed_body`;要另外檢查(例如日期)的來源自己給,但必須回傳有 `.items` 的 feed:
    備援回空的 feed(`.items` 為空)算該網址失敗(M4 第 23 張)。"""
    get = tracked(fetch, ctx, expect="feed")
    parse = parse or (lambda body: parse_feed_body(body, note=ctx.note))

    def checked(body):
        feed = parse(body)
        if feed.items and not any(e["title"] and (e["link"] or e["id"]) for e in feed.items):
            raise SourceFailure("bad_entries")
        return feed

    urls = list(urls)
    request = lambda url: get(url, **fetch_kw)
    feed, index = fetch_with_fallback(urls, request, checked, note=ctx.note, accept_backup=_reject_empty_feed)
    mode = ctx.fallback
    if mode and (mode.active or mode.overdue) and len(urls) > 1:
        if index or not feed.items:
            mode.active = True
        if not index and not feed.items:
            ctx.note("主查詢長期無資料，本輪 0 筆，嘗試備援")
            # 主查詢有效時，備援也空仍交給 S-10。主查詢失敗仍由 S-4 拒絕空備援。
            for index, url in enumerate(urls[1:], start=1):
                try:
                    feed, _ = fetch_with_fallback([url], request, checked)
                except AllUrlsFailed:
                    if index == len(urls) - 1:
                        raise
                    ctx.note(f"備援 #{index} 失敗，續查")
                    continue
                if feed.items:
                    ctx.note(f"採用備援 #{index}")
                    break
    ctx.used_backup = index > 0
    return feed, index


def _reject_empty_feed(feed):
    """備援回空的 feed(0 則)不算成功(M4 第 23 張):否則主網址壞掉時,健康表記成「正常 0 筆」看不出來。
    看 feed 本身的則數,不看視窗內的筆數——feed 有內容只是都太舊,是正常的「這陣子沒發布」。"""
    if not feed.items:
        raise SourceFailure("empty_backup", "備援回空的 feed")


def _reject_html(body):
    if isinstance(body, (bytes, bytearray)) and http_fetch.looks_like_html(bytes(body)):
        raise SourceFailure("html", "回應是 HTML 頁面")


MIRROR_PREFIX = "https://news.google.com/"


def is_mirror(url):
    """這個網址是 Google News 鏡像(不透明連結、標題帶站名、摘要只是指回同一連結的 HTML)。"""
    return url.startswith(MIRROR_PREFIX)


def mirror_title(entry):
    """Google News 鏡像的標題去掉結尾的「 - 站名」;站名取自該則的 `<source>`,對不上就原樣保留。"""
    suffix = f" - {entry['source']}"
    title = entry["title"]
    # 沒附站名時 suffix 是「 - 」;標題已去頭尾空白,不會以它結尾
    return title[:-len(suffix)].strip() if title.endswith(suffix) else title


def parse_feed_body(body, *, note=None):
    _reject_html(body)                     # CAPTCHA 頁的 <!DOCTYPE html> 不是 DTD,原因要寫對
    result = feed_parser.parse_feed(body)
    if result.used_fallback and note:
        note("feed 格式異常,改用正規式備援解析")
    return result


def parse_json_body(body, shape=None):
    _reject_html(body)
    try:
        text = body.decode("utf-8", errors="replace") if isinstance(body, (bytes, bytearray)) else str(body)
        data = json.loads(text)
    except (ValueError, RecursionError):
        raise SourceFailure("bad_json", "JSON 無法解析") from None
    if shape is not None and not shape(data):
        raise SourceFailure("bad_shape", "JSON 結構不符")
    return data


def require_parseable_dates(rows, get, *, naive_tz=dates.UTC, now=None):
    """結構化來源有資料列卻沒有任何一列日期可解析 → 視為該網址失敗(S-4、AC-S04)。"""
    if not rows:
        return rows
    for row in rows:
        _, reason = dates.parse_date_detail(get(row), naive_tz=naive_tz, now=now)
        if reason in ("ok", "future"):          # 未來日期也是「解析得出來」,只是不被採信
            return rows
    raise SourceFailure("no_parseable_dates", f"{len(rows)} 列資料沒有任何可解析的日期")


# ── S-5 先過濾、後截斷 ────────────────────────────────────────────────────

@dataclass
class Finalized:
    items: list
    raw: int
    truncated: int = None


def finalize_items(entries, *, date_of, cutoff=None, keep=None, cap=None):
    """依日期由新到舊排序 → 套用視窗(`cutoff`)與條件(`keep`)→ 最後才截斷到 `cap`。

    `date_of(entry)` 回傳帶時區的 `datetime` 或 `None`;無日期者排在最後,且不被視窗濾掉(S-6 另處理)。
    `raw` 是過濾前的筆數;`truncated` 是超出 `cap` 的筆數(沒有則為 `None`)。
    """
    entries = list(entries)

    def sort_key(entry):
        d = date_of(entry)
        return (d is None, -(d.timestamp()) if d is not None else 0)
    eligible = []
    for entry in sorted(entries, key=sort_key):
        d = date_of(entry)
        if cutoff is not None and d is not None and d < cutoff:
            continue
        if keep is not None and not keep(entry):
            continue
        eligible.append(entry)
    over = max(0, len(eligible) - cap) if cap is not None else 0
    kept = eligible[:cap] if cap is not None else eligible
    return Finalized(kept, len(entries), over or None)


# ── S-10 新鮮度 ───────────────────────────────────────────────────────────

def stale_threshold(key, category=None):
    if key in STALE_DAYS_BY_KEY:
        return STALE_DAYS_BY_KEY[key]
    if category in STALE_DAYS_BY_CATEGORY:
        return STALE_DAYS_BY_CATEGORY[category]
    return DEFAULT_STALE_DAYS


def stale_message(days):
    return f"⚠ 已 {days} 天無新資料"


def _parse_iso(text):
    try:
        d = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else datetime(d.year, d.month, d.day, d.hour, d.minute, d.second, tzinfo=dates.TAIPEI)


def overdue_before_round(spec, history, now):
    """以 S-10 同一基準判斷本輪開始時是否已逾期。"""
    last = _parse_iso(history["sourceLastKept"].get(spec.key))
    base = last if last and last <= now else _parse_iso(history["sourceFirstSeen"].get(spec.key))
    return base is not None and (now - base).days > stale_threshold(spec.key, spec.category)


def progress_digest(items, evidence=None):
    """只比對本輪來源的有效內容，排除排序、重複、合成卡每日 id 和推定日期。"""
    if evidence is None:
        def fields(item):
            summary = "summary" in (item.get("tags") or [])
            return (None if summary else item.get("id"),
                    None if summary or item.get("dateInferred") else item.get("date"),
                    *(item.get(k) for k in ("title", "summary", "cve", "cvss", "kevRansom", "iocStats")))
        evidence = map(fields, items)
    rows = sorted({json.dumps(row, sort_keys=True, default=str) for row in evidence})
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()


def raw_digest(keys):
    """原始 feed 的指紋:識別碼的集合(不看順序、重複、標題、日期)。空 feed 也有固定的指紋。"""
    rows = sorted({str(k) for k in keys if k})
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()


def update_stale(state, healths, now):
    """更新 `state`(`lastKept`、`firstSeen`)並在 `Health` 上標 `stale_days`。回傳逾門檻者清單。

    零筆及連續重播相同內容不推進時鐘。無舊指紋時以本輪建立基準。

    `QUIET_DAYS_BY_CATEGORY` 裡的類別、且來源有回報原始指紋(`raw_digest`)時,另記原始時鐘 `state["sourceRaw"]`
    (`{key: {digest, changedAt}}`;M4 第 40 張):原始內容超過類別門檻沒變(空 feed 不算有變)→ 逾期("raw");
    原始在變但超過 quiet 門檻沒有新的保留內容 → 逾期("quiet");介於兩者之間只記 `quiet_days`,不算逾期。
    """
    last_kept = state.setdefault("lastKept", {})
    first_seen = state.setdefault("firstSeen", {})
    digests = state.get("sourceDigests", {})
    raw_clocks = state["sourceRaw"] if isinstance(state.get("sourceRaw"), dict) else {}
    stale = []
    for h in healths:
        h.stale_days = h.outage_days = h.stale_reason = h.quiet_days = None
        h.last_data = last_kept.get(h.key)
        if h.status == "unconfigured":
            first_seen.pop(h.key, None)
            last_kept.pop(h.key, None)
            digests.pop(h.key, None)
            raw_clocks.pop(h.key, None)
            h.last_data = None
            continue
        if h.key == "epss" and h.raw == 0:
            continue  # 這輪沒有 CVE 可查
        first = _parse_iso(first_seen.get(h.key))
        if first is None or first > now:
            first_seen[h.key] = now.isoformat()
        last = _parse_iso(h.last_data)
        if last is None or last > now:
            last_kept.pop(h.key, None)
        if h.status in ("ok", "derived") and h.items > 0:
            previous = digests.get(h.key)
            unchanged = previous and previous in (h.digest, h.prior_format_digest)
            if not h.digest or not unchanged or h.key not in last_kept:
                last_kept[h.key] = now.isoformat()
            if h.digest:
                digests[h.key] = h.digest
                state["sourceDigests"] = digests
        h.last_data = last_kept.get(h.key)
        base = _parse_iso(last_kept.get(h.key)) or _parse_iso(first_seen[h.key])
        days = (now - base).days
        threshold = stale_threshold(h.key, h.category)
        quiet = QUIET_DAYS_BY_CATEGORY.get(h.category)
        raw_changed = _raw_clock(raw_clocks, h, now) if quiet is not None else None
        if raw_changed is not None:
            raw_days = (now - raw_changed).days
            if h.status == "error":
                if raw_days > threshold:
                    h.outage_days = raw_days
            elif raw_days > threshold:
                h.stale_days, h.stale_reason = raw_days, "raw"
                stale.append({"key": h.key, "staleDays": raw_days, "threshold": threshold})
            elif days > quiet:
                h.stale_days, h.stale_reason = days, "quiet"
                stale.append({"key": h.key, "staleDays": days, "threshold": quiet})
            elif days > threshold:
                h.quiet_days = days
                h.notes.append(f"已 {days} 天沒有新的保留內容(原始內容仍在更新)")
            continue
        if days > threshold and h.status == "error":
            h.outage_days = days
        if days > threshold and h.status == "ok":
            h.stale_days = days
            stale.append({"key": h.key, "staleDays": days, "threshold": threshold})
    if raw_clocks or "sourceRaw" in state:
        state["sourceRaw"] = raw_clocks
    return stale


_EMPTY_RAW = raw_digest(())


def _raw_clock(clocks, h, now):
    """原始時鐘(上次原始內容有變化的時間);這個來源沒有可用的原始指紋與紀錄時回傳 `None`(照舊只看保留時鐘)。

    本輪 ok 且有指紋:指紋與紀錄不同就把時鐘設為本輪——但空 feed 不算有變,只在沒有可用紀錄時建立基準。
    本輪失敗:不動時鐘,有紀錄就沿用。紀錄的格式不對或時間在未來,當成沒有紀錄。"""
    entry = clocks.get(h.key)
    entry = entry if isinstance(entry, dict) else {}
    known, changed = entry.get("digest"), _parse_iso(entry.get("changedAt"))
    if changed is not None and changed > now:
        changed = None
    if h.status != "ok" or not h.raw_digest:
        return changed if h.status == "error" else None
    if changed is None or (h.raw_digest != known and h.raw_digest != _EMPTY_RAW):
        changed = now
        clocks[h.key] = {"digest": h.raw_digest, "changedAt": now.isoformat()}
    return changed


# ── S-11 彙總 ─────────────────────────────────────────────────────────────

def summarize(run, stale):
    """彙總本輪結果,欄位對應 `run-status.json`(§5.5;公開化與寫檔在之後的票)。"""
    healths = list(run.health.values())
    warnings = [f"{h.key}: {' ; '.join(h.notes)}"[:200] for h in healths if h.notes]
    overdue = {row["key"]: row["staleDays"] for row in stale}
    for h in healths:
        if h.outage_days and h.key not in CRITICAL_SOURCES:
            warnings.append(f"source-stale: {h.key} 已 {h.outage_days} 天無新資料，本輪收集失敗")
        elif h.status == "error" and type(h.http) is int and 200 <= h.http < 300:
            warnings.append(f"source-invalid: {h.key} 收到 HTTP {h.http} 但來源處理失敗")
        if h.key in overdue:
            raw = h.raw if h.raw is not None else "未知"
            if h.stale_reason == "raw":        # 來源停了(M4 第 40 張)
                warnings.append(f"source-stale: {h.key} 原始內容已 {overdue[h.key]} 天沒有變化（原始 {raw} 筆）")
            elif h.stale_reason == "quiet":    # 來源活著,但太久沒有新的保留內容:濾網可能壞了
                warnings.append(f"source-stale: {h.key} 已 {overdue[h.key]} 天沒有新的保留內容（原始 {raw} 筆，保留 {h.items} 筆）")
            else:
                reason = "保留內容未變" if h.items else f"原始 {raw} 筆，保留 0 筆"
                warnings.append(f"source-stale: {h.key} 已 {overdue[h.key]} 天無新資料（{reason}）")
    if run.degraded:
        warnings.append("整輪時間預算用盡,部分來源未執行或降級"[:200])
    return {
        "sourcesOk": sum(1 for h in healths if h.status in ("ok", "derived") and h.key not in overdue),
        "sourcesTotal": len(healths),
        "sourcesUnconfigured": sum(1 for h in healths if h.status == "unconfigured"),
        "criticalErrors": sorted(h.key for h in healths if h.status == "error" and h.key in CRITICAL_SOURCES),
        "criticalStale": sorted(s["key"] for s in stale if s["key"] in CRITICAL_SOURCES),
        "warnings": warnings,
        "degraded": run.degraded,
        "skipped": list(run.skipped),
    }
