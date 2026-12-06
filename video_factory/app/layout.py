"""The director's blocking of a scene drawn as coloured stick figures (OpenPose colours on black), given to the drawing
model as one more reference picture: how many people the picture holds, where each one stands, how big and in what
pose. Words alone left that to the model, and it added people, put a tray on a man's lap and a hand through a fence
(Tập 4, 2026-12-07). Drawn here with Pillow: no GPU, no model.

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
        out.append({"who": str(f.get("who") or "extra")[:40], "x": min(.97, max(.03, x)), "feet": min(1.2, max(.1, feet)),
                    "size": min(1.6, max(.04, size)), "pose": f.get("pose") if f.get("pose") in POSES else "stand",
                    "facing": f.get("facing") if f.get("facing") in FACINGS else "front"})
    return out


def draw(layout, width: int, height: int, out: Path) -> Path | None:
    """The stick figures on black at the picture's size, or None when the layout holds nobody."""
    from PIL import Image, ImageDraw

    figs = people(layout)
    if not figs:
        return None
    img = Image.new("RGB", (width, height), (0, 0, 0))
    d = ImageDraw.Draw(img)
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


def file_for(layout, width: int, height: int, folder: Path) -> Path | None:
    """The drawing of this layout at this size, made once (named by its content)."""
    figs = people(layout)
    if not figs:
        return None
    key = hashlib.sha1(json.dumps([figs, width, height], sort_keys=True).encode()).hexdigest()[:16]
    f = folder / f"layout_{key}.png"
    return f if f.exists() else draw(figs, width, height, f)


def describe(layout) -> str:
    """The lead's words for the layout picture: how many people, who is where."""
    figs = people(layout)
    if not figs:
        return ""
    n = len(figs)
    where = lambda x: "on the left" if x < .38 else ("on the right" if x > .62 else "in the middle")   # noqa: E731
    named = [f"{f['who'] if f['who'] != 'extra' else 'a villager'} {where(f['x'])}" for f in sorted(figs, key=lambda f: f["x"])]
    return (f"the layout of this picture: {n} coloured stick figure{'s' if n > 1 else ''} on black give the place, size and "
            f"pose of each of the {n} {'people' if n > 1 else 'person'} in it ({', '.join(named)}); the picture shows exactly "
            f"these {n}, drawn as real people in the scene's own style, each one where their figure is, in its pose")
