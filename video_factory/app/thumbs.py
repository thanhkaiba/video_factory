"""Small pictures for the review pages (the owner reviews from a phone over Tailscale: an episode is ~180 PNGs of 1-2 MB
each, and a grid of them took minutes to show). GET /thumb/<video>/<path>?w=480 gives a WebP of the picture (or of a
clip's first moment) at most w pixels wide, kept in the project's _thumbs/ folder and made again when the picture
changes (the thumbnail carries the picture's modification time). The full picture is fetched only when the owner
opens one."""
from __future__ import annotations

import os
import subprocess
import tempfile
import threading
from pathlib import Path

from . import config

WIDTHS = (160, 320, 480, 640, 960, 1280)
PICTURES = (".png", ".jpg", ".jpeg", ".webp")
CLIPS = (".mp4", ".webm", ".mov")
QUALITY = 78
_lock = threading.Lock()   # two requests for the same thumbnail write it once


def width(w) -> int:
    """The asked width rounded up to one of a few sizes (a few files per picture, not one per screen)."""
    try:
        w = int(w)
    except (TypeError, ValueError):
        w = 480
    return next((x for x in WIDTHS if x >= w), WIDTHS[-1])


def source(root: Path, rel: str) -> Path:
    """The project file a thumbnail is asked for; ValueError for anything outside the project, in the thumbnail folder
    itself, or not a picture or a clip."""
    root = root.resolve()
    rel = str(rel or "").replace("\\", "/").lstrip("/")
    if not rel or ".." in rel.split("/"):
        raise ValueError("Đường dẫn không hợp lệ.")
    f = (root / rel).resolve()
    if root not in f.parents or "_thumbs" in f.relative_to(root).parts:
        raise ValueError("Đường dẫn không hợp lệ.")
    if f.suffix.lower() not in PICTURES + CLIPS:
        raise ValueError("Chỉ làm ảnh nhỏ cho ảnh hoặc clip.")
    if not f.is_file():
        raise FileNotFoundError(rel)
    return f


def _target(root: Path, f: Path, w: int, cache: Path | None = None) -> Path:
    rel = f.relative_to(root.resolve()).as_posix().replace("/", "__")
    return (cache or root / "_thumbs") / f"{rel}.w{w}.webp"


def _frame(clip: Path, out: Path) -> None:
    """A clip's picture: the frame half a second in (its very first frame is often a fade)."""
    ff = config.find_tool("ffmpeg")
    if not ff:
        raise RuntimeError("Không có ffmpeg để lấy khung hình của clip.")
    for at in ("0.5", "0"):
        subprocess.run([ff, "-y", "-v", "error", "-ss", at, "-i", str(clip), "-frames:v", "1", str(out)],
                       capture_output=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if out.exists() and out.stat().st_size:
            return
    raise RuntimeError("Không lấy được khung hình của clip.")


def thumb(root: Path, rel: str, w=480, cache: Path | None = None) -> Path:
    """The thumbnail of root/rel at width(w), made now when it is missing or older than its picture. cache: where the
    thumbnails are kept, when not in root/_thumbs (a folder the app does not own, like a Flow episode's)."""
    from PIL import Image

    f, w = source(root, rel), width(w)
    out = _target(root, f, w, cache)
    mt = f.stat().st_mtime
    with _lock:
        if out.exists() and abs(out.stat().st_mtime - mt) < 0.001:
            return out
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp_png = None
        try:
            src = f
            if f.suffix.lower() in CLIPS:
                fd, name = tempfile.mkstemp(suffix=".png", dir=out.parent)
                os.close(fd)
                tmp_png = Path(name)
                tmp_png.unlink()
                _frame(f, tmp_png)
                src = tmp_png
            with Image.open(src) as im:
                im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
                if im.width > w:
                    im = im.resize((w, max(1, round(im.height * w / im.width))), Image.LANCZOS)
                tmp = out.with_suffix(".tmp")
                im.save(tmp, "WEBP", quality=QUALITY, method=4)
            tmp.replace(out)
            os.utime(out, (mt, mt))   # the picture's own time: a newer picture makes it stale
        finally:
            if tmp_png:
                tmp_png.unlink(missing_ok=True)
    return out
