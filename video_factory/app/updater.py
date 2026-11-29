"""One-button self-update for the packaged .exe.

Checks the repo's latest GitHub release, downloads its VideoFactory.zip, and swaps the
app in place (keeping data/ and tools/). Only works when running as the frozen .exe; the
GitHub release must be public (a private repo's release assets need auth we don't ship).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

from . import config

REPO = "thanhkaiba/video_factory"  # change if the GitHub repo is renamed
_API = f"https://api.github.com/repos/{REPO}/releases/latest"

_status = {"running": False, "step": "", "percent": 0, "error": "", "done": False}


def version() -> str:
    try:
        from ._version import VERSION

        return VERSION if VERSION and "VF_VERSION" not in VERSION else "dev"
    except Exception:
        return "dev"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def check() -> dict:
    """{available, current, latest, url, note}. Never raises."""
    cur = version()
    if not is_frozen():
        return {"available": False, "current": cur, "latest": cur, "url": "", "note": "Chỉ bản .exe mới tự cập nhật được (bản chạy từ mã nguồn dùng update.bat)."}
    try:
        req = urllib.request.Request(_API, headers={"Accept": "application/vnd.github+json", "User-Agent": "VideoFactory"})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.load(r)
        tag = data.get("tag_name", "")
        asset = next((a for a in data.get("assets", []) if a.get("name", "").endswith(".zip")), None)
        avail = bool(tag) and tag != cur and asset is not None
        return {"available": avail, "current": cur, "latest": tag or cur, "url": asset["browser_download_url"] if asset else "", "note": (data.get("body") or "")[:400]}
    except Exception as e:
        return {"available": False, "current": cur, "latest": cur, "url": "", "note": f"Không kiểm tra được bản mới (mạng?): {e}"}


def trusted(url: str) -> bool:
    """Only a release asset of this app's own repository is ever downloaded and installed."""
    return url.startswith(f"https://github.com/{REPO}/releases/download/")


def status() -> dict:
    return dict(_status)


def apply_async(url: str) -> dict:
    if not _status["running"]:
        _status.update(running=True, step="Bắt đầu...", percent=0, error="", done=False)
        threading.Thread(target=_apply, args=(url,), daemon=True).start()
    return dict(_status)


def _download(url: str, out: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "VideoFactory"})
    with urllib.request.urlopen(req, timeout=60) as r, open(out, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        while True:
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            if total:
                _status["percent"] = round(got / total * 100, 1)
                _status["step"] = f"Đang tải bản mới... {_status['percent']}%"


def _apply(url: str) -> None:
    try:
        if not is_frozen():
            raise RuntimeError("Chỉ bản .exe mới tự cập nhật.")
        if not url or not trusted(url):
            raise RuntimeError("Không có địa chỉ tải bản mới hợp lệ.")
        work = config.DATA / "update"
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True, exist_ok=True)
        zip_path = work / "new.zip"
        _download(url, zip_path)
        _status.update(step="Đang giải nén...", percent=100)
        newdir = work / "new"
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(newdir)
        root = newdir if (newdir / "VideoFactory.exe").exists() else next((p.parent for p in newdir.rglob("VideoFactory.exe")), None)
        if not root or not (root / "VideoFactory.exe").exists():
            raise RuntimeError("Bản tải về không có VideoFactory.exe.")
        _status["step"] = "Đang cài và khởi động lại..."
        _spawn_swapper(root)
        _status.update(running=False, done=True, step="Đang khởi động lại — chờ vài giây rồi mở lại app.")
        try:  # ComfyUI was started by this app: stop it too so nothing is left running
            from .setup import comfy

            comfy.stop()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1.5)  # let this HTTP response flush before the process exits
        os._exit(0)  # release file locks so the swapper can overwrite the exe
    except Exception as e:  # noqa: BLE001
        _status.update(running=False, error=str(e)[:300])


def _spawn_swapper(new_root: Path) -> None:
    """A tiny detached script that waits for this process to exit, copies the new files over
    the app folder (keeping data/ and tools/), and relaunches the app."""
    app_dir = config.BASE
    pid = os.getpid()
    bat = config.DATA / "update" / "swap.bat"
    bat.write_text(
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        "set n=0\r\n"
        ":wait\r\n"
        # The exe is locked while the old copy runs: appending nothing to it only succeeds once it has exited.
        f'2>nul (>>"{app_dir}\\VideoFactory.exe" echo off) && goto copy\r\n'
        "set /a n+=1\r\n"
        f"if %n%==20 taskkill /PID {pid} /F >nul 2>&1\r\n"
        "if %n% GEQ 60 goto copy\r\n"
        "ping -n 2 127.0.0.1 >nul\r\n"
        "goto wait\r\n"
        ":copy\r\n"
        f'robocopy "{new_root}" "{app_dir}" /E /XD data tools /R:5 /W:2 /NFL /NDL /NJH /NJS /NP >nul\r\n'
        f'start "" "{app_dir}\\VideoFactory.exe"\r\n',
        encoding="utf-8",
    )
    # One hidden console for the whole script. A fully detached cmd has none, so every command it
    # ran (tasklist, find, ping) popped up its own black window.
    subprocess.Popen(["cmd", "/c", str(bat)], creationflags=0x08000000 | 0x00000200, close_fds=True)  # NO_WINDOW | NEW_GROUP
