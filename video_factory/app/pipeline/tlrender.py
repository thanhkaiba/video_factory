"""The timeline (app/timeline.py) made into the finished video: every shot cut to its length, its own sound, the spoken
lines levelled one by one, the music lowered under every line, the sound effects, then colour, the channel's badge and
burned-in subtitles when the owner wants them. Also the subtitles file and a DaVinci/Premiere timeline (FCPXML).

Generalises flowtools/episodes/tap5/assemble_tap5.py + finish_tap5.py, which made Tập 5 by hand: the same pieces, the
same mix, now read from the timeline so any episode can be exported from the app.

    export(vid, log, tick)                 -> data/projects/<id>/timeline/out/video.mp4 (+ .srt, .fcpxml)
    export(vid, ..., start=a, end=b)       -> .../out/preview.mp4: only that stretch, to check the real output
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
import uuid
import wave
from pathlib import Path
from xml.sax.saxutils import escape

from .. import config
from .. import timeline as T
from . import filmqa, render, videocheck

SR = 48000


def _np():
    import numpy as np
    return np


def _ff(args: list[str], cwd: Path | None = None) -> None:
    r = subprocess.run([config.find_tool("ffmpeg") or "ffmpeg", "-v", "error", "-y", *args], capture_output=True, text=True, cwd=cwd,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode:
        raise RuntimeError("ffmpeg: " + r.stderr[-800:])


def _stamp(p):
    path = Path(p)
    try:
        st = path.stat()
        return str(path), st.st_size, st.st_mtime_ns
    except OSError:
        return str(path), None, None


def _sig(*parts) -> str:
    """A key that changes when an input file or a setting changes (its size and time, not its bytes: fast)."""
    h = hashlib.sha1()
    for p in parts:
        if isinstance(p, (str, Path)) and Path(p).is_file():
            st = Path(p).stat()
            h.update(f"{p}|{st.st_size}|{st.st_mtime_ns}".encode())
        else:
            h.update(json.dumps(p, sort_keys=True, default=str).encode())
    return h.hexdigest()[:12]


def _read(f: Path, start: float = 0.0, dur: float | None = None):
    """A sound (or a video's sound) as 48 kHz stereo float; silence when it has none."""
    np = _np()
    tmp = Path(tempfile.gettempdir()) / f"vf_read_{uuid.uuid4().hex}.wav"   # never beside the source (a Flow folder)
    args = (["-ss", f"{start:.3f}"] if start else []) + ["-i", str(f)] + (["-t", f"{dur:.3f}"] if dur else [])
    try:
        _ff([*args, "-vn", "-ac", "2", "-ar", str(SR), "-c:a", "pcm_s16le", str(tmp)])
    except RuntimeError:
        return np.zeros((int((dur or 0) * SR), 2), np.float32)
    with wave.open(str(tmp)) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, 2).astype(np.float32) / 32768
    tmp.unlink(missing_ok=True)
    return a


def _write(f: Path, a) -> None:
    np = _np()
    with wave.open(str(f), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())


def _parts(s: dict, doc: dict, layer: tuple | None = None) -> list[dict]:
    """What a shot (its bottom layer, or `layer`: (kind, media)) is cut from, after its trim: the stretch of its
    clip's parts (or the clip whole) from `cut_in` for `dur` seconds (`skip` into each), or its picture (or sketch),
    or black. A clip shorter than the shot holds its last frame."""
    kind, m = layer or T.media(s, doc)
    dur, cut = float(s["dur"]), float(s.get("cut_in") or 0)
    if kind == "clip":
        src = [dict(p) for p in m["parts"]] if m.get("parts") else \
            [{"file": m["file"], "dur": T.src_len(s) or cut + dur, "gain": float((s.get("sound") or {}).get("gain", 1.0))}]
        out, off, left = [], cut, dur
        for p in src:
            pd = float(p["dur"])
            if off >= pd - 1e-3:
                off -= pd
                continue
            q = dict(p, skip=round(off, 3), dur=round(min(pd - off, left), 3))
            off, left = 0.0, left - q["dur"]
            out.append(q)
            if left <= 1e-3:
                break
        if out and left > 1e-3:
            out[-1]["dur"] = round(out[-1]["dur"] + left, 3)
        return out or [{"black": True, "dur": dur}]
    if kind in ("picture", "sketch"):
        return [{"image": m, "dur": dur, "motion": s.get("motion") or "push_in"}]
    return [{"black": True, "dur": dur}]


# how a still picture moves over its shot (owner, 2026-12-13: stills choose their motion): zoom from -> to, and where
# the window travels (x, y: 0 left/top .. 1 right/bottom, from -> to)
MOTIONS = {"push_in": ((1.0, 1.08), (0.5, 0.5), (0.5, 0.5)), "push_out": ((1.08, 1.0), (0.5, 0.5), (0.5, 0.5)),
           "pan_left": ((1.08, 1.08), (1.0, 0.0), (0.5, 0.5)), "pan_right": ((1.08, 1.08), (0.0, 1.0), (0.5, 0.5)),
           "tilt_up": ((1.08, 1.08), (0.5, 0.5), (1.0, 0.0)), "tilt_down": ((1.08, 1.08), (0.5, 0.5), (0.0, 1.0)),
           "still": ((1.0, 1.0), (0.5, 0.5), (0.5, 0.5))}


def _zoompan(motion: str, n: int, W: int, H: int, fps: int) -> str:
    (z0, z1), (x0, x1), (y0, y1) = MOTIONS.get(motion) or MOTIONS["push_in"]
    k = f"(on/{max(1, n - 1)})"
    z = f"({z0}+({z1 - z0})*{k})"
    return (f"zoompan=z='{z}':x='(iw-iw/zoom)*({x0}+({x1 - x0})*{k})':y='(ih-ih/zoom)*({y0}+({y1 - y0})*{k})'"
            f":d={n}:s={W}x{H}:fps={fps}")


def loudness(src: Path, dst: Path, lufs: float) -> None:
    """src brought to `lufs` (true peak -1.5 dB) in two passes, measured then corrected in one linear gain (render.mix's
    way), written as a 48 kHz stereo wav whose samples run without a gap."""
    ff = config.find_tool("ffmpeg") or "ffmpeg"
    target = f"I={lufs}:TP=-1.5:LRA=11"
    r = subprocess.run([ff, "-hide_banner", "-nostats", "-i", str(src), "-af", f"loudnorm={target}:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    norm = f"loudnorm={target}"
    try:
        m = json.loads(r.stderr[r.stderr.rindex("{"): r.stderr.rindex("}") + 1])
        if all(float(m[k]) not in (float("inf"), float("-inf")) for k in ("input_i", "input_tp", "input_lra", "input_thresh")):
            norm += (f":measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
                     f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    except (ValueError, KeyError):
        pass   # one pass then
    _ff(["-i", str(src), "-af", f"aformat=sample_fmts=fltp:channel_layouts=stereo,{norm},aresample=48000,asetpts=N/SR/TB",
         "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(dst)])


def _seg(s: dict, doc: dict, d: Path, W: int, H: int, fps: int) -> Path:
    """One shot cut to its whole frames, W x H at fps, with its own sound (silence for a picture); a shot of two
    layers gets its upper one laid over, where and as big as the owner placed it, the sound from the clip. Kept by
    key: a shot whose inputs did not change is not cut again."""
    up = T.top(s, doc)
    base = _cut(s, doc, d, W, H, fps, None, "" if not up else "b")
    if not up:
        return base
    kind, m, place = up
    upper = _cut(s, doc, d, W, H, fps, (kind, m), "t")
    key = _sig(base.name, upper.name, place)
    dst = d / f"{s['id']}_{key}.mp4"
    if dst.exists():
        return dst
    _drop_old(d, s["id"])
    w = max(2, round(W * float(place["scale"]) / 2) * 2)
    audio = "1:a" if kind == "clip" else "0:a"
    n = max(1, round(float(s["dur"]) * fps))
    _ff(["-i", str(base), "-i", str(upper), "-filter_complex",
         f"[1:v]scale={w}:-2:flags=lanczos,format=rgba,colorchannelmixer=aa={float(place['opacity']):.2f}[u];"
         f"[0:v][u]overlay=x={round(W * float(place['x']))}:y={round(H * float(place['y']))},format=yuv420p[v]",
         "-map", "[v]", "-map", audio, "-frames:v", str(n), *render._venc(17), "-c:a", "aac", "-b:a", "192k",
         "-ar", str(SR), str(dst)])
    return dst


def _drop_old(d: Path, name: str) -> None:
    """An earlier cut of this shot (or layer) goes; another shot's (s003_2 next to s003) or layer's never does."""
    for old in d.glob(f"{name}_*.mp4"):
        if all(c in "0123456789abcdef" for c in old.stem[len(name) + 1:]):
            old.unlink(missing_ok=True)


def _cut(s: dict, doc: dict, d: Path, W: int, H: int, fps: int, layer: tuple | None, tag: str) -> Path:
    """One layer of a shot cut to its whole frames (tag: "" a one-layer shot, "b" / "t" the bottom / top of two)."""
    parts = _parts(s, doc, layer)
    own = (s.get("sound") or {}).get("own", True)
    # Stamp active files, including replacement sound, and invalidate older cut recipes.
    inputs = [_stamp(p[k]) for p in parts for k in ("file", "image", "asrc") if p.get(k)]
    key = _sig(inputs, parts, own, W, H, fps,
               5 if any(p.get("image") for p in parts) else 6,
               bool((s.get("sound") or {}).get("flow_narrated")), T.visible_lines(s))
    name = f"{s['id']}{'_' + tag if tag else ''}"
    dst = d / f"{name}_{key}.mp4"
    if dst.exists():
        return dst
    _drop_old(d, name)
    tmp = []
    # zoompan crops at whole pixels of its input: on a 2x canvas a slow zoom stepped half an output pixel at a time and the
    # picture shook (owner, 2026-12-13); on a 4x canvas (3x above 1080p) a step is a quarter pixel, as render.scene_clip does
    up = 4 if max(W, H) <= 1920 else 3
    big = f"{W * up}:{H * up}"
    for j, p in enumerate(parts):
        t = d / f"_tmp_{name}_{j}.mp4"
        n = max(1, round(float(p["dur"]) * fps))
        enc = ["-frames:v", str(n), "-t", f"{n / fps:.4f}", *render._venc(17), "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), str(t)]
        if p.get("black"):
            _ff(["-f", "lavfi", "-i", f"color=c=black:s={W}x{H}:r={fps}", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-map", "0:v", "-map", "1:a", *enc])
        elif p.get("image"):   # a slow push-in, 1.0 -> 1.06, centred
            _ff(["-loop", "1", "-i", str(p["image"]), "-f", "lavfi", "-t", f"{n / fps:.4f}", "-i", "anullsrc=r=48000:cl=stereo", "-filter_complex",
                 f"[0]scale={big}:force_original_aspect_ratio=increase:flags=lanczos,crop={big},{_zoompan(p.get('motion') or 'push_in', n, W, H, fps)},setsar=1,format=yuv420p[v]",
                 "-map", "[v]", "-map", "1:a", *enc])
        else:
            gain = float(p.get("gain", 1.0)) if own else 0.0
            skip = float(p.get("skip") or 0)
            pre = ["-ss", f"{skip:.3f}"] if skip else []
            asrc = ["-ss", f"{float(p.get('ass') or 0) + skip:.3f}", "-i", str(p["asrc"])] if p.get("asrc") else []
            has_a = bool(asrc) or _has_audio(Path(p["file"]))
            aud = (f"[{1 if asrc else 0}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={gain},apad[a]" if has_a
                   else "anullsrc=r=48000:cl=stereo[a]")
            need_s = n / fps
            avail_s = max(0.0, T.seconds(Path(p["file"])) - skip)
            # Gently stretch silent/narrated-over clips (up to 1.22x) instead of freezing the last frame abruptly;
            # lip-synced clips (`own` sound playing) keep 1:1 PTS so mouths stay locked to speech.
            speaking = own and any(not l.get("narr") or s.get("sound", {}).get("flow_narrated")
                                    for l in T.visible_lines(s))
            # A separate narration or ambience can continue over a gentle slowdown.
            # Never stretch a speaking face relative to its audio.
            slow = f"setpts={need_s / avail_s:.4f}*PTS," if (not speaking and avail_s > 0.5 and 1.02 < need_s / avail_s <= 1.22) else ""
            _ff([*pre, "-i", str(p["file"]), *asrc, "-filter_complex",
                 f"[0:v]{slow}scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},fps={fps},setsar=1,format=yuv420p,tpad=stop_mode=clone:stop_duration=30[v];{aud}",
                 "-map", "[v]", "-map", "[a]", *enc])
        tmp.append(t)
    if len(tmp) == 1:
        tmp[0].replace(dst)
    else:
        lst = d / f"_tmp_{name}.txt"
        lst.write_text("".join(f"file '{t.as_posix()}'\n" for t in tmp), encoding="utf-8")
        _ff(["-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(dst)])
        for t in tmp:
            t.unlink(missing_ok=True)
        lst.unlink(missing_ok=True)
    return dst


def _has_audio(f: Path) -> bool:
    r = subprocess.run([config.find_tool("ffprobe") or "ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(f)],
                       capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return bool(r.stdout.strip())


def levelled(wav: str, d: Path, lufs: float) -> Path | None:
    """The levelled copy of a line if it was made already (the page plays it, so it sounds as the export will)."""
    src = Path(wav)
    if not src.is_file():
        return None
    dst = d / f"{src.stem}_{_sig(src, lufs)}.wav"
    return dst if dst.exists() else None


def _line(wav: str, d: Path, lufs: float) -> Path | None:
    """A spoken line levelled to the narration's loudness (render.level_line: one measured gain)."""
    src = Path(wav)
    if not src.is_file():
        return None
    dst = d / f"{src.stem}_{_sig(src, lufs)}.wav"
    if not dst.exists():
        render.level_line(src, dst, lufs=lufs)
    return dst


def lines_heard(doc: dict) -> list[dict]:
    """The recorded lines laid on the voice row: every narration line (unless the Flow clip already spoke it itself:
    `flow_narrated`), and a character's line where the shot has no sound of its own speaking it (a picture, a sketch,
    a clip without its own voices). After each shot's trim (`skip`: how much of a line's recording was cut off its
    front); none when the Lời row is hidden."""
    T.layout(doc)
    if ((doc.get("tracks") or {}).get("voice") or {}).get("hide"):
        return []
    out = []
    for s in doc["shots"]:
        snd = s.get("sound") or {}
        speaks = "clip" in T.layers(s, doc) and snd.get("own", True)
        flow_narrated = speaks and bool(snd.get("flow_narrated"))
        for l in T.visible_lines(s):
            if l.get("wav") and ((l.get("narr") and not flow_narrated) or not speaks):
                out.append({"wav": l["wav"], "at": s["start"] + float(l["at"]), "skip": l["skip"], "dur": l["dur"], "shot": s["id"]})
    return out


def _ass(doc: dict, subs: list[tuple], f: Path, W: int, H: int) -> None:
    st = doc["finish"]["subs"]
    size = max(12, round(H * float(st.get("size") or 0.052)))
    margin = max(0, round(H * (1 - float(st.get("y") or 0.92))))
    def ts(t: float) -> str:
        cs = int(round(t * 100)); h, cs = divmod(cs, 360000); m, cs = divmod(cs, 6000); s, cs = divmod(cs, 100)
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"
    rows = "".join(f"Dialogue: 0,{ts(a)},{ts(b)},{'Main' if n else 'Talk'},,0,0,0,,{t.replace(chr(10), ' ')}\n" for a, b, t, n in subs)
    c = (st.get("talk") or "#FFD75E").lstrip("#")
    talk = f"&H00{c[4:6]}{c[2:4]}{c[0:2]}".upper()   # ASS colours are blue, green, red
    f.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,Be Vietnam Pro,{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{max(2, size // 14)},1,2,{W // 20},{W // 20},{margin},1
Style: Talk,Be Vietnam Pro,{size},{talk},{talk},&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{max(2, size // 14)},1,2,{W // 20},{W // 20},{margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
{rows}""", encoding="utf-8")


def _srt_time(sec: float) -> str:
    ms = int(round(sec * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _chunks(text: str, limit: int) -> list[str]:
    """A line cut into cues of at most `limit` characters, at a sentence or comma where it can, else between words."""
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return [text] if text else []
    out, cur = [], ""
    for w in text.split(" "):
        if cur and len(cur) + 1 + len(w) > limit:
            out.append(cur); cur = w
        else:
            cur = f"{cur} {w}" if cur else w
        if cur.endswith((".", "!", "?", ",", ";", ":", "…")) and len(cur) >= limit * 0.45:
            out.append(cur); cur = ""
    if cur:
        if out and len(cur) < 12 and len(out[-1]) + 1 + len(cur) <= limit + 8:
            out[-1] += " " + cur
        else:
            out.append(cur)
    return out


def subtitles(doc: dict, t0: float = 0.0, t1: float | None = None) -> list[tuple[float, float, str, bool]]:
    """(start, end, text, narration?) of every cue: each line cut into short cues (finish.subs.chars, ~42: two short
    lines at most), each cue's time shared by its characters, each line ending where the next begins at the latest.
    Rapid back-and-forth dialogue between two different characters marks speaker turns with '— '."""
    T.layout(doc)
    limit = int(doc["finish"]["subs"].get("chars") or 42)
    raw = sorted((s["start"] + float(l["at"]), s["start"] + float(l["at"]) + float(l["dur"] or 0),
                  l["text"], bool(l.get("narr")), str(l.get("who") or ""))
                 for s in doc["shots"] for l in T.visible_lines(s) if l.get("text"))
    lines = []
    prev_who, prev_end = "", -9.0
    for i, (a, b, t, n, who) in enumerate(raw):
        b_clamped = min(b, raw[i + 1][0]) if i + 1 < len(raw) else b
        if not n and who and prev_who and who != prev_who and a - prev_end <= 1.2 and not t.lstrip().startswith(("—", "-")):
            t = f"— {t}"
        prev_who = "" if n else who
        prev_end = b_clamped
        lines.append((a, b_clamped, t, n))
    rows = []
    for a, b, t, n in lines:
        parts = _chunks(t, limit)
        total = sum(len(x) for x in parts) or 1
        x = a
        for c in parts:
            y = x + (b - a) * len(c) / total
            rows.append((round(x, 3), round(y, 3), c, n))
            x = y
    if t1 is not None:
        rows = [(max(a, t0) - t0, min(b, t1) - t0, t, n) for a, b, t, n in rows if b > t0 and a < t1]
    return rows


def badge(doc: dict) -> Path | None:
    """The watermark the export puts on: the one chosen on the timeline, else the channel's own (brand.py)."""
    wm = doc["finish"]["watermark"]
    if not wm.get("on"):
        return None
    if wm.get("file") and Path(wm["file"]).is_file():
        return Path(wm["file"])
    try:
        from .. import brand, db

        v = db.get_video(doc["video"])
        ch = db.get_channel(v["channel_id"]) if v else None
        return brand.for_video(ch) if ch else None
    except Exception:  # noqa: BLE001 - no badge rather than no video
        return None


def _look(doc: dict) -> str:
    c = doc["finish"]["color"]
    b, k, sat, warm = float(c.get("bright") or 0), float(c.get("contrast") or 1), float(c.get("sat") or 1), float(c.get("warm") or 0)
    grain = float(c.get("grain") or 0)
    f = []
    if (b, k, sat) != (0.0, 1.0, 1.0):
        f.append(f"eq=brightness={b:.3f}:contrast={k:.3f}:saturation={sat:.3f}")
    if warm:
        f.append(f"colorbalance=rs={warm * 0.3:.3f}:bs={-warm * 0.3:.3f}:rm={warm * 0.15:.3f}:bm={-warm * 0.15:.3f}")
    if grain > 0:
        f.append(f"noise=alls={min(12, max(1, round(grain)))}:allf=t+u")
    return ",".join(f)


def _polish_clip_audio(a, target_lufs: float, has_speech: bool):
    """25 ms micro-fades at both ends (no hard-cut clicks between Flow clips and silent stills) plus gentle speech-level
    balancing toward `target_lufs` so one Flow clip never shouts over or whispers under the next."""
    np = _np()
    m = len(a)
    if m == 0:
        return a
    if has_speech:
        win = max(1, SR // 10)   # 100 ms windows to measure active speech, ignoring silent ambience tails
        trim_n = (m // win) * win
        if trim_n >= win:
            blocks = a[:trim_n].reshape(-1, win, 2)
            rms = np.sqrt(np.mean(blocks * blocks, axis=(1, 2)) + 1e-12)
            voiced = rms[rms > 0.006]   # > ~-44 dBFS
            if len(voiced) >= 2:
                est_lufs = 20.0 * float(np.log10(np.sqrt(np.mean(voiced * voiced)) + 1e-9)) - 0.691
                db = max(-8.0, min(10.0, target_lufs - est_lufs))
                if abs(db) >= 0.8:
                    a = np.tanh(a * (10.0 ** (db / 20.0)) / 0.92) * 0.92
    fade = min(int(0.025 * SR), m // 4)
    if fade > 1:
        ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)[:, None]
        a[:fade] *= ramp
        a[-fade:] *= ramp[::-1]
    return a


def _gain_curve(n: int, local0: float, length: float, gain: float, fade_in: float, fade_out: float):
    """An item's level over its n samples: its gain, eased in and out by its fades (local0: where in the item the
    samples start, seconds)."""
    np = _np()
    t = local0 + np.arange(n, dtype=np.float32) / SR
    g = np.ones(n, dtype=np.float32)
    if fade_in > 0:
        g = np.minimum(g, t / fade_in)
    if fade_out > 0:
        g = np.minimum(g, (length - t) / fade_out)
    return np.clip(g, 0, 1) * gain


def _place(mix, file: Path, at_rel: float, cut_in: float, length: float, gain: float, span: float,
           fade_in: float = 0.0, fade_out: float = 0.0, duck: float = 1.0, talk=None) -> None:
    """A sound item laid on the mix: from `cut_in` into its file, `length` long, starting `at_rel` seconds into the
    stretch being made (negative: it began before), lowered to `duck` of its level while someone speaks."""
    if at_rel + length <= 0 or at_rel >= span or not file.is_file():
        return
    skip = max(0.0, -at_rel)
    a = _read(file, start=cut_in + skip, dur=min(length - skip, span - max(0.0, at_rel)) + 0.02)
    o = int(round(max(0.0, at_rel) * SR))
    a = a[: max(0, len(mix) - o)]
    g = _gain_curve(len(a), skip, length, gain, fade_in, fade_out)
    if duck < 1 and talk is not None:
        g = g * (1 - (1 - duck) * talk[o:o + len(a)])
    mix[o:o + len(a)] += a * g[:, None]


def _fx_filters(doc: dict, t0: float, span: float, W: int, H: int, fps: int, out_d: Path) -> list[str]:
    """The picture effects of the Hiệu ứng row as filter steps over the cut (times from t0): fades and dips through
    black, a white flash (a coloured layer whose see-through eases in and out), a title (drawtext)."""
    steps = []
    if ((doc.get("tracks") or {}).get("fx") or {}).get("hide"):
        return steps
    font = config.DATA / "fonts" / "BeVietnamPro-Bold.ttf"
    if not font.is_file() and Path("C:/Windows/Fonts/arialbd.ttf").is_file():
        font = Path("C:/Windows/Fonts/arialbd.ttf")
    if font.exists():
        shutil.copyfile(font, out_d / "_font.ttf")
    for k, e in enumerate(doc.get("fx") or []):
        a, d = float(e["at"]) - t0, float(e["dur"])
        if a + d <= 0 or a >= span:
            continue
        if e["kind"] == "text":
            (out_d / f"_fx{k}.txt").write_text(e.get("text") or "", encoding="utf-8")
            fnt = "fontfile=_font.ttf:" if font.exists() else ""
            steps.append(("text", f"drawtext={fnt}textfile=_fx{k}.txt:fontcolor=white:fontsize={max(10, round(H * float(e.get('size') or 0.08)))}:"
                                  f"borderw=3:bordercolor=black@0.8:x=(w-tw)/2:y={round(H * float(e.get('y') or 0.4))}:enable='between(t,{a:.3f},{a + d:.3f})'"))
            continue
        color = "white" if e["kind"] == "flash" else "black"
        if e["kind"] == "fade_in":
            f = f"fade=t=out:st={a:.3f}:d={d:.3f}:alpha=1"
        elif e["kind"] == "fade_out":
            f = f"fade=t=in:st={a:.3f}:d={d:.3f}:alpha=1"
        else:   # dip, flash: in for the first half, out for the second
            f = f"fade=t=in:st={a:.3f}:d={d / 2:.3f}:alpha=1,fade=t=out:st={a + d / 2:.3f}:d={d / 2:.3f}:alpha=1"
        steps.append(("layer", f"color=c={color}:s={W}x{H}:r={fps}:d={a + d + 0.1:.3f},format=rgba,{f}", f"between(t,{max(0.0, a):.3f},{a + d:.3f})"))
    return steps


def cut_sig(doc: dict) -> str:
    """What the exported video was made from (shots, media, sound, layers, effects, rows, finishing), without the
    owner's verdicts and notes: the page tells an export that no longer matches the timeline."""
    import hashlib

    shots = [{k: v for k, v in s.items() if k not in ("ok", "note", "start")} for s in doc["shots"]]
    keep = {k: doc.get(k) for k in ("audio", "overlays", "fx", "tracks", "size", "fps")}
    keep["finish"] = doc.get("finish")
    paths = T.files_of(doc)
    if (doc.get("finish") or {}).get("watermark", {}).get("on"):
        mark = badge(doc)
        if mark:
            paths.add(str(mark))
    keep["sources"] = [_stamp(p) for p in sorted(paths)]
    return hashlib.sha1(json.dumps([shots, keep], sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()[:16]


def report_for(doc: dict, out: Path) -> dict | None:
    try:
        report = json.loads((out.parent / "video.qa.json").read_text(encoding="utf-8"))
        sig = (out.parent / "video.sig").read_text(encoding="utf-8").strip()
        if out.is_file() and sig == report["signature"] == cut_sig(doc) and report["file"] == list(_stamp(out)):
            return report
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def export(vid: int, log=print, tick=lambda f: None, start: float | None = None, end: float | None = None, plain: bool = False) -> dict:
    """The video (or the stretch start..end: a preview) as the timeline has it. plain: without burned subtitles and
    logo (the Short is made from it and gets its own, placed for a tall frame)."""
    doc = T.get(vid)
    total = T.layout(doc)
    W, H = doc.get("size") or T.SIZE
    fps = int(doc.get("fps") or T.FPS)
    tracks = doc.get("tracks") or {}
    work = T.work(vid)
    seg_d, line_d, out_d = work / "seg", work / "lines", work / "out"
    for d in (seg_d, line_d, out_d):
        d.mkdir(exist_ok=True)
    preview = start is not None
    shots = doc["shots"]
    if not preview:
        problems = filmqa.blockers(doc)
        if problems:
            raise ValueError("Chỉ có thể xuất thử. " + " · ".join(problems[:10]))
        signature = cut_sig(doc)
        (out_d / "video.sig").unlink(missing_ok=True)
    if preview:
        end = min(total, end if end is not None else start + 10)
        shots = [s for s in shots if s["start"] < end and s["start"] + s["dur"] > start]
    if not shots or (preview and end <= start):
        raise ValueError("Khoảng xuất không có cảnh")
    t0 = shots[0]["start"]
    span = sum(max(1, round(float(s["dur"]) * fps)) / fps for s in shots)
    name = ("plain" if plain else "preview") if preview else "video"
    log(f"Cắt {len(shots)} cảnh...")
    segs = []
    for i, s in enumerate(shots):
        segs.append(_seg(s, doc, seg_d, W, H, fps))
        tick(0.6 * (i + 1) / len(shots))
    # the pictures, one after another, with their own sound
    lst = out_d / f"_{name}.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in segs), encoding="utf-8")
    _ff(["-f", "concat", "-safe", "0", "-i", str(lst), "-an", "-c", "copy", str(out_d / f"_{name}_video.mp4")])
    log("Âm thanh: tiếng của từng cảnh, lời, tiếng động, nhạc...")
    np = _np()
    n = int(span * SR) + 1
    mix = np.zeros((n, 2), np.float32)
    lufs = float(doc["finish"].get("narr_lufs") or -16)
    unchecked = []
    for s, p in zip(shots, segs):   # each shot's own sound, levelled & micro-faded, muted spans faded cleanly
        a = _read(p)
        m = max(1, round(float(s["dur"]) * fps)) * SR // fps
        a = np.concatenate([a[:m], np.zeros((max(0, m - len(a)), 2), np.float32)])
        snd = s.get("sound") or {}
        cut = float(s.get("cut_in") or 0)
        for x0, x1 in snd.get("mute") or []:
            s0, s1 = max(0, int((x0 - cut) * SR)), min(m, int((x1 - cut) * SR))
            if s1 <= s0:
                continue
            f = min(2400, max(1, (s1 - s0) // 4))
            g = np.ones(m, np.float32); g[s0:s1] = 0
            g[max(0, s0 - f):s0] = np.linspace(1, 0, s0 - max(0, s0 - f)); g[s1:min(m, s1 + f)] = np.linspace(0, 1, min(m, s1 + f) - s1)
            a *= g[:, None]
        has_own_speech = bool(snd.get("own", True) and abs(float(snd.get("gain", 1.0)) - 1.0) < 1e-3
                              and any(not l.get("narr") or snd.get("flow_narrated") for l in (s.get("lines") or [])))
        if not preview and "clip" in T.layers(s, doc):
            clip = T.current(s, "clip")
            if clip.get("from") == "flow" and not (s.get("ok") or {}).get("clip") == "ok" and not Path(clip["file"]).with_suffix(".check.json").exists():
                unchecked.append(s["id"])
            if snd.get("own", True) and any(l.get("text") and (not l.get("narr") or snd.get("flow_narrated"))
                                            for l in T.visible_lines(s)) and np.max(np.abs(a)) < .0001:
                raise ValueError(f"{s['id']}: clip có lời nhưng mất tiếng, hãy sửa hoặc dùng giọng thu")
        a = _polish_clip_audio(a, lufs, has_own_speech)
        o = int(round((s["start"] - t0) * SR))
        mix[o:o + m] += a[: max(0, n - o)]
    tick(0.7)
    keep = {s["id"] for s in shots}
    for l in lines_heard(doc):
        if l["shot"] not in keep:
            continue
        f = _line(l["wav"], line_d, lufs)
        if f:
            _place(mix, f, l["at"] - t0, float(l["skip"]), float(l["dur"]) + 0.3, 1.0, span)
    tick(0.75)
    subs = subtitles(doc, t0, t0 + span)
    talk = np.zeros(n, np.float32)   # where someone speaks: planned cues PLUS actual voice envelope on `mix`
    for a0, b0, _, _ in subs:
        talk[int(a0 * SR):int(b0 * SR)] = 1
    hop = max(1, SR // 20)   # 50 ms envelope windows from the real speech mix (before music/sfx are added)
    usable = (n // hop) * hop
    if usable >= hop:
        env = np.sqrt(np.mean(mix[:usable].reshape(-1, hop, 2) ** 2, axis=(1, 2)))
        active = np.repeat((env > 0.015).astype(np.float32), hop)
        talk[:usable] = np.maximum(talk[:usable], active)
    k = int(0.4 * SR)
    talk = np.clip(np.convolve(talk, np.ones(k, np.float32) / k, mode="same"), 0, 1)
    for e in doc.get("audio") or []:
        if (tracks.get(e["track"]) or {}).get("hide"):
            continue
        _place(mix, Path(e["file"]), float(e["at"]) - t0, float(e.get("cut_in") or 0), T.audio_len(e), float(e.get("gain", 1.0)), span,
               float(e.get("fade_in") or 0), float(e.get("fade_out") or 0), float(e.get("duck", 1.0)), talk)
    ovs = [o for o in doc.get("overlays") or [] if not (tracks.get(f"ov{o.get('lane', 1)}") or {}).get("hide")]
    for o in ovs:   # a clip laid over the shots, with its own sound when the owner raised it
        if o["kind"] == "video" and float(o.get("gain") or 0) > 0:
            _place(mix, Path(o["file"]), float(o["at"]) - t0, float(o.get("cut_in") or 0), float(o["dur"]), float(o["gain"]), span)
    _write(out_d / f"_{name}_mix.wav", mix)
    del mix
    tick(0.8)
    log("Ghép hình và tiếng: lớp chồng, hiệu ứng, màu, phụ đề, logo...")
    inputs = ["-i", f"_{name}_video.mp4", "-i", f"_{name}_mix.wav"]
    graph, cur, k = [], "[0:v]", 2
    look = _look(doc)
    if look:
        graph.append(f"{cur}{look}[c0]"); cur = "[c0]"
    for j, o in enumerate(sorted(ovs, key=lambda x: x.get("lane", 1))):
        a, d = float(o["at"]) - t0, float(o["dur"])
        if a + d <= 0 or a >= span:
            continue
        if o["kind"] == "video":
            inputs += ["-ss", f"{float(o.get('cut_in') or 0) + max(0.0, -a):.3f}", "-t", f"{d - max(0.0, -a):.3f}", "-i", str(o["file"])]
        else:
            inputs += ["-loop", "1", "-t", f"{d - max(0.0, -a):.3f}", "-i", str(o["file"])]
        w = max(2, round(W * float(o["scale"]) / 2) * 2)
        graph.append(f"[{k}:v]scale={w}:-2,format=rgba,colorchannelmixer=aa={float(o.get('opacity', 1)):.2f},setpts=PTS-STARTPTS+{max(0.0, a):.3f}/TB[o{j}]")
        graph.append(f"{cur}[o{j}]overlay=x={round(W * float(o['x']))}:y={round(H * float(o['y']))}:eof_action=pass:enable='between(t,{max(0.0, a):.3f},{a + d:.3f})'[c{k}]")
        cur, k = f"[c{k}]", k + 1
    for q, st in enumerate(_fx_filters(doc, t0, span, W, H, fps, out_d)):
        if st[0] == "text":
            graph.append(f"{cur}{st[1]}[t{q}]"); cur = f"[t{q}]"
        else:
            graph.append(f"{st[1]}[l{q}]")
            graph.append(f"{cur}[l{q}]overlay=eof_action=pass:enable='{st[2]}'[f{q}]"); cur = f"[f{q}]"
    if doc["finish"]["subs"].get("on") and doc["finish"]["subs"].get("burn") and not plain:
        _ass(doc, subs, out_d / "_subs.ass", W, H)
        fonts = (config.DATA / "fonts").as_posix().replace(":", r"\:")
        graph.append(f"{cur}ass=_subs.ass:fontsdir='{fonts}'[s0]"); cur = "[s0]"
    mark = None if plain else badge(doc)
    if mark:
        wm = doc["finish"]["watermark"]
        shutil.copyfile(mark, out_d / "_badge.png")
        inputs += ["-loop", "1", "-i", "_badge.png"]   # looped: a single still frame drops out of overlay after the first frames
        graph.append(f"[{k}:v]scale=-1:{max(8, round(H * float(wm['h'])))},format=rgba,colorchannelmixer=aa={float(wm['opacity']):.2f}[wm]")
        graph.append(f"{cur}[wm]overlay={round(W * float(wm['x']))}:{round(H * float(wm['y']))}:shortest=1[b0]"); cur = "[b0]"
        k += 1
    # the sound brought to its loudness on its own, before the picture: loudnorm inside the picture's filter graph dropped
    # ~3 s runs of sound all through the episode (32 holes in Tập 5, owner 2026-12-13)
    loudness(out_d / f"_{name}_mix.wav", out_d / f"_{name}_loud.wav", float(doc["finish"].get("loud") or -14))
    inputs[3] = f"_{name}_loud.wav"
    afc = "[1:a]anull[a]"
    trim = ["-ss", f"{start - t0:.3f}", "-t", f"{end - start:.3f}"] if preview else []
    if not graph and not preview:   # nothing over the cut: the picture is copied as it is
        _ff([*inputs, "-filter_complex", afc, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
             "-movflags", "+faststart", f"{name}.mp4"], cwd=out_d)
    else:
        graph.append(f"{cur}null[v]")
        _ff([*inputs, "-filter_complex", ";".join(graph + [afc]), "-map", "[v]", "-map", "[a]", *trim, *render._venc(18), "-c:a", "aac", "-b:a", "192k",
             "-t", f"{(end - start) if preview else span:.3f}", "-movflags", "+faststart", f"{name}.mp4"], cwd=out_d)
    out = out_d / f"{name}.mp4"
    if preview:
        return {"file": str(out), "start": start, "end": end}
    (out_d / "video.srt").write_text("".join(f"{i + 1}\n{_srt_time(a)} --> {_srt_time(b)}\n{t}\n\n" for i, (a, b, t, _) in enumerate(subs)), encoding="utf-8")
    fcpxml(doc, shots, segs, out_d / "video.fcpxml", lufs, line_d)
    for f in out_d.glob("_video*"):
        f.unlink(missing_ok=True)
    log("Kiểm tra hình, tiếng và lời thoại...")
    problems, found = videocheck.check(out, total, film=True)
    if abs(T.seconds(out) - total) > max(.15, 3/fps):
        problems.append("Thời lượng file lệch timeline")
    if problems:
        raise ValueError(" · ".join(problems))
    clips = [(s["id"], s["start"], s["start"] + s["dur"]) for s in shots if "clip" in T.layers(s, doc)]
    warnings = filmqa.freeze_warnings(found, clips)
    if unchecked:
        warnings.append("Chưa duyệt hình clip Flow: " + ", ".join(unchecked))
    rows = [(s["id"], s["start"] + l["at"], s["start"] + l["at"] + l["dur"], l["text"])
            for s in shots for l in T.visible_lines(s) if l.get("text")]
    if any("clip" in T.layers(s, doc) and s.get("sound", {}).get("own", True) for s in shots):
        warnings += filmqa.speech(out, rows)
    if signature != cut_sig(T.get(vid)):
        raise ValueError("Nguồn hoặc timeline đã thay đổi khi xuất, cần xuất lại")
    report = {"signature": signature, "file": _stamp(out), "warnings": warnings}
    (out_d / "video.qa.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    for issue in warnings:
        log(issue)
    (out_d / "video.sig").write_text(signature, encoding="utf-8")
    tick(1.0)
    got = T.seconds(out)
    log(f"Xong: {out} ({got:.1f} s)")
    return {"file": str(out), "srt": str(out_d / "video.srt"), "fcpxml": str(out_d / "video.fcpxml"), "seconds": got, "total": total}


def fcpxml(doc: dict, shots: list[dict], segs: list[Path], f: Path, lufs: float, line_d: Path) -> None:
    """The cut as an FCPXML 1.9 timeline (DaVinci Resolve: File > Import > Timeline; Premiere too): V1 the shots with
    their own sound, the narration under them, the music and the effects as tracks of their own."""
    fps = int(doc.get("fps") or T.FPS)
    W, H = doc.get("size") or T.SIZE
    rt = lambda sec: f"{max(0, round(sec * fps))}/{fps}s"
    res = [f'<format id="r1" name="FFVideoFormat{H}p{fps}" frameDuration="1/{fps}s" width="{W}" height="{H}"/>']
    clips = []
    lines = [l for l in lines_heard(doc) if l["shot"] in {s["id"] for s in shots}]
    for i, (s, p) in enumerate(zip(shots, segs)):
        n = max(1, round(float(s["dur"]) * fps)); d = f"{n}/{fps}s"
        res.append(f'<asset id="v{i}" name="{escape(p.stem)}" src="{p.resolve().as_uri()}" start="0s" duration="{d}" hasVideo="1" hasAudio="1" format="r1" audioSources="1" audioChannels="2" audioRate="48000"/>')
        conn = []
        for j, l in enumerate(lines):
            if l["shot"] != s["id"]:
                continue
            lf = _line(l["wav"], line_d, lufs)
            if not lf:
                continue
            ld = T.seconds(lf)
            res.append(f'<asset id="n{i}_{j}" name="{escape(lf.stem)}" src="{lf.resolve().as_uri()}" start="0s" duration="{rt(ld)}" hasAudio="1" audioSources="1" audioChannels="2" audioRate="48000"/>')
            conn.append(f'<asset-clip ref="n{i}_{j}" lane="-1" offset="{rt(l["at"] - s["start"])}" name="line" duration="{rt(ld)}" start="0s" role="dialogue"/>')
        if i == 0:
            for q, e in enumerate(doc.get("audio") or []):   # music and effects, each on a lane of its own, trimmed as on the timeline
                path = Path(e["file"])
                if not path.is_file():
                    continue
                ln = T.seconds(path)
                res.append(f'<asset id="au{q}" name="{escape(path.stem)}" src="{path.resolve().as_uri()}" start="0s" duration="{rt(ln)}" hasAudio="1" audioSources="1" audioChannels="2" audioRate="48000"/>')
                conn.append(f'<asset-clip ref="au{q}" lane="{-2 - q}" offset="{rt(float(e["at"]) - shots[0]["start"])}" name="{escape(e.get("name") or e["track"])}" '
                            f'duration="{rt(T.audio_len(e))}" start="{rt(float(e.get("cut_in") or 0))}" role="{"music" if e["track"] == "music" else "effects"}"/>')
        clips.append(f'<asset-clip ref="v{i}" offset="{rt(s["start"] - shots[0]["start"])}" name="{escape(s["id"])}" duration="{d}" start="0s" format="r1" tcFormat="NDF">{"".join(conn)}</asset-clip>')
    span = sum(max(1, round(float(s["dur"]) * fps)) for s in shots)
    f.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n<fcpxml version="1.9">\n<resources>\n' + "\n".join(res) + "\n</resources>\n"
                 f'<library><event name="Video {doc["video"]}"><project name="video_{doc["video"]}">'
                 f'<sequence format="r1" duration="{span}/{fps}s" tcStart="0s" tcFormat="NDF" audioLayout="stereo" audioRate="48k"><spine>'
                 + "".join(clips) + "</spine></sequence></project></event></library>\n</fcpxml>\n", encoding="utf-8")


def hook_lines(text: str, font: Path, size: int, width: float) -> list[str]:
    """A Short's hook broken at spaces into lines no wider than `width` pixels in that font (at most 3)."""
    from PIL import ImageFont

    try:
        f = ImageFont.truetype(str(font), size)
        wide = f.getlength
    except OSError:
        wide = lambda t: len(t) * size * 0.55   # noqa: E731 - no font file: a rough width
    lines: list[str] = []
    for w in text.split():
        if lines and wide(lines[-1] + " " + w) <= width:
            lines[-1] += " " + w
        else:
            lines.append(w)
    return lines[:3]


def short_mark_spot(src: tuple, dst: tuple, mode: str, x: float, wm: dict) -> tuple[int, int, int] | None:
    """Where the episode's logo (finish.watermark: x, y, h as shares of the 16:9 frame) lands in a Short's tall frame:
    (left, top, height) in pixels, or None when that corner is cropped out. "fit": the picture whole across the middle;
    "crop": the picture as tall as the frame, cut around x."""
    (w0, h0), (W, H) = src, dst
    if mode == "fit":
        k = W / w0
        left, top = 0.0, (H - h0 * k) / 2
    else:
        k = H / h0
        left, top = -(w0 * k - W) * min(1.0, max(0.0, x)), 0.0
    mh = round(h0 * k * float(wm.get("h") or 0.1))
    mx, my = round(left + w0 * k * float(wm.get("x") or 0)), round(top + h0 * k * float(wm.get("y") or 0))
    if mx < 0 or mx + mh > W or my < 0 or my + mh > H:
        return None
    return mx, my, mh


def short(vid: int, start: float, end: float, mode: str = "crop", x: float = 0.5, hook: str = "", log=print, tick=lambda f: None) -> dict:
    """A YouTube Short from the stretch start..end: 1080x1920, the picture cropped to the tall frame around `x` (0 left
    .. 1 right) or (mode "fit") whole in the middle over a blurred copy of itself; subtitles larger, in short cues, in
    the lower third; `hook` written at the top for the whole Short; the channel's logo where the episode has it on the
    picture (over the same corner), else at the top. Same sound as the video. Written to out/short.mp4 (+ short.srt)."""
    doc = T.get(vid)
    log("Xuất đoạn gốc...")
    base = Path(export(vid, log, lambda f: tick(0.8 * f), start, end, plain=True)["file"])
    out_d = T.work(vid) / "out"
    W, H = 1080, 1920
    d2 = json.loads(json.dumps(doc))
    d2["finish"]["subs"].update(chars=26, size=0.034, y=0.76)
    T.layout(d2)
    t0 = start
    subs = subtitles(d2, t0, end)
    if mode == "fit":
        g = (f"[0:v]split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,eq=brightness=-0.12[bg];"
             f"[b]scale={W}:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2[c0]")
    else:
        g = f"[0:v]scale=-2:{H},crop={W}:{H}:x='(iw-{W})*{min(1.0, max(0.0, x)):.3f}':y=0[c0]"
    cur, graph, inputs = "[c0]", [g], ["-i", base.name]
    if doc["finish"]["subs"].get("on"):
        _ass(d2, subs, out_d / "_short.ass", W, H)
        fonts = (config.DATA / "fonts").as_posix().replace(":", r"\:")
        graph.append(f"{cur}ass=_short.ass:fontsdir='{fonts}'[s0]"); cur = "[s0]"
    if hook.strip():
        font = config.DATA / "fonts" / "BeVietnamPro-Bold.ttf"
        if not font.is_file() and Path("C:/Windows/Fonts/arialbd.ttf").is_file():
            font = Path("C:/Windows/Fonts/arialbd.ttf")
        fnt = ""
        if font.exists():
            shutil.copyfile(font, out_d / "_font.ttf"); fnt = "fontfile=_font.ttf:"
        # the hook in as many centred lines as it needs: one drawtext never wraps, and a long question ran off both
        # sides of the 1080-wide frame (owner, 2026-12-13)
        for n, line in enumerate(hook_lines(hook, font, 78, W * 0.86)):
            (out_d / f"_hook{n}.txt").write_text(line, encoding="utf-8")
            graph.append(f"{cur}drawtext={fnt}textfile=_hook{n}.txt:fontcolor=white:fontsize=78:box=1:boxcolor=black@0.55:boxborderw=20:"
                         f"x=(w-tw)/2:y=h*0.10+{n * 118}[h{n}]"); cur = f"[h{n}]"   # the whole Short: 3 s was gone before it was read
    mark = badge(doc)
    if mark:
        shutil.copyfile(mark, out_d / "_badge.png")
        inputs += ["-loop", "1", "-i", "_badge.png"]
        wm = doc["finish"]["watermark"]
        spot = short_mark_spot(doc.get("size") or T.SIZE, (W, H), mode, x, wm)
        if spot:   # the episode's corner, where it sits on the picture in the tall frame (it hides what the episode hides)
            mx, my, mh = spot
        else:      # that corner is cropped out: at the top
            mx, my, mh = None, round(H * 0.035), round(H * 0.06)
        graph.append(f"[1:v]scale=-1:{mh},format=rgba,colorchannelmixer=aa={float(wm['opacity']):.2f}[wm]")
        graph.append(f"{cur}[wm]overlay={'(W-w)/2' if mx is None else mx}:{my}:shortest=1[b0]"); cur = "[b0]"
    graph.append(f"{cur}null[v]")
    log("Dựng khung dọc 9:16...")
    _ff([*inputs, "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "0:a", *render._venc(18), "-c:a", "copy",
         "-t", f"{end - start:.3f}", "-movflags", "+faststart", "short.mp4"], cwd=out_d)
    (out_d / "short.srt").write_text("".join(f"{i + 1}\n{_srt_time(a)} --> {_srt_time(b)}\n{t}\n\n" for i, (a, b, t, _) in enumerate(subs)), encoding="utf-8")
    tick(1.0)
    f = out_d / "short.mp4"
    # each Short also kept under its own name, so several can be posted (out/short.mp4 is only the last one)
    keep = out_d / "shorts"
    keep.mkdir(exist_ok=True)
    name = f"short_{int(start * 10):05d}_{int(end * 10):05d}"
    shutil.copyfile(f, keep / f"{name}.mp4")
    shutil.copyfile(out_d / "short.srt", keep / f"{name}.srt")
    (keep / f"{name}.json").write_text(json.dumps({"start": start, "end": end, "hook": hook}, ensure_ascii=False), encoding="utf-8")
    log(f"Xong Short: {T.seconds(f):.1f} s")
    return {"file": str(f), "srt": str(out_d / "short.srt"), "seconds": T.seconds(f), "name": name}


def waveform(f: Path, d: Path, w: int = 1600) -> Path:
    """A picture of a sound's waveform (the whole file), drawn once and kept until the file changes."""
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"{Path(f).stem[:40]}_{_sig(f, w)}.png"
    if not dst.exists():
        _ff(["-i", str(f), "-filter_complex", f"aformat=channel_layouts=mono,showwavespic=s={w}x80:colors=#ffffffb0:scale=sqrt", "-frames:v", "1", str(dst)])
    return dst


def thumb_frame(doc: dict, at: float, dst: Path) -> Path:
    """The picture the video shows at `at` seconds (a clip's frame, or the shot's picture), for a thumbnail."""
    T.layout(doc)
    i = max(0, max((k for k, s in enumerate(doc["shots"]) if s["start"] <= at), default=0))
    s = doc["shots"][i]
    kind, m = T.media(s, doc)
    if kind in ("picture", "sketch"):
        shutil.copyfile(m, dst.with_suffix(Path(m).suffix))
        return dst.with_suffix(Path(m).suffix)
    if kind != "clip":
        raise ValueError("Cảnh này chưa có hình")
    off = at - s["start"]
    for p in _parts(s, doc):
        if off < float(p["dur"]) or p is _parts(s, doc)[-1]:
            src = p.get("file") or p.get("image")
            if p.get("image"):
                shutil.copyfile(src, dst.with_suffix(Path(src).suffix)); return dst.with_suffix(Path(src).suffix)
            _ff(["-ss", f"{float(p.get('skip') or 0) + max(0.0, off):.3f}", "-i", str(src), "-frames:v", "1", "-q:v", "2", str(dst.with_suffix(".png"))])
            return dst.with_suffix(".png")
        off -= float(p["dur"])
    raise ValueError("Không lấy được khung hình")
