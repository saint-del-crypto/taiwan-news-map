"""抓取並解析 RSS / Atom feed，轉成標準化的新聞事件。"""

from __future__ import annotations

import hashlib
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from . import config
from .classify import classify
from .geo import locate_fields, split_dateline
from .textutil import collapse_ws, strip_html, strip_source_suffix, truncate

ATOM_NS = "{http://www.w3.org/2005/Atom}"
_TRAILING_ELLIPSIS_RE = re.compile(r"(?:\.{2,}|…|⋯)+\s*$")
_READ_MORE_RE = re.compile(
    r"《?詳全文\.{0,3}…?》?|\(?閱讀全文\)?|繼續閱讀|"
    r"前往\s*Google\s*新聞瀏覽更多[^\s。]*|在\s*Google\s*新聞上查看完整報導"
)


def fetch_bytes(url: str, *, retries: int = config.FETCH_RETRIES, timeout: int = config.FETCH_TIMEOUT) -> bytes:
    """下載 URL；失敗時以指數退避重試。"""
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as exc:  # noqa: BLE001 - 網路錯誤種類繁多，統一重試
            last_exc = exc
            if attempt < retries - 1:
                time.sleep(1.5 * (2**attempt))
    assert last_exc is not None
    raise last_exc


def parse_datetime(raw: str | None) -> datetime | None:
    """解析 RFC822 或 ISO8601 時間，統一轉成台北時區。失敗回傳 None。"""
    if not raw:
        return None
    raw = raw.strip()
    dt: datetime | None = None
    try:
        dt = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        dt = None
    if dt is None:
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(config.TAIPEI_TZ)
    # 1970 之類的佔位時間視為無效
    return dt if dt.year >= 2000 else None


def parse_feed(data: bytes, kind: str) -> list[dict]:
    """把 feed XML 轉成原始項目 list（欄位：title/link/pub/desc/source）。"""
    root = ET.fromstring(data)
    items: list[dict] = []

    if kind == "atom":
        for entry in root.iter(f"{ATOM_NS}entry"):
            link = ""
            for ln in entry.findall(f"{ATOM_NS}link"):
                if ln.get("rel", "alternate") == "alternate" and ln.get("href"):
                    link = ln.get("href", "")
                    break
            items.append(
                {
                    "title": entry.findtext(f"{ATOM_NS}title") or "",
                    "link": link,
                    "pub": entry.findtext(f"{ATOM_NS}published") or entry.findtext(f"{ATOM_NS}updated") or "",
                    "desc": entry.findtext(f"{ATOM_NS}summary") or entry.findtext(f"{ATOM_NS}content") or "",
                    "source": None,
                }
            )
        return items

    for item in root.iter("item"):
        source_el = item.find("source")
        source = source_el.text.strip() if source_el is not None and source_el.text else None
        items.append(
            {
                "title": item.findtext("title") or "",
                "link": item.findtext("link") or "",
                "pub": item.findtext("pubDate") or "",
                "desc": item.findtext("description") or "",
                "source": source,
            }
        )
    return items


def _clean_summary(desc: str, title: str, source: str) -> str:
    text = strip_html(desc)
    text = _READ_MORE_RE.sub("", text)
    text = collapse_ws(text)
    # 聚合來源（Google News）的摘要通常只是「標題 + 媒體名稱」
    for junk in (title, source):
        if junk:
            text = text.replace(junk, " ")
    text = collapse_ws(text)
    return text


def build_event(raw: dict, feed: dict) -> dict | None:
    """把單一原始項目轉成事件；缺少標題、連結或發布時間者回傳 None。"""
    title = collapse_ws(strip_html(raw["title"]))
    link = (raw["link"] or "").strip()
    if not title or not link or not link.lower().startswith(("http://", "https://")):
        return None

    dt = parse_datetime(raw["pub"])
    if dt is None:
        return None  # 沒有可靠時間就不收，避免舊聞被當成剛發生

    is_google = bool(feed.get("google"))
    source = raw["source"] if (is_google and raw["source"]) else feed["short"]
    if is_google:
        title = strip_source_suffix(title)
        if source and title.endswith(f" - {source}"):
            title = title[: -len(f" - {source}")].strip()

    if is_google:
        # Google News RSS 的 description 只是相關連結清單，並非本文摘要
        full_summary = ""
        summary = ""
    else:
        full_summary = _clean_summary(raw["desc"], "", "")
        _, body = split_dateline(full_summary)
        body = _TRAILING_ELLIPSIS_RE.sub("…", body).strip()
        if body.startswith(title):
            body = body[len(title):].strip()
        elif title.startswith(body):
            body = ""  # 摘要只是標題的一部分，沒有額外資訊
        summary = truncate(body, config.SUMMARY_MAX_CHARS)

    geo = locate_fields(title, full_summary)
    return {
        "id": hashlib.sha1(f"{link}|{title}".encode()).hexdigest()[:12],
        "title": title,
        "summary": summary,
        "link": link,
        "link_type": "google_redirect" if is_google else "direct",
        "source": source,
        "sources": [],
        "category": classify(title, full_summary, link, feed.get("category")),
        "published_at": dt.isoformat(),
        "date": dt.strftime("%Y-%m-%d"),
        "time": dt.strftime("%H:%M"),
        "rank": feed["priority"],
        **geo,
    }


def fetch_feed_events(feed: dict) -> list[dict]:
    data = fetch_bytes(feed["url"])
    raws = parse_feed(data, feed["kind"])
    events = []
    for raw in raws:
        ev = build_event(raw, feed)
        if ev is not None:
            events.append(ev)
    return events
