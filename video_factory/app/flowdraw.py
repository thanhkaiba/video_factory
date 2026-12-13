"""Reference pictures (characters, places, objects) drawn on Google Flow with Nano Banana's free Edit, through the
Playwright tool (tools/flow_web/edit_image.py) - no Claude call anywhere (owner, 2026-12-13: "Ảnh bằng flow không được
dùng tí Claude nào, auto chạy tool playwright, tôi duyệt ảnh thì sang clip").

A channel picks it with image_provider = "flow" and flow_url (its Flow project). An Edit always starts from a picture:
the first reference when the drawing has one (the grey-box 3D view of a place, a character's front view), else a
picture of the channel's own style (flow_style_person / flow_style_place, else an approved one from its library) with
words asking for a NEW picture in that style. The tool stops when Flow shows a price other than 0 credits.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from . import config

TIMEOUT = 15 * 60
_one = threading.Lock()   # one drawing at a time on the tool's Chrome (two Playwright runs on it break each other)
NEW_IN_STYLE = ("Paint a NEW picture in exactly the same hand-drawn style, line work, shading and colours as this "
                "picture; keep nothing else of it (not its people, not its place): ")


class FlowDrawError(RuntimeError):
    pass


def on(cfg: dict) -> bool:
    return str(cfg.get("image_provider") or "") == "flow"


def tool_dir() -> Path:
    return Path(config.TOOLS) / "flow_web"


def tool_python() -> Path:
    return Path(config.TOOLS) / "dreamina_web" / "venv" / "Scripts" / "python.exe"


def style_base(cid: int, cfg: dict, person: bool) -> Path | None:
    """The channel's style picture for a drawing with no reference of its own."""
    from . import cast, sets

    own = str(cfg.get("flow_style_person" if person else "flow_style_place") or "").strip()
    if own and Path(own).exists():
        return Path(own)
    if person:
        for c in cast.load(cid):
            f = sets.pic(cid, c["name"], "front")
            if c.get("sheet_ok") and f.exists():
                return f
        return None
    lib = sets.library(cid)
    for name, p in lib["places"].items():
        for aid, a in (p.get("angles") or {}).items():
            f = sets.plate(cid, name, aid)
            if a.get("ok") and f.exists():
                return f
    return None


def _named(src: Path, folder: Path, tag: str) -> Path:
    """A copy under a name of its own: Flow finds an upload by its name, and two `front.png` would be confused."""
    h = hashlib.sha1(f"{src.resolve()}|{src.stat().st_mtime}|{tag}".encode()).hexdigest()[:8]
    dst = folder / f"{tag}_{h}{src.suffix.lower() or '.png'}"
    shutil.copyfile(src, dst)
    return dst


def words_for(prompt: str, from_style: bool) -> str:
    text = " ".join(str(prompt).replace("@", " ").split())
    return (NEW_IN_STYLE + text) if from_style else text


def draw(cid: int, cfg: dict, prompt: str, w: int, h: int, out: Path, refs: list[Path] | None = None,
         person: bool = False, log=lambda m: None) -> None:
    """One picture into `out` (any size Flow gives, then fitted to w x h). Raises FlowDrawError."""
    from PIL import Image, ImageOps

    url = str(cfg.get("flow_url") or "").strip()
    if not url:
        raise FlowDrawError("Kênh chưa đặt flow_url (dự án Flow để vẽ ảnh).")
    refs = [Path(r) for r in refs or [] if r and Path(r).exists()]
    from_style = not refs
    base = refs[0] if refs else style_base(cid, cfg, person)
    if base is None:
        raise FlowDrawError("Chưa có ảnh phong cách nào của kênh để Flow vẽ theo (đặt flow_style_person / flow_style_place).")
    work = out.parent / "_flow"
    work.mkdir(parents=True, exist_ok=True)
    tag = out.stem.replace(".tmp", "")[:40]
    args = [str(tool_python()), str(tool_dir() / "edit_image.py"), url, str(_named(base, work, tag)),
            words_for(prompt, from_style), "--out", str(got := work / f"{tag}_out.png")]
    for k, r in enumerate(refs[1:], 1):
        args += ["--ref", str(_named(r, work, f"{tag}_r{k}"))]
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "FLOW_TAB": str(cfg.get("flow_tab") or "0")}
    with _one:
        p = subprocess.run(args, cwd=str(tool_dir()), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=TIMEOUT, env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0)
    said = (p.stdout or "")[-600:] + (p.stderr or "")[-300:]
    if p.returncode != 0 or not got.exists():
        raise FlowDrawError(f"Flow chưa vẽ được: {' '.join(said.split())[-300:]}")
    im = Image.open(got).convert("RGB")
    (ImageOps.fit(im, (w, h), Image.LANCZOS) if im.size != (w, h) else im).save(out, "PNG")
    got.unlink(missing_ok=True)
    log(f"Flow vẽ xong {out.name}.")
