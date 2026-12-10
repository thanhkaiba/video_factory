"""nvidia-smi, asked so that it can never hold the app.

subprocess.run(..., timeout=10) is not a bound on Windows: on the timeout it kills the program and then waits for its
output again with no limit. An nvidia-smi stuck in the graphics driver (a card at 100% for minutes) does not die, so
that second wait never ends. Every page asking the card's numbers (the machines board, a peer's /api/peer card, the
GPU panel every ~10 s) then held one more of the app's 40 request threads, until none was left and the app answered
nobody (the 4090, 2026-12-10 21:16-21:40: connections taken, never answered, ComfyUI fine).

Here: one nvidia-smi at a time (the others get None at once instead of starting a second one), and one that does not
answer in time is killed and left behind, never waited for again; for a minute after that nobody asks it."""
from __future__ import annotations

import shutil
import subprocess
import threading
import time

_one = threading.Lock()
_quiet = {"until": 0.0}
REST = 60.0


def query(fields: str, timeout: float = 10, units: bool = False) -> str | None:
    """`nvidia-smi --query-gpu=<fields> --format=csv,noheader[,nounits]`'s output, or None: no NVIDIA card, another
    caller is asking right now, or it did not answer (then it is not asked again for a minute)."""
    exe = shutil.which("nvidia-smi")
    if not exe or time.time() < _quiet["until"]:
        return None
    if not _one.acquire(blocking=False):
        return None
    try:
        fmt = "csv,noheader" if units else "csv,noheader,nounits"
        p = subprocess.Popen([exe, f"--query-gpu={fields}", f"--format={fmt}"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            out, _ = p.communicate(timeout=timeout)
            return out
        except subprocess.TimeoutExpired:
            _quiet["until"] = time.time() + REST
            try:
                p.kill()   # and not waited for: a program stuck in the driver may never go
            except OSError:
                pass
            print(f"[gpu] nvidia-smi không trả lời sau {timeout:.0f} s: bỏ nó lại, {REST:.0f} s tới không hỏi card nữa.")
            return None
    except OSError:
        return None
    finally:
        _one.release()
