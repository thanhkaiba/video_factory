"""The "cute" text look, shared by the thumbnail and the subtitles of a channel that picks it (thumb_style / sub_style
"cute"): a round heavy font (the channel's thumb_font, e.g. Baloo 2), white letters with a thick outline in the
channel's colour, a soft blurred shadow, the highlighted words on a rounded pastel pill, and colour emoji drawn
inline as pictures. The owner chose it for Trà Sen Vietsub (2026-12-14): "thumbnail nên để cute hơn", then the same
for the subtitles, "thêm cả icon vào sub". libass draws emoji as one-colour outlines, so subtitles in this look are
drawn here as pictures and laid over the video (vietsub.burn)."""
from __future__ import annotations

import colorsys
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .. import config
from . import fonts

# one emoji: a pictograph with its skin tone / variation selector, or several joined by ZWJ; keycaps and flags too
EMOJI = re.compile(
    "(?:[\U0001F1E6-\U0001F1FF]{2}"
    "|[0-9#*]\uFE0F?\u20E3"
    "|[\u2600-\u27BF\u2B00-\u2BFF\u2190-\u21FF\u2300-\u23FF\U0001F000-\U0001FAFF](?:\uFE0F|[\U0001F3FB-\U0001F3FF])?"
    "(?:\u200D[\u2600-\u27BF\U0001F000-\U0001FAFF](?:\uFE0F|[\U0001F3FB-\U0001F3FF])?)*)"
)


def has_emoji(text: str) -> bool:
    return bool(EMOJI.search(text or ""))


def runs(text: str) -> list[tuple[str, bool]]:
    """[(piece, is_emoji)] in order."""
    out, at = [], 0
    for m in EMOJI.finditer(text):
        if m.start() > at:
            out.append((text[at:m.start()], False))
        out.append((m.group(0), True))
        at = m.end()
    if at < len(text):
        out.append((text[at:], False))
    return out


def darker(color: str, k: float = 0.62) -> str:
    """The outline colour made from a pastel accent: same hue, deeper and more saturated."""
    c = color.lstrip("#")
    r, g, b = (int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb(h, max(0.18, l * k), min(1.0, s * 1.1 + 0.1))
    return "#%02X%02X%02X" % (int(r * 255), int(g * 255), int(b * 255))


def _rgb(color: str) -> tuple[int, int, int]:
    c = color.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def load_font(path: Path | None, size: int, key: str = "") -> ImageFont.FreeTypeFont:
    if not path:
        return ImageFont.load_default(size)
    f = ImageFont.truetype(str(path), size)
    weight = fonts.THUMB_WEIGHTS.get(key)
    if weight:  # a variable font: its default instance is the thin one
        try:
            f.set_variation_by_axes([weight])
        except Exception:  # noqa: BLE001 - FreeType without variations: the regular weight still reads
            pass
    return f


@lru_cache(maxsize=1)
def _emoji_font() -> ImageFont.FreeTypeFont | None:
    for cand in ([r"C:\Windows\Fonts\seguiemj.ttf"] if config.IS_WINDOWS else []) + [
            "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", "/usr/share/fonts/noto/NotoColorEmoji.ttf",
            "/System/Library/Fonts/Apple Color Emoji.ttc"]:
        if Path(cand).exists():
            try:
                return ImageFont.truetype(cand, 109)  # bitmap colour fonts only come at this size
            except OSError:
                continue
    return None


@lru_cache(maxsize=256)
def emoji_image(ch: str, size: int) -> Image.Image | None:
    """The emoji as a colour picture `size` pixels high; None when this machine has no colour emoji font."""
    ef = _emoji_font()
    if not ef:
        return None
    tile = Image.new("RGBA", (260, 160), (0, 0, 0, 0))
    ImageDraw.Draw(tile).text((10, 10), ch, font=ef, embedded_color=True)
    box = tile.getbbox()
    if not box:
        return None
    tile = tile.crop(box)
    return tile.resize((max(1, round(tile.width * size / tile.height)), size), Image.LANCZOS)


def line_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> float:
    w = 0.0
    for piece, emo in runs(text):
        if emo:
            im = emoji_image(piece, int(font.size * 1.12))
            w += (im.width if im else 0) + font.size * 0.12
        else:
            w += draw.textlength(piece, font=font)
    return w


def draw_line(layer: Image.Image, shadow: ImageDraw.ImageDraw | None, x: float, y: float, text: str, font: ImageFont.FreeTypeFont,
              fill: str, outline: str, stroke: int, shadow_fill=None) -> None:
    """Letters with their outline on `layer`; emoji pasted as pictures sitting on the text line; the same shapes in
    `shadow_fill` on the shadow layer (blurred by the caller)."""
    d = ImageDraw.Draw(layer)
    asc, desc = font.getmetrics()
    for piece, emo in runs(text):
        if emo:
            im = emoji_image(piece, int(font.size * 1.12))
            if im is None:
                continue
            x += font.size * 0.06
            ey = int(y + (asc + desc) / 2 - im.height / 2 + font.size * 0.02)
            if shadow is not None and shadow_fill is not None:
                shadow.bitmap((int(x), ey), im.split()[3], fill=shadow_fill)
            layer.alpha_composite(im, (int(x), max(0, ey)))
            x += im.width + font.size * 0.06
        else:
            if shadow is not None and shadow_fill is not None:
                shadow.text((x, y), piece, font=font, fill=shadow_fill, stroke_width=stroke, stroke_fill=shadow_fill)
            d.text((x, y), piece, font=font, fill=fill, stroke_width=stroke, stroke_fill=outline)
            x += d.textlength(piece, font=font)


def text_block(lines: list[str], font: ImageFont.FreeTypeFont, outline: str, width: int, highlight: str = "", pill: str = "",
               lead: float = 1.05) -> Image.Image:
    """The lines centred under one another on a transparent picture `width` wide, shadow included; cropped to the ink."""
    stroke = max(4, font.size // 7)
    line_h = int(font.size * lead)
    pad = font.size // 4
    h = line_h * len(lines) + stroke * 2 + pad * 2 + font.size // 2
    layer = Image.new("RGBA", (width, h), (0, 0, 0, 0))
    sh_layer = Image.new("RGBA", (width, h), (0, 0, 0, 0))
    sh = ImageDraw.Draw(sh_layer)
    d = ImageDraw.Draw(layer)
    r, g, b = _rgb(darker(outline, 0.55))
    shadow_fill = (r, g, b, 150)
    y = pad + stroke
    placed = []
    key = highlight.strip().lower()
    hl_line = next((ln for ln in lines if key and key in ln.lower()), None)  # the line the highlight is in sits on the pill
    for ln in lines:
        lw = line_width(d, ln, font)
        placed.append(((width - lw) / 2, y, ln, lw))
        y += line_h
    for x, y, ln, lw in placed:  # pills first, under every letter
        if pill and highlight and ln == hl_line:
            bb = d.textbbox((x, y), ln, font=font)
            box = [x - pad, bb[1] - pad // 2, x + lw + pad, bb[3] + pad // 2]
            sh.rounded_rectangle(box, radius=(box[3] - box[1]) // 2, fill=shadow_fill)
            d.rounded_rectangle(box, radius=(box[3] - box[1]) // 2, fill=pill, outline="#FFFFFF", width=max(3, font.size // 22))
    for x, y, ln, _ in placed:
        draw_line(layer, sh, x, y, ln, font, "#FFFFFF", outline, stroke, shadow_fill)
    off = max(3, font.size // 18)
    out = Image.new("RGBA", (width, h), (0, 0, 0, 0))
    out.alpha_composite(sh_layer.filter(ImageFilter.GaussianBlur(max(2, font.size // 16))), (off, off))
    out.alpha_composite(layer)
    box = out.getbbox()
    return out.crop(box) if box else out


def thumbnail(img: Image.Image, lines: list[str], highlight: str, font_path: Path | None, font_key: str, accent: str, outline: str,
              icon: str = "", layout: str = "bottom") -> Image.Image:
    """The picture with the lines in the cute look: a light shade at the text's edge (the subject stays bright),
    the text centred near the bottom (or the top), the highlighted line on a pill, the channel's icon in a corner."""
    w, h = img.size
    top = layout == "top"
    shade = Image.new("L", (w, h), 0)
    sd = ImageDraw.Draw(shade)
    for k in range(h // 2):
        sd.line([(0, k if top else h - 1 - k), (w, k if top else h - 1 - k)], fill=int(95 * (1 - k / (h / 2))))
    img = Image.composite(Image.new("RGB", (w, h), (40, 18, 30)), img, shade).convert("RGBA")
    box_w, box_h = int(w * 0.88), int(h * (0.42 if w > h else 0.30))
    size = int(box_h / max(1, len(lines)) / 1.05)
    while size > 24:
        f = load_font(font_path, size, font_key)
        probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
        if max(line_width(probe, ln, f) for ln in lines) <= box_w - size // 2:
            break
        size = int(size * 0.93)
    block = text_block(lines, load_font(font_path, size, font_key), outline, w, highlight, accent)
    x = (w - block.width) // 2
    y = int(h * 0.06) if top else int(h * 0.92) - block.height  # clear of YouTube's length badge at the lower right
    img.alpha_composite(block, (x, max(0, y)))
    if icon:
        em = emoji_image(icon.strip(), int(h * 0.15))
        if em:
            img.alpha_composite(em, (w - em.width - int(w * 0.04), int(h * (0.62 if top else 0.06))))
    return img.convert("RGB")


def wrap(lines: list[str], font: ImageFont.FreeTypeFont, max_w: float) -> list[str]:
    """Lines too wide for `max_w` broken at spaces into the fewest, most even lines (libass wraps the plain subtitles;
    these pictures must do it themselves: a long line ran off both edges, 2026-12-14). An emoji stays with the word
    before it."""
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    out: list[str] = []
    for ln in lines:
        words: list[str] = []
        for tok in ln.split():
            if words and not EMOJI.sub("", tok).strip():
                words[-1] += " " + tok
            else:
                words.append(tok)
        if line_width(d, ln, font) <= max_w or len(words) < 2:
            out.append(ln)
            continue
        for n in range(2, len(words) + 1):   # the fewest lines that fit, the words shared out as evenly as their widths allow
            total = line_width(d, " ".join(words), font)
            parts, cur = [], []
            for wd in words:
                if cur and line_width(d, " ".join(cur + [wd]), font) > total / n * 1.15 and len(parts) < n - 1:
                    parts.append(" ".join(cur))
                    cur = []
                cur.append(wd)
            parts.append(" ".join(cur))
            if all(line_width(d, p, font) <= max_w for p in parts) or n == len(words):
                out += parts
                break
    return out


def subtitle(text: str, w: int, h: int, font_path: Path | None, font_key: str, size: int, outline: str,
             center: tuple[int, int] | None = None, margin_v: int = 0) -> Image.Image:
    """One subtitle (lines split by \\N) on a transparent frame w x h: centred on `center`, else at the bottom.
    Lines wider than the frame wrap; a word that still does not fit makes the letters smaller."""
    lines = [x for x in text.split("\\N") if x.strip()]
    frame = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if not lines:
        return frame
    d = ImageDraw.Draw(frame)
    while True:
        font = load_font(font_path, size, font_key)
        max_w = w * 0.92 - 2 * max(4, size // 7)
        fitted = wrap(lines, font, max_w)
        if size <= 12 or all(line_width(d, ln, font) <= max_w for ln in fitted):
            break
        size = int(size * 0.9)
    block = text_block(fitted, font, outline, w, lead=1.08)
    x = (w - block.width) // 2
    if center:
        y = int(center[1] - block.height / 2)
        y = min(max(0, y), h - block.height)
    else:
        y = h - margin_v - block.height
    frame.alpha_composite(block, (max(0, x), max(0, y)))
    return frame
