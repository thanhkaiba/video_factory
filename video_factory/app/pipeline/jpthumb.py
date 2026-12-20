"""The Japanese business-news thumbnail look (a channel's thumb_style "jp_news").

The owner, 2026-12-21, pointing at 楽待 RAKUMACHI, WBS and 日経クロステック thumbnails: Japanese viewers expect a dense
card, not the sparse Western one.
- A coloured frame all round, in the channel's colour.
- A band across the top with the lead-in (a year, a place, a number), in dark letters on the channel colour.
- One or two huge headline lines at the bottom: heavy gothic, white with a thick black outline, the key words in
  red with a white rim.
- The channel's host (the puppet), cut out with a white sticker rim, large at the right, where a news card has its
  guest's face.
No real person's face: the host stands where the guests stand.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

RED = "#FF2B2B"
W, H = 1280, 720


def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def _fit(draw: ImageDraw.ImageDraw, text: str, path: str, max_w: int, max_h: int, top: int) -> ImageFont.FreeTypeFont:
    size = top
    while size > 24:
        f = _font(path, size)
        x0, y0, x1, y1 = draw.textbbox((0, 0), text, font=f)
        if x1 - x0 <= max_w and y1 - y0 <= max_h:
            return f
        size -= 4
    return _font(path, 24)


def _sticker(host: Image.Image, rim: int) -> Image.Image:
    """The host cut-out with a white rim around it (a sticker), so it stands off any picture."""
    a = host.getchannel("A")
    big = Image.new("L", (host.width + 2 * rim, host.height + 2 * rim), 0)
    big.paste(a, (rim, rim))
    grown = big.filter(ImageFilter.MaxFilter(rim * 2 + 1))
    out = Image.new("RGBA", big.size, (255, 255, 255, 0))
    out.paste(Image.new("RGBA", big.size, (255, 255, 255, 255)), (0, 0), grown)
    out.alpha_composite(host, (rim, rim))
    return out


def _spans(line: str, highlight: str) -> list[tuple[str, bool]]:
    h = (highlight or "").strip()
    if h and h in line:
        i = line.index(h)
        return [(t, b) for t, b in ((line[:i], False), (h, True), (line[i + len(h):], False)) if t]
    return [(line, False)]


def _paint(draw: ImageDraw.ImageDraw, x: int, y: int, line: str, highlight: str, f: ImageFont.FreeTypeFont) -> None:
    """One headline line: a thick black outline under everything; plain words white, key words red with a white rim."""
    outer, inner = max(6, f.size // 8), max(3, f.size // 18)
    pos = x
    parts = []
    for text, key in _spans(line, highlight):
        parts.append((pos, text, key))
        pos += draw.textlength(text, font=f)
    for px, text, _ in parts:   # the shadow and the black outline first, so no part's rim covers the next part's letters
        draw.text((px + outer // 2, y + outer // 2), text, font=f, fill="#000000", stroke_width=outer, stroke_fill="#000000")
        draw.text((px, y), text, font=f, fill="#000000", stroke_width=outer, stroke_fill="#000000")
    for px, text, key in parts:
        if key:
            draw.text((px, y), text, font=f, fill=RED, stroke_width=inner, stroke_fill="#FFFFFF")
        else:
            draw.text((px, y), text, font=f, fill="#FFFFFF")


def card(img: Image.Image, lines: list[str], highlight: str, font_path: str, accent: str, host: Path | None) -> list[float]:
    """Draw the card onto `img` (1280x720, changed in place). Returns where the words are, as frame fractions."""
    draw = ImageDraw.Draw(img)
    border = 14
    lines = [ln.strip() for ln in lines if ln and ln.strip()][:3]
    band_text, head = (lines[0], lines[1:]) if len(lines) >= 2 else ("", lines)
    host_left = W
    if host and Path(host).exists():
        h_img = Image.open(host).convert("RGBA")
        h_img = h_img.crop(h_img.getbbox())
        ph = int(H * 0.80)
        h_img = h_img.resize((max(1, round(h_img.width * ph / h_img.height)), ph), Image.LANCZOS)
        st = _sticker(h_img, 9)
        x = W - st.width - border - 6
        img.paste(st, (x, H - st.height + 30), st)
        host_left = x + 20
    # the dark lower part under the headline, so white letters read over a light picture too
    shade = Image.new("L", (W, H), 0)
    sd = ImageDraw.Draw(shade)
    for yy in range(int(H * 0.40), H):
        sd.line([(0, yy), (W, yy)], fill=int(150 * (yy - H * 0.40) / (H * 0.60)))
    img.paste(Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), img, shade))
    draw = ImageDraw.Draw(img)
    boxes = []
    top = border
    if band_text:
        f = _fit(draw, band_text, font_path, int(W * 0.92) - 40, 104, 104)
        x0, y0, x1, y1 = draw.textbbox((0, 0), band_text, font=f)
        bw, bh = (x1 - x0) + 48, (y1 - y0) + 34
        draw.rectangle([border, border, border + bw, border + bh], fill=accent)
        draw.text((border + 24 - x0, border + 17 - y0), band_text, font=f, fill="#111111")
        boxes.append((border, border, border + bw, border + bh))
        top = border + bh
    if head:
        room_w = min(host_left, W - border) - border - 36
        area_top, area_bot = max(top + 20, int(H * 0.40)), H - border - 34   # clear of YouTube's length badge
        each = (area_bot - area_top) // len(head)
        fs = [_fit(draw, ln, font_path, room_w, int(each * 0.92), 230) for ln in head]
        size = min(f.size for f in fs)   # the lines the same size, as a card's headline
        f = _font(font_path, size)
        heights = [draw.textbbox((0, 0), ln, font=f) for ln in head]
        total = sum(b[3] - b[1] for b in heights) + 10 * (len(head) - 1)
        y = area_bot - total
        for ln, b in zip(head, heights):
            x = border + 30 - b[0]
            _paint(draw, x, y - b[1], ln, highlight, f)
            boxes.append((x + b[0], y, x + b[2], y + b[3] - b[1]))
            y += b[3] - b[1] + 10
    draw.rectangle([0, 0, W - 1, H - 1], outline=accent, width=border)
    if not boxes:
        return []
    return [min(b[0] for b in boxes) / W, min(b[1] for b in boxes) / H, max(b[2] for b in boxes) / W, max(b[3] for b in boxes) / H]
