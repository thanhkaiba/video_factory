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


INDEX = "index.json"   # in data/music: what each made track is (mood, the words it was asked with, where it came from)


def _tags(text: str) -> set[str]:
    import re

    return {w for w in re.findall(r"[a-z]+", str(text).lower()) if len(w) > 2 and w not in ("the", "and", "with", "for", "music", "background", "instrumental", "vocals")}


def _index() -> list[dict]:
    import json

    try:
        rows = json.loads((config.MUSIC / INDEX).read_text(encoding="utf-8"))
        return rows if isinstance(rows, list) else []
    except (OSError, ValueError):
        return []


def keep(src: Path, prompt: str, mood: str, source: str) -> Path:
    """A track that was made through an API goes into the library (data/music/<mood>) with its tags: the library
    backend can pick it, and the same music asked for again is found instead of being made (and paid for) again."""
    import hashlib
    import json
    import shutil
    import time

    folder = config.MUSIC / (mood if mood in MOODS else "other")
    folder.mkdir(parents=True, exist_ok=True)
    dst = folder / f"gen_{hashlib.sha1((mood + '|' + prompt).encode('utf-8')).hexdigest()[:12]}.mp3"
    shutil.copyfile(src, dst)
    rel = dst.relative_to(config.MUSIC).as_posix()
    rows = [r for r in _index() if r.get("file") != rel]
    rows.append({"file": rel, "mood": mood, "prompt": prompt.strip(), "tags": sorted(_tags(prompt)), "source": source, "at": int(time.time())})
    (config.MUSIC / INDEX).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return dst


def kept(prompt: str, mood: str) -> Path | None:
    """The track already made for this music: the same mood and nearly the same words."""
    want = _tags(prompt)
    best = None
    for r in _index():
        have = set(r.get("tags") or [])
        p = config.MUSIC / str(r.get("file") or "")
        if not want or not have or (r.get("mood") or "") != (mood or "") or not p.is_file():
            continue
        j = len(want & have) / len(want | have)
        if j >= 0.6 and (best is None or j > best[0]):
            best = (j, p)
    return best[1] if best else None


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


# what each mood adds to the video's own music prompt, and how loud that stretch sits against the others
SHADE = {
    "calm": ("Quieter and sparser here: slow, few instruments, long notes, lots of air.", 0.9),
    "mysterious": ("Dark and suspended here: sparse low drones, a hesitant melody, no drive.", 0.95),
    "dramatic": ("Tension building here: a steady low pulse, the strings pressing forward, restrained.", 1.1),
    "epic": ("The climax here: fuller, driving percussion, the whole ensemble, urgent but never busy over a narrator.", 1.25),
    "emotional": ("Tender and reflective here: one solo instrument over soft low strings, slower, resolving.", 0.95),
    "upbeat": ("Lighter and brighter here: a gentle forward movement.", 1.0),
}


def plan(scenes: list[dict], timeline: list[dict], base: str) -> list[tuple[str, float]]:
    """The video's music by chapter: [(mood, seconds)], one stretch per chapter (short ones joined to their
    neighbour). The mood follows how tense the chapter is when the edit's rhythm marked it (mostly peaks: epic;
    building: dramatic; calm: the video's own mood), else where it falls in the story (the opening dark and
    suspended, the middle the video's own mood, the climax at 60-90 %, the last chapter looking back)."""
    base = base if base in MOODS else "dramatic"
    chapters: list[dict] = []
    for sc, tl in zip(scenes, timeline):
        name = str(sc.get("chapter") or "")
        if not chapters or chapters[-1]["name"] != name:
            chapters.append({"name": name, "start": tl["start"], "dur": 0.0, "t": []})
        chapters[-1]["dur"] += tl["dur"]
        chapters[-1]["t"].append(sc.get("tension"))
    total = sum(c["dur"] for c in chapters) or 1.0
    out: list[tuple[str, float]] = []
    for k, c in enumerate(chapters):
        marks = [t for t in c["t"] if t]
        mid = (c["start"] + c["dur"] / 2) / total
        if k == len(chapters) - 1 and len(chapters) > 2:
            mood = "emotional"
        elif marks:
            peak, rising = marks.count("peak") / len(marks), marks.count("rising") / len(marks)
            mood = "epic" if peak >= 0.3 else "dramatic" if peak + rising >= 0.5 else base if base in ("calm", "mysterious", "emotional") else "mysterious" if k == 0 else "calm"
        else:
            mood = "mysterious" if k == 0 and len(chapters) > 2 else "epic" if 0.6 <= mid <= 0.9 and len(chapters) > 3 else base
        if out and (c["dur"] < 45 or out[-1][0] == mood):   # a short chapter, or the same mood again: one stretch
            out[-1] = (out[-1][0], out[-1][1] + c["dur"])
        else:
            out.append((mood, c["dur"]))
    if len(out) > 1 and out[0][1] < 45:   # a short opening goes with what follows
        out[1] = (out[1][0], out[0][1] + out[1][1])
        out.pop(0)
    return out


def generate(prompt: str, mood: str, seconds: float, out: Path, seed: int | None = None, stretches: list | None = None) -> None:
    """The video's background music. `stretches` ([(mood, seconds)], from plan()): each chapter gets its own music in
    its own mood - the video's instruments, shaded and paced for that stretch - and no track is ever played twice (a
    stretch longer than one track gets several, another melody each); every track fades into the next where the
    chapter turns. Without stretches: the one mood for the whole length, still never looped."""
    import subprocess

    from .. import peerjob

    peer = None if config.rented() else peerjob.target()
    if peer is not None:   # the video's sound step on another of the owner's machines: made there, the track sent back
        from .. import gpu_remote

        gpu_remote.music(prompt, mood, seconds, out, peerjob.box(peer, "music"), seed=seed,
                         stretches=[list(s) if isinstance(s, tuple) else s for s in stretches] if stretches else None)
        return
    seed = seed if seed is not None else random.randint(1, 2**31 - 1)
    base = prompt.rstrip(". ")
    # a stretch is (mood, seconds) from plan(), or the music director's {"mood", "seconds", "prompt", "level"}: its own
    # words for that stretch and how present it is
    norm = []
    for st in stretches or [(mood, seconds)]:
        d = st if isinstance(st, dict) else {"mood": st[0], "seconds": st[1]}
        if float(d.get("seconds") or 0) > 0:
            norm.append({"mood": d["mood"] if d.get("mood") in MOODS else mood, "seconds": float(d["seconds"]), "prompt": str(d.get("prompt") or "").strip(), "level": d.get("level")})
    norm = norm or [{"mood": mood, "seconds": seconds, "prompt": "", "level": None}]
    shaded = len({d["mood"] for d in norm}) > 1
    pieces: list[tuple[dict, float]] = []   # (its stretch, seconds on screen) of every track, in order
    for d in norm:
        k = max(1, -(-int(d["seconds"]) // (MAX_SECONDS - int(JOIN))))
        pieces += [(d, d["seconds"] / k)] * k
    while len(pieces) > MAX_TRACKS:   # a very long video: the two shortest neighbours of one stretch share a track
        j = min(range(len(pieces) - 1), key=lambda i: pieces[i][1] + pieces[i + 1][1] + (0 if pieces[i][0] is pieces[i + 1][0] else 10 ** 6))
        pieces[j:j + 2] = [(pieces[j][0], pieces[j][1] + pieces[j + 1][1])]

    def tags_of(d: dict) -> tuple[str, int, str]:
        m = d["mood"]
        bpm, key = MOODS.get(m, MOODS["calm"])
        if d["prompt"]:   # the music director's own words for this stretch
            return f"{d['prompt'].rstrip('. ')}. Instrumental background music under a narrator, no vocals, {bpm} BPM", bpm, key
        return f"{base}. {SHADE[m][0] + ' ' if shaded and m in SHADE else ''}Instrumental background music, no vocals, {bpm} BPM", bpm, key

    def gain_of(d: dict) -> float:
        if d.get("level"):
            return max(0.8, min(1.3, float(d["level"])))
        return SHADE[d["mood"]][1] if shaded and d["mood"] in SHADE else 1.0

    if len(pieces) == 1:
        tags, bpm, key = tags_of(pieces[0][0])
        out.write_bytes(_one(tags, bpm, key, seconds, seed))
        return
    parts: list[Path] = []
    try:
        cmd = [config.find_tool("ffmpeg"), "-y", "-v", "error"]
        graph, last = [], ""
        for k, (m, secs) in enumerate(pieces):
            tags, bpm, key = tags_of(m)
            want = min(MAX_SECONDS, secs + (JOIN if k < len(pieces) - 1 else 0))   # on screen, plus what the fade into the next one eats
            p = out.with_name(f"{out.stem}_{k}.mp3")
            try:
                p.write_bytes(_one(tags, bpm, key, want, seed + k * 7919))
            except Exception:  # noqa: BLE001 - this stretch's track did not come out
                if not parts:
                    raise   # nothing made at all: the caller falls back
                break       # the tracks made so far are joined; the last one runs on (looped) to the end
            parts.append(p)
            cmd += ["-stream_loop", "-1", "-i", str(p)]   # (a track that came out a little short still fills its stretch)
            gain = gain_of(m)
            graph.append(f"[{k}:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=0:{want:.2f},asetpts=PTS-STARTPTS,volume={gain}[p{k}]")
            if k:
                graph.append(f"{last}[p{k}]acrossfade=d={JOIN}:c1=tri:c2=tri[x{k}]")
            last = f"[x{k}]" if k else "[p0]"
        tmp = out.with_name(out.stem + ".join.mp3")
        if len(parts) == 1:   # only the first track came out
            out.write_bytes(parts[0].read_bytes())
            return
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
