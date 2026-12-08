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


# --- the storyboard board (the owner, 2026-12-08: "màn review kịch bản như truyện tranh, vượt qua từng scene, có
# thoại, có sắp xếp nhân vật tham gia, có cảnh đã dựng bằng blender, có các công cụ để comment khoanh vùng")
SKETCH_FRAME = (660, 10, 960, 540, 1630, 700)   # the frame's box inside sets.sketch's picture, and that picture's size


def where(shapes: list[dict]) -> str:
    """The owner's marks on a sketch, in words for the director: which part of the frame (or of the map) each covers,
    and the words written on it."""
    fx, fy, fw, fh, W, H = SKETCH_FRAME
    out = []
    for s in shapes or []:
        pts = s.get("pts") or []
        if s.get("tool") == "text":
            out.append(f'wrote "{s.get("text", "")}"')
            continue
        if len(pts) < 2:
            continue
        xs, ys = [p[0] * W for p in pts], [p[1] * H for p in pts]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        if cx < fx:
            out.append("marked a spot on the map seen from above")
            continue
        u, v = (cx - fx) / fw, (cy - fy) / fh
        side = "left" if u < 1 / 3 else "right" if u > 2 / 3 else "middle"
        hight = "top" if v < 1 / 3 else "bottom" if v > 2 / 3 else "middle"
        out.append(f"{'circled' if s.get('tool') in ('rect', 'ellipse') else 'marked'} the {hight}-{side} of the frame"
                   if (side, hight) != ("middle", "middle") else "marked the middle of the frame")
    return "; ".join(dict.fromkeys(out))


def board_notes(vid: int) -> dict[str, str]:
    """The owner's notes on the board not acted on yet: {scene: the comment and where the marks are}."""
    sb = jobs.load_storyboard(vid) or {}
    out = {}
    for i in range(len(sb.get("scenes") or [])):
        r = get(vid, i)
        text, marks = str(r.get("sketch_comment") or "").strip(), where(r.get("sketch_shapes") or [])
        if text or marks:
            out[str(i)] = (text + (f" (the owner {marks})" if marks else "")).strip()
    return out


def board_done(vid: int, scenes: list[int]) -> None:
    """Notes acted on: kept as history, off the board (the next approval does not send them again)."""
    d = _dir(vid)
    for i in scenes:
        r = get(vid, i)
        if not (r.get("sketch_comment") or r.get("sketch_shapes")):
            continue
        hist = list(r.get("sketch_done") or [])
        hist.append({"comment": r.get("sketch_comment", ""), "shapes": r.get("sketch_shapes") or [], "at": time.time()})
        r.update(sketch_comment="", sketch_shapes=[], sketch_done=hist[-10:])
        (d / f"{i:03d}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        (d / f"{i:03d}_sketch.png").unlink(missing_ok=True)


def board(vid: int) -> dict:
    """Every scene as a panel of the board: its line and who says it, who is in view and where they face, the shot,
    the place and the hour, the 3D frame and the map, what is known to come out wrong, the owner's notes."""
    from . import sets

    sb = jobs.load_storyboard(vid) or {}
    root = jobs.project_dir(vid) / "sketch"
    v = (jobs.db.get_video(vid) or {})
    m = v.get("meta") or {}
    g = m.get("gate") or {}
    changed = set(m.get("board_changed") or []) if g.get("step") == "board" else set()
    rows = []
    for i, sc in enumerate(sb.get("scenes") or []):
        st = sc.get("staged") or {}
        r = get(vid, i)
        fr, sk, top = root / "frame" / f"{i:03d}.png", root / f"{i:03d}.png", root / "_parts" / f"{i:03d}_top.png"
        try:
            risk = sets.risks(sb, i)
        except Exception:  # noqa: BLE001 - the board shows without it
            risk = []
        rows.append({"i": i, "narration": sc.get("narration") or "", "speakers": sc.get("speakers") or [],
                     "cast": sc.get("cast") or [], "place": sc.get("place") or "", "time": st.get("time") or "",
                     "frame": st.get("frame") or sc.get("shot") or "", "on": st.get("on") or "", "over": st.get("over") or "",
                     "view": st.get("view") or "", "chapter": sc.get("chapter") or "",
                     "people": [{"who": f.get("who"), "pose": f.get("pose"), "facing": f.get("facing")}
                                for f in sc.get("layout") or [] if isinstance(f, dict)],
                     "risks": risk, "changed": i in changed,
                     "img": fr.stat().st_mtime if fr.exists() else 0, "sketch": sk.stat().st_mtime if sk.exists() else 0,
                     "top": top.stat().st_mtime if top.exists() else 0,
                     "comment": r.get("sketch_comment", ""), "marks": len(r.get("sketch_shapes") or []),
                     "done": len(r.get("sketch_done") or [])})
    return {"id": vid, "status": v.get("status"), "rows": rows,
            "gate": {k: g.get(k) for k in ("step", "opened", "stopped")} if g.get("step") == "board" else None,
            "site": site(vid)}
