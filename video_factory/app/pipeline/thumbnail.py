"""Thumbnail: AI background + text drawn in code (image models garble Japanese and Vietnamese text)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .. import languages
from . import fonts


def _font(lang: str, size: int) -> ImageFont.FreeTypeFont:
    path, _ = fonts.pick(lang, heavy=True)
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


def compose(background: Path, out: Path, lines: list[str], highlight: str, lang: str, fmt: str, accent: str = "#FFE600") -> None:
    size = (720, 1280) if fmt == "short" else (1280, 720)
    w, h = size
    img = ImageOps.fit(Image.open(background).convert("RGB"), size, Image.LANCZOS)
    lines = [ln.strip() for ln in lines if ln and ln.strip()][:3]
    if not lines:
        img.save(out, "JPEG", quality=92)
        return
    if languages.get(lang)["thumbnail_uppercase"]:
        lines = [ln.upper() for ln in lines]
        highlight = (highlight or "").upper()

    # Darken the side that carries the text so it stays readable on any image.
    shade = Image.new("L", size, 0)
    sd = ImageDraw.Draw(shade)
    if fmt == "short":
        for y in range(h // 2):
            sd.line([(0, y), (w, y)], fill=int(190 * (1 - y / (h / 2))))
        box = (int(w * 0.07), int(h * 0.07), int(w * 0.86), int(h * 0.30))
    else:
        for x in range(int(w * 0.72)):
            sd.line([(x, 0), (x, h)], fill=int(200 * (1 - x / (w * 0.72))))
        box = (int(w * 0.045), int(h * 0.10), int(w * 0.56), int(h * 0.80))
    img = Image.composite(Image.new("RGB", size, (0, 0, 0)), img, shade)

    draw = ImageDraw.Draw(img)
    font, line_h = _fit(draw, lines, lang, box[2], box[3])
    stroke = max(5, font.size // 8)  # thick outline so text reads at small sizes
    shadow = max(6, font.size // 7)  # offset drop shadow for depth
    pad = max(6, font.size // 6)  # padding inside the highlight box
    y = box[1] + (box[3] - line_h * len(lines)) // 2
    for line in lines:
        line_w = draw.textlength(line, font=font)
        x = box[0] if fmt != "short" else box[0] + (box[2] - line_w) // 2
        idx = line.find(highlight) if highlight else -1
        segments = [(line, "#FFFFFF", False)] if idx < 0 else [(line[:idx], "#FFFFFF", False), (highlight, "#111111", True), (line[idx + len(highlight):], "#FFFFFF", False)]
        # highlighted words sit on a filled accent block (high-CTR look); plain words get a shadow + outline
        for text, color, boxed in segments:
            if not text:
                continue
            tw = draw.textlength(text, font=font)
            if boxed:
                draw.rounded_rectangle([x - pad, y - pad // 2, x + tw + pad, y + font.size + pad // 2], radius=pad, fill=accent)
                draw.text((x, y), text, font=font, fill=color)
            else:
                draw.text((x + shadow, y + shadow), text, font=font, fill="#000000")  # drop shadow
                draw.text((x, y), text, font=font, fill=color, stroke_width=stroke, stroke_fill="#000000")
            x += tw
        y += line_h
    img.save(out, "JPEG", quality=92)
