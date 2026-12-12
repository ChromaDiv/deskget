"""Builds every DeskGet icon raster from the artwork in packaging/icon-art.png.

Run: python tools/make_icons.py   (needs Pillow).

The artwork sits on an Apple-style rounded-square tile (a superellipse, like macOS app icons):
a dark graphite tile for dark backgrounds and a light tile for light ones, so the icon reads on
both. The window swaps between the two with the theme; the installer, Dock/taskbar, tray and
browser-extension icons use the dark tile.
"""
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
UI = ROOT / "app" / "ui"
EXT = ROOT / "extensions" / "chrome" / "icons"
ART = Image.open(ROOT / "packaging" / "icon-art.png").convert("RGBA")
S = 1024  # working size

TILES = {  # top colour, bottom colour, edge highlight
    # The same near-black and white tiles macOS gives the other MyMacLab icons (DeskReach, DeskNotch...).
    "dark": ((38, 38, 37), (19, 19, 19), (255, 255, 255, 30)),
    "light": ((255, 255, 255), (246, 246, 244), (0, 0, 0, 40)),
}


def glyph() -> Image.Image:
    l, t, r, b = ART.split()[3].getbbox()
    side = max(r - l, b - t)
    cx, cy = (l + r) // 2, (t + b) // 2
    box = (cx - side // 2, cy - side // 2, cx - side // 2 + side, cy - side // 2 + side)
    return ART.crop(box)


def squircle(size: int, n: float = 5.0) -> Image.Image:
    """Superellipse mask, drawn 4x and scaled down for smooth edges."""
    big = size * 4
    r = big / 2
    pts = []
    import math
    for i in range(720):
        a = 2 * math.pi * i / 720
        c, s = math.cos(a), math.sin(a)
        x = r + r * (abs(c) ** (2 / n)) * (1 if c >= 0 else -1)
        y = r + r * (abs(s) ** (2 / n)) * (1 if s >= 0 else -1)
        pts.append((x, y))
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(pts, fill=255)
    return m.resize((size, size), Image.LANCZOS)


def tile(theme: str, inset: float, shadow: bool) -> Image.Image:
    top, bottom, edge = TILES[theme]
    side = int(S * (1 - 2 * inset))
    mask = squircle(side)
    grad = Image.new("RGBA", (side, side))
    d = ImageDraw.Draw(grad)
    for y in range(side):
        k = y / (side - 1)
        d.line([(0, y), (side, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * k) for i in range(3)) + (255,))
    body = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    body.paste(grad, (0, 0), mask)
    # hairline edge so the tile holds its shape on a matching background
    inner = squircle(side - 4).resize((side - 4, side - 4))
    ring = mask.copy()
    hole = Image.new("L", (side, side), 0)
    hole.paste(inner, (2, 2))
    ring = ImageChops.subtract(ring, hole)
    edge_layer = Image.new("RGBA", (side, side), edge[:3] + (0,))
    edge_layer.putalpha(ring.point(lambda v: v * edge[3] // 255))
    body = Image.alpha_composite(body, edge_layer)
    g = glyph()
    gs = int(side * 0.66)
    g = g.resize((gs, gs), Image.LANCZOS)
    body.alpha_composite(g, ((side - gs) // 2, (side - gs) // 2 + int(side * 0.01)))
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    off = (S - side) // 2
    if shadow:
        sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        smask = Image.new("L", (S, S), 0)
        smask.paste(mask, (off, off + 12))
        sh.putalpha(smask.point(lambda v: v * 70 // 255))
        out = Image.alpha_composite(out, sh.filter(ImageFilter.GaussianBlur(18)))
    out.alpha_composite(body, (off, off))
    return out


def sized(img: Image.Image, n: int) -> Image.Image:
    return img.resize((n, n), Image.LANCZOS)


def main() -> None:
    small = {t: tile(t, 0.03, False) for t in TILES}   # fills the canvas: window, tray, toolbar
    big = tile("dark", 0.098, True)                     # macOS icon grid: 824 px tile with shadow
    for n in (16, 32, 64, 128, 256, 512):
        sized(small["dark"], n).save(UI / f"icon-{n}.png")
        sized(small["light"], n).save(UI / f"icon-{n}-light.png")
    sized(small["dark"], 64).save(UI / "icon-tray.png")
    for n in (16, 32, 48, 128):
        sized(small["dark"], n).save(EXT / f"icon{n}.png")
    big.save(ROOT / "packaging" / "icon-1024.png")
    small["dark"].save(ROOT / "packaging" / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    try:
        big.save(ROOT / "packaging" / "icon.icns")
    except Exception as exc:  # icns support depends on the Pillow build
        print("icns skipped:", exc)


if __name__ == "__main__":
    main()
