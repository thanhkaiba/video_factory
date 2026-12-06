"""Says out loud, on this machine's speakers, that Claude Code is signed out here, so whoever sits near it signs in
again. The people named are the managers of the owner's channels on the portal (the part of their email before
the @). Said every 10 minutes, only while Claude Code is installed and has no sign-in: none handed out by
the server, no login saved on this machine, or the last call refused for want of one.
"""
from __future__ import annotations

import base64
import os
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path

from . import config

EVERY = 10 * 60          # between two warnings (the owner: every 10 minutes)
LOOK = 2 * 60            # how often the sign-in is looked at
_state = {"said": 0.0, "refused": 0.0, "names": ("", 0.0)}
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


def _names() -> str:
    """The managers of the channels on the portal, by the part of their email before the @ (looked up hourly)."""
    names, at = _state["names"]
    if time.time() - at < 3600:
        return names
    found: list[str] = []
    try:
        from . import cloud
        cfg = cloud._settings()
        base = f"{cfg['url']}/vf/{urllib.parse.quote(cfg['uid'], safe='')}"
        keys = cloud._db("GET", f"{base}/channels", params={"shallow": "true"}) or {}
        for k in list(keys)[:30]:
            for who in (cloud._db("GET", f"{base}/channels/{urllib.parse.quote(k, safe='')}/managers", params={"shallow": "true"}) or {}):
                local = str(who).split("@")[0].strip()
                if local and local not in found:
                    found.append(local)
    except Exception:  # noqa: BLE001 - not paired, offline: the warning is said without names
        pass
    names = ", ".join(found[:4])
    _state["names"] = (names, time.time())
    return names


def _machine() -> str:
    try:
        from . import cloud
        return str(config.get("cloud_worker_name") or cloud.worker_id())
    except Exception:  # noqa: BLE001
        return os.environ.get("COMPUTERNAME", "này")


def say(vi: str, en: str) -> None:
    """Three warning chimes, then the sentence: in a Vietnamese voice when Windows has one, else in English."""
    if os.name != "nt":
        return
    esc = lambda s: s.replace("'", "''")  # noqa: E731
    ps = ("Add-Type -AssemblyName System.Speech;"
          "1..3 | ForEach-Object { [System.Media.SystemSounds]::Exclamation.Play(); Start-Sleep -Milliseconds 700 };"
          "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Volume = 100; $s.Rate = -1;"
          "$v = $s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'vi-VN' } | Select-Object -First 1;"
          f"if ($v) {{ $s.SelectVoice($v.VoiceInfo.Name); $t = '{esc(vi)}' }} else {{ $t = '{esc(en)}' }};"
          "$s.Speak($t); Start-Sleep -Milliseconds 800; $s.Speak($t)")
    enc = base64.b64encode(ps.encode("utf-16-le")).decode()
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", enc],
                       timeout=120, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:  # noqa: BLE001 - no speakers, no PowerShell: nothing more to do
        pass


def _maybe_say() -> None:
    from . import llm
    if not llm._exe("claude"):
        return
    out = not signed_in() or time.time() - _state["refused"] < LOOK * 2
    if not out:
        return
    with _lock:
        if time.time() - _state["said"] < EVERY:
            return
        _state["said"] = time.time()
    who, m = _names(), _machine()
    vi = f"{who + ' ơi. ' if who else ''}Máy {m} đã bị đăng xuất Claude. Hãy mở cửa sổ lệnh, gõ claude, rồi đăng nhập lại bằng tài khoản Claude của máy này."
    en = f"{who + '. ' if who else ''}Claude is signed out on machine {m}. Please open a terminal, type claude, and sign in again."
    say(vi, en)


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
