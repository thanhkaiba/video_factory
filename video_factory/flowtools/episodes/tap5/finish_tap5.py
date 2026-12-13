"""Tập 5's sound pass, after assemble_tap5.py: background music made on the 4090 (ACE-Step, the app's own music.plan by
chapter and tension, the storyboard's music prompt), the telephone rings the story needs (scenes 76, 109 into s110,
130: a two-gong rotary bell, made here), the music lowered under every spoken line, then the episode muxed again.
Also adds music.wav and rings.wav to the DaVinci timeline as their own tracks.
    python finish_tap5.py   (lease the 4090 first; its ComfyUI must be idle)"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("VF_DATA_DIR", "D:/VideoFactory/data")
sys.path.insert(0, "E:/Kaicode/video_factory/video_factory")
L = Path("D:/VideoFactory/flow_tap5"); OUT = L / "final"
SR = 48000
MUSIC_LEVEL = 0.16   # the music under everything (after its own loudness is evened)
DUCK = 0.45          # and this much of that while someone speaks


def wav_read(p: Path) -> np.ndarray:
    tmp = OUT / "_read.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(p), "-ac", "2", "-ar", str(SR), "-c:a", "pcm_s16le", str(tmp)], check=True)
    with wave.open(str(tmp)) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, 2).astype(np.float32) / 32768
    tmp.unlink()
    return a


def wav_write(p: Path, a: np.ndarray) -> None:
    with wave.open(str(p), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())


def music(tl: dict) -> Path:
    dst = OUT / "music.wav"
    if dst.exists():
        return dst
    from app import config, peerjob
    from app.pipeline import images, music as M
    sb = json.loads(Path("D:/VideoFactory/data/projects/47/storyboard.json").read_text(encoding="utf-8"))
    sc = sb["scenes"]
    pieces = tl["pieces"]
    stretches = M.plan([sc[p["scene"] - 1] for p in pieces], [{"start": p["start"], "dur": p["dur"]} for p in pieces], sb.get("music_mood") or "calm")
    print("nhạc theo chương:", [(m, round(s)) for m, s in stretches], flush=True)
    _get = config.get
    config.get = lambda k: M.SFT if k == "music_workflow" else _get(k)
    images._base = lambda: "http://100.98.156.11:8188"
    peerjob.target = lambda *a, **k: None
    mp3 = OUT / "music.mp3"
    M.generate(sb.get("music_prompt") or "", sb.get("music_mood") or "calm", tl["total"], mp3, seed=1991, stretches=stretches)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp3), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ac", "2", "-ar", str(SR), "-c:a", "pcm_s16le", str(dst)], check=True)
    return dst


def ring(seconds: float, loud: float = 1.0, room: float = 0.0) -> np.ndarray:
    """An old rotary telephone's bell: a hammer at ~20 Hz between two small gongs (inharmonic partials, quick decay),
    rung in bursts of 1.6 s with 2.4 s between."""
    n = int(seconds * SR); out = np.zeros(n, np.float32); t = np.arange(int(0.09 * SR)) / SR
    gongs = []
    for f0 in (1310.0, 1460.0):
        g = sum(a * np.sin(2 * np.pi * f0 * m * t) for m, a in ((1, 1.0), (2.76, 0.45), (5.4, 0.25), (8.9, 0.12)))
        gongs.append((g * np.exp(-t * 38)).astype(np.float32))
    rng = np.random.default_rng(7)
    cycle = 0.0
    while cycle < seconds:
        k = 0; s = cycle
        while s < min(cycle + 1.6, seconds):
            i = int(s * SR); g = gongs[k % 2] * (0.85 + 0.15 * rng.random())
            out[i:i + len(g)] += g[: max(0, n - i)]
            k += 1; s += 1 / 20.5
        cycle += 4.0
    if room:   # a little room: a few late echoes
        for d, a in ((0.031, 0.35), (0.057, 0.25), (0.089, 0.18), (0.143, 0.1)):
            j = int(d * SR); out[j:] += room * a * out[:-j]
    out *= loud / (np.abs(out).max() + 1e-9) * 0.5
    return np.stack([out, out], 1)


def main() -> None:
    tl = json.loads((OUT / "timeline.json").read_text(encoding="utf-8"))
    total = tl["total"]; n = int(total * SR) + 1
    pic = wav_read(OUT / "_picture.mp4")[:n]
    nar = wav_read(OUT / "Tap5_narration.wav")[:n]
    pic = np.pad(pic, ((0, n - len(pic)), (0, 0))); nar = np.pad(nar, ((0, n - len(nar)), (0, 0)))
    mus = wav_read(music(tl))
    if len(mus) < n - SR // 2:   # the episode grew (whole clips, owner 2026-12-13): the music made for the old length is
        fit = OUT / "_music_fit.wav"   # slowed a little to the new one, not left silent at the end
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(OUT / "music.wav"), "-af", f"atempo={len(mus) / n:.5f}", "-ac", "2", "-ar", str(SR),
                        "-c:a", "pcm_s16le", str(fit)], check=True)
        mus = wav_read(fit)
    mus = mus[:n]; mus = np.pad(mus, ((0, n - len(mus)), (0, 0)))
    # music lowered under every spoken line (narration and the characters'), eased in and out over 0.4 s
    talk = np.zeros(n, np.float32)
    for p in tl["pieces"]:
        for s in p["subs"]:
            a, b = int(s["at"] * SR), int((s["at"] + s["dur"]) * SR)
            talk[a:b] = 1
    k = int(0.4 * SR); env = np.convolve(talk, np.ones(k, np.float32) / k, mode="same")
    gain = MUSIC_LEVEL * (1 - (1 - DUCK) * np.clip(env, 0, 1))
    fade = np.minimum(1, np.minimum(np.arange(n) / (2 * SR), (n - np.arange(n)) / (4 * SR)))   # in over 2 s, out over 4 s
    mus = mus * (gain * fade)[:, None]
    # the rings
    rings = np.zeros((n, 2), np.float32)
    at = {p["id"]: p for p in tl["pieces"]}
    for pid, off, secs, loud, room in (("s076", 0.05, 1.9, 0.9, 0.0), ("s109", 1.3, 4.6, 0.9, 0.0), ("s130", 0.05, 3.4, 1.0, 0.6)):
        if pid in at:
            r = ring(secs, loud, room); s = int((at[pid]["start"] + off) * SR)
            rings[s:s + len(r)] += r[: n - s]
    wav_write(OUT / "music_ducked.wav", mus); wav_write(OUT / "rings.wav", rings)
    mix = pic + nar + mus + rings
    wav_write(OUT / "_mix.wav", mix)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(OUT / "_picture.mp4"), "-i", str(OUT / "_mix.wav"), "-filter_complex",
                    "[1:a]aformat=sample_fmts=fltp:channel_layouts=stereo,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo[a]", "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-shortest", str(OUT / "Tap5_RomVang.mp4")], check=True)
    # DaVinci: the ducked music and the rings as two more tracks under the first piece
    x = (OUT / "Tap5_RomVang.fcpxml").read_text(encoding="utf-8")
    if "music_ducked" not in x:
        d = f"{round(total * 24)}/24s"
        assets = "".join(f'<asset id="{i}" name="{f.stem}" src="{f.resolve().as_uri()}" start="0s" duration="{d}" hasAudio="1" audioSources="1" audioChannels="2" audioRate="48000"/>\n'
                         for i, f in (("mx", OUT / "music_ducked.wav"), ("rg", OUT / "rings.wav")))
        x = x.replace("</resources>", assets + "</resources>", 1)
        first = x.index("<asset-clip ref=\"v0\""); close = x.index(">", first) + 1
        x = x[:close] + f'<asset-clip ref="mx" lane="-2" offset="0s" name="music" duration="{d}" start="0s" role="music"/><asset-clip ref="rg" lane="-3" offset="0s" name="rings" duration="{d}" start="0s" role="effects"/>' + x[close:]
        (OUT / "Tap5_RomVang.fcpxml").write_text(x, encoding="utf-8")
    print("XONG", OUT / "Tap5_RomVang.mp4", flush=True)


if __name__ == "__main__":
    main()
