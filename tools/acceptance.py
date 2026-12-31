"""部署後比對公開內容與已守門的版本。證據僅含統計與技術欄位，不存網頁原文。"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
import sys
from urllib.parse import urlsplit

from collector import data_quality, statistics_check
from publisher.pages_artifact import MAX_LIVE_BYTES, LIVE_INTERVAL_SEC

FILES = ("index.html", "app.js", "style.css", "data/latest.json", "data/history.json", "data/run-status.json")
STATUS = {"ok": "ok", "error": "err", "derived": "der", "unconfigured": "unc"}


def inspect(expected, read, stamp):
    errors, hashes, data = [], {}, {}
    for name in FILES:
        try:
            body = read(name)
            hashes[name] = hashlib.sha256(body).hexdigest()
            if hashes[name] != expected.get(name):
                errors.append(name)
            elif name.endswith(".json"):
                data[name] = json.loads(body)
        except (OSError, ValueError, KeyError):
            errors.append(name)
    result = {"errors": errors, "hashes": hashes, "generatedAt": stamp}
    if errors:
        return result
    latest, hist, status = (data[k] for k in FILES[3:])
    if latest["generatedAt"] != stamp:
        errors.append("generatedAt")
    errors.extend(statistics_check.violations(latest, hist, status))
    sources = {h["key"]: {k: h[k] for k in ("status", "raw", "items", "staleDays", "lastData", "http")}
               for h in latest["health"]}
    if not sources or len(sources) != len(latest["health"]):
        errors.append("health")
    result.update(cards=len(latest["items"]), kpis=latest["kpis"], sources=sources,
                  quality=data_quality.problems(latest, status),
                  team82Cards=sum(i["sourceKey"] == "research_team82" for i in latest["items"]))
    return result


class Rendered(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.kpis, self.ot, self.sources = [], [], []
        self.in_kpis = self.number = False
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        classes = attr.get("class", "").split()
        if tag == "section" and "kpis" in classes:
            self.in_kpis = True
        if tag == "strong" and self.in_kpis:
            self.number = True
        if tag == "article" and "card" in classes:
            self.ot.append(attr.get("data-id", ""))
        if tag == "td" and "status" in classes:
            self.sources.extend(c for c in classes if c != "status")

    def handle_endtag(self, tag):
        if tag == "section":
            self.in_kpis = False
        if tag == "strong":
            self.number = False

    def handle_data(self, text):
        if self.number:
            self.kpis.append(int(text))


def render_errors(pages, expected):
    errors = []
    if Rendered(pages["overview"]).kpis != expected["kpis"]:
        errors.append("overview")
    if 'class="ot-list"' not in pages["ot"] or sorted(Rendered(pages["ot"]).ot) != sorted(expected["ot"]):
        errors.append("ot")
    if Rendered(pages["sources"]).sources != expected["sources"]:
        errors.append("sources")
    return errors


def render(url):
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if not chrome:
        raise RuntimeError("Chrome unavailable")
    with tempfile.TemporaryDirectory() as profile:
        return subprocess.check_output(
            [chrome, "--headless", "--user-data-dir=" + profile, "--no-first-run",
             "--virtual-time-budget=10000", "--dump-dom", url], timeout=35,
            stderr=subprocess.DEVNULL, text=True)


def verify(base, manifest, stamp, *, fetch, browser):
    bodies = {}

    def read(name):
        bodies[name] = fetch(base + name)
        return bodies[name]

    result = inspect(manifest, read, stamp)
    if result["errors"]:
        return result
    latest = json.loads(bodies["data/latest.json"])
    keys = ["ransomLeak", "unverified", *(g["kpiKey"] for g in latest["watchlistMeta"])]
    expected = dict(kpis=[latest["kpis"][k] for k in keys],
                    ot=[i["id"] for i in latest["items"] if "ot" in i["tags"]],
                    sources=["stale" if h["status"] == "ok" and h["staleDays"] else STATUS[h["status"]]
                             for h in latest["health"]])
    pages = {route: browser(base + "#" + route) for route in ("overview", "ot", "sources")}
    result["errors"].extend(render_errors(pages, expected))
    result["rendered"] = {route: route not in result["errors"] for route in pages}
    return result


def download(url):
    req = urllib.request.Request(url + "?cb=" + str(time.time_ns()), headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=15) as response:
        body = response.read(MAX_LIVE_BYTES + 1)
    if len(body) > MAX_LIVE_BYTES:
        raise ValueError("response too large")
    return body


def main():
    env = os.environ
    base = env["PAGE_URL"].rstrip("/") + "/"
    report = {"errors": ["timeout"]}
    if env.get("LIVE") == "matched":
        for attempt in range(2):
            try:
                if urlsplit(base).scheme != "https":
                    raise ValueError("HTTPS required")
                report = verify(base, json.loads(env["MANIFEST"]), env["EXPECTED_GENERATED_AT"],
                                fetch=download, browser=render)
            except Exception as exc:
                report = {"errors": [type(exc).__name__]}
            if not report["errors"] or attempt:
                break
            time.sleep(LIVE_INTERVAL_SEC)
    report.update(checkedAt=datetime.now(timezone.utc).isoformat(), run=env["GITHUB_RUN_ID"],
                  revision=env["DEPLOY_REVISION"], expected=env["EXPECTED_GENERATED_AT"])
    failed = report["errors"]
    state = "未通過" if failed else "有資料品質告警" if report["quality"] else "通過"
    report["result"] = state
    print(json.dumps(report, ensure_ascii=False, indent=2))
    # 既有逾時由 deploy-quality 處理，來源告警由 watchdog 另管。
    return int(bool(failed) and env.get("LIVE") == "matched")


def summary(report):
    sources = len(report["sources"]) if "sources" in report else "—"
    issues = len(report["quality"]) if "quality" in report else "—"
    print(f"## 正式站驗收　{report['result']}")
    print(f"版本 `{report['revision']}`，資料時間 `{report['expected']}`\n")
    print(f"卡片 {report.get('cards', '—')}，Team82 {report.get('team82Cards', '—')}，"
          f"來源 {sources}，品質告警 {issues}")
    if report["errors"]:
        print("\n核對異常 " + ", ".join(report["errors"]))


if __name__ == "__main__":
    if sys.argv[1:] == ["--summary"]:
        summary(json.load(sys.stdin))
    else:
        raise SystemExit(main())
