"""Voice engines. One engine per channel, chosen by language.

Japanese  -> AivisSpeech / VOICEVOX (same HTTP API)
Vietnamese-> VieNeu-TTS or F5-TTS Vietnamese (each in its own venv under tools/engines)
Any       -> a generic OpenAI-compatible /v1/audio/speech server, or `dummy` for dry runs
"""
from __future__ import annotations

import re
import time
import json
import math
import struct
import os
import subprocess
import threading
import wave
from pathlib import Path
from typing import Callable

from ... import config, http, languages
from ...proc import run

Item = tuple[str, Path]  # (text, output wav)

ENGINES = {
    "aivis": {"label": "AivisSpeech (tiếng Nhật, tự nhiên nhất)"},
    "voicevox": {"label": "VOICEVOX (tiếng Nhật, giọng nhân vật)"},
    "vieneu": {"label": "VieNeu-TTS (tiếng Việt, giọng có sẵn hoặc nhân bản)"},
    "f5vi": {"label": "F5-TTS Vietnamese (tiếng Việt, nhân bản giọng)"},
    "kokoro": {"label": "Kokoro (tiếng Anh Mỹ/Anh, giọng tự nhiên, miễn phí, chạy trên máy)"},
    "voxcpm": {"label": "VoxCPM2 — Giọng của tôi (bộ giọng mẫu theo cảm xúc tải lên ở portal; chạy trên máy có card NVIDIA)"},
    "fish": {"label": "Fish Audio S2 Pro (máy chủ riêng trong WSL/Docker, diễn cảm xúc theo chỉ dẫn; chỉ dùng cá nhân)"},
    "openai": {"label": "Server OpenAI-compatible tuỳ chọn (mọi ngôn ngữ)"},
    "dummy": {"label": "Giả lập (bíp, để chạy thử)"},
}
ANY_LANGUAGE = ["voxcpm", "fish", "openai", "dummy"]  # offered for every language; the rest are listed per language in languages.json


class TTSError(RuntimeError):
    pass


def engine_for(cfg: dict) -> str:
    return cfg.get("tts_engine") or languages.get(cfg["language"])["default_engine"]


_JA = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
_LATIN = re.compile(r"[A-Za-zÀ-ỹĐđ]")


def japanese_only(text: str) -> bool:
    """A line in Japanese and nothing else (a dialogue of a listening lesson): no voice of another language reads it."""
    t = re.sub(r"\[[^\]]*\]", "", text)   # delivery tags ([cười]) are not words of the line
    return bool(_JA.search(t)) and not _LATIN.search(t)


def japanese_voice(cfg: dict) -> dict | None:
    """The settings that read a Japanese line on a channel whose voice speaks another language: AivisSpeech, else
    VOICEVOX (whichever this machine has), or the channel's own ja_engine / ja_voice. None on a Japanese channel.
    #91 on the 4090 (2026-12-15): VieNeu was handed 「六時はちょっと早いです。」 and gave back no sound."""
    if str(cfg.get("language") or "") == "ja" or engine_for(cfg) in ("aivis", "voicevox"):
        return None
    eng = str(cfg.get("ja_engine") or "") or next((e for e in ("aivis", "voicevox") if health(e)[0]), "")
    if not eng:
        raise TTSError("Kịch bản có câu tiếng Nhật nhưng máy này chưa có giọng tiếng Nhật. Vào trang Hệ thống, cài AivisSpeech hoặc VOICEVOX.")
    return {**cfg, "tts_engine": eng, "tts_voice": str(cfg.get("ja_voice") or "")}


# --- VOICEVOX-compatible (AivisSpeech, VOICEVOX) ------------------------------
def _vv_url(engine: str) -> str:
    return config.get("aivis_url" if engine == "aivis" else "voicevox_url").rstrip("/")


def _vv_voices(engine: str) -> list[dict]:
    speakers = http.get_json(_vv_url(engine) + "/speakers", timeout=10)
    return [{"id": str(st["id"]), "name": f"{sp['name']} - {st['name']}"} for sp in speakers for st in sp.get("styles", [])]


def voicevox_credit(cfg: dict) -> str:
    """"VOICEVOX:<character>" for a channel read by VOICEVOX (its terms ask every work to name the voice); "" otherwise."""
    if engine_for(cfg) != "voicevox" or not cfg.get("tts_voice"):
        return ""
    try:
        _vv_ensure("voicevox")
        speakers = http.get_json(_vv_url("voicevox") + "/speakers", timeout=10)
        name = next((sp["name"] for sp in speakers for st in sp.get("styles", []) if str(st["id"]) == str(cfg["tts_voice"])), "")
    except Exception:  # noqa: BLE001 - the engine is off: said generally
        name = ""
    return f"VOICEVOX:{name}" if name else "VOICEVOX"


def _vv_ensure(engine: str, log=lambda *_: None) -> None:
    """The engine installed by the app is started when a voice is needed."""
    from ...setup import jpvoice

    jpvoice.ensure_running(engine, log)


def _vv_synth(engine: str, items: list[Item], cfg: dict, tick: Callable[[int], None]) -> None:
    _vv_ensure(engine)
    base = _vv_url(engine)
    voice = cfg.get("tts_voice")
    if not voice:
        voices = _vv_voices(engine)
        if not voices:
            raise TTSError("Engine chưa có giọng nào. Hãy cài một giọng trong AivisSpeech/VOICEVOX.")
        voice = voices[0]["id"]
    for i, (text, out) in enumerate(items):
        query = http.post_json(base + "/audio_query", params={"text": text, "speaker": voice}, timeout=120)
        query["speedScale"] = float(cfg.get("tts_speed") or 1.0) * pace_factor(cfg)
        query["outputSamplingRate"] = 48000
        out.write_bytes(http.request(base + "/synthesis", method="POST", params={"speaker": voice}, body=query, timeout=600))
        tick(i + 1)


# --- OpenAI-compatible (VieNeu server, others) --------------------------------
def _oa_base(engine: str) -> tuple[str, dict]:
    url = config.get("openai_tts_url").rstrip("/")
    if not url:
        raise TTSError("Chưa nhập địa chỉ server TTS OpenAI-compatible ở trang Cài đặt.")
    key = config.get("openai_tts_key")
    return url, ({"Authorization": f"Bearer {key}"} if key else {})


def _oa_voices(engine: str) -> list[dict]:
    base, headers = _oa_base(engine)
    for path in ("/voices", "/audio/voices"):
        try:
            data = http.get_json(base + path, headers=headers, timeout=10)
        except http.HttpError:
            continue
        rows = data.get("voices") or data.get("data") or [] if isinstance(data, dict) else data
        out = []
        for r in rows:
            if isinstance(r, str):
                out.append({"id": r, "name": r})
            elif isinstance(r, dict):
                vid = str(r.get("id") or r.get("voice_id") or r.get("name") or "")
                if vid:
                    out.append({"id": vid, "name": str(r.get("name") or r.get("description") or vid)})
        if out:
            return out
    return []


def _oa_synth(engine: str, items: list[Item], cfg: dict, tick: Callable[[int], None]) -> None:
    base, headers = _oa_base(engine)
    for i, (text, out) in enumerate(items):
        body = {"model": "tts-1", "input": text, "response_format": "wav", "speed": float(cfg.get("tts_speed") or 1.0) * pace_factor(cfg)}
        if cfg.get("tts_voice"):
            body["voice"] = cfg["tts_voice"]
        out.write_bytes(http.request(base + "/audio/speech", method="POST", body=body, headers=headers, timeout=900))
        tick(i + 1)


# --- engines that run in their own venv (torch never touches the app) ----------
def engine_python(name: str) -> Path:
    venv = config.TOOLS / "engines" / name / ".venv"
    return venv / ("Scripts/python.exe" if config.IS_WINDOWS else "bin/python")


_tl = threading.local()
# engines that read well enough on the CPU to be read while another video holds the GPU
CPU_ENGINES = ("kokoro", "vieneu")


def cpu_only(on: bool) -> None:
    """In this thread, the voice engines run on the CPU (a video read ahead while another one holds the GPU)."""
    _tl.cpu = bool(on)


def _run_worker(name: str, script: str, job: dict, job_file: Path, tick: Callable[[int], None]) -> None:
    py = engine_python(name)
    if not py.exists():
        raise TTSError(f"Engine '{name}' chưa được cài. Vào trang Hệ thống để cài.")
    job_file.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    # a voice read ahead while another video holds the GPU is read on the CPU: two models on one card can run it out of memory
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": ""} if getattr(_tl, "cpu", False) else None
    proc = subprocess.Popen([str(py), str(config.ENGINE_WORKERS / script), str(job_file)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env)
    from ... import proc as procs

    tail: list[str] = []
    try:
        with procs.tracked(proc):  # killed at once when the video is cancelled, even in the middle of a line
            for line in proc.stdout:  # the worker prints "DONE <n>" after each item
                line = line.strip()
                if line.startswith("DONE "):
                    tick(int(line.split()[1]))  # raises when the video is cancelled
                elif line:
                    tail = (tail + [line])[-15:]
    except BaseException:
        proc.kill()
        proc.wait()  # Windows only releases the worker's files once it has really exited
        raise
    proc.wait()
    procs.check()
    if proc.returncode != 0:
        raise TTSError(f"Engine '{name}' lỗi:\n" + "\n".join(tail))


def _ref_audio(cfg: dict) -> str:
    ref = cfg.get("tts_ref_audio")
    return str(config.VOICES / ref) if ref and (config.VOICES / ref).exists() else ""


def _f5_synth(items: list[Item], cfg: dict, tick: Callable[[int], None]) -> None:
    ref = _ref_audio(cfg)
    if not ref or not cfg.get("tts_ref_text"):
        raise TTSError("F5-TTS cần một đoạn giọng mẫu (5-10 giây) và đúng lời thoại của nó. Thêm ở phần cấu hình kênh.")
    job = {
        "items": [{"text": t, "out": str(o)} for t, o in items],
        "ref_audio": ref,
        "ref_text": cfg["tts_ref_text"],
        "speed": float(cfg.get("tts_speed") or 1.0) * pace_factor(cfg),
        "model_dir": str(config.TOOLS / "engines" / "f5vi" / "model"),
    }
    _run_worker("f5vi", "f5_worker.py", job, items[0][1].parent / "tts_job.json", tick)


def _vieneu_synth(items: list[Item], cfg: dict, tick: Callable[[int], None]) -> None:
    job = {"mode": "synth", "items": [{"text": t, "out": str(o)} for t, o in items], "voice": cfg.get("tts_voice", ""), "ref_audio": _ref_audio(cfg)}
    _run_worker("vieneu", "vieneu_worker.py", job, items[0][1].parent / "tts_job.json", tick)


# --- Kokoro (English; a few voices of Spanish, French, Italian, Brazilian Portuguese): free, on this machine --
# The first letter of a voice id is its language (a American, b British, e Spanish, f French, i Italian, p Portuguese),
# the second its gender. The best-rated voices are listed first.
KOKORO_VOICES = [
    ("af_heart", "Heart — nữ, Mỹ, ấm (giọng tốt nhất)"), ("af_bella", "Bella — nữ, Mỹ, truyền cảm"), ("am_michael", "Michael — nam, Mỹ, trầm"),
    ("am_fenrir", "Fenrir — nam, Mỹ, mạnh"), ("am_puck", "Puck — nam, Mỹ, sáng"), ("bm_george", "George — nam, Anh (British), trầm kiểu phim tài liệu"),
    ("bm_fable", "Fable — nam, Anh (British), kể chuyện"), ("bf_emma", "Emma — nữ, Anh (British)"), ("bm_lewis", "Lewis — nam, Anh (British)"),
    ("bm_daniel", "Daniel — nam, Anh (British)"), ("bf_isabella", "Isabella — nữ, Anh (British)"), ("af_nicole", "Nicole — nữ, Mỹ, thì thầm"),
    ("af_aoede", "Aoede — nữ, Mỹ"), ("af_kore", "Kore — nữ, Mỹ"), ("af_sarah", "Sarah — nữ, Mỹ"), ("af_nova", "Nova — nữ, Mỹ"), ("af_sky", "Sky — nữ, Mỹ"),
    ("af_alloy", "Alloy — nữ, Mỹ"), ("af_jessica", "Jessica — nữ, Mỹ"), ("af_river", "River — nữ, Mỹ"), ("am_adam", "Adam — nam, Mỹ"),
    ("am_echo", "Echo — nam, Mỹ"), ("am_eric", "Eric — nam, Mỹ"), ("am_liam", "Liam — nam, Mỹ"), ("am_onyx", "Onyx — nam, Mỹ"),
    ("bf_alice", "Alice — nữ, Anh (British)"), ("bf_lily", "Lily — nữ, Anh (British)"),
    ("ef_dora", "Dora — nữ, Tây Ban Nha"), ("em_alex", "Alex — nam, Tây Ban Nha"), ("ff_siwis", "Siwis — nữ, Pháp"),
    ("if_sara", "Sara — nữ, Ý"), ("im_nicola", "Nicola — nam, Ý"),
    ("pf_dora", "Dora — nữ, Bồ Đào Nha (Brazil)"), ("pm_alex", "Alex — nam, Bồ Đào Nha (Brazil)"),
]
_KOKORO_LANG = {"a": "en", "b": "en", "e": "es", "f": "fr", "i": "it", "p": "pt"}


# --- VoxCPM2 reading the owner's own voices (app/myvoice.py): one recording per feeling ---------------------------
# A line's delivery travels to the reader in front of its text (directed() below) and picks the recording of that
# feeling; the plain recording stands in for a feeling the voice has none of.
_EMO_MARK = re.compile(r"^⟨([a-z]*)⟩\s*")
_VOICE_MARK = re.compile(r"^⟪([a-z0-9_-]{1,40})⟫\s*")


def voiced(text: str, voice: str) -> str:
    """A VoxCPM2 line that names its own voice, so the lines of every voice of a video (the narrator and each
    character) go to the reader together and the model is loaded once for the whole video."""
    return f"⟪{voice}⟫ {text}" if voice else text


def voxcpm_model_dir() -> Path:
    return config.TOOLS / "engines" / "voxcpm" / "model"


def voxcpm_installed() -> bool:
    return engine_python("voxcpm").exists() and (voxcpm_model_dir() / "config.json").exists()


def _voxcpm_synth(items: list[Item], cfg: dict, tick: Callable[[int], None]) -> None:
    from ... import myvoice

    default = str(cfg.get("tts_voice") or "") or next(iter(myvoice.names()), "")
    named = {m.group(1) for t, _ in items if (m := _VOICE_MARK.match(t))}
    if not default and not named:
        raise TTSError("Kênh dùng VoxCPM2 nhưng chưa chọn giọng. Tải bộ giọng lên ở portal (Giọng của tôi) rồi chọn trong cài đặt kênh.")
    from ... import peerjob

    peer = None if config.rented() else peerjob.target()   # the video's voice step on another of the owner's machines
    if not config.rented() and peer is None and not voxcpm_installed():
        raise TTSError("VoxCPM2 chưa được cài trên máy này. Vào trang Hệ thống để cài.")
    voices: dict[str, dict] = {}
    try:
        for name in sorted(named | ({default} if default else set())):
            voices[name] = myvoice.job_refs(name)
    except myvoice.VoiceError as e:
        raise TTSError(str(e)) from e
    refs, rows = {}, []
    for text, out in items:
        v = _VOICE_MARK.match(text)
        name, text = (v.group(1), text[v.end():]) if v else (default, text)
        m = _EMO_MARK.match(text)  # the line's own feeling comes first; a scene's mark left behind it is dropped
        delivery, text = (m.group(1), text[m.end():]) if m else ("", text)
        text = re.sub(r"⟨[a-z]*⟩\s*", "", text)
        emo, _ = myvoice.pick({"name": name, "files": voices[name]}, delivery)
        refs[f"{name}/{emo}"] = voices[name][emo]   # only the recordings this job reads
        rows.append({"out": str(out), "ref": f"{name}/{emo}", "parts": myvoice.chunk_text(_plain(text))})
    job = {"model_dir": str(voxcpm_model_dir()), "refs": refs, "items": rows, "cfg_value": 2.0, "steps": 10, "optimize": False}
    if config.rented():   # "GPU thuê": the same job, read on the rented GPU; each wav lands where the worker would write it
        from ... import gpu_remote

        try:
            gpu_remote.tts(job, tick)
        except gpu_remote.GpuError as e:
            raise TTSError(f"VoxCPM2 trên GPU thuê lỗi: {e}") from e
        return
    if peer is not None:   # the same job, read by that machine's own VoxCPM2 (app/peerjob.py); each wav lands at its "out"
        from ... import gpu_remote, http as _http

        try:
            gpu_remote.tts(job, tick, box=peerjob.box(peer, "tts"))
        except (peerjob.PeerError, ValueError, gpu_remote.GpuError, _http.HttpError) as e:
            raise TTSError(f"VoxCPM2 trên máy {'phụ' if peer == '*' else peer} lỗi: {e}") from e
        return
    _run_worker("voxcpm", "voxcpm_worker.py", job, items[0][1].parent / "tts_job.json", tick)


def kokoro_voices(lang: str = "") -> list[dict]:
    return [{"id": v, "name": n} for v, n in KOKORO_VOICES if not lang or _KOKORO_LANG.get(v[0]) == lang]


def _kokoro_synth(items: list[Item], cfg: dict, tick: Callable[[int], None]) -> None:
    voice = cfg.get("tts_voice") or ""
    lang = str(cfg.get("language") or "en")
    if voice not in {v for v, _ in KOKORO_VOICES} or _KOKORO_LANG.get(voice[0]) != lang:
        voice = next((v for v, _ in KOKORO_VOICES if _KOKORO_LANG.get(v[0]) == lang), "af_heart")   # the language's first voice
    job = {"items": [{"text": _plain(t), "out": str(o)} for t, o in items], "voice": voice,
           "speed": float(cfg.get("tts_speed") or 1.0) * pace_factor(cfg), "cache": str(config.TOOLS / "engines" / "kokoro" / "hf")}
    _run_worker("kokoro", "kokoro_worker.py", job, items[0][1].parent / "tts_job.json", tick)


def ensure_engine(cfg: dict, log=print) -> None:
    """An engine this machine can install by itself is installed the first time a channel needs it (Kokoro)."""
    if engine_for(cfg) == "kokoro" and not engine_python("kokoro").exists():
        from ...setup import system

        log("Cài giọng đọc Kokoro lần đầu (tiếng Anh, miễn phí, vài phút)...")
        system.install_kokoro(log)


def vieneu_voices(refresh: bool = False) -> list[dict]:
    cache = config.DATA / "vieneu_voices.json"
    if refresh or not cache.exists():
        _run_worker("vieneu", "vieneu_worker.py", {"mode": "voices", "out": str(cache)}, config.DATA / "vieneu_job.json", lambda n: None)
    return json.loads(cache.read_text(encoding="utf-8"))


# --- dummy --------------------------------------------------------------------
def _dummy_synth(items: list[Item], cfg: dict, tick: Callable[[int], None]) -> None:
    rate = 24000
    per_char = float(languages.get(cfg["language"])["dummy_sec_per_char"])
    for i, (text, out) in enumerate(items):
        n = int(rate * max(1.2, len(text) * per_char))
        with wave.open(str(out), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            frames = bytearray()
            for k in range(n):
                env = 0.5 * (1 - math.cos(2 * math.pi * (k % (rate // 3)) / (rate // 3)))
                frames += struct.pack("<h", int(2500 * env * math.sin(2 * math.pi * 220 * k / rate)))
            w.writeframes(bytes(frames))
        tick(i + 1)


# --- public -------------------------------------------------------------------
_catalog: dict = {}
_OPENAI_HINT = {"alloy": ("", "adult"), "echo": ("male", "adult"), "fable": ("male", "adult"), "onyx": ("male", "adult"), "nova": ("female", "young"),
                "shimmer": ("female", "adult"), "coral": ("female", "young"), "sage": ("female", "adult"), "ash": ("male", "adult"), "ballad": ("male", "young"), "verse": ("male", "adult")}


def voice_catalog(cfg: dict) -> list[dict]:
    """The voices this channel's engine can speak with: [{"id", "name", "gender", "age", "note"}]. Gender and
    age are filled in where the engine says (ElevenLabs labels its voices); elsewhere only the name is
    known and the casting works from that."""
    engine = engine_for(cfg)
    hit = _catalog.get(engine)
    if hit and time.time() - hit[0] < 3600:
        return _for_language(hit[1], cfg)
    out: list[dict] = []
    p = _provider(engine)
    if p and p.get("driver") == "elevenlabs":
        from ... import providers

        try:
            got = json.loads(http.request("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": providers.key_for(p)}, timeout=40))
            for v in got.get("voices") or []:
                lab = v.get("labels") or {}
                age = {"young": "young", "middle_aged": "adult", "middle aged": "adult", "old": "old"}.get(str(lab.get("age") or "").lower(), "")
                out.append({"id": v["voice_id"], "name": v.get("name", ""), "gender": str(lab.get("gender") or "").lower(), "age": age,
                            "note": ", ".join(str(lab.get(k)) for k in ("accent", "description", "use_case") if lab.get(k))[:80],
                            "_lang": _designed_lang(lab, v.get("name", ""))})
        except Exception:  # noqa: BLE001 - fall back to the voices listed for the provider
            out = []
    if not out and p:
        for v in p.get("voices") or []:
            v = v if isinstance(v, dict) else {"id": v, "name": v}
            g, a = _OPENAI_HINT.get(str(v["id"]), ("", ""))
            out.append({"id": str(v["id"]), "name": str(v.get("name") or v["id"]), "gender": g, "age": a, "note": ""})
    if not out:
        for v in list_voices(engine):
            g, a = _OPENAI_HINT.get(str(v["id"]), ("", "")) if engine == "openai" else ("", "")
            out.append({"id": str(v["id"]), "name": str(v.get("name") or v["id"]), "gender": g, "age": a, "note": ""})
    _catalog[engine] = (time.time(), out)
    return _for_language(out, cfg)


def _designed_lang(labels: dict, name: str = "") -> str:
    """The language a voice this app designed (voicedesign.py, labels vf=1) was made to speak: its "lang" label, or
    for an older one, the language of the channel of the video it was made for, or (that video deleted) Vietnamese when
    its name - the character's - is written with Vietnamese letters. "" = not one of ours / unknown."""
    if str(labels.get("vf") or "") != "1":
        return ""
    if labels.get("lang"):
        return str(labels["lang"])
    try:
        from ... import db

        v = db.get_video(int(labels.get("video") or 0))
        ch = db.get_channel(v["channel_id"]) if v else None
        c = (ch or {}).get("config") or {}
        c = c if isinstance(c, dict) else json.loads(c or "{}")
        if ch:
            return str(c.get("language") or "vi")
    except Exception:  # noqa: BLE001
        pass
    return "vi" if re.search(r"[ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]", name.split("·")[0].lower()) else ""


def _for_language(voices: list[dict], cfg: dict) -> list[dict]:
    """Leave out the voices designed for another language: a German channel (63, 2026-12-17) had its villagers cast
    with voices made for Vietnamese grandmothers of Rơm Vàng ("Bà Mận · video 59")."""
    lang = str(cfg.get("language") or "vi")
    return [{k: x for k, x in v.items() if k != "_lang"} for v in voices if not v.get("_lang") or v["_lang"] == lang]


def list_voices(engine: str) -> list[dict]:
    if engine in ("aivis", "voicevox"):
        return _vv_voices(engine)
    if engine == "fish":
        return fish_voices()
    if engine == "openai":
        return _oa_voices(engine)
    if engine == "vieneu":
        return vieneu_voices()
    if engine == "kokoro":
        return kokoro_voices()
    if engine == "voxcpm":
        from ... import myvoice

        return myvoice.voices()
    return []


def health(engine: str) -> tuple[bool, str]:
    try:
        if engine in ("aivis", "voicevox"):
            from ...setup import jpvoice

            if jpvoice.local(engine) and not jpvoice.alive(engine):
                return (True, "đã cài (tự bật khi cần)") if jpvoice.installed(engine) else (False, "chưa cài · bấm Cài để app tự tải và bật")
            v = http.request(_vv_url(engine) + "/version", timeout=3).decode().strip('"\n ')
            return True, f"đang chạy (v{v})"
        if engine == "openai":
            base, _ = _oa_base(engine)
            return (True, "đang chạy") if http.alive(base + "/models") else (False, "không phản hồi")
        if engine in ("fish", "fish_voices"):
            from ...setup import fish

            if not fish.alive():
                if fish.local() and fish.installed():
                    n = len(_fish_saved())
                    if engine == "fish_voices":
                        return (True, f"{n} giọng mẫu") if n else (False, "chưa có giọng mẫu: bấm Cài để tạo từ VieNeu")
                    return True, "đã cài (tự bật khi cần)" + ("" if n else ", CHƯA có giọng mẫu")
                return False, "chưa cài" if fish.local() else "máy chủ không phản hồi"
            n = len(fish_voices(refresh=True))
            return (True, f"đang chạy, {n} giọng mẫu") if n else ((False, "chưa có giọng mẫu: bấm Cài để tạo từ VieNeu") if engine == "fish_voices" else (True, "đang chạy, CHƯA có giọng mẫu"))
        if engine == "voxcpm":
            from ... import myvoice

            n = len(myvoice.names())
            if config.rented():
                return True, f"chạy trên GPU thuê · {n} giọng của tôi" if n else "chạy trên GPU thuê · CHƯA có giọng của tôi trên máy này"
            if not voxcpm_installed():
                return False, "chưa cài" + (f" · máy đã có {n} giọng của tôi" if n else "")
            return True, f"đã cài · {n} giọng của tôi" if n else "đã cài · CHƯA có giọng: tải bộ giọng lên ở portal (Giọng của tôi)"
        if engine in ("f5vi", "vieneu"):
            return (True, "đã cài") if engine_python(engine).exists() else (False, "chưa cài")
        if engine == "kokoro":
            return (True, "đã cài") if engine_python(engine).exists() else (False, "chưa cài · tự cài khi kênh tiếng Anh cần, hoặc bấm Cài")
        return True, "sẵn sàng"
    except (http.HttpError, TTSError) as e:
        return False, "chưa chạy" if isinstance(e, http.HttpError) else str(e)[:80]


# --- Fish Audio S2 Pro: a server of its own (Linux / WSL / Docker, 24 GB card), spoken to over HTTP ------------
# The model has no voices built in: who speaks is given by a short reference recording with its transcript,
# saved on the server under a name. Those saved references are this engine's "voices".
def _fish_url() -> str:
    return str(config.get("fish_url") or "http://127.0.0.1:8080").rstrip("/")


_fish_seen = {"at": 0.0, "ids": []}


def _fish_saved() -> list[str]:
    """The voices saved for this machine's own Fish server, read from its folder (no server needed)."""
    from ...setup import fish

    d = fish.SRC / "references"
    return sorted(p.name for p in d.iterdir() if p.is_dir()) if d.exists() else []


def fish_voices(refresh: bool = False) -> list[dict]:
    from ...setup import fish

    if not fish.alive() and fish.local() and fish.installed():  # the server sleeps between videos: its voices are on disk
        return [{"id": i, "name": i.replace("-", " ").replace("_", " ")} for i in _fish_saved()]
    if refresh or time.time() - _fish_seen["at"] > 60:
        try:
            got = json.loads(http.request(_fish_url() + "/v1/references/list", headers={"Accept": "application/json"}, timeout=8))
            _fish_seen["ids"] = sorted(str(x) for x in got.get("reference_ids") or [])
        except (http.HttpError, ValueError):
            _fish_seen["ids"] = []
        _fish_seen["at"] = time.time()
    return [{"id": i, "name": i.replace("-", " ").replace("_", " ")} for i in _fish_seen["ids"]]


def fish_add_voice(voice_id: str, wav: Path, transcript: str) -> None:
    """Save a reference recording on the Fish server as a voice."""
    import uuid

    boundary = uuid.uuid4().hex
    parts = b"".join(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode() for k, v in (("id", voice_id), ("text", transcript)))
    parts += f"--{boundary}\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"sample.wav\"\r\nContent-Type: audio/wav\r\n\r\n".encode() + wav.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    got = json.loads(http.request(_fish_url() + "/v1/references/add", method="POST", body=parts, headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "Accept": "application/json"}, timeout=120))
    if not got.get("success") and "already exists" not in str(got.get("message")):
        raise TTSError(f"Fish không nhận giọng mẫu '{voice_id}': {got.get('message')}")
    _fish_seen["at"] = 0.0


def fish_release() -> None:
    """Stop this machine's Fish server (when the app started it): the card is needed for pictures next."""
    from ...setup import fish

    fish.stop()


def _fish_synth(items: list[Item], cfg: dict, tick: Callable[[int], None]) -> None:
    from ...setup import fish

    try:
        fish.ensure()
    except RuntimeError as e:
        raise TTSError(str(e)) from e
    voices = [v["id"] for v in fish_voices(refresh=True)]
    voice = str(cfg.get("tts_voice") or "")
    if voice not in voices:
        if not voices:
            raise TTSError("Máy chủ Fish chưa có giọng mẫu nào nên mỗi câu sẽ ra một giọng ngẫu nhiên. Vào trang Hệ thống bấm \"Tạo giọng mẫu cho Fish\" (mượn giọng VieNeu), hoặc thêm giọng mẫu trên máy chủ Fish.")
        voice = voices[0]  # a channel that has not chosen: one fixed voice, never a random one per line
    for i, (text, out) in enumerate(items):
        body = {"text": text, "format": "wav", "reference_id": voice, "max_new_tokens": 0, "chunk_length": 200, "temperature": 0.7, "top_p": 0.7, "use_memory_cache": "on"}
        try:
            audio = http.request(_fish_url() + "/v1/tts", method="POST", body=body, timeout=900)
        except http.HttpError as e:
            raise TTSError(f"Máy chủ Fish lỗi khi đọc một câu: {str(e)[:300]}") from e
        if len(audio) < 1000 or audio[:4] != b"RIFF":
            raise TTSError("Máy chủ Fish không trả về âm thanh (kiểm tra cửa sổ của máy chủ Fish để xem lỗi).")
        out.write_bytes(audio)
        tick(i + 1)


def fish_import_vieneu(log=print) -> int:
    """Give the Fish server Vietnamese voices: each VieNeu preset reads one sentence, and that recording with
    its text becomes a reference voice on the Fish server (named after the preset). Returns how many were added."""
    import tempfile

    presets = vieneu_voices()
    if not presets:
        raise TTSError("Chưa cài VieNeu-TTS (trang Hệ thống) nên không có giọng để làm mẫu. Hoặc tự thêm giọng mẫu trên máy chủ Fish.")
    have = {v["id"] for v in fish_voices(refresh=True)}
    line = "Xin chào, tôi sẽ kể cho bạn nghe một câu chuyện. Có những ngày trời mưa rất to, và cũng có những buổi sáng thật yên bình, khi cả nhà quây quần bên mâm cơm."
    added = 0
    with tempfile.TemporaryDirectory(prefix="vf_fish_") as d:
        for v in presets:
            vid = "vn-" + "".join(c if c.isalnum() else "-" for c in _ascii(str(v["name"]))).strip("-")[:40]
            if not vid.strip("vn-") or vid in have:
                continue
            wav = Path(d) / f"{vid}.wav"
            try:
                _vieneu_synth([(line, wav)], {"tts_voice": v["id"]}, lambda n: None)
                fish_add_voice(vid, wav, line)
                added += 1
                log(f"Đã thêm giọng mẫu {vid}")
            except Exception as e:  # noqa: BLE001 - one voice failing must not stop the rest
                log(f"Bỏ qua giọng {v['name']}: {str(e)[:120]}")
    return added


def _ascii(text: str) -> str:
    import unicodedata

    return unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()


def _provider(engine: str):
    from ... import providers

    p = providers.get(engine)
    return p if p and p.get("kind") == "voice" else None


def _provider_error():
    from ... import providers

    return providers.ProviderError


def _provider_synth(engine: str, items: list[Item], cfg: dict, tick: Callable[[int], None]) -> None:
    from ... import providers

    voice = cfg.get("tts_voice") or ""
    speed = float(cfg.get("tts_speed") or 1.0) * pace_factor(cfg)
    for i, (text, out) in enumerate(items):
        # the lines around this one, so the engine carries the intonation across the cut between two scenes
        before = " ".join(_plain(t) for t, _ in items[max(0, i - 2):i])[-400:]
        after = _plain(items[i + 1][0])[:300] if i + 1 < len(items) else ""
        providers.synthesize_voice(engine, text, voice, speed, out, before=before, after=after, story=cfg.get("content_type") in ("story", "book"))
        tick(i + 1)


PACES = {"calm": 0.93, "natural": 1.0, "brisk": 1.06}


def pace_name(cfg: dict) -> str:
    """The channel's reading pace; stories are told calmly unless the owner says otherwise."""
    name = cfg.get("voice_pace") or ("calm" if cfg.get("content_type") in ("story", "book") else "natural")
    return name if name in PACES else "natural"


def pace_factor(cfg: dict) -> float:
    return PACES[pace_name(cfg)]


def native_speed(cfg: dict) -> bool:
    """True when the engine itself reads at the asked speed; for the others the app changes the tempo afterwards."""
    engine = engine_for(cfg)
    return engine in ("aivis", "voicevox", "openai", "f5vi", "kokoro") or bool(_provider(engine))


# how each delivery is asked of an engine that acts from tags
_ACT = {"whispers": "whispers", "soft": "quietly", "loud": "loudly", "shouts": "shouts", "scared": "scared", "tense": "nervous", "sad": "sad", "crying": "crying",
        "sighs": "sighs", "tender": "gently", "playful": "mischievously", "laughs": "laughs", "excited": "excited", "angry": "angry", "curious": "curious"}
_TAG = re.compile(r"\[(?:" + "|".join(sorted(set(_ACT.values()))) + r"|cười|thở dài|hắng giọng)\]\s*")


def acts(cfg: dict) -> bool:
    """True when the engine performs the delivery itself; otherwise the app shapes the finished line."""
    if engine_for(cfg) in ("fish", "voxcpm"):
        return True
    p = _provider(engine_for(cfg))
    return bool(p and p.get("tags"))


# Fish S2 takes free-form directions in square brackets: each delivery as a short description of the voice.
_FISH_ACT = {"whispers": "whisper", "soft": "low voice, gentle", "loud": "loud", "shouts": "shouting", "scared": "frightened, trembling voice", "tense": "tense, low voice",
             "sad": "sad", "crying": "crying, sobbing voice", "sighs": "sigh", "tender": "tender, warm soft voice", "playful": "playful, teasing tone", "laughs": "laughing",
             "excited": "excited", "angry": "angry", "curious": "curious tone"}
_VIENEU_TAGS = {"sighs": "[thở dài]", "laughs": "[cười]"}


def _plain(text: str) -> str:
    return re.sub(r"\[[^\[\]]{1,40}\]\s*", "", _TAG.sub("", text))  # the known tags, and any other short bracketed direction


def directed(text: str, delivery: str, cfg: dict) -> str:
    """The line with the director's delivery written the way this engine understands it - or unchanged when
    the engine would read the tag out loud."""
    if not delivery:
        return text
    engine = engine_for(cfg)
    if engine == "fish":
        return f"[{_FISH_ACT.get(delivery, delivery)}] {text}"
    if engine == "voxcpm":  # read by the reader, which picks the recording of that feeling (never said out loud)
        return f"⟨{delivery}⟩ {text}" if re.fullmatch(r"[a-z]+", delivery) else text
    p = _provider(engine)
    if p and p.get("tags"):
        return f"[{_ACT.get(delivery, delivery)}] {text}"
    if engine == "vieneu" and delivery in _VIENEU_TAGS:
        return f"{_VIENEU_TAGS[delivery]} {text}"
    return text


def synthesize(items: list[Item], cfg: dict, tick: Callable[[int], None] = lambda n: None) -> None:
    """Write one wav per item, normalised to 48 kHz mono with silence trimmed.

    Each clip is finished as soon as the engine has produced it, so a failure or a cancel
    half-way keeps the clips already done and a retry only redoes the rest.
    """
    engine = engine_for(cfg)
    raw = [(t, o.with_suffix(".raw.wav")) for t, o in items]
    trim = "silenceremove=start_periods=1:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse"
    finished = 0

    def finish(upto: int) -> None:
        nonlocal finished
        while finished < min(upto, len(items)):
            src, dst = raw[finished][1], items[finished][1]
            if not src.exists() or src.stat().st_size < 100:
                raise TTSError(f"Engine '{engine}' không tạo ra âm thanh cho một câu.")
            tmp = dst.with_suffix(".tmp.wav")
            run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(src), "-af", trim, "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(tmp)])
            tmp.replace(dst)
            src.unlink(missing_ok=True)
            finished += 1

    def on_item(k: int) -> None:
        finish(k)
        tick(k)

    try:
        if engine in ("aivis", "voicevox"):
            _vv_synth(engine, raw, cfg, on_item)
        elif engine == "openai":
            _oa_synth(engine, raw, cfg, on_item)
        elif engine == "vieneu":
            _vieneu_synth(raw, cfg, on_item)
        elif engine == "kokoro":
            _kokoro_synth(raw, cfg, on_item)
        elif engine == "f5vi":
            _f5_synth(raw, cfg, on_item)
        elif engine == "fish":
            _fish_synth(raw, cfg, on_item)
        elif engine == "voxcpm":
            _voxcpm_synth(raw, cfg, on_item)
        elif engine == "dummy":
            _dummy_synth(raw, cfg, on_item)
        elif _provider(engine):
            _provider_synth(engine, raw, cfg, on_item)
        else:
            raise TTSError(f"Không biết engine giọng đọc: {engine}")
        finish(len(items))
    except http.HttpError as e:
        raise TTSError(f"Engine giọng đọc '{engine}' lỗi: {e}. Engine đã được bật chưa?") from e
    except _provider_error() as e:
        raise TTSError(f"Nhà cung cấp giọng '{engine}' lỗi: {e}") from e
    finally:
        for _, src in raw:
            try:
                src.unlink(missing_ok=True)
            except OSError:
                pass  # still locked: a leftover temp file must not hide the real outcome
