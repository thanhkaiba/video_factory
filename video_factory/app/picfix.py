"""Fixing a picture on the timeline without drawing it again (owner, 2026-12-13: "ảnh hay dính lỗi gì thì cứ cho vào
công cụ: chỉnh màu, xoá object, thêm object, chỉnh màu tóc, trang phục").

    tone(src, dst, ...)            the whole picture brighter, warmer, more or less colour: here, instantly, no AI
    recolor(src, mask, dst, ...)   one region's colour changed (a shirt, hair): hue turned, colour and light scaled
    erase(src, mask, dst)          an object taken out (LaMa, app/pipeline/inpaint.py)
    blend(src, edited, dst, mask)  an AI edit of the whole picture (Flow) kept only where the owner marked: everything
                                   else stays the original's own pixels, so faces elsewhere do not drift
    unmark(src, dst)               the whole AI edit kept: brought to the picture's size, Flow's corner mark rubbed out

Every function writes a new file; nothing is changed in place.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter

from . import config


def _mask(mask: Path, size: tuple[int, int], grow: int = 0, feather: float = 0) -> Image.Image:
    """The owner's strokes as an L mask the picture's size: alpha when the PNG has it, else brightness."""
    m = Image.open(mask)
    if m.mode in ("RGBA", "LA"):
        a = m.getchannel("A")
        m = a if a.getextrema()[0] != a.getextrema()[1] else m.convert("L")
    m = m.convert("L").resize(size, Image.NEAREST).point(lambda v: 255 if v > 127 else 0)
    if grow:
        m = m.filter(ImageFilter.MaxFilter(grow * 2 + 1))
    if feather:
        m = m.filter(ImageFilter.GaussianBlur(feather))
    return m


def tone(src: Path, dst: Path, bright: float = 0.0, contrast: float = 1.0, sat: float = 1.0, warm: float = 0.0) -> Path:
    """bright -0.5..0.5, contrast and sat 0..2 (1 = as it is), warm -1..1 (red-yellow up, blue down)."""
    im = Image.open(src).convert("RGB")
    if bright:
        im = ImageEnhance.Brightness(im).enhance(1 + bright)
    if contrast != 1:
        im = ImageEnhance.Contrast(im).enhance(contrast)
    if sat != 1:
        im = ImageEnhance.Color(im).enhance(sat)
    if warm:
        import numpy as np
        a = np.asarray(im).astype(np.float32)
        a[..., 0] *= 1 + 0.12 * warm
        a[..., 1] *= 1 + 0.04 * warm
        a[..., 2] *= 1 - 0.12 * warm
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    im.save(dst)
    return dst


def recolor(src: Path, mask: Path, dst: Path, hue: float = 0.0, sat: float = 1.0, light: float = 1.0, to: str = "") -> Path:
    """One region's colour: hue turned by `hue` degrees, colour scaled by `sat`, light by `light`; or, with `to`
    (#rrggbb), the region's hue and colour set to that colour's while its own light and shade stay (a shirt stays
    folded). The edge is feathered so it does not show."""
    import numpy as np
    im = Image.open(src).convert("RGB")
    m = np.asarray(_mask(mask, im.size, grow=1, feather=2)).astype(np.float32)[..., None] / 255
    hsv = np.asarray(im.convert("HSV")).astype(np.float32)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    if to:
        r, g, b = (int(to.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        th, ts, tv = Image.new("RGB", (1, 1), (r, g, b)).convert("HSV").getpixel((0, 0))
        inside = m[..., 0] > 0.5
        mean_v = float(v[inside].mean()) if inside.any() else 128.0
        h = np.full_like(h, th)
        s = np.full_like(s, ts)
        v = v * (max(tv, 8) / max(mean_v, 8))   # the region's own folds and shade kept, at the new colour's lightness
    h = (h + hue / 360 * 255) % 255
    s = np.clip(s * sat, 0, 255)
    v = np.clip(v * light, 0, 255)
    new = Image.fromarray(np.stack([h, s, v], -1).astype(np.uint8), "HSV").convert("RGB")
    out = np.asarray(im).astype(np.float32) * (1 - m) + np.asarray(new).astype(np.float32) * m
    Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(dst)
    return dst


def erase(src: Path, mask: Path, dst: Path) -> Path:
    from .pipeline import inpaint

    return inpaint.erase(Path(src), Path(mask), Path(dst))


def _fit(im: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Scaled to cover `size` and cropped from the centre (Flow returns 2720x1530 for a 1344x768 picture)."""
    w, h = size
    k = max(w / im.width, h / im.height)
    im = im.resize((max(w, round(im.width * k)), max(h, round(im.height * k))), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def blend(src: Path, edited: Path, dst: Path, mask: Path) -> Path:
    """The edit kept only inside the owner's marks (grown a little, edges softened); outside them the original."""
    im = Image.open(src).convert("RGB")
    ed = _fit(Image.open(edited).convert("RGB"), im.size)
    m = _mask(mask, im.size, grow=6, feather=6)
    Image.composite(ed, im, m).save(dst)
    return dst


# Flow's sparkle mark sits in the bottom-right corner; measured on a 1344x768 picture: x 1180, y 585, 95 x 95
MARK = (1180 / 1344, 585 / 768, 95 / 1344, 95 / 768)


def unmark(src: Path, dst: Path, size: tuple[int, int]) -> Path:
    """A whole Flow edit kept: brought to the picture's size, its corner mark rubbed out (ffmpeg delogo)."""
    tmp = Path(dst).with_suffix(".fit.png")
    _fit(Image.open(src).convert("RGB"), size).save(tmp)
    w, h = size
    x, y, mw, mh = round(MARK[0] * w), round(MARK[1] * h), round(MARK[2] * w), round(MARK[3] * h)
    mw, mh = min(mw, w - x - 2), min(mh, h - y - 2)
    r = subprocess.run([config.find_tool("ffmpeg") or "ffmpeg", "-v", "error", "-y", "-i", str(tmp), "-vf", f"delogo=x={x}:y={y}:w={mw}:h={mh}", str(dst)],
                       capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    tmp.unlink(missing_ok=True)
    if r.returncode:
        raise RuntimeError("ffmpeg delogo: " + r.stderr[-300:])
    return dst


def unstar(im):
    """Flow's corner sparkle taken off a picture of any size by reverse alpha blending (posts.find_mark / _fit, as
    outro.unmark_clip does on clips): the picture under it comes back, not a blurred box (delogo left a smeared square
    on Tập 6's banyan, 2026-12-17). Returns (picture, found)."""
    import numpy as np
    from PIL import ImageFilter

    from . import posts
    w, h = im.size
    px = np.asarray(im.convert("RGB"), np.float32).copy()
    at = posts.find_mark(im.convert("RGB"), "small", (w - w // 4, h - h // 3, w, h), .2)
    got = posts._fit(px, at, range(24, 140, 4), (.3, .4, .45, .5, .55, .6, .65, .75), 6) if at else None
    if not got:
        return im, False
    _, x0, y0, a = got
    ah, aw = a.shape
    q = (px[y0:y0 + ah, x0:x0 + aw] - 255 * a[..., None]) / (1 - a[..., None])
    px[y0:y0 + ah, x0:x0 + aw] = np.clip(q, 0, 255)
    out = Image.fromarray(px.round().astype(np.uint8))
    ring = Image.fromarray((((a > 0) & (a < a.max() * .85)) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))
    out.paste(out.crop((x0, y0, x0 + aw, y0 + ah)).filter(ImageFilter.MedianFilter(3)), (x0, y0), ring)
    return out, True

