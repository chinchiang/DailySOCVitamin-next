"""`pages-artifact` 發布器:產出給 `actions/upload-pages-artifact` 上傳的暫存目錄。

為什麼要暫存目錄:上傳動作本身看不到「守門通過的是哪一份」。這裡把守門讀過的檔案逐檔複製到
一個全新的目錄,並留下逐檔雜湊清單;上傳前再用 `verify` 核對一次,不同就不上傳(AC-G10)。
暫存目錄恰等於守門通過的樹,所以部署包只含發布樹(R-1、INV-51)。

命令列(工作流程使用):
  python3 -m publisher stage  --docs docs --out DIR --manifest FILE [--require-latest-json] [--github-output FILE]
  python3 -m publisher verify --dir DIR --manifest FILE
  python3 -m publisher await-live --url HTTPS網址 --expected GENERATED_AT [--timeout 600] [--interval 15] [--github-output FILE]
結束碼: 0 成功;1 守門或核對失敗(不得上傳、不得部署);2 用法錯誤。
`await-live` 逾時只警示、結束碼仍為 0(AC-G12)。
"""
import argparse
import json
import os
import shutil
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from publisher import GatedTree, GateFailed, Publisher, PublishError, TreeChanged, publish
from publisher.tree import diff_trees, hash_tree, safe_path

LATEST_PATH = "data/latest.json"
LIVE_TIMEOUT_SEC = 600      # 最多等 10 分鐘(SPEC §7.4、AC-G12)
LIVE_INTERVAL_SEC = 15
MAX_LIVE_BYTES = 10 * 1024 * 1024


class PagesArtifactPublisher(Publisher):
    name = "pages-artifact"

    def deliver(self, gated: GatedTree, out_dir: Path) -> None:
        out_dir = Path(out_dir)
        if out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):
            raise PublishError(f"暫存目錄必須不存在或為空:{safe_path(str(out_dir))}")
        created = not out_dir.exists()
        out_dir.mkdir(parents=True, exist_ok=True)
        try:
            for rel in gated.files:
                dst = out_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(gated.root / rel, dst)
            problems = diff_trees(gated.files, hash_tree(out_dir))
            if any(problems.values()):
                raise PublishError("暫存目錄與守門通過的樹不一致")
        except BaseException:
            # 不留半成品:出錯就清掉我們放進去的東西,下一輪從頭完整重做(INV-54)
            if created:
                shutil.rmtree(out_dir, ignore_errors=True)
            else:
                for child in out_dir.iterdir():
                    shutil.rmtree(child, ignore_errors=True) if child.is_dir() else child.unlink()
            raise


def verify_dir(directory, expected: dict):
    """核對目錄內容逐檔等於清單;回傳 diff_trees 的結果(三個清單皆空即相同)。"""
    return diff_trees(expected, hash_tree(directory))


# ── 部署後核對(SPEC §10.1 檢查 5、AC-G12) ───────────────────────────────────
def _fetch_generated_at(url: str):
    """取公開站台的 latest.json,回傳 generatedAt;任何失敗回傳 None(視為尚未就緒)。"""
    sep = "&" if "?" in url else "?"
    req = urllib.request.Request(f"{url}{sep}cb={int(time.time())}", headers={
        "Cache-Control": "no-cache", "Pragma": "no-cache", "User-Agent": "DailySOCVitamin-publisher/1"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read(MAX_LIVE_BYTES + 1)[:MAX_LIVE_BYTES].decode("utf-8"))
    except (OSError, ValueError):
        return None
    value = data.get("generatedAt") if isinstance(data, dict) else None
    return value if isinstance(value, str) else None


def await_live(url: str, expected: str, *, timeout=LIVE_TIMEOUT_SEC, interval=LIVE_INTERVAL_SEC,
               fetch=None, sleep=None, clock=None) -> bool:
    """輪詢直到公開站台 latest.json 的 generatedAt 等於 expected;逾時回傳 False。

    fetch、sleep、clock 可注入(測試用);預設在呼叫時才解析,所以測試也能替換模組層級的函式。
    """
    fetch = fetch or _fetch_generated_at
    sleep = sleep or time.sleep
    clock = clock or time.monotonic
    if urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("部署後核對只接受 https 網址")
    if not expected:
        raise ValueError("缺少預期的 generatedAt")
    deadline = clock() + timeout
    while True:
        if fetch(url) == expected:
            return True
        if clock() + interval > deadline:
            return False
        sleep(interval)


# ── 命令列 ───────────────────────────────────────────────────────────────────
def _read_generated_at(directory: Path):
    try:
        data = json.loads((directory / LATEST_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    value = data.get("generatedAt") if isinstance(data, dict) else None
    return value if isinstance(value, str) and value else None


def _cmd_stage(args) -> int:
    out, manifest = Path(args.out), Path(args.manifest)
    if out.resolve().is_relative_to(Path(args.docs).resolve()):
        print("暫存目錄不得在發布樹之內", file=sys.stderr)
        return 2
    if manifest.resolve().is_relative_to(out.resolve()):
        print("清單檔不得放在暫存目錄之內(否則會被部署)", file=sys.stderr)
        return 2
    try:
        result = publish(args.docs, out)
    except GateFailed as exc:
        for f in exc.findings:
            print(f)
        print(f"公開守門失敗:{len(exc.findings)} 項(不得上傳、不得部署)", file=sys.stderr)
        return 1
    except (TreeChanged, PublishError) as exc:
        print(f"發布失敗:{exc}", file=sys.stderr)
        return 1
    generated_at = _read_generated_at(out)
    if args.require_latest_json and generated_at is None:
        shutil.rmtree(out, ignore_errors=True)
        print(f"發布樹缺少有效的 {LATEST_PATH}(需含字串 generatedAt)", file=sys.stderr)
        return 1
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(result.files, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"已暫存 {len(result.files)} 個檔案到暫存目錄(發布器 {result.publisher})")
    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as fh:
            fh.write(f"generated_at={generated_at or ''}\n")
    return 0


def _cmd_verify(args) -> int:
    try:
        expected = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
        assert isinstance(expected, dict)
    except (OSError, ValueError, AssertionError):
        print("清單檔無法讀取", file=sys.stderr)
        return 1
    actual = hash_tree(args.dir)
    for path, digest in actual.items():                    # 上傳前列出內容(AC-G10)
        print(f"{digest[:12]:<12}  {safe_path(path)}")
    problems = diff_trees(expected, actual)
    if any(problems.values()):
        for kind, label in (("missing", "缺少"), ("extra", "多出"), ("changed", "內容不同")):
            for p in problems[kind]:
                print(f"{label}:{safe_path(p)}")
        print("部署包與守門通過的樹不一致(不得上傳)", file=sys.stderr)
        return 1
    print(f"部署包內容與守門通過的樹逐檔相同({len(actual)} 個檔案)")
    return 0


def _cmd_await_live(args) -> int:
    try:
        ok = await_live(args.url, args.expected, timeout=args.timeout, interval=args.interval)
    except ValueError as exc:
        print(f"用法錯誤:{exc}", file=sys.stderr)
        return 2
    if ok:
        print("部署後核對通過:公開站台的 generatedAt 等於剛部署者")
    else:
        print(f"::warning title=部署後核對逾時::公開站台的 generatedAt 在 {args.timeout} 秒內未等於剛部署者"
              "(只警示,不使 job 失敗)")
    if args.github_output:                 # 給 alert job 開 data-quality 單(M3 第 11 張);結束碼照舊是 0(AC-G12)
        with open(args.github_output, "a", encoding="utf-8") as fh:
            fh.write(f"live={'matched' if ok else 'timeout'}\n")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python3 -m publisher")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("stage")
    s.add_argument("--docs", default="docs")
    s.add_argument("--out", required=True)
    s.add_argument("--manifest", required=True)
    s.add_argument("--require-latest-json", action="store_true")
    s.add_argument("--github-output")
    s.set_defaults(fn=_cmd_stage)
    v = sub.add_parser("verify")
    v.add_argument("--dir", required=True)
    v.add_argument("--manifest", required=True)
    v.set_defaults(fn=_cmd_verify)
    a = sub.add_parser("await-live")
    a.add_argument("--url", required=True)
    a.add_argument("--expected", required=True)
    a.add_argument("--timeout", type=int, default=LIVE_TIMEOUT_SEC)
    a.add_argument("--interval", type=int, default=LIVE_INTERVAL_SEC)
    a.add_argument("--github-output")
    a.set_defaults(fn=_cmd_await_live)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
