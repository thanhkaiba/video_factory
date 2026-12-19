"""New code for an app run from source (python -m app), put in at a safe moment by the app itself.

The owner, 2026-12-18: "tại sao toàn phải restart app trong khi code bằng python". Python can load new code, but a video
being made is one call hours long holding the old code, its storyboard and the queue's state in memory: swapping
modules under it is not safe. So the code is not swapped under a running video. A deploy only puts the new files in
data/../_pending_update (stage()), and the app itself puts them in and starts again when nothing is lost by it:
  - no video is uploading, no render or check runs in the background, no script is being written ahead, this machine
    draws for no other one;
  - every video still "running" is only waiting for the owner at a review stop (gates.ask keeps that stop over a
    restart: the page, the notes typed on it and the answer all still count).
Before anything is swapped every new .py file must compile; the files it replaces are kept in _deploy_backup_<time>.
The new app is started by a small process of its own that waits for this one to end (python -m app --after <pid>).
"""
from __future__ import annotations

import json
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent   # the install: D:/VideoFactory (app/ is below it)
PENDING = ROOT / "_pending_update"
MANIFEST = "manifest.json"
_state = {"applying": False, "note": ""}


def stage(src_root: Path, files: list[str], note: str = "") -> Path:
    """Put `files` (paths below src_root, e.g. app/jobs.py) in the waiting update. Called by a deploy, not by the app.
    A second deploy before the first went in adds to it."""
    PENDING.mkdir(parents=True, exist_ok=True)
    m = _manifest()
    for f in files:
        dst = PENDING / f
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(src_root) / f, dst)
    m["files"] = sorted(set(m.get("files") or []) | set(files))
    m["staged"] = {**(m.get("staged") or {}), **{f: time.time() for f in files}}
    m["notes"] = [*(m.get("notes") or []), note][-20:] if note else m.get("notes") or []
    m["at"] = time.time()
    tmp = PENDING / (MANIFEST + ".tmp")
    tmp.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(PENDING / MANIFEST)   # written last: a half-copied update is never seen as one
    return PENDING


def _manifest() -> dict:
    try:
        return json.loads((PENDING / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def pending() -> list[str]:
    return [f for f in _manifest().get("files") or [] if (PENDING / f).is_file()]


def busy() -> str:
    """Why the new code cannot go in now ('' = it can)."""
    from . import db, jobs

    now = time.time()
    for v in db.list_videos():
        if v["status"] == "uploading":
            return f"video #{v['id']} đang tải lên"
        if v["status"] == "running":
            g = (v.get("meta") or {}).get("gate") or {}
            if not (g.get("step") and not g.get("stopped") and float(g.get("deadline") or 0) > now):
                return f"video #{v['id']} đang làm"
    for t in threading.enumerate():   # work beside a review stop (voices, sounds) or beside the pictures
        if t.is_alive() and t.name.startswith(("gate-idle-", "voices-", "sets-prep", "picbatch-", "picprep-", "script-", "ahead-")):
            return "đang đọc giọng / làm tiếng động / dàn cảnh ở nền"
    if getattr(jobs, "_tails", None):
        return "đang dựng/kiểm/tải video ở nền"
    if float((getattr(jobs, "_ahead", None) or {}).get("until") or 0) > now and (jobs._ahead or {}).get("vid"):
        return "đang viết trước kịch bản video sau"
    try:
        from .setup import tasks

        if any(t["status"] == "running" for t in tasks.all_tasks()):
            return "đang cài đặt"
    except Exception:  # noqa: BLE001
        pass
    try:
        from .pipeline import images

        if images.serving():
            return "đang vẽ cho máy khác"
    except Exception:  # noqa: BLE001
        pass
    return ""


def _check(files: list[str]) -> str:
    """'' when every new .py file compiles, else what is wrong."""
    with tempfile.TemporaryDirectory() as d:
        for f in files:
            if f.endswith(".py"):
                try:
                    py_compile.compile(str(PENDING / f), cfile=str(Path(d) / "x.pyc"), doraise=True)
                except py_compile.PyCompileError as e:
                    return f"{f}: {str(e)[:300]}"
    return ""


def apply(log=print, relaunch=True) -> bool:
    """Put the waiting files in and start the app again. False when there is nothing to do or it is not the moment."""
    files = pending()
    if not files or _state["applying"]:
        return False
    why = busy()
    if why:
        _state["note"] = f"Bản cập nhật chờ cài: {why}."
        return False
    bad = _check(files)
    if bad:
        _state["note"] = f"Bản cập nhật không cài được (lỗi code): {bad}"
        log(_state["note"])
        return False
    # a file changed in the install after it was staged is newer than the staged copy: keep it (2026-12-20: an update
    # staged at 20:44 went in at 02:20 over hours of later fixes, and the old voice pacing slowed RO #136 again)
    m = _manifest()
    staged = m.get("staged") or {}
    stale = [f for f in files if (ROOT / f).exists() and (ROOT / f).stat().st_mtime > float(staged.get(f) or m.get("at") or 0) + 2]
    if stale:
        log(f"Bản cập nhật: giữ {len(stale)} tệp đã sửa sau khi xếp gói ({', '.join(stale[:6])}): bản đang chạy mới hơn.")
    files = [f for f in files if f not in stale]
    _state["applying"] = True
    stamp = time.strftime("%Y%m%d_%H%M%S")
    backup = ROOT / f"_deploy_backup_{stamp}"
    if not files:
        PENDING.rename(PENDING.with_name(f"_skipped_update_{stamp}"))
        _state["applying"] = False
        return False
    for f in files:
        dst = ROOT / f
        if dst.exists():
            (backup / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, backup / f)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(PENDING / f, dst)
    done = PENDING.with_name(f"_applied_update_{stamp}")
    PENDING.rename(done)
    log(f"Đã cài bản cập nhật ({len(files)} tệp, bản cũ giữ ở {backup.name}): khởi động lại app.")
    if relaunch:
        _relaunch()
    return True


def _relaunch() -> None:
    """A process of its own starts the app again once this one has ended; this one ends now."""
    cmd = [sys.executable, "-m", "app", "--after", str(os.getpid()), "--background"]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen(cmd, cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags, close_fds=True)
    time.sleep(1)
    os._exit(0)


def wait_for(pid: int, limit: float = 120) -> None:
    """`--after <pid>`: the old app must be gone (its port free) before the new one starts."""
    from . import guard

    end = time.time() + limit
    while guard.alive(pid) and time.time() < end:
        time.sleep(0.5)


def _loop() -> None:
    while True:
        time.sleep(30)
        try:
            if pending():
                from . import db

                apply(log=lambda m: db.log(None, m))
        except Exception:  # noqa: BLE001 - an update must never take the app down
            pass


def start() -> None:
    """Watch for a waiting update (only an app run from source: the packaged one has updater.py)."""
    if getattr(sys, "frozen", False):
        return
    threading.Thread(target=_loop, daemon=True, name="hotdeploy").start()


def status() -> dict:
    return {"pending": pending(), "note": _state["note"], "applying": _state["applying"]}
