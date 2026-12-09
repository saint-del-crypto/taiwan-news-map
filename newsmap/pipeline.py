"""主流程：抓取 → 轉換 → 與既有資料合併 → 去重 → 寫出。"""

from __future__ import annotations

import argparse
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from . import config
from .dedupe import dedupe
from .feeds import fetch_feed_events
from .store import load_existing, write_outputs


def _run_feed(feed: dict) -> tuple[str, list[dict], str | None]:
    try:
        return feed["name"], fetch_feed_events(feed), None
    except Exception as exc:  # noqa: BLE001
        return feed["name"], [], f"{type(exc).__name__}: {exc}"


def collect(feeds: list[dict] | None = None) -> tuple[list[dict], dict]:
    """平行抓取所有 feed，回傳 (新事件, feed 狀態)。"""
    feeds = feeds or config.RSS_FEEDS
    with ThreadPoolExecutor(max_workers=min(8, len(feeds))) as pool:
        results = list(pool.map(_run_feed, feeds))

    events: list[dict] = []
    status: dict[str, dict] = {}
    for name, items, error in results:
        status[name] = {"ok": error is None, "count": len(items)}
        if error:
            status[name]["error"] = error[:200]
        events.extend(items)
    return events, status


def merge(existing: list[dict], fresh: list[dict]) -> list[dict]:
    """以 id 合併：新抓到的資料覆蓋舊的，再整體去重。"""
    by_id = {e["id"]: e for e in existing}
    by_id.update({e["id"]: e for e in fresh})
    return dedupe(list(by_id.values()))


def annotate(message: str, level: str = "warning") -> None:
    """在 GitHub Actions 中輸出 annotation；本機則是一般文字。"""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::{level}::{message}")
    else:
        print(f"[{level.upper()}] {message}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Taiwan News Map data pipeline")
    parser.add_argument("--dry-run", action="store_true", help="只抓取與統計，不寫檔")
    args = parser.parse_args(argv)

    now = datetime.now(config.TAIPEI_TZ)
    fresh, status = collect()

    failed = [n for n, s in status.items() if not s["ok"]]
    ok_count = len(status) - len(failed)
    for name in failed:
        annotate(f"Feed 抓取失敗：{name}（{status[name].get('error')}）")

    if ok_count < config.MIN_SUCCESSFUL_FEEDS or not fresh:
        annotate(
            f"成功的 feed 只有 {ok_count}/{len(status)}，低於門檻 {config.MIN_SUCCESSFUL_FEEDS}；"
            "為避免以不完整資料覆蓋，本次不寫入。",
            "error",
        )
        return 1

    merged = merge(load_existing(now), fresh)
    precise = sum(1 for e in merged if e["geo_precision"] != "national")
    print(
        f"抓取 {len(fresh)} 則 → 合併去重後 {len(merged)} 則"
        f"（可定位 {precise}、全國性 {len(merged) - precise}）；feed 成功 {ok_count}/{len(status)}"
    )

    if args.dry_run:
        return 0

    wrote = write_outputs(merged, status, now)
    print(f"寫入結果：{wrote}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
