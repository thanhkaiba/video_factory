"""The Japanese voice engines on this machine, fetched, unpacked and started by the app itself: AivisSpeech Engine
(the most natural voices, port 10101) and VOICEVOX Engine (character voices, port 50021).

Both are published on GitHub as 7z archives (the engine alone, no window): the newest release is taken, its parts are
joined and unpacked with 7-Zip's own small console tool (7zr.exe, from 7-zip.org), under tools/engines/<name>/.
The engine is started when a voice is needed (and when the app opens, if it is installed), hidden, on 127.0.0.1.
VOICEVOX comes in an NVIDIA build when the machine has an NVIDIA card, and a CPU build otherwise.
AivisSpeech fetches its default voice model the first time it starts (a few hundred MB), so the first start is slow.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from .. import config, http
from . import tasks

SEVEN_ZR = "https://www.7-zip.org/a/7zr.exe"
ENGINES = {
    "aivis": {"name": "AivisSpeech Engine", "repo": "Aivis-Project/AivisSpeech-Engine", "dir": "aivisspeech", "url_key": "aivis_url", "port": 10101,
              "asset": lambda gpu: r"^AivisSpeech-Engine-Windows-x64-[\d.]+\.7z\.\d{3}$"},
    "voicevox": {"name": "VOICEVOX Engine", "repo": "VOICEVOX/voicevox_engine", "dir": "voicevox", "url_key": "voicevox_url", "port": 50021,
                 "asset": lambda gpu: rf"^voicevox_engine-windows-{'nvidia' if gpu else 'cpu'}-[\d.]+\.7z\.\d{{3}}$"},
}
_procs: dict[str, subprocess.Popen] = {}


def root(key: str) -> Path:
    return config.TOOLS / "engines" / ENGINES[key]["dir"]


def exe(key: str) -> Path | None:
    d = root(key)
    if not d.exists():
        return None
    return next((p for p in sorted(d.rglob("run.exe"), key=lambda p: len(p.parts))), None)


def installed(key: str) -> bool:
    return config.IS_WINDOWS and exe(key) is not None


def _url(key: str) -> str:
    return (config.get(ENGINES[key]["url_key"]) or f"http://127.0.0.1:{ENGINES[key]['port']}").rstrip("/")


def local(key: str) -> bool:
    return (urlparse(_url(key)).hostname or "") in ("127.0.0.1", "localhost")


def alive(key: str) -> bool:
    return http.alive(_url(key) + "/version", timeout=3)


def _nvidia() -> bool:
    try:
        from .. import remote

        return any("nvidia" in str(g.get("name", "")).lower() for g in remote._gpus())
    except Exception:  # noqa: BLE001
        return False


def _log_file(key: str) -> Path:
    return config.DATA / f"{ENGINES[key]['dir']}_engine.log"


def start(key: str) -> None:
    """Start the engine hidden, if it is installed here, set to this machine, and not already answering."""
    p = _procs.get(key)
    if alive(key) or (p and p.poll() is None) or not local(key) or not installed(key):
        return
    e = exe(key)
    port = urlparse(_url(key)).port or ENGINES[key]["port"]
    cmd = [str(e), "--host", "127.0.0.1", "--port", str(port)]
    if key == "voicevox" and _nvidia():
        cmd.append("--use_gpu")
    log = open(_log_file(key), "w", encoding="utf-8", errors="replace")
    _procs[key] = subprocess.Popen(cmd, cwd=str(e.parent), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def ensure_running(key: str, log=print, wait_s: int = 900) -> None:
    """Started if needed and waited for (the first start of AivisSpeech downloads its default voice model)."""
    if alive(key) or not local(key) or not installed(key):
        return
    log(f"Khởi động {ENGINES[key]['name']}...")
    start(key)
    t0 = time.time()
    while time.time() - t0 < wait_s:
        time.sleep(3)
        if alive(key):
            return
        p = _procs.get(key)
        if p and p.poll() is not None:
            tail = _log_file(key).read_text(encoding="utf-8", errors="replace")[-600:] if _log_file(key).exists() else ""
            raise RuntimeError(f"{ENGINES[key]['name']} tắt ngay sau khi khởi động:\n{tail}")
    raise RuntimeError(f"{ENGINES[key]['name']} khởi động quá {wait_s // 60} phút chưa xong. Xem {_log_file(key).name} trong thư mục data.")


def stop_all() -> None:
    for p in _procs.values():
        if p and p.poll() is None:
            p.terminate()
    _procs.clear()


def _seven_zr(log) -> Path:
    z = config.TOOLS / "7zr.exe"
    if not z.exists():
        log("Tải 7-Zip (7zr.exe) để giải nén...")
        tasks.download(SEVEN_ZR, z, log)
    return z


def install(key: str):
    def fn(log) -> None:
        if not config.IS_WINDOWS:
            raise RuntimeError("Tự cài chỉ có trên Windows. Trên máy khác, tải engine ở trang của nó rồi nhập địa chỉ ở trang Cài đặt.")
        spec = ENGINES[key]
        log(f"Tìm bản mới nhất của {spec['name']} trên GitHub...")
        req = urllib.request.Request(f"https://api.github.com/repos/{spec['repo']}/releases/latest", headers={"User-Agent": "video-factory", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            rel = json.loads(r.read())
        pat = re.compile(spec["asset"](_nvidia()))
        parts = sorted((a for a in rel.get("assets", []) if pat.match(a.get("name", ""))), key=lambda a: a["name"])
        if not parts:
            raise RuntimeError(f"Không thấy bản Windows trong bản phát hành {rel.get('tag_name', '?')} của {spec['name']}.")
        log(f"{spec['name']} {rel.get('tag_name', '')}: {len(parts)} phần, {sum(a.get('size', 0) for a in parts) / 1e9:.1f} GB")
        dl = config.TOOLS / "downloads" / spec["dir"]
        files = []
        for a in parts:
            f = dl / a["name"]
            if not f.exists() or f.stat().st_size != a.get("size"):
                tasks.download(a["browser_download_url"], f, log)
            files.append(f)
        whole = dl / re.sub(r"\.\d{3}$", "", parts[0]["name"])   # the parts joined back into one .7z
        log("Ghép các phần lại...")
        with open(whole, "wb") as out:
            for f in files:
                with open(f, "rb") as src:
                    while chunk := src.read(1 << 24):
                        out.write(chunk)
        stop_all()
        dest = root(key)
        if dest.exists():
            import shutil

            shutil.rmtree(dest, ignore_errors=True)
        dest.mkdir(parents=True, exist_ok=True)
        log("Giải nén (vài phút)...")
        r = subprocess.run([str(_seven_zr(log)), "x", str(whole), f"-o{dest}", "-y"], capture_output=True, text=True, errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0 or not exe(key):
            raise RuntimeError(f"Giải nén lỗi: {(r.stderr or r.stdout or '')[-400:]}")
        for f in [*files, whole]:
            f.unlink(missing_ok=True)
        log(f"Đã cài {spec['name']}. Đang bật lần đầu" + (" (tải giọng mặc định, có thể vài phút)..." if key == "aivis" else "..."))
        ensure_running(key, log)
        log(f"{spec['name']} đang chạy.")
    return fn
