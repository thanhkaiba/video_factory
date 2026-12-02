"""2.5D parallax clips for a video's scenes, made by engine_workers/depth_worker.py in its own environment (installed
by setup.system.install_depth, on the CPU). Nothing here may stop a video: a scene it cannot make is made plainly
(the usual zoom or pan), and a machine without the engine installs it in the background for the next video."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .. import config


def python() -> Path:
    venv = config.TOOLS / "engines" / "depth" / ".venv"
    return venv / ("Scripts/python.exe" if config.IS_WINDOWS else "bin/python")


def ready() -> bool:
    return python().exists()


def _install_later(log) -> None:
    """The engine is missing: installed in the background (one task at a time), used from the next video on."""
    try:
        from ..setup import system, tasks

        if not any(t["key"] == "depth" and t["status"] == "running" for t in tasks.all_tasks()):
            system.run_installer("depth")
            log("Chưa có hiệu ứng chiều sâu 2.5D trên máy: đang cài nền, video sau sẽ dùng. Video này dùng chuyển động thường.")
    except Exception:  # noqa: BLE001
        pass


def make(items: list[dict], cache: Path, venc: list[str], log=print, tick=lambda done: None) -> set[int]:
    """items: [{"image", "out", "frames", "motion", "width", "height", "fps"}]. Returns the indexes made (the others are
    left for the plain way)."""
    if not items:
        return set()
    if not ready():
        _install_later(log)
        return set()
    import os
    import threading

    cache.mkdir(parents=True, exist_ok=True)
    # several processes side by side (the CPU has many cores, each clip uses one or two): a quarter of the cores, 1-6
    k = max(1, min(6, (os.cpu_count() or 4) // 4, len(items)))
    chunks = [list(range(c, len(items), k)) for c in range(k)]
    made: set[int] = set()
    fails: list[str] = []
    lock = threading.Lock()
    log(f"Hiệu ứng chiều sâu 2.5D cho {len(items)} cảnh (CPU, {k} luồng)...")

    procs_: list = []

    def run_chunk(c: int, idx: list[int]) -> None:
        job_file = cache / f"parallax_job_{c}.json"
        job_file.write_text(json.dumps({"items": [items[i] for i in idx], "ffmpeg": config.find_tool("ffmpeg"), "venc": venc, "cache": str(cache)}, ensure_ascii=False), encoding="utf-8")
        try:
            p = subprocess.Popen([str(python()), str(config.ENGINE_WORKERS / "depth_worker.py"), str(job_file)], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            with lock:
                procs_.append(p)
            for line in p.stdout:
                line = line.strip()
                with lock:
                    if line.startswith("DONE "):
                        made.add(idx[int(line.split()[1])])
                    elif line.startswith("FAIL "):
                        fails.append(line[5:200])
            p.wait()
        except Exception as e:  # noqa: BLE001 - every scene not made here is made plainly
            with lock:
                fails.append(str(e)[:200])

    threads = [threading.Thread(target=run_chunk, args=(c, idx), daemon=True) for c, idx in enumerate(chunks) if idx]
    for t in threads:
        t.start()
    # the video's own thread waits and reports: a cancel (raised by tick) stops every process at once
    try:
        while any(t.is_alive() for t in threads):
            for t in threads:
                t.join(timeout=2)
            tick(len(made))
    except BaseException:
        with lock:
            for p in procs_:
                try:
                    p.kill()
                except Exception:  # noqa: BLE001
                    pass
        raise
    if fails:
        log(f"{len(fails)} cảnh dùng chuyển động thường (chưa làm được chiều sâu: {fails[0]}).")
    return {i for i in made if Path(items[i]["out"]).exists() and Path(items[i]["out"]).stat().st_size > 1000}


def self_test(log=print) -> None:
    """After installing: one small picture made into a short clip, or the install is reported as failed."""
    from PIL import Image, ImageDraw

    from . import render

    d = config.DATA / "tmp" / "depth_test"
    d.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (640, 360), (120, 160, 210))
    ImageDraw.Draw(img).ellipse((220, 120, 420, 320), fill=(200, 80, 60))
    img.save(d / "test.png")
    out = d / "test.mp4"
    got = make([{"image": str(d / "test.png"), "out": str(out), "frames": 30, "motion": "push_tr", "width": 640, "height": 360, "fps": 30}], d, render._venc(20), log)
    if 0 not in got:
        raise RuntimeError("Đã cài nhưng chưa làm được clip thử.")
    log("Hiệu ứng chiều sâu 2.5D: chạy được.")
