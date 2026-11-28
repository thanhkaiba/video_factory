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


def max_chars(lang: str, fmt: str) -> int:
    return int(languages.get(lang)["subtitle_chars"]["short" if fmt == "short" else "long"])


def build_events(scenes: list[dict], lang: str, fmt: str) -> list[tuple[float, float, str]]:
    """scenes carry narration, start (s), voice_start (s) and audio_dur (s)."""
    events = []
    limit = max_chars(lang, fmt)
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


def write_ass(events, out: Path, cfg: dict, width: int, height: int) -> None:
    lang, fmt = cfg["language"], cfg["format"]
    family = cfg.get("subtitle_font") or fonts.pick(lang)[1]
    size = int(cfg.get("subtitle_size") or (width * 0.085 if fmt == "short" else height * 0.068))
    margin_v = int(height * (0.24 if fmt == "short" else 0.07))
    outline = max(2, size // 12)
    pop = r"{\fscx88\fscy88\t(0,90,\fscx100\fscy100)}" if fmt == "short" else r"{\fad(60,40)}"
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{family},{size},{_ass_color(cfg.get('subtitle_color'))},&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,{outline},{max(1, outline // 2)},2,{int(width * 0.06)},{int(width * 0.06)},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [f"Dialogue: 0,{_ts(a)},{_ts(b)},Sub,,0,0,0,,{pop}{text.replace('{', '(').replace('}', ')')}" for a, b, text in events]
    out.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")


def write_srt(events, out: Path) -> None:
    def ts(t: float) -> str:
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"

    out.write_text("\n".join(f"{i + 1}\n{ts(a)} --> {ts(b)}\n{text}\n" for i, (a, b, text) in enumerate(events)), encoding="utf-8")
