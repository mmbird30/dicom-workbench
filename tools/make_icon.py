"""生成程序图标（PNG / ICO）与界面用的小图标。运行：python tools/make_icon.py

图标方案 A「拼图 → 层叠」：品牌紫底板上三层斜置切片，顶层带十字分格。
几何以 64×64 网格设计（与 docs/design/mockup.html 中的 SVG 一致），这里放大 16 倍绘制后缩放。
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ASSETS = Path(__file__).resolve().parents[1] / "dicom_workbench" / "assets"
K = 16                      # 64 网格 → 1024 像素
S = 64 * K
BRAND = (131, 0, 216)
GRAD_A, GRAD_B = (148, 24, 240), (106, 0, 180)


def _layer():
    return Image.new("RGBA", (S, S), (0, 0, 0, 0))


def make_icon() -> Image.Image:
    # 圆角底板 + 对角渐变
    t = (np.add.outer(np.arange(S), np.arange(S)) / (2 * S - 2))[..., None]
    grad = (np.array(GRAD_A) * (1 - t) + np.array(GRAD_B) * t).astype(np.uint8)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((2 * K, 2 * K, 62 * K, 62 * K), radius=14 * K, fill=255)
    icon = _layer()
    icon.paste(Image.fromarray(grad, "RGB"), (0, 0), mask)

    def slab(y, alpha, grid=False):
        lay = _layer()
        d = ImageDraw.Draw(lay)
        pts = [(12, y), (32, y - 9.5), (52, y), (32, y + 9.5)]
        d.polygon([(x * K, yy * K) for x, yy in pts], fill=(255, 255, 255, int(255 * alpha)))
        if grid:
            w = int(2.2 * K)
            for (x0, y0), (x1, y1) in (((22, y - 4.75), (42, y + 4.75)), ((42, y - 4.75), (22, y + 4.75))):
                d.line((x0 * K, y0 * K, x1 * K, y1 * K), fill=BRAND + (255,), width=w)
                for x, yy in ((x0, y0), (x1, y1)):
                    r = w / 2
                    d.ellipse((x * K - r, yy * K - r, x * K + r, yy * K + r), fill=BRAND + (255,))
        return lay

    for y, a, g in ((43, .38, False), (35, .66, False), (25, 1.0, True)):
        icon = Image.alpha_composite(icon, slab(y, a, g))
    return icon


def svg(path: Path, body: str):
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">{body}</svg>', encoding="utf-8")


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    big = make_icon()
    big.resize((256, 256), Image.LANCZOS).save(ASSETS / "app.png")
    big.resize((512, 512), Image.LANCZOS).save(ASSETS / "app@2x.png")
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    imgs = [big.resize((s, s), Image.LANCZOS) for s in sizes]
    imgs[-1].save(ASSETS / "app.ico", sizes=[(s, s) for s in sizes], append_images=imgs[:-1])
    svg(ASSETS / "check.svg", '<path d="M3.5 8.5l3 3 6-7" fill="none" stroke="#ffffff" stroke-width="2.2" '
                              'stroke-linecap="round" stroke-linejoin="round"/>')
    svg(ASSETS / "chevron.svg", '<path d="M4 6l4 4 4-4" fill="none" stroke="#8E8A9C" stroke-width="1.8" '
                                'stroke-linecap="round" stroke-linejoin="round"/>')
    print("icons ->", ASSETS)


if __name__ == "__main__":
    main()
