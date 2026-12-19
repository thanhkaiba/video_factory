"""Start/stop a local ComfyUI as a child process."""
from __future__ import annotations

import shlex
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

from .. import config
from ..pipeline import images

_proc: subprocess.Popen | None = None
LOG_FILE = config.DATA / "comfyui.log"


def python_exe() -> Path | None:
    d = config.comfy_dir()
    cands = [
        d / ".venv" / ("Scripts/python.exe" if config.IS_WINDOWS else "bin/python"),
        d / "venv" / ("Scripts/python.exe" if config.IS_WINDOWS else "bin/python"),
        d.parent / "python_embeded" / "python.exe",  # official Windows portable build
    ]
    return next((c for c in cands if c.exists()), None)


def installed() -> bool:
    return (config.comfy_dir() / "main.py").exists() and python_exe() is not None


def models_dir() -> Path:
    return config.comfy_dir() / "models"


def start() -> None:
    global _proc
    if config.rented():   # "GPU thuê": ComfyUI runs on the rented machine, never here (it is rented by ensure_running only)
        return
    if images.comfy_alive() or (_proc and _proc.poll() is None):
        return
    if not installed():
        raise images.ImageError("ComfyUI chưa được cài. Vào trang Hệ thống để cài, hoặc nhập địa chỉ ComfyUI có sẵn ở trang Cài đặt.")
    port = urlparse(config.get("comfy_url")).port or 8188
    cmd = [str(python_exe()), "main.py", "--port", str(port), *(a.strip('"') for a in shlex.split(config.get("comfy_extra_args") or "", posix=not config.IS_WINDOWS))]
    log = open(LOG_FILE, "w", encoding="utf-8", errors="replace")
    _proc = subprocess.Popen(cmd, cwd=config.comfy_dir(), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)


def _was_up() -> Path:
    return config.DATA / "comfy_was_up.flag"


def stop_for_update() -> None:
    """Stopped before an update installs (its files freed); remembered if it was running, to start it again after."""
    try:
        if images.comfy_alive():
            _was_up().write_text("1", encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    stop()


def resume_after_update(wait: bool = True) -> bool:
    """At startup: ComfyUI ran before the update that restarted the app - it runs again (in the background)."""
    f = _was_up()
    if not f.exists():
        return False
    f.unlink(missing_ok=True)
    if config.rented():
        return False

    def go() -> None:
        try:
            ensure_running(log=lambda m: print("[comfy] " + str(m)))
        except Exception as e:  # noqa: BLE001
            print(f"[comfy] không bật lại được sau cập nhật: {e}")

    if wait:
        import threading

        threading.Thread(target=go, daemon=True).start()
    else:
        go()
    return True


def stop() -> None:
    global _proc
    if _proc and _proc.poll() is None:
        _proc.terminate()
    _proc = None


def free_memory() -> None:
    """ComfyUI's models taken off the graphics card (loaded again by its next picture), so another engine has the room."""
    if images.comfy_alive():
        from .. import http

        http.request(config.get("comfy_url").rstrip("/") + "/free", method="POST", body={"unload_models": True, "free_memory": True}, timeout=30)


def ensure_running(log=print, features: set[str] | None = None) -> None:
    """ComfyUI answering. With "GPU thuê": a rented machine up (rented now if there is none) with the models of
    `features` (default: the pictures'; the music step asks for {"music"}): they may still be coming in the background."""
    if config.rented():
        from .. import rent

        try:
            rent.ensure(log, set(features or {"images"}))
        except rent.RentError as e:
            raise images.ImageError(str(e)) from e
        return
    if config.get("peer_only"):   # the step is drawn on the owner's other machines, never here: their ComfyUI is started
        return                    # by lending (peers.lease) and each picture waits for one (images.drawing_on)
    with _start_lock:   # several videos drawing side by side (a picture batch) start this machine's ComfyUI once
        _ensure_local(log)


_start_lock = threading.Lock()


def _ensure_local(log) -> None:
    if images.comfy_alive():
        return
    if not installed():
        raise images.ImageError(
            "Nguồn ảnh đang là ComfyUI (chạy trên máy này) nhưng máy chưa cài ComfyUI. "
            "Nếu card đồ họa yếu (dưới 8 GB): vào trang Kết nối nhập API key (vd Replicate), rồi ở Cài đặt chọn \"Nguồn ảnh\" là nhà cung cấp đó. "
            "Nếu muốn chạy trên máy: cài ComfyUI và model ở trang Hệ thống. Xong bấm Thử lại."
        )
    if not config.get("comfy_autostart"):
        raise images.ImageError(f"ComfyUI không chạy tại {config.get('comfy_url')}. Hãy bật ComfyUI rồi bấm Thử lại.")
    log("Khởi động ComfyUI...")
    start()
    for _ in range(180):
        time.sleep(2)
        if images.comfy_alive():
            return
        if _proc and _proc.poll() is not None:
            tail = LOG_FILE.read_text(encoding="utf-8", errors="replace")[-600:] if LOG_FILE.exists() else ""
            raise images.ImageError("ComfyUI tắt ngay sau khi khởi động:\n" + tail)
    raise images.ImageError("ComfyUI khởi động quá 6 phút chưa xong. Xem data/comfyui.log.")
