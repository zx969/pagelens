"""用本机 Edge（playwright channel=msedge）给应用截一张预览图。

不参与部署，仅用于本地验收 / README 配图：
    python tools/screenshot.py http://127.0.0.1:8501/?url=https://www.python.org assets/preview-landing.png
"""

from __future__ import annotations

import sys

from playwright.sync_api import sync_playwright


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8501"
    out = sys.argv[2] if len(sys.argv) > 2 else "preview.png"
    height = int(sys.argv[3]) if len(sys.argv) > 3 else 1000

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": height}, device_scale_factor=1)
        page.goto(url, wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(9000)  # 等 ECharts 从 CDN 加载并完成入场动画
        page.screenshot(path=out, full_page=True)
        print(f"saved {out}")
        browser.close()


if __name__ == "__main__":
    main()
