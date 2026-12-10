"""No one stands inside a drawn thing: the cut-out way puts every person where the floor plan says, over a plate the AI
drew from the angle's camera - and the plate does not draw the plan's things exactly where the plan has them. Tập 5
demo scene 11 (2026-12-10, the owner: "Người xuyên bàn"): Cường stood 20 cm in front of the plan's counter; the plate
drew its front 25 cm before him. The depth sheet (a little behind what is drawn) then hid the band of the counter top
across his middle and let his legs show over the counter's front: a man through the table.

Along a person's legs (30 to 90 cm up) the plate must draw either something clearly behind them (the floor beyond, a
wall) or something clearly in front that the sheet hides them behind. Something drawn about as far as they are means
they are inside it: they are moved the shortest way out of it, and to the side of it the plan puts them on (in front
of the counter if the plan has nothing between them and the camera, behind it if the plan does).

Plain Python (no numpy, no Blender): run inside Blender by cutout_bpy.py, and tested on its own."""
from __future__ import annotations

import math

EYE = 1.5            # the plate's camera height (every angle's plate is drawn 1.5 m up, level)
LEGS = (.3, .45, .6, .75, .9)   # heights checked along the legs
SIDE = .15           # and this far to each side across the view
SHEET_BACK = (.15, .03)   # the sheet stands this far behind what is drawn: .15 m + 3% of the distance (cutout_bpy)
CLEAR = .15          # hidden: the sheet at least this much nearer than the leg
SPACE = .45          # two people no nearer than this
STEP, REACH = .1, 1.2


class PlateView:
    """The plate's camera (its angle, `hfov` wide) and what it drew along each ray: `dist[v][u]`, metres, on a grid
    over the picture (row 0 at the top)."""

    def __init__(self, cam: dict, size: tuple[int, int], hfov: float, dist):
        self.o = (float(cam["x"]), float(cam["y"]), EYE)
        a = math.atan2(float(cam["to_y"]) - float(cam["y"]), float(cam["to_x"]) - float(cam["x"]))
        self.f, self.r = (math.cos(a), math.sin(a), 0.0), (math.sin(a), -math.cos(a), 0.0)
        self.th = math.tan(math.radians(hfov) / 2)
        self.tv = self.th * size[1] / size[0]
        self.dist = dist
        self.gh, self.gw = len(dist), len(dist[0])

    def pixel(self, x: float, y: float, z: float = 0.0):
        """(u, v), 0-1 across and down the picture, of a point; None behind the camera or out of the picture."""
        d = (x - self.o[0], y - self.o[1], z - self.o[2])
        df = d[0] * self.f[0] + d[1] * self.f[1]
        if df <= .1:
            return None
        u = ((d[0] * self.r[0] + d[1] * self.r[1]) / df / self.th + 1) / 2
        v = (1 - d[2] / df / self.tv) / 2
        return (u, v) if 0 <= u < 1 and 0 <= v < 1 else None

    def drawn(self, u: float, v: float) -> float:
        return float(self.dist[min(self.gh - 1, int(v * self.gh))][min(self.gw - 1, int(u * self.gw))])

    def at(self, x: float, y: float, z: float) -> str:
        """What the plate draws on the ray to this point of a person: "behind" (clearly beyond them), "hides" (clearly in
        front: the sheet covers them) or "inside" (about as far as they are). "out": not in the picture."""
        uv = self.pixel(x, y, z)
        if not uv:
            return "out"
        far = math.dist((x, y, z), self.o)
        d = self.drawn(*uv)
        if d > far + max(.3, .1 * far):
            return "behind"
        if d + SHEET_BACK[0] + SHEET_BACK[1] * d < far - CLEAR:
            return "hides"
        return "inside"

    def legs(self, x: float, y: float) -> list[str]:
        side = (self.r[0] * SIDE, self.r[1] * SIDE)
        return [self.at(x + k * side[0], y + k * side[1], z) for k in (0, -1, 1) for z in LEGS]

    def inside(self, x: float, y: float) -> bool:
        return self.legs(x, y).count("inside") >= 2


def behind_in_plan(cam: dict, x: float, y: float, landmarks: list[dict]) -> bool:
    """The plan puts a thing at leg height between the plate's camera and (x, y)."""
    ox, oy = float(cam["x"]), float(cam["y"])
    for m in landmarks or []:
        z0 = float(m.get("z") or 0)
        if not (z0 <= .6 and z0 + float(m.get("h") or 0) >= .5):
            continue
        hx, hy = float(m.get("w") or 0) / 2, float(m.get("d") or 0) / 2
        mx, my = float(m["x"]), float(m["y"])
        if abs(x - mx) <= hx and abs(y - my) <= hy:
            continue   # standing on it: not between
        # the segment against the box (slab test)
        t0, t1 = 0.0, .95
        for o, d, lo, hi in ((ox, x - ox, mx - hx, mx + hx), (oy, y - oy, my - hy, my + hy)):
            if abs(d) < 1e-9:
                if not lo <= o <= hi:
                    break
                continue
            a, b = (lo - o) / d, (hi - o) / d
            t0, t1 = max(t0, min(a, b)), min(t1, max(a, b))
        else:
            if t0 <= t1:
                return True
    return False


def place(view: PlateView, who: dict, others: list[dict], cam: dict | None = None, landmarks: list[dict] | None = None):
    """Where `who` ({x, y, pose}) stands out of every drawn thing: None when they already do (or sit, lie, or nowhere
    within REACH does); else the nearest such spot, on the side of things the plan puts them."""
    if str(who.get("pose") or "stand") not in ("stand", "walk"):
        return None
    x, y = float(who["x"]), float(who["y"])
    if not view.inside(x, y):
        return None
    want = "hides" if cam and behind_in_plan(cam, x, y, landmarks or []) else "behind"
    taken = [(float(o["x"]), float(o["y"])) for o in others if o is not who]
    to_cam = math.atan2(view.o[1] - y, view.o[0] - x)
    fallback = None
    r = STEP
    while r <= REACH + 1e-9:
        best = None
        for k in range(24):
            a = to_cam + k * math.pi / 12
            px, py = x + r * math.cos(a), y + r * math.sin(a)
            if not all(math.dist((px, py), t) >= SPACE for t in taken):
                continue
            seen = view.legs(px, py)
            if "inside" in seen:
                continue
            turn = abs((a - to_cam + math.pi) % (2 * math.pi) - math.pi)
            if seen[0] == want or seen[0] == "out":
                if best is None or turn < best[0]:
                    best = (turn, (round(px, 3), round(py, 3)))
            elif fallback is None:
                fallback = (round(px, 3), round(py, 3))
        if best:
            return best[1]
        r += STEP
    return fallback
