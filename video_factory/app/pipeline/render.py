"""FFmpeg assembly: Ken Burns clips, crossfades, burned subtitles, music ducking, loudness."""
from __future__ import annotations

import json
import math
import random
import re
import shutil
import subprocess
import wave
from pathlib import Path

from .. import config
from ..proc import ProcError, call as _call, run

ZOOM = {"subtle": 0.08, "normal": 0.14, "strong": 0.22}
# transition style -> xfade transitions, cycled along the video ("mix" keeps plain fades in the majority)
TRANSITIONS = {
    "fade": ["fade"],
    "slide": ["smoothleft", "smoothright"],
    "zoom": ["zoomin", "fade"],
    "mix": ["fade", "fade", "smoothleft", "fade", "dissolve", "zoomin", "fade", "circleopen", "fade", "smoothright", "fade", "fadeblack"],
}
# colour look applied to the whole video, before subtitles are drawn
LOOKS = {
    "cinematic": "eq=contrast=1.06:saturation=1.08,vignette=angle=PI/5,noise=alls=5:allf=t+u",
    "warm": "colorbalance=rs=.06:gs=.02:bs=-.06,eq=saturation=1.08",
    "cool": "colorbalance=rs=-.05:bs=.07,eq=contrast=1.04",
    "vintage": "curves=preset=vintage,vignette=angle=PI/4.5,noise=alls=8:allf=t+u",
    "bw": "hue=s=0,eq=contrast=1.12,vignette=angle=PI/5",
}
GROUP = 20  # clips crossfaded per FFmpeg call
_encoder_cache: str | None = None


def encoder() -> str:
    """h264_nvenc when the GPU supports it, otherwise libx264."""
    global _encoder_cache
    choice = config.get("video_encoder")
    if choice in ("h264_nvenc", "libx264"):
        return choice
    if _encoder_cache is None:
        try:
            run([config.find_tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"], timeout=30)
            _encoder_cache = "h264_nvenc"
        except Exception:
            _encoder_cache = "libx264"
    return _encoder_cache


def _venc(quality: int) -> list[str]:
    if encoder() == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", str(quality + 1), "-b:v", "0", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(quality), "-pix_fmt", "yuv420p"]


def _motion(kind: str, n: int, zoom: float) -> tuple[str, str, str]:
    # eased in and out (a camera operator starts and stops a move gently; a constant speed reads as a slideshow)
    p = f"((1-cos(PI*on/{max(1, n - 1)}))/2)"
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    z_fixed = str(1 + zoom)
    zin = f"1+{zoom}*{p}"
    table = {
        "zoom_in": (zin, cx, cy),
        "zoom_out": (f"{1 + zoom}-{zoom}*{p}", cx, cy),
        "pan_left": (z_fixed, f"(iw-iw/zoom)*(1-{p})", cy),
        "pan_right": (z_fixed, f"(iw-iw/zoom)*{p}", cy),
        "pan_up": (z_fixed, cx, f"(ih-ih/zoom)*(1-{p})"),
        "pan_down": (z_fixed, cx, f"(ih-ih/zoom)*{p}"),
        # a push toward a corner: the frame closes in on where the subject is
        "push_tl": (zin, f"({cx})*(1-{p})", f"({cy})*(1-{p})"),
        "push_tr": (zin, f"({cx})+({cx})*{p}", f"({cy})*(1-{p})"),
        "push_bl": (zin, f"({cx})*(1-{p})", f"({cy})+({cy})*{p}"),
        "push_br": (zin, f"({cx})+({cx})*{p}", f"({cy})+({cy})*{p}"),
        # a slow diagonal glide at a fixed zoom, for landscapes and maps
        "drift_diag": (z_fixed, f"(iw-iw/zoom)*{p}", f"(ih-ih/zoom)*{p}"),
        # a quicker, stronger push for a shock or a reveal
        "punch_in": (f"1+{zoom * 2.2}*(1-pow(1-on/{max(1, n - 1)},3))", cx, cy),
    }
    return table.get(kind, table["zoom_in"])


CLIP_SLOW_MAX = 1.5   # an AI clip slowed at most this much to fill a longer scene (more reads as slow motion)


def ai_clip(clip: Path, out: Path, frames: int, width: int, height: int, fps: int) -> None:
    """Fit an AI-generated clip (about 5 s) to its scene, always moving forward. A longer scene plays the clip a little
    slower (up to CLIP_SLOW_MAX), and what is still left holds its last frame. (It used to play forward then backward to
    fill the time: people walked backwards and smoke went down in the last second of the scene.) A shorter scene cuts it."""
    ff = config.find_tool("ffmpeg")
    try:
        from ..proc import media_duration

        have = media_duration(clip)
    except Exception:  # noqa: BLE001 - unknown length: no slowing, the last frame holds
        have = 0.0
    need = frames / fps
    slow = min(CLIP_SLOW_MAX, need / have) if have > 0 and need > have else 1.0
    vf = (f"setpts={slow:.4f}*PTS,framerate=fps={fps},scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
          f"crop={width}:{height},setsar=1,tpad=stop_mode=clone:stop_duration={need + 1:.2f}")
    run([ff, "-y", "-v", "error", "-i", str(clip), "-vf", vf, "-frames:v", str(frames), *_venc(15), "-an", str(out)])


def scene_clip(image: Path, out: Path, frames: int, motion: str, width: int, height: int, fps: int, zoom: float = 0.14, overlay: Path | None = None,
               layers: list[dict] | None = None) -> None:
    z, x, y = _motion(motion, frames, zoom)
    # zoompan crops at whole pixels of its input: on a 2x canvas each frame could still land half an output pixel off the
    # last one, which shows as a shake while zooming. On a 4x canvas (3x above 1080p) a step is a quarter pixel: smooth.
    k = 4 if max(width, height) <= 1920 else 3
    vf = (
        f"scale={width * k}:{height * k}:force_original_aspect_ratio=increase:flags=lanczos,crop={width * k}:{height * k},"
        f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={width}x{height}:fps={fps},setsar=1"
    )
    if layers:
        # motion graphics (motion.py): runs of transparent PNG frames, each placed at its spot from a quarter second
        # after the cut and gone when its frames end; when this fails the scene is made plainly (with the still card)
        ins, chain, last = [], [], "[bg]"
        secs = frames / fps
        for k, ly in enumerate(layers, start=1):
            # `at`: where the layer's own scene starts inside this clip (a held picture carries the cards of all
            # its scenes, each at its scene), `secs`: how long that scene lasts
            at, own = float(ly.get("at") or 0.0), float(ly.get("secs") or secs - float(ly.get("at") or 0.0))
            if ly.get("still"):
                ins += ["-loop", "1", "-t", f"{secs + 0.1:.2f}", "-i", str(ly["still"])]
                chain.append(f"[{k}:v]format=rgba,fade=t=in:st={at + 0.25:.2f}:d=0.5:alpha=1,fade=t=out:st={at + max(0.8, own - 0.9):.2f}:d=0.5:alpha=1[l{k}]")
                ly = {**ly, "x": 0, "y": 0}
            else:
                ins += ["-framerate", str(fps), "-start_number", str(ly["start"]), "-i", str(Path(ly["frames"]) / "frame_%06d.png")]
                chain.append(f"[{k}:v]trim=end_frame={ly['count']},setpts=PTS-STARTPTS+{at + 0.25:.3f}/TB,format=rgba[l{k}]")
            chain.append(f"{last}[l{k}]overlay={ly['x']}:{ly['y']}:eof_action=pass:format=auto[o{k}]")
            last = f"[o{k}]"
        graph = f"[0:v]{vf}[bg];" + ";".join(chain) + f";{last}format=yuv420p[v]"
        try:
            run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(image), *ins, "-filter_complex", graph, "-map", "[v]",
                 "-frames:v", str(frames), *_venc(15), "-an", str(out)])
            if not 0 <= frames_in(out) < frames - 2:   # (a clip cut short with no error: made plainly below)
                return
        except Exception:  # noqa: BLE001
            pass
    if overlay:
        # a history video's date / place / map, fading in after the cut and out before the next one; when this fails
        # the scene is made plainly, as before
        secs = frames / fps
        ov = (f"[1:v]format=rgba,fade=t=in:st=0.25:d=0.5:alpha=1,fade=t=out:st={max(0.8, secs - 0.9):.2f}:d=0.5:alpha=1[ov];"
              f"[0:v]{vf}[bg];[bg][ov]overlay=0:0:format=auto,format=yuv420p")
        try:
            run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(image), "-loop", "1", "-t", f"{secs + 0.1:.2f}", "-i", str(overlay),
                 "-filter_complex", ov, "-frames:v", str(frames), *_venc(15), "-an", str(out)])
            return
        except Exception:  # noqa: BLE001
            pass
    run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(image), "-vf", vf, "-frames:v", str(frames), *_venc(15), "-an", str(out)])


TENSION_ZOOM = {"calm": 0.75, "rising": 1.0, "peak": 1.5}   # how hard the camera moves, by how tense the scene is
HOLD_MAX = 300.0   # seconds: a picture held through a passage is one clip at most this long (render.assemble)
HOLD_ZOOM = 1.0    # its move, as a share of a scene's move: spread over minutes it is already slow
HOLD_3D_MOVES = ("pan_right", "push_tl", "pan_left", "zoom_in", "push_br")   # a held picture's glide with depth, in turn
SECOND_SHOT = 4.6   # seconds: a scene at least this long may cut to its second picture


def frames_in(clip: Path) -> int:
    """How many pictures a clip really holds (its packets counted, nothing decoded); -1 when it cannot be told."""
    r = subprocess.run([config.find_tool("ffmpeg"), "-hide_banner", "-i", str(clip), "-map", "0:v:0", "-c", "copy", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    got = re.findall(r"frame=\s*(\d+)", r.stderr or "")
    return int(got[-1]) if got else -1


def two_shots(first: Path, second: Path, out: Path) -> None:
    """Two clips of one scene, one after the other with a hard cut (a cut inside the same place)."""
    run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(first), "-i", str(second), "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]",
         "-map", "[v]", *_venc(15), "-an", str(out)])


def _pcm_at(wav: Path, rate: int) -> bytes:
    """The samples of a wav as `rate` mono s16, converted by FFmpeg when the file is anything else."""
    with wave.open(str(wav), "rb") as r:
        if (r.getframerate(), r.getnchannels(), r.getsampwidth()) == (rate, 1, 2):
            return r.readframes(r.getnframes())
    return subprocess.run([config.find_tool("ffmpeg"), "-v", "error", "-i", str(wav), "-f", "s16le", "-ac", "1", "-ar", str(rate), "-"],
                          capture_output=True, check=True).stdout


def build_voice_track(scenes: list[dict], out: Path, rate: int = 48000) -> None:
    """Concatenate scene wavs, padding each to its scene length. A wav that is not `rate` mono s16 is converted
    first: its bytes copied as they are would play at the wrong speed (RO #136, 2026-12-20: 24 kHz lines read as
    48 kHz came out twice as fast and an octave up)."""
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        for sc in scenes:
            total = int(round(sc["dur"] * rate))
            lead = int(round(sc["voice_start"] * rate))
            data = _pcm_at(Path(sc["audio"]), rate)
            n = min(len(data) // 2, total - lead)
            w.writeframes(b"\x00\x00" * lead + data[: n * 2] + b"\x00\x00" * (total - lead - n))


def _xfade(inputs: list[tuple], out: str, fade: float, cwd: Path, final_args: list[str] | None = None, extra_inputs: list[str] | None = None, post_filter: str = "", audio_filter: str = "") -> None:
    """Crossfade clips. Every input is `dur + fade` long; the result is sum(dur) + fade long."""
    cmd = [config.find_tool("ffmpeg"), "-y", "-v", "error"]
    for item in inputs:
        cmd += ["-i", item[0]]
    cmd += extra_inputs or []
    parts, last, offset = [], "[0:v]", 0.0
    for i in range(1, len(inputs)):
        offset += inputs[i - 1][1]
        parts.append(f"{last}[{i}:v]xfade=transition={inputs[i - 1][2]}:duration={fade}:offset={offset:.4f}[x{i}]")
        last = f"[x{i}]"
    parts.append(f"{last}{post_filter or 'null'}[vout]")
    if audio_filter:
        parts.append(audio_filter)
    cmd += ["-filter_complex", ";".join(parts), "-map", "[vout]"]
    cmd += final_args if final_args is not None else [*_venc(14), "-an"]
    run(cmd + [out], cwd=cwd)


# What a sound engineer does to a narration track: rumble out, a little mud out, presence for clarity,
# gentle compression so quiet word endings stay audible over music, and harsh "s" sounds tamed.
WATERMARK_SIDE = 0.13   # the badge's height, share of the frame's
VOICE_CHAIN = "highpass=f=75,equalizer=f=260:t=q:w=1:g=-1.5,equalizer=f=3600:t=q:w=1.2:g=2,acompressor=threshold=-21dB:ratio=3:attack=6:release=140:makeup=1.5,deesser=i=0.3"


MUSIC_BED = -35.0   # LUFS the music sits at before it gives way to the voice: the level chosen by ear on a test mix


def loudness(path: Path, seconds: float = 300.0) -> float | None:
    """Integrated loudness (LUFS) of the start of an audio file, None when it cannot be measured."""
    import re
    import subprocess

    try:
        r = subprocess.run([config.find_tool("ffmpeg"), "-hide_banner", "-nostats", "-t", str(seconds), "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        got = re.findall(r"I:\s+(-?\d+(?:\.\d+)?) LUFS", r.stderr)
        return float(got[-1]) if got else None
    except Exception:  # noqa: BLE001
        return None


def level_line(src: Path, dst: Path, lufs: float = -16.0, peak: float = 0.84) -> float | None:
    """One spoken line brought to `lufs` by a single measured gain, its peaks held under `peak` (0.84 = -1.5 dBFS);
    48 kHz stereo 16-bit wav. Not loudnorm: on a line shorter than 3 s loudnorm runs in its dynamic mode and barely
    lifts it (Tập 5's short narrator lines came out ~13 dB under the long ones). Returns the gain in dB, None when
    the line could not be measured (then it is copied as it is)."""
    import subprocess

    got = loudness(src)
    gain = max(-20.0, min(30.0, lufs - got)) if got is not None and -70 < got < 0 else None
    af = (f"volume={gain:.2f}dB,alimiter=limit={peak}:level=false," if gain is not None else "") + "aresample=48000"
    subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(src), "-af", af, "-ac", "2", "-c:a", "pcm_s16le", str(dst)],
                   check=True, capture_output=True, timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return gain


def _dips(holds: list[tuple[float, float]] | None) -> str:
    """The music's level over time: almost nothing (30 %) under each decisive line, eased down over 0.7 s before it
    and back over 1.2 s after it. '' when there is none."""
    terms = []
    for a, b in holds or []:
        a0, b1 = max(0.0, a - 0.7), b + 1.2
        terms.append(f"if(between(t,{a0:.2f},{a:.2f}),1-0.7*(t-{a0:.2f})/{max(0.05, a - a0):.2f},if(between(t,{a:.2f},{b:.2f}),0.3,if(between(t,{b:.2f},{b1:.2f}),0.3+0.7*(t-{b:.2f})/1.2,1)))")
    return ("volume=eval=frame:volume='" + "*".join(f"({x})" for x in terms) + "',") if terms else ""


def mix_audio(project: Path, music: Path | None, total: float, sfx: list[tuple] | None = None, ambience: Path | None = None, master: bool = True,
              holds: list[tuple[float, float]] | None = None, music_db: float = 0.0) -> None:
    """voice.wav (+ ducked music, + sound effects at their scene) -> mix.wav at -14 LUFS, measured first then corrected (two-pass loudnorm)."""
    ff = config.find_tool("ffmpeg")
    inputs = ["-i", "voice.wav"]
    if music:
        vol = config.get("music_volume")
        vol = 0.08 if vol in (None, "") else max(0.0, float(vol))
        if abs(vol - 0.12) < 1e-6:
            vol = 0.08   # the old default, kept in older settings: the level chosen by ear is lower
        if abs(vol - 0.08) < 1e-6:
            # tracks come out at different loudness (a generated one, one from the library): the default is a LEVEL,
            # not a factor - every track is brought to the same bed loudness, measured, so the voice keeps the same
            # distance above the music in every video. A level the owner set by hand is used as it is.
            lufs = loudness(Path(music))
            if lufs is not None and -60 < lufs < 0:
                vol = round(max(0.02, min(0.4, 10 ** ((MUSIC_BED - lufs) / 20))), 4)
        if music_db:   # the channel's own lift (or cut) of its music, in dB, on top of the level above
            vol = round(max(0.0, min(0.6, vol * 10 ** (max(-20.0, min(12.0, float(music_db))) / 20))), 4)
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        graph = (
            f"[0:a]{VOICE_CHAIN + ',' if master else ''}asplit=2[v1][v2];"
            f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,lowpass=f=7000,equalizer=f=3200:t=q:w=1.2:g=-3,volume={vol},{_dips(holds)}afade=t=in:d=2,afade=t=out:st={max(0, total - 3):.2f}:d=3[m];"
            "[m][v1]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=650[md];"  # the music comes back slowly, not in every breath
            "[v2][md]amix=inputs=2:duration=first:normalize=0[pre]"
        )
    else:
        graph = f"[0:a]{VOICE_CHAIN if master else 'anull'}[pre]"
    first = 2 if music else 1  # index of the next input (after voice and music)
    labels = []
    # room-tone beds, far under everything, so cuts between pictures feel like one place; each bed covers
    # its stretch of the video and fades into the next
    for k, (path, a, b) in enumerate(ambience if isinstance(ambience, list) else [(ambience, 0.0, total)] if ambience else []):
        length, ms = max(0.5, b - a), int(max(0.0, a) * 1000)
        inputs += ["-stream_loop", "-1", "-i", str(path)]
        graph += f";[{first}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.07,atrim=0:{length + 1:.2f},afade=t=in:d=1.2,afade=t=out:st={max(0, length - 0.5):.2f}:d=1.5,adelay={ms}|{ms}[amb{k}]"
        labels.append(f"[amb{k}]")
        first += 1
    if sfx:  # each effect: at most 3.5 s, under the voice, on the moment the director placed it
        for k, (path, at, *rest) in enumerate(sfx):
            vol = rest[0] if rest else 0.5
            keep = float(rest[1]) if len(rest) > 1 and rest[1] else 3.5
            inputs += ["-i", str(path)]
            ms = int(max(0.0, at) * 1000)
            graph += f";[{first + k}:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=0:{keep:.2f},afade=t=out:st={max(0.1, keep - 0.6):.2f}:d=0.6,volume={vol},adelay={ms}|{ms}[fx{k}]"
            labels.append(f"[fx{k}]")
    if labels:
        graph = graph.replace("[pre]", "[base]") + f";[base]{''.join(labels)}amix=inputs={len(labels) + 1}:duration=first:normalize=0[pre]"
    target = "I=-14:TP=-1.5:LRA=11"
    p = _call([ff, "-hide_banner", "-nostats", *inputs, "-filter_complex", f"{graph};[pre]loudnorm={target}:print_format=json[o]", "-map", "[o]", "-t", f"{total:.3f}", "-f", "null", "-"], cwd=project)
    norm = f"loudnorm={target}"
    try:
        m = json.loads(p.stderr[p.stderr.rindex("{") : p.stderr.rindex("}") + 1])
        if all(math.isfinite(float(m[k])) for k in ("input_i", "input_tp", "input_lra", "input_thresh")):
            norm += f":measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
    except (ValueError, KeyError):
        pass  # fall back to single-pass normalisation
    run([ff, "-y", "-v", "error", *inputs, "-filter_complex", f"{graph};[pre]{norm},aresample=48000[o]", "-map", "[o]", "-t", f"{total:.3f}", "-c:a", "pcm_s16le", "mix.wav"], cwd=project)


def _stamp(p) -> list:
    """A file as it is now (path, size, time), so work made from it is known to be still good."""
    try:
        st = Path(p).stat()
        return [str(p), st.st_size, int(st.st_mtime)]
    except (OSError, TypeError):
        return [str(p), None]


def _sig(*parts) -> str:
    import hashlib

    return hashlib.sha1(json.dumps(parts, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _kept(out: Path, key: str) -> bool:
    """A clip (or the whole video) made before from exactly the same inputs: used again, not made twice."""
    try:
        return out.exists() and out.stat().st_size > 1000 and out.with_suffix(".key").read_text(encoding="utf-8") == key
    except OSError:
        return False


def _keep(out: Path, key: str) -> None:
    try:
        out.with_suffix(".key").write_text(key, encoding="utf-8")
    except OSError:
        pass


def preview_mix(project: Path, scenes: list[dict], music: Path | None, fx: dict, out: Path) -> Path:
    """The sound of the video as the render will make it (voice, the music at its level, the sounds, the air) for the
    owner to hear before the render: the opening 45 s and 40 s from the middle, as one mp3."""
    total = sum(sc["dur"] for sc in scenes)
    build_voice_track(scenes, project / "voice.wav")
    effects = [(sc["sfx"], sc.get("sfx_at", sc["start"] + 0.05), sc.get("sfx_vol", 0.5), sc.get("sfx_len", 3.5)) for sc in scenes if sc.get("sfx")]
    bed = next((sc["ambience"] for sc in scenes if sc.get("ambience")), None)
    holds = [(sc["start"], sc["start"] + sc["dur"]) for sc in scenes if sc.get("music_hold")]
    mix_audio(project, music, total, effects, bed, master=fx.get("voice_master", True), holds=holds, music_db=float(fx.get("music_db") or 0))
    a = min(45.0, total)
    mid = max(a, total / 2 - 20)
    b = max(0.0, min(40.0, total - mid))
    graph = f"[0:a]atrim=0:{a:.2f},asetpts=PTS-STARTPTS,afade=t=out:st={max(0.0, a - 0.6):.2f}:d=0.6[x]"
    if b > 3:
        graph += f";[0:a]atrim={mid:.2f}:{mid + b:.2f},asetpts=PTS-STARTPTS,afade=t=in:d=0.6[y];[x][y]concat=n=2:v=0:a=1[o]"
    else:
        graph = graph.replace("[x]", "[o]")
    run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(project / "mix.wav"), "-filter_complex", graph, "-map", "[o]", "-c:a", "libmp3lame", "-b:a", "128k", str(out)])
    return out


def held_runs(scenes: list[dict], layers_of: dict | None = None) -> dict[int, int]:
    """A picture held through a passage (reuse.plan_chapters: the scenes carry "hold"): each run of its plain scenes
    is made as one clip with one slow move, not a new move and a cross-fade into the same picture at every sentence.
    Returns {first scene of a run: its last scene} for the runs of two scenes or more; a scene with an AI clip, a
    graphic or a second picture is made by itself (and splits the run); a label or a card is laid on the run's clip at
    its own scene; no run is longer than HOLD_MAX."""
    layers_of = layers_of or {}

    def plain(i: int) -> bool:
        sc = scenes[i]
        # a date label or a card does not split the run: it is laid on the held clip at its own scene (owner,
        # 2026-12-20: RO #136 zoomed into the same picture again every few seconds)
        return sc.get("hold") is not None and not (sc.get("clip") or sc.get("graphic") or sc.get("image_b") or sc.get("puppet")
                                                   or sc.get("span") or sc.get("in_span") is not None)

    out: dict[int, int] = {}
    i = 0
    while i < len(scenes):
        j = i
        if plain(i):
            span = scenes[i]["dur"]
            while j + 1 < len(scenes) and plain(j + 1) and scenes[j + 1]["hold"] == scenes[i]["hold"] and span + scenes[j + 1]["dur"] <= HOLD_MAX:
                j += 1
                span += scenes[j]["dur"]
        if j > i:
            out[i] = j
        i = j + 1
    return out


def depth_plan(scenes: list[dict], run_end: dict[int, int], elsewhere: set[int], layers_of: dict, fade: float,
               fps: int) -> tuple[dict[int, int], dict[int, str]]:
    """The clips drawn with depth (2.5D) when the channel asks for it: ({scene: frames}, {scene: move}). A plain still
    scene, and - where depth helps most (owner, 2026-12-21: DE/PL/RO hold one picture for minutes) - each held run's
    one long clip, when no label, card or graphic is laid on it. `elsewhere`: scenes inside a run or a planned shot."""
    def bare(i: int) -> bool:
        sc = scenes[i]
        return not (sc.get("clip") or sc.get("graphic") or sc.get("mark") or layers_of.get(i) or sc.get("cards") or sc.get("image_b"))

    frames = {i: int(round((scenes[i]["dur"] + fade) * fps)) for i in range(len(scenes))
              if bare(i) and i not in elsewhere and i not in run_end}
    moves = {i: scenes[i].get("motion", "zoom_in") for i in frames}
    n = 0
    for i in sorted(run_end):
        if all(bare(k) for k in range(i, run_end[i] + 1)):
            frames[i] = int(round((sum(scenes[k]["dur"] for k in range(i, run_end[i] + 1)) + fade) * fps))
            moves[i] = HOLD_3D_MOVES[n % len(HOLD_3D_MOVES)]
            n += 1
    return frames, moves


def shots_of(scenes: list[dict]) -> dict[int, tuple[int, int]]:
    """The shots planned for a calm-paced video (script.plan_shots): {first scene: (last scene, scene whose picture is
    shown)}. A shot stops before any scene that does not say it belongs to it, so a stale plan never swallows a scene."""
    out: dict[int, tuple[int, int]] = {}
    for i, sc in enumerate(scenes):
        s = sc.get("span")
        if not isinstance(s, dict) or sc.get("in_span") is not None:
            continue
        b = i
        while b + 1 < len(scenes) and b + 1 <= int(s.get("to", i)) and scenes[b + 1].get("in_span") == i:
            b += 1
        show = int(s.get("show", i))
        out[i] = (b, show if i <= show <= b else i)
    return out


def video_key(project: Path, scenes: list[dict], width: int, height: int, subs: bool, music: Path | None, fx: dict | None = None) -> str:
    """What the whole video is made from (pictures, voices, sounds, subtitles, settings): the same key, the same video.
    final.key holds it next to final.mp4, whether the video was made here or on another machine (peerrender)."""
    fx = fx or {}
    fps = int(config.get("fps") or 30)
    fade = float(config.get("crossfade") or 0)
    if len(scenes) < 2 or not TRANSITIONS.get(fx.get("transition") or "mix"):
        fade = 0.0
    subs_file = project / "subs.ass"
    try:
        subs_text = subs_file.read_text(encoding="utf-8") if subs and subs_file.exists() else ""
    except OSError:
        subs_text = ""
    return _sig([{**sc, "_f": [_stamp(sc.get(k)) for k in ("image", "image_b", "audio", "clip", "sfx") if sc.get(k)]} for sc in scenes],
                _stamp(music) if music else None, subs, _sig(subs_text),
                {k: fx.get(k) for k in ("transition", "look", "motion_strength", "voice_master", "parallax", "language", "motion_graphics", "music_db")},
                _stamp(fx.get("watermark")) if fx.get("watermark") else None, width, height, fps, fade, config.get("crossfade"), encoder(),
                *([_gfx_rev()] if any(sc.get("graphic") or sc.get("cards") or sc.get("mark") for sc in scenes) else []),
                *(["host, no vignette"] if fx.get("puppet_files") else []))


def assemble(project: Path, scenes: list[dict], width: int, height: int, subs: bool, music: Path | None, log=print, tick=lambda f: None, fx: dict | None = None) -> Path:
    """scenes: [{image, audio, dur, voice_start, motion, clip?}] -> project/final.mp4

    fx: {"transition": mix|fade|slide|zoom|cut, "look": name in LOOKS, "motion_strength": subtle|normal|strong}
    """
    fx = fx or {}
    fps = int(config.get("fps") or 30)
    fade = float(config.get("crossfade") or 0)
    style = TRANSITIONS.get(fx.get("transition") or "mix")
    if len(scenes) < 2 or not style:  # "cut" (or an unknown style) means hard cuts
        fade = 0.0
    zoom = ZOOM.get(fx.get("motion_strength") or "normal", 0.14)
    clips_dir = project / "clips"
    clips_dir.mkdir(exist_ok=True)
    total = sum(sc["dur"] for sc in scenes)
    # a render stopped after the whole video was made (an update, a restart, the check cut short) is not done again:
    # the same pictures, voices, sounds, subtitles and settings give the same video
    final = project / "final.mp4"
    final_key = video_key(project, scenes, width, height, subs, music, fx)
    if _kept(final, final_key):
        log("Video đã dựng xong ở lần trước (cùng ảnh, giọng, âm thanh và phụ đề): dùng lại, không dựng lại.")
        tick(1.0)
        return final
    log(f"Dựng {len(scenes)} cảnh ({total:.0f} giây), bộ mã hoá {encoder()}...")

    def clip_key(i: int, sc: dict, frames: int, kind: str) -> str:
        return _sig(kind, _stamp(sc.get("image")), _stamp(sc.get("clip")) if sc.get("clip") else None, sc.get("motion"), sc.get("mark"), sc.get("cards"),
                    frames, width, height, fps, zoom, encoder(),
                    *([sc.get("tension"), _stamp(sc["image_b"]) if sc.get("image_b") else None, sc.get("route")] if sc.get("tension") or sc.get("image_b") or sc.get("route") else []),
                    *([sc.get("graphic")] if sc.get("graphic") else []),
                    *([sc.get("puppet"), sc.get("puppet_pose")] if sc.get("puppet") and fx.get("puppet_files") else []),
                    *([_gfx_rev()] if sc.get("graphic") or sc.get("cards") or sc.get("mark") else []))
    keys: dict[int, str] = {}
    # motion graphics (a channel setting, motion.py): the opening line, chapter cards, names, and the date / map cards,
    # each kind drawn in one go before the clips; a scene whose card did not come out gets the still one (or none)
    layers_of: dict[int, list[dict]] = {}
    if fx.get("motion_graphics"):
        from . import motion, overlays

        mjobs = []
        for i, sc in enumerate(scenes):
            for card in sc.get("cards") or []:
                mjobs.append({"scene": i, "kind": card["kind"], "vars": card.get("vars") or {}})
            m = sc.get("mark")
            if m:
                tile = None
                lat, lon = m.get("lat"), m.get("lon")
                if isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and -85 <= lat <= 85 and -180 <= lon <= 180:
                    try:
                        t_img = overlays._map_tile(float(lat), float(lon), 400, log)
                        if t_img is not None:
                            tile = clips_dir / f"{i:03d}_tile.png"
                            t_img.save(tile)
                    except Exception:  # noqa: BLE001 - the card goes without its map
                        tile = None
                mjobs.append({"scene": i, "kind": "mark", "vars": {"when": m.get("when"), "where": m.get("place")}, "tile": tile, "key": [lat, lon] if tile else None})
            r = sc.get("route")
            if r and not m:   # a journey drawn across a map: the stretch of the world that holds both places
                try:
                    bw, bh = motion.BOX["route"][2] * width * motion.ROUTE_MAP[0], motion.BOX["route"][3] * height * motion.ROUTE_MAP[1]
                    got = overlays.route_tile(tuple(r["a"]), tuple(r["b"]), int(bw), int(bh), log)
                    if got:
                        tile = clips_dir / f"{i:03d}_route.png"
                        got[0].save(tile)
                        mjobs.append({"scene": i, "kind": "route", "vars": {"from": r.get("from"), "to": r.get("to"), "a": list(got[1]), "b": list(got[2])},
                                      "tile": tile, "key": [r["a"], r["b"]]})
                except Exception:  # noqa: BLE001 - the scene goes without its map
                    pass
        if mjobs:
            layers_of = motion.make(mjobs, project / "motion", width, height, fx.get("language") or "en", log)

    def _host(i: int, sc: dict, out: Path, frames: int, span: list[dict] | None = None) -> None:
        """The channel's host over a picture scene he leads (puppet.host_scenes), laid on its finished clip."""
        if sc.get("puppet") and not sc.get("graphic") and fx.get("puppet_files"):
            from . import puppet

            puppet.dress(out, sc, i, not (i and scenes[i - 1].get("puppet")), fx["puppet_files"], width, height, fps, frames, log=log, span=span)

    def _make_clip(i: int, sc: dict, out: Path, frames: int, gi: int | None = None, span: list[dict] | None = None) -> None:
        _bare_clip(i, sc, out, frames, gi, span)
        _host(i, sc, out, frames, span)

    def _bare_clip(i: int, sc: dict, out: Path, frames: int, gi: int | None, span: list[dict] | None) -> None:
        if sc.get("clip"):
            ai_clip(Path(sc["clip"]), out, frames, width, height, fps)
            return
        if sc.get("graphic"):
            from . import motion

            host = bool(sc.get("puppet") and fx.get("puppet_files"))   # the channel's puppet host (puppet.py) stands in
            side = "r"
            if host:
                from . import puppet

                side = puppet.side_for(sc["graphic"], width, height)
            if motion.render_full_scene(sc["graphic"], project / "motion" / f"g{i if gi is None else gi:03d}", width, height, fps, frames,
                                        fx.get("language") or "en", out, log=log, room=host and side == "r"):
                if host:   # (a shot read over several lines: his beak follows each of their voices)
                    puppet.dress(out, sc, i, not (i and scenes[i - 1].get("puppet")), fx["puppet_files"], width, height, fps, frames,
                                 log=log, side=side, span=span)
                return
        ov = None
        layers = list(layers_of.get(i) or [])
        if sc.get("mark") and not any(ly["kind"] == "mark" for ly in layers):
            from . import overlays

            ov = overlays.draw(width, height, sc["mark"], fx.get("language") or "en", clips_dir / f"{i:03d}_mark.png", log)
            if ov and layers:
                layers.append({"kind": "still", "still": ov})
        z = zoom * TENSION_ZOOM.get(sc.get("tension") or "", 1.0)
        second = sc.get("image_b")
        if second and Path(second).exists() and frames >= SECOND_SHOT * fps and not layers and not ov:
            # the tensest scenes cut once to a second camera position in the same place (never under a card or a
            # label: the cut would take it away mid-word)
            fa = int(round(frames * 0.52))
            a, b = out.with_suffix(".a.mp4"), out.with_suffix(".b.mp4")
            try:
                scene_clip(Path(sc["image"]), a, fa, sc.get("motion", "zoom_in"), width, height, fps, z)
                scene_clip(Path(second), b, frames - fa, "zoom_in" if sc.get("motion") != "zoom_in" else "push_tr", width, height, fps, z)
                two_shots(a, b, out)
                return
            except Exception:  # noqa: BLE001 - made as one picture, as before
                pass
            finally:
                a.unlink(missing_ok=True)
                b.unlink(missing_ok=True)
        scene_clip(Path(sc["image"]), out, frames, sc.get("motion", "zoom_in"), width, height, fps, z, overlay=ov, layers=layers or None)

    run_end = held_runs(scenes, layers_of)   # a picture held through a passage: one clip for each run of its scenes
    in_run = {k for a_, b_ in run_end.items() for k in range(a_, b_ + 1)}
    # a calm-paced video's shots (script.plan_shots): one picture kept on screen while several lines are read
    shots = shots_of(scenes)
    in_shot = {k for a_, (b_, _s) in shots.items() for k in range(a_ + 1, b_ + 1)}
    clips: list[tuple] = []  # (path, duration, transition into the next clip)
    # 2.5D: the still scenes (not an AI clip, not one with a date / map label) drawn with depth when the channel asks for
    # it; whatever is not made that way is made plainly below
    made_3d: set[int] = set()
    if fx.get("parallax"):
        from . import parallax

        frames_of, motion_of = depth_plan(scenes, run_end, set(shots) | in_shot | in_run, layers_of, fade, fps)
        todo = sorted(frames_of)
        for i in todo:
            keys[i] = clip_key(i, {**scenes[i], "motion": motion_of[i]}, frames_of[i], "3d")
        made_3d = {i for i in todo if _kept(clips_dir / f"{i:03d}.mp4", keys[i])}   # made before, still good
        todo = [i for i in todo if i not in made_3d]
        for i in todo:
            (clips_dir / f"{i:03d}.key").unlink(missing_ok=True)
        items = [{"image": str(scenes[i]["image"]), "out": str(clips_dir / f"{i:03d}.mp4"), "frames": frames_of[i],
                  "motion": motion_of[i], "width": width, "height": height, "fps": fps} for i in todo]
        got = parallax.make(items, project / "depth", _venc(15), log, lambda n: tick(0.5 * n / max(1, len(scenes))))
        for k in got:
            made_3d.add(todo[k])
            _host(todo[k], scenes[todo[k]], clips_dir / f"{todo[k]:03d}.mp4", frames_of[todo[k]])
            _keep(clips_dir / f"{todo[k]:03d}.mp4", keys[todo[k]])
    reused = 0
    for i, sc in enumerate(scenes):
        if i in in_shot:
            continue   # in the clip of its shot
        if i in shots:
            last, show = shots[i]
            span = sum(scenes[k]["dur"] for k in range(i, last + 1))
            src = scenes[show]
            vis = {**sc, **{k: src.get(k) for k in ("image", "graphic", "motion", "tension", "image_b", "clip", "route", "puppet", "puppet_pose")}}
            out = clips_dir / f"{i:03d}.mp4"
            frames = int(round((span + fade) * fps))
            key = clip_key(i, vis, frames, f"shot{show}+" + ",".join(ly["kind"] for ly in layers_of.get(i) or []))
            if _kept(out, key):
                reused += 1
            else:
                out.with_suffix(".key").unlink(missing_ok=True)
                _make_clip(i, vis, out, frames, gi=show, span=scenes[i:last + 1])
                _keep(out, key)
            clips.append((f"clips/{out.name}", span, style[i % len(style)] if style else "fade"))
            tick(0.6 * (last + 1) / len(scenes))
            continue
        if i in in_run and i not in run_end:
            continue   # in the clip of its run
        if i in run_end:
            span = sum(scenes[k]["dur"] for k in range(i, run_end[i] + 1))
            out = clips_dir / f"{i:03d}.mp4"
            frames = int(round((span + fade) * fps))
            run_layers, at = [], 0.0   # the cards and date labels of the run's scenes, each at its scene
            for k in range(i, run_end[i] + 1):
                for ly in layers_of.get(k) or []:
                    run_layers.append({**ly, "at": at, "secs": scenes[k]["dur"]})
                if scenes[k].get("mark") and not any(ly["kind"] == "mark" for ly in layers_of.get(k) or []):
                    from . import overlays

                    ov = overlays.draw(width, height, scenes[k]["mark"], fx.get("language") or "en", clips_dir / f"{k:03d}_mark.png", log)
                    if ov:
                        run_layers.append({"kind": "still", "still": ov, "at": at, "secs": scenes[k]["dur"]})
                at += scenes[k]["dur"]
            key = clip_key(i, sc, frames, "hold+" + ",".join(f"{ly['kind']}@{ly['at']:.2f}" for ly in run_layers))
            if i in made_3d:
                pass   # drawn with depth above
            elif _kept(out, key):
                reused += 1
            else:
                out.with_suffix(".key").unlink(missing_ok=True)
                # one gentle move over the whole hold (a long hold moves no further than a scene's move)
                scene_clip(Path(sc["image"]), out, frames, "zoom_in" if (i // 7) % 2 == 0 else "zoom_out", width, height, fps, zoom * HOLD_ZOOM,
                           layers=run_layers or None)
                _keep(out, key)
            clips.append((f"clips/{out.name}", span, style[i % len(style)] if style else "fade"))
            tick(0.6 * (run_end[i] + 1) / len(scenes))
            continue
        out = clips_dir / f"{i:03d}.mp4"
        frames = int(round((sc["dur"] + fade) * fps))
        key = clip_key(i, sc, frames, ("clip" if sc.get("clip") else "still") + "+" + ",".join(ly["kind"] for ly in layers_of.get(i) or []))
        if i in made_3d:
            pass  # drawn with depth above
        elif _kept(out, key):
            reused += 1   # this scene's clip was made before from the same picture and move
        else:
            out.with_suffix(".key").unlink(missing_ok=True)   # a clip cut short is never taken for a finished one
            _make_clip(i, sc, out, frames)
            _keep(out, key)
        clips.append((f"clips/{out.name}", sc["dur"], style[i % len(style)] if style else "fade"))
        tick(0.6 * (i + 1) / len(scenes))
    # every picture as long as its words, or everything after it is ahead of the voice (JP #144, 2026-12-22)
    for path, secs, _style in clips:
        got, want = frames_in(project / path), int(round((secs + fade) * fps))
        if 0 <= got < want - 3:
            (project / path).with_suffix(".key").unlink(missing_ok=True)
            raise RuntimeError(f"Cảnh {Path(path).stem} dựng ra chỉ {got / fps:.1f} giây, đúng ra {want / fps:.1f} giây: dừng để hình không lệch lời.")
    if reused:
        log(f"Dùng lại {reused} cảnh đã dựng ở lần trước.")
    build_voice_track(scenes, project / "voice.wav")

    # Collapse into at most GROUP segments so one FFmpeg call never opens hundreds of inputs.
    while fade and len(clips) > GROUP:
        merged = []
        level = len(list(clips_dir.glob("seg*_000.mp4")))
        for g in range(math.ceil(len(clips) / GROUP)):
            part = clips[g * GROUP : (g + 1) * GROUP]
            name = f"clips/seg{level}_{g:03d}.mp4"
            _xfade(part, name, fade, project)
            merged.append((name, sum(c[1] for c in part), part[-1][2]))
        clips = merged
    tick(0.7)

    effects = [(sc["sfx"], sc.get("sfx_at", sc["start"] + 0.05), sc.get("sfx_vol", 0.5), sc.get("sfx_len", 3.5)) for sc in scenes if sc.get("sfx")]
    bed = next((sc["ambience"] for sc in scenes if sc.get("ambience")), None)
    try:
        holds = [(sc["start"], sc["start"] + sc["dur"]) for sc in scenes if sc.get("music_hold")]
        mix_audio(project, music, total, effects, bed, master=(fx or {}).get("voice_master", True), holds=holds, music_db=float((fx or {}).get("music_db") or 0))
    except Exception as e:  # noqa: BLE001
        if not effects and not bed:
            raise
        log(f"Một file tiếng động không đọc được ({str(e)[-160:]}): dựng không có tiếng động.")
        for path, *_ in effects:  # a generated effect that is broken is made again next time
            if Path(path).parent == project / "sfx":
                Path(path).unlink(missing_ok=True)
        mix_audio(project, music, total, master=(fx or {}).get("voice_master", True), music_db=float((fx or {}).get("music_db") or 0), holds=[(sc["start"], sc["start"] + sc["dur"]) for sc in scenes if sc.get("music_hold")])
    tick(0.75)

    look = LOOKS.get(fx.get("look") or "") or ""
    if fx.get("puppet_files"):   # the host stands in a corner: a vignette darkened him (#138, owner 2026-12-20)
        look = ",".join(f for f in look.split(",") if f and not f.startswith("vignette"))
    vf = ",".join(f for f in (look, "ass=subs.ass:fontsdir=../../fonts" if subs else "") if f) or "null"
    mark = Path(fx.get("watermark") or "") if fx.get("watermark") else None
    if mark and mark.is_file():
        # the channel's badge in the bottom-right corner (brand.py): top-left it covered the start of the date and
        # place card, which always stands there (RO #136, 2026-12-19); the subtitles keep clear of it (subtitles.py)
        shutil.copyfile(mark, project / "watermark.png")
        side = round(height * WATERMARK_SIDE)
        vf += (f"[pre];movie=watermark.png,scale=-1:{side},format=rgba,colorchannelmixer=aa=0.94[wm];"
               f"[pre][wm]overlay=W-w-{round(width * 0.022)}:" + (f"{round(height * 0.035)}" if fx.get("watermark_pos") == "tr" else f"H-h-{round(height * 0.035)}"))
    n = len(clips) if fade else 1
    extra = ["-i", "mix.wav"]
    final_args = ["-map", f"{n}:a", *_venc(18), "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart"]
    log("Ghép video, phụ đề và âm thanh...")
    final.with_suffix(".key").unlink(missing_ok=True)   # a video cut short while being written is never taken as done
    if fade:
        _xfade(clips, "final.mp4", fade, project, final_args=final_args, extra_inputs=extra, post_filter=vf)
    else:
        (project / "concat.txt").write_text("".join(f"file '{c[0]}'\n" for c in clips), encoding="utf-8")
        run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "concat.txt", *extra, "-filter_complex", f"[0:v]{vf}[vout]", "-map", "[vout]", *final_args, "final.mp4"], cwd=project)
    tick(1.0)
    out = project / "final.mp4"
    if not out.exists():
        raise ProcError("FFmpeg không tạo ra final.mp4")
    _keep(out, final_key)
    return out


def _gfx_rev() -> str:
    from . import motion

    return motion.code_rev()
