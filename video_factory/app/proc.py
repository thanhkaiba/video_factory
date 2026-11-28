"""Subprocess helpers."""
from __future__ import annotations

import json
import subprocess

from . import config


class ProcError(RuntimeError):
    pass


def run(cmd: list[str], cwd=None, timeout: float | None = None) -> str:
    if not cmd or not cmd[0]:
        raise ProcError("Thiếu FFmpeg. Vào trang Hệ thống để cài.")
    try:
        p = subprocess.run(cmd, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError as e:
        raise ProcError(f"Không tìm thấy chương trình: {cmd[0]}") from e
    if p.returncode != 0:
        raise ProcError(f"Lệnh lỗi ({p.returncode}): {' '.join(map(str, cmd[:3]))} ...\n{(p.stderr or p.stdout)[-1500:]}")
    return p.stdout


def media_duration(path) -> float:
    out = run([config.find_tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)])
    return float(json.loads(out)["format"]["duration"])
