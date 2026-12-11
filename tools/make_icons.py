"""Draw the DeskGet icon (a lime arrow over a waybill strip on near-black) at every size.

Run: python tools/make_icons.py   (needs Pillow). Writes app/ui/icon-*.png, icon.ico, icon.icns.
"""
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
UI = ROOT / "app" / "ui"
INK = (14, 15, 16, 255)
LIME = (218, 250, 156, 255)
DIM = (62, 66, 58, 255)


def draw(size: int, tray: bool = False) -> Image.Image:
    s = 1024
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = 0 if tray else 72
    d.rounded_rectangle([pad, pad, s - pad, s - pad], radius=(s - 2 * pad) * 0.225, fill=INK)
    # arrow
    cx = s / 2
    shaft_w = 120
    top, tip = 230, 640
    d.rounded_rectangle([cx - shaft_w / 2, top, cx + shaft_w / 2, tip - 150], radius=shaft_w / 2, fill=LIME)
    d.polygon([(cx - 230, tip - 220), (cx + 230, tip - 220), (cx, tip)], fill=LIME)
    # waybill strip: bands of unequal length, some filled
    y0, y1 = 712, 800
    x0, x1 = 230, s - 230
    widths = [3, 2, 4, 2, 3]
    fills = [1.0, 1.0, 0.55, 0.0, 0.0]
    gap = 22
    total = x1 - x0 - gap * (len(widths) - 1)
    x = x0
    for w, f in zip(widths, fills):
        bw = total * w / sum(widths)
        d.rounded_rectangle([x, y0, x + bw, y1], radius=14, fill=DIM)
        if f:
            d.rounded_rectangle([x, y0, x + bw * f, y1], radius=14, fill=LIME)
        x += bw + gap
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    for n in (16, 32, 64, 128, 256, 512):
        draw(n).save(UI / f"icon-{n}.png")
    draw(64, tray=True).save(UI / "icon-tray.png")
    big = draw(1024)
    big.save(ROOT / "packaging" / "icon-1024.png")
    big.save(ROOT / "packaging" / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    try:
        big.save(ROOT / "packaging" / "icon.icns")
    except Exception as exc:  # icns support depends on the Pillow build
        print("icns skipped:", exc)


if __name__ == "__main__":
    (ROOT / "packaging").mkdir(exist_ok=True)
    main()
