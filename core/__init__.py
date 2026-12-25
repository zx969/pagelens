"""PageScope 核心模块：抓取、解析、清洗、分析。"""

from .fetcher import FetchError, FetchResult, crawl_site, fetch, normalize_url

__all__ = ["FetchError", "FetchResult", "crawl_site", "fetch", "normalize_url"]
