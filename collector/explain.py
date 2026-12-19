"""判定前的診斷:一則標題(與摘要、日期)實際會命中什麼(只用標準函式庫;唯讀,不寫檔、不連網)。

    python3 -m collector.explain "<標題>" [--summary "<摘要>"] [--date "<日期>"] [--json]

用途:寫測試預期值之前先查清楚,不憑印象(關鍵字清單、字詞邊界、時區換算都踩過)。印出:
  - 各關鍵字組(`watchlist.json` 的 keywords)是否命中與命中的字;`sector` 依群組列出
  - 監控名單命中的公司(標題＋摘要),以及受害公司(只認標題點名者,INV-12)
  - `news_relevant`(核心新聞的相關性過濾)、`is_marketing`(非情資內容)、`is_incident`
  - 日期:解析結果與原因(ok / empty / unparseable / future),UTC 與臺北時間;無時區者視為 UTC

本檔不屬判定層:它只呼叫判定函式並轉述結果。關鍵字組的「是否命中」取自 `Watchlist.kw_hit`;
「命中的字」是逐字套用同一字詞邊界規則的說明用清單。
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone

from collector import dates, judgment, news_rss
from collector.source_ledger import Ledger
from collector.watchlist import EN_WORD_END, EN_WORD_START, KEYWORD_KEYS, Watchlist


def _words(text, keywords):
    """逐字比對:ASCII 字以字詞邊界、不分大小寫;中日韓字以子字串(與 `Watchlist.kw_hit` 相同規則)。"""
    hits = []
    for k in keywords:
        if k.isascii():
            if re.search(EN_WORD_START + re.escape(k) + EN_WORD_END, text, re.I):
                hits.append(k)
        elif k in text:
            hits.append(k)
    return hits


def _keywords(text, watchlist):
    out = {}
    for key in KEYWORD_KEYS:
        if key == "sector":
            continue
        out[key] = {"hit": watchlist.kw_hit(text, key), "words": _words(text, watchlist.data["keywords"][key])}
    out["sector"] = {gid: _words(text, [*kws.get("en", []), *kws.get("zh", [])])
                     for gid, kws in watchlist.data["keywords"]["sector"].items()}
    return out


def _date(value, now):
    if value is None:
        return None
    dt, reason = dates.parse_date_detail(value, now=now)
    return {"input": value, "reason": reason,
            "utc": dates.to_iso(dt.astimezone(timezone.utc)) if dt else None,
            "taipei": dates.to_taipei(dt).isoformat() if dt else None}


def explain(title, summary="", date=None, *, watchlist=None, now=None):
    """回傳診斷資料(dict)。`now` 用來判斷「未來日期」。"""
    watchlist = watchlist or Watchlist.load()
    now = now or datetime.now(timezone.utc)
    text = f"{title} {summary}"
    ctx = judgment.JudgmentContext(watchlist, Ledger({}))
    item = judgment.judge_tags({"id": "explain", "title": title, "summary": summary, "assets": "", "tags": [],
                                "sourceKey": "explain", "date": now.isoformat()}, ctx)
    return {
        "title": title,
        "keywords": _keywords(text, watchlist),
        "companies": [{"id": c["id"], "zh": c.get("zh"), "en": c.get("en"), "sector": c.get("sector")}
                      for c in watchlist.match(text)],
        "victims": [c["id"] for c in judgment.victim_companies(item, ctx)],
        "news_relevant": judgment.news_relevant(text, watchlist, title=title),
        "is_marketing": news_rss.is_marketing(title),
        "is_incident": judgment.is_incident(item, ctx),
        "date": _date(date, now),
    }


def _render(info):
    lines = [f"標題:{info['title']}", "關鍵字組:"]
    for key, v in info["keywords"].items():
        if key == "sector":
            hit = {g: w for g, w in v.items() if w}
            lines.append(f"  sector    {', '.join(f'{g}={w}' for g, w in hit.items()) or '-'}")
        else:
            lines.append(f"  {key:<9} {'命中' if v['hit'] else '-   '} {v['words'] or ''}".rstrip())
    companies = ", ".join(f"{c['id']}({c['en']})" for c in info["companies"]) or "-"
    lines += [f"監控名單公司:{companies}", f"受害公司(只認標題):{', '.join(info['victims']) or '-'}",
              f"news_relevant:{info['news_relevant']}", f"is_marketing:{info['is_marketing']}",
              f"is_incident:{info['is_incident']}"]
    d = info["date"]
    if d:
        lines.append(f"日期:{d['input']!r} → {d['reason']};UTC {d['utc'] or '-'};臺北 {d['taipei'] or '-'}")
    return "\n".join(lines)


def main(argv=None, *, stdout=sys.stdout, now=None):
    p = argparse.ArgumentParser(description="印出一則標題實際的關鍵字命中、監控名單公司與相關性判定(唯讀)")
    p.add_argument("title")
    p.add_argument("--summary", default="")
    p.add_argument("--date")
    p.add_argument("--json", action="store_true", help="以 JSON 輸出")
    args = p.parse_args(argv)
    info = explain(args.title, args.summary, args.date, now=now)
    print(json.dumps(info, ensure_ascii=False, indent=2) if args.json else _render(info), file=stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
