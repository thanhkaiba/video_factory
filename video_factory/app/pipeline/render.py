"""FFmpeg assembly: Ken Burns clips, crossfades, burned subtitles, music ducking, loudness."""
from __future__ import annotations

import json
import math
import random
import subprocess
import wave
from pathlib import Path

from .. import config
from ..proc import ProcError, run

ZOOM = 0.14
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


def _motion(kind: str, n: int) -> tuple[str, str, str]:
    p = f"(on/{max(1, n - 1)})"
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    z_fixed = str(1 + ZOOM)
    table = {
        "zoom_in": (f"1+{ZOOM}*{p}", cx, cy),
        "zoom_out": (f"{1 + ZOOM}-{ZOOM}*{p}", cx, cy),
        "pan_left": (z_fixed, f"(iw-iw/zoom)*(1-{p})", cy),
        "pan_right": (z_fixed, f"(iw-iw/zoom)*{p}", cy),
        "pan_up": (z_fixed, cx, f"(ih-ih/zoom)*(1-{p})"),
        "pan_down": (z_fixed, cx, f"(ih-ih/zoom)*{p}"),
    }
    return table.get(kind, table["zoom_in"])


def scene_clip(image: Path, out: Path, frames: int, motion: str, width: int, height: int, fps: int) -> None:
    z, x, y = _motion(motion, frames)
    # Rendering the zoom on a 2x canvas removes the visible stepping of zoompan.
    vf = (
        f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase,crop={width * 2}:{height * 2},"
        f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={width}x{height}:fps={fps},setsar=1"
    )
    run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(image), "-vf", vf, "-frames:v", str(frames), *_venc(15), "-an", str(out)])


def build_voice_track(scenes: list[dict], out: Path, rate: int = 48000) -> None:
    """Concatenate scene wavs (48 kHz mono s16), padding each to its scene length."""
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        for sc in scenes:
            total = int(round(sc["dur"] * rate))
            lead = int(round(sc["voice_start"] * rate))
            with wave.open(str(sc["audio"]), "rb") as r:
                data = r.readframes(r.getnframes())
            n = min(len(data) // 2, total - lead)
            w.writeframes(b"\x00\x00" * lead + data[: n * 2] + b"\x00\x00" * (total - lead - n))


def _xfade(inputs: list[tuple[str, float]], out: str, fade: float, cwd: Path, final_args: list[str] | None = None, extra_inputs: list[str] | None = None, post_filter: str = "", audio_filter: str = "") -> None:
    """Crossfade clips. Every input is `dur + fade` long; the result is sum(dur) + fade long."""
    cmd = [config.find_tool("ffmpeg"), "-y", "-v", "error"]
    for path, _ in inputs:
        cmd += ["-i", path]
    cmd += extra_inputs or []
    parts, last, offset = [], "[0:v]", 0.0
    for i in range(1, len(inputs)):
        offset += inputs[i - 1][1]
        parts.append(f"{last}[{i}:v]xfade=transition=fade:duration={fade}:offset={offset:.4f}[x{i}]")
        last = f"[x{i}]"
    parts.append(f"{last}{post_filter or 'null'}[vout]")
    if audio_filter:
        parts.append(audio_filter)
    cmd += ["-filter_complex", ";".join(parts), "-map", "[vout]"]
    cmd += final_args if final_args is not None else [*_venc(14), "-an"]
    run(cmd + [out], cwd=cwd)


def pick_music(mood: str, seed: int) -> Path | None:
    exts = {".mp3", ".wav", ".m4a", ".ogg", ".flac"}
    pool = [p for p in (config.MUSIC / mood).glob("*") if p.suffix.lower() in exts] if mood and (config.MUSIC / mood).is_dir() else []
    if not pool:
        pool = [p for p in config.MUSIC.rglob("*") if p.suffix.lower() in exts]
    return random.Random(seed).choice(sorted(pool)) if pool else None


def mix_audio(project: Path, music: Path | None, total: float) -> None:
    """voice.wav (+ ducked music) -> mix.wav at -14 LUFS, measured first then corrected (two-pass loudnorm)."""
    ff = config.find_tool("ffmpeg")
    inputs = ["-i", "voice.wav"]
    if music:
        vol = float(config.get("music_volume") or 0.12)
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        graph = (
            "[0:a]asplit=2[v1][v2];"
            f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={vol},afade=t=in:d=2,afade=t=out:st={max(0, total - 3):.2f}:d=3[m];"
            "[m][v1]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[md];"
            "[v2][md]amix=inputs=2:duration=first:normalize=0[pre]"
        )
    else:
        graph = "[0:a]anull[pre]"
    target = "I=-14:TP=-1.5:LRA=11"
    p = subprocess.run([ff, "-hide_banner", "-nostats", *inputs, "-filter_complex", f"{graph};[pre]loudnorm={target}:print_format=json[o]", "-map", "[o]", "-t", f"{total:.3f}", "-f", "null", "-"], cwd=project, capture_output=True, text=True, encoding="utf-8", errors="replace")
    norm = f"loudnorm={target}"
    try:
        m = json.loads(p.stderr[p.stderr.rindex("{") : p.stderr.rindex("}") + 1])
        if all(math.isfinite(float(m[k])) for k in ("input_i", "input_tp", "input_lra", "input_thresh")):
            norm += f":measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
    except (ValueError, KeyError):
        pass  # fall back to single-pass normalisation
    run([ff, "-y", "-v", "error", *inputs, "-filter_complex", f"{graph};[pre]{norm},aresample=48000[o]", "-map", "[o]", "-t", f"{total:.3f}", "-c:a", "pcm_s16le", "mix.wav"], cwd=project)


def assemble(project: Path, scenes: list[dict], width: int, height: int, subs: bool, music: Path | None, log=print, tick=lambda f: None) -> Path:
    """scenes: [{image, audio, dur, voice_start, motion}] -> project/final.mp4"""
    fps = int(config.get("fps") or 30)
    fade = float(config.get("crossfade") or 0)
    if len(scenes) < 2:
        fade = 0.0
    clips_dir = project / "clips"
    clips_dir.mkdir(exist_ok=True)
    total = sum(sc["dur"] for sc in scenes)
    log(f"Dựng {len(scenes)} cảnh ({total:.0f} giây), bộ mã hoá {encoder()}...")

    clips: list[tuple[str, float]] = []
    for i, sc in enumerate(scenes):
        out = clips_dir / f"{i:03d}.mp4"
        frames = int(round((sc["dur"] + fade) * fps))
        scene_clip(Path(sc["image"]), out, frames, sc.get("motion", "zoom_in"), width, height, fps)
        clips.append((f"clips/{out.name}", sc["dur"]))
        tick(0.6 * (i + 1) / len(scenes))

    build_voice_track(scenes, project / "voice.wav")

    # Collapse into at most GROUP segments so one FFmpeg call never opens hundreds of inputs.
    while fade and len(clips) > GROUP:
        merged = []
        level = len(list(clips_dir.glob("seg*_000.mp4")))
        for g in range(math.ceil(len(clips) / GROUP)):
            part = clips[g * GROUP : (g + 1) * GROUP]
            name = f"clips/seg{level}_{g:03d}.mp4"
            _xfade(part, name, fade, project)
            merged.append((name, sum(d for _, d in part)))
        clips = merged
    tick(0.7)

    mix_audio(project, music, total)
    tick(0.75)

    vf = "ass=subs.ass:fontsdir=../../fonts" if subs else "null"
    n = len(clips) if fade else 1
    extra = ["-i", "mix.wav"]
    final_args = ["-map", f"{n}:a", *_venc(18), "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart"]
    log("Ghép video, phụ đề và âm thanh...")
    if fade:
        _xfade(clips, "final.mp4", fade, project, final_args=final_args, extra_inputs=extra, post_filter=vf)
    else:
        (project / "concat.txt").write_text("".join(f"file '{p}'\n" for p, _ in clips), encoding="utf-8")
        run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "concat.txt", *extra, "-filter_complex", f"[0:v]{vf}[vout]", "-map", "[vout]", *final_args, "final.mp4"], cwd=project)
    tick(1.0)
    out = project / "final.mp4"
    if not out.exists():
        raise ProcError("FFmpeg không tạo ra final.mp4")
    return out
