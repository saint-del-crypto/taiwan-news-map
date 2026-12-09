"""Taiwan News Map 資料管線的命令列入口。

用法::

    python3 scraper.py            # 抓取並更新 data/
    python3 scraper.py --dry-run  # 只抓取、統計，不寫檔

實作位於 ``newsmap/`` 套件（僅使用標準函式庫）。
"""

import sys

from newsmap.pipeline import main

if __name__ == "__main__":
    sys.exit(main())
