"""录一段 PageLens / 页镜 的产品演示视频。

做法：Playwright 打开目标站点（默认本地，可用环境变量 PAGELENS_BASE 指向线上），
注入一枚"鼠标指针"（录屏里看不到真实光标），脚本化地完成
输入网址 -> 点击 -> 等待抓取 -> 逐段滚动看图表 的完整动作，
把过程录成 webm，再用 imageio-ffmpeg 自带的 ffmpeg 转成 H.264 mp4。

用法：python tools/demo_video.py [目标网址] [输出名]
环境变量：
  PAGELENS_BASE  站点根地址，默认 http://127.0.0.1:8501/
                 录线上版：$env:PAGELENS_BASE="https://xxx.streamlit.app/"
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "assets" / "brand"

APP = os.environ.get("PAGELENS_BASE", "http://127.0.0.1:8501/")
TARGET_SITE = "python.org"
W, H = 1440, 900

# 录屏里可见的假光标：一个发光的小圆点 + 圆环
CURSOR_JS = """
(() => {
  if (window.top !== window.self) return;   // 只注入主文档，别污染图表 iframe
  const boot = () => {
    if (!document.documentElement) return setTimeout(boot, 16);
    if (window.__psCursor && window.__psCursor.isConnected) return;
    const el = document.createElement('div');
    el.style.cssText = `position:fixed;left:-40px;top:-40px;width:30px;height:30px;border-radius:50%;
      pointer-events:none;z-index:2147483647;transform:translate(-50%,-50%);
      background:radial-gradient(circle at 50% 50%, rgba(255,255,255,.95) 0 2.5px, rgba(94,234,212,.45) 3px 8px, transparent 9px);
      border:1px solid rgba(94,234,212,.6);box-shadow:0 0 22px rgba(94,234,212,.6);`;
    document.documentElement.appendChild(el);
    window.__psCursor = el;
    window.addEventListener('mousemove', (e) => {
      el.style.left = e.clientX + 'px';
      el.style.top = e.clientY + 'px';
    }, true);
  };
  boot();
})();
"""

# 开场品牌浮层：淡入 -> 停留 -> 淡出，让片子看起来像一个产品短片
INTRO_JS = """
(() => {
  if (window.top !== window.self) return;   // 只注入主文档
  const uri = '%LOGO%';
  const boot = () => {
    if (!document.documentElement) return setTimeout(boot, 16);
    if (window.__psIntro && window.__psIntro.isConnected) return;
    const el = document.createElement('div');
    el.style.cssText = `position:fixed;inset:0;z-index:2147483646;display:flex;flex-direction:column;
      align-items:center;justify-content:center;gap:20px;background:#06080f;
      transition:opacity .85s ease;`;
    el.innerHTML = `
      <img src="${uri}" style="width:104px;height:104px;filter:drop-shadow(0 0 42px rgba(94,234,212,.55))"/>
      <div style="display:flex;align-items:baseline;gap:12px;font-family:'Inter','Microsoft YaHei',sans-serif">
        <span style="font-size:30px;font-weight:600;letter-spacing:.04em;color:#f3f7ff">页镜</span>
        <span style="font-family:ui-monospace,monospace;font-size:12px;letter-spacing:.42em;color:#6f7b93">PAGELENS</span>
      </div>
      <div style="font-family:'Microsoft YaHei',sans-serif;font-size:14px;color:#8a93a8;letter-spacing:.06em">
        把任意一个网址，拆成可读的数据
      </div>`;
    document.documentElement.appendChild(el);
    window.__psIntro = el;
  };
  boot();
})();
"""


def smooth_scroll(page, dy: int, steps: int = 18, delay: int = 22) -> None:
    """用滚轮小步滚动，录出来接近真人滚动的手感。"""
    if dy == 0:
        return
    step = dy / steps
    for _ in range(steps):
        page.mouse.wheel(0, step)
        page.wait_for_timeout(delay)


def glide(page, x: int, y: int, steps: int = 24) -> None:
    page.mouse.move(x, y, steps=steps)
    page.wait_for_timeout(120)


def main() -> int:
    out_name = sys.argv[2] if len(sys.argv) > 2 else "pagelens-demo"
    target = sys.argv[1] if len(sys.argv) > 1 else TARGET_SITE
    raw_dir = Path(tempfile.mkdtemp(prefix="ps_video_"))
    logo_uri = "data:image/png;base64," + __import__("base64").b64encode(
        (BRAND / "logo-256.png").read_bytes()
    ).decode("ascii")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        ctx = browser.new_context(
            viewport={"width": W, "height": H},
            record_video_dir=str(raw_dir),
            record_video_size={"width": W, "height": H},
            device_scale_factor=1,
        )
        page = ctx.new_page()
        page.add_init_script(
            CURSOR_JS + "\n" + INTRO_JS.replace("%LOGO%", logo_uri)
        )
        page.goto(APP, wait_until="domcontentloaded", timeout=180_000)
        page.wait_for_selector(".ps-h1", timeout=180_000)
        page.wait_for_timeout(1800)
        page.evaluate("window.__psIntro.style.opacity = '0'")
        page.wait_for_timeout(900)
        page.evaluate("window.__psIntro.remove()")
        page.wait_for_timeout(500)
        page.evaluate(CURSOR_JS)  # 兜底：确保录屏里有可见光标
        print("cursor ready:", page.evaluate("!!window.__psCursor && window.__psCursor.isConnected"))

        # 1. 光标移到输入框，慢慢敲网址
        box = page.locator('div[data-testid="stTextInput"] input').first.bounding_box()
        glide(page, int(box["x"] + 220), int(box["y"] + box["height"] / 2))
        page.click('div[data-testid="stTextInput"] input')
        page.wait_for_timeout(300)
        page.keyboard.type(target, delay=95)
        page.wait_for_timeout(700)

        # 2. 移到按钮、按下
        btn = page.locator('div[data-testid="stButton"] button').first.bounding_box()
        glide(page, int(btn["x"] + btn["width"] / 2), int(btn["y"] + btn["height"] / 2))
        page.wait_for_timeout(450)
        page.mouse.down()
        page.wait_for_timeout(110)
        page.mouse.up()

        # 3. 等抓取 + 首屏图表出来（线上实例冷启动 + 抓取，给足时间）
        page.wait_for_selector("text=页面体检", timeout=180_000)
        page.wait_for_timeout(2600)
        glide(page, W // 2, H - 160, steps=18)
        page.wait_for_timeout(1400)

        # 4. 逐段滚动，每段停一下让图表动起来
        anchors = page.eval_on_selector_all(
            ".ps-sec", "els => els.map(e => e.getBoundingClientRect().top + window.scrollY)"
        )
        for idx, top in enumerate(anchors):
            current = page.evaluate("window.scrollY")
            smooth_scroll(page, int(top - 120 - current))
            page.wait_for_timeout(2400)

            # 在"结构解剖"这一段把光标移到环形图上，让 tooltip 自己弹出来
            if idx == 1:
                try:
                    boxes = page.eval_on_selector_all(
                        "iframe",
                        """els => els.map(e => { const r = e.getBoundingClientRect();
                             return {x: r.x, y: r.y, w: r.width, h: r.height}; })""",
                    )
                    visible = [b for b in boxes if b["h"] > 120 and 0 <= b["y"] <= 700]
                    if visible:
                        target = visible[0]
                        glide(
                            page,
                            int(target["x"] + target["w"] * 0.5),
                            int(target["y"] + target["h"] * 0.22),
                            steps=30,
                        )
                        page.wait_for_timeout(2200)
                        page.mouse.wheel(0, 1)
                except Exception:
                    pass

        # 5. 滚到底看明细与页脚
        bottom = page.evaluate("document.body.scrollHeight - window.innerHeight")
        current = page.evaluate("window.scrollY")
        smooth_scroll(page, int(bottom - current), steps=26, delay=26)
        page.wait_for_timeout(2600)

        video = page.video.path()
        ctx.close()
        browser.close()

    webm = Path(video)
    raw_out = BRAND / f"{out_name}.webm"
    shutil.copyfile(webm, raw_out)
    print("webm:", raw_out, round(raw_out.stat().st_size / 1e6, 2), "MB")

    mp4 = BRAND / f"{out_name}.mp4"
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [
        ff, "-y", "-i", str(raw_out),
        "-vf", "scale=1440:900:flags=lanczos,fps=30",
        "-c:v", "libx264", "-preset", "slow", "-crf", "21",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-an", str(mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("mp4:", mp4, round(mp4.stat().st_size / 1e6, 2), "MB")
    shutil.rmtree(raw_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
