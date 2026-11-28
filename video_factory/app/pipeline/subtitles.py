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
    for clause in _PUNCT_VI.split(text):
        # balanced pages: a long clause is cut into equal parts, not "full line + two leftover words"
        target = len(clause) / math.ceil(len(clause) / max_chars)
        cur = ""
        for word in clause.split(" "):
            if cur and (len(cur) + 1 + len(word) > max_chars or len(cur) >= target):
                out.append(cur)
                cur = word
            else:
                cur = f"{cur} {word}".strip()
        if cur:
            out.append(cur)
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
    pop = r"{\fscx85\fscy85\t(0,90,\fscx100\fscy100)}" if fmt == "short" or style == "word" else r"{\fad(60,40)}"

    def body(a: float, b: float, text: str) -> str:
        text = text.replace("{", "(").replace("}", ")")
        if style != "karaoke":
            return pop + text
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
Style: Sub,{family},{size},{primary},{secondary},&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,{outline},{max(1, outline // 2)},2,{int(width * 0.06)},{int(width * 0.06)},{margin_v},1
Style: Hook,{family},{int(size * 1.45)},{accent},{base},&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,{outline + 2},{max(1, outline // 2)},8,{int(width * 0.07)},{int(width * 0.07)},{int(height * (0.16 if fmt == "short" else 0.08))},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [f"Dialogue: 0,{_ts(a)},{_ts(b)},Sub,,0,0,0,,{body(a, b, text)}" for a, b, text in events]
    if hook and hook.strip():
        lines.insert(0, f"Dialogue: 1,{_ts(0.15)},{_ts(3.3)},Hook,,0,0,0,,{{\\fad(150,300)}}{hook.strip().replace('{', '(').replace('}', ')')}")
    out.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")


def write_srt(events, out: Path) -> None:
    def ts(t: float) -> str:
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"

    out.write_text("\n".join(f"{i + 1}\n{ts(a)} --> {ts(b)}\n{text}\n" for i, (a, b, text) in enumerate(events)), encoding="utf-8")
