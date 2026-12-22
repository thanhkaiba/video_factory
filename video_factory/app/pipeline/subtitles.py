"""Subtitle chunking and ASS output.

Timing is exact per scene (each scene is synthesised separately, so its audio
start and length are known) and proportional to text length inside a scene.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

from .. import languages
from . import fonts

_PUNCT_VI = re.compile(r"(?<=[,.;:!?…])\s+")

# What a viewer's eye looks for in a line: an amount, a price, a percentage, an age, a date, a time. Kept on one page
# (the space inside "5 triệu" becomes unbreakable) and drawn in the highlight colour.
_UNIT_VI = (r"(?:nghìn|ngàn|triệu|tỷ|tỉ)(?:\s(?:đồng|USD|đô))?|%|₫|đ|đồng|k|USD|đô|tuổi|năm|tháng|ngày|giờ|phút|giây|tuần"
            r"|km|kg|cm|mm|m|lít|độ|lần|người")
NUM_SPACE = re.compile(r"(?<![\w.,])(\$?\d{1,3}(?:[.,]\d{3})+|\$?\d+(?:[.,]\d+)?(?:/\d{1,2}(?:/\d{2,4})?)?)(?:(\s?)(" + _UNIT_VI + r")(?!\w))?", re.I)
NUM_JA = re.compile(r"[0-9０-９][0-9０-９,，.．]*(?:万円|億円|円|万元|亿元|元|块|万|億|亿|歳|岁|年|か月|ヶ月|个月|月|日|号|時間|小时|時|点|分|秒|%|％|人|回|次)?")
# a page should not end on a word that leans on the next one ("của", "và", "những"...): it moves to the next page
_LEAN_VI = {"và", "của", "là", "thì", "mà", "những", "các", "một", "với", "để", "bởi", "rằng", "nhưng", "hoặc", "tại", "khi", "nếu",
            "vì", "đã", "đang", "sẽ", "the", "a", "an", "of", "and", "to"}


def _glue_numbers(text: str) -> str:
    """'5 triệu' -> '5\u00a0triệu': the page splitter breaks on ordinary spaces only."""
    return NUM_SPACE.sub(lambda m: m.group(1) + (("\u00a0" if m.group(2) else "") + m.group(3).replace(" ", "\u00a0") if m.group(3) else ""), text)


def light_numbers(text: str, lang: str, on: str, off: str) -> str:
    """The numbers of a subtitle line wrapped in colour overrides (ASS): `on` before, `off` after."""
    rx = NUM_SPACE if languages.get(lang)["word_mode"] == "space" else NUM_JA
    return rx.sub(lambda m: f"{on}{m.group(0)}{off}" if m.group(0).strip() else m.group(0), text)


def _no_tails(parts: list[str], limit: int) -> list[str]:
    """Inside one clause: a last page of one or two words takes a word from the page before; a page ending on a word
    that leans on the next one gives that word to the next page - as long as the pages still fit."""
    room = limit + 6
    for k in range(len(parts) - 1):
        a, b = parts[k].split(" "), parts[k + 1].split(" ")
        while len(a) > 2 and a[-1].lower().strip(",.") in _LEAN_VI and len(" ".join([a[-1], *b])) <= room:
            b.insert(0, a.pop())
        parts[k], parts[k + 1] = " ".join(a), " ".join(b)
    if len(parts) >= 2:
        a, b = parts[-2].split(" "), parts[-1].split(" ")
        while len(b) <= 2 and len(a) >= 5 and len(" ".join([a[-1], *b])) <= room:
            b.insert(0, a.pop())
        parts[-2], parts[-1] = " ".join(a), " ".join(b)
    return [p for p in parts if p.strip()]


def _ja_phrases(text: str) -> list[str]:
    try:
        import budoux

        return budoux.load_default_japanese_parser().parse(text)
    except Exception:
        return re.findall(r"[^、。！？]+[、。！？]?", text)


def chunk(text: str, lang: str, max_chars: int) -> list[str]:
    """Split one scene's narration into subtitle pages that never cut a word or phrase."""
    text = " ".join(text.split())
    if not text:
        return []
    mode = languages.get(lang)["word_mode"]
    if mode != "space":
        out = []
        for sentence in re.findall(r"[^。！？!?]+[。！？!?]?", text):
            target = len(sentence) / math.ceil(len(sentence) / max_chars)
            cur = ""
            for ph in _ja_phrases(sentence) if mode == "japanese" else re.findall(r"[^、，,]+[、，,]?", sentence):
                if cur and (len(cur) + len(ph) > max_chars or len(cur) >= target):
                    out.append(cur)
                    cur = ""
                while len(ph) > max_chars:  # one unbreakable run longer than a page
                    out.append(ph[:max_chars])
                    ph = ph[max_chars:]
                cur += ph
            if cur:
                out.append(cur)
        return [c.rstrip("、。") for c in out if c.strip("、。 ")]
    out = []
    text = _glue_numbers(text)
    for clause in _PUNCT_VI.split(text):
        # balanced pages: a long clause is cut into equal parts, not "full line + two leftover words"
        target = len(clause) / math.ceil(len(clause) / max_chars)
        cur, parts = "", []
        for word in clause.split(" "):
            if cur and (len(cur) + 1 + len(word) > max_chars or len(cur) >= target):
                parts.append(cur)
                cur = word
            else:
                cur = f"{cur} {word}".strip()
        if cur:
            parts.append(cur)
        out += _no_tails(parts, max_chars)
    # merge a very short tail into the previous page when it fits
    merged: list[str] = []
    for c in out:
        if merged and len(c) <= 6 and len(merged[-1]) + 1 + len(c) <= max_chars + 6:
            merged[-1] += " " + c
        else:
            merged.append(c)
    return merged


def max_chars(lang: str, fmt: str, style: str = "page") -> int:
    spec = languages.get(lang)
    n = int(spec["subtitle_chars"]["short" if fmt == "short" else "long"])
    if style == "word":  # a couple of words at a time, large
        return 12 if spec["word_mode"] == "space" else 6
    return n


def tokens(page: str, lang: str) -> list[str]:
    """Units highlighted one by one in karaoke style."""
    mode = languages.get(lang)["word_mode"]
    if mode == "space":
        return [w + " " for w in page.split(" ") if w]
    return _ja_phrases(page) if mode == "japanese" else list(page)


def build_events(scenes: list[dict], lang: str, fmt: str, style: str = "page") -> list[tuple[float, float, str]]:
    """scenes carry narration, start (s), voice_start (s) and audio_dur (s)."""
    events = []
    limit = max_chars(lang, fmt, style)
    for sc in scenes:
        pages = chunk(sc["narration"], lang, limit)
        weights = [max(1, len(p.replace(" ", ""))) for p in pages]
        total = sum(weights)
        t = sc["start"] + sc["voice_start"]
        for page, w in zip(pages, weights):
            d = sc["audio_dur"] * w / total
            events.append((t, t + d, page))
            t += d
    return events


def _ass_color(hex_color: str, alpha: int = 0) -> str:
    h = (hex_color or "#FFFFFF").lstrip("#")
    if len(h) != 6:
        h = "FFFFFF"
    return f"&H{alpha:02X}{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def _ts(t: float) -> str:
    cs = max(0, int(round(t * 100)))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def write_ass(events, out: Path, cfg: dict, width: int, height: int, hook: str | None = None) -> None:
    """Burned-in subtitles; `hook` is shown big at the top for the first ~3 s (feeds autoplay muted)."""
    lang, fmt = cfg["language"], cfg["format"]
    family = cfg.get("subtitle_font") or fonts.pick(lang)[1]
    style = cfg.get("subtitle_style") or "page"
    size = int(cfg.get("subtitle_size") or (width * 0.085 if fmt == "short" else height * 0.068) * (1.35 if style == "word" else 1))
    base, accent = _ass_color(cfg.get("subtitle_color")), _ass_color(cfg.get("subtitle_highlight") or "#FFE600")
    # karaoke: text starts in the secondary colour and fills with the primary one as it is spoken
    primary, secondary = (accent, base) if style == "karaoke" else (base, "&H000000FF")
    margin_v = int(height * (0.24 if fmt == "short" else 0.07))
    outline = max(2, size // 12)
    # a plate behind each line instead of an outline (subtitle_box "#RRGGBB", how see-through: subtitle_box_alpha
    # 0-255): JP's documentary lines sit on a lightly see-through white band, dark letters (the owner, 2026-12-19).
    # BorderStyle 4 (libass): one box around the whole line in BackColour; style 3 boxes every coloured run on its
    # own and the overlaps showed as darker stripes around the highlighted numbers
    # the channel's badge sits in the bottom-right corner (render.py): the lines stay clear of it, still centred
    side_m = int(width * (0.13 if cfg.get("watermark") and cfg.get("watermark_pos", "br") != "tr" and fmt != "short" else 0.06))
    box = str(cfg.get("subtitle_box") or "").strip()
    if box:
        alpha = max(0, min(255, int(cfg.get("subtitle_box_alpha") if cfg.get("subtitle_box_alpha") is not None else 70)))
        edge, back, border, pad, shadow = "&HFF000000", _ass_color(box, alpha), 4, max(4, size // 5), 0   # no ring round the letters
    else:
        edge, back, border, pad, shadow = "&H00000000", "&H96000000", 1, outline, max(1, outline // 2)
    pop = r"{\fscx85\fscy85\t(0,90,\fscx100\fscy100)}" if fmt == "short" or style == "word" else r"{\fad(60,40)}"

    lit = cfg.get("sub_numbers") is not False   # numbers in the highlight colour (not in karaoke, where colour shows the timing)
    pos = cfg.get("subtitle_pos")  # (x, y): every line centred on this point (a translation laid over the source's own subtitles)
    if pos:   # an: 5 centred on the point, 8 hanging under it, 2 standing on it (vietsub "under": below the source line)
        an = {"top": 8, "bottom": 2}.get(str(cfg.get("subtitle_anchor") or ""), 5)
        pop = f"{{\\an{an}\\pos({int(pos[0])},{int(pos[1])})}}" + pop

    def body(a: float, b: float, text: str) -> str:
        text = text.replace("{", "(").replace("}", ")")
        if style != "karaoke":
            return pop + (light_numbers(text, lang, "{\\1c" + accent + "&}", "{\\1c" + primary + "&}") if lit else text)
        parts = tokens(text, lang)
        total = sum(max(1, len(p.strip())) for p in parts) or 1
        return "".join(f"{{\\kf{max(1, round((b - a) * 100 * max(1, len(p.strip())) / total))}}}{p}" for p in parts).rstrip()

    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{family},{size},{primary},{secondary},{edge},{back},-1,0,0,0,100,100,0,0,{border},{pad},{shadow},2,{side_m},{side_m},{margin_v},1
Style: Hook,{family},{int(size * 1.45)},{accent},{base},&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,{outline + 2},{max(1, outline // 2)},8,{int(width * 0.07)},{int(width * 0.07)},{int(height * (0.16 if fmt == "short" else 0.08))},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [f"Dialogue: 0,{_ts(a)},{_ts(b)},Sub,,0,0,0,,{body(a, b, text)}" for a, b, text in events]
    if hook and hook.strip():
        lines.insert(0, f"Dialogue: 1,{_ts(0.15)},{_ts(3.3)},Hook,,0,0,0,,{{\\fad(150,300)}}{hook.strip().replace('{', '(').replace('}', ')')}")
    out.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")


def _wide(text: str) -> float:
    """A line's width in letters of its size (a Japanese or Chinese one is a whole letter wide, a Latin one about half)."""
    return sum(1.0 if ord(c) > 0x2E80 else 0.56 for c in str(text or ""))


def rows_of(parts: list[str], fit: float) -> list[int]:
    """Where a line too wide for the frame is broken: the indexes of the parts that start a new row, the rows about even.
    Only for a script written without spaces: libass breaks a line at spaces alone, and a Japanese one ran off both sides
    of the Short (JP #144, 2026-12-22)."""
    total = sum(_wide(p) for p in parts)
    if total <= fit or len(parts) < 2 or any(" " in p for p in parts):
        return []
    n = math.ceil(total / fit)
    cuts, acc = [], 0.0
    for i, p in enumerate(parts):
        if i and len(cuts) < n - 1 and acc + _wide(p) / 2 > total / n * (len(cuts) + 1):
            cuts.append(i)
        acc += _wide(p)
    return cuts


def write_teaser_ass(events, t0: float, length: float, out: Path, lang: str, family: str, accent: str = "#FFE600", bottom: int = 470,
                     size: int = 74, left: int = 70, right: int = 70, title: dict | None = None, cta: dict | None = None) -> int:
    """Everything written on a vertical Short (1080 x 1920) cut from a long video at t0, as one subtitle file:

    - the lines said in that stretch, large, each word filling with the accent colour as it is spoken;
    - `title` {"lines": [...], "family", "size", "x", "y" (the block's bottom edge), "hot": word to colour}: the Short's
      headline in the channel's display font, each line centred, popping in and staying for the whole clip, its key
      word (the number) in the accent colour;
    - `cta` {"text", "y" (top edge), "size", "from" (seconds)}: the call to watch the episode, on a dark plate, fading
      in for the last seconds.

    Returns how many spoken lines were written."""
    outline = 6
    esc = lambda s: str(s).replace("{", "(").replace("}", ")").replace("\\", "/")  # noqa: E731 - text is never an override tag
    extra_styles, extra = "", []
    if title and title.get("lines"):
        ts = int(title.get("size") or 92)
        extra_styles += (f"Style: Title,{title.get('family') or family},{ts},&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,100,100,1,0,1,"
                         f"{max(5, ts // 13)},3,2,40,40,0,1\n")
        hot, done, rows = str(title.get("hot") or "").strip(), False, []
        heads = []
        for ln in title["lines"]:   # a headline without spaces, broken by us: after its key word when that comes first
            ln, fit = str(ln), 1000 / ts
            at = ln.casefold().find(hot.casefold()) if hot else -1
            cut = at + len(hot) if at == 0 else at if at > 0 else 0
            while cut and cut < len(ln) and ln[cut] in "？！?!、。」』":
                cut += 1
            if _wide(ln) > fit and " " not in ln and 0 < cut < len(ln) and max(_wide(ln[:cut]), _wide(ln[cut:])) <= fit:
                heads += [ln[:cut], ln[cut:]]
                continue
            parts = tokens(ln, lang)
            edges = [0, *rows_of(parts, fit), len(parts)]
            heads += ["".join(parts[a:b]) for a, b in zip(edges, edges[1:])] if len(edges) > 2 else [ln]
        for ln in heads:
            ln = esc(ln)
            if hot and not done and hot.casefold() in ln.casefold():   # the key word once, in the accent colour
                i = ln.casefold().index(hot.casefold())
                ln = f"{ln[:i]}{{\\c{_ass_color(accent)}}}{ln[i:i + len(hot)]}{{\\c&H00FFFFFF&}}{ln[i + len(hot):]}"
                done = True
            rows.append(ln)
        x, y = int(title.get("x") or 540), int(title.get("y") or 400)
        extra.append(f"Dialogue: 2,{_ts(0)},{_ts(length)},Title,,0,0,0,,{{\\an2\\pos({x},{y})\\fad(180,0)\\fscx84\\fscy84\\t(0,260,\\fscx100\\fscy100)}}" + "\\N".join(rows))
    if cta and cta.get("text"):
        cs = int(cta.get("size") or 44)
        extra_styles += f"Style: Cta,{family},{cs},{_ass_color(accent)},&H00FFFFFF,&H5A000000,&H5A000000,-1,0,0,0,100,100,0,0,3,14,0,8,40,40,0,1\n"
        start = max(0.0, min(length - 1.0, float(cta.get("from") or 0)))
        extra.append(f"Dialogue: 1,{_ts(start)},{_ts(length)},Cta,,0,0,0,,{{\\an8\\pos(540,{int(cta.get('y') or 1300)})\\fad(350,0)}}{esc(cta['text'])}")
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{family},{size},{_ass_color(accent)},&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,{outline},2,2,{left},{right},{bottom},1
{extra_styles}
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for a, b, text in events:
        if b <= t0 or a >= t0 + length:
            continue
        a, b = max(0.0, a - t0), min(length, b - t0)
        if b - a < 0.25:
            continue
        text = text.replace("{", "(").replace("}", ")")
        parts = tokens(text, lang)
        total = sum(max(1, len(p.strip())) for p in parts) or 1
        cuts, brk = rows_of(parts, (1080 - left - right) / size), "\\N"
        k = "".join(f"{brk if i in cuts else ''}{{\\kf{max(1, round((b - a) * 100 * max(1, len(p.strip())) / total))}}}{p}" for i, p in enumerate(parts)).rstrip()
        low = max(1, bottom - round(0.62 * size * len(cuts))) if cuts else 0   # (two rows hang a little lower, off the picture above)
        lines.append(f"Dialogue: 0,{_ts(a)},{_ts(b)},Cap,,0,0,{low},,{{\\fscx90\\fscy90\\t(0,80,\\fscx100\\fscy100)}}{k}")
    out.write_text(head + "\n".join(extra + lines) + "\n", encoding="utf-8")
    return len(lines)


def write_srt(events, out: Path) -> None:
    def ts(t: float) -> str:
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"

    out.write_text("\n".join(f"{i + 1}\n{ts(a)} --> {ts(b)}\n{text}\n" for i, (a, b, text) in enumerate(events)), encoding="utf-8")
