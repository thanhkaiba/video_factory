"""Fish Audio S2 Pro on this machine: its code, its own Python environment, the weights, and its server.

Installed under tools/engines/fish/ (src = the fish-speech code at a fixed commit, src/.venv made by uv the way
the project documents, src/checkpoints/s2-pro = the weights). The server (tools/api_server.py) is started
when a voice is needed and stopped when the reading is done, so the card is free again for pictures.

The project lists Linux and WSL as supported; nothing in its code is tied to Linux, so it is offered on
Windows too, as an experiment. It asks for a 24 GB card: on a smaller one it may not load.
"""
from __future__ import annotations

import subprocess
import time
import urllib.parse
from pathlib import Path

from .. import config, http

COMMIT = "0f8a12e8a651062fdee9c33a894bdccd3a8513f1"  # fish-speech main, 30 Oct 2026: the code these calls were written against
ROOT = config.TOOLS / "engines" / "fish"
SRC = ROOT / "src"
WEIGHTS = SRC / "checkpoints" / "s2-pro"
LOG_FILE = config.DATA / "fish_server.log"
_proc: subprocess.Popen | None = None


def python_exe() -> Path:
    return SRC / ".venv" / ("Scripts/python.exe" if config.IS_WINDOWS else "bin/python")


def installed() -> bool:
    return python_exe().exists() and (WEIGHTS / "codec.pth").exists() and (SRC / "tools" / "api_server.py").exists()


def url() -> str:
    return str(config.get("fish_url") or "http://127.0.0.1:8080").rstrip("/")


def alive() -> bool:
    try:
        http.request(url() + "/v1/health", timeout=3)
        return True
    except http.HttpError:
        return False


def local() -> bool:
    """True when the configured server is this machine's own (the one this module may start)."""
    return (urllib.parse.urlparse(url()).hostname or "") in ("127.0.0.1", "localhost")


def tail(n: int = 12) -> str:
    try:
        return "\n".join(LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()[-n:])
    except OSError:
        return ""


def start() -> None:
    global _proc
    if alive() or (_proc and _proc.poll() is None):
        return
    port = urllib.parse.urlparse(url()).port or 8080
    cmd = [str(python_exe()), "tools/api_server.py", "--listen", f"127.0.0.1:{port}", "--llama-checkpoint-path", "checkpoints/s2-pro",
           "--decoder-checkpoint-path", "checkpoints/s2-pro/codec.pth", "--decoder-config-name", "modded_dac_vq"]
    log = open(LOG_FILE, "w", encoding="utf-8", errors="replace")
    flags = 0x08000000 if config.IS_WINDOWS else 0  # no console window
    _proc = subprocess.Popen(cmd, cwd=SRC, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=flags)


def stop() -> None:
    """Stop the server this app started (a server someone else runs is left alone)."""
    global _proc
    if _proc and _proc.poll() is None:
        try:
            if config.IS_WINDOWS:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(_proc.pid)], stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
            _proc.terminate()
            _proc.wait(timeout=15)
        except Exception:  # noqa: BLE001
            pass
    _proc = None


def ensure(log=print, wait: float = 600) -> None:
    """Make sure a Fish server answers: start this machine's own when it is installed and none is running.
    Loading the model takes a minute or more; a card that is too small shows here as the server dying."""
    if alive():
        return
    if not (local() and installed()):
        raise RuntimeError("Không kết nối được máy chủ Fish ở " + url() + (". Máy này chưa cài Fish S2 Pro (trang Hệ thống)." if local() else "."))
    log("Bật Fish S2 Pro (nạp model lên card, mất một hai phút)...")
    start()
    t0 = time.time()
    while time.time() - t0 < wait:
        if alive():
            return
        if _proc is None or _proc.poll() is not None:
            why = tail()
            hint = " Card đồ họa không đủ bộ nhớ cho model này (cần khoảng 24 GB)." if "out of memory" in why.lower() or "CUDA" in why and "memory" in why.lower() else ""
            raise RuntimeError("Fish S2 Pro không khởi động được." + hint + "\n" + why[-900:])
        time.sleep(2)
    stop()
    raise RuntimeError("Fish S2 Pro nạp quá lâu chưa xong (10 phút). Xem data/fish_server.log.")
