"""資料儲存：每日封存、近 72 小時視窗、舊資料升級。"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from . import config
from .geo import locate_fields


def _read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_json_if_changed(path: Path, payload: dict) -> bool:
    """只有內容真的不同才寫檔，避免無意義的 commit。回傳是否有寫入。"""
    text = json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=False) + "\n"
    try:
        if path.read_text(encoding="utf-8") == text:
            return False
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return True


def upgrade_event(ev: dict) -> dict:
    """把舊版 schema 的事件補齊新欄位（並重新定位，修正舊版誤判）。"""
    if "geo_basis" in ev and "link_type" in ev:
        return ev
    ev = dict(ev)
    ev.pop("hour", None)
    ev.pop("geo_precision", None)
    ev.setdefault("sources", [])
    ev.setdefault("rank", 1)
    ev["link_type"] = "google_redirect" if "news.google.com" in ev.get("link", "") else "direct"
    if ev["link_type"] == "google_redirect":
        ev["summary"] = ""
    ev.update(locate_fields(ev.get("title", ""), ev.get("summary", "")))
    return ev


def load_existing(now: datetime) -> list[dict]:
    """讀入現有 news.json 與近期封存，供與新抓取的資料合併。"""
    events: dict[str, dict] = {}

    legacy = _read_json(config.NEWS_FILE)
    for ev in (legacy or {}).get("events", []):
        events[ev["id"]] = upgrade_event(ev)

    for offset in range(config.MERGE_LOOKBACK_DAYS):
        day = (now - timedelta(days=offset)).strftime("%Y-%m-%d")
        data = _read_json(config.ARCHIVE_DIR / f"{day}.json")
        for ev in (data or {}).get("events", []):
            events.setdefault(ev["id"], upgrade_event(ev))
    return list(events.values())


def write_outputs(events: list[dict], feed_status: dict, now: datetime) -> dict:
    """寫出每日封存、索引與 news.json；回傳寫入統計。"""
    wrote = {"archive_files": 0, "index": False, "news": False, "pruned": 0}

    by_day: dict[str, list[dict]] = defaultdict(list)
    for ev in events:
        by_day[ev["date"]].append(ev)

    for day, items in by_day.items():
        items.sort(key=lambda e: (e["published_at"], e["id"]), reverse=True)
        payload = {"date": day, "count": len(items), "events": items}
        if _write_json_if_changed(config.ARCHIVE_DIR / f"{day}.json", payload):
            wrote["archive_files"] += 1

    # 清掉過期封存
    cutoff = (now - timedelta(days=config.ARCHIVE_RETENTION_DAYS)).date()
    for path in config.ARCHIVE_DIR.glob("????-??-??.json"):
        try:
            if date.fromisoformat(path.stem) < cutoff:
                path.unlink()
                wrote["pruned"] += 1
        except ValueError:
            continue

    index = []
    for path in sorted(config.ARCHIVE_DIR.glob("????-??-??.json"), reverse=True):
        data = _read_json(path)
        if data:
            index.append({"date": data["date"], "count": data.get("count", len(data["events"]))})
    wrote["index"] = _write_json_if_changed(config.ARCHIVE_DIR / "index.json", {"dates": index})

    window_start = now - timedelta(hours=config.WINDOW_HOURS)
    recent = [e for e in events if datetime.fromisoformat(e["published_at"]) >= window_start]
    recent.sort(key=lambda e: (e["published_at"], e["id"]), reverse=True)

    previous = _read_json(config.NEWS_FILE) or {}
    comparable_new = {"events": recent, "feed_status": feed_status}
    comparable_old = {"events": previous.get("events"), "feed_status": previous.get("feed_status")}
    if comparable_new != comparable_old or previous.get("schema_version") != config.SCHEMA_VERSION:
        payload = {
            "schema_version": config.SCHEMA_VERSION,
            "generated_at": now.isoformat(),
            "window_hours": config.WINDOW_HOURS,
            "total_count": len(recent),
            "feed_status": feed_status,
            "events": recent,
        }
        wrote["news"] = _write_json_if_changed(config.NEWS_FILE, payload)
    return wrote
