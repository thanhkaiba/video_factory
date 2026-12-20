"""A channel's mark on its videos: a round badge in a corner, made once from the channel's YouTube profile picture
(its face in a circle, a straw-gold ring, the channel's name on a band below). The owner can put a picture of their
own in its place: data/channels/<id>/watermark.png is used as it is when it exists.
"""
from __future__ import annotations

from pathlib import Path

from . import config

SIZE = 512          # the badge is drawn at this size and scaled down in the video
GOLD = (222, 178, 74, 255)
DARK = (52, 36, 22, 255)


def file(cid: int) -> Path:
    return config.DATA / "channels" / str(cid) / "watermark.png"


def _font(px: int):
    from PIL import ImageFont

    for name in ("BeVietnamPro-ExtraBold.ttf", "BeVietnamPro-Black.ttf", "BeVietnamPro-Bold.ttf"):
        f = config.DATA / "fonts" / name
        if f.exists():
            return ImageFont.truetype(str(f), px)
    return ImageFont.load_default()


def make(cid: int, name: str, face_at: tuple[float, float] = (0.53, 0.42)) -> Path | None:
    """The badge from the profile picture (None when the channel has none yet). face_at: where the face is in the
    picture, as fractions of its width and height (the circle is cut around it)."""
    from PIL import Image, ImageDraw

    src = config.DATA / "channels" / str(cid) / "avatar.jpg"
    if not src.exists():
        return None
    im = Image.open(src).convert("RGB")
    w, h = im.size
    side = int(min(w, h) * 0.72)   # the face and a little around it
    cx, cy = int(w * face_at[0]), int(h * face_at[1])
    left, top = max(0, min(w - side, cx - side // 2)), max(0, min(h - side, cy - side // 2))
    face = im.crop((left, top, left + side, top + side))

    s = SIZE
    ring, band = int(s * 0.045), int(s * 0.2)
    inner = s - 2 * ring
    out = Image.new("RGBA", (s, s + band // 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(out)
    d.ellipse((0, 0, s - 1, s - 1), fill=DARK)                          # a thin dark edge, then the gold ring
    d.ellipse((ring // 3, ring // 3, s - 1 - ring // 3, s - 1 - ring // 3), fill=GOLD)
    mask = Image.new("L", (inner, inner), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, inner - 1, inner - 1), fill=255)
    out.paste(face.resize((inner, inner), Image.LANCZOS), (ring, ring), mask)

    # the name on a band across the bottom of the circle
    text = name.upper()
    px = int(band * 0.55)
    font = _font(px)
    while px > 12 and d.textlength(text, font=font) > s * 0.98 - band * 0.9:   # a long name shrinks, never cut
        px = int(px * 0.93)
        font = _font(px)
    tw = d.textlength(text, font=font)
    bw = int(min(s * 0.98, tw + band * 0.9))
    y0 = s - int(band * 0.85)
    d.rounded_rectangle(((s - bw) // 2, y0, (s + bw) // 2, y0 + band), radius=band // 2, fill=DARK, outline=GOLD, width=max(3, ring // 3))
    d.text((s / 2, y0 + band / 2), text, font=font, fill=GOLD, anchor="mm")
    f = file(cid)
    f.parent.mkdir(parents=True, exist_ok=True)
    out.save(f)
    return f


def for_video(ch: dict) -> Path | None:
    """The badge to put on this channel's videos, made the first time; None when the channel does not want one."""
    if not ch.get("config", {}).get("watermark"):
        return None
    f = file(ch["id"])
    if f.exists():
        return f
    try:
        return make(ch["id"], ch.get("name") or "")
    except Exception:  # noqa: BLE001 - a video without its badge is still a video
        return None
