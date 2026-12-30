"""所有來源共用的 HTTP 抓取元件(SPEC §3.3、§4.1 S-4/S-7/S-8、INV-47、INV-70;只用標準函式庫)。

行為:
- 逾時、重試與退避:暫時性失敗(逾時、連線錯誤、5xx、429)依指數退避重試。
- 回應上限 `MAX_RESPONSE_BYTES`(10 MB):分段讀取,超過就中止,不讀完整個回應(AC-S09)。
- 策略序列:預設標頭 → 瀏覽器標頭 → 外部子程序(`curl`,需明確開啟)。前一個策略失敗才換下一個。
- 預期是 feed 或 JSON 卻拿到 HTML 頁面(含 CAPTCHA)時視為該網址失敗(S-4),呼叫端改用備援。
- 帶認證的請求遇到跨來源重新導向,不轉送認證標頭(S-7、AC-S07);只允許 http/https。
- 金鑰只經環境變數傳入(`auth_from_env`);錯誤訊息、日誌與例外只含「去掉帳密與查詢字串」的網址,
  並把已知金鑰值遮成 `***`(INV-47)。外部子程序的金鑰走標準輸入,不上命令列。

本模組不寫檔(唯一寫檔出口是 `collector/write_gate.py`)。
"""
import http.client
import ipaddress
import logging
import os
import re
import subprocess
import time
import urllib.parse
from dataclasses import dataclass, field

MAX_RESPONSE_BYTES = 10 * 1024 * 1024
DEFAULT_TIMEOUT = 30
MIN_TIMEOUT = 5          # 預算快用完時單次逾時的下限:再短只會製造假失敗(與 source_contract.Budget.timeout 相同)
MAX_REDIRECTS = 5
# 來源金鑰的環境變數名(SPEC §4.3「種類 = Secret」;M4 第 20 張)。`collect.yml` 收集步驟恰好綁定這幾個
# (`tests/test_collect_workflow.py` 引用本常數核對)
SOURCE_KEY_ENVS = ("NVD_API_KEY", "ABUSECH_AUTH_KEY", "OTX_API_KEY", "GREYNOISE_API_KEY")
_CHUNK = 64 * 1024

log = logging.getLogger("collector.http_fetch")

DEFAULT_HEADERS = {
    "User-Agent": "DailySOCVitamin/1.0 (+threat-intel-dashboard)",
    "Accept": "*/*",
}
BROWSER_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
    "Accept-Language": "en-US,en;q=0.9",
}


class FetchError(Exception):
    """抓取失敗。`kind` 為 timeout/network/http/too_large/html/redirect/config/budget 之一。訊息保證不含金鑰。"""

    def __init__(self, kind, message, status=None, html_seen=None, routes=None):
        super().__init__(message)
        self.kind = kind
        self.status = status
        self.html_seen = list(html_seen or [])    # 這次抓取中每個回 HTML 的嘗試的指紋(M4 第 17 張)
        self.routes = list(routes or [])          # 這次抓取中值得看的去向(`route_mark`;M4 第 42 張)


class MissingSecret(FetchError):
    """缺金鑰:呼叫端應把該來源記為 `unconfigured`(S-7),不得影響其他來源。"""

    def __init__(self, env_var):
        super().__init__("config", f"缺少環境變數 {env_var}")
        self.env_var = env_var


@dataclass
class Response:
    url: str                 # 已去除帳密與查詢字串
    status: int
    headers: dict
    body: bytes
    via: str                 # default / browser / subprocess
    attempts: int = 1
    notes: list = field(default_factory=list)
    html_seen: list = field(default_factory=list)   # 成功之前回 HTML 的嘗試的指紋(例如預設標頭拿到挑戰頁)
    routes: list = field(default_factory=list)      # 各次嘗試中值得看的去向(`route_mark`;M4 第 42 張)


class _Headers(dict):
    """回應標頭(重複的只留最後一個,與 `dict(getheaders())` 相同);`_open_once` 另設 `cookie_names`(全部 `Set-Cookie` 的名稱)。"""


TITLE_MAX = 80
HEADER_VALUE_MAX = 120          # 指紋裡每個標頭值與 cookie 名稱的上限:對方可以送任意長的標頭
COOKIE_NAMES_MAX = 20
_TITLE = re.compile(rb"<title[^>]*>(.*?)</title>", re.S | re.I)


def html_fingerprint(url, via, status, headers, body, ms):
    """回 HTML 的那次嘗試的指紋(私有診斷,M4 第 17 張):不含內容本身與 cookie 值;`CF-Ray` 只記有無。

    - 網址是請求的網址(去帳密與查詢字串),不是跟過重新導向之後的。
    - `<title>` 以 UTF-8 解碼(看不懂的位元組換成替代字元;Big5 等其他編碼的頁面會是亂碼),空白壓成一個、取前 80 字。
    - 外部子程序(curl)備援拿不到標頭:`server`、`contentType`、`cookieNames` 留空。
    - `cfMitigated` 沒有這個標頭時是 `None`,與「有標頭但值是空字串」區分。
    """
    lowered = {str(k).lower(): v for k, v in headers.items()}
    found = _TITLE.search(body[:65536])
    title = " ".join(found.group(1).decode("utf-8", "replace").split())[:TITLE_MAX] if found else ""
    mitigated = lowered.get("cf-mitigated")
    return {"url": safe_url(url), "via": via, "status": status, "ms": ms, "bytes": len(body),
            "server": lowered.get("server", "")[:HEADER_VALUE_MAX],
            "contentType": lowered.get("content-type", "")[:HEADER_VALUE_MAX],
            "cfRay": "cf-ray" in lowered, "cfMitigated": None if mitigated is None else mitigated[:HEADER_VALUE_MAX],
            "cookieNames": [n[:HEADER_VALUE_MAX] for n in getattr(headers, "cookie_names", ())][:COOKIE_NAMES_MAX],
            "title": title}


def route_mark(via, hops):
    """一次嘗試的去向紀錄(私有診斷,M4 第 42 張第一階段:只記錄、不拒絕)。`hops` 是依序的 `(網址, 連到的位址類別)`。

    不值得看的回 `None`:沒有重新導向,而且連到的是公開位址(或沒連上、不知道位址)。
    網址去掉帳密與查詢字串;只記位址的類別(`address_class`),不記位址本身。`downgraded` 是途中由 https 變成 http。
    外部子程序(curl)自己追重新導向,看不到每一跳:那條路徑沒有紀錄。
    """
    hops = list(hops)
    peers = [peer or "unknown" for _, peer in hops]
    if not hops or (len(hops) == 1 and peers[0] in ("public", "unknown")):
        return None
    parts = [urllib.parse.urlsplit(url) for url, _ in hops]
    hosts = []
    for p in parts:
        host = p.hostname or ""                    # `hostname` 已是小寫
        if host not in hosts:
            hosts.append(host)
    return {"url": safe_url(hops[0][0]), "final": safe_url(hops[-1][0]), "via": via, "redirects": len(hops) - 1,
            "hosts": hosts,
            "downgraded": any(a.scheme == "https" and b.scheme == "http" for a, b in zip(parts, parts[1:])),
            "peers": peers}


_PRIVATE_NETS = tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7"))
_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")
_THIS_NET = ipaddress.ip_network("0.0.0.0/8")
_NAT64_NET = ipaddress.ip_network("64:ff9b::/96")
_V4_COMPATIBLE_NET = ipaddress.ip_network("::/96")


def _embedded_ipv4(addr):
    """IPv6 位址裡內嵌的 IPv4(實際會被送去的地方);沒有內嵌時是 `None`。
    IPv4-mapped(`::ffff:a.b.c.d`)、6to4(`2002::/16`)、NAT64(`64:ff9b::/96`)、IPv4-compatible(`::a.b.c.d`;`::1` 不算)。"""
    if addr.version != 6:
        return None
    if addr.ipv4_mapped or addr.sixtofour:
        return addr.ipv4_mapped or addr.sixtofour
    if addr in _NAT64_NET or (addr in _V4_COMPATIBLE_NET and not addr.is_loopback):   # `::` 當成 0.0.0.0,結果相同
        return ipaddress.IPv4Address(int(addr) & 0xFFFFFFFF)
    return None


def address_class(text):
    """位址的類別(M4 第 42 張,擁有者 2026-12-30 裁示的範圍):`public` 以外都是抓取不該連到的目的地。

    public / loopback / private(RFC 1918、IPv6 unique-local)/ link_local(含雲端 metadata 的 169.254.169.254)/
    cgnat(100.64.0.0/10)/ unspecified(0.0.0.0/8、`::`)/ multicast / reserved(其餘非全域位址:保留、文件用、基準測試用)/
    invalid(不是位址:主機名稱、十進位或八進位寫法的 IPv4 一律不當成位址)。內嵌 IPv4 的 IPv6(`_embedded_ipv4`)依內含的 IPv4 判。
    """
    try:
        addr = ipaddress.ip_address(str(text).strip("[]"))      # 帶 `%介面` 的 IPv6 由 ipaddress 自己處理
    except ValueError:
        return "invalid"
    addr = _embedded_ipv4(addr) or addr
    if addr.is_loopback:
        return "loopback"
    if addr.is_link_local:
        return "link_local"
    if addr.is_multicast:
        return "multicast"
    if addr.is_unspecified or (addr.version == 4 and addr in _THIS_NET):
        return "unspecified"
    if addr.version == 4 and addr in _CGNAT_NET:
        return "cgnat"
    if any(addr.version == net.version and addr in net for net in _PRIVATE_NETS):
        return "private"
    return "public" if addr.is_global else "reserved"


def auth_from_env(header, env_var, *, prefix="", environ=None):
    """從環境變數取金鑰組成認證標頭;沒設或為空就拋 `MissingSecret`。"""
    value = (environ if environ is not None else os.environ).get(env_var, "")
    if not value.strip():
        raise MissingSecret(env_var)
    return {header: prefix + value.strip()}


def safe_url(url):
    """去掉帳密與查詢字串、片段,供訊息與日誌使用。"""
    try:
        p = urllib.parse.urlsplit(url)
        host = p.hostname or ""
        if ":" in host:
            host = f"[{host}]"
        netloc = host + (f":{p.port}" if p.port else "")
        return urllib.parse.urlunsplit((p.scheme, netloc, p.path, "", ""))
    except ValueError:
        return "<invalid-url>"


def _origin(url):
    p = urllib.parse.urlsplit(url)
    port = p.port or {"http": 80, "https": 443}.get(p.scheme)
    return (p.scheme, (p.hostname or "").lower(), port)


def _scrub(text, secrets):
    for s in secrets:
        if s:
            text = "***".join(text.split(s))
    return text


def looks_like_html(body, content_type=""):
    """回應像 HTML 頁面(含 CAPTCHA)而不是 feed/JSON。以內容為準,不只看 Content-Type。"""
    head = body[:2048].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if head[:1] in (b"{", b"["):
        return False
    html_at = min((i for i in (head.find(b"<!doctype html"), head.find(b"<html")) if i >= 0), default=-1)
    feed_at = min((i for i in (head.find(b"<rss"), head.find(b"<feed"), head.find(b"<rdf:rdf")) if i >= 0),
                  default=-1)
    if html_at >= 0:
        return feed_at < 0 or html_at < feed_at
    return False


def _open_once(url, headers, timeout, max_bytes, strip_names):
    """單次抓取(手動追蹤重新導向以便控制認證標頭)。回傳 (status, headers, body, final_url)。

    經過的每一跳 `(網址, 連到的位址類別)` 放在回傳標頭的 `hops`;失敗時放在拋出的例外的 `hops`(M4 第 42 張)。"""
    hops = []
    try:
        status, headers, body, final = _follow(url, headers, timeout, max_bytes, strip_names, hops)
    except Exception as exc:
        exc.hops = hops
        raise
    headers.hops = hops
    return status, headers, body, final


def _peer_class(conn):
    """這條連線實際連到的位址的類別;拿不到(還沒連上)時是 `None`。"""
    try:
        return address_class(conn.sock.getpeername()[0])
    except (AttributeError, OSError, IndexError):
        return None


def _follow(url, headers, timeout, max_bytes, strip_names, hops):
    current = url
    sent = dict(headers)
    for _ in range(MAX_REDIRECTS + 1):
        hops.append((current, None))          # 先記這一跳:被拒絕(協定不支援)或連不上時,也看得到被導向哪裡
        p = urllib.parse.urlsplit(current)
        if p.scheme not in ("http", "https") or not p.hostname:
            raise FetchError("redirect", f"不支援的網址:{safe_url(current)}")
        cls = http.client.HTTPSConnection if p.scheme == "https" else http.client.HTTPConnection
        conn = cls(p.hostname, p.port, timeout=timeout)
        try:
            target = (p.path or "/") + (f"?{p.query}" if p.query else "")
            conn.request("GET", target, headers=sent)
            hops[-1] = (current, _peer_class(conn))
            resp = conn.getresponse()
            if resp.status in (301, 302, 303, 307, 308) and resp.getheader("Location"):
                nxt = urllib.parse.urljoin(current, resp.getheader("Location"))
                if _origin(nxt) != _origin(current):
                    sent = {k: v for k, v in sent.items() if k.lower() not in strip_names}
                current = nxt
                continue
            if resp.status >= 400:
                raise FetchError("http", f"HTTP {resp.status}:{safe_url(current)}", status=resp.status)
            clen = resp.getheader("Content-Length")
            if clen and clen.isdigit() and int(clen) > max_bytes:
                raise FetchError("too_large", f"回應超過上限 {max_bytes} 位元組:{safe_url(current)}")
            chunks, total = [], 0
            while True:
                chunk = resp.read(min(_CHUNK, max_bytes + 1 - total))
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise FetchError("too_large", f"回應超過上限 {max_bytes} 位元組:{safe_url(current)}")
                chunks.append(chunk)
            headers = _Headers(resp.getheaders())
            headers.cookie_names = [c.split("=", 1)[0].strip() for c in (resp.msg.get_all("Set-Cookie") or [])]
            return resp.status, headers, b"".join(chunks), current
        finally:
            conn.close()
    raise FetchError("redirect", f"重新導向超過 {MAX_REDIRECTS} 次:{safe_url(url)}")


def _fetch_subprocess(url, headers, auth, timeout, max_bytes, runner=subprocess.Popen):
    """最後備援:外部 `curl`。標頭(含金鑰)走標準輸入設定檔,不上命令列。"""
    def esc(s):
        return s.translate(_CURL_ESCAPE)
    lines = [f'url = "{esc(url)}"']
    for k, v in {**headers, **auth}.items():
        lines.append(f'header = "{esc(k)}: {esc(v)}"')
    argv = ["curl", "--silent", "--show-error", "--max-time", str(int(timeout)),
            "--proto", "=http,https", "--write-out", "%{http_code}", "--config", "-"]
    if not auth:                       # curl 會把自訂標頭帶到別的來源,所以帶認證時不追蹤重新導向
        argv += ["--location", "--max-redirs", str(MAX_REDIRECTS), "--proto-redir", "=http,https"]
    try:
        # 不繼承來源金鑰(M4 第 20 張):收集步驟的環境裡有它們,curl 用不到;本次要送的認證已經在上面的標準輸入設定檔裡
        env = {k: v for k, v in os.environ.items() if k not in SOURCE_KEY_ENVS}
        proc = runner(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    except OSError:
        raise FetchError("network", "外部子程序備援不可用") from None
    try:
        proc.stdin.write("\n".join(lines).encode("utf-8"))
        proc.stdin.close()
        data = proc.stdout.read(max_bytes + 4)
        if len(data) > max_bytes + 3:
            proc.kill()
            raise FetchError("too_large", f"回應超過上限 {max_bytes} 位元組:{safe_url(url)}")
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise FetchError("timeout", f"外部子程序逾時:{safe_url(url)}") from None
    finally:
        for stream in (proc.stdout, proc.stderr):
            try:
                stream.close()
            except Exception:  # noqa: BLE001
                pass
    if proc.returncode != 0:
        kind = "timeout" if proc.returncode == 28 else "network"
        raise FetchError(kind, f"外部子程序失敗(代碼 {proc.returncode}):{safe_url(url)}")
    code = data[-3:].decode("ascii", "replace")
    status = int(code) if code.isdigit() else 0
    body = data[:-3]
    if status >= 400 or status == 0:
        raise FetchError("http", f"HTTP {status}:{safe_url(url)}", status=status)
    return status, {}, body, url


_CURL_ESCAPE = str.maketrans({"\\": "\\\\", '"': '\\"', "\n": " ", "\r": " "})
_TRANSIENT_STATUS = {429, 500, 502, 503, 504}


def _is_transient(err):
    return err.kind in ("timeout", "network") or (err.kind == "http" and err.status in _TRANSIENT_STATUS)


def _translate(exc, url):
    if isinstance(exc, TimeoutError):
        return FetchError("timeout", f"逾時:{safe_url(url)}")
    return FetchError("network", f"連線失敗({type(exc).__name__}):{safe_url(url)}")


def fetch(url, *, headers=None, auth_headers=None, timeout=DEFAULT_TIMEOUT, retries=2, backoff=0.5,
          max_bytes=MAX_RESPONSE_BYTES, expect=None, browser_retry=True, subprocess_fallback=False,
          sleep=time.sleep, subprocess_runner=subprocess.Popen, time_left=None, monotonic=time.monotonic):
    """抓取 `url`,成功回傳 `Response`,失敗拋 `FetchError`(`kind` 說明原因)。

    `time_left`(可選)是回傳剩餘秒數的函式(來源的時間預算;M3 第 03 張)。給了就在**每次嘗試前**檢查:
    剩餘 ≤ 0 不再連線,拋 kind="budget";否則該次逾時不超過剩餘時間(但不低於 `MIN_TIMEOUT`,也不高於呼叫端給的 `timeout`),
    退避的等待也不超過剩餘。沒給時行為不變。
    這是「嘗試之間」的檢查,不是牆上時鐘的硬上限:逾時是每次 socket 操作的逾時,慢慢滴資料或一連串重新導向的單次嘗試仍可超過。

    `expect` 為 "feed" 或 "json" 時,拿到 HTML 頁面視為失敗(kind="html")。
    每次回 HTML 的嘗試留一份指紋(`html_fingerprint`;`monotonic` 計單次耗時),失敗時在 `FetchError.html_seen`、
    換標頭成功時在 `Response.html_seen`(M4 第 17 張)。
    `auth_headers` 只會送給原始來源;跨來源重新導向時移除。
    """
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise FetchError("config", f"不支援的網址協定:{safe_url(url)}")
    auth = dict(auth_headers or {})
    for k, v in {**(headers or {}), **auth}.items():   # 不合法標頭不得進到底層(其例外訊息會帶出原值)
        if any(c in f"{k}{v}" for c in "\r\n\0"):
            raise FetchError("config", "標頭名稱或值含不合法字元")
    secrets = [v for v in auth.values() if v] + [
        v.split(" ", 1)[-1] for v in auth.values() if v and " " in v]
    strip_names = frozenset(k.lower() for k in auth) | {"authorization", "cookie"}
    base = {**DEFAULT_HEADERS, **(headers or {})}
    strategies = [("default", base)]
    if browser_retry:
        strategies.append(("browser", {**base, **BROWSER_HEADERS}))
    if subprocess_fallback:
        strategies.append(("subprocess", {**base, **BROWSER_HEADERS}))

    last, attempts, notes, seen, routes = None, 0, [], [], []

    def went(hops):
        try:
            mark = route_mark(via, hops)
        except Exception:  # noqa: BLE001 —— 去向只是診斷紀錄,記不下來不得讓抓取失敗
            log.debug("route mark failed for %s", safe_url(url))
            return
        if mark and mark not in routes:
            routes.append(mark)

    for via, hdrs in strategies:
        for n in range(retries + 1):
            if time_left is not None:
                left = time_left()
                if left <= 0:
                    raise FetchError("budget", f"這次抓取的時間額度用盡,停止抓取:{safe_url(url)}"
                                     + (f"(最後一次失敗:{last})" if last else ""), html_seen=seen, routes=routes)
                attempt_timeout = min(timeout, max(MIN_TIMEOUT, left))    # 呼叫端要的更短逾時照舊
            else:
                attempt_timeout = timeout
            attempts += 1
            log.debug("fetch %s via=%s try=%d", safe_url(url), via, n + 1)
            started = monotonic()
            try:
                if via == "subprocess":
                    status, rh, body, final = _fetch_subprocess(url, hdrs, auth, attempt_timeout, max_bytes,
                                                                subprocess_runner)
                else:
                    status, rh, body, final = _open_once(url, {**hdrs, **auth}, attempt_timeout, max_bytes, strip_names)
                    went(getattr(rh, "hops", ()))
                if expect in ("feed", "json") and looks_like_html(body, rh.get("Content-Type", "")):
                    mark = html_fingerprint(url, via, status, rh, body, round((monotonic() - started) * 1000))
                    seen.append({**mark, "title": _scrub(mark["title"], secrets)})
                    raise FetchError("html", f"預期 {expect} 卻收到 HTML 頁面:{safe_url(url)}", status)
                if via != "default":
                    notes.append(f"改用{ '瀏覽器標頭' if via == 'browser' else '外部子程序' }備援")
                return Response(safe_url(final), status, rh, body, via, attempts, notes, html_seen=list(seen),
                                routes=list(routes))
            except FetchError as err:
                went(getattr(err, "hops", ()))
                last = err
            except (OSError, http.client.HTTPException) as exc:
                went(getattr(exc, "hops", ()))
                last = _translate(exc, url)
            except ValueError as exc:               # 例外文字可能含金鑰,一律不轉述
                went(getattr(exc, "hops", ()))
                last = FetchError("config", f"請求參數不合法:{safe_url(url)}")
            last = FetchError(last.kind, _scrub(str(last), secrets), last.status, html_seen=seen, routes=routes)
            log.debug("fetch failed kind=%s: %s", last.kind, last)
            if last.kind in ("too_large", "config", "redirect"):
                raise last
            if _is_transient(last) and n < retries:
                wait = backoff * (2 ** n)
                sleep(wait if time_left is None else min(wait, max(time_left(), 0)))
                continue
            break
    raise last
