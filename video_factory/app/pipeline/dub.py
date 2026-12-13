"""Dubbing for Vietsub channels: the translated lines SPOKEN over the video, each in its own time.

The recipe follows pyVideoTrans and VideoLingo (researched 2026-12-13):
  - each line may use its own time and the silence after it, up to the next line's start;
  - the translation is asked to fit that time (DUB_CPS characters a second, vietsub.translate's budget);
  - a line still too long is spoken faster, at most MAX_SPEED (beyond ~1.35x it sounds rushed);
  - a line too long even then is shortened by the AI once and spoken again; never cut off silently.
The original sound under it: its speech taken out and the music kept (audio-separator, a UVR MDX-Net model on the
CPU), or turned down, or off (channel setting source_audio).
"""
from __future__ import annotations

import json
import subprocess
import wave
from pathlib import Path

import numpy as np

from .. import config, llm
from ..proc import run
from . import vietsub

RATE = 48000
MAX_SPEED = 1.35
GAP = 0.06          # the least silence between two spoken lines
MODEL = "UVR-MDX-NET-Inst_HQ_3.onnx"
LEVEL = {"separate": 0.9, "duck": 0.16}   # the original sound's level under the voice


def _ff() -> str:
    return config.find_tool("ffmpeg")


def _decode(src: Path, speed: float = 1.0) -> np.ndarray:
    """A spoken line as float mono samples at RATE, its leading and trailing silence trimmed, sped up by `speed`."""
    trim = "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse"
    chain = trim + (f",atempo={speed:.4f}" if speed > 1.001 else "")
    p = subprocess.run([_ff(), "-v", "error", "-i", str(src), "-af", chain, "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"],
                       stdin=subprocess.DEVNULL, capture_output=True)
    if p.returncode != 0:
        raise vietsub.VietsubError("Không đọc được câu lồng tiếng: " + p.stderr.decode("utf-8", "replace")[-200:])
    return np.frombuffer(p.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def plan(segments: list[dict], durs: dict[int, float], total: float) -> tuple[list[tuple[int, float, float]], list[int]]:
    """Where each spoken line goes: [(i, start, speed)], and the lines that do not fit even at MAX_SPEED (to shorten).
    A line starts with its subtitle, or just after the line before it ends when that one ran over."""
    placed, over, prev_end = [], [], -1.0
    for k, seg in enumerate(segments):
        if k not in durs:
            continue
        limit = float(segments[k + 1]["start"]) if k + 1 < len(segments) else max(total, float(seg["end"]))
        t = max(float(seg["start"]), prev_end + GAP)
        avail = max(0.3, limit - t)
        d = durs[k]
        speed = 1.0 if d <= avail else min(MAX_SPEED, d / avail)
        if d / speed > avail + 0.25:
            over.append(k)
        placed.append((k, round(t, 3), round(speed, 4)))
        prev_end = t + d / speed
    return placed, over


def _speak(lines: dict[int, str], cfg: dict, work: Path, tick=lambda n: None) -> dict[int, Path]:
    """Each line read by the Edge voice. Its Vietnamese voices drop a connection now and then (2026-12-13: 1 line in 7):
    the lines it missed are asked again in later rounds, a little apart."""
    import time

    rate = int(cfg.get("dub_rate") or 0)
    files: dict[int, Path] = {}
    todo = dict(lines)
    for round_ in range(4):
        res = vietsub._worker({"mode": "tts", "lines": [{"i": i, "text": t} for i, t in todo.items()], "voice": cfg.get("dub_voice") or "vi-VN-HoaiMyNeural",
                               "rate": f"{rate:+d}%", "out_dir": str(work)}, work, tick if round_ == 0 else (lambda n: None))
        files.update({int(i): Path(f) for i, f in res["files"].items()})
        todo = {i: t for i, t in lines.items() if i not in files}
        if not todo:
            return files
        time.sleep(5 * (round_ + 1))
    raise vietsub.VietsubError(f"Dịch vụ giọng Edge không đọc được {len(todo)} câu sau 4 lượt (mạng hoặc dịch vụ chập chờn). Bấm Thử lại.")


SHORTEN_SCHEMA = vietsub.TRANSLATE_SCHEMA


def _shorten(lines: dict[int, str], room: dict[int, float], lang: str) -> dict[int, str]:
    name = vietsub.TARGETS[lang][1]
    listing = "\n".join(f"{i} [max {max(6, int(room[i] * vietsub.DUB_CPS * MAX_SPEED * 0.92))} chars] {t}" for i, t in lines.items())
    res = llm.ask(f"You shorten {name} voice-over lines that are too long to be spoken in their time. Keep the meaning and the "
                  "speaker's tone, natural spoken language; stay within each line's character limit. Return one item per line with the same `i`.",
                  listing, SHORTEN_SCHEMA, max_tokens=8000)
    out = dict(lines)
    for item in res.get("lines") or []:
        try:
            i = int(item["i"])
        except (KeyError, TypeError, ValueError):
            continue
        if i in out and str(item.get("t") or "").strip():
            out[i] = str(item["t"]).strip()
    return out


def background(src: Path, mode: str, work: Path, tick=lambda n: None) -> Path | None:
    """The original sound to keep under the voice: without its speech ("separate"), as it is ("duck"), or none."""
    if mode == "mute":
        return None
    wav = work / "orig.wav"
    if not wav.exists():
        run([_ff(), "-y", "-v", "error", "-i", str(src), "-vn", "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", str(wav)])
    if mode != "separate":
        return wav
    out = work / "background.wav"
    if not out.exists():
        res = vietsub._worker({"mode": "separate", "audio": str(wav), "out_dir": str(work / "sep"), "model": MODEL,
                               "models": str(config.TOOLS / "engines" / vietsub.ENGINE / "models" / "separator")}, work, tick)
        Path(res["background"]).replace(out)
    return out


def _write(samples: np.ndarray, path: Path) -> None:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())


def build(project: Path, src: Path, segments: list[dict], lines: list[str], cfg: dict, total: float, log=print, tick=lambda f: None) -> tuple[Path, list[str]]:
    """The dub mix for the whole video (wav, at the channel's loudness) and the lines as finally spoken (some shortened)."""
    from .tlrender import loudness

    work = project / "dub"
    work.mkdir(exist_ok=True)
    lang = vietsub.target(cfg)
    text = {k: t.strip() for k, t in enumerate(lines) if t and t.strip()}
    log(f"Đọc lồng tiếng {len(text)} câu ({cfg.get('dub_voice') or 'vi-VN-HoaiMyNeural'})...")
    files = _speak(text, cfg, work / "lines", lambda n: tick(0.45 * n / 100))
    durs = {k: len(_decode(f)) / RATE for k, f in files.items()}
    placed, over = plan(segments, durs, total)
    if over:   # once: the AI says these shorter, and they are spoken again
        log(f"{len(over)} câu dài quá thời gian của nó: AI rút gọn rồi đọc lại.")
        room = {}
        for k in over:
            limit = float(segments[k + 1]["start"]) if k + 1 < len(segments) else total
            room[k] = max(0.5, limit - float(segments[k]["start"]))
        short = _shorten({k: text[k] for k in over}, room, lang)
        text.update(short)
        files.update(_speak({k: short[k] for k in over}, cfg, work / "lines2"))
        durs.update({k: len(_decode(files[k])) / RATE for k in over})
        placed, over = plan(segments, durs, total)
        if over:
            log(f"Còn {len(over)} câu đọc lấn sang câu sau một chút.")
    tick(0.6)
    voice = np.zeros(int((total + 2) * RATE), dtype=np.float32)
    for k, t, speed in placed:
        s = _decode(files[k], speed)
        a = int(t * RATE)
        if a + len(s) > len(voice):
            voice = np.concatenate([voice, np.zeros(a + len(s) - len(voice), dtype=np.float32)])
        voice[a:a + len(s)] += s
    voice = voice[: int(total * RATE)] if len(voice) > total * RATE else voice
    _write(voice, work / "voice.wav")
    mode = cfg.get("source_audio") or "separate"
    if mode == "separate":
        log("Tách giọng nói gốc, giữ nhạc nền và tiếng động (chạy trên CPU, vài phút)...")
    bg = background(src, mode, work, lambda n: tick(0.6 + 0.3 * n / 100))
    mix = work / "mix.wav"
    if bg:
        run([_ff(), "-y", "-v", "error", "-i", str(work / "voice.wav"), "-i", str(bg), "-filter_complex",
             f"[1:a]aresample={RATE},volume={LEVEL.get(mode, 0.9)}[b];[0:a]aresample={RATE}[v];[v][b]amix=inputs=2:duration=longest:normalize=0[a]",
             "-map", "[a]", "-t", f"{total:.3f}", "-ac", "2", "-c:a", "pcm_s16le", str(mix)])
    else:
        run([_ff(), "-y", "-v", "error", "-i", str(work / "voice.wav"), "-t", f"{total:.3f}", "-ac", "2", "-ar", str(RATE), "-c:a", "pcm_s16le", str(mix)])
    out = work / "dub.wav"
    loudness(mix, out, -14.0)
    tick(1.0)
    (work / "spoken.json").write_text(json.dumps([text.get(k, "") for k in range(len(lines))], ensure_ascii=False), encoding="utf-8")
    return out, [text.get(k, lines[k] if k < len(lines) else "") for k in range(len(lines))]
