"""Draw the portal's app icons into portal/icons (run once; the PNGs are kept in the repo, build.py only copies them).

    python portal/make_icons.py        needs Pillow

A white four-point star (the studio's ✦) on the pink -> violet -> cyan gradient of the dark neon look.
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent / "icons"
PINK, VIOLET, CYAN = (255, 79, 163), (139, 92, 246), (34, 211, 238)
S = 4  # drawn larger, then scaled down: smooth edges


def gradient(n: int) -> Image.Image:
    """Top-left pink, through violet, to bottom-right cyan."""
    ramp = Image.new("RGB", (256, 1))
    for i in range(256):
        t = i / 255
        a, b, u = (PINK, VIOLET, t * 2) if t < 0.5 else (VIOLET, CYAN, t * 2 - 1)
        ramp.putpixel((i, 0), tuple(round(a[k] + (b[k] - a[k]) * u) for k in range(3)))
    small = Image.new("RGB", (64, 64))
    for y in range(64):
        for x in range(64):
            small.putpixel((x, y), ramp.getpixel((round((x + y) / 126 * 255), 0)))
    return small.resize((n, n), Image.BICUBIC)


def star(n: int, radius: float, fill) -> Image.Image:
    """A four-point star with drawn-in sides, centred, as an RGBA layer."""
    big = n * S
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    c, r = big / 2, radius * big
    pts = []
    for i in range(4):
        a = math.pi / 2 * i - math.pi / 2
        pts.append((c + r * math.cos(a), c + r * math.sin(a)))
        b = a + math.pi / 4
        pts.append((c + r * 0.3 * math.cos(b), c + r * 0.3 * math.sin(b)))
    ImageDraw.Draw(layer).polygon(pts, fill=fill)
    return layer.resize((n, n), Image.LANCZOS)


def icon(n: int, radius: float, round_corners: bool) -> Image.Image:
    img = gradient(n).convert("RGBA")
    img.alpha_composite(star(n, radius * 1.04, (11, 7, 22, 70)), (0, max(1, n // 64)))  # a soft shadow under the star
    img.alpha_composite(star(n, radius, (255, 255, 255, 255)))
    img.alpha_composite(star(n, radius * 0.22, (255, 255, 255, 235)), (round(n * 0.25), round(-n * 0.25)))  # a small spark, top right
    if round_corners:
        mask = Image.new("L", (n * S, n * S), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, n * S - 1, n * S - 1), radius=round(n * S * 0.22), fill=255)
        img.putalpha(mask.resize((n, n), Image.LANCZOS))
    return img


def main() -> None:
    OUT.mkdir(exist_ok=True)
    icon(192, 0.34, True).save(OUT / "icon-192.png", optimize=True)
    icon(512, 0.34, True).save(OUT / "icon-512.png", optimize=True)
    # maskable: the launcher cuts its own shape, so the picture fills the square and the star stays in the safe middle
    icon(192, 0.27, False).convert("RGB").save(OUT / "maskable-192.png", optimize=True)
    icon(512, 0.27, False).convert("RGB").save(OUT / "maskable-512.png", optimize=True)
    icon(180, 0.32, False).convert("RGB").save(OUT / "apple-touch-icon.png", optimize=True)  # iOS rounds it itself
    star(96, 0.46, (255, 255, 255, 255)).save(OUT / "badge-96.png", optimize=True)  # the small one-colour mark in Android's status bar
    print(f"Icons written to {OUT}")


if __name__ == "__main__":
    main()
