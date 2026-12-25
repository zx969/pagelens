"""把整页报告截图裁成落地页用的"产品首屏"展示图（JPEG，控制内联体积）。

输入：assets/preview-report.png（tools/screenshot.py 整页截图产物）
输出：assets/brand/hero-shot.jpg
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "assets" / "preview-report.png"
DST = ROOT / "assets" / "brand" / "hero-shot.jpg"

# 只保留顶部 1560px：顶栏 + 输入条 + 站点条 + KPI + 体检段，信息密度最高
CROP_H = 1560
TARGET_W = 1080


def main() -> int:
    im = Image.open(SRC).convert("RGB")
    w, h = im.size
    im = im.crop((0, 0, w, min(CROP_H, h)))
    ratio = TARGET_W / im.width
    im = im.resize((TARGET_W, int(im.height * ratio)), Image.LANCZOS)
    im.save(DST, "JPEG", quality=84, optimize=True, progressive=True)
    print(f"saved {DST} {im.size} {DST.stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
