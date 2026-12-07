"""The packaged app runs without a console window (PyInstaller --noconsole): an icon by the clock opens it or quits it.

Without a console there is nowhere to print, and Windows gives every console program started from here a black
window of its own. So, before anything else:
  - print() and the error output go to data/logs/app.log (the previous run's is kept as app.prev.log), which also
    tells what the app was doing when something went wrong;
  - every program started from here (FFmpeg, ComfyUI, Fish, git, ...) gets no window, and writes into that log when
    nothing else catches its output (an output nobody reads would fill up and stop the program).
Run from source (python -m app) with a console, nothing changes.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading

from . import config

_log = None


def headless() -> bool:
    return config.IS_WINDOWS and (sys.stdout is None or sys.stderr is None)


def setup() -> None:
    """Call first thing in main()."""
    global _log
    if not headless():
        return
    folder = config.DATA / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    log = folder / "app.log"
    try:
        if log.exists():
            os.replace(log, folder / "app.prev.log")
    except OSError:
        pass
    _log = open(log, "a", encoding="utf-8", errors="replace", buffering=1)
    sys.stdout = sys.stderr = _log

    flag = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    base = subprocess.Popen.__init__

    def init(self, *a, **kw):
        cmd = a[0] if a else kw.get("args")
        if (kw.get("creationflags") or 0) & 0x10 or (isinstance(cmd, str) and cmd.lstrip().lower().startswith("start ")):
            return base(self, *a, **kw)   # a window meant to be seen (CREATE_NEW_CONSOLE, `start`): the Claude sign-in
        kw["creationflags"] = (kw.get("creationflags") or 0) | flag
        if kw.get("stdin") is None:
            kw["stdin"] = subprocess.DEVNULL
        for k in ("stdout", "stderr"):
            if kw.get(k) is None:
                kw[k] = _log
        return base(self, *a, **kw)

    subprocess.Popen.__init__ = init


def tray(url: str, hello: bool = False) -> None:
    """The icon by the clock: open the app in the browser, open the log folder, quit."""
    if not headless():
        return
    try:
        import webbrowser

        import pystray
        from PIL import Image
    except Exception as e:  # noqa: BLE001 - no icon: the app still runs (quit it from Task Manager)
        print("tray:", e)
        return
    pic = config.BUNDLE / "app" / "static" / "icon.png"
    pic = pic if pic.exists() else None
    try:
        image = Image.open(pic) if pic else Image.new("RGB", (64, 64), (255, 79, 163))
    except Exception:  # noqa: BLE001
        image = Image.new("RGB", (64, 64), (255, 79, 163))

    def quit_app(icon, _item=None) -> None:
        try:
            from .setup import comfy

            comfy.stop()
        except Exception:  # noqa: BLE001
            pass
        try:
            icon.stop()
        finally:
            os._exit(0)

    def toggle_alarm(icon, _item=None) -> None:
        config.save_settings({"login_alarm": not config.get("login_alarm")})
        icon.update_menu()

    menu = pystray.Menu(
        pystray.MenuItem("Mở Video Factory", lambda icon, item: webbrowser.open(url), default=True),
        pystray.MenuItem("Mở thư mục nhật ký", lambda icon, item: os.startfile(str(config.DATA / "logs"))),  # noqa: S606
        # the spoken "Claude signed out" warning (loginalarm.py): ticked = on; the machine's other sounds are not touched
        pystray.MenuItem("Báo bằng tiếng khi Claude bị đăng xuất", toggle_alarm, checked=lambda item: bool(config.get("login_alarm"))),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Thoát Video Factory", quit_app),
    )
    icon = pystray.Icon("VideoFactory", image, "Video Factory", menu)

    def run() -> None:
        def ready(ic) -> None:
            ic.visible = True
            if hello:   # started by hand: a word by the clock instead of a browser tab
                try:
                    ic.notify("Đang chạy. Bấm đúp vào icon này để mở.", "Video Factory")
                except Exception:  # noqa: BLE001
                    pass
        icon.run(setup=ready)

    threading.Thread(target=run, daemon=True, name="tray").start()
