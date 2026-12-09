"""新聞分類：URL 規則 + 多字詞權重計分。

舊版用「案」「警」「AI」這類單字或短字比對，誤判率高；
這裡改成只使用多字詞，並以「標題命中 ×2 + 摘要命中 ×1」計分。
"""

from __future__ import annotations

from urllib.parse import urlparse

CATEGORIES = ["地方", "政治", "社會", "財經", "生活", "科技", "國際", "運動", "娛樂", "焦點"]
DEFAULT_CATEGORY = "焦點"

CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "政治": ("總統", "立法院", "立委", "行政院", "閣揆", "部長", "選舉", "政黨", "民進黨", "國民黨",
            "民眾黨", "議會", "外交部", "國防", "預算", "法案", "陸委會", "兩岸", "罷免", "公投",
            "縣市長", "議員", "黨團", "施政"),
    "財經": ("台積電", "台股", "股市", "美股", "央行", "經濟", "匯率", "新台幣", "營收", "半導體",
            "金管會", "房市", "ETF", "股價", "財報", "通膨", "升息", "降息", "投資", "漲停", "跌停",
            "外資", "基金", "關稅"),
    "社會": ("警方", "逮捕", "車禍", "火警", "火災", "詐騙", "法院", "起訴", "地檢", "墜落", "酒駕",
            "搜救", "殺人", "毒品", "判刑", "羈押", "收押", "涉嫌", "命案", "傷亡", "失蹤", "偵辦", "騎士", "死亡", "遇難", "判決", "受害", "重傷"),
    "科技": ("科技", "晶片", "太空", "衛星", "蘋果", "輝達", "NVIDIA", "資安", "人工智慧", "電動車",
            "OpenAI", "ChatGPT", "手機", "軟體", "駭客", "機器人", "遊戲"),
    "生活": ("氣象", "大雨", "寒流", "地震", "颱風", "高鐵", "台鐵", "交通", "流感", "健保", "學校",
            "觀光", "美食", "旅遊", "疫苗", "醫院", "食品", "餐廳", "連假", "捷運", "天氣", "季風"),
    "國際": ("美國", "日本", "中國", "俄羅斯", "烏克蘭", "以色列", "歐盟", "川普", "習近平", "南韓",
            "北韓", "英國", "法國", "德國", "聯合國", "加薩", "伊朗", "澳洲", "印度", "泰國", "越南"),
    "運動": ("棒球", "籃球", "NBA", "MLB", "中職", "世界盃", "奧運", "足球", "羽球", "網球", "亞運",
            "球員", "冠軍賽", "季後賽", "味全龍", "統一獅", "富邦悍將", "樂天桃猿", "中信兄弟"),
    "娛樂": ("演唱會", "歌手", "藝人", "影集", "電影", "綜藝", "金鐘", "金馬", "偶像", "票房",
            "男團", "女團", "戲劇", "新歌"),
}

_LTN_SEGMENTS = {
    "politics": "政治", "society": "社會", "life": "生活", "world": "國際", "local": "地方",
    "business": "財經", "novelty": "社會", "opinion": "焦點", "entertainment": "娛樂",
    "sports": "運動", "culture": "生活", "health": "生活",
}
_LTN_HOSTS = {
    "ec.ltn.com.tw": "財經", "sports.ltn.com.tw": "運動", "ent.ltn.com.tw": "娛樂",
    "3c.ltn.com.tw": "科技", "auto.ltn.com.tw": "生活", "health.ltn.com.tw": "生活",
    "food.ltn.com.tw": "生活", "istyle.ltn.com.tw": "生活", "playing.ltn.com.tw": "生活",
    "def.ltn.com.tw": "政治", "talk.ltn.com.tw": "政治",
}


def category_from_url(url: str) -> str | None:
    """依媒體網址推斷分類（目前支援自由時報）。無法判斷時回傳 None。"""
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    if host in _LTN_HOSTS:
        return _LTN_HOSTS[host]
    if host == "news.ltn.com.tw":
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2 and parts[0] == "news":
            return _LTN_SEGMENTS.get(parts[1])
    return None


def keyword_category(title: str, summary: str = "") -> str:
    """關鍵字計分分類；分數不足 2 時歸為「焦點」。"""
    best_cat, best_score = DEFAULT_CATEGORY, 0
    for cat, words in CATEGORY_KEYWORDS.items():
        score = 0
        for w in words:
            if w in title:
                score += 2
            elif w in summary:
                score += 1
        if score > best_score:
            best_cat, best_score = cat, score
    return best_cat if best_score >= 2 else DEFAULT_CATEGORY


def classify(title: str, summary: str, url: str, feed_category: str | None) -> str:
    """分類優先序：feed 指定 > 網址規則 > 關鍵字。"""
    if feed_category:
        return feed_category
    return category_from_url(url) or keyword_category(title, summary)
