"""新聞地理定位。

舊版的問題：只要字串裡出現關鍵字就定位，導致「台積電」→ 高雄楠梓、
所有「台北」字樣（含記者電頭）→ 台北市，並用雜湊亂數偏移座標。

新版流程：

1. 抽出記者「電頭」（``（中央社記者…花蓮縣9日電）``、``〔記者…／彰化報導〕``），
   電頭裡的台北只代表發稿地，不代表事件地點。
2. 以最長匹配尋找地名；``BLOCKERS``（如「台北時間」「高市早苗」）會被吃掉但不定位。
3. 依出現位置計分：標題 > 電頭 > 摘要；區級比縣市級更具體，加分。
4. 若標題帶有「中央機關／大型企業／全國性議題」，而候選只有泛稱的台北，
   則視為全國性新聞——**不在地圖上亂放一個點**。
5. 分數不足門檻者一律標為 ``national``，座標為 ``None``。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .gazetteer import BLOCKERS, PLACES, TAIPEI_GENERIC_ALIASES, Place

# ---- 索引 ----------------------------------------------------------------

_ALIAS_TO_PLACE: dict[str, Place | None] = {}
for _place, _aliases in PLACES:
    for _a in _aliases:
        _ALIAS_TO_PLACE.setdefault(_a, _place)
for _b in BLOCKERS:
    _ALIAS_TO_PLACE[_b] = None

# 長的別名排前面，讓 regex 在同一起點優先匹配最長者
_PATTERN = re.compile(
    "|".join(re.escape(a) for a in sorted(_ALIAS_TO_PLACE, key=len, reverse=True))
)

# 標題含有這些詞時，「台北」多半只是機關／總部所在，並非事件地點
NATIONAL_ENTITY_RE = re.compile(
    "|".join(
        [
            "總統", "賴清德", "副總統", "行政院", "立法院", "立院", "監察院", "司法院", "考試院",
            "憲法法庭", "金管會", "央行", "中央銀行", "財政部", "經濟部", "外交部", "國防部",
            "內政部", "衛福部", "教育部", "交通部", "農業部", "勞動部", "陸委會", "國安", "卓榮泰",
            "台積電", "鴻海", "聯發科", "台股", "股市", "美股", "匯率", "新台幣", "公投",
            "立委", "部長", "閣揆", "民進黨", "國民黨", "民眾黨", "氣象署", "地震速報",
            "今彩539", "大樂透", "威力彩", "統一發票", "健保署", "監察委員",
        ]
    )
)

# ---- 電頭 ----------------------------------------------------------------

_CNA_DATELINE_RE = re.compile(
    r"^\s*[（(]中央社([^）)]{0,40}?)\d{1,2}日(?:電|綜合外電報導|綜合外電|專電|外電報導|外電|報導)[）)]"
)
_LTN_DATELINE_RE = re.compile(r"^\s*[〔\[]([^〕\]]{0,40}?)[／/]([^〕\]／/]{0,10}?)報導[〕\]]")
_LTN_DATELINE_ALT_RE = re.compile(r"^\s*[〔\[]([^〕\]／/]{0,40}?)[／/]([^〕\]／/]{0,20}?)[〕\]]")

# 計分參數
W_TITLE = 10.0
W_DATELINE = 6.0
W_SUMMARY = 3.0
SUMMARY_CAP_PER_PLACE = 6.0
GENERIC_SUMMARY_FACTOR = 0.3
NATIONAL_GENERIC_FACTOR = 0.2
DISTRICT_BONUS = 2.5   # 略高於 FIRST_IN_TITLE_BONUS，讓「嘉義新港鄉」判為新港鄉而非嘉義市
FIRST_IN_TITLE_BONUS = 2.0
MIN_SCORE = 3.0
SUMMARY_SCAN_CHARS = 160


@dataclass(frozen=True)
class Mention:
    place: Place
    alias: str
    start: int
    end: int


@dataclass(frozen=True)
class GeoResult:
    place: Place | None
    alias: str | None
    basis: str | None  # "title" | "dateline" | "summary" | None

    @property
    def precision(self) -> str:
        if self.place is None:
            return "national"
        return "district" if self.place.level == "district" else "city"

    def to_fields(self) -> dict:
        if self.place is None:
            return {
                "region": "全國",
                "county": "全國",
                "matched_keyword": None,
                "lat": None,
                "lng": None,
                "geo_precision": "national",
                "geo_basis": None,
            }
        return {
            "region": self.place.name,
            "county": self.place.county,
            "matched_keyword": self.alias,
            "lat": round(self.place.lat, 5),
            "lng": round(self.place.lng, 5),
            "geo_precision": self.precision,
            "geo_basis": self.basis,
        }


NATIONAL = GeoResult(None, None, None)


def find_mentions(text: str) -> list[Mention]:
    """回傳文字中所有（非阻擋）地名出現處，依位置排序、互不重疊。"""
    out: list[Mention] = []
    for m in _PATTERN.finditer(text or ""):
        place = _ALIAS_TO_PLACE.get(m.group(0))
        if place is not None:
            out.append(Mention(place, m.group(0), m.start(), m.end()))
    return out


def split_dateline(summary: str) -> tuple[str | None, str]:
    """分離摘要開頭的記者電頭。

    回傳 ``(電頭中的地名文字或 None, 去除電頭後的摘要)``。
    """
    if not summary:
        return None, ""
    m = _CNA_DATELINE_RE.match(summary)
    if m:
        return m.group(1), summary[m.end():].lstrip()
    m = _LTN_DATELINE_RE.match(summary)
    if m:
        return m.group(2), summary[m.end():].lstrip()
    m = _LTN_DATELINE_ALT_RE.match(summary)
    if m and ("記者" in m.group(1) or "頻道" in m.group(1)):
        return m.group(2), summary[m.end():].lstrip()
    return None, summary


def _dateline_place(dateline_text: str | None) -> Mention | None:
    """電頭文字結尾處的地名（容許尾端多一個「縣／市」字）。"""
    if not dateline_text:
        return None
    text = dateline_text.strip()
    last = None
    for m in find_mentions(text):
        if m.end >= len(text) - 1:
            last = m
    return last


def locate(title: str, summary: str = "") -> GeoResult:
    """判定新聞的主要地點；無法可靠判定時回傳 :data:`NATIONAL`。"""
    dateline_text, body = split_dateline(summary)
    national_ctx = bool(NATIONAL_ENTITY_RE.search(title))

    best_alias: dict[Place, tuple[float, str]] = {}
    basis_weight: dict[Place, dict[str, float]] = {}
    title_start: dict[Place, int] = {}

    def add(m: Mention, weight: float, basis: str) -> None:
        if m.alias in TAIPEI_GENERIC_ALIASES:
            if basis == "summary":
                weight *= GENERIC_SUMMARY_FACTOR
            if national_ctx:
                weight *= NATIONAL_GENERIC_FACTOR
        bw = basis_weight.setdefault(m.place, {})
        bw[basis] = bw.get(basis, 0.0) + weight
        if best_alias.get(m.place, (-1.0, ""))[0] < weight:
            best_alias[m.place] = (weight, m.alias)
        if basis == "title":
            title_start[m.place] = min(title_start.get(m.place, m.start), m.start)

    for m in find_mentions(title):
        add(m, W_TITLE, "title")

    dl = _dateline_place(dateline_text)
    if dl is not None and dl.alias not in TAIPEI_GENERIC_ALIASES:
        add(dl, W_DATELINE, "dateline")

    for m in find_mentions(body[:SUMMARY_SCAN_CHARS]):
        add(m, W_SUMMARY, "summary")

    if not basis_weight:
        return NATIONAL

    # 摘要中的重複提及有上限，避免長摘要壓過標題
    scores: dict[Place, float] = {
        place: bw.get("title", 0.0)
        + bw.get("dateline", 0.0)
        + min(bw.get("summary", 0.0), SUMMARY_CAP_PER_PLACE)
        for place, bw in basis_weight.items()
    }

    # 先過門檻，再加分：被降權的泛稱台北不能靠加分翻身
    scores = {p: s for p, s in scores.items() if s >= MIN_SCORE}
    if not scores:
        return NATIONAL

    # 若具體鄉鎮區已入選，且同縣市（或「嘉義／新竹」這類縣市共用簡稱）也入選，
    # 讓具體區合併縣市分數，避免「嘉義新港鄉」反而被「嘉義市」蓋過。
    ambiguous_short = {"嘉義", "新竹"}
    districts = [p for p in scores if p.level == "district"]
    if districts:
        for city in [p for p in list(scores) if p.level == "city"]:
            city_alias = best_alias[city][1]
            matching = [
                d for d in districts
                if d.county == city.county
                or (city_alias in ambiguous_short and d.county.startswith(city_alias))
            ]
            if matching:
                target = max(matching, key=lambda d: (scores[d], -title_start.get(d, 10**6)))
                scores[target] += scores.pop(city)
                if city in title_start:
                    title_start[target] = min(title_start.get(target, 10**6), title_start[city])

    titled = {p: title_start[p] for p in scores if p in title_start}
    if titled:
        earliest = min(titled.values())
        for place, start in titled.items():
            if start == earliest:
                scores[place] += FIRST_IN_TITLE_BONUS

    for place in scores:
        if place.level == "district":
            scores[place] += DISTRICT_BONUS

    best = max(scores, key=lambda p: (scores[p], -title_start.get(p, 10**6)))

    bw = basis_weight[best]
    basis = "title" if "title" in bw else ("dateline" if "dateline" in bw else "summary")
    return GeoResult(best, best_alias[best][1], basis)


def locate_fields(title: str, summary: str = "") -> dict:
    return locate(title, summary).to_fields()
