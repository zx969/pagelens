"""网络爬虫模块：URL 规整、单页抓取、站点浅爬。

设计要点
--------
1. 只用一个 ``requests.Session``，复用连接、带上浏览器 UA，降低被拒率。
2. 抓取失败可分三类：网络异常、HTTP 状态异常、内容类型不是 HTML，统一抛 ``FetchError``。
3. 站点浅爬按广度优先进行，限制同域、限制页数、默认遵守 robots.txt、页面之间留礼貌间隔。
"""

from __future__ import annotations

import logging
import re
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Iterable, Optional
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests

log = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 PageScope/1.0"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Connection": "keep-alive",
}

HTML_TYPES = ("text/html", "application/xhtml", "application/xml", "text/plain")
MAX_BYTES = 6 * 1024 * 1024  # 单页最多读 6MB，避免超大页面拖垮内存


class FetchError(RuntimeError):
    """抓取失败时抛出，message 直接可以展示给用户。"""


# --------------------------------------------------------------------------- #
# URL 工具
# --------------------------------------------------------------------------- #
def normalize_url(raw: str) -> str:
    """补全协议、去掉多余空白和锚点，返回一个干净的 URL。

    >>> normalize_url("example.com")
    'https://example.com'
    """
    if raw is None:
        raise ValueError("请输入要分析的网址")
    text = str(raw).strip().strip("<>\"'")
    if not text:
        raise ValueError("请输入要分析的网址")
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", text):
        text = "https://" + text
    parsed = urlparse(text)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("只支持 http / https 开头的网址")
    host = parsed.hostname or ""
    if not host:
        raise ValueError("网址格式不正确，缺少域名")
    if "." not in host and host not in ("localhost",):
        raise ValueError("网址格式不正确，域名看起来不完整")
    return urldefrag(parsed.geturl())[0]


def is_valid_url(url: str) -> bool:
    try:
        normalize_url(url)
        return True
    except ValueError:
        return False


def same_site(a: str, b: str) -> bool:
    """判断两个 URL 是否同域（忽略 www 前缀）。"""
    ha = (urlparse(a).hostname or "").lower().removeprefix("www.")
    hb = (urlparse(b).hostname or "").lower().removeprefix("www.")
    return ha == hb and ha != ""


def absolute_url(base: str, href: str) -> Optional[str]:
    """把页面里的相对链接补成绝对链接，丢掉 javascript: / # 这类无效目标。"""
    if not href:
        return None
    href = href.strip()
    if href.startswith(("javascript:", "mailto:", "tel:", "data:")):
        return None
    if href.startswith("#"):
        return None
    try:
        target = urljoin(base, href)
    except ValueError:
        return None
    parsed = urlparse(target)
    if parsed.scheme not in ("http", "https"):
        return None
    return urldefrag(target)[0]


# --------------------------------------------------------------------------- #
# 抓取
# --------------------------------------------------------------------------- #
@dataclass
class FetchResult:
    """一次成功抓取的结果。"""

    url: str
    final_url: str
    status_code: int
    html: str
    encoding: str
    elapsed: float          # 秒
    size_bytes: int         # 原始响应体大小
    content_type: str = "text/html"
    from_cache: bool = False

    @property
    def elapsed_ms(self) -> int:
        return int(round(self.elapsed * 1000))


def build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(DEFAULT_HEADERS)
    return session


def fetch(
    url: str,
    timeout: float = 15.0,
    retries: int = 1,
    session: Optional[requests.Session] = None,
    backoff: float = 0.8,
) -> FetchResult:
    """抓取单个页面。失败抛 ``FetchError``，5xx 与超时会自动重试。"""
    url = normalize_url(url)
    sess = session or build_session()
    last_error = ""

    for attempt in range(retries + 1):
        started = time.perf_counter()
        try:
            resp = sess.get(url, timeout=timeout, allow_redirects=True)
        except requests.exceptions.Timeout:
            last_error = f"请求超时（>{timeout:g} 秒）"
        except requests.exceptions.SSLError:
            raise FetchError("目标站点 SSL 证书校验失败，无法建立安全连接")
        except requests.exceptions.ConnectionError:
            last_error = "无法连接到该站点，请检查网址是否正确或网络是否可达"
        except requests.exceptions.RequestException as exc:  # 兜底
            last_error = f"请求失败：{exc.__class__.__name__}"
        else:
            elapsed = time.perf_counter() - started

            if resp.status_code >= 500 and attempt < retries:
                last_error = f"服务端返回 {resp.status_code}"
            elif resp.status_code >= 400:
                raise FetchError(_status_message(resp.status_code))
            else:
                content_type = resp.headers.get("Content-Type", "").lower()
                if not any(t in content_type for t in HTML_TYPES) and content_type:
                    raise FetchError(f"该地址返回的不是网页内容（{content_type.split(';')[0]}）")
                raw = resp.content[:MAX_BYTES]
                encoding = _guess_encoding(resp, raw)
                try:
                    html = raw.decode(encoding, errors="replace")
                except LookupError:
                    html = raw.decode("utf-8", errors="replace")
                return FetchResult(
                    url=url,
                    final_url=resp.url,
                    status_code=resp.status_code,
                    html=html,
                    encoding=encoding,
                    elapsed=elapsed,
                    size_bytes=len(resp.content),
                    content_type=content_type or "text/html",
                )

        if attempt < retries:
            time.sleep(backoff * (attempt + 1))

    raise FetchError(last_error or "抓取失败，请稍后重试")


def _status_message(code: int) -> str:
    mapping = {
        401: "目标页面需要登录或授权（401）",
        403: "目标站点拒绝访问（403），可能开启了反爬限制",
        404: "页面不存在（404），请检查网址",
        429: "请求过于频繁被限流（429），请稍后再试",
    }
    return mapping.get(code, f"目标页面返回异常状态码 {code}")


def _guess_encoding(resp: requests.Response, raw: bytes) -> str:
    """encoding 优先看响应头，其次看页面 meta，最后交给 chardet 猜。"""
    header_encoding = (resp.encoding or "").lower()
    if header_encoding and header_encoding not in ("iso-8859-1", "ascii"):
        return header_encoding
    head = raw[:2048].decode("ascii", errors="ignore").lower()
    match = re.search(r'charset=["\']?([\w-]+)', head)
    if match:
        return match.group(1)
    return resp.apparent_encoding or "utf-8"


# --------------------------------------------------------------------------- #
# 站点浅爬
# --------------------------------------------------------------------------- #
@dataclass
class CrawlReport:
    """一次扫描的完整产物。"""

    root_url: str
    pages: list[FetchResult] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)  # (url, 原因)
    blocked_by_robots: int = 0

    @property
    def total_bytes(self) -> int:
        return sum(p.size_bytes for p in self.pages)

    @property
    def total_elapsed(self) -> float:
        return sum(p.elapsed for p in self.pages)


def robots_allows(url: str, session: Optional[requests.Session] = None, timeout: float = 6.0) -> bool:
    """按 robots.txt 判断是否可以抓取。取不到 robots.txt 时默认放行。"""
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    parser = RobotFileParser()
    parser.set_url(robots_url)
    try:
        resp = (session or build_session()).get(robots_url, timeout=timeout)
        if resp.status_code >= 400 or not resp.text.strip():
            return True
        parser.parse(resp.text.splitlines())
        return parser.can_fetch(DEFAULT_HEADERS["User-Agent"], url)
    except requests.exceptions.RequestException:
        return True


def crawl_site(
    start_url: str,
    max_pages: int = 1,
    timeout: float = 15.0,
    delay: float = 0.6,
    respect_robots: bool = True,
    session: Optional[requests.Session] = None,
    progress: Optional[callable] = None,
) -> CrawlReport:
    """从 ``start_url`` 出发做广度优先浅爬，最多 ``max_pages`` 个同域页面。

    ``progress`` 是一个可选回调 ``fn(done, total, url)``，用于前端展示进度。
    """
    start_url = normalize_url(start_url)
    sess = session or build_session()
    report = CrawlReport(root_url=start_url)
    queue: deque[str] = deque([start_url])
    seen: set[str] = {start_url}
    robots_cache: dict[str, bool] = {}

    while queue and len(report.pages) < max_pages:
        current = queue.popleft()

        if respect_robots:
            host = urlparse(current).netloc
            if host not in robots_cache:
                robots_cache[host] = robots_allows(current, sess, timeout=min(timeout, 8))
            if not robots_cache[host]:
                report.blocked_by_robots += 1
                report.errors.append((current, "robots.txt 不允许抓取该路径"))
                continue

        if progress:
            progress(len(report.pages), max_pages, current)

        try:
            result = fetch(current, timeout=timeout, retries=1, session=sess)
        except FetchError as exc:
            report.errors.append((current, str(exc)))
            continue
        report.pages.append(result)

        if len(report.pages) >= max_pages:
            break

        # 从刚抓到的页面里挑同域链接继续排队
        for link in extract_candidate_links(result.html, result.final_url):
            if link in seen or len(seen) >= max_pages * 8:
                continue
            seen.add(link)
            queue.append(link)

        if queue and delay:
            time.sleep(delay)

    if not report.pages:
        reason = report.errors[0][1] if report.errors else "没有抓到任何页面"
        raise FetchError(reason)
    return report


def extract_candidate_links(html: str, base_url: str) -> Iterable[str]:
    """粗筛页面里的同域链接，只用于浅爬排队，正式解析在 parser 里做。"""
    hrefs = re.findall(r'href=["\']([^"\']+)["\']', html, flags=re.I)
    for href in hrefs:
        target = absolute_url(base_url, href)
        if target and same_site(base_url, target):
            yield target
