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


def _parts(s: dict) -> list[dict]:
    """What a shot is cut from: its clip's parts (or the clip whole), its picture, its sketch, or black."""
    kind, m = T.media(s)
    if kind == "clip":
        if m.get("parts"):
            return [dict(p) for p in m["parts"]]
        return [{"file": m["file"], "dur": float(s["dur"]), "gain": float((s.get("sound") or {}).get("gain", 1.0))}]
    if kind in ("picture", "sketch"):
        return [{"image": m, "dur": float(s["dur"])}]
    return [{"black": True, "dur": float(s["dur"])}]


def _seg(s: dict, d: Path, W: int, H: int, fps: int) -> Path:
    """One shot cut to its whole frames, W x H at fps, with its own sound (silence for a picture). Kept by key: a shot
    whose inputs did not change is not cut again."""
    parts = _parts(s)
    own = (s.get("sound") or {}).get("own", True)
    key = _sig([p.get("file") or p.get("image") or "" for p in parts], [p.get("asrc") or "" for p in parts], parts, own, W, H, fps, 2)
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
            asrc = ["-ss", f"{float(p.get('ass') or 0):.3f}", "-i", str(p["asrc"])] if p.get("asrc") else []
            has_a = bool(asrc) or _has_audio(Path(p["file"]))
            aud = (f"[{1 if asrc else 0}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={gain},apad[a]" if has_a
                   else "anullsrc=r=48000:cl=stereo[a]")
            _ff(["-i", str(p["file"]), *asrc, "-filter_complex",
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
    """The recorded lines laid on the voice track: every narration line, and a character's line where the shot has no
    sound of its own speaking it (a picture, a sketch, a clip without its own voices)."""
    T.layout(doc)
    out = []
    for s in doc["shots"]:
        kind, _ = T.media(s)
        speaks = kind == "clip" and (s.get("sound") or {}).get("own", True)
        for l in s.get("lines") or []:
            if l.get("wav") and (l.get("narr") or not speaks):
                out.append({"wav": l["wav"], "at": s["start"] + float(l["at"]), "shot": s["id"]})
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
    rows = sorted((s["start"] + float(l["at"]), s["start"] + float(l["at"]) + float(l["dur"] or 0), l["text"])
                  for s in doc["shots"] for l in s.get("lines") or [] if l.get("text"))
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


def export(vid: int, log=print, tick=lambda f: None, start: float | None = None, end: float | None = None) -> dict:
    doc = T.get(vid)
    total = T.layout(doc)
    W, H = doc.get("size") or T.SIZE
    fps = int(doc.get("fps") or T.FPS)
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
        segs.append(_seg(s, seg_d, W, H, fps))
        tick(0.6 * (i + 1) / len(shots))
    # the pictures, one after another, with their own sound
    lst = out_d / f"_{name}.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in segs), encoding="utf-8")
    _ff(["-f", "concat", "-safe", "0", "-i", str(lst), "-an", "-c", "copy", str(out_d / f"_{name}_video.mp4")])
    log("Âm thanh: tiếng của từng cảnh, lời thoại, nhạc, tiếng động...")
    n = int(span * SR) + 1
    mix = np.zeros((n, 2), np.float32)
    for s, p in zip(shots, segs):   # each shot's own sound, the spans the owner muted taken out with short fades
        a = _read(p)
        m = max(1, round(float(s["dur"]) * fps)) * SR // fps
        a = np.concatenate([a[:m], np.zeros((max(0, m - len(a)), 2), np.float32)])
        for x0, x1 in (s.get("sound") or {}).get("mute") or []:
            s0, s1 = max(0, int(x0 * SR)), min(m, int(x1 * SR))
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
        if not f:
            continue
        a = _read(f)
        o = int(round((l["at"] - t0) * SR))
        if o < n:
            mix[o:o + len(a)] += a[: n - o]
    tick(0.75)
    mu = doc.get("music") or {}
    if mu.get("file") and Path(mu["file"]).is_file():   # the music, evened, lowered under every spoken line
        a = _read(Path(mu["file"]), start=t0, dur=span + 0.1)
        a = np.pad(a[:n], ((0, max(0, n - len(a))), (0, 0)))
        talk = np.zeros(n, np.float32)
        for a0, b0, _ in subtitles(doc, t0, t0 + span):
            talk[int(a0 * SR):int(b0 * SR)] = 1
        k = int(0.4 * SR)
        env = np.convolve(talk, np.ones(k, np.float32) / k, mode="same")
        gain = float(mu.get("level", 0.16)) * (1 - (1 - float(mu.get("duck", 0.45))) * np.clip(env, 0, 1))
        idx = np.arange(n) + t0 * SR
        fade = np.minimum(1, np.minimum(idx / (2 * SR), (total * SR - idx) / (4 * SR))).astype(np.float32)
        mix += a * (gain * fade)[:, None]
    for e in doc.get("sfx") or []:
        if not Path(e["file"]).is_file():
            continue
        at = float(e["at"]) - t0
        a = _read(Path(e["file"]), start=max(0.0, -at), dur=span + 0.1) * float(e.get("gain", 1.0))
        o = int(round(max(0.0, at) * SR))
        if o < n:
            mix[o:o + len(a)] += a[: n - o]
    _write(out_d / f"_{name}_mix.wav", mix)
    del mix
    tick(0.8)
    log("Ghép hình và tiếng, màu, logo, phụ đề...")
    vf = [x for x in (_look(doc),) if x]
    subs = subtitles(doc, t0, t0 + span)
    if doc["finish"]["subs"].get("on") and doc["finish"]["subs"].get("burn"):
        _ass(doc, subs, out_d / "_subs.ass", W, H)
        fonts = (config.DATA / "fonts").as_posix().replace(":", r"\:")
        vf.append(f"ass=_subs.ass:fontsdir='{fonts}'")
    chain = ",".join(vf) or "null"
    inputs = ["-i", f"_{name}_video.mp4", "-i", f"_{name}_mix.wav"]
    mark = badge(doc)
    if mark:
        wm = doc["finish"]["watermark"]
        shutil.copyfile(mark, out_d / "_badge.png")
        inputs += ["-loop", "1", "-i", "_badge.png"]   # looped: a single still frame drops out of overlay after the first frames
        fc = (f"[0:v]{chain}[pre];[2:v]scale=-1:{max(8, round(H * float(wm['h'])))},format=rgba,colorchannelmixer=aa={float(wm['opacity']):.2f}[wm];"
              f"[pre][wm]overlay={round(W * float(wm['x']))}:{round(H * float(wm['y']))}:shortest=1[v]")
    else:
        fc = f"[0:v]{chain}[v]"
    loud = float(doc["finish"].get("loud") or -14)
    afc = f"[1:a]aformat=sample_fmts=fltp:channel_layouts=stereo,loudnorm=I={loud}:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo[a]"
    trim = ["-ss", f"{start - t0:.3f}", "-t", f"{end - start:.3f}"] if preview else []
    vcodec = render._venc(18) if (fc != "[0:v]null[v]" or preview) else ["-c:v", "copy"]
    if vcodec == ["-c:v", "copy"]:
        _ff([*inputs, "-filter_complex", afc, "-map", "0:v", "-map", "[a]", *vcodec, "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
             f"{name}.mp4"], cwd=out_d)
    else:
        _ff([*inputs, "-filter_complex", f"{fc};{afc}", "-map", "[v]", "-map", "[a]", *trim, *vcodec, "-c:a", "aac", "-b:a", "192k", "-shortest",
             "-movflags", "+faststart", f"{name}.mp4"], cwd=out_d)
    out = out_d / f"{name}.mp4"
    if preview:
        return {"file": str(out), "start": start, "end": end}
    (out_d / "video.srt").write_text("".join(f"{i + 1}\n{_srt_time(a)} --> {_srt_time(b)}\n{t}\n\n" for i, (a, b, t) in enumerate(subs)), encoding="utf-8")
    fcpxml(doc, shots, segs, out_d / "video.fcpxml", lufs, line_d)
    for f in out_d.glob("_video*"):
        f.unlink(missing_ok=True)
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
            for k, (fid, path, role) in enumerate((("mx", (doc.get("music") or {}).get("file"), "music"),) + tuple((f"fx{q}", e["file"], "effects") for q, e in enumerate(doc.get("sfx") or []))):
                if path and Path(path).is_file():
                    ln = T.seconds(path)
                    res.append(f'<asset id="{fid}" name="{escape(Path(path).stem)}" src="{Path(path).resolve().as_uri()}" start="0s" duration="{rt(ln)}" hasAudio="1" audioSources="1" audioChannels="2" audioRate="48000"/>')
                    conn.append(f'<asset-clip ref="{fid}" lane="{-2 - k}" offset="0s" name="{role}" duration="{rt(min(ln, sum(x["dur"] for x in shots)))}" start="0s" role="{role}"/>')
        clips.append(f'<asset-clip ref="v{i}" offset="{rt(s["start"] - shots[0]["start"])}" name="{escape(s["id"])}" duration="{d}" start="0s" format="r1" tcFormat="NDF">{"".join(conn)}</asset-clip>')
    span = sum(max(1, round(float(s["dur"]) * fps)) for s in shots)
    f.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n<fcpxml version="1.9">\n<resources>\n' + "\n".join(res) + "\n</resources>\n"
                 f'<library><event name="Video {doc["video"]}"><project name="video_{doc["video"]}">'
                 f'<sequence format="r1" duration="{span}/{fps}s" tcStart="0s" tcFormat="NDF" audioLayout="stereo" audioRate="48k"><spine>'
                 + "".join(clips) + "</spine></sequence></project></event></library>\n</fcpxml>\n", encoding="utf-8")
