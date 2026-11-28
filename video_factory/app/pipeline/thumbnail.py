"""Thumbnail: AI background + text drawn in code (image models garble Japanese and Vietnamese text)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from .. import languages
from . import fonts


_choice = ""  # the channel's display font for the thumbnail being drawn (set by compose)


def _font(lang: str, size: int) -> ImageFont.FreeTypeFont:
    path, _ = fonts.thumbnail_pick(lang, _choice)
    if path:
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def _fit(draw: ImageDraw.ImageDraw, lines: list[str], lang: str, box_w: int, box_h: int) -> tuple[ImageFont.FreeTypeFont, int]:
    # Vietnamese capitals carry stacked marks above and dots below: lines need more air than plain Latin,
    # or the marks of one line run into the letters of the line above.
    lead = 1.38 if fonts.latin(lang) else 1.16
    size = box_h
    while size > 24:
        font = _font(lang, size)
        line_h = int(size * lead)
        widest = max(draw.textlength(line, font=font) for line in lines)
        if widest <= box_w and line_h * len(lines) <= box_h:
            return font, line_h
        size = int(size * 0.94)
    return _font(lang, 24), int(24 * lead)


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


def compose(background: Path, out: Path, lines: list[str], highlight: str, lang: str, fmt: str, accent: str = "#FFE600", layout: str = "", font: str = "") -> None:
    """layout: where the text sits - left | right | bottom ("" = left for 16:9, top for vertical).
    font: a key of fonts.THUMB_FONTS ("" = the default display font)."""
    global _choice
    _choice = font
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
    if fmt == "short":  # a vertical frame has no room beside the subject: text goes across the top or the bottom
        layout = layout if layout in ("top", "bottom") else "bottom" if layout in ("left", "right") else "top"
    elif layout not in ("left", "right", "bottom"):
        layout = "left"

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
            box = (int(w * 0.06), int(h * (0.54 if fmt == "short" else 0.50)), int(w * 0.88), int(h * (0.36 if fmt == "short" else 0.36)))
        elif layout == "right":
            box = (int(w * 0.43), int(h * 0.08), int(w * 0.50), int(h * 0.72))
        else:
            box = (int(w * 0.06), int(h * 0.10), int(w * 0.545), int(h * 0.80))
    img = Image.composite(Image.new("RGB", size, (0, 0, 0)), img, shade)
    centered = layout in ("top", "bottom")

    draw = ImageDraw.Draw(img)
    font, line_h = _fit(draw, lines, lang, box[2], box[3])
    stroke = max(4, font.size // 11)  # outline so text reads at small sizes, thin enough to keep accent marks open
    shadow = max(5, font.size // 9)  # offset drop shadow for depth
    pad = max(6, font.size // 6)  # padding inside the highlight box
    block_h = line_h * len(lines)
    y = box[1] + (box[3] - block_h) // 2
    # Lay every piece out first, then paint in two passes: all highlight blocks, then all letters. Painted
    # line by line, the block of one line would cover the marks hanging under the line above (Ẹ, Ụ, Ộ...).
    pieces = []
    for line in lines:
        line_w = draw.textlength(line, font=font)
        x = box[0] + (box[2] - line_w) // 2 if centered else box[0] + box[2] - line_w if layout == "right" else box[0]
        idx = line.find(highlight) if highlight else -1
        segments = [(line, False)] if idx < 0 else [(line[:idx], False), (highlight, True), (line[idx + len(highlight):], False)]
        for text, boxed in segments:
            if text:
                pieces.append((x, y, text, boxed))
                x += draw.textlength(text, font=font)
        y += line_h
    for x, y, text, boxed in pieces:
        if boxed and text.strip():  # the highlighted words sit on a filled accent block (high-CTR look)
            lead_sp = draw.textlength(text[: len(text) - len(text.lstrip())], font=font)
            tw = draw.textlength(text.strip(), font=font)
            bt, bb = draw.textbbox((x, y), text, font=font)[1::2]  # hug the real ink, marks included
            x0 = x + lead_sp
            draw.rounded_rectangle([x0 - pad + shadow // 2, bt - pad // 3 + shadow // 2, x0 + tw + pad + shadow // 2, bb + pad // 3 + shadow // 2], radius=pad, fill="#000000")
            draw.rounded_rectangle([x0 - pad, bt - pad // 3, x0 + tw + pad, bb + pad // 3], radius=pad, fill=accent)
    for x, y, text, boxed in pieces:
        if boxed:
            draw.text((x, y), text, font=font, fill="#111111")
        else:  # plain words: drop shadow for depth, outline for small sizes
            draw.text((x + shadow, y + shadow), text, font=font, fill="#000000")
            draw.text((x, y), text, font=font, fill="#FFFFFF", stroke_width=stroke, stroke_fill="#000000")
    img.save(out, "JPEG", quality=93)
