"""Copyrighted music under a dubbed film: find the stretches with music, ask a recognition service which of them are
a known recording, and take the music out of only those (muted, or another track from data/music in its place).

The owner (2026-12-14): "check music phim gốc mà dính bản quyền thì replace hoặc ẩn music đoạn đó". Facebook's and
YouTube's matchers look for known recordings; a film's own score that no catalogue holds is left as it is.

Recognition: AudD (setting audd_token, used first: the owner signed up there after ACRCloud blocked the account) or
ACRCloud's identify API (settings acr_host / acr_key / acr_secret). Without a key, or when a check fails, a stretch counts as copyrighted (safe).
The music is found in the separator's instrumental stem (no speech in it), the sample sent is that stem as well.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import subprocess
import time
import wave
from pathlib import Path

import numpy as np

from .. import config

HOP = 0.5          # seconds per loudness frame
LOUD_DB = -38.0    # instrumental louder than this = music (or effects) playing
MIN_SPAN = 4.0     # shorter stretches are effects, not music
JOIN = 2.0         # gaps shorter than this inside music are bridged
SAMPLE = 10.0      # seconds sent for one recognition, from the middle of its piece
PIECE = 20.0       # a long stretch is checked in pieces of at most this many seconds
MIN_SCORE = 70     # ACRCloud's score (0-100) taken as a match
RAMP = 0.3         # seconds the music fades out/in around a copyrighted stretch


def _frames(samples: np.ndarray, rate: int) -> np.ndarray:
    n = int(HOP * rate)
    k = len(samples) // n
    if k == 0:
        return np.zeros(0)
    x = samples[: k * n].reshape(k, n)
    return 20 * np.log10(np.sqrt((x ** 2).mean(axis=1)) + 1e-9)


def music_spans(instrumental: np.ndarray, rate: int) -> list[tuple[float, float]]:
    """[(start, end)] seconds where the instrumental stem holds music: loud for at least MIN_SPAN, small gaps bridged."""
    loud = _frames(instrumental, rate) > LOUD_DB
    spans: list[list[float]] = []
    for i, on in enumerate(loud):
        if not on:
            continue
        t = i * HOP
        if spans and t - spans[-1][1] <= JOIN:
            spans[-1][1] = t + HOP
        else:
            spans.append([t, t + HOP])
    return [(round(a, 2), round(b, 2)) for a, b in spans if b - a >= MIN_SPAN]


def chunks(span: tuple[float, float]) -> list[tuple[float, float]]:
    """A stretch cut into pieces of at most PIECE seconds, each checked on its own: a film's music often runs the
    whole episode, and only the piece where a known song plays should go."""
    a, b = span
    n = max(1, int(np.ceil((b - a) / PIECE)))
    step = (b - a) / n
    return [(round(a + step * i, 2), round(a + step * (i + 1), 2)) for i in range(n)]


def _wav_bytes(samples: np.ndarray, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())
    return buf.getvalue()


def keys() -> tuple[str, ...] | None:
    """("audd", token) or (host, key, secret) of ACRCloud; None without a recognition key."""
    token = str(config.get("audd_token") or "").strip()
    if token:
        return ("audd", token)
    host, key, secret = (str(config.get(k) or "").strip() for k in ("acr_host", "acr_key", "acr_secret"))
    return (host.removeprefix("https://").removeprefix("http://").strip("/"), key, secret) if host and key and secret else None


def identify_audd(sample: bytes, token: str) -> list[dict]:
    """AudD: the recording in one sample, [{title, artists, score}] ([] when none; AudD gives no score, a match is
    100). Raises on a failed call."""
    import requests

    r = requests.post("https://api.audd.io/", timeout=40, data={"api_token": token}, files={"file": ("sample.wav", sample, "audio/wav")})
    r.raise_for_status()
    body = r.json()
    if body.get("status") != "success":
        err = body.get("error") or {}
        raise RuntimeError(f"AudD {err.get('error_code')}: {err.get('error_message')}")
    m = body.get("result")
    return [{"title": m.get("title", ""), "artists": m.get("artist", ""), "score": 100}] if m else []


def identify(sample: bytes, creds: tuple[str, ...]) -> list[dict]:
    """The known recordings in one sample, [{title, artists, score}]; [] when none. Raises on a failed call."""
    if creds[0] == "audd":
        return identify_audd(sample, creds[1])
    import requests

    host, key, secret = creds
    ts = str(int(time.time()))
    to_sign = "\n".join(("POST", "/v1/identify", key, "audio", "1", ts))
    sig = base64.b64encode(hmac.new(secret.encode(), to_sign.encode(), hashlib.sha1).digest()).decode()
    r = requests.post(f"https://{host}/v1/identify", timeout=30, files={"sample": ("sample.wav", sample, "audio/wav")},
                      data={"access_key": key, "sample_bytes": str(len(sample)), "timestamp": ts, "signature": sig,
                            "data_type": "audio", "signature_version": "1"})
    r.raise_for_status()
    body = r.json()
    code = (body.get("status") or {}).get("code")
    if code == 1001:   # no result
        return []
    if code != 0:
        raise RuntimeError(f"ACRCloud {code}: {(body.get('status') or {}).get('msg')}")
    return [{"title": m.get("title", ""), "artists": ", ".join(a.get("name", "") for a in m.get("artists") or []),
             "score": int(m.get("score") or 0)} for m in (body.get("metadata") or {}).get("music") or []]


def _norm(title: str) -> str:
    return "".join(ch for ch in str(title).casefold() if ch.isalnum())


def check(instrumental: np.ndarray, rate: int, cache: Path, log=print, ask=identify) -> list[dict]:
    """Every music stretch with its verdict: [{start, end, claimed, found: [...], why}]. Kept in `cache`."""
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    creds = keys()
    out = []
    for span in (p for whole in music_spans(instrumental, rate) for p in chunks(whole)):
        row = {"start": span[0], "end": span[1], "claimed": False, "found": [], "why": ""}
        if not creds:
            row.update(claimed=True, why="chưa có khoá nhận dạng nhạc (AudD/ACRCloud) nên coi là có bản quyền")
        else:
            def sample(at: float) -> bytes:
                a = max(0, int((at - SAMPLE / 2) * rate))
                return _wav_bytes(instrumental[a: a + int(SAMPLE * rate)], rate)
            try:
                if creds[0] == "audd":
                    # AudD gives no score and answers even a plain tone with some song (seen 2026-12-14): a match
                    # counts only when two samples from different places of the piece name the same recording
                    first = ask(sample(span[0] + (span[1] - span[0]) / 3), creds)
                    second = ask(sample(span[0] + 2 * (span[1] - span[0]) / 3), creds) if first else []
                    same = {_norm(m["title"]) for m in second}
                    hits = [m for m in first if _norm(m["title"]) in same]
                else:
                    hits = [m for m in ask(sample((span[0] + span[1]) / 2), creds) if m["score"] >= MIN_SCORE]
            except Exception as e:  # noqa: BLE001 - a failed check counts as copyrighted
                hits = None
                row.update(claimed=True, why=f"không kiểm tra được ({str(e)[:80]}) nên coi là có bản quyền")
            if hits:
                row.update(claimed=True, found=hits, why="khớp bài: " + "; ".join(f"{m['title']} - {m['artists']}" for m in hits[:2]))
        out.append(row)
        mm = lambda s: f"{int(s // 60)}:{int(s % 60):02d}"  # noqa: E731
        log(f"Nhạc {mm(span[0])}–{mm(span[1])}: " + (row["why"] if row["claimed"] else "không thấy bài có bản quyền, giữ nguyên"))
    cache.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def envelope(n: int, rate: int, spans: list[dict]) -> np.ndarray:
    """1 where the original music stays, 0 inside a copyrighted stretch, short fades between."""
    g = np.ones(n, dtype=np.float32)
    r = max(1, int(RAMP * rate))
    for s in spans:
        if not s.get("claimed"):
            continue
        a, b = max(0, int(s["start"] * rate)), min(n, int(s["end"] * rate))
        if b <= a:
            continue
        g[a:b] = 0.0
        lo = max(0, a - r)
        g[lo:a] = np.minimum(g[lo:a], np.linspace(1, 0, a - lo, dtype=np.float32))
        hi = min(n, b + r)
        g[b:hi] = np.minimum(g[b:hi], np.linspace(0, 1, hi - b, dtype=np.float32))
    return g


def decode(path: Path, rate: int) -> np.ndarray:
    """Any audio file as float mono samples at `rate`."""
    from .dub import _ff

    p = subprocess.run([_ff(), "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"],
                       stdin=subprocess.DEVNULL, capture_output=True, check=True)
    return np.frombuffer(p.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def replacement(n: int, rate: int, seed: int) -> np.ndarray | None:
    """A track from data/music, looped to n samples, or None when the library is empty."""
    from . import music

    track = music.from_library("dramatic", seed) or music.from_library("", seed)
    if not track:
        return None
    x = decode(track, rate)
    if not len(x):
        return None
    return np.tile(x, n // len(x) + 1)[:n]
