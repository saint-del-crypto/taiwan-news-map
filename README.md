# 台灣新聞地圖・即時時間軸（Taiwan News Map）

彙整台灣主要公開新聞 RSS / Atom 來源，將具備明確事件地點的新聞標記在互動聚合地圖上，並將全國性／非單一地點的新聞分流至「全國焦點」時間軸，支援每日歷史封存與真實時間軸播放。

## 功能特色

- **語意化地理定位（`newsmap/geo.py` + `newsmap/gazetteer.py`）**
  - 區分「記者發稿電頭」與「事件發生地點」，台北發稿的中央機構（總統府、行政院、立法院、金管會、台積電股價等）歸為**全國焦點**，不強塞到台北市。
  - 支援全台 22 縣市與主要鄉鎮市區、地標最長匹配與層級加權（具體鄉鎮區優於縣市泛稱），並內建阻擋詞（如「高市早苗」「台北時間」「淡水魚」等）避免假陽性。
  - 座標為確定性中心點（無亂數偏移），定位精度清楚區分為 `district`、`city`、`national`。
- **穩健資料管線（`newsmap/`）**
  - 支援 RSS 2.0 與 Atom（中央社 6 分類、自由時報即時、公視新聞網、ETtoday 即時、Google 新聞台灣）。
  - 字元 bigram Dice 相似度 + 12 小時視窗跨來源去重，優先保留原始媒體，重複報導收錄於 `sources`。
  - 每日歷史封存（`data/archive/YYYY-MM-DD.json` + `index.json`，自動保留 30 天）與近 72 小時視窗（`data/news.json`）。
  - 抓取重試與失敗保護：成功來源低於門檻時拒絕覆蓋舊檔，並回傳非零結束碼通知 CI。
- **互動地圖與時間軸前端（`index.html`, `styles.css`, `app.js`）**
  - `Leaflet.markercluster` 圖釘聚合、差量更新、O(1) 選取與自動展開聚合群組。
  - 真實時間戳記時間軸（跨日不混雜）、事件密度 Sparkline、播放速度切換（`0.5x` / `1x` / `2x`）與流暢動畫（支援 `prefers-reduced-motion`）。
  - 支援 Esri 地形圖／極簡灰階與內政部國土測繪中心（NLSC）台灣電子地圖切換（附自動備援）、來源健康狀態彈窗、鍵盤上下鍵瀏覽。

## 專案結構

```text
.
├── index.html                   # 主頁面
├── styles.css                   # 版面與動畫樣式
├── app.js                       # 互動地圖與時間軸邏輯
├── scraper.py                   # 資料管線 CLI 入口
├── newsmap/                     # 僅用 Python 標準函式庫
│   ├── config.py                # 來源清單、視窗與門檻設定
│   ├── gazetteer.py             # 台灣 22 縣市、區鄉鎮與阻擋詞
│   ├── geo.py                   # 電頭分離與地理計分定位
│   ├── classify.py              # URL 規則 + 多字詞分類器
│   ├── feeds.py                 # RSS / Atom 抓取、重試與清洗
│   ├── dedupe.py                # 跨來源相似度去重
│   ├── store.py                 # 每日封存、索引與防無意義寫檔
│   └── pipeline.py              # 主流程與錯誤保護
├── tests/                       # 單元測試（unittest）
├── data/
│   ├── news.json                # 近 72 小時事件
│   └── archive/                 # 每日封存與 index.json
└── .github/workflows/
    ├── update-news.yml          # 定時抓取與 rebase-retry 推送
    └── ci.yml                   # 單元測試 CI
```

## 本機執行

僅需 Python 3.12+（無需安裝任何第三方套件）：

```bash
# 1. 執行單元測試
python3 -m unittest discover -s tests -v

# 2. 更新新聞資料（加 --dry-run 可只檢視統計不寫檔）
python3 scraper.py

# 3. 啟動本機靜態伺服器預覽網頁
python3 -m http.server 8000
```

## 資料來源與免責聲明

本專案僅透過各媒體公開提供之 RSS / Atom 訂閱抓取新聞標題、簡短摘要與發布時間，所有項目皆直接連結回原始媒體網站，不重製或儲存新聞全文。各來源著作權歸原媒體所有；若需調整抓取頻率或移除特定來源，請修改 `newsmap/config.py` 中的 `RSS_FEEDS`。
