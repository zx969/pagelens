"""爬虫模块单测：URL 处理、抓取重试、失败分类、站点浅爬。"""

from __future__ import annotations

import pytest
import requests

from core import fetcher


# --------------------------------------------------------------------------- #
# URL 规整
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "raw, expected",
    [
        ("example.com", "https://example.com"),
        ("  https://example.com/path#anchor  ", "https://example.com/path"),
        ("http://example.com/a?b=1", "http://example.com/a?b=1"),
        ("www.example.com/news/", "https://www.example.com/news/"),
    ],
)
def test_normalize_url(raw, expected):
    assert fetcher.normalize_url(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", "ftp://example.com", "https://", "随便一段文字"])
def test_normalize_url_rejects_bad_input(raw):
    with pytest.raises(ValueError):
        fetcher.normalize_url(raw)


def test_is_valid_url_and_same_site():
    assert fetcher.is_valid_url("example.com")
    assert not fetcher.is_valid_url("not a url")
    assert fetcher.same_site("https://example.com/a", "https://www.example.com/b")
    assert not fetcher.same_site("https://example.com", "https://other.com")


def test_absolute_url_handles_relative_and_junk():
    base = "https://example.com/blog/post"
    assert fetcher.absolute_url(base, "/about") == "https://example.com/about"
    assert fetcher.absolute_url(base, "sub/page") == "https://example.com/blog/sub/page"
    assert fetcher.absolute_url(base, "javascript:void(0)") is None
    assert fetcher.absolute_url(base, "#top") is None


# --------------------------------------------------------------------------- #
# 伪造响应，测抓取逻辑本身
# --------------------------------------------------------------------------- #
class FakeResponse:
    def __init__(self, status_code=200, content=b"<html><body>hi</body></html>", headers=None, url="https://example.com/"):
        self.status_code = status_code
        self.content = content
        self.headers = headers or {"Content-Type": "text/html; charset=utf-8"}
        self.url = url
        self.encoding = "utf-8"
        self.apparent_encoding = "utf-8"


class FakeSession:
    """按顺序返回预设响应，用来验证重试与错误分类。"""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0
        self.headers = {}

    def get(self, url, **kwargs):
        self.calls += 1
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_fetch_success_returns_result():
    session = FakeSession([FakeResponse(content="<html>你好</html>".encode())])
    result = fetcher.fetch("https://example.com", session=session)
    assert result.status_code == 200
    assert "你好" in result.html
    assert result.size_bytes > 0
    assert result.elapsed >= 0


def test_fetch_404_raises_friendly_error():
    session = FakeSession([FakeResponse(status_code=404)])
    with pytest.raises(fetcher.FetchError) as exc:
        fetcher.fetch("https://example.com/missing", session=session, retries=0)
    assert "404" in str(exc.value)


def test_fetch_retries_on_500_then_succeeds():
    session = FakeSession([FakeResponse(status_code=500), FakeResponse(status_code=200)])
    result = fetcher.fetch("https://example.com", session=session, retries=1, backoff=0)
    assert session.calls == 2
    assert result.status_code == 200


def test_fetch_timeout_raises_after_retries():
    session = FakeSession([requests.exceptions.Timeout(), requests.exceptions.Timeout()])
    with pytest.raises(fetcher.FetchError) as exc:
        fetcher.fetch("https://example.com", session=session, retries=1, backoff=0)
    assert "超时" in str(exc.value)
    assert session.calls == 2


def test_fetch_rejects_non_html():
    session = FakeSession([FakeResponse(headers={"Content-Type": "image/png"})])
    with pytest.raises(fetcher.FetchError):
        fetcher.fetch("https://example.com/logo.png", session=session)


def test_encoding_fallback_uses_meta_charset():
    body = '<html><head><meta charset="gb2312"></head><body>中文</body></html>'.encode("gb2312")
    response = FakeResponse(content=body, headers={"Content-Type": "text/html"})
    response.encoding = "ISO-8859-1"
    session = FakeSession([response])
    result = fetcher.fetch("https://example.com", session=session)
    assert "中文" in result.html


# --------------------------------------------------------------------------- #
# 真实 HTTP 的浅爬
# --------------------------------------------------------------------------- #
def test_crawl_single_page(site_url):
    report = fetcher.crawl_site(site_url, max_pages=1, respect_robots=False)
    assert len(report.pages) == 1
    assert report.total_bytes > 0
    assert report.pages[0].status_code == 200


def test_crawl_follows_internal_links(site_url):
    report = fetcher.crawl_site(site_url, max_pages=3, respect_robots=False, delay=0)
    urls = {page.final_url for page in report.pages}
    assert len(report.pages) == 3
    assert any("about.html" in url for url in urls)


def test_crawl_reports_error_for_bad_host():
    with pytest.raises(fetcher.FetchError):
        fetcher.crawl_site("http://127.0.0.1:1/", max_pages=1, timeout=2, respect_robots=False)
