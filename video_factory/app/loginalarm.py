"""Says out loud, on this machine's speakers, that Claude Code is signed out here, so whoever sits near it signs in
again: a warning recorded once in Vietnamese ("Ối anh Hùng ơi! Máy 4090 oẳng rồi! Login lại Claude đi anh ơi!"), every
10 minutes, only while Claude Code is installed and has no sign-in: none handed out by the server, no login saved
on this machine, or the last call refused for want of one.
"""
from __future__ import annotations

import base64
import os
import subprocess
import threading
import time
from pathlib import Path

from . import config

EVERY = 10 * 60          # between two warnings (the owner: every 10 minutes)
LOOK = 2 * 60            # how often the sign-in is looked at
_state = {"said": 0.0, "refused": 0.0}
_lock = threading.Lock()


def _claude_home() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude"))


def signed_in() -> bool:
    """A sign-in Claude Code can use here: one the server hands out, or the machine's own saved login."""
    if str(config.get("claude_code_token") or "").strip():
        return True
    if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") or os.environ.get("ANTHROPIC_API_KEY"):
        return True
    return (_claude_home() / ".credentials.json").is_file()


def refused() -> None:
    """A Claude Code call was refused for want of a sign-in (also with the machine's own login): warn now."""
    _state["refused"] = time.time()
    threading.Thread(target=_maybe_say, daemon=True).start()


SOUNDS = Path(__file__).parent / "static" / "sounds"  # made once with Rơm Vàng's ElevenLabs narrator


def _sound() -> Path | None:
    """This machine's warning: "Ối anh Hùng ơi! Máy 4090 oẳng rồi! Login lại Claude đi anh ơi! Toang rồi!" (4090 or
    5070, by the machine's name or its graphics card); None on any other machine."""
    seen = str(config.get("cloud_worker_name") or "") + " " + os.environ.get("COMPUTERNAME", "")
    try:
        seen += " " + subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True,
                                     timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except Exception:  # noqa: BLE001
        pass
    for k in ("4090", "5070"):   # only anh Hùng's two machines speak (the owner's choice); any other stays quiet
        if k in seen and (SOUNDS / f"claude_out_{k}.wav").is_file():
            return SOUNDS / f"claude_out_{k}.wav"
    return None


def say() -> None:
    """Three warning chimes, then this machine's warning twice; nothing on a machine other than the 4090 and the 5070."""
    wav = _sound() if os.name == "nt" else None
    if not wav:
        return
    w = str(wav).replace("'", "''")
    ps = ("1..3 | ForEach-Object { [System.Media.SystemSounds]::Exclamation.Play(); Start-Sleep -Milliseconds 600 };"
          f"$p = New-Object System.Media.SoundPlayer('{w}'); $p.PlaySync(); Start-Sleep -Milliseconds 700; $p.PlaySync()")
    enc = base64.b64encode(ps.encode("utf-16-le")).decode()
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", enc],
                       timeout=120, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:  # noqa: BLE001 - no speakers, no PowerShell: nothing more to do
        pass


def _maybe_say() -> None:
    from . import llm
    if not config.get("login_alarm"):   # off unless asked for (it spammed the 4090 and the 5070, 2026-12-07)
        return
    if not llm._exe("claude"):
        return
    out = not signed_in() or time.time() - _state["refused"] < LOOK * 2
    if not out:
        return
    with _lock:
        if time.time() - _state["said"] < EVERY:
            return
        _state["said"] = time.time()
    say()


def _loop() -> None:
    time.sleep(60)
    while True:
        try:
            _maybe_say()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(LOOK)


def start() -> None:
    threading.Thread(target=_loop, daemon=True, name="login-alarm").start()
