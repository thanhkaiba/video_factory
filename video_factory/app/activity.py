"""What this machine is doing now, for the home page's machines board (the owner, 2026-12-07: "hiện luôn máy đang làm
gì và làm được bao nhiêu %"). Any process of the app on this machine (the app itself, a script that draws sheets) writes
its own file under data/activity/, so the app shows the work of all of them; a file whose process is gone, or that has
not changed for a while, is left out.

An entry: {"what": "Vẽ ảnh mẫu Bà Nhung", "done": 2, "total": 5, "on": "http://100.1.1.1:8188", "at": started}."""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

from . import config

STALE = 900          # an entry not touched for 15 minutes is forgotten (a process killed without ending it)
_lock = threading.Lock()
_mine: dict[str, dict] = {}


def _dir() -> Path:
    d = Path(config.DATA) / "activity"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write() -> None:
    f = _dir() / f"{os.getpid()}.json"
    try:
        if _mine:
            tmp = f.with_suffix(".tmp")
            tmp.write_text(json.dumps(_mine, ensure_ascii=False), encoding="utf-8")
            tmp.replace(f)
        elif f.exists():
            f.unlink()
    except OSError:
        pass


def begin(key: str, what: str, total: int = 0, on: str = "") -> None:
    with _lock:
        _mine[key] = {"what": what, "done": 0, "total": int(total or 0), "on": on, "at": time.time(), "seen": time.time()}
        _write()


def step(key: str, done: int | None = None, what: str | None = None) -> None:
    with _lock:
        e = _mine.get(key)
        if not e:
            return
        if done is not None:
            e["done"] = int(done)
        if what:
            e["what"] = what
        e["seen"] = time.time()
        _write()


def end(key: str) -> None:
    with _lock:
        if _mine.pop(key, None) is not None:
            _write()


def _alive(pid: int) -> bool:
    if pid == os.getpid():
        return True
    try:
        import psutil

        return psutil.pid_exists(pid)
    except Exception:  # noqa: BLE001
        return True


def now() -> list[dict]:
    """Every process's entries on this machine, oldest first, each with `pct` (None without a total)."""
    out, t = [], time.time()
    for f in _dir().glob("*.json"):
        try:
            pid = int(f.stem)
            rows = json.loads(f.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        if not _alive(pid):
            try:
                f.unlink()
            except OSError:
                pass
            continue
        for e in rows.values():
            if t - float(e.get("seen") or 0) > STALE:
                continue
            total = int(e.get("total") or 0)
            out.append({**e, "pct": round(100 * int(e.get("done") or 0) / total) if total else None, "secs": round(t - float(e.get("at") or t))})
    return sorted(out, key=lambda e: e.get("at") or 0)
