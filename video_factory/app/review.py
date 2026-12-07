"""The owner's review of a video's scene pictures (the owner, 2026-12-07: "vẽ xong cảnh nào thì cho tôi xem luôn ...
phóng to ảnh, có các công cụ để viết, kẻ, khoanh vùng, bình luận"). Each scene's notes are kept in the project's
review/ folder: NNN.json (the comment, the marks drawn on the picture in 0-1 coordinates, when) and NNN.png (the
picture with the marks, as the owner saw it), for whoever mends the scene to read."""
from __future__ import annotations

import base64
import json
import time
from pathlib import Path

from . import jobs

MAX_PNG = 12 * 1024 * 1024
TOOLS = ("pen", "line", "arrow", "rect", "ellipse", "text")


def _dir(vid: int) -> Path:
    d = jobs.project_dir(vid) / "review"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get(vid: int, i: int) -> dict:
    f = _dir(vid) / f"{i:03d}.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _shapes(raw) -> list[dict]:
    """The marks, kept to what the page draws: a tool, a colour, points in 0-1, a text."""
    out = []
    for s in (raw if isinstance(raw, list) else [])[:300]:
        if not isinstance(s, dict) or s.get("tool") not in TOOLS:
            continue
        pts = []
        for p in (s.get("pts") or [])[:2000]:
            try:
                pts.append([round(min(1.0, max(0.0, float(p[0]))), 4), round(min(1.0, max(0.0, float(p[1]))), 4)])
            except (TypeError, ValueError, IndexError):
                continue
        if not pts:
            continue
        col = str(s.get("color") or "#ff3b30")
        out.append({"tool": s["tool"], "color": col if len(col) <= 9 and col.startswith("#") else "#ff3b30", "pts": pts,
                    **({"text": str(s.get("text") or "")[:500]} if s["tool"] == "text" else {})})
    return out


def save(vid: int, i: int, comment: str, shapes, png: str = "", of: str = "picture") -> dict:
    """The owner's notes on scene i; png: the marked picture as a data URL (optional). of="sketch": the notes on the
    scene's sketch (before drawing), kept beside the picture's notes: sketch_comment, sketch_shapes, NNN_sketch.png."""
    n = len((jobs.load_storyboard(vid) or {}).get("scenes") or [])
    if not 0 <= i < n:
        raise IndexError("Không có cảnh này")
    pre = "sketch_" if of == "sketch" else ""
    rec = {**get(vid, i), "scene": i, f"{pre}comment": str(comment or "")[:5000], f"{pre}shapes": _shapes(shapes), "at": time.time()}
    d = _dir(vid)
    (d / f"{i:03d}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    marked = d / f"{i:03d}{'_sketch' if pre else ''}.png"
    if png.startswith("data:image/png;base64,"):
        raw = base64.b64decode(png.split(",", 1)[1], validate=False)
        if len(raw) <= MAX_PNG and raw[:8] == b"\x89PNG\r\n\x1a\n":
            marked.write_bytes(raw)
    elif not rec[f"{pre}shapes"]:
        marked.unlink(missing_ok=True)
    return rec


def scenes(vid: int) -> list[dict]:
    """Every scene with whether its picture is drawn (and when: a new one shows) and the owner's notes."""
    sb = jobs.load_storyboard(vid) or {}
    out = []
    for i, sc in enumerate(sb.get("scenes") or []):
        img = jobs.scene_files(vid, i)[1]
        sk = jobs.project_dir(vid) / "sketch" / f"{i:03d}.png"
        r = get(vid, i)
        out.append({"i": i, "narration": (sc.get("narration") or "")[:300], "shot": sc.get("shot") or "", "place": sc.get("place") or "",
                    "cast": sc.get("cast") or [], "drawn": img.stat().st_mtime if img.exists() else 0,
                    "comment": r.get("comment", ""), "marks": len(r.get("shapes") or []), "noted": r.get("at", 0),
                    "sketch": sk.stat().st_mtime if sk.exists() else 0, "sketch_comment": r.get("sketch_comment", "")})
    return out


def site(vid: int) -> float:
    """When the map of the places (sets.draw_site) was drawn, 0 when there is none."""
    f = jobs.project_dir(vid) / "sketch" / "site.png"
    return f.stat().st_mtime if f.exists() else 0
