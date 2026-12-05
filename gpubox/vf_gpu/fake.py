"""Fake engines: the same requests and answers as the real ones, made in a blink with no GPU and no model.
Used by the tests and by `python -m vf_gpu --fake` (trying the app's rented-GPU mode on any PC)."""
from __future__ import annotations

import json
import math
import struct
import time
import wave
from pathlib import Path

from .engines import AlignEngine, SfxEngine, TtsEngine
from .jobs import Ctx, Engine
from .settings import Settings


def tone(path: Path, seconds: float = 0.5, rate: int = 24000, hz: float = 440.0) -> None:
    n = int(seconds * rate)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * hz * i / rate))) for i in range(n)))


class FakeTts(TtsEngine):
    def __init__(self, delay: float = 0.0):
        self.delay = delay

    def run(self, spec: dict, ctx: Ctx) -> dict:
        names = []
        for k, it in enumerate(spec["items"]):
            ctx.blob(spec["refs"][it["ref"]], ".wav")   # the reference really is here
            time.sleep(self.delay)
            tone(ctx.out / it["name"], 0.2 + 0.01 * len(" ".join(it["parts"])))
            names.append(it["name"])
            ctx.progress(k + 1)
        return {"files": names}


class FakeSfx(SfxEngine):
    def __init__(self, delay: float = 0.0):
        self.delay = delay

    def run(self, spec: dict, ctx: Ctx) -> dict:
        out = {}
        for k, it in enumerate(spec["items"]):
            for slot in ("video", "image"):
                if it.get(slot):
                    ctx.blob(it[slot])
            time.sleep(self.delay)
            if "fail" in str(it.get("prompt")):
                out[str(it["key"])] = {"error": "RuntimeError: asked to fail"}
            else:
                tone(ctx.out / f"{it['key']}.wav", min(2.0, float(it.get("seconds") or 1)), 44100, 220)
                out[str(it["key"])] = {"ok": True, "seconds": float(it.get("seconds") or 1)}
            ctx.progress(k + 1)
        return out


class FakeAlign(AlignEngine):
    def __init__(self, delay: float = 0.0):
        self.delay = delay

    def run(self, spec: dict, ctx: Ctx) -> dict:
        p = ctx.blob(spec["audio"], ".wav")
        with wave.open(str(p), "rb") as w:
            dur = w.getnframes() / float(w.getframerate())
        for pct in (25, 50, 100):
            time.sleep(self.delay)
            ctx.progress(pct)
        return {"language": spec.get("lang") or "en", "segments": [{"start": 0.0, "end": round(dur, 2), "text": "hello from the fake whisper"}]}


class FakePull(Engine):
    kind, lane = "pull", "io"

    def run(self, spec: dict, ctx: Ctx) -> dict:
        return {"seconds": 0, "bytes": 0}


def fake_engines(delay: float = 0.0) -> dict[str, Engine]:
    return {"tts": FakeTts(delay), "sfx": FakeSfx(delay), "align": FakeAlign(delay), "pull": FakePull()}


def mark_ready(s: Settings) -> None:
    """As if boot.sh had pulled everything."""
    s.state_dir.mkdir(parents=True, exist_ok=True)
    (s.state_dir / "pull.json").write_text(json.dumps({"started": time.time(), "finished": time.time(), "seconds": 0.1, "bytes_total": 0,
                                                       "bytes_done": 0, "files": {}, "errors": []}), encoding="utf-8")
    (s.state_dir / "boot.json").write_text(json.dumps({"stage": "ready"}), encoding="utf-8")
