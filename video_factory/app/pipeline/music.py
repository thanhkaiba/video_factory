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
MAX_SECONDS = 240  # one track; a longer video gets several different ones, joined (see generate)
MAX_TRACKS = 8
JOIN = 4.0  # seconds one track fades into the next
TURBO, SFT = "music_ace_step_1_5_xl_turbo.json", "music_ace_step_1_5_xl_sft.json"
SFT_MODEL = "acestep_v1.5_xl_sft_bf16.safetensors"


def workflow() -> str:
    """The music workflow in use. The 8-step Turbo model sounded harsh under narration (the owner's ear, against the
    50-step SFT model of the same family): where SFT is on the machine it replaces Turbo."""
    name = config.get("music_workflow") or TURBO
    if name == TURBO:
        try:
            from ..setup import comfy

            if (comfy.models_dir() / "diffusion_models" / SFT_MODEL).exists() and (config.WORKFLOWS / SFT).exists():
                return SFT
        except Exception:  # noqa: BLE001
            pass
    return name


def library_count() -> int:
    return sum(1 for p in config.MUSIC.rglob("*") if p.suffix.lower() in EXTS)


def from_library(mood: str, seed: int) -> Path | None:
    pool = [p for p in (config.MUSIC / mood).glob("*") if p.suffix.lower() in EXTS] if mood and (config.MUSIC / mood).is_dir() else []
    if not pool:
        pool = [p for p in config.MUSIC.rglob("*") if p.suffix.lower() in EXTS]
    return random.Random(seed).choice(sorted(pool)) if pool else None


def _one(tags: str, bpm: int, key: str, seconds: float, seed: int) -> bytes:
    wf = images.build_workflow(workflow(), {"%PROMPT%": tags, "%SEED%": seed, "%SECONDS%": float(min(max(seconds, 20), MAX_SECONDS)), "%BPM%": bpm, "%KEY%": key})
    return images.comfy_run(wf, "audio", timeout=1800)


def generate(prompt: str, mood: str, seconds: float, out: Path, seed: int | None = None) -> None:
    """The video's background music. A video longer than one track gets several different tracks of the same mood
    (another seed each: other melodies, the same instruments and tempo), each fading into the next - one four-minute
    track played five times over is heard as a loop."""
    import subprocess

    bpm, key = MOODS.get(mood, MOODS["calm"])
    tags = f"{prompt.rstrip('. ')}. Instrumental background music, no vocals, {bpm} BPM"
    seed = seed if seed is not None else random.randint(1, 2**31 - 1)
    n = max(1, min(MAX_TRACKS, -(-int(seconds) // (MAX_SECONDS - int(JOIN)))))
    if n == 1:
        out.write_bytes(_one(tags, bpm, key, seconds, seed))
        return
    parts = []
    try:
        for k in range(n):
            p = out.with_name(f"{out.stem}_{k}.mp3")
            p.write_bytes(_one(tags, bpm, key, MAX_SECONDS, seed + k * 7919))
            parts.append(p)
        cmd = [config.find_tool("ffmpeg"), "-y", "-v", "error"]
        for p in parts:
            cmd += ["-i", str(p)]
        graph, last = [], "[0:a]"
        for k in range(1, n):
            graph.append(f"{last}[{k}:a]acrossfade=d={JOIN}:c1=tri:c2=tri[x{k}]")
            last = f"[x{k}]"
        tmp = out.with_name(out.stem + ".join.mp3")
        subprocess.run(cmd + ["-filter_complex", ";".join(graph), "-map", last, "-c:a", "libmp3lame", "-q:a", "2", str(tmp)],
                       check=True, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        tmp.replace(out)
    except subprocess.CalledProcessError as e:   # not joined: the first track alone (looped, as before)
        if parts and parts[0].exists():
            out.write_bytes(parts[0].read_bytes())
        else:
            raise images.ImageError(f"Không ghép được các bản nhạc: {(e.stderr or b'')[-200:]!r}") from e
    finally:
        for p in parts:
            p.unlink(missing_ok=True)
