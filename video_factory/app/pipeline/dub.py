"""Dubbing for Vietsub channels: the translated lines SPOKEN over the video, each in its own time.

The recipe follows pyVideoTrans and VideoLingo (researched 2026-12-13):
  - each line may use its own time and the silence after it, up to the next line's start;
  - the translation is asked to fit that time (DUB_CPS characters a second, vietsub.translate's budget);
  - a line still too long is spoken faster, at most MAX_SPEED (beyond ~1.35x it sounds rushed);
  - a line too long even then is shortened by the AI once and spoken again; never cut off silently.
The original sound under it: its speech taken out and the music kept (audio-separator, a UVR MDX-Net model on the
CPU), or only its speech kept, quiet, with the music taken out (no copyrighted music under a film; the owner,
2026-12-14), or turned down, or off (channel setting source_audio).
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
LEVEL = {"separate": 0.9, "speech": 0.1, "duck": 0.1, "check": 0.1}   # the original sound's level under the voice (duck 0.16 was
# still too loud under a film's dub, the owner 2026-12-14)
STEM = {"separate": ("Instrumental", "background.wav"), "speech": ("Vocals", "speech.wav")}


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


def _each(jobs: list[tuple[Path, float]]):
    """_decode() of many lines, several at a time, in their order. One after the other a film of 1,435 lines spent over
    half an hour here (#145, 2026-12-22): starting FFmpeg costs a second a line, and every line is read twice."""
    import os
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max(4, min(12, (os.cpu_count() or 8) - 2))) as pool:
        for k in range(0, len(jobs), 200):   # (a part at a time: an hour of speech is not held in memory twice)
            yield from pool.map(lambda j: _decode(*j), jobs[k:k + 200])


def _durations(files: dict[int, Path]) -> dict[int, float]:
    return {k: len(s) / RATE for k, s in zip(files, _each([(f, 1.0) for f in files.values()]))}


def plan(segments: list[dict], durs: dict[int, float], total: float, base: float = 1.0) -> tuple[list[tuple[int, float, float]], list[int]]:
    """Where each spoken line goes: [(i, start, speed)], and the lines that do not fit even at MAX_SPEED (to shorten).
    A line starts with its subtitle, or just after the line before it ends when that one ran over. `base`: every line
    read at least this much faster (the channel's dub_rate, for a voice that cannot be asked to read faster itself)."""
    placed, over, prev_end = [], [], -1.0
    for k, seg in enumerate(segments):
        if k not in durs:
            continue
        nxt = next((j for j in range(k + 1, len(segments)) if j in durs), None)   # (a sentence over several lines: all their time)
        limit = float(segments[nxt]["start"]) if nxt is not None else max(total, float(seg["end"]))
        t = max(float(seg["start"]), prev_end + GAP)
        avail = max(0.3, limit - t)
        d = durs[k]
        speed = base if d / base <= avail else max(base, min(MAX_SPEED, d / avail))
        if d / speed > avail + 0.25:
            over.append(k)
        placed.append((k, round(t, 3), round(speed, 4)))
        prev_end = t + d / speed
    return placed, over


VIENEU = "vieneu/"   # dub_voice "vieneu/<preset>": read on this machine by VieNeu-TTS (the owner's pick, 2026-12-14)


def voice_name(cfg: dict) -> str:
    v = cfg.get("dub_voice") or "vi-VN-HoaiMyNeural"
    return v[len(VIENEU):] + " (VieNeu)" if v.startswith(VIENEU) else v


def _speak(lines: dict[int, str], cfg: dict, work: Path, tick=lambda n: None, log=print) -> dict[int, Path]:
    if (cfg.get("dub_voice") or "").startswith(VIENEU):
        return _speak_vieneu(lines, cfg, work, tick, log)
    return _speak_edge(lines, cfg, work, tick)


def _peer_box(kind: str, log=print):
    """The client for the machine the video's voice step runs on, when it is another of the owner's machines that runs
    `kind` (app/peerjob.py: separate, vieneu); None: done here. A chosen machine without that engine is said, and the
    work is done here (the owner, 2026-12-21: the dub of a Vietsub film on the 4090)."""
    from .. import peerjob

    if config.rented():
        return None
    name = peerjob.target()
    if name is None:
        return None
    try:
        p = peerjob.find(name, kind)
        if not peerjob._runs(p, kind):
            log(f"Máy {p['name']} chưa cài {'bộ tách nhạc' if kind == 'separate' else 'VieNeu-TTS'}: làm trên máy này.")
            return None
        return peerjob.box(p["name"], kind)
    except peerjob.PeerError as e:
        raise vietsub.VietsubError(f"Lồng tiếng trên máy {'phụ' if name == '*' else name}: {e}") from e


def _progress(tick):
    seen = {"n": -1}

    def on(j: dict) -> None:
        n = int(j.get("done") or 0)
        if n != seen["n"]:
            seen["n"] = n
            tick(n)
    return on


def _vieneu_on(box, items: list[tuple[str, Path]], voice: str, tick) -> None:
    """VieNeu on that machine: each line's wav lands where it would have been read here."""
    from .. import gpu_remote

    names = {f"line_{k:04d}.wav": out for k, (_, out) in enumerate(items)}
    spec = {"voice": voice, "items": [{"name": n, "text": t} for n, (t, _) in zip(names, items)], "ref": None}
    try:
        jid = box.submit("vieneu", spec)
        j = box.wait(jid, on_progress=_progress(tick), timeout=3 * 3600)
        for n in j.get("files") or list(names):
            if n in names:
                box.fetch(jid, n, names[n])
        box.drop(jid)
    except gpu_remote.GpuError as e:
        raise vietsub.VietsubError(f"VieNeu-TTS trên máy {getattr(box, 'peer', '')}: {e}") from e


def _separate(wav: Path, work: Path, stem: str, out_dir: str, tick, log=print) -> dict:
    """The film's sound split by audio-separator: {"background"[, "vocals"]} wav paths, on the machine the video's
    voice step runs on (app/peerjob.py "separate"), else here on the CPU."""
    box = _peer_box("separate", log)
    if box is None:
        return vietsub._worker({"mode": "separate", "audio": str(wav), "out_dir": str(work / out_dir), "model": MODEL, "stem": stem,
                                "models": str(config.TOOLS / "engines" / vietsub.ENGINE / "models" / "separator")}, work, tick)
    from .. import gpu_remote

    log(f"Tách giọng nói và nhạc trên máy {box.peer}...")
    dest = work / out_dir
    dest.mkdir(parents=True, exist_ok=True)
    sent = work / "orig_send.flac"   # FLAC both ways: half a wav's size over the tailnet
    if not sent.exists():
        run([_ff(), "-y", "-v", "error", "-i", str(wav), "-c:a", "flac", str(sent)])
    got = {}
    try:
        jid = box.submit("separate", {"audio": box.blob(sent), "stem": stem, "model": MODEL})
        box.wait(jid, on_progress=_progress(tick), timeout=3 * 3600)
        for key in ("background", "vocals") if stem == "both" else ("background",):
            flac = box.fetch(jid, f"{key}.flac", dest / f"{key}.flac")
            run([_ff(), "-y", "-v", "error", "-i", str(flac), "-c:a", "pcm_s16le", str(dest / f"{key}.wav")])
            flac.unlink(missing_ok=True)
            got[key] = str(dest / f"{key}.wav")
        box.drop(jid)
    except gpu_remote.GpuError as e:
        raise vietsub.VietsubError(f"Tách nhạc trên máy {box.peer}: {e}") from e
    return got


def _speak_vieneu(lines: dict[int, str], cfg: dict, work: Path, tick=lambda n: None, log=print) -> dict[int, Path]:
    """Each line read by VieNeu-TTS on this machine's CPU (no network: Edge cut 7 calls in 12 on 2026-12-14, and a
    99-line dub took it over 20 minutes where VieNeu takes 75 s). A line read before with the same text and voice is kept."""
    from . import tts

    voice = cfg["dub_voice"][len(VIENEU):]
    work.mkdir(parents=True, exist_ok=True)
    stamp = work / "texts_vieneu.json"
    try:
        old = json.loads(stamp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    files = {i: work / f"line_{i:04d}.wav" for i in lines}
    todo = [i for i, t in lines.items() if not (files[i].exists() and files[i].stat().st_size > 0 and old.get(str(i)) == [voice, t])]
    if todo:
        box = _peer_box("vieneu", log)
        if box is not None:
            _vieneu_on(box, [(lines[i], files[i]) for i in todo], voice, lambda n: tick(int(100 * n / len(todo))))
        else:
            tts._vieneu_synth([(lines[i], files[i]) for i in todo], {"tts_voice": voice}, lambda n: tick(int(100 * n / len(todo))))
        old.update({str(i): [voice, lines[i]] for i in todo})
        stamp.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    missing = [i for i in lines if not (files[i].exists() and files[i].stat().st_size > 0)]
    if missing:
        raise vietsub.VietsubError(f"VieNeu-TTS không đọc được {len(missing)} câu. Bấm Thử lại.")
    return files


def _speak_edge(lines: dict[int, str], cfg: dict, work: Path, tick=lambda n: None) -> dict[int, Path]:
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
                  "speaker's tone, natural spoken language; stay within each line's character limit. Every word written the way it is said (no shortened forms read out as letters: 'hệ điều hành', never 'HĐH'). Return one item per line with the same `i`.",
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


def level(cfg: dict, mode: str) -> float:
    """How loud the original sound sits under the voice: the channel's own source_volume (%), else the mode's level.
    With the original sound off ("mute"), how loud the library music bed sits: music_bed_volume (%)."""
    if mode == "mute":
        try:
            return round(max(1.0, float(cfg.get("music_bed_volume") or 12)) / 100, 4)
        except (TypeError, ValueError):
            return 0.12
    try:
        own = float(cfg.get("source_volume") or 0)
    except (TypeError, ValueError):
        own = 0
    return round(own / 100, 4) if own > 0 else LEVEL.get(mode, 0.9)


def background(src: Path, mode: str, work: Path, tick=lambda n: None, cfg: dict | None = None, log=print) -> Path | None:
    """The original sound to keep under the voice: without its speech ("separate"), only its speech ("speech": the
    music, often someone else's, taken out), with only its copyrighted music taken out ("check", musiccheck.py), as
    it is ("duck"), or none."""
    if mode == "mute":
        return _library_bed(src, work, cfg or {}, log) if (cfg or {}).get("music_bed") else None
    wav = work / "orig.wav"
    if not wav.exists():
        run([_ff(), "-y", "-v", "error", "-i", str(src), "-vn", "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", str(wav)])
    if mode == "check":
        return _checked(wav, work, tick, cfg or {}, log)
    if mode not in STEM:
        return wav
    stem, name = STEM[mode]
    out = work / name
    if not out.exists():
        res = _separate(wav, work, stem, f"sep_{stem.lower()}", tick, log)
        Path(res["background"]).replace(out)
    return out


def _library_bed(src: Path, work: Path, cfg: dict, log) -> Path | None:
    """With the original sound off, a royalty-free track from data/music/<music_bed> (e.g. YouTube Audio Library,
    no attribution) under the voice, looped to the video's length and faded in and out. YouTube's Content ID found
    the Douyin song at 5% under Tủ Đồ Xinh's #82 dub and blocked the video everywhere (2026-12-15); AudD had missed it."""
    from . import music

    mood = str(cfg.get("music_bed") or "")
    track = music.from_library(mood, seed=sum(map(ord, str(work.parent.name))))
    if not track:
        log(f"Thư viện nhạc (data/music/{mood}) trống: video chỉ có giọng lồng, không có nhạc nền.")
        return None
    dur = vietsub.probe(src)[2]
    out = work / "bed.wav"
    run([_ff(), "-y", "-v", "error", "-stream_loop", "-1", "-i", str(track), "-t", f"{dur:.3f}", "-af",
         f"afade=t=in:d=1.5,afade=t=out:st={max(0.0, dur - 2.5):.3f}:d=2.5", "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", str(out)])
    log(f"Nhạc nền miễn phí bản quyền: {track.stem}.")
    return out


def _checked(wav: Path, work: Path, tick, cfg: dict, log) -> Path:
    """The original sound with the music muted (or replaced, channel setting music_claim) where it is a known
    recording; the speech and every other stretch of music kept."""
    from . import musiccheck

    fix = "replace" if cfg.get("music_claim") == "replace" else "mute"
    # the original characters' voices against the film's music and sound (the owner, 2026-12-14: "để tiếng nhân vật
    # gốc nhỏ chút"): source_speech %, 100 = as in the film
    try:
        speech = max(0.0, min(100.0, float(cfg.get("source_speech") or 100))) / 100
    except (TypeError, ValueError):
        speech = 1.0
    out = work / (f"checked_{fix}.wav" if speech == 1.0 else f"checked_{fix}_v{round(speech * 100)}.wav")
    if out.exists():
        return out
    instr_f, voc_f = work / "background.wav", work / "speech.wav"
    if not (instr_f.exists() and voc_f.exists()):
        log("Tách giọng nói và nhạc của phim gốc (vài phút)...")
        res = _separate(wav, work, "both", "sep_both", tick, log)
        Path(res["background"]).replace(instr_f)
        Path(res["vocals"]).replace(voc_f)
    instr, voc = musiccheck.decode(instr_f, RATE), musiccheck.decode(voc_f, RATE)
    n = max(len(instr), len(voc))
    instr, voc = np.pad(instr, (0, n - len(instr))), np.pad(voc, (0, n - len(voc)))
    log("Kiểm tra nhạc bản quyền trong phim gốc...")
    spans = musiccheck.check(instr, RATE, work / "music_check.json", log)
    env = musiccheck.envelope(n, RATE, spans)
    # a stretch muted only because it could not be checked (no key, AudD out of requests): the separated speech still
    # carries that music and any singing, so the original voices go too and only the dub is heard (Facebook muted
    # Nếu Vì Sao's #125 for a song left in its speech track, 2026-12-17, with every music stretch already muted)
    if unchecked(spans) and speech:
        speech = 0.0
        out = work / f"checked_{fix}_v0.wav"
        log("Không kiểm tra được nhạc của phim gốc: bỏ luôn giọng gốc (có thể lẫn nhạc, tiếng hát), chỉ giữ giọng lồng.")
    bed = voc * speech + instr * env
    claimed = [s for s in spans if s.get("claimed")]
    if claimed and fix == "replace":
        other = musiccheck.replacement(n, RATE, seed=n)
        if other is None:
            log("Thư viện nhạc (data/music) trống: đoạn có bản quyền được tắt nhạc thay vì thay nhạc khác.")
        else:
            bed = bed + other * (1.0 - env) * 0.5
    if claimed:
        log(f"Đã {'thay' if fix == 'replace' else 'tắt'} nhạc ở {len(claimed)}/{len(spans)} đoạn nhạc của phim gốc.")
    _write(bed, out)
    return out


def unchecked(spans: list[dict]) -> bool:
    """Whether some music stretch counts as copyrighted only because it could not be checked (no match was found)."""
    return any(sp.get("claimed") and not sp.get("found") for sp in spans)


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
    text = {k: t.strip() for k, t in enumerate(lines) if t and t.strip() and t.strip() != vietsub.CONT}   # ("+": said in the line before)
    log(f"Đọc lồng tiếng {len(text)} câu ({voice_name(cfg)})...")
    files = _speak(text, cfg, work / "lines", lambda n: tick(0.45 * n / 100), log)
    durs = _durations(files)
    tick(0.5)
    # VieNeu reads at one pace: the channel's dub_rate (+N%) speeds every line up here (Edge is asked for it instead)
    base = 1.0 + max(0, int(cfg.get("dub_rate") or 0)) / 100 if str(cfg.get("dub_voice") or "").startswith(VIENEU) else 1.0
    placed, over = plan(segments, durs, total, base)
    if over:   # once: the AI says these shorter, and they are spoken again
        log(f"{len(over)} câu dài quá thời gian của nó: AI rút gọn rồi đọc lại.")
        room = {}
        for k in over:
            nxt = next((j for j in range(k + 1, len(segments)) if j in text), None)
            limit = float(segments[nxt]["start"]) if nxt is not None else total
            room[k] = max(0.5, limit - float(segments[k]["start"]))
        short = _shorten({k: text[k] for k in over}, room, lang)
        text.update(short)
        files.update(_speak({k: short[k] for k in over}, cfg, work / "lines2", log=log))
        durs.update(_durations({k: files[k] for k in over}))
        placed, over = plan(segments, durs, total, base)
        if over:
            log(f"Còn {len(over)} câu đọc lấn sang câu sau một chút.")
    tick(0.6)
    voice = np.zeros(int((total + 2) * RATE), dtype=np.float32)
    for (_, t, _), s in zip(placed, _each([(files[k], speed) for k, _, speed in placed])):
        a = int(t * RATE)
        if a + len(s) > len(voice):
            voice = np.concatenate([voice, np.zeros(a + len(s) - len(voice), dtype=np.float32)])
        voice[a:a + len(s)] += s
    voice = voice[: int(total * RATE)] if len(voice) > total * RATE else voice
    _write(voice, work / "voice.wav")
    mode = cfg.get("source_audio") or "separate"
    if mode == "separate":
        log("Tách giọng nói gốc, giữ nhạc nền và tiếng động (chạy trên CPU, vài phút)...")
    elif mode == "speech":
        log("Tách lấy riêng giọng nói gốc, bỏ nhạc nền (chạy trên CPU, vài phút)...")
    bg = background(src, mode, work, lambda n: tick(0.6 + 0.3 * n / 100), cfg, log)
    mix = work / "mix.wav"
    if bg:
        run([_ff(), "-y", "-v", "error", "-i", str(work / "voice.wav"), "-i", str(bg), "-filter_complex",
             f"[1:a]aresample={RATE},volume={level(cfg, mode)}[b];[0:a]aresample={RATE}[v];[v][b]amix=inputs=2:duration=longest:normalize=0[a]",
             "-map", "[a]", "-t", f"{total:.3f}", "-ac", "2", "-c:a", "pcm_s16le", str(mix)])
    else:
        run([_ff(), "-y", "-v", "error", "-i", str(work / "voice.wav"), "-t", f"{total:.3f}", "-ac", "2", "-ar", str(RATE), "-c:a", "pcm_s16le", str(mix)])
    out = work / "dub.wav"
    loudness(mix, out, -14.0)
    tick(1.0)
    (work / "spoken.json").write_text(json.dumps([text.get(k, "") for k in range(len(lines))], ensure_ascii=False), encoding="utf-8")
    return out, [text.get(k, lines[k] if k < len(lines) else "") for k in range(len(lines))]


# ------------------------------------------------------------------ Facebook's own music (Meta Sound Collection)
# Meta's Sound Collection is free to use, ads included, but only on Facebook and Instagram (owner 2026-12-16 wants its
# livelier tracks on the Page). So the video posted to the Page gets its own sound: the same Vietnamese voice over a
# track from data/music_fb (outside data/music, so a YouTube bed can never pick one), while YouTube keeps its own.
def fb_library() -> Path:
    return config.DATA / "music_fb"


def fb_moods(cfg: dict) -> list[str]:
    """The kinds the channel's Facebook music is sorted into (sub-folders of data/music_fb/<fb_music>), if any."""
    root = fb_library() / str(cfg.get("fb_music") or "")
    return sorted(d.name for d in root.iterdir() if d.is_dir() and any(_tracks(d))) if root.is_dir() else []


def _tracks(folder: Path) -> list[Path]:
    from .music import EXTS

    return sorted(p for p in folder.rglob("*") if p.suffix.lower() in EXTS) if folder.is_dir() else []


def fb_track(cfg: dict, about: str, seed: int, log=print) -> Path | None:
    """The Facebook track for one video: with mood folders (công sở, đồ ngủ, gym...) the AI picks the folder that
    fits the video's title and description, then one track in it by the video's number; without, any track."""
    from .. import llm

    root = fb_library() / str(cfg.get("fb_music") or "")
    moods, pool = fb_moods(cfg), []
    if len(moods) > 1:
        try:
            got = llm.ask("You pick background music for a short fashion/lifestyle video from a list of music folders.",
                          f"The video:\n{about[:1500]}\n\nThe folders (their names say what the music is for):\n" + "\n".join(moods) +
                          "\n\nAnswer with the one folder name that fits the video best.",
                          {"type": "object", "properties": {"folder": {"type": "string", "enum": moods}}, "required": ["folder"]},
                          role="reviewer", max_tokens=200)
            pick = str(got.get("folder") or "")
            pool = _tracks(root / pick) if pick in moods else []
        except Exception as e:  # noqa: BLE001 - no answer: any track of the channel's
            log(f"AI chưa chọn được loại nhạc Facebook ({str(e)[:100]}): lấy ngẫu nhiên.")
    pool = pool or _tracks(root)
    import random

    return random.Random(seed).choice(pool) if pool else None


def fb_cut(final: Path, project: Path, cfg: dict, about: str, seed: int, log=print) -> tuple[Path, str]:
    """final.mp4 with Facebook's music under the voice instead of the YouTube bed: final.fb.mp4 (kept while it is
    newer than final.mp4 and the voice). The video stream is copied, only the sound is mixed again. (final, "") when
    the channel has no Facebook music, the video keeps its original sound (only a muted one has a bed to swap), the
    voice track is gone, or the library is empty."""
    from .tlrender import loudness

    if not cfg.get("fb_music") or (cfg.get("source_audio") or "separate") != "mute":
        return final, ""
    voice = project / "dub" / "voice.wav"
    if not (voice.exists() and final.exists()):
        return final, ""
    out = final.with_name(final.stem + ".fb.mp4")
    note = out.with_suffix(".json")
    if out.exists() and note.exists() and out.stat().st_mtime > max(final.stat().st_mtime, voice.stat().st_mtime):
        return out, json.loads(note.read_text(encoding="utf-8")).get("track", "")
    track = fb_track(cfg, about, seed, log)
    if track is None:
        log(f"Thư viện nhạc Facebook (data/music_fb/{cfg.get('fb_music')}) còn trống: Facebook dùng nhạc như YouTube.")
        return final, ""
    dur = vietsub.probe(final)[2]
    work = project / "dub"
    mix, wav = work / "fb_mix.wav", work / "fb_dub.wav"
    run([_ff(), "-y", "-v", "error", "-i", str(voice), "-stream_loop", "-1", "-i", str(track), "-filter_complex",
         f"[1:a]aresample={RATE},atrim=0:{dur:.3f},afade=t=in:d=1.5,afade=t=out:st={max(0.0, dur - 2.5):.3f}:d=2.5,"
         f"volume={level(cfg, 'mute')}[b];[0:a]aresample={RATE}[v];[v][b]amix=inputs=2:duration=longest:normalize=0[a]",
         "-map", "[a]", "-t", f"{dur:.3f}", "-ac", "2", "-c:a", "pcm_s16le", str(mix)])
    loudness(mix, wav, -14.0)
    tmp = final.with_name(final.stem + ".fb.tmp.mp4")
    run([_ff(), "-y", "-v", "error", "-i", str(final), "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{dur:.3f}", "-movflags", "+faststart", str(tmp)])
    tmp.replace(out)
    mix.unlink(missing_ok=True)
    note.write_text(json.dumps({"track": track.stem}, ensure_ascii=False), encoding="utf-8")
    log(f"Bản đăng Facebook dùng nhạc của Meta: {track.stem}.")
    return out, track.stem
