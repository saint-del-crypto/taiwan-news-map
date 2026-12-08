#!/usr/bin/env python3
"""
Taiwan Daily News Map & Timeline Scraper
Aggregates Taiwan news from major RSS feeds (CNA, LTN, Google News TW),
extracts Taiwan geographic locations, converts timestamps to Asia/Taipei (UTC+8),
and outputs structured JSON to data/news.json.
"""

from __future__ import annotations

import email.utils
import hashlib
import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

TAIPEI_TZ = timezone(timedelta(hours=8))

RSS_FEEDS = [
    {"name": "中央社 地方", "category": "地方", "url": "https://feeds.feedburner.com/rsscna/local"},
    {"name": "中央社 政治", "category": "政治", "url": "https://feeds.feedburner.com/rsscna/politics"},
    {"name": "中央社 社會", "category": "社會", "url": "https://feeds.feedburner.com/rsscna/social"},
    {"name": "中央社 財經", "category": "財經", "url": "https://feeds.feedburner.com/rsscna/finance"},
    {"name": "中央社 生活", "category": "生活", "url": "https://feeds.feedburner.com/rsscna/lifehealth"},
    {"name": "中央社 科技", "category": "科技", "url": "https://feeds.feedburner.com/rsscna/technology"},
    {"name": "自由時報 即時", "category": "綜合", "url": "https://news.ltn.com.tw/rss/all.xml"},
    {"name": "Google 新聞 台灣", "category": "焦點", "url": "https://news.google.com/rss?hl=zh-TW&gl=TW&ceid=TW:zh-Hant"},
]

# Ordered from more specific landmarks/districts to broader counties/cities
TAIWAN_LOCATIONS: list[tuple[list[str], str, float, float]] = [
    # Specific landmarks & institutions
    (["總統府", "凱道", "博愛特區"], "台北市中正區", 25.0400, 121.5120),
    (["立法院", "行政院", "監察院", "台大醫院", "台北車站", "北車", "西門町"], "台北市中正區", 25.0445, 121.5190),
    (["信義區", "台北101", "北市府", "大巨蛋", "松菸"], "台北市信義區", 25.0339, 121.5645),
    (["內湖", "南港", "中研院"], "台北市內湖/南港", 25.0690, 121.5940),
    (["士林", "北投", "陽明山", "天母"], "台北市士林/北投", 25.1050, 121.5240),
    (["桃園機場", "桃機"], "桃園市大園區", 25.0797, 121.2342),
    (["竹科", "新竹科學園區", "清大", "交大", "陽明交大"], "新竹市東區", 24.7818, 121.0067),
    (["中科", "中部科學園區"], "台中市西屯區", 24.2116, 120.6177),
    (["南科", "南部科學園區"], "台南市新市區", 23.1047, 120.2784),
    (["高雄港", "亞灣", "駁二", "前鎮", "小港"], "高雄市前鎮/港區", 22.6050, 120.3020),
    (["台積電", "楠梓"], "高雄市楠梓區", 22.7280, 120.3240),
    (["太魯閣", "天祥", "蘇花"], "花蓮縣秀林鄉", 24.1585, 121.6215),
    (["墾丁", "恆春"], "屏東縣恆春鎮", 21.9462, 120.7990),
    (["日月潭", "埔里", "清境"], "南投縣魚池/埔里", 23.8626, 120.9163),
    (["阿里山"], "嘉義縣阿里山鄉", 23.5105, 120.8027),
    (["板橋", "新板特區", "新北耶誕城"], "新北市板橋區", 25.0124, 121.4657),
    (["淡水", "八里", "三芝"], "新北市淡水區", 25.1695, 121.4408),
    (["三重", "蘆洲", "新莊", "中和", "永和", "新店", "汐止", "林口", "土城"], "新北市", 25.0169, 121.4628),
    (["中壢", "青埔", "龜山", "蘆竹", "大溪"], "桃園市", 24.9936, 121.3010),
    (["豐原", "大甲", "清水", "霧峰", "沙鹿"], "台中市", 24.1477, 120.6736),
    (["安平", "永康", "新營", "麻豆"], "台南市", 22.9997, 120.2270),
    (["左營", "鳳山", "鼓山", "岡山", "旗山"], "高雄市", 22.6273, 120.3014),

    # 22 Counties & Cities
    (["台北", "臺北", "北市", "北捷"], "台北市", 25.0330, 121.5654),
    (["新北", "侯友宜"], "新北市", 25.0169, 121.4628),
    (["基隆"], "基隆市", 25.1276, 121.7392),
    (["桃園"], "桃園市", 24.9936, 121.3010),
    (["新竹市", "竹市"], "新竹市", 24.8138, 120.9675),
    (["新竹縣", "竹縣", "竹北", "新竹"], "新竹縣", 24.8387, 121.0177),
    (["苗栗"], "苗栗縣", 24.5602, 120.8214),
    (["台中", "臺中", "中市"], "台中市", 24.1477, 120.6736),
    (["彰化", "鹿港", "員林"], "彰化縣", 24.0518, 120.5161),
    (["南投"], "南投縣", 23.9610, 120.9719),
    (["雲林", "斗六", "虎尾", "北港"], "雲林縣", 23.7092, 120.4313),
    (["嘉義市", "嘉市"], "嘉義市", 23.4801, 120.4491),
    (["嘉義縣", "嘉縣", "嘉義"], "嘉義縣", 23.4518, 120.2555),
    (["台南", "臺南", "南市"], "台南市", 22.9997, 120.2270),
    (["高雄", "高市", "高捷"], "高雄市", 22.6273, 120.3014),
    (["屏東", "東港", "小琉球"], "屏東縣", 22.6762, 120.4929),
    (["宜蘭", "羅東", "礁溪", "蘇澳"], "宜蘭縣", 24.7021, 121.7378),
    (["花蓮", "玉里"], "花蓮縣", 23.9872, 121.6016),
    (["台東", "臺東", "綠島", "蘭嶼", "池上"], "台東縣", 22.7583, 121.1444),
    (["澎湖", "馬公"], "澎湖縣", 23.5712, 119.5793),
    (["金門"], "金門縣", 24.4493, 118.3767),
    (["連江", "馬祖"], "連江縣", 26.1505, 119.9499),
]

CATEGORY_KEYWORDS = {
    "政治": ["總統", "立院", "立委", "政院", "部長", "選舉", "政黨", "民進黨", "國民黨", "民眾黨", "議會", "外交", "國防", "預算", "法案"],
    "財經": ["台積電", "台股", "股市", "央行", "經濟", "匯率", "台幣", "營收", "半導體", "AI", "企業", "金融", "金管會", "房市", "ETF"],
    "社會": ["警", "逮捕", "車禍", "火警", "火災", "詐騙", "法院", "起訴", "地檢", "墜落", "酒駕", "搜救", "案"],
    "科技": ["科技", "晶片", "太空", "衛星", "蘋果", "輝達", "NVIDIA", "資安", "網路", "電動車"],
    "生活": ["氣象", "大雨", "寒流", "地震", "颱風", "高鐵", "台鐵", "交通", "流感", "健保", "學校", "大學", "觀光", "美食"],
}


def strip_html(text: str) -> str:
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_pub_date(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(TAIPEI_TZ)
    except Exception:
        return None


def infer_category(title: str, default_cat: str) -> str:
    if default_cat not in ("綜合", "焦點", "地方"):
        return default_cat
    for cat, kws in CATEGORY_KEYWORDS.items():
        if any(kw in title for kw in kws):
            return cat
    return "地方" if default_cat == "地方" else "焦點"


def extract_location(title: str, summary: str, item_id: str) -> dict:
    combined = f"{title} {summary[:120]}"
    for keywords, region, lat, lng in TAIWAN_LOCATIONS:
        for kw in keywords:
            if kw in combined:
                h = int(hashlib.md5(item_id.encode()).hexdigest()[:8], 16)
                dlat = ((h % 100) / 100.0 - 0.5) * 0.025
                dlng = (((h // 100) % 100) / 100.0 - 0.5) * 0.025
                return {
                    "region": region,
                    "matched_keyword": kw,
                    "lat": round(lat + dlat, 5),
                    "lng": round(lng + dlng, 5),
                    "geo_precision": "exact",
                }
    h = int(hashlib.md5(item_id.encode()).hexdigest()[:8], 16)
    dlat = ((h % 100) / 100.0 - 0.5) * 0.03
    dlng = (((h // 100) % 100) / 100.0 - 0.5) * 0.03
    return {
        "region": "全台焦點（台北）",
        "matched_keyword": None,
        "lat": round(25.0418 + dlat, 5),
        "lng": round(121.5350 + dlng, 5),
        "geo_precision": "national",
    }


def normalize_title(title: str) -> str:
    cleaned = re.sub(r"\s*[-–|｜]\s*[^-–|｜]{2,20}$", "", title).strip()
    return re.sub(r"[\W_]+", "", cleaned)[:18]


def fetch_feed(feed: dict) -> list[dict]:
    req = urllib.request.Request(
        feed["url"],
        headers={"User-Agent": "TaiwanNewsMapBot/1.0 (+https://github.com)"},
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = resp.read()
    root = ET.fromstring(data)
    items = []
    for item in root.findall(".//item"):
        raw_title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub_raw = (item.findtext("pubDate") or "").strip()
        desc = strip_html(item.findtext("description") or "")
        source_el = item.find("source")
        source_name = source_el.text.strip() if source_el is not None and source_el.text else feed["name"]

        if not raw_title or not link:
            continue

        title = re.sub(r"\s*-\s*[^-]{2,25}$", "", raw_title).strip() if "Google" in feed["name"] else raw_title
        dt = parse_pub_date(pub_raw)
        if dt is None:
            dt = datetime.now(TAIPEI_TZ)

        item_id = hashlib.sha1(f"{link}|{title}".encode()).hexdigest()[:12]
        loc = extract_location(title, desc, item_id)
        cat = infer_category(title, feed["category"])

        items.append({
            "id": item_id,
            "title": title,
            "summary": desc[:180] + ("..." if len(desc) > 180 else ""),
            "link": link,
            "source": source_name,
            "category": cat,
            "published_at": dt.isoformat(),
            "date": dt.strftime("%Y-%m-%d"),
            "time": dt.strftime("%H:%M"),
            "hour": dt.hour,
            "region": loc["region"],
            "matched_keyword": loc["matched_keyword"],
            "lat": loc["lat"],
            "lng": loc["lng"],
            "geo_precision": loc["geo_precision"],
            "_norm": normalize_title(title),
        })
    return items


def main() -> None:
    now_tp = datetime.now(TAIPEI_TZ)
    cutoff = now_tp - timedelta(hours=36)

    all_items: list[dict] = []
    feed_stats: dict[str, int] = {}

    for feed in RSS_FEEDS:
        try:
            fetched = fetch_feed(feed)
            feed_stats[feed["name"]] = len(fetched)
            all_items.extend(fetched)
        except Exception as exc:
            print(f"[WARN] Failed to fetch {feed['name']}: {exc}")
            feed_stats[feed["name"]] = 0

    all_items.sort(key=lambda x: x["published_at"], reverse=True)
    seen_norms: set[str] = set()
    unique_items: list[dict] = []

    for item in all_items:
        dt = datetime.fromisoformat(item["published_at"])
        if dt < cutoff:
            continue
        norm = item.pop("_norm")
        if norm in seen_norms:
            continue
        seen_norms.add(norm)
        unique_items.append(item)

    out_dir = Path(__file__).parent / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "news.json"

    payload = {
        "generated_at": now_tp.isoformat(),
        "taipei_date": now_tp.strftime("%Y-%m-%d"),
        "total_count": len(unique_items),
        "feed_stats": feed_stats,
        "events": unique_items,
    }

    out_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(unique_items)} unique Taiwan news events to {out_file}")


if __name__ == "__main__":
    main()
