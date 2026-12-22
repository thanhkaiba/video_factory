"""A channel's 2D puppet host (the owner, 2026-12-20: ペンギン船長 for 世界経済マップ解説).

One character drawn once in a few poses (data/puppets/<name>/: base, talk, talkwide, blink, point_l, point_r, think,
surprise, cheer + puppet.json). On the map and chart scenes he stands in the lower right corner, springs up when a run
of graphics begins, points at the picture, blinks, and his beak opens and shuts with the loudness of the voice (the
talk pictures' beak laid over whatever pose he holds). Drawn here in Python and laid over the scene's clip with ffmpeg:
no GPU, the same on every machine.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import shutil
import subprocess
from pathlib import Path

from .. import config

HEIGHT = 0.36      # the puppet's height, share of the frame's
MARGIN = 0.015     # from the right edge, share of the frame's width
FEET = 0.985       # where his feet stand, share of the frame's height
QUIET, LOUD = 0.16, 0.55   # the voice's loudness (0..1) at which the beak opens, and opens wide
POSES = ("base", "point_l", "point_r", "think", "surprise", "cheer")


def folder(name: str) -> Path | None:
    d = Path(config.DATA) / "puppets" / str(name or "")
    return d if name and (d / "puppet.json").is_file() else None


def files(name: str) -> dict[str, str]:
    """The puppet's pictures and its manifest, by role (sent with a render to another machine)."""
    d = folder(name)
    if not d:
        return {}
    return {p.stem if p.suffix == ".png" else "manifest": str(p) for p in sorted(d.iterdir()) if p.suffix in (".png", ".json")}


def rev(name: str) -> str:
    """What the puppet looks like: a new drawing, a new render of the scenes he is in."""
    h = hashlib.sha256()
    for role, p in sorted(files(name).items()):
        h.update(role.encode())
        h.update(Path(p).read_bytes())
    return h.hexdigest()[:10]


REACT = {"stat_big": "surprise", "before_after": "surprise", "unit_grid": "surprise", "split_compare": "think",
         "case_testimony": "think", "case_doc": "point_l", "case_timeline": "point_l", "map_route_full": "point_l",
         "cross_section": "point_l", "collage": "think"}


def pose_for(text: str, idx: int, first: bool, graphic: dict | None = None) -> str:
    """His gesture for a line: a question makes him think, an exclamation surprises him, a run of graphics begins with him
    pointing at it - or reacting to what it shows (owner, 2026-12-21: livelier JP explainers): a striking number surprises
    him, two sides that disagree make him think; otherwise he points or just talks, in turns."""
    t = (text or "").strip()
    react = REACT.get(str((graphic or {}).get("kind") or ""))
    if first and react:
        return react
    if t.endswith(("?", "？", "か。", "か")) or "？" in t[-6:]:
        return "think"
    if t.endswith(("!", "！")):
        return "surprise"
    if first:
        return "point_l"
    return ("point_l", "base", "point_l", "cheer" if idx % 7 == 0 else "base")[idx % 4]


ASKS_WITHIN = 60.0   # the video's question is put this early (seconds)


def _asks(text: str) -> bool:
    t = (text or "").strip()
    return "?" in t or "？" in t or "でしょうか。" in t or "ますか。" in t or "ですか。" in t


def host_scenes(timeline: list[dict]) -> dict[int, str]:
    """The picture scenes he stands in besides his maps and charts (owner, 2026-12-22: the host leads the video): the
    line that asks the video's question, in its first minute - unless he already asks it on a graphic - and the last
    scene, where he says goodbye. {scene: gesture}. A scene under the opening title or a chapter card is left alone."""
    out: dict[int, str] = {}

    def free(i: int) -> bool:
        return not any(str(c.get("kind") or "").startswith(("hook", "chapter")) for c in timeline[i].get("cards") or [])

    for i, tl in enumerate(timeline):
        if float(tl.get("start") or 0) >= ASKS_WITHIN:
            break
        if _asks(tl.get("narration") or ""):
            if tl.get("graphic"):
                break
            if free(i):
                out[i] = "think"
                break
    last = len(timeline) - 1
    if last > 0 and last not in out and not timeline[last].get("graphic") and free(last):
        out[last] = "cheer"
    return out


def envelope(audio: Path | None, fps: int, frames: int, lead: float = 0.0) -> list[float]:
    """The voice's loudness frame by frame (0..1), starting `lead` seconds into the clip."""
    out = [0.0] * frames
    if not audio or not Path(audio).is_file():
        return out
    try:
        raw = subprocess.run([config.find_tool("ffmpeg"), "-v", "error", "-i", str(audio), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                             capture_output=True, timeout=120, check=True).stdout
    except Exception:  # noqa: BLE001 - a silent puppet rather than none
        return out
    import numpy as np

    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    hop = 16000 / fps
    rms = [float(np.sqrt(np.mean(x[int(k * hop):int((k + 1) * hop)] ** 2))) if int(k * hop) < len(x) else 0.0
           for k in range(int(len(x) / hop) + 1)]
    top = sorted(rms)[int(len(rms) * 0.95)] if rms else 0.0
    if top <= 1e-4:
        return out
    off = int(round(lead * fps))
    for k, v in enumerate(rms):
        if 0 <= k + off < frames:
            out[k + off] = min(1.0, v / top)
    return out


def envelope_of(span: list[dict], fps: int, frames: int) -> list[float]:
    """The loudness of the voices of the lines a shot is read over, one after the other (each from its scene's start
    plus its lead)."""
    out, at = [0.0] * frames, 0.0
    for sc in span:
        one = envelope(Path(sc["audio"]) if sc.get("audio") else None, fps, frames, at + float(sc.get("voice_start") or 0))
        out = [max(x, y) for x, y in zip(out, one)]
        at += float(sc.get("dur") or 0)
    return out


def mouth_track(env: list[float]) -> list[int]:
    """0 shut, 1 open, 2 wide: from the loudness, each shape held two frames at least (no flicker)."""
    out, cur, held = [], 0, 9
    for v in env:
        want = 2 if v >= LOUD else 1 if v >= QUIET else 0
        if want != cur and held >= 2:
            cur, held = want, 0
        held += 1
        out.append(cur)
    return out


def _spring(t: float, zeta: float = 0.42, w: float = 13.0) -> float:
    """0 -> 1 with a little overshoot (a damped spring)."""
    if t <= 0:
        return 0.0
    wd = w * math.sqrt(1 - zeta * zeta)
    return 1 - math.exp(-zeta * w * t) * (math.cos(wd * t) + zeta * w / wd * math.sin(wd * t))


class Rig:
    def __init__(self, parts: dict[str, str], height_px: int):
        from PIL import Image, ImageDraw, ImageFilter

        man = json.loads(Path(parts["manifest"]).read_text(encoding="utf-8"))
        w0, h0 = man["size"]
        self.s = height_px / h0
        self.size = (max(2, round(w0 * self.s)), max(2, round(h0 * self.s)))
        self.own_mouth = set(man.get("own_mouth") or [])
        self.img = {k: Image.open(parts[k]).convert("RGBA").resize(self.size, Image.LANCZOS)
                    for k in (*POSES, "talk", "talkwide", "blink") if k in parts}

        def patch(src: str, box: list[int]):
            b = [round(v * self.s) for v in box]
            m = Image.new("L", self.size, 0)
            ImageDraw.Draw(m).ellipse(b, fill=255)
            m = m.filter(ImageFilter.GaussianBlur(max(1, round(6 * self.s))))
            return self.img[src], m

        self.mouth = {1: patch("talk", man["mouth_box"]), 2: patch("talkwide", man["mouth_box"])} if "talk" in self.img else {}
        self.eyes = patch("blink", man["eyes_box"]) if "blink" in self.img else None
        self._cache: dict = {}

    def face(self, pose: str, mouth: int, blink: bool):
        key = (pose, mouth, blink)
        if key not in self._cache:
            im = self.img.get(pose, self.img["base"]).copy()
            if blink and self.eyes and pose != "surprise":
                im.paste(self.eyes[0], (0, 0), self.eyes[1])
            if mouth and pose not in self.own_mouth and mouth in self.mouth:
                im.paste(self.mouth[mouth][0], (0, 0), self.mouth[mouth][1])
            self._cache[key] = im
        return self._cache[key]


def frames(rig: Rig, pose: str, env: list[float], fps: int, enter: bool, seed: int, out_dir: Path) -> tuple[int, int]:
    """The puppet's frames (RGBA PNG, all one size) for a clip; returns their size."""
    from PIL import Image

    out_dir.mkdir(parents=True, exist_ok=True)
    w, h = rig.size
    pad = round(h * 0.06)
    cw, ch = w + 2 * pad, h + pad
    mouths = mouth_track(env)
    rnd = random.Random(seed)
    blinks, t = set(), rnd.uniform(0.8, 2.0)
    n = len(env)
    while t * fps < n:
        f = int(t * fps)
        blinks.update(range(f, f + 3))
        t += rnd.uniform(2.4, 4.6)
    switch = round(0.35 * fps) if pose != "base" else 0   # a beat in the base pose, then the gesture
    for k in range(n):
        tt = k / fps
        p = "base" if k < switch else pose
        im = rig.face(p, mouths[k], k in blinks)
        dy = 0.0
        sc = 1.0
        if enter:
            s = _spring(tt)
            dy += (1 - s) * h * 0.75
        if switch and switch <= k < switch + 5:   # the gesture lands with a small squash
            sc = 1.0 + 0.035 * math.sin(math.pi * (k - switch) / 5)
        talking = mouths[k] > 0
        dy += math.sin(2 * math.pi * 1.7 * tt) * h * (0.010 if talking else 0.004)
        ang = math.sin(2 * math.pi * 0.33 * tt + seed % 7) * (1.4 if talking else 0.7)
        fr = im
        if sc != 1.0:
            fr = fr.resize((round(w * sc), round(h * sc)))
        fr = fr.rotate(ang, resample=Image.BICUBIC, expand=True, center=(fr.width / 2, fr.height))
        canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        x = (cw - fr.width) // 2
        y = ch - fr.height + round(dy)
        if y < 0:   # (the overshoot of the spring lifts him past the top of his box: his top is cut, never seen)
            fr, y = fr.crop((0, -y, fr.width, fr.height)), 0
        if y < ch:
            canvas.alpha_composite(fr, (max(0, x), y))
        canvas.save(out_dir / f"p_{k + 1:05d}.png", compress_level=1)
    return cw, ch


def side_for(graphic: dict | None, width: int, height: int) -> str:
    """The bottom corner he stands in: a map's corner with the fewest stops and lanes ("r" when even); every other
    graphic keeps room for him at the right (motion.HOST_ROOM)."""
    if not graphic or graphic.get("kind") != "map_route_full":
        return "r"
    try:
        from . import geomap

        pts = geomap.screen_points(graphic, width, height)
    except Exception:  # noqa: BLE001
        return "r"
    wide = HEIGHT * height * 0.9 / width   # his width (with his pointing flipper), share of the frame's

    def under(lo: float, hi: float) -> float:
        return sum(wt for x, y, wt in pts if lo <= x <= hi and y >= 1 - HEIGHT - 0.04)

    return "l" if under(1 - wide - MARGIN, 1.0) > under(0.0, wide + MARGIN) else "r"


def dress(clip: Path, sc: dict, idx: int, first: bool, parts: dict[str, str], width: int, height: int, fps: int, n: int,
          log=print, side: str = "r", span: list[dict] | None = None) -> bool:
    """Lay the puppet over a scene's finished clip of `n` frames (in place). False when he could not be drawn: the clip
    is kept as it was."""
    from . import render as _render

    if not parts or "manifest" not in parts or not clip.is_file() or n <= 0:
        return False
    work = clip.with_suffix(".puppet")
    try:
        rig = Rig(parts, round(height * HEIGHT))
        env = envelope_of(span, fps, n) if span else envelope(Path(sc["audio"]) if sc.get("audio") else None, fps, n, float(sc.get("voice_start") or 0))
        lead = span[0] if span else sc
        pose = sc.get("puppet_pose") or pose_for(lead.get("narration") or "", idx, first, lead.get("graphic") or sc.get("graphic"))
        if side == "l":   # at the left he points the other way, into the picture
            pose = {"point_l": "point_r", "point_r": "point_l"}.get(pose, pose)
        cw, ch = frames(rig, pose, env, fps, first, idx, work)
        x = round(width * MARGIN) if side == "l" else width - cw - round(width * MARGIN)
        y = round(height * FEET) - ch
        tmp = clip.with_suffix(".pup.mp4")
        _render.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(clip), "-framerate", str(fps), "-i", str(work / "p_%05d.png"),
                     "-filter_complex", f"[0:v][1:v]overlay={x}:{y}:eof_action=pass:format=auto,format=yuv420p",
                     "-frames:v", str(n), *_render._venc(16), "-an", str(tmp)])
        if tmp.is_file() and tmp.stat().st_size > 0:
            tmp.replace(clip)
            return True
        return False
    except Exception as e:  # noqa: BLE001 - the scene goes without him
        log(f"Nhân vật dẫn chưa ghép được vào cảnh {idx + 1}: {str(e)[:160]}")
        return False
    finally:
        shutil.rmtree(work, ignore_errors=True)
