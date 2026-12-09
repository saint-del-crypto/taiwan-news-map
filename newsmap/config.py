"""新聞資料管線的設定。"""

from __future__ import annotations

from datetime import timedelta, timezone
from pathlib import Path

TAIPEI_TZ = timezone(timedelta(hours=8))

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
ARCHIVE_DIR = DATA_DIR / "archive"
NEWS_FILE = DATA_DIR / "news.json"

SCHEMA_VERSION = 2

# news.json（前端預設載入）涵蓋的時間範圍
WINDOW_HOURS = 72
# 歷史封存保留天數；超過會被刪除
ARCHIVE_RETENTION_DAYS = 30
# 每次執行時，會重新讀入並合併的近期封存天數
MERGE_LOOKBACK_DAYS = 4

# 判定「同一則新聞」的標題相似度門檻與時間範圍
DEDUPE_SIMILARITY = 0.62
DEDUPE_WINDOW_HOURS = 12

# 至少要有這麼多個 feed 成功，才會寫入資料；否則視為整體失敗
MIN_SUCCESSFUL_FEEDS = 3

FETCH_TIMEOUT = 15
FETCH_RETRIES = 3
USER_AGENT = (
    "TaiwanNewsMapBot/2.0 (+https://github.com/saint-del-crypto/taiwan-news-map; "
    "aggregates headlines only, links back to originals)"
)

# kind: 解析方式；priority: 去重時數字越小越優先保留（原始媒體優先於聚合）
RSS_FEEDS: list[dict] = [
    {"name": "中央社 地方", "short": "中央社", "category": "地方", "kind": "rss", "priority": 0,
     "url": "https://feeds.feedburner.com/rsscna/local"},
    {"name": "中央社 政治", "short": "中央社", "category": "政治", "kind": "rss", "priority": 0,
     "url": "https://feeds.feedburner.com/rsscna/politics"},
    {"name": "中央社 社會", "short": "中央社", "category": "社會", "kind": "rss", "priority": 0,
     "url": "https://feeds.feedburner.com/rsscna/social"},
    {"name": "中央社 財經", "short": "中央社", "category": "財經", "kind": "rss", "priority": 0,
     "url": "https://feeds.feedburner.com/rsscna/finance"},
    {"name": "中央社 生活", "short": "中央社", "category": "生活", "kind": "rss", "priority": 0,
     "url": "https://feeds.feedburner.com/rsscna/lifehealth"},
    {"name": "中央社 科技", "short": "中央社", "category": "科技", "kind": "rss", "priority": 0,
     "url": "https://feeds.feedburner.com/rsscna/technology"},
    {"name": "自由時報 即時", "short": "自由時報", "category": None, "kind": "rss", "priority": 1,
     "url": "https://news.ltn.com.tw/rss/all.xml"},
    {"name": "公視新聞網", "short": "公視", "category": None, "kind": "atom", "priority": 1,
     "url": "https://news.pts.org.tw/xml/newsfeed.xml"},
    {"name": "ETtoday 即時", "short": "ETtoday", "category": None, "kind": "rss", "priority": 1,
     "url": "https://feeds.feedburner.com/ettoday/realtime"},
    {"name": "Google 新聞 台灣", "short": "Google 新聞", "category": None, "kind": "rss", "priority": 3,
     "google": True,
     "url": "https://news.google.com/rss?hl=zh-TW&gl=TW&ceid=TW:zh-Hant"},
]

SUMMARY_MAX_CHARS = 200
