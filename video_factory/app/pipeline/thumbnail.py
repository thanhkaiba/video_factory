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
            if _choice in fonts.COMPLEX and fonts.can_shape():  # joined / stacked letters need the shaping engine
                return ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.RAQM)
            f = ImageFont.truetype(str(path), size)
            if _choice in fonts.THUMB_WEIGHTS:  # a variable font: draw it at its heavy weight
                try:
                    f.set_variation_by_axes([fonts.THUMB_WEIGHTS[_choice]])
                except Exception:  # noqa: BLE001
                    pass
            return f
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


def accent_from(background: Path) -> str:
    """The highlight colour taken from the picture itself: its most saturated bright tone (fire orange, gold, a red
    banner), so the text belongs to the picture; pushed bright enough that the black words on it read. "" when the
    picture has no such colour (the channel's own accent is used)."""
    import colorsys

    try:
        im = Image.open(background).convert("RGB")
        im.thumbnail((160, 160))
        pal = im.quantize(colors=12, method=Image.Quantize.MEDIANCUT)
        colors = pal.getpalette()[: 12 * 3]
        counts = dict((idx, c) for c, idx in pal.getcolors() or [])
    except Exception:  # noqa: BLE001
        return ""
    best, best_v = "", 0.0
    total = sum(counts.values()) or 1
    for idx in range(len(colors) // 3):
        r, g, b = (x / 255 for x in colors[idx * 3: idx * 3 + 3])
        hh, ll, ss = colorsys.rgb_to_hls(r, g, b)
        share = counts.get(idx, 0) / total
        if ss < 0.28 or share < 0.01:
            continue
        v = ss * (0.5 + ll) * (0.3 + min(share, 0.2) * 5)
        if v > best_v:
            best_v, best = v, (hh, max(0.5, min(0.62, ll)), max(0.75, ss))
    if not best:
        return ""
    r, g, b = colorsys.hls_to_rgb(*best)
    return "#%02X%02X%02X" % (int(r * 255), int(g * 255), int(b * 255))


def standout_accent(background: Path, accent: str) -> str:
    """`accent` (taken from the picture by accent_from) kept when its colour is only a touch of the picture; when that
    colour covers much of it (an orange fire, a red dress filling the frame) the highlight block sank into it at phone
    size (Antigravity review, 2026-12-17): the opposite hue at the same strength is used then."""
    import colorsys

    c = (accent or "").lstrip("#")
    if len(c) != 6:
        return accent
    try:
        im = Image.open(background).convert("RGB")
        im.thumbnail((96, 96))
        px = list(im.getdata())
    except Exception:  # noqa: BLE001
        return accent
    ah, al, as_ = colorsys.rgb_to_hls(*(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)))
    near = 0
    for r, g, b in px:
        h_, l_, s_ = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        if s_ >= 0.28 and 0.15 <= l_ <= 0.85 and min(abs(h_ - ah), 1 - abs(h_ - ah)) < 0.06:
            near += 1
    if near / max(1, len(px)) <= STANDOUT_SHARE:
        return accent
    r, g, b = colorsys.hls_to_rgb((ah + 0.5) % 1.0, max(0.5, min(0.62, al)), max(0.75, as_))
    return "#%02X%02X%02X" % (int(r * 255), int(g * 255), int(b * 255))


STANDOUT_SHARE = 0.12   # the share of the picture in the accent's own hue above which the block would sink into it


def highlight_spans(lines: list[str], highlight: str) -> list[tuple[int, int] | None]:
    """Where the highlighted words sit in each line: (start, end) or None. A highlight the line break cut in two ("BÀ
    MẸ / CHỒNG QUỲ" for "MẸ CHỒNG") lost its block (line.find gave -1): then each line's run of its words is boxed."""
    if not highlight:
        return [None] * len(lines)
    whole = [((i, i + len(highlight)) if (i := ln.find(highlight)) >= 0 else None) for ln in lines]
    if any(whole):
        return whole
    words = highlight.split()
    if len(words) < 2:
        return whole
    out: list[tuple[int, int] | None] = []
    for k, ln in enumerate(lines):
        span = None
        nxt = lines[k + 1] if k + 1 < len(lines) else ""
        prv = lines[k - 1] if k > 0 else ""
        for cut in range(1, len(words)):
            head, tail = " ".join(words[:cut]), " ".join(words[cut:])
            if ln.rstrip().endswith(head) and nxt.lstrip().startswith(tail):
                i = ln.rstrip().rfind(head)
                span = (i, i + len(head))
                break
            if ln.lstrip().startswith(tail) and prv.rstrip().endswith(head):
                i = ln.find(tail)
                span = (i, i + len(tail))
                break
        out.append(span)
    return out


PLATE_LIGHT = 100   # mean brightness (0-255) under the text above which white letters get a dark plate


def _plate(img: Image.Image, draw: ImageDraw.ImageDraw, pieces: list, font, stroke: int, pad: int, shadow: int, colour: str) -> None:
    """A dark rounded plate behind white text that still sits on a light picture after the shade: a screen recording,
    a white page, snow - the shade fades out there and white letters sink into the white (channel 57, 2026-12-14:
    "cùng màu nền, khó đọc"). The plate is the channel's outline colour when that is dark, else near black."""
    boxes = [draw.textbbox((p[0], p[1]), p[2], font=p[4] if len(p) > 4 else font, stroke_width=stroke) for p in pieces if p[2].strip()]
    if not boxes:
        return
    x0, y0 = min(b[0] for b in boxes) - 2 * pad, min(b[1] for b in boxes) - pad
    x1, y1 = max(b[2] for b in boxes) + 2 * pad + shadow, max(b[3] for b in boxes) + pad + shadow
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(img.width, x1), min(img.height, y1)
    from PIL import ImageStat

    if ImageStat.Stat(img.crop((x0, y0, x1, y1)).convert("L")).mean[0] < PLATE_LIGHT:
        return
    c = colour.lstrip("#")
    rgb = tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) if len(c) == 6 else (12, 14, 20)
    if 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2] > 70:
        rgb = (12, 14, 20)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle([x0, y0, x1, y1], radius=2 * pad, fill=rgb + (232,))
    img.paste(Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB"))


POSTER_FONT = "dancing"   # the film's name on a poster thumbnail: handwritten, as drama posters write it


def _face(key: str, size: int, lang: str = "vi") -> ImageFont.FreeTypeFont:
    path, _ = fonts.thumbnail_pick(lang, key)
    f = ImageFont.truetype(str(path), size) if path else ImageFont.load_default()
    if key in fonts.THUMB_WEIGHTS:
        try:
            f.set_variation_by_axes([fonts.THUMB_WEIGHTS[key]])
        except Exception:  # noqa: BLE001 - not a variable font after all
            pass
    return f


def poster(img: Image.Image, name: str, episode: str, accent: str, outline: str = "", tag: str = "VIETSUB") -> list[float]:
    """A drama poster (the look of the Vietsub drama channels, owner 2026-12-14): the picture kept bright, a soft shade
    at the lower left, the film's name large in a handwritten face with a glow, "TẬP 01" on a block in the channel's
    colour under it, and a small red tag in the top corner. -> where the text is, as frame fractions."""
    from PIL import ImageFilter

    w, h = img.size
    tall = h > w
    img.paste(Image.composite(Image.new("RGB", img.size, (0, 0, 0)), img, _scrim(img.size, "bottom")))
    side = _scrim(img.size, "left").point(lambda v: int(v * 0.55))
    img.paste(Image.composite(Image.new("RGB", img.size, (0, 0, 0)), img, side))
    draw = ImageDraw.Draw(img)
    x0, box_w = int(w * 0.05), int(w * (0.86 if tall else 0.56))
    words, lines = name.split(), [name]
    if len(words) >= 3:   # two lines, the break where the halves are closest in length
        cut = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
        lines = [" ".join(words[:cut]), " ".join(words[cut:])]
    size = int(h * (0.10 if tall else 0.17))
    while size > 24:
        f = _face(POSTER_FONT, size)
        if max(draw.textlength(ln, font=f) for ln in lines) <= box_w:
            break
        size -= 4
    f = _face(POSTER_FONT, size)
    line_h = int(size * 1.02)
    ep_size = int(size * 0.62)
    ef = _face("anton", ep_size)
    block_h = line_h * len(lines) + (int(ep_size * 1.35) if episode else 0)
    y = int(h * (0.93 if not tall else 0.90)) - block_h
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for k, ln in enumerate(lines):
        gd.text((x0, y + k * line_h), ln, font=f, fill=(0, 0, 0, 230), stroke_width=max(3, size // 14), stroke_fill=(0, 0, 0, 230))
    glow = glow.filter(ImageFilter.GaussianBlur(max(4, size // 9)))
    base = Image.alpha_composite(img.convert("RGBA"), glow)
    bd = ImageDraw.Draw(base)
    ink = []
    for k, ln in enumerate(lines):
        pos = (x0, y + k * line_h)
        bd.text(pos, ln, font=f, fill="#FFFFFF", stroke_width=max(2, size // 30), stroke_fill=outline or "#3A0A14")
        ink.append(bd.textbbox(pos, ln, font=f))
    if episode:
        label = f"TẬP {episode}"
        ey = y + line_h * len(lines) + int(ep_size * 0.2)
        pad = ep_size // 4
        tw = bd.textlength(label, font=ef)
        tb = bd.textbbox((x0 + pad, ey), label, font=ef)
        bd.rounded_rectangle([x0 + 6, tb[1] - pad + 6, x0 + tw + 2 * pad + 6, tb[3] + pad + 6], radius=pad, fill="#000000")
        bd.rounded_rectangle([x0, tb[1] - pad, x0 + tw + 2 * pad, tb[3] + pad], radius=pad, fill=accent)
        bd.text((x0 + pad, ey), label, font=ef, fill="#FFFFFF")
        ink.append((x0, tb[1] - pad, x0 + tw + 2 * pad, tb[3] + pad))
    if tag:
        tf = _face("bevietnam", int(h * (0.032 if tall else 0.05)))
        tp = max(6, tf.size // 4)
        tw = bd.textlength(tag, font=tf)
        tb = bd.textbbox((int(w * 0.03) + tp, int(h * 0.04)), tag, font=tf)
        bd.rectangle([int(w * 0.03), tb[1] - tp, int(w * 0.03) + tw + 2 * tp, tb[3] + tp], fill="#E50914")
        bd.text((int(w * 0.03) + tp, int(h * 0.04)), tag, font=tf, fill="#FFFFFF")
    img.paste(base.convert("RGB"))
    ax0, ay0 = min(b[0] for b in ink), min(b[1] for b in ink)
    ax1, ay1 = max(b[2] for b in ink), max(b[3] for b in ink)
    return [max(0.0, ax0 / w), max(0.0, ay0 / h), min(1.0, ax1 / w), min(1.0, ay1 / h)]


def compose(background: Path, out: Path, lines: list[str], highlight: str, lang: str, fmt: str, accent: str = "#FFE600", layout: str = "", font: str = "", design: dict | None = None,
            look: dict | None = None) -> list[float] | None:
    """layout: where the text sits - left | right | bottom ("" = left for 16:9, top for vertical).
    font: a key of fonts.THUMB_FONTS ("" = the default display font).
    design: the designer's layout for THIS picture (script.design_thumbnail): lines, highlight, box as frame
    fractions, align, scrim, text_color, accent. It replaces the fixed layouts when given.
    look: the channel's text look - {"style": "cute", "outline", "icon"} draws it the cute way (cutetext.py)."""
    global _choice
    _choice = font
    size = (720, 1280) if fmt == "short" else (1280, 720)
    w, h = size
    img = ImageOps.fit(Image.open(background).convert("RGB"), size, Image.LANCZOS)
    if (look or {}).get("style") == "poster":   # lines[0] = the film's name, highlight = its episode number
        img = _pop(img)
        name = next((ln.strip() for ln in lines if ln and ln.strip()), "")
        # the red "VIETSUB" tag only where the channel subtitles another film (look["tag"]; a home-made film has none)
        where = poster(img, name, highlight, accent, (look or {}).get("outline") or "",
                       tag=(look or {}).get("tag", "VIETSUB")) if name else None
        img.save(out, "JPEG", quality=93)
        return where
    if (look or {}).get("style") == "jp_news" and fmt != "short":   # the dense Japanese news card (jpthumb.py)
        from . import jpthumb

        path, _ = fonts.thumbnail_pick(lang, font)
        img = _pop(img)
        where = jpthumb.card(img, lines, highlight, str(path), (look or {}).get("frame") or "#FFD23F",
                             (look or {}).get("host") or None) if path else None
        img.save(out, "JPEG", quality=93)
        return where or None
    if (look or {}).get("style") == "cute":
        from . import cutetext

        text = [ln.strip() for ln in lines if ln and ln.strip()][:3]
        img = _pop(img)
        if text:
            path, _ = fonts.thumbnail_pick(lang, font)
            outline = (look or {}).get("outline") or cutetext.darker(accent)
            img = cutetext.thumbnail(img, text, highlight, path, font, accent, outline, (look or {}).get("icon") or "",
                                     "top" if layout == "top" else "bottom")
        img.save(out, "JPEG", quality=93)
        return [0.06, 0.5, 0.94, 0.92] if text else None
    shift = float((design or {}).get("shift") or 0)
    if abs(shift) >= 0.02:  # slide the subject sideways (zooming in) to open room for big text on the other side
        z = 1 + abs(shift)
        big = img.resize((int(w * z), int(h * z)), Image.LANCZOS)
        x0 = 0 if shift > 0 else big.width - w
        img = big.crop((x0, (big.height - h) // 2, x0 + w, (big.height - h) // 2 + h))
    img = _pop(img)
    if design and design.get("lines") and design.get("box"):
        lines, highlight, accent = design["lines"], design.get("highlight", ""), design.get("accent") or accent
    lines = [ln.strip() for ln in lines if ln and ln.strip()][:3]
    if not lines:
        img.save(out, "JPEG", quality=92)
        return None
    if languages.get(lang)["thumbnail_uppercase"]:
        lines = [ln.upper() for ln in lines]
        highlight = (highlight or "").upper()
    if fmt == "short":  # a vertical frame has no room beside the subject: text goes across the top or the bottom
        layout = layout if layout in ("top", "bottom") else "bottom" if layout in ("left", "right") else "top"
    elif layout not in ("left", "right", "bottom"):
        layout = "left"

    text_fill = "#FFFFFF"
    if design and design.get("box"):  # the designer's own box, shade and colours for this picture
        fx, fy, fw, fh = design["box"]
        box = (int(w * fx), int(h * fy), int(w * fw), int(h * fh))
        scrim = design.get("scrim", "none")
        if scrim == "top":
            shade = Image.new("L", size, 0)
            sd = ImageDraw.Draw(shade)
            for yy in range(h // 2):
                sd.line([(0, yy), (w, yy)], fill=int(190 * (1 - yy / (h / 2))))
        else:
            shade = _scrim(size, scrim) if scrim in ("left", "right", "bottom") else Image.new("L", size, 0)
        layout = {"center": "bottom", "right": "right"}.get(design.get("align"), "left")  # alignment only, below
        text_fill = design.get("text_color") or text_fill
    elif layout == "top":  # the original vertical layout: text across the top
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
    spans = highlight_spans(lines, highlight) if not (_choice == "ar") else [None] * len(lines)
    # the line that carries the payoff is drawn bigger than the lead-in (as high-CTR thumbnails do): up to 1.35 times,
    # as far as the box's width and height allow
    fonts_ = [font] * len(lines)
    heights = [line_h] * len(lines)
    hero = [k for k, sp in enumerate(spans) if sp]
    if len(lines) >= 2 and len(hero) == 1:
        k = hero[0]
        for z in (1.35, 1.25, 1.15):
            f2 = _font(lang, int(font.size * z))
            h2 = int(line_h * z)
            if draw.textlength(lines[k], font=f2) <= box[2] and line_h * (len(lines) - 1) + h2 <= box[3] * 1.04:
                fonts_[k], heights[k] = f2, h2
                break
    block_h = sum(heights)
    y = box[1] + (box[3] - block_h) // 2
    # Lay every piece out first, then paint in two passes: all highlight blocks, then all letters. Painted
    # line by line, the block of one line would cover the marks hanging under the line above (Ẹ, Ụ, Ộ...).
    pieces = []
    rtl = _choice == "ar"  # right-to-left: a line cut into pieces would be laid out in the wrong order
    for ln_no, line in enumerate(lines):
        font = fonts_[ln_no]
        sp = spans[ln_no] if not rtl else None
        segments = [(line, False)] if not sp else [(line[:sp[0]], False), (line[sp[0]:sp[1]], True), (line[sp[1]:], False)]
        segments = [(t, b) for t, b in segments if t]
        # In scripts written without spaces (Thai, Chinese, Japanese, Korean) the block would touch its
        # neighbours: give it the same air a space gives it in Latin text.
        gaps = [pad if b and k > 0 and not segments[k - 1][0].endswith(" ") else 0 for k, (t, b) in enumerate(segments)]
        tails = [pad if b and k + 1 < len(segments) and not segments[k + 1][0].startswith(" ") else 0 for k, (t, b) in enumerate(segments)]
        line_w = sum(draw.textlength(t, font=font) for t, _ in segments) + sum(gaps) + sum(tails)
        x = box[0] + (box[2] - line_w) // 2 if centered else box[0] + box[2] - line_w if layout == "right" else box[0]
        for k, (text, boxed) in enumerate(segments):
            x += gaps[k]
            pieces.append((x, y, text, boxed, font))
            x += draw.textlength(text, font=font) + tails[k]
        y += heights[ln_no]
    font = fonts_[0]
    if text_fill.upper() in ("#FFFFFF", "#FFF"):
        _plate(img, draw, pieces, font, stroke, pad, shadow, (look or {}).get("outline") or "")
    # a soft shadow under the plain words (a hard offset copy only, before): it lifts them off a busy picture
    soft = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd_ = ImageDraw.Draw(soft)
    for x, y, text, boxed, f_ in pieces:
        if not boxed and text.strip() and text_fill.lstrip("#")[:2].upper() >= "80":
            sd_.text((x + shadow // 2, y + shadow // 2), text, font=f_, fill=(0, 0, 0, 200), stroke_width=stroke + 2,
                     stroke_fill=(0, 0, 0, 200))
    soft = soft.filter(ImageFilter.GaussianBlur(max(3, shadow // 2)))
    img.paste(Image.alpha_composite(img.convert("RGBA"), soft).convert("RGB"))
    draw = ImageDraw.Draw(img)
    for x, y, text, boxed, font in pieces:
        if boxed and text.strip():  # the highlighted words sit on a filled accent block (high-CTR look)
            lead_sp = draw.textlength(text[: len(text) - len(text.lstrip())], font=font)
            tw = draw.textlength(text.strip(), font=font)
            bt, bb = draw.textbbox((x, y), text, font=font)[1::2]  # hug the real ink, marks included
            x0 = x + lead_sp
            draw.rounded_rectangle([x0 - pad + shadow // 2, bt - pad // 3 + shadow // 2, x0 + tw + pad + shadow // 2, bb + pad // 3 + shadow // 2], radius=pad, fill="#000000")
            draw.rounded_rectangle([x0 - pad, bt - pad // 3, x0 + tw + pad, bb + pad // 3], radius=pad, fill=accent)
    for x, y, text, boxed, font in pieces:
        if boxed:
            draw.text((x, y), text, font=font, fill="#111111")
        else:  # plain words: drop shadow for depth, outline for small sizes
            dark = text_fill.lstrip("#")[:2].upper() < "80"  # dark text gets a light outline and shadow
            draw.text((x + shadow, y + shadow), text, font=font, fill="#FFFFFF" if dark else "#000000")
            draw.text((x, y), text, font=font, fill=text_fill, stroke_width=stroke, stroke_fill="#FFFFFF" if dark else "#000000")
    img.save(out, "JPEG", quality=93)
    # where the ink really is (outline, shadow and highlight blocks included), as fractions of the frame: the layout
    # rules are measured on this, not on the box the text was asked to fill
    boxes = [draw.textbbox((x, y), t, font=f_, stroke_width=stroke) for x, y, t, _, f_ in pieces if t.strip()]
    if not boxes:
        return None
    x0, y0 = min(b[0] for b in boxes) - pad, min(b[1] for b in boxes) - pad
    x1, y1 = max(b[2] for b in boxes) + pad + shadow, max(b[3] for b in boxes) + pad + shadow
    return [max(0.0, x0 / w), max(0.0, y0 / h), min(1.0, x1 / w), min(1.0, y1 / h)]
