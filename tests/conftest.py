"""pytest 公共夹具：起一个本地静态站点，让"端到端抓取"不依赖外网。"""

from __future__ import annotations

import functools
import http.server
import socket
import socketserver
import threading
from pathlib import Path

import pytest

FIXTURE_SITE = Path(__file__).parent / "fixtures" / "site"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    """本地测试服务的静态文件处理器：关掉访问日志，避免污染 pytest 输出。"""

    def log_message(self, *args, **kwargs):  # noqa: D102
        pass


@pytest.fixture(scope="session")
def site_url():
    """把 tests/fixtures/site 用一个临时 HTTP 服务跑起来，返回首页 URL。"""
    handler = functools.partial(QuietHandler, directory=str(FIXTURE_SITE))
    port = _free_port()
    httpd = socketserver.TCPServer(("127.0.0.1", port), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}/index.html"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)


@pytest.fixture(scope="session")
def index_html() -> str:
    return (FIXTURE_SITE / "index.html").read_text(encoding="utf-8")
