"""分類、去重、解析與儲存管線單元測試。"""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from newsmap import classify, config, dedupe, feeds, store


class TestClassify(unittest.TestCase):
    def test_ltn_url_rules(self) -> None:
        self.assertEqual(
            classify.classify("新車發表", "", "https://auto.ltn.com.tw/news/33661", None),
            "生活",
        )
        self.assertEqual(
            classify.classify("台股開盤", "", "https://ec.ltn.com.tw/article/breakingnews/1", None),
            "財經",
        )
        self.assertEqual(
            classify.classify("NBA 季後賽", "", "https://sports.ltn.com.tw/news/breakingnews/2", None),
            "運動",
        )
        self.assertEqual(
            classify.classify("立院攻防", "", "https://news.ltn.com.tw/news/politics/breakingnews/3", None),
            "政治",
        )

    def test_feed_category_takes_precedence(self) -> None:
        self.assertEqual(
            classify.classify("花蓮舉辦觀光活動", "", "https://www.cna.com.tw/news/aloc/1.aspx", "地方"),
            "地方",
        )

    def test_no_single_char_false_positive(self) -> None:
        # 舊版「案」單字會把任何含「案」字的標題誤判為社會
        self.assertNotEqual(
            classify.classify("新世代旅遊方案上線 民眾反應熱烈", "", "https://example.com/1", None),
            "社會",
        )


class TestFeeds(unittest.TestCase):
    def test_missing_pubdate_is_dropped(self) -> None:
        feed = {"short": "測試", "category": None, "priority": 1}
        raw = {"title": "無時間新聞", "link": "https://example.com/1", "pub": "", "desc": "內容", "source": None}
        self.assertIsNone(feeds.build_event(raw, feed))

    def test_invalid_epoch_pubdate_is_dropped(self) -> None:
        feed = {"short": "測試", "category": None, "priority": 1}
        raw = {
            "title": "假時間新聞",
            "link": "https://example.com/1",
            "pub": "Thu, 01 Jan 1970 08:00:00 +0800",
            "desc": "內容",
            "source": None,
        }
        self.assertIsNone(feeds.build_event(raw, feed))

    def test_google_news_strips_suffix_and_clears_junk_summary(self) -> None:
        feed = {"short": "Google 新聞", "category": None, "priority": 3, "google": True}
        raw = {
            "title": "花蓮縣長選舉驗票完成 - 中央社",
            "link": "https://news.google.com/rss/articles/abc",
            "pub": "Wed, 09 Dec 2026 09:00:00 +0800",
            "desc": "<ol><li><a>其他不相關標題</a></li></ol>前往 Google 新聞瀏覽更多頭條新聞和觀點",
            "source": "中央社",
        }
        ev = feeds.build_event(raw, feed)
        self.assertIsNotNone(ev)
        self.assertEqual(ev["title"], "花蓮縣長選舉驗票完成")
        self.assertEqual(ev["summary"], "")
        self.assertEqual(ev["link_type"], "google_redirect")
        self.assertEqual(ev["source"], "中央社")
        self.assertEqual(ev["county"], "花蓮縣")

    def test_atom_parsing(self) -> None:
        xml = b"""<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <title>PTS test</title>
            <link rel="alternate" href="https://news.pts.org.tw/article/1"/>
            <updated>2026-12-09T09:30:00+08:00</updated>
            <summary>Summary body</summary>
          </entry>
        </feed>"""
        rows = feeds.parse_feed(xml, "atom")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["link"], "https://news.pts.org.tw/article/1")


class TestDedupe(unittest.TestCase):
    def _ev(self, id_: str, title: str, source: str, rank: int, iso: str, summary: str = "") -> dict:
        return {
            "id": id_,
            "title": title,
            "summary": summary,
            "link": f"https://example.com/{id_}",
            "source": source,
            "sources": [],
            "rank": rank,
            "published_at": iso,
        }

    def test_merges_similar_within_window_preferring_direct_source(self) -> None:
        a = self._ev("1", "台南運鈔車監守自盜1450萬元案 南檢偵結起訴5人", "中央社", 0, "2026-12-09T09:00:00+08:00", "完整摘要")
        b = self._ev("2", "台南運鈔車監守自盜1450萬元案 南檢今偵結起訴5人", "Google新聞來源", 3, "2026-12-09T09:30:00+08:00", "")
        out = dedupe.dedupe([b, a])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["id"], "1")
        self.assertEqual(out[0]["sources"], ["Google新聞來源"])

    def test_does_not_merge_across_days(self) -> None:
        a = self._ev("1", "台股開盤電金熄火指數跌近400點", "中央社", 0, "2026-12-08T09:00:00+08:00")
        b = self._ev("2", "台股開盤電金熄火指數跌近400點", "中央社", 0, "2026-12-09T09:00:00+08:00")
        out = dedupe.dedupe([a, b])
        self.assertEqual(len(out), 2)

    def test_does_not_false_merge_unrelated_titles(self) -> None:
        a = self._ev("1", "台股早盤大漲逾300點 半導體全面走揚", "中央社", 0, "2026-12-09T09:00:00+08:00")
        b = self._ev("2", "花蓮壽豐發生規模4.2地震 最大震度3級", "中央社", 0, "2026-12-09T09:05:00+08:00")
        self.assertEqual(len(dedupe.dedupe([a, b])), 2)


class TestStore(unittest.TestCase):
    def test_write_archive_index_prune_and_idempotency(self) -> None:
        now = datetime(2026, 12, 9, 12, 0, tzinfo=config.TAIPEI_TZ)
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            archive_dir = data_dir / "archive"
            news_file = data_dir / "news.json"
            archive_dir.mkdir(parents=True)
            # 放一個過期 40 天的封存檔，應被自動清理
            stale = archive_dir / f"{(now - timedelta(days=40)).strftime('%Y-%m-%d')}.json"
            stale.write_text("{}", encoding="utf-8")

            events = [
                {
                    "id": "e1",
                    "title": "淡水老街人潮",
                    "summary": "",
                    "link": "https://example.com/1",
                    "link_type": "direct",
                    "source": "中央社",
                    "sources": [],
                    "category": "地方",
                    "published_at": "2026-12-09T10:00:00+08:00",
                    "date": "2026-12-09",
                    "time": "10:00",
                    "rank": 0,
                    "region": "新北市淡水區",
                    "county": "新北市",
                    "matched_keyword": "淡水",
                    "lat": 25.1695,
                    "lng": 121.4408,
                    "geo_precision": "district",
                    "geo_basis": "title",
                }
            ]
            status = {"中央社 地方": {"ok": True, "count": 1}}

            with (
                mock.patch.object(config, "DATA_DIR", data_dir),
                mock.patch.object(config, "ARCHIVE_DIR", archive_dir),
                mock.patch.object(config, "NEWS_FILE", news_file),
            ):
                first = store.write_outputs(events, status, now)
                self.assertEqual(first["archive_files"], 1)
                self.assertEqual(first["pruned"], 1)
                self.assertTrue(first["news"])
                self.assertFalse(stale.exists())
                self.assertTrue((archive_dir / "2026-12-09.json").exists())
                idx = json.loads((archive_dir / "index.json").read_text(encoding="utf-8"))
                self.assertEqual(idx["dates"], [{"date": "2026-12-09", "count": 1}])

                # 相同資料再寫一次，不應產生新檔案變動
                second = store.write_outputs(events, status, now + timedelta(minutes=5))
                self.assertEqual(second["archive_files"], 0)
                self.assertFalse(second["news"])
                self.assertFalse(second["index"])


if __name__ == "__main__":
    unittest.main()
