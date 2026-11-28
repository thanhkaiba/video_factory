"""Background music: generated locally with ACE-Step through ComfyUI, or picked from data/music."""
from __future__ import annotations

import random
from pathlib import Path

from .. import config
from . import images

EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac"}
# mood -> (bpm, key) handed to ACE-Step
MOODS = {
    "calm": (78, "C major"),
    "upbeat": (122, "G major"),
    "dramatic": (100, "D minor"),
    "mysterious": (88, "A minor"),
    "emotional": (72, "E minor"),
    "epic": (110, "C minor"),
}
MAX_SECONDS = 240  # longer videos loop the track


def library_count() -> int:
    return sum(1 for p in config.MUSIC.rglob("*") if p.suffix.lower() in EXTS)


def from_library(mood: str, seed: int) -> Path | None:
    pool = [p for p in (config.MUSIC / mood).glob("*") if p.suffix.lower() in EXTS] if mood and (config.MUSIC / mood).is_dir() else []
    if not pool:
        pool = [p for p in config.MUSIC.rglob("*") if p.suffix.lower() in EXTS]
    return random.Random(seed).choice(sorted(pool)) if pool else None


def generate(prompt: str, mood: str, seconds: float, out: Path, seed: int | None = None) -> None:
    bpm, key = MOODS.get(mood, MOODS["calm"])
    tags = f"{prompt.rstrip('. ')}. Instrumental background music, no vocals, {bpm} BPM"
    wf = images.build_workflow(
        config.get("music_workflow"),
        {"%PROMPT%": tags, "%SEED%": seed if seed is not None else random.randint(1, 2**31 - 1), "%SECONDS%": float(min(max(seconds, 20), MAX_SECONDS)), "%BPM%": bpm, "%KEY%": key},
    )
    out.write_bytes(images.comfy_run(wf, "audio", timeout=1800))
