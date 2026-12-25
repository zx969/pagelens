"""证据截图：在 streamlit-echarts 通道下，tooltip（JsCode 写的函数）确实会弹出。"""

from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8501/?url=https://www.python.org&pages=1"
OUT = r"assets\brand\evidence-echarts-tooltip.png"

with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    pg = b.new_page(viewport={"width": 1320, "height": 820}, device_scale_factor=1.5)
    pg.goto(URL, wait_until="networkidle")
    pg.wait_for_timeout(12000)

    pg.evaluate(
        """() => { const els = [...document.querySelectorAll('.ps-sec h3')];
             const t = els.find(e => e.textContent.includes('结构解剖')); if (t) t.scrollIntoView({block:'start'}); }"""
    )
    pg.wait_for_timeout(2500)

    box = pg.evaluate(
        """() => { const fr = [...document.querySelectorAll('iframe')]
              .map(f => ({f, r: f.getBoundingClientRect()}))
              .filter(o => o.r.top > 100 && o.r.bottom < window.innerHeight + 50 && o.r.height > 150)
              .sort((a, b) => a.r.left - b.r.left);
            if (!fr.length) return null;
            const r = fr[0].r; return {x: r.x, y: r.y, w: r.width, h: r.height}; }"""
    )
    print("目标图表 iframe:", box)
    if box:
        import math

        cx, cy = box["w"] * 0.5, box["h"] * 0.44  # 与 composition_donut 的 center 对齐
        r = min(box["w"], box["h"]) * 0.30  # 落在圆环上（内 48% / 外 72% 之间）
        for ang in (196, 208, 184):
            px = box["x"] + cx + r * math.cos(math.radians(ang))
            py = box["y"] + cy + r * math.sin(math.radians(ang))
            pg.mouse.move(px, py, steps=18)
            pg.wait_for_timeout(900)
        pg.wait_for_timeout(600)
    pg.screenshot(path=OUT)
    print("saved", OUT)
    b.close()
