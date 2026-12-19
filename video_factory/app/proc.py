"""Subprocess helpers."""
from __future__ import annotations

import json
import subprocess
import threading

from . import config


class ProcError(RuntimeError):
    pass


class Cancelled(BaseException):
    """The work of this thread was cancelled (or put on hold). Not an Exception on purpose: the many
    "skip this optional step if it fails" handlers must not swallow it."""


# Stopping work that is in the middle of a long step. The thread that does the work registers every
# program it starts; abort(thread) marks the thread and kills those programs at once, and the thread
# raises Cancelled at its next check() - right after the killed program returns.
_lock = threading.Lock()
_live: dict[int, set] = {}
_aborted: set[int] = set()


class tracked:
    """with tracked(popen): ...  - the process is killed if this thread's work is aborted meanwhile."""

    def __init__(self, p: subprocess.Popen):
        self.p, self.owner = p, threading.get_ident()

    def __enter__(self):
        with _lock:
            _live.setdefault(self.owner, set()).add(self.p)
            late = self.owner in _aborted
        if late:
            kill(self.p)
        return self.p

    def __exit__(self, *exc):
        with _lock:
            _live.get(self.owner, set()).discard(self.p)
        return False


def kill(p: subprocess.Popen) -> None:
    """Stop a program and everything it started (on Windows a CLI is cmd.exe -> node: killing only the shim leaves node running)."""
    try:
        if config.IS_WINDOWS:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
        p.kill()
    except Exception:  # noqa: BLE001 - already gone
        pass


def abort(ident: int) -> int:
    """Mark a thread's work as cancelled and kill the programs it is waiting for. Returns how many were killed."""
    with _lock:
        _aborted.add(ident)
        procs = list(_live.get(ident, ()))
    for p in procs:
        kill(p)
    return len(procs)


def clear(ident: int) -> None:
    with _lock:
        _aborted.discard(ident)


def check() -> None:
    if threading.get_ident() in _aborted:
        raise Cancelled()


# The app runs windowless (pythonw): every console program it starts (Claude Code through cmd, ffmpeg) got a terminal window
# of its own - Tập 5's director, three parts at a time, opened empty "claude" windows on the owner's screen (2026-12-09)
NO_WINDOW = 0x08000000 if config.IS_WINDOWS else 0   # CREATE_NO_WINDOW


def call(cmd: list[str], cwd=None, timeout: float | None = None, stdin: str | None = None, env: dict | None = None) -> subprocess.CompletedProcess:
    """Like subprocess.run(capture_output=True, text=True), but the program stops when the work is cancelled."""
    check()
    p = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", env=env,
                         creationflags=NO_WINDOW)
    with tracked(p):
        try:
            out, err = p.communicate(stdin, timeout=timeout)
        except subprocess.TimeoutExpired:
            kill(p)
            try:
                p.communicate(timeout=10)
            except Exception:  # noqa: BLE001
                pass
            raise
        except BaseException:
            kill(p)
            raise
    check()
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)


def run(cmd: list[str], cwd=None, timeout: float | None = None) -> str:
    if not cmd or not cmd[0]:
        raise ProcError("Thiếu FFmpeg. Vào trang Hệ thống để cài.")
    try:
        p = call(cmd, cwd=cwd, timeout=timeout)
    except FileNotFoundError as e:
        raise ProcError(f"Không tìm thấy chương trình: {cmd[0]}") from e
    if p.returncode != 0:
        raise ProcError(f"Lệnh lỗi ({p.returncode}): {' '.join(map(str, cmd[:3]))} ...\n{(p.stderr or p.stdout)[-1500:]}")
    return p.stdout


def media_duration(path) -> float:
    """Seconds of a media file. A plain WAV is read from its header: an FFprobe start costs 2-5 s on a busy Windows PC
    (2026-12-19: 426 voice files held a video 18 minutes between its voice and its music while the GPU waited)."""
    if str(path).lower().endswith(".wav"):
        try:
            import wave

            with wave.open(str(path), "rb") as w:
                if w.getframerate() > 0 and w.getnframes() > 0:
                    return w.getnframes() / float(w.getframerate())
        except (wave.Error, EOFError, OSError):
            pass   # not plain PCM (float, extensible header): FFprobe below
    out = run([config.find_tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)])
    return float(json.loads(out)["format"]["duration"])
