"""Make the portal's app icons in portal/icons (run once; the PNGs are kept in the repo, build.py only copies them).

    python portal/make_icons.py        needs Pillow

A cat with heart eyes and a clapperboard, on a pastel pink -> lavender tile. Both pictures are Microsoft's Fluent Emoji
(3D style), MIT licence: portal/icon-src/LICENSE-fluentui-emoji.txt.
"""
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
OUT, SRC = HERE / "icons", HERE / "icon-src"
CAT, CLAP = SRC / "smiling_cat_with_heart-eyes_3d.png", SRC / "clapper_board_3d.png"
TOP, BOTTOM = (255, 196, 226), (214, 196, 255)


def tile(n: int) -> Image.Image:
    img = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(img)
    for y in range(n):
        t = y / (n - 1)
        d.line([(0, y), (n, y)], fill=tuple(round(TOP[k] + (BOTTOM[k] - TOP[k]) * t) for k in range(3)) + (255,))
    return img


def icon(n: int, k: float, round_corners: bool) -> Image.Image:
    """k: the cat's size as a part of the square (smaller for a launcher that cuts its own shape)."""
    img, s = tile(n), round(n * k)
    cat = Image.open(CAT).convert("RGBA").resize((s, s), Image.LANCZOS)
    img.alpha_composite(cat, ((n - s) // 2, (n - s) // 2 + n // 40))
    c = round(s * 0.43)
    clap = Image.open(CLAP).convert("RGBA").resize((c, c), Image.LANCZOS)
    img.alpha_composite(clap, ((n + s) // 2 - round(c * 0.78), (n + s) // 2 - round(c * 0.86)))
    if round_corners:
        mask = Image.new("L", (n, n), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, n - 1, n - 1), radius=round(n * 0.22), fill=255)
        img.putalpha(mask)
    return img


def badge(n: int) -> Image.Image:
    """The one-colour mark in Android's status bar: the cat's outline in white."""
    cat = Image.open(CAT).convert("RGBA").resize((n, n), Image.LANCZOS)
    white = Image.new("RGBA", (n, n), (255, 255, 255, 0))
    white.putalpha(cat.getchannel("A"))
    return white


def main() -> None:
    OUT.mkdir(exist_ok=True)
    icon(192, 0.78, True).save(OUT / "icon-192.png", optimize=True)
    icon(512, 0.78, True).save(OUT / "icon-512.png", optimize=True)
    icon(192, 0.62, False).convert("RGB").save(OUT / "maskable-192.png", optimize=True)
    icon(512, 0.62, False).convert("RGB").save(OUT / "maskable-512.png", optimize=True)
    icon(180, 0.74, False).convert("RGB").save(OUT / "apple-touch-icon.png", optimize=True)  # iOS rounds it itself
    badge(96).save(OUT / "badge-96.png", optimize=True)
    print(f"Icons written to {OUT}")


if __name__ == "__main__":
    main()
