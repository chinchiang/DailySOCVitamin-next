"""日期解析(SPEC §3.3、S-6、S-9、AC-Z04;只用標準函式庫,INV-70)。

`parse_date()` 對各式格式回傳「帶時區、換算成 UTC」的 `datetime`,否則回傳 `None`(明確的「無日期」,
絕不以當下時間代替)。支援:RFC 2822、ISO 8601、時區縮寫、`UTC+8`/`GMT+0800` 寫法、AM/PM、
常見的月日年寫法、Unix 秒與毫秒。

- 無時區的字串依 `naive_tz` 解讀(預設 UTC;RansomLook 用 `LUXEMBOURG`,含歐洲夏令時間)。
- 未來日期(超過 `now + future_tolerance`)不被採信,回傳 `None`。
- 未知的時區縮寫視為無法解析,不猜。`CST` 預設為美國中部時間(UTC-6);來源若指臺灣/中國時間,
  以 `tz_abbreviations={"CST": 480}` 覆寫。
- `mm/dd/yyyy` 一律當月/日/年。
- 本檔不使用 `.replace()`(專案的寫檔出口掃描會把它當成寫檔呼叫),以建構子重建 `datetime`。
"""
import calendar
import re
from datetime import date, datetime, timedelta, timezone, tzinfo

UTC = timezone.utc
TAIPEI = timezone(timedelta(hours=8), "Asia/Taipei")
MAX_LEN = 200
MIN_YEAR, MAX_YEAR = 1970, 2100
FUTURE_TOLERANCE = timedelta(hours=1)

# 縮寫 → 與 UTC 的差(分鐘)。歧義的縮寫(IST 等)不收。
TZ_ABBREVIATIONS = {
    "UTC": 0, "UT": 0, "GMT": 0, "Z": 0, "WET": 0, "WEST": 60, "BST": 60,
    "CET": 60, "CEST": 120, "EET": 120, "EEST": 180, "MSK": 180,
    "EST": -300, "EDT": -240, "CST": -360, "CDT": -300, "MST": -420, "MDT": -360,
    "PST": -480, "PDT": -420, "AKST": -540, "AKDT": -480, "HST": -600,
    "JST": 540, "KST": 540, "HKT": 480, "SGT": 480,
    "AEST": 600, "AEDT": 660, "NZST": 720, "NZDT": 780,
}
_MONTHS = {"jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec",
           "january", "february", "march", "april", "june", "july", "august", "september",
           "october", "november", "december"}


class EuropeanTime(tzinfo):
    """歐盟夏令時間規則(3 月最後一個星期日 01:00 UTC 起,10 月最後一個星期日 01:00 UTC 止)。

    不依賴系統時區資料庫。本地時間在秋季重複的那一小時以 `fold` 區分(`fold=0` 為夏令時間);
    春季不存在的那一小時視為夏令時間。只保證「本地 → UTC」方向(`utcoffset`)。
    """

    def __init__(self, std_hours, name):
        self.std = timedelta(hours=std_hours)
        self.name = name

    @staticmethod
    def _last_sunday(year, month):
        d = date(year, month, calendar.monthrange(year, month)[1])
        return d.day - ((d.weekday() + 1) % 7)

    def dst(self, dt):
        if dt is None:
            return timedelta(0)
        y = dt.year
        key = (y, dt.month, dt.day, dt.hour, dt.minute, dt.second, dt.microsecond)
        start = (y, 3, self._last_sunday(y, 3), 2, 0, 0, 0)       # 本地標準時間 02:00
        end_day = self._last_sunday(y, 10)
        end = (y, 10, end_day, 3, 0, 0, 0)                        # 本地夏令時間 03:00
        ambiguous_from = (y, 10, end_day, 2, 0, 0, 0)
        if not (start <= key < end):
            return timedelta(0)
        if ambiguous_from <= key < end and dt.fold:
            return timedelta(0)
        return timedelta(hours=1)

    def utcoffset(self, dt):
        return self.std + self.dst(dt)

    def tzname(self, dt):
        return self.name


LUXEMBOURG = EuropeanTime(1, "Europe/Luxembourg")

_WEEKDAY = re.compile(r"^(mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?,?\s+", re.I)
_COMMENT = re.compile(r"\s*\([^)]*\)\s*$")
_OFFSET = re.compile(r"\s*([+-])(\d{2}):?(\d{2})$")
_UTC_PLUS = re.compile(r"\s*(?:UTC|GMT)\s*([+-])(\d{1,2})(?::?(\d{2}))?$", re.I)
_ABBR = re.compile(r"\s*\b([A-Za-z]{1,5})$")
_ISO_Z = re.compile(r"(?<=\d)\s*Z$", re.I)
_COMMA_BEFORE_TIME = re.compile(r",\s*(?=\d{1,2}:)")
_AMPM_DOTS = re.compile(r"\b([ap])\.m\.", re.I)
_SPACES = re.compile(r"\s+")

_DATE_FORMATS = ["%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y",
                 "%b %d %Y", "%B %d %Y", "%d-%b-%Y", "%d-%b-%y", "%d %b %y"]
_TIME_FORMATS = ["", " %H:%M:%S", " %H:%M", " %I:%M:%S %p", " %I:%M %p", " %I:%M:%S%p", " %I:%M%p"]
_FORMATS = [d + t for d in _DATE_FORMATS for t in _TIME_FORMATS]


def attach_tz(dt, tz):
    """給 naive 的 `dt` 補上時區(不用 `.replace()`)。"""
    return datetime(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second, dt.microsecond, tzinfo=tz)


def _from_epoch(num):
    if not (0 <= num < 4_102_444_800_000):
        return None
    if num >= 100_000_000_000:  # 毫秒
        num = num / 1000
    try:
        return datetime.fromtimestamp(num, UTC)
    except (OverflowError, OSError, ValueError):
        return None


def _extract_tz(text, abbreviations):
    """從尾端取出時區。回傳 (剩下的字串, 與 UTC 差的分鐘或 None)。

    不認得的縮寫或超出範圍的偏移不會被剝除,字串尾巴留著,後面的格式比對自然失敗(不猜)。"""
    text = _COMMENT.sub("", text)
    m = _UTC_PLUS.search(text)
    if m:
        minutes = int(m.group(2)) * 60 + int(m.group(3) or 0)
        return text[:m.start()], -minutes if m.group(1) == "-" else minutes
    m = _OFFSET.search(text)
    if m and re.search(r"\d:\d{2}", text[:m.start()]):      # 避免把 2026-11 之類誤當偏移
        minutes = int(m.group(2)) * 60 + int(m.group(3))
        if minutes > 14 * 60:
            return text, None
        return text[:m.start()], -minutes if m.group(1) == "-" else minutes
    m = _ISO_Z.search(text)
    if m:
        return text[:m.start()], 0
    m = _ABBR.search(text)
    if m:
        word = m.group(1)
        low = word.lower()
        if low not in ("am", "pm") and low not in _MONTHS and word.upper() in abbreviations:
            return text[:m.start()], abbreviations[word.upper()]
    return text, None


def _normalise(text):
    text = _SPACES.sub(" ", text.strip())
    text = _WEEKDAY.sub("", text)
    text = _AMPM_DOTS.sub(r"\1m", text)
    return text


def parse_date_detail(value, *, naive_tz=UTC, now=None, future_tolerance=FUTURE_TOLERANCE,
                      tz_abbreviations=None):
    """回傳 `(datetime 或 None, 原因)`,原因為 ok / empty / unparseable / future。"""
    abbreviations = {**TZ_ABBREVIATIONS, **{k.upper(): v for k, v in (tz_abbreviations or {}).items()}}
    now = now or datetime.now(UTC)
    result = _parse(value, naive_tz, abbreviations)
    if result is None:
        empty = value is None or (isinstance(value, str) and not value.strip())
        return None, "empty" if empty else "unparseable"
    if not (MIN_YEAR <= result.year <= MAX_YEAR):
        return None, "unparseable"
    if result > now + future_tolerance:
        return None, "future"
    return result, "ok"


def parse_date(value, **kw):
    """成功回傳帶時區(UTC)的 `datetime`;空值、無法解析、未來日期都回傳 `None`。"""
    return parse_date_detail(value, **kw)[0]


def _parse(value, naive_tz, abbreviations):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return _from_epoch(value)
    if not isinstance(value, str):
        return None
    s = value.strip()
    if not s or len(s) > MAX_LEN or "\x00" in s:
        return None
    if re.fullmatch(r"\d{10}(\.\d+)?|\d{13}", s):
        return _from_epoch(float(s))
    # ISO 8601(含 Z、偏移、純日期)
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        dt = None
    if dt is not None:
        if dt.tzinfo is None:
            dt = attach_tz(dt, naive_tz)
        return dt.astimezone(UTC)
    # RFC 2822、縮寫、AM/PM 與常見寫法
    text = _normalise(s)
    text, offset = _extract_tz(text, abbreviations)
    text = _COMMA_BEFORE_TIME.sub(" ", text).strip()
    text = _SPACES.sub(" ", text)
    for fmt in _FORMATS:
        try:
            naive = datetime.strptime(text, fmt)
        except ValueError:
            continue
        tz = naive_tz if offset is None else timezone(timedelta(minutes=offset))
        return attach_tz(naive, tz).astimezone(UTC)
    return None


def to_iso(dt):
    """帶時區的 ISO 8601 字串(S-9)。"""
    if dt.tzinfo is None:
        raise ValueError("需要帶時區的 datetime")
    return dt.isoformat()


def to_taipei(dt):
    """顯示用:轉臺北時區(UTC+8,無夏令時間)。"""
    if dt.tzinfo is None:
        raise ValueError("需要帶時區的 datetime")
    return dt.astimezone(TAIPEI)
