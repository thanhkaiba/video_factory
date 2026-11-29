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
import subprocess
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
    "openai": {"label": "Server OpenAI-compatible tuỳ chọn (mọi ngôn ngữ)"},
    "dummy": {"label": "Giả lập (bíp, để chạy thử)"},
}
ANY_LANGUAGE = ["openai", "dummy"]  # offered for every language; the rest are listed per language in languages.json


class TTSError(RuntimeError):
    pass


def engine_for(cfg: dict) -> str:
    return cfg.get("tts_engine") or languages.get(cfg["language"])["default_engine"]


# --- VOICEVOX-compatible (AivisSpeech, VOICEVOX) ------------------------------
def _vv_url(engine: str) -> str:
    return config.get("aivis_url" if engine == "aivis" else "voicevox_url").rstrip("/")


def _vv_voices(engine: str) -> list[dict]:
    speakers = http.get_json(_vv_url(engine) + "/speakers", timeout=10)
    return [{"id": str(st["id"]), "name": f"{sp['name']} - {st['name']}"} for sp in speakers for st in sp.get("styles", [])]


def _vv_synth(engine: str, items: list[Item], cfg: dict, tick: Callable[[int], None]) -> None:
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


def _run_worker(name: str, script: str, job: dict, job_file: Path, tick: Callable[[int], None]) -> None:
    py = engine_python(name)
    if not py.exists():
        raise TTSError(f"Engine '{name}' chưa được cài. Vào trang Hệ thống để cài.")
    job_file.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    proc = subprocess.Popen([str(py), str(config.ENGINE_WORKERS / script), str(job_file)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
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
        return hit[1]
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
                            "note": ", ".join(str(lab.get(k)) for k in ("accent", "description", "use_case") if lab.get(k))[:80]})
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
    return out


def list_voices(engine: str) -> list[dict]:
    if engine in ("aivis", "voicevox"):
        return _vv_voices(engine)
    if engine == "openai":
        return _oa_voices(engine)
    if engine == "vieneu":
        return vieneu_voices()
    return []


def health(engine: str) -> tuple[bool, str]:
    try:
        if engine in ("aivis", "voicevox"):
            v = http.request(_vv_url(engine) + "/version", timeout=3).decode().strip('"\n ')
            return True, f"đang chạy (v{v})"
        if engine == "openai":
            base, _ = _oa_base(engine)
            return (True, "đang chạy") if http.alive(base + "/models") else (False, "không phản hồi")
        if engine in ("f5vi", "vieneu"):
            return (True, "đã cài") if engine_python(engine).exists() else (False, "chưa cài")
        return True, "sẵn sàng"
    except (http.HttpError, TTSError) as e:
        return False, "chưa chạy" if isinstance(e, http.HttpError) else str(e)[:80]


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
    return engine in ("aivis", "voicevox", "openai", "f5vi") or bool(_provider(engine))


# how each delivery is asked of an engine that acts from tags
_ACT = {"whispers": "whispers", "soft": "quietly", "loud": "loudly", "shouts": "shouts", "scared": "scared", "tense": "nervous", "sad": "sad", "crying": "crying",
        "sighs": "sighs", "tender": "gently", "playful": "mischievously", "laughs": "laughs", "excited": "excited", "angry": "angry", "curious": "curious"}
_TAG = re.compile(r"\[(?:" + "|".join(sorted(set(_ACT.values()))) + r"|cười|thở dài|hắng giọng)\]\s*")


def acts(cfg: dict) -> bool:
    """True when the engine performs the delivery itself; otherwise the app shapes the finished line."""
    p = _provider(engine_for(cfg))
    return bool(p and p.get("tags"))
_VIENEU_TAGS = {"sighs": "[thở dài]", "laughs": "[cười]"}


def _plain(text: str) -> str:
    return _TAG.sub("", text)


def directed(text: str, delivery: str, cfg: dict) -> str:
    """The line with the director's delivery written the way this engine understands it - or unchanged when
    the engine would read the tag out loud."""
    if not delivery:
        return text
    engine = engine_for(cfg)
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
        elif engine == "f5vi":
            _f5_synth(raw, cfg, on_item)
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
