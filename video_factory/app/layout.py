"""The director's blocking of a scene drawn as coloured stick figures (OpenPose colours on black), given to the drawing
model as one more reference picture: how many people the picture holds, where each one stands, how big and in what
pose. Words alone left that to the model, and it added people, put a tray on a man's lap and a hand through a fence
(Tập 4, 2026-12-07). Drawn here with Pillow: no GPU, no model.

Tried 2026-12-07 on the rented Qwen-Image 2.1 (Tập 4, 5 scenes): given as a plain reference picture the sketch is
NOT followed reliably - one scene of five came out right (two people where they belong), the others pasted the stick
figures in (a "statue" of them, a woman dressed in the limb colours, a three-panel collage) or drew a third person.
The channel setting layout_sketch stays off; the blocking needs a real pose control (a ControlNet), which Qwen-Image
2.1 has none of. The director's blocking itself still names everyone a picture shows (sets.scene_refs gives each
named one a face).

A scene's layout (sc["layout"], from the director, sets.plan) is a list of
  {"who": name or "extra", "x": 0-1 centre across, "feet": 0-1 where the feet are, from the top,
   "size": 0-1 a standing figure's height in the frame, "pose": stand|walk|sit|kneel|crouch|lie,
   "facing": front|back|left|right}
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

POSES = ("stand", "walk", "sit", "kneel", "crouch", "lie")
FACINGS = ("front", "back", "left", "right")

# OpenPose (COCO 18) keypoints: 0 nose, 1 neck, 2 r-shoulder, 3 r-elbow, 4 r-wrist, 5 l-shoulder, 6 l-elbow,
# 7 l-wrist, 8 r-hip, 9 r-knee, 10 r-ankle, 11 l-hip, 12 l-knee, 13 l-ankle, 14 r-eye, 15 l-eye, 16 r-ear, 17 l-ear
LIMBS = [(1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7), (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13),
         (1, 0), (0, 14), (14, 16), (0, 15), (15, 17)]
COLOURS = [(255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0), (170, 255, 0), (85, 255, 0), (0, 255, 0),
           (0, 255, 85), (0, 255, 170), (0, 255, 255), (0, 170, 255), (0, 85, 255), (0, 0, 255), (85, 0, 255),
           (170, 0, 255), (255, 0, 255), (255, 0, 170), (255, 0, 85)]

# a standing figure facing the camera, in units of its height: x from its centre (+ = the picture's right, which is
# the figure's left hand), y up from the feet
_STAND = {0: (0, .93), 1: (0, .82), 2: (-.11, .81), 3: (-.14, .64), 4: (-.15, .49), 5: (.11, .81), 6: (.14, .64),
          7: (.15, .49), 8: (-.06, .50), 9: (-.07, .27), 10: (-.07, .02), 11: (.06, .50), 12: (.07, .27),
          13: (.07, .02), 14: (-.03, .95), 15: (.03, .95), 16: (-.06, .94), 17: (.06, .94)}


def _pose(pose: str) -> dict[int, tuple[float, float]]:
    p = dict(_STAND)
    if pose == "walk":
        p.update({9: (-.10, .27), 10: (-.16, .02), 12: (.09, .26), 13: (.14, .03), 3: (-.15, .64), 4: (-.10, .50),
                  6: (.15, .64), 7: (.19, .52)})
    elif pose == "sit":   # on the ground or a mat, legs crossed in front
        drop = .30
        p = {k: (x, y - drop) for k, (x, y) in p.items() if k not in (9, 10, 12, 13)}
        p.update({9: (-.17, .10), 10: (.05, .03), 12: (.17, .10), 13: (-.05, .03), 4: (-.13, .20), 7: (.13, .20),
                  3: (-.15, .33)})
        p[8], p[11] = (-.07, .14), (.07, .14)
    elif pose == "kneel":
        drop = .25
        p = {k: (x, y - drop) for k, (x, y) in p.items() if k not in (9, 10, 12, 13)}
        p.update({9: (-.07, .03), 10: (-.07, .02), 12: (.07, .03), 13: (.07, .02)})
        p[8], p[11] = (-.06, .27), (.06, .27)
    elif pose == "crouch":
        drop = .35
        p = {k: (x, y - drop) for k, (x, y) in p.items() if k not in (9, 10, 12, 13)}
        p.update({9: (-.14, .22), 10: (-.08, .02), 12: (.14, .22), 13: (.08, .02), 4: (-.10, .12), 7: (.10, .12)})
        p[8], p[11] = (-.06, .17), (.06, .17)
    elif pose == "lie":   # lying along the ground, head to the picture's left
        p = {k: (-y + .5, abs(x) * .4 + .03) for k, (x, y) in p.items()}
    return p


def _turn(p: dict[int, tuple[float, float]], facing: str) -> dict[int, tuple[float, float]]:
    """Seen from behind: the figure's right is on the picture's right and no face points (OpenPose's back view). From
    the side: shoulders and hips narrow, one eye and one ear."""
    if facing == "back":
        out = {k: (-x, y) for k, (x, y) in p.items()}
        for k in (0, 14, 15):
            out.pop(k, None)
        return out
    if facing in ("left", "right"):
        s = -1 if facing == "left" else 1
        out = {k: (x * .35, y) for k, (x, y) in p.items()}
        if 0 in out:
            out[0] = (out[0][0] + s * .04, out[0][1])
        for k in ((15, 17) if facing == "left" else (14, 16)):
            out.pop(k, None)
        return out
    return p


def people(layout) -> list[dict]:
    """The layout's figures, checked and clamped (anything unusable is left out)."""
    out = []
    for f in layout or []:
        try:
            x, feet, size = float(f.get("x")), float(f.get("feet")), float(f.get("size"))
        except (TypeError, ValueError, AttributeError):
            continue
        # feet below the frame and a size past its height: a person the frame cuts (a medium or close view computed
        # from the floor plan keeps the true scale; clamped at 1.2 / 1.6 a waist-up figure became a small whole one)
        out.append({"who": str(f.get("who") or "extra")[:40], "x": min(.97, max(.03, x)), "feet": min(2.5, max(.1, feet)),
                    "size": min(3.0, max(.04, size)), "pose": f.get("pose") if f.get("pose") in POSES else "stand",
                    "facing": f.get("facing") if f.get("facing") in FACINGS else "front",
                    **({"seat": str(f["seat"])[:60]} if f.get("seat") else {})})
    return out


# the objects of the blocking as flat blocks, in colours no limb has (named in the lead, never written on the picture:
# the model copies letters)
THING_COLOURS = [((150, 105, 60), "brown"), ((120, 120, 120), "grey"), ((70, 110, 170), "steel blue"),
                 ((200, 190, 150), "beige"), ((60, 130, 100), "dark green"), ((170, 80, 110), "plum")]


def things(items) -> list[dict]:
    """The blocking's objects (a tray, the fence, a stake): where each lies in the frame, as a box (0-1, from the top
    left), checked and clamped; at most six."""
    out = []
    for t in items or []:
        try:
            x, y, w, h = (float(t.get(k)) for k in ("x", "y", "w", "h"))
        except (TypeError, ValueError, AttributeError):
            continue
        what = " ".join(str(t.get("what") or "").split())[:60]
        if not what or w <= 0 or h <= 0:
            continue
        x, y = min(1.0, max(0.0, x)), min(1.0, max(0.0, y))
        out.append({"what": what, "x": x, "y": y, "w": min(1.0 - x, w), "h": min(1.0 - y, h),
                    **({"front": [str(v) for v in t["front"]]} if isinstance(t.get("front"), list) else {}),
                    **({"on": str(t["on"])[:60]} if t.get("on") else {})})
    return out[:6]


def _horizon(v) -> float | None:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if 0.02 < v < 0.98 else None


def draw(layout, width: int, height: int, out: Path, items=None, horizon=None) -> Path | None:
    """The blocking at the picture's size: the horizon as a thin line, the objects as flat blocks, the people as
    stick figures over them. None when it holds nothing."""
    from PIL import Image, ImageDraw

    figs, objs, hz = people(layout), things(items), _horizon(horizon)
    if not figs and not objs:
        return None
    img = Image.new("RGB", (width, height), (0, 0, 0))
    d = ImageDraw.Draw(img)
    if hz is not None:
        d.line([(0, hz * height), (width, hz * height)], fill=(90, 90, 90), width=max(2, height // 200))
    for n, t in enumerate(objs):
        box = [t["x"] * width, t["y"] * height, (t["x"] + t["w"]) * width, (t["y"] + t["h"]) * height]
        d.rectangle(box, fill=THING_COLOURS[n][0], outline=(230, 230, 230), width=max(2, height // 300))
    for f in sorted(figs, key=lambda f: f["feet"]):   # the farther ones first, the nearer over them
        h = f["size"] * height
        pts = {k: (f["x"] * width + x * h, f["feet"] * height - y * h) for k, (x, y) in _turn(_pose(f["pose"]), f["facing"]).items()}
        line = max(3, int(h * .025))
        for n, (a, b) in enumerate(LIMBS):
            if a in pts and b in pts:
                d.line([pts[a], pts[b]], fill=COLOURS[n % len(COLOURS)], width=line)
        r = max(3, int(h * .018))
        for k, (x, y) in pts.items():
            d.ellipse([x - r, y - r, x + r, y + r], fill=COLOURS[k])
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return out


def file_for(layout, width: int, height: int, folder: Path, items=None, horizon=None) -> Path | None:
    """The drawing of this blocking at this size, made once (named by its content)."""
    figs, objs, hz = people(layout), things(items), _horizon(horizon)
    if not figs and not objs:
        return None
    key = hashlib.sha1(json.dumps([figs, objs, hz, width, height], sort_keys=True).encode()).hexdigest()[:16]
    f = folder / f"layout_{key}.png"
    return f if f.exists() else draw(figs, width, height, f, objs, hz)


def describe(layout, items=None, horizon=None) -> str:
    """The lead's words for the blocking picture: how many people and who is where, which block is which object."""
    figs, objs, hz = people(layout), things(items), _horizon(horizon)
    if not figs and not objs:
        return ""
    where = lambda x: "on the left" if x < .38 else ("on the right" if x > .62 else "in the middle")   # noqa: E731
    parts = []
    if figs:
        n = len(figs)
        named = [f"{f['who'] if f['who'] != 'extra' else 'a villager'} {where(f['x'])}" for f in sorted(figs, key=lambda f: f["x"])]
        parts.append(f"{n} coloured stick figure{'s' if n > 1 else ''} give the place, size and pose of each of the {n} "
                     f"{'people' if n > 1 else 'person'} in it ({', '.join(named)}); the picture shows exactly these {n}, drawn "
                     f"as real people in the scene's own style, each one where their figure is, in its pose")
    else:
        parts.append("the picture shows the place and its objects, empty and quiet")
    if objs:
        parts.append("the flat blocks mark where the objects are: " + ", ".join(
            f"the {THING_COLOURS[k][1]} block is the {t['what']}" for k, t in enumerate(objs)))
    if hz is not None:
        parts.append("the thin grey line is the horizon, the eye level of the camera")
    return "the layout of this picture, drawn on black: " + "; ".join(parts)


def box(f: dict, width: int, height: int, margin: float = 0.18) -> list[float]:
    """The pixel box [left, top, right, bottom] a blocked person's figure fills, a little larger, inside the frame."""
    h = f["size"] * height
    pts = [(f["x"] * width + x * h, f["feet"] * height - y * h) for x, y in _turn(_pose(f["pose"]), f["facing"]).values()]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    bw, bh = max(xs) - min(xs), max(ys) - min(ys)
    # a figure is thin: its box is at least half as wide as it is tall (shoulders, sleeves, a skirt)
    cx, half = (max(xs) + min(xs)) / 2, max(bw, bh * .5) / 2
    l_, r_ = max(0, cx - half * (1 + margin)), min(width, cx + half * (1 + margin))
    if f["size"] >= 2 and (f["x"] < .25 or f["x"] > .75):
        # a shoulder in front of the camera (over-the-shoulder) keeps to its side of the frame: its box, as wide as the
        # whole body, reached the middle, and the model filled it with two hands from nobody (Tập 4 scene 25)
        l_, r_ = (l_, min(r_, (f["x"] + .16) * width)) if f["x"] < .5 else (max(l_, (f["x"] - .16) * width), r_)
    return [l_, max(0, min(ys) - bh * margin), r_, min(height, max(ys) + bh * margin * .5)]


def regions(layout, width: int, height: int, folder: Path, margin: float = 0.18) -> list[tuple[dict, Path]]:
    """One mask per person (white where they are, black elsewhere) at the picture's size: the box their figure fills,
    a little larger. For regional conditioning: each person's own words and face only inside their box."""
    from PIL import Image, ImageDraw

    out = []
    for f in people(layout):
        key = hashlib.sha1(json.dumps([f, width, height, margin], sort_keys=True).encode()).hexdigest()[:16]
        p = folder / f"region_{key}.png"
        if not p.exists():
            img = Image.new("L", (width, height), 0)
            ImageDraw.Draw(img).rectangle(box(f, width, height, margin), fill=255)
            p.parent.mkdir(parents=True, exist_ok=True)
            img.save(p)
        out.append((f, p))
    return out


def grid(b: list[float], width: int, height: int) -> list[int]:
    """A pixel box [left, top, right, bottom] as FLUX 3's layout box: [top, left, bottom, right] on a 0-1000 grid."""
    return [round(b[1] / height * 1000), round(b[0] / width * 1000), round(b[3] / height * 1000), round(b[2] / width * 1000)]


def layout_table(rows: list[dict]) -> str:
    """FLUX 3 Image's layout prompt tail (docs.bfl.ai flux3_image_bounding_boxes): the caption cites each element as
    <id>, then one space and a JSON list of {id, bbox [top, left, bottom, right] 0-1000, desc}. Boxes guide place and
    scale, they are not masks."""
    return json.dumps([{"id": r["id"], "bbox": r["bbox"], "desc": r["desc"]} for r in rows], ensure_ascii=False)
