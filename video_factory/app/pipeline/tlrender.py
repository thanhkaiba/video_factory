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

import numpy as np

from .. import config
from .. import timeline as T
from . import render

SR = 48000


def _ff(args: list[str], cwd: Path | None = None) -> None:
    r = subprocess.run([config.find_tool("ffmpeg") or "ffmpeg", "-v", "error", "-y", *args], capture_output=True, text=True, cwd=cwd,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode:
        raise RuntimeError("ffmpeg: " + r.stderr[-800:])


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


def _read(f: Path, start: float = 0.0, dur: float | None = None) -> np.ndarray:
    """A sound (or a video's sound) as 48 kHz stereo float; silence when it has none."""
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


def _write(f: Path, a: np.ndarray) -> None:
    with wave.open(str(f), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())


def _parts(s: dict, doc: dict) -> list[dict]:
    """What a shot is cut from, after its trim: the stretch of its clip's parts (or the clip whole) from `cut_in` for
    `dur` seconds (`skip` into each), else its picture, else its sketch, else black. A hidden row gives way to the one
    under it; a clip shorter than the shot holds its last frame."""
    kind, m = T.media(s, doc)
    if kind in ("picture", "sketch") and ((doc.get("tracks") or {}).get("pic") or {}).get("hide"):
        kind = "none"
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
        return [{"image": m, "dur": dur}]
    return [{"black": True, "dur": dur}]


def _seg(s: dict, doc: dict, d: Path, W: int, H: int, fps: int) -> Path:
    """One shot cut to its whole frames, W x H at fps, with its own sound (silence for a picture). Kept by key: a shot
    whose inputs did not change is not cut again."""
    parts = _parts(s, doc)
    own = (s.get("sound") or {}).get("own", True)
    key = _sig([p.get("file") or p.get("image") or "" for p in parts], [p.get("asrc") or "" for p in parts], parts, own, W, H, fps, 3)
    dst = d / f"{s['id']}_{key}.mp4"
    if dst.exists():
        return dst
    for old in d.glob(f"{s['id']}_*.mp4"):
        old.unlink(missing_ok=True)
    tmp = []
    big = f"{W * 2}:{H * 2}"
    for j, p in enumerate(parts):
        t = d / f"_tmp_{s['id']}_{j}.mp4"
        n = max(1, round(float(p["dur"]) * fps))
        enc = ["-frames:v", str(n), "-t", f"{n / fps:.4f}", "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), str(t)]
        if p.get("black"):
            _ff(["-f", "lavfi", "-i", f"color=c=black:s={W}x{H}:r={fps}", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-map", "0:v", "-map", "1:a", "-pix_fmt", "yuv420p", *enc])
        elif p.get("image"):   # a slow push-in, 1.0 -> 1.06, centred
            _ff(["-loop", "1", "-i", str(p["image"]), "-f", "lavfi", "-t", f"{n / fps:.4f}", "-i", "anullsrc=r=48000:cl=stereo", "-filter_complex",
                 f"[0]scale={big}:force_original_aspect_ratio=increase,crop={big},zoompan=z='1+0.06*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s={W}x{H}:fps={fps},setsar=1,format=yuv420p[v]",
                 "-map", "[v]", "-map", "1:a", *enc])
        else:
            gain = float(p.get("gain", 1.0)) if own else 0.0
            skip = float(p.get("skip") or 0)
            pre = ["-ss", f"{skip:.3f}"] if skip else []
            asrc = ["-ss", f"{float(p.get('ass') or 0) + skip:.3f}", "-i", str(p["asrc"])] if p.get("asrc") else []
            has_a = bool(asrc) or _has_audio(Path(p["file"]))
            aud = (f"[{1 if asrc else 0}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={gain},apad[a]" if has_a
                   else "anullsrc=r=48000:cl=stereo[a]")
            _ff([*pre, "-i", str(p["file"]), *asrc, "-filter_complex",
                 f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={fps},setsar=1,format=yuv420p,tpad=stop_mode=clone:stop_duration=30[v];{aud}",
                 "-map", "[v]", "-map", "[a]", *enc])
        tmp.append(t)
    if len(tmp) == 1:
        tmp[0].replace(dst)
    else:
        lst = d / f"_tmp_{s['id']}.txt"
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
    """The recorded lines laid on the voice row: every narration line, and a character's line where the shot has no
    sound of its own speaking it (a picture, a sketch, a clip without its own voices). After each shot's trim (`skip`:
    how much of a line's recording was cut off its front); none when the Lời row is hidden."""
    T.layout(doc)
    if ((doc.get("tracks") or {}).get("voice") or {}).get("hide"):
        return []
    out = []
    for s in doc["shots"]:
        kind, _ = T.media(s, doc)
        speaks = kind == "clip" and (s.get("sound") or {}).get("own", True)
        for l in T.visible_lines(s):
            if l.get("wav") and (l.get("narr") or not speaks):
                out.append({"wav": l["wav"], "at": s["start"] + float(l["at"]), "skip": l["skip"], "dur": l["dur"], "shot": s["id"]})
    return out


def _ass(doc: dict, subs: list[tuple], f: Path, W: int, H: int) -> None:
    st = doc["finish"]["subs"]
    size = max(12, round(H * float(st.get("size") or 0.052)))
    margin = max(0, round(H * (1 - float(st.get("y") or 0.92))))
    def ts(t: float) -> str:
        cs = int(round(t * 100)); h, cs = divmod(cs, 360000); m, cs = divmod(cs, 6000); s, cs = divmod(cs, 100)
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"
    rows = "".join(f"Dialogue: 0,{ts(a)},{ts(b)},Main,,0,0,0,,{t.replace(chr(10), ' ')}\n" for a, b, t in subs)
    f.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,Be Vietnam Pro,{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{max(2, size // 14)},1,2,{W // 20},{W // 20},{margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
{rows}""", encoding="utf-8")


def _srt_time(sec: float) -> str:
    ms = int(round(sec * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def subtitles(doc: dict, t0: float = 0.0, t1: float | None = None) -> list[tuple[float, float, str]]:
    """(start, end, text) of every line, each ending where the next begins at the latest."""
    T.layout(doc)
    rows = sorted((s["start"] + float(l["at"]), s["start"] + float(l["at"]) + float(l["dur"] or 0), l["text"])
                  for s in doc["shots"] for l in T.visible_lines(s) if l.get("text"))
    rows = [(a, min(b, rows[i + 1][0]) if i + 1 < len(rows) else b, t) for i, (a, b, t) in enumerate(rows)]
    if t1 is not None:
        rows = [(max(a, t0) - t0, min(b, t1) - t0, t) for a, b, t in rows if b > t0 and a < t1]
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
    f = []
    if (b, k, sat) != (0.0, 1.0, 1.0):
        f.append(f"eq=brightness={b:.3f}:contrast={k:.3f}:saturation={sat:.3f}")
    if warm:
        f.append(f"colorbalance=rs={warm * 0.3:.3f}:bs={-warm * 0.3:.3f}:rm={warm * 0.15:.3f}:bm={-warm * 0.15:.3f}")
    return ",".join(f)


def _gain_curve(n: int, local0: float, length: float, gain: float, fade_in: float, fade_out: float) -> np.ndarray:
    """An item's level over its n samples: its gain, eased in and out by its fades (local0: where in the item the
    samples start, seconds)."""
    t = local0 + np.arange(n, dtype=np.float32) / SR
    g = np.ones(n, np.float32)
    if fade_in > 0:
        g = np.minimum(g, t / fade_in)
    if fade_out > 0:
        g = np.minimum(g, (length - t) / fade_out)
    return np.clip(g, 0, 1) * gain


def _place(mix: np.ndarray, file: Path, at_rel: float, cut_in: float, length: float, gain: float, span: float,
           fade_in: float = 0.0, fade_out: float = 0.0, duck: float = 1.0, talk: np.ndarray | None = None) -> None:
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
    return hashlib.sha1(json.dumps([shots, keep], sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()[:16]


def export(vid: int, log=print, tick=lambda f: None, start: float | None = None, end: float | None = None) -> dict:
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
    if preview:
        end = min(total, end if end is not None else start + 10)
        shots = [s for s in shots if s["start"] < end and s["start"] + s["dur"] > start]
    t0 = shots[0]["start"]
    span = sum(max(1, round(float(s["dur"]) * fps)) / fps for s in shots)
    name = "preview" if preview else "video"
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
    n = int(span * SR) + 1
    mix = np.zeros((n, 2), np.float32)
    for s, p in zip(shots, segs):   # each shot's own sound, the spans the owner muted taken out with short fades
        a = _read(p)
        m = max(1, round(float(s["dur"]) * fps)) * SR // fps
        a = np.concatenate([a[:m], np.zeros((max(0, m - len(a)), 2), np.float32)])
        cut = float(s.get("cut_in") or 0)
        for x0, x1 in (s.get("sound") or {}).get("mute") or []:
            s0, s1 = max(0, int((x0 - cut) * SR)), min(m, int((x1 - cut) * SR))
            if s1 <= s0:
                continue
            f = min(2400, max(1, (s1 - s0) // 4))
            g = np.ones(m, np.float32); g[s0:s1] = 0
            g[max(0, s0 - f):s0] = np.linspace(1, 0, s0 - max(0, s0 - f)); g[s1:min(m, s1 + f)] = np.linspace(0, 1, min(m, s1 + f) - s1)
            a *= g[:, None]
        o = int(round((s["start"] - t0) * SR))
        mix[o:o + m] += a[: max(0, n - o)]
    tick(0.7)
    lufs = float(doc["finish"].get("narr_lufs") or -16)
    keep = {s["id"] for s in shots}
    for l in lines_heard(doc):
        if l["shot"] not in keep:
            continue
        f = _line(l["wav"], line_d, lufs)
        if f:
            _place(mix, f, l["at"] - t0, float(l["skip"]), float(l["dur"]) + 0.3, 1.0, span)
    tick(0.75)
    subs = subtitles(doc, t0, t0 + span)
    talk = np.zeros(n, np.float32)   # where someone speaks: music and effects that ask for it are lowered there
    for a0, b0, _ in subs:
        talk[int(a0 * SR):int(b0 * SR)] = 1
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
    if doc["finish"]["subs"].get("on") and doc["finish"]["subs"].get("burn"):
        _ass(doc, subs, out_d / "_subs.ass", W, H)
        fonts = (config.DATA / "fonts").as_posix().replace(":", r"\:")
        graph.append(f"{cur}ass=_subs.ass:fontsdir='{fonts}'[s0]"); cur = "[s0]"
    mark = badge(doc)
    if mark:
        wm = doc["finish"]["watermark"]
        shutil.copyfile(mark, out_d / "_badge.png")
        inputs += ["-loop", "1", "-i", "_badge.png"]   # looped: a single still frame drops out of overlay after the first frames
        graph.append(f"[{k}:v]scale=-1:{max(8, round(H * float(wm['h'])))},format=rgba,colorchannelmixer=aa={float(wm['opacity']):.2f}[wm]")
        graph.append(f"{cur}[wm]overlay={round(W * float(wm['x']))}:{round(H * float(wm['y']))}:shortest=1[b0]"); cur = "[b0]"
        k += 1
    loud = float(doc["finish"].get("loud") or -14)
    afc = f"[1:a]aformat=sample_fmts=fltp:channel_layouts=stereo,loudnorm=I={loud}:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo[a]"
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
    (out_d / "video.srt").write_text("".join(f"{i + 1}\n{_srt_time(a)} --> {_srt_time(b)}\n{t}\n\n" for i, (a, b, t) in enumerate(subs)), encoding="utf-8")
    fcpxml(doc, shots, segs, out_d / "video.fcpxml", lufs, line_d)
    for f in out_d.glob("_video*"):
        f.unlink(missing_ok=True)
    (out_d / "video.sig").write_text(cut_sig(doc), encoding="utf-8")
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
