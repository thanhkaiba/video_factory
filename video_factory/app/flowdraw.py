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
import re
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


def manual_ext(cfg: dict) -> bool:
    """When image_provider == 'flow', default to human-in-the-loop Chrome Extension (no Playwright auto-clicking).
    Set flow_auto_playwright=True in channel config only if explicitly using legacy Playwright automation."""
    return on(cfg) and not bool(cfg.get("flow_auto_playwright"))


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
    url = str(cfg.get("flow_url") or "").strip()
    if not url:
        raise FlowDrawError("Kênh chưa đặt flow_url (dự án Flow để vẽ ảnh).")
    refs = [Path(r) for r in refs or [] if r and Path(r).exists()]
    if make(cfg):
        return _make(cfg, url, prompt, w, h, out, refs, person, log)
    from_style = not refs
    base = refs[0] if refs else style_base(cid, cfg, person)
    if base is None:
        raise FlowDrawError("Chưa có ảnh phong cách nào của kênh để Flow vẽ theo (đặt flow_style_person / flow_style_place).")
    words = words_for(prompt, from_style)
    # a place drawn over its grey 3D view had only words for its style: Tập 6's banyan came grey, overcast and
    # watercolour beside the channel's bright cel-shaded places (owner: "vẽ lại", 2026-12-17). The channel's own
    # approved picture goes in as one more reference, for its style only
    style = None if from_style else style_base(cid, cfg, person)
    if style is not None and style.resolve() not in {r.resolve() for r in refs}:
        refs = refs + [style]
        words += (" The last reference picture is a style sample only: paint in exactly its hand-drawn style, line work, "
                  "shading, light and colours; take nothing else from it (not its buildings, layout or people).")
    work = out.parent / "_flow"
    work.mkdir(parents=True, exist_ok=True)
    tag = out.stem.replace(".tmp", "")[:40]
    args = [str(_named(base, work, tag)), words, "--out", str(got := work / f"{tag}_out.png")]
    for k, r in enumerate(refs[1:], 1):
        args += ["--ref", str(_named(r, work, f"{tag}_r{k}"))]
    _run_tool(cfg, "edit_image.py", url, args, got)
    _finish(got, w, h, out, person, log)


def make(cfg: dict) -> bool:
    """`flow_make` (a channel's setting): each picture made NEW by Flow's agent from the words and the references
    (make_image.py), not an Edit of a style picture - the free Edit stops after ~10-15 a day, new pictures go on to ~100
    (owner, 2026-12-21: #141's 62 pictures on Flow while the 4090 was down)."""
    return on(cfg) and bool(cfg.get("flow_make"))


def _make(cfg: dict, url: str, prompt: str, w: int, h: int, out: Path, refs: list[Path], person: bool, log) -> None:
    work = out.parent / "_flow"
    work.mkdir(parents=True, exist_ok=True)
    tag = out.stem.replace(".tmp", "")[:40]
    ratio = "9:16" if h > w * 1.1 else ("1:1" if abs(w - h) <= w * 0.1 else "16:9")
    args = [" ".join(str(prompt).replace("@", " ").split()), "--out", str(got := work / f"{tag}_out.png"), "--ratio", ratio]
    for k, r in enumerate(refs[:6]):   # each by a name of its own (a redrawn sheet is a new upload, never the old one)
        args += ["--ref", str(_named(r, work, f"{r.stem[:30]}"))]
    for k in range(3):   # a page that did not answer once (a slow upload, the agent's odd reply) is asked again
        try:
            _run_tool(cfg, "make_image.py", url, args, got)
            break
        except FlowLimit:
            raise
        except FlowDrawError as e:
            if k == 2:
                raise
            log(f"{out.name}: {str(e)[:160]} - vẽ lại trên Flow.")
    _finish(got, w, h, out, person, log)


class FlowLimit(FlowDrawError):
    """Flow's daily cap for new pictures is reached: nothing more is drawn there today."""


def _run_tool(cfg: dict, tool: str, url: str, args: list[str], got: Path) -> None:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "FLOW_TAB": str(cfg.get("flow_tab") or "0")}
    with _one:
        p = subprocess.run([str(tool_python()), str(tool_dir() / tool), url, *args], cwd=str(tool_dir()), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT, env=env,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0)
    said = (p.stdout or "")[-600:] + (p.stderr or "")[-300:]
    if p.returncode == 3:
        raise FlowLimit(f"Flow đã hết lượt vẽ trong ngày: {' '.join(said.split())[-200:]}")
    if p.returncode != 0 or not got.exists():
        raise FlowDrawError(f"Flow chưa vẽ được: {' '.join(said.split())[-300:]}")


def _finish(got: Path, w: int, h: int, out: Path, person: bool, log) -> None:
    from PIL import Image, ImageOps
    # Flow's sparkle mark rubbed out here, where every Flow picture comes in (Tập 6's banyan, 2026-12-17: all three
    # angles kept it and the checker sent two back for a redraw that brought the mark again)
    from . import picfix
    import statistics
    im, found = picfix.unstar(Image.open(got).convert("RGB"))
    if not found:
        log("Không thấy dấu lấp lánh của Flow ở góc ảnh (giữ nguyên).")
    if im.size != (w, h):
        r_got = im.width / max(1, im.height)
        r_want = w / max(1, h)
        if abs(r_got - r_want) > 0.12 and person:
            # Never crop off the head or feet of a character sheet when Flow returns a mismatched aspect ratio:
            # pad with the studio backdrop's median border colour instead.
            px = im.load()
            edge = ([px[x, 0] for x in range(0, im.width, max(1, im.width // 32))]
                    + [px[x, im.height - 1] for x in range(0, im.width, max(1, im.width // 32))]
                    + [px[0, y] for y in range(0, im.height, max(1, im.height // 32))]
                    + [px[im.width - 1, y] for y in range(0, im.height, max(1, im.height // 32))])
            bg = tuple(int(statistics.median(c[k] for c in edge)) for k in range(3)) if edge else (235, 235, 235)
            im = ImageOps.pad(im, (w, h), method=Image.LANCZOS, color=bg)
            log(f"Ảnh nhân vật {out.name} khác tỉ lệ khung ({r_got:.2f} vs {r_want:.2f}): đệm viền để giữ nguyên đầu và chân.")
        else:
            if abs(r_got - r_want) > 0.15:
                log(f"Chú ý: ảnh bối cảnh {out.name} lệch tỉ lệ khung ({r_got:.2f} vs {r_want:.2f}), đã co khít về {w}x{h}.")
            im = ImageOps.fit(im, (w, h), Image.LANCZOS)
    im.save(out, "PNG")
    got.unlink(missing_ok=True)
    log(f"Flow vẽ xong {out.name}.")


# --- a scene's picture on Flow (a picture film: no clips) ------------------------------------------------------------
# Flow's Edit gives back a picture shaped like the one it edits (no size choice): the scene is drawn over its widest
# reference (the place from this camera position), else over the channel's style place; the references' numbers in the
# words follow the new order.
LEAD = "The reference images show, in order, "
STYLE_ONLY = "a style sample only: paint a NEW picture in exactly its hand-drawn style, line work and colours, taking nothing else from it"


def _ratio(f: Path) -> float:
    from PIL import Image

    try:
        with Image.open(f) as im:
            return im.width / max(1, im.height)
    except Exception:  # noqa: BLE001
        return 1.0


def scene_order(refs: list[Path], ratio: float) -> list[int]:
    """The references' new order (old indexes) with the widest one that is about the picture's shape first; -1 first
    when none is (the channel's style place goes there)."""
    wide = [k for k, f in enumerate(refs) if abs(_ratio(f) - ratio) <= 0.25]
    if not wide:
        return [-1, *range(len(refs))]
    return [wide[0], *[k for k in range(len(refs)) if k != wide[0]]]


def renumber(prompt: str, order: list[int]) -> str:
    """The lead's "(1) ...; (2) ..." (sets.scene_refs) in the new order; -1 is the style sample."""
    at = prompt.find(LEAD)
    if at < 0:
        return prompt
    body_at = at + len(LEAD)
    end = prompt.find(". Paint ONE", body_at)
    if end < 0:
        return prompt
    parts = re.split(r"; \(\d+\) ", prompt[body_at:end])
    if not parts or not re.match(r"\(1\) ", parts[0]):
        return prompt
    parts[0] = parts[0][4:]
    items = [STYLE_ONLY if k < 0 else (parts[k] if k < len(parts) else "") for k in order]
    return prompt[:body_at] + "; ".join(f"({n + 1}) {t}" for n, t in enumerate(items)) + prompt[end:]


def draw_scene(cid: int, cfg: dict, prompt: str, w: int, h: int, out: Path, refs: list[Path], log=lambda m: None) -> None:
    """One scene's picture of a picture film, drawn over its place (see scene_order); made new from the words and
    the references in their own order with `flow_make`."""
    refs = [Path(r) for r in refs or [] if r and Path(r).exists()]
    if make(cfg):
        return draw(cid, cfg, prompt, w, h, out, refs=refs, log=log)
    order = scene_order(refs, w / max(1, h))
    files = [style_base(cid, cfg, False) if k < 0 else refs[k] for k in order]
    if files and files[0] is None:
        raise FlowDrawError("Chưa có ảnh phong cách địa điểm nào của kênh để Flow vẽ cảnh (đặt flow_style_place).")
    if not refs:   # no reference at all: draw() takes the style place and asks for a NEW picture in its style
        return draw(cid, cfg, prompt, w, h, out, log=log)
    words = renumber(prompt, order) if order != list(range(len(refs))) else prompt
    if order[0] < 0 and LEAD not in prompt:
        words = NEW_IN_STYLE + words
    draw(cid, cfg, words, w, h, out, refs=files, log=log)
