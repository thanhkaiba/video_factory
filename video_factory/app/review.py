"""The owner's review of a video's scene pictures (the owner, 2026-12-07: "vẽ xong cảnh nào thì cho tôi xem luôn ...
phóng to ảnh, có các công cụ để viết, kẻ, khoanh vùng, bình luận"). Each scene's notes are kept in the project's
review/ folder: NNN.json (the comment, the marks drawn on the picture in 0-1 coordinates, when) and NNN.png (the
picture with the marks, as the owner saw it), for whoever mends the scene to read."""
from __future__ import annotations

import base64
import json
import time
from pathlib import Path

from . import jobs, scenetests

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
                    "sketch": sk.stat().st_mtime if sk.exists() else 0, "sketch_comment": r.get("sketch_comment", ""),
                    "versions": count(vid, i)})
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


def _refs(cid: int, sc: dict) -> list[dict]:
    """The very pictures the drawing will be given for a scene (sets.ref_views, sets.part_refs, sets.plate_state), for
    the owner to see on the board: each person by the view the camera sees, a close view's hands or feet, the place in
    the scene's own state - and when that state's picture is missing, which one stands in."""
    from . import cast, sets

    def url(f: Path) -> str:
        try:
            return f"/api/channels/{cid}/setfile/{f.relative_to(cast._dir(cid)).as_posix()}?t={int(f.stat().st_mtime)}"
        except (ValueError, OSError):
            return ""

    out = []
    try:
        for _who, name, view, f in sets.ref_views(cid, sc):   # as the drawing is set to take them (portrait, or turn views)
            out.append({"label": f"{name} · {sets.VIEW_VI[view]}", "url": url(f), "ok": True})
        for name, part in sets.parts_of(cid, sc):
            f = sets.pic(cid, name, part)
            out.append({"label": f"{name} · {sets.VIEW_VI[part]}", "url": url(f) if f.exists() else "", "ok": f.exists(),
                        "why": "" if f.exists() else "chưa vẽ"})
        ps = sets.plate_state(cid, sc)
        if ps and ps["file"] and ps["file"].exists():
            out.append({"label": ps["want"], "url": url(ps["file"]), "ok": ps["exact"],
                        "why": "" if ps["exact"] else f"chưa có ảnh này, đang dùng: {ps['have'] or 'ảnh khác'}"})
    except Exception:  # noqa: BLE001 - the board shows without them
        pass
    return [r for r in out if r["url"] or not r["ok"]]


def board(vid: int) -> dict:
    """Every scene as a panel of the board: its line and who says it, who is in view and where they face, the shot,
    the place and the hour, the 3D frame and the map, what is known to come out wrong, the owner's notes."""
    from . import sets

    sb = jobs.load_storyboard(vid) or {}
    root = jobs.project_dir(vid) / "sketch"
    v = (jobs.db.get_video(vid) or {})
    m = v.get("meta") or {}
    g = m.get("gate") or {}
    on_board = g.get("step") in ("board", "previz")
    changed = set(m.get("board_changed") or []) if on_board else set()
    from . import confidence

    ch = jobs.db.get_channel(v.get("channel_id")) if v.get("channel_id") else None
    cid = (ch or {}).get("id")
    try:
        sure = confidence.video(vid, ch)
    except Exception:  # noqa: BLE001 - the board shows without it
        sure = []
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
                     "sure": sure[i] if i < len(sure) else None, "refs": _refs(cid, sc) if cid else [],
                     "tests": [{"vi": t.get("vi") or t.get("what"), "on": t.get("on"), "must": t.get("must")}
                               for t in scenetests.of(sc, "image") + scenetests.of(sc, "clip")],
                     "previz": (root / "previz" / f"{i:03d}.png").stat().st_mtime if (root / "previz" / f"{i:03d}.png").exists() else 0,
                     "img": fr.stat().st_mtime if fr.exists() else 0, "sketch": sk.stat().st_mtime if sk.exists() else 0,
                     "top": top.stat().st_mtime if top.exists() else 0,
                     "comment": r.get("sketch_comment", ""), "marks": len(r.get("sketch_shapes") or []),
                     "done": len(r.get("sketch_done") or [])})
    return {"id": vid, "status": v.get("status"), "rows": rows,
            "gate": {k: g.get(k) for k in ("step", "opened", "stopped")} if on_board else None,
            "site": site(vid)}


# --- the versions of a scene's picture (jobs.keep_version; the owner, 2026-12-08: "bấm vào sẽ hiện ra nhiều phiên bản,
# tôi có thể chọn lại version cũ được nếu thích")
LABELS = {"thay-bang-ban-moi": "trước khi vẽ lại", "cat-di-ve-lai": "cất đi để vẽ lại", "chu-kenh-bao-sua": "trước khi sửa theo góp ý",
          "thay-bang-anh-tai-len": "trước ảnh tải lên", "doi-sang-ban-khac": "trước khi bạn chọn bản khác", "nhap": "bản cũ",
          "ban-tot-nhat-cu": "bản tốt nhất (bị loại)", "truoc-khi-cat": "trước khi cắt gần"}


def _vdir(vid: int, i: int) -> Path:
    return jobs.scene_files(vid, i)[1].parent / "versions" / f"{i:03d}"


def versions(vid: int, i: int) -> list[dict]:
    """The picture in use, then every kept version newest first (images/versions/NNN, and images/old/NNN.png): {name,
    url, at, label, current}. The same picture is listed once."""
    img = jobs.scene_files(vid, i)[1]
    files = [img] if img.exists() else []
    d = _vdir(vid, i)
    files += sorted(d.glob("*.png"), key=lambda f: f.stat().st_mtime, reverse=True) if d.exists() else []
    old = img.parent / "old" / img.name
    if old.exists():
        files.append(old)
    seen, out = {}, []
    for f in files:
        size = f.stat().st_size
        raw = None
        if size in seen:
            raw = f.read_bytes()
            if any(raw == g.read_bytes() for g in seen[size]):
                continue
        seen.setdefault(size, []).append(f)
        rel = f.relative_to(jobs.project_dir(vid)).as_posix()
        tag = f.stem.split("_", 1)[1] if f.parent == d and "_" in f.stem else ("" if f == img else "cat-di-ve-lai")
        out.append({"name": "" if f == img else rel, "url": f"/files/{vid}/{rel}?{int(f.stat().st_mtime)}",
                    "at": f.stat().st_mtime, "label": "đang dùng" if f == img else LABELS.get(tag, tag.replace("-", " ")),
                    "current": f == img})
    return out


def count(vid: int, i: int) -> int:
    """How many kept versions a scene has (cheap: the grid shows it on every card)."""
    d = _vdir(vid, i)
    old = jobs.scene_files(vid, i)[1].parent / "old" / f"{i:03d}.png"
    return (len(list(d.glob("*.png"))) if d.exists() else 0) + old.exists()


def choose(vid: int, i: int, name: str, running: bool = False) -> dict:
    """Put a kept version back in use: the one in use now is kept as a version, the clip made from it dropped. While
    the video runs, only a scene that has a picture now (one not being drawn) can be changed."""
    n = len((jobs.load_storyboard(vid) or {}).get("scenes") or [])
    if not 0 <= i < n:
        raise IndexError("Không có cảnh này")
    root = jobs.project_dir(vid).resolve()
    src = (root / name).resolve()
    img = jobs.scene_files(vid, i)[1]
    ok_dirs = {_vdir(vid, i).resolve(), (img.parent / "old").resolve()}
    if not name or src.parent not in ok_dirs or not src.is_file() or src.suffix != ".png":
        raise ValueError("Không tìm thấy phiên bản này của cảnh.")
    if running and not img.exists():
        raise ValueError("Cảnh này đang được vẽ: đợi vẽ xong rồi chọn lại.")
    jobs.keep_version(img, "doi-sang-ban-khac")
    import shutil
    shutil.copyfile(src, img)
    img.touch()   # (newer than its references: not put aside as stale)
    jobs.clip_file(vid, i).unlink(missing_ok=True)   # the clip is made from the picture
    tag = src.stem.split("_", 1)[1] if "_" in src.stem else ""
    return {"label": LABELS.get(tag, tag.replace("-", " ") or "bản cũ"), "versions": versions(vid, i)}
