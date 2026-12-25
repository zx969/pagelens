"""合成一张品牌板：标志 + 名字 + 配色 + 图标位，用来一眼交代整套视觉。"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "assets" / "brand"

W, H = 1600, 1000
BG = (6, 8, 15)
INK = (233, 237, 247)
MUTED = (138, 147, 168)
FAINT = (95, 107, 129)
TEAL = (94, 234, 212)
INDIGO = (139, 147, 255)
PINK = (255, 122, 182)
AMBER = (255, 196, 107)
SKY = (89, 194, 255)

FONT_CN = "C:/Windows/Fonts/msyhbd.ttc"
FONT_CN_REG = "C:/Windows/Fonts/msyh.ttc"
FONT_MONO = "C:/Windows/Fonts/consola.ttf"


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def glow(base: np.ndarray, cx: float, cy: float, radius: float, color, strength: float) -> None:
    """在 float 画布上叠一团径向光。"""
    yy, xx = np.mgrid[0:H, 0:W]
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    mask = np.clip(1 - dist / radius, 0, 1) ** 2.1
    for i in range(3):
        base[..., i] += mask * color[i] * strength


def spaced(draw: ImageDraw.ImageDraw, xy, text: str, fnt, fill, tracking: float) -> float:
    """带字间距的绘制，返回结束 x。"""
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=fnt, fill=fill)
        x += draw.textlength(ch, font=fnt) + tracking
    return x


def main() -> None:
    canvas = np.zeros((H, W, 3), dtype=np.float32)
    canvas[..., 0], canvas[..., 1], canvas[..., 2] = BG

    glow(canvas, W * 0.12, -80, 900, TEAL, 0.13)
    glow(canvas, W * 0.92, 60, 820, INDIGO, 0.15)
    glow(canvas, W * 0.55, H * 1.05, 780, PINK, 0.05)

    img = Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(img, "RGBA")

    # 顶部细线
    for i in range(W):
        t = abs(i - W / 2) / (W / 2)
        alpha = int(150 * (1 - t) ** 1.6)
        draw.point((i, 0), fill=(*TEAL, alpha))

    # 标志
    mark = Image.open(BRAND / "logo-512.png").convert("RGBA").resize((230, 230), Image.LANCZOS)
    img.paste(mark, (110, 120), mark)

    # 名字
    spaced(draw, (392, 150), "页镜", font(FONT_CN, 92), INK, 6)
    spaced(draw, (404, 262), "PAGELENS", font(FONT_MONO, 22), (111, 123, 147), 13)

    draw.text((110, 402), "把任意一个网址，拆成可读的数据", font=font(FONT_CN_REG, 30), fill=MUTED)
    draw.text(
        (110, 448),
        "抓取 · 清洗 · 分词 · 八种可视化 · 可下载明细",
        font=font(FONT_CN_REG, 21),
        fill=FAINT,
    )

    # 右侧标志释义
    draw.text((1080, 176), "THE MARK", font=font(FONT_MONO, 15), fill=(90, 100, 120))
    draw.text((1080, 214), "一页纸 × 一枚镜片", font=font(FONT_CN_REG, 24), fill=(200, 208, 224))
    draw.text((1080, 256), "交叠的那一块，就是被看见的部分。", font=font(FONT_CN_REG, 20), fill=FAINT)
    draw.line([(1080, 310), (1470, 310)], fill=(255, 255, 255, 22), width=1)
    draw.text((1080, 330), "标志与图表共用同一套渐变，", font=font(FONT_CN_REG, 19), fill=FAINT)
    draw.text((1080, 360), "因此同屏出现时是一个系统。", font=font(FONT_CN_REG, 19), fill=FAINT)

    # 分隔线
    draw.line([(110, 512), (W - 110, 512)], fill=(255, 255, 255, 26), width=1)

    # 图标位：深色圆角方块里放标志（像 App 图标）
    tile = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    td.rounded_rectangle([0, 0, 299, 299], radius=72, fill=(12, 16, 28, 255))
    td.rounded_rectangle([0, 0, 299, 299], radius=72, outline=(255, 255, 255, 22), width=2)
    inner = Image.open(BRAND / "logo-512.png").convert("RGBA").resize((196, 196), Image.LANCZOS)
    tile.paste(inner, (52, 52), inner)
    img.paste(tile, (110, 560), tile)
    draw.text((110, 886), "APP ICON", font=font(FONT_MONO, 16), fill=(90, 100, 120))
    draw.text((110, 912), "512 × 512 / 透明底", font=font(FONT_CN_REG, 16), fill=(90, 100, 120))

    # 配色
    swatches = [
        ("#5EEAD4", TEAL, "主色 · Teal"),
        ("#8B93FF", INDIGO, "辅色 · Indigo"),
        ("#FF7AB6", PINK, "强调 · Pink"),
        ("#FFC46B", AMBER, "警示 · Amber"),
        ("#59C2FF", SKY, "数据 · Sky"),
    ]
    x0, y0, sw, gap = 470, 560, 176, 22
    for i, (hexv, col, name) in enumerate(swatches):
        x = x0 + i * (sw + gap)
        draw.rounded_rectangle([x, y0, x + sw, y0 + 96], radius=18, fill=(*col, 255))
        draw.text((x, y0 + 116), hexv, font=font(FONT_MONO, 17), fill=(160, 170, 190))
        draw.text((x, y0 + 142), name, font=font(FONT_CN_REG, 16), fill=(90, 100, 120))

    draw.text((470, 886), "深色数据台", font=font(FONT_CN_REG, 17), fill=(90, 100, 120))
    draw.text((470, 914), "底色 #06080F · 玻璃卡片 + 1px 极细描边", font=font(FONT_CN_REG, 16), fill=(90, 100, 120))

    # 右下角落款
    sign = "PAGELENS v1.0"
    w = draw.textlength(sign, font=font(FONT_MONO, 18))
    draw.text((W - 110 - w, 900), sign, font=font(FONT_MONO, 18), fill=(70, 80, 100))

    out = BRAND / "brand-board.png"
    img.save(out)
    print("saved", out, img.size)


if __name__ == "__main__":
    main()
