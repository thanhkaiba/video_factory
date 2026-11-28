"""Thumbnail: AI background + text drawn in code (image models garble Japanese and Vietnamese text)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from .. import languages
from . import fonts


def _font(lang: str, size: int) -> ImageFont.FreeTypeFont:
    path, _ = fonts.thumbnail_pick(lang)
    if path:
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def _fit(draw: ImageDraw.ImageDraw, lines: list[str], lang: str, box_w: int, box_h: int) -> tuple[ImageFont.FreeTypeFont, int]:
    size = box_h
    while size > 24:
        font = _font(lang, size)
        line_h = int(size * 1.16)
        widest = max(draw.textlength(line, font=font) for line in lines)
        if widest <= box_w and line_h * len(lines) <= box_h:
            return font, line_h
        size = int(size * 0.94)
    return _font(lang, 24), 28


def _pop(img: Image.Image) -> Image.Image:
    """Make the picture read at postage-stamp size: richer colour, more contrast, crisper edges, and
    darker corners that pull the eye to the subject."""
    img = ImageEnhance.Color(img).enhance(1.22)
    img = ImageEnhance.Contrast(img).enhance(1.12)
    img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=70, threshold=3))
    w, h = img.size
    small = Image.new("L", (64, 64), 0)
    ImageDraw.Draw(small).ellipse((-14, -14, 78, 78), fill=255)
    mask = small.filter(ImageFilter.GaussianBlur(12)).resize((w, h), Image.BICUBIC)
    return Image.composite(img, ImageEnhance.Brightness(img).enhance(0.62), mask)


def _scrim(size: tuple[int, int], layout: str) -> Image.Image:
    """A soft dark gradient under the text side only, so text reads on any picture and the subject stays bright."""
    w, h = size
    grad = Image.new("L", (256, 1), 0)
    grad.putdata([int(215 * (1 - x / 255) ** 1.6) for x in range(256)])  # dark at 0, clear at 255
    if layout == "left":
        return grad.resize((int(w * 0.74), h)).crop((0, 0, w, h))
    if layout == "right":
        band = ImageOps.mirror(grad).resize((int(w * 0.74), h))
        out = Image.new("L", size, 0)
        out.paste(band, (w - band.width, 0))
        return out
    band = grad.rotate(90, expand=True).resize((w, int(h * 0.52)))  # bottom: dark at the lower edge
    out = Image.new("L", size, 0)
    out.paste(band, (0, h - band.height))
    return out


def compose(background: Path, out: Path, lines: list[str], highlight: str, lang: str, fmt: str, accent: str = "#FFE600", layout: str = "") -> None:
    """layout: where the text sits - left | right | bottom ("" = left for 16:9, top for vertical)."""
    size = (720, 1280) if fmt == "short" else (1280, 720)
    w, h = size
    img = _pop(ImageOps.fit(Image.open(background).convert("RGB"), size, Image.LANCZOS))
    lines = [ln.strip() for ln in lines if ln and ln.strip()][:3]
    if not lines:
        img.save(out, "JPEG", quality=92)
        return
    if languages.get(lang)["thumbnail_uppercase"]:
        lines = [ln.upper() for ln in lines]
        highlight = (highlight or "").upper()
    if layout not in ("left", "right", "bottom"):
        layout = "top" if fmt == "short" else "left"

    if layout == "top":  # the original vertical layout: text across the top
        shade = Image.new("L", size, 0)
        sd = ImageDraw.Draw(shade)
        for y in range(h // 2):
            sd.line([(0, y), (w, y)], fill=int(190 * (1 - y / (h / 2))))
        box = (int(w * 0.07), int(h * 0.07), int(w * 0.86), int(h * 0.30))
    else:
        shade = _scrim(size, layout)
        if layout == "bottom":
            # bottom: stop short of the lower edge so the text never sits under YouTube's video-length badge
            box = (int(w * 0.06), int(h * (0.60 if fmt == "short" else 0.50)), int(w * 0.88), int(h * (0.28 if fmt == "short" else 0.36)))
        elif layout == "right":
            box = (int(w * 0.44), int(h * 0.08), int(w * 0.515), int(h * 0.72))
        else:
            box = (int(w * 0.045), int(h * 0.10), int(w * 0.56), int(h * 0.80))
    img = Image.composite(Image.new("RGB", size, (0, 0, 0)), img, shade)
    centered = layout in ("top", "bottom")

    draw = ImageDraw.Draw(img)
    font, line_h = _fit(draw, lines, lang, box[2], box[3])
    stroke = max(5, font.size // 8)  # thick outline so text reads at small sizes
    shadow = max(6, font.size // 7)  # offset drop shadow for depth
    pad = max(6, font.size // 6)  # padding inside the highlight box
    block_h = line_h * len(lines)
    y = box[1] + (box[3] - block_h) // 2
    top = y
    for line in lines:
        line_w = draw.textlength(line, font=font)
        x = box[0] + (box[2] - line_w) // 2 if centered else box[0] + box[2] - line_w if layout == "right" else box[0]
        idx = line.find(highlight) if highlight else -1
        segments = [(line, "#FFFFFF", False)] if idx < 0 else [(line[:idx], "#FFFFFF", False), (highlight, "#111111", True), (line[idx + len(highlight):], "#FFFFFF", False)]
        # highlighted words sit on a filled accent block (high-CTR look); plain words get a shadow + outline
        for text, color, boxed in segments:
            if not text:
                continue
            tw = draw.textlength(text, font=font)
            if boxed:
                draw.rounded_rectangle([x - pad + shadow // 2, y - pad // 2 + shadow // 2, x + tw + pad + shadow // 2, y + font.size + pad // 2 + shadow // 2], radius=pad, fill="#000000")
                draw.rounded_rectangle([x - pad, y - pad // 2, x + tw + pad, y + font.size + pad // 2], radius=pad, fill=accent)
                draw.text((x, y), text, font=font, fill=color)
            else:
                draw.text((x + shadow, y + shadow), text, font=font, fill="#000000")  # drop shadow
                draw.text((x, y), text, font=font, fill=color, stroke_width=stroke, stroke_fill="#000000")
            x += tw
        y += line_h
    if not centered:  # a short accent bar anchors the text block to its edge
        bar_w = max(8, w // 110)
        bx = box[0] - bar_w * 2 if layout == "left" else box[0] + box[2] + bar_w
        if 0 <= bx <= w - bar_w:
            draw.rounded_rectangle([bx, top + line_h * 0.08, bx + bar_w, top + block_h - line_h * 0.12], radius=bar_w // 2, fill=accent)
    img.save(out, "JPEG", quality=93)
