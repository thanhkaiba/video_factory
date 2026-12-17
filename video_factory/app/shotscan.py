"""Shot-by-shot breakdown of a video (逐帧拉片, after Toonflow's frameAnalysisNode; the owner, 2026-12-17: "làm theo
họ"): where every cut is, a picture of each shot, and - when asked - what an AI sees in each shot (shot size, camera
angle, movement, who is in it, what happens) plus a summary of the cutting rhythm.

Used to learn how a model channel cuts (Hiên Nhà 199x: ~3 s shots, all dialogue) and to look over our own videos.

    python -m app.shotscan <video file> [out folder] [--ai]

Writes <out>/shots.json ({video, duration, shots: [{n, start, end, dur, frames, ...ai}], stats, summary}) and the
pictures <out>/frames/NNN_{a,b,c}.jpg (start, middle, end of each shot)."""
from __future__ import annotations

import json
import re
import statistics
import subprocess
import sys
from pathlib import Path

from . import config

FLOOR = 0.010       # ffmpeg's scene score (0-1) a cut must reach at least: drawn videos in one palette cut softly
RATIO = 8           # ... and this many times the usual change of the second before it (Toonflow: x3 on its own score;
                    # measured on Tập 4: x8 found the cuts a contact sheet shows, x3 cut at every subtitle change)
LOOK_BACK = 1.2     # seconds of "usual change" before a frame
MIN_SHOT = 0.6      # seconds: a "cut" closer than this to the last one is a flash or a fast move, not a shot
FRAME_W = 640       # the pictures of each shot, as wide as Toonflow sends them to the AI
AI_BATCH = 6        # shots looked at in one AI answer (3 pictures each)

SHOT_SCHEMA = {"type": "object", "properties": {"shots": {"type": "array", "items": {"type": "object", "properties": {
    "n": {"type": "integer"},
    "shot_size": {"type": "string", "description": "extreme wide / wide / full / medium / close-up / extreme close-up / insert (hands or a thing)"},
    "angle": {"type": "string", "description": "eye level / high / low / over-the-shoulder / top-down / POV"},
    "movement": {"type": "string", "description": "static / pan / tilt / push in / pull out / tracking / handheld / zoom"},
    "people": {"type": "integer", "description": "people whose face or body is clearly in the shot"},
    "speaking": {"type": "string", "description": "who seems to be talking (mouth moving), or 'none'"},
    "description": {"type": "string", "description": "one sentence: who is where, doing what"}},
    "required": ["n", "shot_size", "angle", "movement", "people", "speaking", "description"]}}},
    "required": ["shots"]}

SUMMARY_SCHEMA = {"type": "object", "properties": {
    "summary": {"type": "string"}, "rhythm": {"type": "string"}, "editing": {"type": "string"},
    "dialogue_coverage": {"type": "string"}, "lessons": {"type": "array", "items": {"type": "string"}}},
    "required": ["summary", "rhythm", "editing", "dialogue_coverage", "lessons"]}


def _ff(name: str) -> str:
    exe = config.find_tool(name)
    if not exe:
        raise RuntimeError(f"Không tìm thấy {name}")
    return exe


def duration(video: Path) -> float:
    out = subprocess.run([_ff("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                         capture_output=True, text=True, timeout=120)
    return float((out.stdout or "0").strip() or 0)


def scores(video: Path) -> list[tuple[float, float]]:
    """(time, ffmpeg scene score) of every frame, on a small copy of the picture (fast)."""
    p = subprocess.run([_ff("ffmpeg"), "-hide_banner", "-nostats", "-i", str(video), "-an",
                        "-vf", "scale=192:-2,select='gte(scene,0)',metadata=print", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
    t = [float(x) for x in re.findall(r"pts_time:([0-9.]+)", p.stderr or "")]
    v = [float(x) for x in re.findall(r"scene_score=([0-9.]+)", p.stderr or "")]
    return list(zip(t, v))


def cuts_in(sc: list[tuple[float, float]], floor: float = FLOOR, ratio: float = RATIO, min_shot: float = MIN_SHOT) -> list[float]:
    """The cut times: a frame whose change is at least `floor`, `ratio` times the usual change of the second before
    it (Toonflow's adaptive threshold), and the biggest change within +-0.3 s."""
    if not sc:
        return []
    fps = max(1.0, (len(sc) - 1) / max(1e-6, sc[-1][0] - sc[0][0]))
    back, near = max(3, round(LOOK_BACK * fps)), max(1, round(0.3 * fps))
    v = [x for _, x in sc]
    out: list[float] = []
    for i, (t, x) in enumerate(sc):
        if t - sc[0][0] < min_shot or x < floor or x != max(v[max(0, i - near):i + near + 1]):   # (the first frame is no cut)
            continue
        before = v[max(0, i - back):max(0, i - 2)]
        if x < ratio * (statistics.median(before) if before else 0.0):
            continue
        if not out or t - out[-1] >= min_shot:
            out.append(t)
    return out


def cut_times(video: Path) -> list[float]:
    return cuts_in(scores(video))


def shots_from(cuts: list[float], total: float, min_shot: float = MIN_SHOT) -> list[tuple[float, float]]:
    """[(start, end)] of every shot from the cut times: cuts closer than `min_shot` to the last kept one are dropped (a
    flash, a whip pan), and a last shot shorter than it joins the one before."""
    keep = [0.0]
    for t in sorted(cuts):
        if min_shot <= t <= total - min_shot * 0.5 and t - keep[-1] >= min_shot:
            keep.append(t)
    keep.append(total)
    out = [(round(a, 3), round(b, 3)) for a, b in zip(keep, keep[1:]) if b > a]
    if len(out) > 1 and out[-1][1] - out[-1][0] < min_shot:
        out[-2:] = [(out[-2][0], out[-1][1])]
    return out


def stats(shots: list[tuple[float, float]]) -> dict:
    d = [b - a for a, b in shots]
    if not d:
        return {"shots": 0}
    return {"shots": len(d), "mean": round(statistics.fmean(d), 2), "median": round(statistics.median(d), 2),
            "shortest": round(min(d), 2), "longest": round(max(d), 2),
            "under_2s": sum(x < 2 for x in d), "2_to_4s": sum(2 <= x < 4 for x in d), "4_to_8s": sum(4 <= x < 8 for x in d),
            "over_8s": sum(x >= 8 for x in d)}


def _grab(video: Path, t: float, out: Path) -> Path | None:
    subprocess.run([_ff("ffmpeg"), "-v", "error", "-y", "-ss", f"{max(0.0, t):.3f}", "-i", str(video), "-frames:v", "1",
                    "-vf", f"scale={FRAME_W}:-2", "-q:v", "4", str(out)], capture_output=True, timeout=120)
    return out if out.exists() else None


def frames(video: Path, shots: list[tuple[float, float]], folder: Path) -> list[list[str]]:
    """Three pictures of each shot (just after its start, the middle, just before its end): their file names."""
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for k, (a, b) in enumerate(shots):
        pad = min(0.15, (b - a) / 4)
        got = []
        for tag, t in (("a", a + pad), ("b", (a + b) / 2), ("c", b - pad)):
            f = folder / f"{k + 1:03d}_{tag}.jpg"
            if f.exists() or _grab(video, t, f):
                got.append(f.name)
        out.append(got)
    return out


def look(shots: list[dict], folder: Path, log=print, ask=None) -> None:
    """What an AI sees in each shot, written into its row. It says 'không chắc' where the pictures do not show it."""
    if ask is None:
        from . import llm
        ask = llm.ask
    system = ("You break a video down shot by shot for a film editor. For each shot you get three pictures (its start, "
              "middle and end, in that order). Say only what the pictures show; where they do not show it (who speaks, a "
              "movement too small to see), say 'unsure'. Keep the shot numbers you are given.")
    for k in range(0, len(shots), AI_BATCH):
        part = shots[k:k + AI_BATCH]
        imgs, rows = [], []
        for s in part:
            fs = [folder / f for f in s.get("frames") or []]
            imgs += fs
            rows.append(f"shot {s['n']}: {s['dur']:.1f} s, pictures {len(imgs) - len(fs) + 1}-{len(imgs)}")
        if not imgs:
            continue
        try:
            got = ask(system, "Shots:\n" + "\n".join(rows), SHOT_SCHEMA, role="checker", images=imgs, max_tokens=4000)
        except Exception as e:  # noqa: BLE001 - the cut list stands without the AI's words
            log(f"AI không xem được các cảnh {part[0]['n']}-{part[-1]['n']}: {e}")
            continue
        by = {int(x.get("n") or 0): x for x in got.get("shots") or [] if isinstance(x, dict)}
        for s in part:
            x = by.get(s["n"])
            if x:
                s.update({kk: x[kk] for kk in ("shot_size", "angle", "movement", "people", "speaking", "description") if kk in x})
        log(f"AI đã xem cảnh {part[0]['n']}-{part[-1]['n']} / {len(shots)}")


def sum_up(shots: list[dict], st: dict, ask=None) -> dict:
    """The rhythm and the cutting of the whole video from the shot list (text only: no pictures again)."""
    if ask is None:
        from . import llm
        ask = llm.ask
    lines = [f"{s['n']}. {s['start']:.1f}-{s['end']:.1f}s ({s['dur']:.1f}s) {s.get('shot_size', '?')}, {s.get('angle', '?')}, "
             f"{s.get('movement', '?')}, {s.get('people', '?')} people, speaking: {s.get('speaking', '?')}: {s.get('description', '')}"
             for s in shots]
    system = ("You are a film editor teaching a team that makes AI-generated dialogue videos. From a shot list, say how this "
              "video is cut: its rhythm (shot lengths and how they change), its editing patterns, how it covers people "
              "talking (who is framed when a line is said, reaction shots, over-the-shoulder, wide shots to re-establish), "
              "and 3-8 concrete lessons the team can copy. Write in Vietnamese.")
    return ask(system, json.dumps(st, ensure_ascii=False) + "\n\n" + "\n".join(lines), SUMMARY_SCHEMA, role="checker", max_tokens=4000)


def scan(video: Path, out: Path, use_ai: bool = False, log=print, ask=None) -> dict:
    """The whole breakdown of `video` into `out` (shots.json, frames/). Pictures already taken are kept."""
    video, out = Path(video), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    total = duration(video)
    cuts = cut_times(video)
    sh = shots_from(cuts, total)
    log(f"{len(sh)} cảnh trong {total:.0f} giây")
    pics = frames(video, sh, out / "frames")
    rows = [{"n": k + 1, "start": a, "end": b, "dur": round(b - a, 2), "frames": pics[k]} for k, (a, b) in enumerate(sh)]
    st = stats(sh)
    doc = {"video": str(video), "duration": round(total, 2), "cut_rule": {"floor": FLOOR, "ratio": RATIO}, "stats": st, "shots": rows}
    if use_ai:
        look(rows, out / "frames", log, ask)
        try:
            doc["summary"] = sum_up(rows, st, ask)
        except Exception as e:  # noqa: BLE001 - asked again without looking at the shots again
            log(f"Chưa tóm tắt được: {e}")
    (out / "shots.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return doc


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    video = Path(args[0])
    out = Path(args[1]) if len(args) > 1 else video.parent / f"{video.stem}_shots"
    doc = scan(video, out, use_ai="--ai" in argv)
    print(json.dumps(doc["stats"], ensure_ascii=False))
    print(out / "shots.json")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
