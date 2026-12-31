"""月封存(SPEC §5.1、§5.2 `firstSeen`/`lastSeen`、§7.2;INV-24、INV-27;只用標準函式庫)。

本模組只做不碰檔案的合併與計算;讀寫檔在主流程,寫出一律經 `write_gate`。
各月以 `{"YYYY-MM": {id: 紀錄}}` 表示(檔案內容是 `{"items": {id: 紀錄}}`)。
"""
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from collector import dates, pii, public_gate, rules_table as rt

RETENTION_DAYS = rt.PARAMS["eventRetentionDays"]   # §5.1:月封存的項目保留 120 天
ARCHIVE_DIR = "data/archive"                       # 相對於 docs/
INDEX_PATH = f"{ARCHIVE_DIR}/index.json"           # 相對於 docs/
MONTH_WARN_BYTES = rt.PARAMS["archiveMonthWarnBytes"]   # §14:單一月檔超過這個位元組數就警示(M4 第 44 張)
NOT_ARCHIVED = ("isNew",)                          # §6.9:每輪的流量旗標,只用於主儀表板(同舊系統封存)
_MONTH_FILE = re.compile(rf"({public_gate.MONTH_PATTERN})\.json", re.ASCII)   # 樣式與公開守門同源;索引檔不算


@dataclass(frozen=True)
class Loaded:
    """`read_months()` 的結果:`months` 是讀得到的各月 `{id: 紀錄}`;`unreadable` 是損毀、本輪不改寫的月份;
    `warnings` 是公開警示(只含月份與例外型別,不含內容)。"""
    months: dict
    unreadable: set
    warnings: list


def _clean_record(rec):
    """讀回的一筆紀錄整理成 `merge()` 能直接用的形狀(§5.2:型別錯誤視為缺值,不中止整輪)。

    `firstSeen` 不是字串時改用 `lastSeen`,兩者都沒有就設為 None(合併時以本輪時間補上);`corroboration` 不是 ≥ 1 的
    整數(含 bool)時當成 1(§5.2 的預設值,不猜字串裡的數字);`sources` 只留字典元素,不是清單時當成空清單。"""
    out = dict(rec)
    out["firstSeen"] = next((v for v in (rec.get("firstSeen"), rec.get("lastSeen")) if isinstance(v, str)), None)
    corr = rec.get("corroboration")
    out["corroboration"] = corr if type(corr) is int and corr >= 1 else 1
    sources = rec.get("sources")
    out["sources"] = [s for s in sources if isinstance(s, dict)] if isinstance(sources, list) else []
    return out


def read_months(docs):
    """讀 `docs/data/archive/` 下的各月封存(舊系統格式相容:`{"items": {id: 紀錄}}`)。

    損毀的月份(不是 JSON、頂層或 `items` 不是字典)記進 `unreadable` 並回一條警示,其他月份照常讀;
    單筆紀錄不是字典、或字典鍵與紀錄的 `id` 不符時捨棄該筆,每月一條警示記筆數;
    整輪不中止(決議 D3:SPEC §5「損毀即中止」只針對歷史檔)。損毀的月份留待人工修復,以空殼覆寫會清掉整月。"""
    months, unreadable, warnings = {}, set(), []
    folder = Path(docs) / ARCHIVE_DIR
    for path in sorted(folder.iterdir()) if folder.is_dir() else ():
        match = _MONTH_FILE.fullmatch(path.name)
        if not match:
            continue
        month = match.group(1)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("items"), dict):
                raise TypeError("items 不是 {id: 紀錄} 字典")
        except (OSError, ValueError, TypeError, RecursionError) as exc:    # 含讀取錯誤與巢狀過深(M3 第 05 張)
            unreadable.add(month)
            warnings.append(f"封存 {month} 無法讀取({type(exc).__name__}),本輪不改寫該月")
            continue
        records = {key: _clean_record(rec) for key, rec in data["items"].items()
                   if isinstance(rec, dict) and rec.get("id") == key}
        if len(records) < len(data["items"]):
            warnings.append(f"封存 {month} 有 {len(data['items']) - len(records)} 筆紀錄格式錯誤(不是物件或鍵與 id 不符),"
                            "已略過;該月改寫時這些紀錄會被移除")
        months[month] = records
    return Loaded(months, unreadable, warnings)


def unclean_months(stored):
    """讀回的封存裡,哪些月份要重寫才會乾淨(§10.3、§7.1 第 2 步;AC-P02;M2 第 15 張)。

    回傳 `(月份集合, 清不了的筆數)`:以寫檔出口的同一套規則(`pii.mask_item`)試遮每筆紀錄,結果與現有內容不同的月份就要重寫。
    規則升級前寫下、或自舊系統帶來的紀錄,所在月份本輪未必有項目進來;呼叫端把這些月份一併寫出,否則舊內容會留到保留天數到期。
    本函式只判斷、不回傳遮蔽後的內容:遮蔽仍只發生在寫檔出口(決議 N-7)。遮蔽具冪等性,已經乾淨的月份不在集合裡、不重寫。
    試遮失敗(拋例外)的紀錄所在月份也算:寫出時由寫檔出口丟棄並計數(AC-G09),不會留在檔案裡。"""
    months, failed = set(), 0
    for month, recs in stored.months.items():
        for rec in recs.values():
            try:
                clean = pii.mask_item(rec) == rec
            except Exception:  # noqa: BLE001  任何失敗都交給寫檔出口丟棄,不得留下未遮蔽的版本
                clean, failed = False, failed + 1
            if not clean:
                months.add(month)
    return months, failed


@dataclass(frozen=True)
class Merged:
    """`months` 是合併後的各月;`dirty` 是本輪有項目進來、需要改寫的月份。"""
    months: dict
    dirty: set


def _stamp(now):
    """本輪時間的字串形式,與 `latest.json` 的 `generatedAt` 相同(臺北時區、到秒)。"""
    return dates.to_taipei(now).isoformat(timespec="seconds")


def _month_of(item):
    return dates.to_taipei(dates.parse_date(item["date"])).strftime("%Y-%m")


def _merge_sources(old, new):
    """來源清單合併:以網址去重(每個收集程式產生的來源都帶網址),保留先出現者與原順序。"""
    out, seen = [], set()
    for src in list(old or []) + list(new or []):
        key = src.get("url")
        if key not in seen:
            seen.add(key)
            out.append(src)
    return out


def _earlier_date(old, new):
    old_dt = dates.parse_date(old) if isinstance(old, str) else None
    return old if old_dt is not None and old_dt < dates.parse_date(new) else new


def _seen(old, stamp, pick):
    """`firstSeen`/`lastSeen`:既有值與本輪時間依實際時刻取較早(`min`)或較晚(`max`);既有值無法解析時用本輪時間。"""
    try:
        return pick((old, stamp), key=lambda v: datetime.fromisoformat(v).timestamp())
    except (TypeError, ValueError):
        return stamp


def _merged(old, it, stamp):
    """同 id 的既有紀錄與本輪項目合併(§7.2、決議 D5):欄位以本輪為準,只有既有紀錄才有的欄位保留(同舊系統);
    `firstSeen` 取較早、`lastSeen` 取較晚(與本輪時間比)、
    `corroboration` 取歷史最大值、`sources` 合併、`mergedIds` 取聯集、`date` 取較早者(無日期項目的推定日期不往後漂)。"""
    out = {**old, **it, "date": _earlier_date(old.get("date"), it["date"]),
            "corroboration": max(old.get("corroboration") or 1, it.get("corroboration") or 1),
            "sources": _merge_sources(old.get("sources"), it.get("sources")),
            "firstSeen": _seen(old.get("firstSeen"), stamp, min), "lastSeen": _seen(old.get("lastSeen"), stamp, max)}
    merged_ids = [*(old.get("mergedIds") or []), *(it.get("mergedIds") or [])]
    if merged_ids:                                      # 去重併入的 id 隔輪仍要找得到(§6.10;M2 第 12 張決議 E5④)
        out["mergedIds"] = list(dict.fromkeys(merged_ids))
    return out


def _first_seen_key(rec):
    try:
        return datetime.fromisoformat(rec.get("firstSeen")).timestamp()
    except (TypeError, ValueError):
        return float("inf")                              # 沒有首見時間的排在後面


def combine(a, b):
    """同一宣稱的兩筆封存紀錄合併成一筆(宣稱 id 遷移;M2 第 13 張決議 Q2)。規則比照 `_merged`:
    `corroboration` 取最大、`sources` 合併、`firstSeen` 取早、`lastSeen` 取晚、`date` 取早、`mergedIds` 取聯集;
    其餘欄位以首見較早的那筆為準(判定欄位之後由 §7.2 封存重判依合併後的佐證重算)。"""
    first, second = sorted((a, b), key=_first_seen_key)
    out = {**first, "corroboration": max(first.get("corroboration") or 1, second.get("corroboration") or 1),
           "sources": _merge_sources(first.get("sources"), second.get("sources"))}
    for key, pick in (("firstSeen", min), ("lastSeen", max)):
        mine, theirs = first.get(key), second.get(key)
        if isinstance(mine, str) and isinstance(theirs, str):
            out[key] = _seen(mine, theirs, pick)        # 解析不了時取另一筆的值
        elif isinstance(theirs, str):
            out[key] = theirs
    if isinstance(first.get("date"), str) and isinstance(second.get("date"), str):
        out["date"] = _earlier_date(first["date"], second["date"])
    merged_ids = [*(first.get("mergedIds") or []), *(second.get("mergedIds") or [])]
    if merged_ids:
        out["mergedIds"] = list(dict.fromkeys(merged_ids))
    return out


def _home_months(months):
    """`{月份: {id: 紀錄}}` → `{id: 月份}`。同 id 在多個月份時取最早月份(INV-27):`merge()` 把已封存的 id
    併進這個月份,所以這裡的紀錄也是最後判定。`merge()` 與 `last_judgements()` 共用這條規則。"""
    return {iid: m for m in sorted(months, reverse=True) for iid in months[m]}


def last_judgements(stored):
    """`read_months()` 的結果 → `{id: 紀錄}`,升降級與 `isNew` 的比較基準(§6.9「封存的最後判定」)。"""
    return {iid: stored.months[m][iid] for iid, m in _home_months(stored.months).items()}


def month_path(month):
    """某月封存相對於 `docs/` 的 POSIX 路徑(寫檔出口與刪檔出口都吃這個形式)。"""
    return f"{ARCHIVE_DIR}/{month}.json"


def merge(stored, items, now):
    """把本輪完整清單併入各月封存。已封存的 id 留在原月份,不依本輪日期換月(INV-27:無日期項目每輪被蓋上當下
    時間,不得因此重複進入多個月份);沒封存過的依項目日期(臺北時區)歸月。

    `stored` 是 `read_months()` 的結果;其中 `unreadable` 是讀不了的月份:歸到這些月份的項目本輪暫不封存,也不以空殼覆寫(決議 D3)。
    損毀月份裡原有的 id 查不到原月份,本輪會依日期歸月;日期落在其他月份時,修復後兩月會各有一筆(同舊系統,修復屬人工)。"""
    stamp = _stamp(now)
    out = {m: dict(recs) for m, recs in stored.months.items()}
    home = _home_months(out)
    dirty = set()
    for it in items:
        it = {k: v for k, v in it.items() if k not in NOT_ARCHIVED}
        month = home.get(it["id"]) or _month_of(it)
        if month in stored.unreadable:
            continue
        recs = out.setdefault(month, {})
        old = recs.get(it["id"])
        recs[it["id"]] = _merged(old, it, stamp) if old else {**it, "firstSeen": stamp, "lastSeen": stamp}
        dirty.add(month)
    return Merged(out, dirty)


def _month_end(month):
    """該月結束的時刻(下個月第一天 00:00,臺北時區)。"""
    year, mon = map(int, month.split("-"))
    year, mon = (year + 1, 1) if mon == 12 else (year, mon + 1)
    return datetime(year, mon, 1, tzinfo=dates.TAIPEI)


def expired_months(months, now):
    """超過保留天數、整個檔要刪掉的月份(由舊到新)。整個月都早於 `now − RETENTION_DAYS` 才算(決議 D2),
    保留期內的項目不會因為同月有更舊的項目而被刪。"""
    cutoff = now - timedelta(days=RETENTION_DAYS)
    return sorted(m for m in months if _month_end(m) <= cutoff)


def build_index(months, now):
    """`archive/index.json` 的內容(§7.2):`{months:[{month,count}], updatedAt}`,月份由舊到新。"""
    return {"months": [{"month": m, "count": len(months[m])} for m in sorted(months)], "updatedAt": _stamp(now)}


def month_sizes(docs, months):
    """`docs/data/archive/` 下每個月檔的筆數與位元組(M4 第 44 張;只量、不改):`[{month, count, bytes}]`,月份由舊到新。

    `bytes` 是磁碟上檔案的大小,所以本輪沒有重寫的月份也量得到;`count` 取自 `months`(合併後各月的 `{id: 紀錄}`),
    檔案在、`months` 裡卻沒有的月份(讀不了、本輪不改寫的)記 `None`。只算月檔:索引檔、暫存檔與同名的目錄都不算。

    量測只供警示,不得讓整輪中止:目錄列不出來時回空清單,個別檔案量不到(被刪、權限、I/O 錯誤)就略過那一個。"""
    folder = Path(docs) / ARCHIVE_DIR
    try:
        paths = sorted(folder.iterdir()) if folder.is_dir() else ()
    except OSError:
        return []
    sizes = []
    for path in paths:
        match = _MONTH_FILE.fullmatch(path.name)
        try:
            if not match or not path.is_file():
                continue
            size = path.stat().st_size
        except OSError:
            continue
        month = match.group(1)
        sizes.append({"month": month, "count": len(months[month]) if month in months else None, "bytes": size})
    return sizes


def _megabytes(size):
    return f"{size / 1_000_000:.1f} MB"


def size_warnings(sizes, limit=None):
    """月檔的位元組**嚴格大於** `limit`(預設 `MONTH_WARN_BYTES`)時各回一句公開警示(§11:`archive-size:` 前綴由資料品質
    告警開單)。只含檔名、大小、門檻與筆數;不影響收集與發布。"""
    limit = MONTH_WARN_BYTES if limit is None else limit
    return [f"archive-size: {s['month']}.json {_megabytes(s['bytes'])},超過 {_megabytes(limit)}"
            + (f"({s['count']} 筆)" if s["count"] is not None else "")
            for s in sizes if s["bytes"] > limit]
