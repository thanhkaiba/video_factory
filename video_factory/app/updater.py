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
        if avail and rolled_back() == tag:   # it did not start here: the version before was put back; tried again later
            return {"available": False, "current": cur, "latest": tag, "url": "", "note": f"Bản {tag} không khởi động được trên máy này nên đã tự quay về bản {cur}. Sẽ thử lại sau 6 giờ."}
        return {"available": avail, "current": cur, "latest": tag or cur, "url": asset["browser_download_url"] if asset else "", "note": (data.get("body") or "")[:400]}
    except Exception as e:
        return {"available": False, "current": cur, "latest": cur, "url": "", "note": f"Không kiểm tra được bản mới (mạng?): {e}"}


_auto = {"found": {}, "checked": 0.0, "touched": time.time(), "note": ""}


def touch() -> None:
    _auto["touched"] = time.time()


def found() -> dict:
    """The newer version the app knows about ({} when none), for the notice on screen."""
    f = _auto["found"]
    return {"latest": f.get("latest", ""), "current": f.get("current", ""), "mode": config.get("auto_update") or "idle", "note": _auto["note"]} if f.get("available") else {}


def install(url: str) -> dict:
    """Download the new version while the queue keeps going (on a slow line that is a long while), then pause the
    queue (the video being made goes back to it, finished steps kept), wait for the worker to let go, and swap.
    The queue carries on by itself in the new version."""
    from . import jobs

    if _status.get("running"):
        return status()
    _status.update(running=True, done=False, error="", step="Đang tải bản mới...", percent=0, since=int(time.time() * 1000))

    def go() -> None:
        held = False
        try:
            root = _fetch(url)
            _status["step"] = "Đã tải xong: đang tạm dừng hàng đợi để cài..."
            _tell(_status["step"])
            jobs.hold(f"{jobs.UPDATE_HOLD}: hàng đợi tự chạy tiếp sau khi bản mới khởi động.", keep=False)
            held = True
            for _ in range(90):  # the step in progress is killed, so this is normally a few seconds
                if not jobs.working():
                    break
                time.sleep(1)
            _swap(root, _tag_of(url))
        except Exception as e:  # noqa: BLE001 - never leave the queue held by an update that is not happening
            _status.update(running=False, error=str(e)[:300])
            _tell(f"Cập nhật lỗi: {str(e)[:200]}")
        if _status.get("error") and held:  # the update did not happen: do not leave the queue paused
            jobs.resume_now()

    threading.Thread(target=go, daemon=True).start()
    return status()


def job_done() -> None:
    """The job runner finished a video (or gave one up): the moment between two videos."""
    _auto["job_done"] = time.time()


def pending() -> bool:
    """A new build was found and waits to be installed between two videos: the made-ahead thread starts no new script
    (a script being written ahead holds the install, and with scripts written one after another it would never come)."""
    return bool(_auto.get("found")) and is_frozen() and (config.get("auto_update") or "idle") != "off"


def between_jobs() -> bool:
    """Asked by the job runner each time it is about to take its next video. True = an update has just been started
    (the runner then waits; the queue carries on by itself in the new version).

    Waiting for the machine to be idle for ten minutes never came for someone who queues twenty videos at a time, so a
    new build is treated like a job of its own, taken before the next video: right after a video ends, or when videos
    are waiting, or when nobody has touched the app for three minutes. Never while a video is being uploaded."""
    if not is_frozen() or (config.get("auto_update") or "idle") == "off" or _status.get("running"):
        return False
    if time.time() - _auto["checked"] > 600:  # look for a new build at most every ten minutes
        _auto["checked"] = time.time()
        f = check()
        _auto["found"] = f if f.get("available") and trusted(f.get("url", "")) else {}
    f = _auto["found"]
    if not f:
        return False
    from . import db
    from .setup import tasks

    videos = db.list_videos()
    # the runner is between its own videos, but a video it handed on may still be rendering, checked or uploaded in the
    # background (and the next one's script may be written ahead): a restart now would throw that work away
    if any(v["status"] in ("running", "uploading") for v in videos) or any(t["status"] == "running" for t in tasks.all_tasks()):
        _auto["note"] = "Sẽ tự cài khi video đang dựng hoặc đang tải lên xong."
        return False
    just_done = time.time() - _auto.get("job_done", 0.0) < 300
    waiting = any(v["status"] == "queued" for v in videos)
    untouched = time.time() - _auto["touched"] > 180
    if not (just_done or waiting or untouched):
        _auto["note"] = "Sẽ tự cài ngay khi xong video đang làm, hoặc khi không ai thao tác 3 phút."
        return False
    install(f["url"])
    return True


def _idle() -> bool:
    """Nothing is being made, nothing waits, nobody has touched the app for ten minutes."""
    from . import db
    from .setup import tasks

    if any(v["status"] in ("queued", "running", "uploading") for v in db.list_videos()):
        return False
    if any(t["status"] == "running" for t in tasks.all_tasks()):
        return False
    from .pipeline import images

    if images.serving():   # drawing pictures for another machine's video
        return False
    return time.time() - _auto["touched"] > 600


def _auto_loop() -> None:
    time.sleep(120)
    while True:
        try:
            mode = config.get("auto_update") or "idle"
            if mode != "off" and not _status.get("running"):
                if time.time() - _auto["checked"] > 3 * 3600:
                    _auto["checked"] = time.time()
                    f = check()
                    _auto["found"] = f if f.get("available") and trusted(f.get("url", "")) else {}
                f = _auto["found"]
                if f:
                    from . import db

                    uploading = any(v["status"] == "uploading" for v in db.list_videos())
                    if mode == "now" and not uploading:
                        install(f["url"])
                    elif _idle():
                        install(f["url"])
                    else:
                        _auto["note"] = "Sẽ tự cài khi chương trình rảnh (không có video đang làm hay đang chờ, và không ai thao tác 10 phút)."
        except Exception:  # noqa: BLE001 - the updater must never take the app down
            pass
        time.sleep(60)


def start_auto() -> None:
    if is_frozen():  # only the packaged app updates itself
        threading.Thread(target=_auto_loop, daemon=True).start()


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
    """The release zip, in small pieces eight at a time (one connection to GitHub's file host is often slow from Vietnam,
    tens of KB/s; several together go many times faster). A host that does not answer ranges: one piece."""
    import concurrent.futures as cf

    req = urllib.request.Request(url, headers={"User-Agent": "VideoFactory", "Range": "bytes=0-0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        final, total = r.geturl(), 0
        rng = r.headers.get("Content-Range") or ""
        if r.status == 206 and "/" in rng:
            total = int(rng.split("/")[-1] or 0)
    if not total:
        return _download_one(url, out)
    parts, got = 24, [0] * 24   # small pieces, eight at a time: a slow connection holds up only a small piece
    size = -(-total // parts)

    def piece(i: int) -> Path:
        start, end = i * size, min(total, (i + 1) * size) - 1
        part = out.with_suffix(f".part{i}")
        for attempt in range(6):   # a piece that breaks off carries on from where it stopped
            have = part.stat().st_size if part.exists() else 0
            got[i] = have
            if start + have > end:
                return part
            try:
                rq = urllib.request.Request(final, headers={"User-Agent": "VideoFactory", "Range": f"bytes={start + have}-{end}"})
                with urllib.request.urlopen(rq, timeout=60) as r, open(part, "ab") as f:
                    while True:
                        chunk = r.read(256 * 1024)
                        if not chunk:
                            break
                        f.write(chunk)
                        got[i] += len(chunk)
                        done = sum(got)
                        _status["percent"] = round(done / total * 100, 1)
                        _status["step"] = f"Đang tải bản mới... {_status['percent']}% ({done // 1048576}/{total // 1048576} MB)"
            except Exception:  # noqa: BLE001
                if attempt == 5:
                    raise
                time.sleep(3)
        return part

    with cf.ThreadPoolExecutor(4) as pool:   # four at a time: room is left for the machine's own traffic (heartbeat, checks)
        futs = [pool.submit(piece, i) for i in range(parts)]
        _, todo = cf.wait(futs, timeout=1200)
        if todo:
            raise RuntimeError("Tải bản mới quá 20 phút (mạng chậm?): thử lại sau.")
        files = [f.result() for f in futs]
    with open(out, "wb") as f:
        for part in files:
            with open(part, "rb") as src:
                shutil.copyfileobj(src, f, 1024 * 1024)
            part.unlink(missing_ok=True)
    if out.stat().st_size != total:
        raise RuntimeError("Bản tải về không đủ dung lượng; thử cập nhật lại.")


def _download_one(url: str, out: Path) -> None:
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
                _status["step"] = f"Đang tải bản mới... {_status['percent']}% ({got // 1048576}/{total // 1048576} MB)"


def _fetch(url: str) -> Path:
    """Download and unpack the new version; the folder holding its VideoFactory.exe."""
    if not is_frozen():
        raise RuntimeError("Chỉ bản .exe mới tự cập nhật.")
    if not url or not trusted(url):
        raise RuntimeError("Không có địa chỉ tải bản mới hợp lệ.")
    work = config.DATA / "update"
    for old in ("new", "new.zip"):   # the last download; steps.log (what the last updates did) and the marks stay
        shutil.rmtree(work / old, ignore_errors=True) if (work / old).is_dir() else (work / old).unlink(missing_ok=True)
    for part in work.glob("new.part*"):
        part.unlink(missing_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    zip_path = work / "new.zip"
    _download(url, zip_path)
    _status.update(step="Đang giải nén...", percent=100)
    newdir = work / "new"
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(newdir)
    zip_path.unlink(missing_ok=True)
    root = newdir if (newdir / "VideoFactory.exe").exists() else next((p.parent for p in newdir.rglob("VideoFactory.exe")), None)
    if not root or not (root / "VideoFactory.exe").exists():
        raise RuntimeError("Bản tải về không có VideoFactory.exe.")
    return root


def _tell(step: str) -> None:
    """Say an update's step on the portal at once (the regular heartbeat comes only every 30 s, and an install often
    goes from download to restart between two of them). Also written to data/update/steps.log."""
    try:
        with open(config.DATA / "update" / "steps.log", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {step}\n")
    except OSError:
        pass
    try:
        from . import cloud

        cfg = cloud._settings()
        if cfg and cfg.get("base"):
            cloud._db("PATCH", f"{cfg['base']}/info/update", {"step": step[:120], "percent": _status.get("percent") or 0}, timeout=10)
    except Exception:  # noqa: BLE001 - only a courtesy
        pass


def _swap(root: Path, tag: str = "?") -> None:
    _status["step"] = "Đang cài và khởi động lại..."
    _tell(f"Đang cài bản {tag} và khởi động lại (app tắt vài chục giây)...")
    _spawn_swapper(root, tag)
    _status.update(running=False, done=True, step="Đang khởi động lại — chờ vài giây rồi mở lại app.")
    try:  # ComfyUI was started by this app: stop it too so nothing is left running
        from .setup import comfy

        comfy.stop_for_update()   # started again by the new copy if it was running (comfy.resume_after_update)
        from .setup import jpvoice

        jpvoice.stop_all()   # and the Japanese voice engines, so their files are not held either
    except Exception:  # noqa: BLE001
        pass
    time.sleep(1.5)  # let this HTTP response flush before the process exits
    os._exit(0)  # release file locks so the swapper can overwrite the exe


def _apply(url: str) -> None:
    try:
        _swap(_fetch(url), _tag_of(url))
    except Exception as e:  # noqa: BLE001
        _status.update(running=False, error=str(e)[:300])


def _mark(name: str) -> Path:
    return config.DATA / "update" / name


def _tag_of(url: str) -> str:
    """The release a download belongs to (.../releases/download/<tag>/VideoFactory.zip)."""
    parts = url.split("/")
    return parts[-2] if len(parts) > 2 and "download" in parts else "?"


def _online() -> bool:
    try:
        urllib.request.urlopen(urllib.request.Request("https://api.github.com", headers={"User-Agent": "VideoFactory"}), timeout=8)
        return True
    except Exception:  # noqa: BLE001
        return False


def confirm_started() -> None:
    """Called once the app is up. Right after an update the swapper waits for the new version to say it works: up,
    and talking to the server (or the machine has no internet, so that cannot be judged). Without that word within a
    few minutes the swapper stops it and puts the version that ran before back."""
    if not _mark("pending.txt").exists():
        return

    def go() -> None:
        from . import cloud

        end = time.time() + 180
        while time.time() < end:
            st = cloud.status()
            if not st.get("enabled") or st.get("connected") or not _online():
                break
            time.sleep(5)
        else:
            return
        try:
            _mark("healthy.txt").write_text(version(), encoding="utf-8")
        except OSError:
            pass

    threading.Thread(target=go, daemon=True, name="update-confirm").start()


def rolled_back() -> str:
    """The version that failed to start and was replaced by the one before, within the last 6 hours ("" = none)."""
    f = _mark("failed.txt")
    try:
        if time.time() - f.stat().st_mtime < 6 * 3600:
            return f.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        pass
    return ""


def _spawn_swapper(new_root: Path, tag: str = "?") -> None:
    """A tiny detached script that waits for this process to exit, keeps a copy of the running version, copies the
    new files over the app folder (keeping data/ and tools/) and relaunches the app. If the new version does not say
    it works within about five minutes (confirm_started), it is stopped and the kept copy put back."""
    app_dir = config.BASE
    pid = os.getpid()
    bat = config.DATA / "update" / "swap.bat"
    backup, pending, healthy, failed = _mark("backup"), _mark("pending.txt"), _mark("healthy.txt"), _mark("failed.txt")
    start = f'start "" "{app_dir}\\VideoFactory.exe"' + (" --background" if config.get("worker_locked") else "") + "\r\n"  # a worker comes back hidden
    bat.write_text(
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        f'set log="{config.DATA / "update" / "steps.log"}"\r\n'
        f">>%log% echo %date% %time% swap: waiting for the app (pid {pid}) to exit\r\n"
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
        ">>%log% echo %date% %time% swap: app exited after %n% s, keeping a copy of the running version\r\n"
        f'robocopy "{app_dir}" "{backup}" /MIR /XD data tools /R:2 /W:1 /NFL /NDL /NJH /NJS /NP >nul\r\n'   # the version that ran
        f'del "{healthy}" 2>nul\r\n'
        f'>"{pending}" echo {tag}\r\n'
        ">>%log% echo %date% %time% swap: copying the new version\r\n"
        f'robocopy "{new_root}" "{app_dir}" /E /XD data tools /R:5 /W:2 /NFL /NDL /NJH /NJS /NP >nul\r\n'
        ">>%log% echo %date% %time% swap: copied (robocopy %errorlevel%), starting the new version\r\n"
        + start +
        "set w=0\r\n"
        ":check\r\n"
        f'if exist "{healthy}" goto ok\r\n'
        "set /a w+=1\r\n"
        "if %w% GEQ 60 goto back\r\n"
        "ping -n 6 127.0.0.1 >nul\r\n"
        "goto check\r\n"
        ":back\r\n"   # it did not come up: the version that ran before goes back
        ">>%log% echo %date% %time% swap: the new version did not say it works in 5 minutes, putting the old one back\r\n"
        "taskkill /IM VideoFactory.exe /F >nul 2>&1\r\n"
        "ping -n 5 127.0.0.1 >nul\r\n"
        f'robocopy "{backup}" "{app_dir}" /E /XD data tools /R:5 /W:2 /NFL /NDL /NJH /NJS /NP >nul\r\n'
        f'>"{failed}" echo {tag}\r\n'
        + start +
        ":ok\r\n"
        ">>%log% echo %date% %time% swap: the new version works\r\n"
        f'del "{pending}" 2>nul\r\n'
        f'del "{healthy}" 2>nul\r\n',
        encoding="utf-8",
    )
    # One hidden console for the whole script. A fully detached cmd has none, so every command it
    # ran (tasklist, find, ping) popped up its own black window.
    subprocess.Popen(["cmd", "/c", str(bat)], creationflags=0x08000000 | 0x00000200, close_fds=True)  # NO_WINDOW | NEW_GROUP
    _hold_awake()


AWAKE_HOLD_S = 900
AWAKE_PS = ('Add-Type -Name P -Namespace W -MemberDefinition \'[DllImport("kernel32.dll")] public static extern uint '
            'SetThreadExecutionState(uint f);\'; [W.P]::SetThreadExecutionState(0x80000001) | Out-Null; Start-Sleep -Seconds {s}')


def _hold_awake(seconds: int = AWAKE_HOLD_S) -> None:
    """Windows must not put the machine to sleep while the app is away: the running app holds it awake
    (remote.stay_awake), and once it exits for the swap an idle laptop fell asleep at once, off the network, with
    nobody there to wake it (the 4090, 2026-12-19 22:33; very likely the 2026-12-07 outage too). A separate hidden
    PowerShell holds it for the copy, the new version's start and its 5-minute rollback window."""
    if not config.IS_WINDOWS:
        return
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", AWAKE_PS.format(s=int(seconds))],
                         creationflags=0x08000000 | 0x00000200, close_fds=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:  # noqa: BLE001 - never stops the update
        pass
