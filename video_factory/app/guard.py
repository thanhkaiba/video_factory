"""The app's keeper: a process of its own, outside the app, that brings back an app which no longer answers.

The owner, 2026-12-10, after the 4090's app took connections and answered none for 25 minutes (someone there had to
restart the machine): "app nên có 1 tiến trình riêng, recovery gì đó để xử lý việc này". A thread inside the app
cannot do it: whatever holds the app may hold that thread too, and a process cannot restart itself.

The app starts one keeper (`VideoFactory.exe --guard <pid> <port>`, or `python -m app --guard ...` from source). It asks
http://127.0.0.1:<port>/api/alive every PERIOD seconds, through the app's own request threads:
  - the app gone (closed by the owner, by an update's swap, or crashed): the keeper goes too. It only handles a hang;
  - no answer for HANG_S in a row, or none at all for FIRST_S since the keeper began (a slow first start is not a
    hang; an app stuck while starting is - the first trial froze it before its first answer and the keeper waited
    forever): the app is stopped and started again, hidden (--background), and this keeper ends: the new app starts its own. The app's own
    watch (app/hangwatch.py) has by then written every thread's stack to data/logs/hang-*.txt, for the cause;
  - at most MAX_RESTARTS in an hour (data/logs/guard.json): an app that hangs again and again is left as it is and
    said so in data/logs/guard.log, rather than restarted forever.
Only the app's own process is stopped, never what it started: ComfyUI keeps drawing (for this machine or the one
borrowing it) and the new app finds it running. A video being made goes back to the queue with its finished steps
kept, as after any restart; a hung app was not making it anyway."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

PERIOD = 20.0
ASK_S = 20.0
HANG_S = 180.0
FIRST_S = 600.0   # never answered at all since the keeper began: stuck while starting (a slow first start takes less)
MAX_RESTARTS = 3


def _log_dir() -> Path:
    from . import config

    d = config.DATA / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def say(msg: str) -> None:
    try:
        with open(_log_dir() / "guard.log", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except OSError:
        pass


def alive(pid: int) -> bool:
    """Is the process `pid` still running?"""
    if os.name == "nt":
        import ctypes

        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        try:
            return bool(k.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259   # STILL_ACTIVE
        finally:
            k.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def answers(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/alive", timeout=ASK_S) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def restarts_left(now: float | None = None) -> int:
    now = time.time() if now is None else now
    try:
        done = json.loads((_log_dir() / "guard.json").read_text(encoding="utf-8")).get("restarts") or []
    except (OSError, ValueError):
        done = []
    return MAX_RESTARTS - sum(1 for t in done if now - float(t) < 3600)


def _count_restart(now: float) -> None:
    f = _log_dir() / "guard.json"
    try:
        done = json.loads(f.read_text(encoding="utf-8")).get("restarts") or []
    except (OSError, ValueError):
        done = []
    done = [t for t in done if now - float(t) < 3600] + [now]
    f.write_text(json.dumps({"restarts": done}), encoding="utf-8")


def command() -> list[str]:
    """How the app is started again: hidden, as Windows starts it at sign-in."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--background"]
    return [sys.executable, "-m", "app", "--background"]


def stop(pid: int) -> None:
    if os.name == "nt":   # the app's process only (no /T): ComfyUI and the rest it started keep running
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    else:
        os.kill(pid, 9)
    end = time.time() + 30
    while alive(pid) and time.time() < end:
        time.sleep(0.5)


def launch(cmd: list[str], cwd: str) -> None:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags, close_fds=True)


def watch(pid: int, port: int, *, ask=answers, running=alive, kill=stop, start=launch, sleep=time.sleep, clock=time.time,
          cmd: list[str] | None = None, cwd: str = "") -> str:
    """The keeper's loop. Returns why it ended: "gone" (the app went by itself), "restarted", "given_up"."""
    seen_ok, since, began = False, None, clock()
    while True:
        sleep(PERIOD)
        if not running(pid):
            say(f"app (pid {pid}) đã tắt: người giữ app dừng theo.")
            return "gone"
        if ask(port):
            if since is not None:
                say(f"app trả lời lại sau {clock() - since:.0f} s không trả lời.")
            seen_ok, since = True, None
            continue
        since = since if since is not None else clock()
        if (clock() - since < HANG_S) if seen_ok else (clock() - began < FIRST_S):
            continue   # (not yet answered once: still starting, up to FIRST_S)
        if restarts_left(clock()) <= 0:
            say(f"app không trả lời đã {clock() - since:.0f} s nhưng đã khởi động lại {MAX_RESTARTS} lần trong 1 giờ: để nguyên, cần người xem.")
            return "given_up"
        say(f"app (pid {pid}) không trả lời đã {clock() - since:.0f} s: tắt app và mở lại (ComfyUI giữ nguyên).")
        _count_restart(clock())
        kill(pid)
        if running(pid):
            say("không tắt được app: để nguyên.")
            return "given_up"
        start(cmd or command(), cwd or str(Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent))
        say("đã mở lại app.")
        return "restarted"


def spawn(port: int) -> None:
    """Called by the app once it is up: its keeper, started as a process of its own."""
    if os.environ.get("VF_NO_GUARD"):
        return
    me = os.getpid()
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "--guard", str(me), str(port)]
        cwd = str(Path(sys.executable).parent)
    else:
        cmd = [sys.executable, "-m", "app", "--guard", str(me), str(port)]
        cwd = str(Path(__file__).resolve().parent.parent)
    try:
        launch(cmd, cwd)
    except OSError as e:
        say(f"không mở được người giữ app: {e}")


def main(argv: list[str]) -> None:
    """`--guard <pid> <port>`: run as the keeper."""
    i = argv.index("--guard")
    pid, port = int(argv[i + 1]), int(argv[i + 2])
    say(f"người giữ app bắt đầu: app pid {pid}, cổng {port}.")
    try:
        watch(pid, port)
    except Exception as e:  # noqa: BLE001
        say(f"người giữ app lỗi: {e}")
