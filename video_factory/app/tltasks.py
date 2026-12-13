"""Long jobs started from the timeline page (an export, a Flow edit, an upload): each runs in its own thread, the page
asks how it goes. Flow jobs also take the Flow lock: one Playwright on the Flow Chrome at a time (owner, 2026-12-11:
two tools on the one Chrome broke a run), and none while a Flow tool started outside the app is running."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import traceback
import uuid
from pathlib import Path

from . import config

_tasks: dict[str, dict] = {}
_lock = threading.Lock()
FLOW = threading.Lock()


def start(kind: str, vid: int, fn, sid: str = "", flow: bool = False) -> dict:
    """fn(log, tick) -> result. Returns the task record (its id is what the page asks about)."""
    t = {"id": uuid.uuid4().hex[:10], "kind": kind, "video": vid, "shot": sid, "state": "running", "progress": 0.0,
         "log": [], "result": None, "error": "", "started": time.time(), "ended": 0}
    with _lock:
        _tasks[t["id"]] = t
        for old in sorted(_tasks.values(), key=lambda x: x["started"])[:-200]:
            _tasks.pop(old["id"], None)

    def log(m: str) -> None:
        t["log"] = (t["log"] + [f"{time.strftime('%H:%M:%S')} {m}"])[-60:]

    def tick(f: float) -> None:
        t["progress"] = max(0.0, min(1.0, float(f)))

    def run() -> None:
        try:
            if flow:
                busy = flow_busy()
                if busy:
                    raise RuntimeError(busy)
                if not FLOW.acquire(timeout=1):
                    raise RuntimeError("Flow đang bận một việc khác của app; thử lại khi nó xong")
            try:
                t["result"] = fn(log, tick)
            finally:
                if flow:
                    FLOW.release()
            t["state"], t["progress"] = "done", 1.0
        except Exception as e:  # noqa: BLE001 - the page shows it
            t["state"], t["error"] = "error", f"{type(e).__name__}: {e}"[:600]
            log("LỖI: " + t["error"])
            traceback.print_exc()
        t["ended"] = time.time()

    threading.Thread(target=run, daemon=True, name=f"tl-{kind}").start()
    return t


def get(tid: str) -> dict | None:
    return _tasks.get(tid)


def running(vid: int) -> list[dict]:
    return [t for t in _tasks.values() if t["video"] == vid and (t["state"] == "running" or time.time() - t["ended"] < 600)]


# ---------------------------------------------------------------- Flow tools (flowtools/flow_web, run as programs)

TOOLS = Path(__file__).resolve().parents[1] / "flowtools" / "flow_web"


def flow_python() -> str:
    """The Python with Playwright that drives the Flow Chrome: the setting, else the one the tools were set up with."""
    for p in (config.get("flow_python"), "D:/VideoFactory/tools/dreamina_web/venv/Scripts/python.exe", sys.executable):
        if p and Path(p).is_file():
            return str(p)
    return sys.executable


def flow_home() -> str:
    """Where the signed-in Flow Chrome profile lives (browser.py's FLOW_HOME)."""
    for p in (config.get("flow_home"), "D:/VideoFactory/tools/flow_web"):
        if p and Path(p).is_dir():
            return str(p)
    return str(TOOLS)


def flow_busy() -> str:
    """A Flow tool already running on this machine (started by hand or by another app): its name, else ""."""
    if os.name != "nt":
        return ""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Get-CimInstance Win32_Process | ? { $_.CommandLine -match 'flow_web' -and $_.CommandLine -match '\\.py' } | % { $_.CommandLine }"],
                           capture_output=True, text=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return ""
    for line in r.stdout.splitlines():
        for name in ("gen_many.py", "gen.py", "edit_image.py", "setup_assets.py", "resume_pending.py"):
            if name in line:
                return f"Flow đang chạy {name} (một công cụ khác dùng Chrome của Flow): chờ nó xong"
    return ""


def flow_run(script: str, args: list[str], log, timeout: float = 900) -> str:
    """One Flow tool, its output line by line into the task's log; returns the whole output. Never closes a window."""
    env = dict(os.environ, FLOW_HOME=flow_home(), PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    p = subprocess.Popen([flow_python(), "-X", "utf8", str(TOOLS / script), *args], cwd=str(TOOLS), env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = []
    t0 = time.time()
    for line in p.stdout:
        out.append(line.rstrip())
        log(line.rstrip()[:300])
        if time.time() - t0 > timeout:
            p.kill()
            raise RuntimeError(f"{script} quá {timeout / 60:.0f} phút")
    p.wait()
    if p.returncode:
        raise RuntimeError(f"{script}: " + " / ".join(out[-3:])[:400])
    return "\n".join(out)
