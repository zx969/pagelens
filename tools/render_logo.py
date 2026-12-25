"""把 assets/brand/logo.svg 渲染成各尺寸 PNG（透明底）。

用 Playwright + 本机 Edge 打开 SVG 后截图，omit_background=True 得到透明底。
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "assets" / "brand"

TARGETS = [
    ("logo-1024.png", 1024),
    ("logo-512.png", 512),
    ("logo-256.png", 256),
    ("favicon.png", 256),
    ("favicon-64.png", 64),
]


def main() -> None:
    svg_path = BRAND / "logo.svg"
    html = (
        "<html><head><style>html,body{margin:0;background:transparent}"
        "svg{display:block;width:100vw;height:100vh}</style></head><body>"
        + svg_path.read_text(encoding="utf-8")
        + "</body></html>"
    )
    tmp = BRAND / "_logo_page.html"
    tmp.write_text(html, encoding="utf-8")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        for name, size in TARGETS:
            page = browser.new_page(viewport={"width": size, "height": size}, device_scale_factor=1)
            page.goto(tmp.as_uri(), wait_until="load")
            page.wait_for_timeout(300)
            page.screenshot(path=str(BRAND / name), omit_background=True)
            page.close()
            print("wrote", name, size)
        browser.close()

    tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
