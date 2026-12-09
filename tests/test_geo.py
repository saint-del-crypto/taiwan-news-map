"""地理定位模組單元測試。"""

from __future__ import annotations

import unittest

from newsmap.geo import locate, locate_fields, split_dateline


class TestSplitDateline(unittest.TestCase):
    def test_cna_dateline(self) -> None:
        dl, body = split_dateline("（中央社記者李先鳳花蓮縣9日電）花蓮縣長選舉驗票完成。")
        self.assertEqual(dl, "記者李先鳳花蓮縣")
        self.assertEqual(body, "花蓮縣長選舉驗票完成。")

    def test_cna_foreign_wire_dateline(self) -> None:
        dl, body = split_dateline("（中央社紐約8日綜合外電報導）美國貿易逆差創新高。")
        self.assertEqual(dl, "紐約")
        self.assertEqual(body, "美國貿易逆差創新高。")

    def test_ltn_dateline(self) -> None:
        dl, body = split_dateline("〔記者顏宏駿／彰化報導〕縣府今天宣布新措施。")
        self.assertEqual(dl, "彰化")
        self.assertEqual(body, "縣府今天宣布新措施。")

    def test_no_dateline(self) -> None:
        dl, body = split_dateline("今天天氣晴朗。")
        self.assertIsNone(dl)
        self.assertEqual(body, "今天天氣晴朗。")


class TestLocate(unittest.TestCase):
    def test_tsmc_stock_is_national_not_kaohsiung(self) -> None:
        res = locate("台股開盤》電金熄火 指數跌近400點", "台積電、聯電、南亞科開盤下跌")
        self.assertEqual(res.precision, "national")
        self.assertIsNone(res.place)

    def test_tsmc_adr_is_national(self) -> None:
        res = locate("美股收盤》科技股領漲！台積電ADR跌0.93％")
        self.assertEqual(res.precision, "national")

    def test_national_agency_with_taipei_dateline_is_national(self) -> None:
        res = locate(
            "金管會揭2027年金檢重點 緊盯公司治理與槓桿信用風險",
            "（中央社記者蘇思云台北9日電）金管會今天公布最新金檢方向。",
        )
        self.assertEqual(res.precision, "national")

    def test_president_mentioning_taipei_is_national(self) -> None:
        res = locate(
            "賴總統：整合兒少健康資料及跨部會資源 落實健康平權",
            "（中央社記者葉素萍台北9日電）總統上午出席論壇。",
        )
        self.assertEqual(res.precision, "national")

    def test_lottery_is_national(self) -> None:
        res = locate("大樂透第115112期 頭獎槓龜", "（中央社台北9日電）台彩今晚開獎。")
        self.assertEqual(res.precision, "national")

    def test_blockers_prevent_false_positives(self) -> None:
        self.assertEqual(locate("高市早苗發表施政方針演說").precision, "national")
        self.assertEqual(locate("NASA 將於台北時間今晚發射火箭").precision, "national")
        self.assertEqual(locate("大溪地旅遊人潮創新高").precision, "national")
        self.assertEqual(locate("台灣淡水魚復育計畫成果豐碩").precision, "national")

    def test_district_refines_ambiguous_county_short_name(self) -> None:
        res = locate(
            "嘉義新港鄉某村長選舉爆賄選 檢方聲押3名樁腳",
            "嘉義檢警調查賄不停歇，偵辦嘉義縣新港鄉某村長候選人案，嘉義地院裁定收押。",
        )
        self.assertEqual(res.precision, "district")
        self.assertEqual(res.place.name, "嘉義縣新港鄉")
        self.assertEqual(res.place.county, "嘉義縣")

    def test_district_beats_city_in_same_county(self) -> None:
        res = locate("新北板橋男酒醉縱火 新北地院裁定收押")
        self.assertEqual(res.precision, "district")
        self.assertEqual(res.place.name, "新北市板橋區")

    def test_non_taipei_dateline_locates_event(self) -> None:
        res = locate(
            "校園拾獲2張空白票 吻合短少數量",
            "（中央社記者李先鳳花蓮縣9日電）選委會今天說明清點結果。",
        )
        self.assertEqual(res.precision, "city")
        self.assertEqual(res.place.county, "花蓮縣")
        self.assertEqual(res.basis, "dateline")

    def test_real_taipei_local_news_still_locates_taipei(self) -> None:
        res = locate("台北捷運廈安站掛牌 捷運局回應命名考量")
        self.assertEqual(res.precision, "city")
        self.assertEqual(res.place.county, "台北市")

    def test_coordinates_are_deterministic_no_random_jitter(self) -> None:
        a = locate_fields("淡水曳引車施工倒車發生事故")
        b = locate_fields("淡水老街假日湧現人潮")
        self.assertEqual((a["lat"], a["lng"]), (b["lat"], b["lng"]))
        self.assertEqual(a["geo_precision"], "district")

    def test_national_has_null_coordinates(self) -> None:
        fields = locate_fields("黃金價格創今年新高 市場關注聯準會利率決議")
        self.assertEqual(fields["geo_precision"], "national")
        self.assertIsNone(fields["lat"])
        self.assertIsNone(fields["lng"])
        self.assertEqual(fields["region"], "全國")


if __name__ == "__main__":
    unittest.main()
