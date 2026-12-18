"""A place's floor plan and the camera that looks at it: where each person and thing of a scene falls in the frame,
computed instead of guessed scene by scene.

The owner (Tập 4, 2026-12-07): scenes 9-16 are one meal in one yard, but the old woman sat in four places, the tray
changed, Cường vanished and the haystacks moved - each picture's blocking was written on its own. Film crews draw a
floor plan of the set (top view: the house, the haystack, the gate, who sits where) and put each camera on it; the
picture then follows from where the camera stands (FilmAgent, arXiv 2501.12909: fixed actor positions and camera
setups per location). Here the director gives the plan in metres and, scene by scene, only who moves and from which
angle and how close the shot is; this module turns that into the frame's blocking (layout.people / layout.things).

Coordinates: metres on the ground, x to the east, y to the north. The camera is level (eye-level shots), a pinhole
whose horizon is the middle of the frame."""
from __future__ import annotations

import math
import re

POSES = ("stand", "walk", "sit", "kneel", "crouch", "lie")
FRAMES = ("wide", "medium", "close", "over_shoulder", "insert")
TALL = 1.6                                   # a standing adult, metres: layout's `size` is that height in the frame
EYE = {"stand": 1.5, "walk": 1.5, "sit": .75, "kneel": .85, "crouch": .7, "lie": .35}   # camera height for a shot on them
TALL = 1.6   # the stature EYE is for


def eye_height(p: dict) -> float:
    """Where a person's eyes are (m): EYE for their pose, for their own stature when it is known (`height`). Tập 5
    demo scene 15 (2026-12-10): a close-up framed for eyes at 1.55 m put Bà Sửu's (1.48 m tall) chin on the frame's
    lower edge, the taller villager behind her filling the picture."""
    return EYE.get(p.get("pose"), 1.5) * (float(p.get("height") or TALL) / TALL)
HFOV = {"wide": 62.0, "medium": 46.0, "close": 30.0, "over_shoulder": 46.0, "insert": 64.0}            # degrees across the frame
DIST = {"medium": 3.0, "close": 1.6}         # metres from the person the shot is on
COMPASS = {"north": (0.0, 1.0), "south": (0.0, -1.0), "east": (1.0, 0.0), "west": (-1.0, 0.0)}


def _unit(v: tuple[float, float]) -> tuple[float, float]:
    n = math.hypot(v[0], v[1])
    return (v[0] / n, v[1] / n) if n > 1e-9 else (0.0, 1.0)


def _sub(a, b) -> tuple[float, float]:
    return (a[0] - b[0], a[1] - b[1])


def _dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1]


def facing_vec(p: dict, people: dict[str, dict], marks: dict[str, tuple[float, float]]) -> tuple[float, float]:
    """Which way a person looks on the ground: at a person or a landmark by name, a compass word, or north."""
    f = str(p.get("faces") or "").strip()
    here = (p["x"], p["y"])
    if f in people and people[f] is not p:
        return _unit(_sub((people[f]["x"], people[f]["y"]), here))
    if f in marks:
        return _unit(_sub(marks[f], here))
    low = f.lower()
    for k, v in COMPASS.items():
        if k in low:
            return v
    return (0.0, 1.0)


class Camera:
    def __init__(self, pos, look, height: float, hfov: float, aspect: float, pitch: float = 0.0):
        self.pos, self.h, self.pitch = pos, height, pitch   # pitch: radians the camera looks down (an insert only)
        self.dir = _unit(_sub(look, pos))
        self.right = (self.dir[1], -self.dir[0])
        self.th = math.tan(math.radians(hfov) / 2)
        self.tv = self.th / aspect

    def lens(self) -> dict:
        """The lens, for a 3D render of the same shot (blockout.py): degrees across the frame, the downward tilt."""
        return {"hfov": round(math.degrees(2 * math.atan(self.th)), 2), "pitch": round(self.pitch, 4)}

    def project(self, pt: tuple[float, float], z: float = 0.0) -> tuple[float, float, float]:
        """(x 0-1 across the frame, y 0-1 down it, depth in metres) of a point on the ground plan at height z."""
        rel = _sub(pt, self.pos)
        f = _dot(rel, self.dir)
        if self.pitch:
            cs, sn = math.cos(self.pitch), math.sin(self.pitch)
            f, up = f * cs + (self.h - z) * sn, (z - self.h) * cs + f * sn
        else:
            up = z - self.h
        if f <= 1e-6:
            return (-9.0, -9.0, f)
        return (0.5 + _dot(rel, self.right) / (2 * f * self.th), 0.5 - up / (2 * f * self.tv), f)


SPAN = {"medium": 2.6, "close": 1.1, "over_shoulder": 2.0}   # metres across the frame where the one the shot is on stands
LOCK_MIN = 14.0   # the narrowest lens a shot from the plate's place takes (a crop of the plate past this is mush)


def _locked(base: tuple[float, float], look: tuple[float, float], frame: str, on: dict | None, at: tuple[float, float] | None,
            lens: float | None, aspect: float) -> Camera:
    """A shot of the cut-out way: the camera stays where the place's plate was drawn from and only turns and zooms, so
    the plate, warped, is its background and the counter of the 3D stands where the drawn counter is. Tập 5 trial scene
    9 (2026-12-10): the shot's camera stood elsewhere, Bà Tư was cut by the 3D counter across a shelf of jars in the
    picture. The turn keeps the frame inside the plate's."""
    plate = HFOV["wide"]
    target = (on["x"], on["y"]) if on else at or look
    if lens:
        hfov = float(lens)
    elif frame in SPAN and on:
        hfov = math.degrees(2 * math.atan(SPAN[frame] / 2 / max(.5, math.hypot(*_sub(target, base)))))
    else:
        hfov = plate
    hfov = max(LOCK_MIN, min(plate, hfov))
    a0 = math.atan2(look[1] - base[1], look[0] - base[0])
    turn = (math.atan2(target[1] - base[1], target[0] - base[0]) - a0 + math.pi) % (2 * math.pi) - math.pi
    room = math.radians(plate - hfov) / 2
    a = a0 + max(-room, min(room, turn))
    return Camera(base, (base[0] + math.cos(a), base[1] + math.sin(a)), 1.5, hfov, aspect)


def camera(cam: dict, frame: str, on: dict | None, over: dict | None, aspect: float, at: tuple[float, float] | None = None,
           lens: float | None = None, place: tuple[float, float] | None = None, locked: bool = False) -> Camera:
    """The camera of one shot. `cam`: the angle's position and the point it looks at ({x, y, to_x, to_y}); a medium or
    close shot moves in along the line from there to the person it is on (so it stays on the angle's side of them); an
    over-the-shoulder shot stands just behind `over`, on the angle's side of the line between the two, looking at `on`."""
    base, look = (float(cam["x"]), float(cam["y"])), (float(cam["to_x"]), float(cam["to_y"]))
    frame = frame if frame in FRAMES else "wide"
    if locked:
        return _locked(base, look, frame, on, at, lens, aspect)
    hfov = float(lens) if lens and frame in ("wide", "medium") else HFOV[frame]   # a wider lens to keep a group whole
    if frame == "over_shoulder" and on and over:
        a, b = (over["x"], over["y"]), (on["x"], on["y"])
        u = _unit(_sub(a, b))                      # from the one seen to the one whose shoulder we look over
        n = (-u[1], u[0])
        if _dot(_sub(base, a), n) < 0:             # the angle's side of the line between them (the 180-degree line)
            n = (-n[0], -n[1])
        pos = (a[0] + u[0] * .9 + n[0] * .45, a[1] + u[1] * .9 + n[1] * .45)
        # a lens that frames the one seen from the waist up, however far: 1.8 m across where they stand (the owner on
        # Tập 4 scenes 95, 108, "người bị bé": Huệ a small whole figure 2.4 m past Thảo's shoulder)
        # ... between two who talk; one looking across the yard at a group (Tập 4 scene 149, 7 m to the daybed and the
        # meal beside it) sees the group, 4.8 m across, as before
        dist = math.hypot(*_sub(b, pos))
        hfov = max(24.0, min(hfov, math.degrees(2 * math.atan((.9 if dist <= 3.5 else 2.4) / max(.5, dist)))))
        if lens:   # widened to keep the group around the one seen (sets._apply_stage)
            hfov = float(lens)
        return Camera(pos, b, eye_height(on), hfov, aspect)
    if frame in DIST and on and place:   # set where it sees a row square on (sets._apply_stage)
        return Camera((float(place[0]), float(place[1])), at or (on["x"], on["y"]), eye_height(on), hfov, aspect)
    if frame in DIST and on:
        p = (on["x"], on["y"])
        gap = math.hypot(*_sub(p, base))
        d = _unit(_sub(p, base))
        back = min(DIST[frame], gap) if gap > .3 else DIST[frame]
        pos = (p[0] - d[0] * back, p[1] - d[1] * back)
        return Camera(pos, at or p, eye_height(on), hfov, aspect)   # (a medium of a row: at its middle)
    if on:   # a wide shot of someone: from the angle's place, turned towards them
        look = (on["x"], on["y"])
    elif at:   # a wide shot of a group: turned towards the middle of them
        look = at
    return Camera(base, look, 1.5, hfov, aspect)


# what a thing can lie on: not a bed of greens or a heap of straw (a stake in the garden "lying on the rows of mustard
# greens", Tập 4 scene 173)
SURFACE = re.compile(r"\b(?:bed|daybed|cot|bench|veranda|porch|table|platform|chest|trunk|shelf|altar|stool|mat|plank|steps?)\b")


def resting(objs: list[dict], things: list[dict], plan: dict) -> None:
    """o["on"]: the bed, daybed, bench or veranda a movable thing lies on, from the plan. Tập 4 scene 159: the grain
    measure on the old woman's bed, seen close, was put on a wooden table the room does not have."""
    at = {str(t["what"]): t for t in things}
    for o in objs:
        t = at.get(o["what"])
        if not t:
            continue
        for m in plan.get("landmarks") or []:
            if .2 <= float(m.get("h") or 0) <= 1.2 and SURFACE.search(str(m["what"]).lower())                     and abs(float(t["x"]) - float(m["x"])) <= float(m.get("w") or 0) / 2                     and abs(float(t["y"]) - float(m["y"])) <= float(m.get("d") or 0) / 2:
                o["on"] = str(m["what"])
                break


def infront(objs: list[dict], src: list[dict], people: list[dict], cam: tuple[float, float], seen: set[str]) -> None:
    """o["front"]: who among those seen the thing stands between the camera and - the line from the camera to their feet
    crosses its footprint. Tập 4 scene 129: Thảo 0.5 m outside the duck pen's corner; the pen's box came lower in the
    frame than her feet, the picture said it was in front of her, and she was drawn inside it."""
    at = {str(t["what"]): t for t in src}
    for o in objs:
        t = at.get(o["what"])
        if not t:
            continue
        hw, hd = float(t.get("w") or .5) / 2, float(t.get("d") or .5) / 2
        front = []
        for p in people:
            if p["who"] not in seen or ground(t):
                continue
            d = math.hypot(p["x"] - cam[0], p["y"] - cam[1])
            n = max(2, int(d / .1))
            if any(abs(cam[0] + (p["x"] - cam[0]) * k / n - float(t["x"])) < hw and abs(cam[1] + (p["y"] - cam[1]) * k / n - float(t["y"])) < hd
                   for k in range(1, n) if d * (1 - k / n) > .3):
                front.append(p["who"])
        o["front"] = front


GROUND = re.compile(r"\b(?:ground|floor|earth|grass|sand|bricks|cobbles?|mat|rug|carpet)\b", re.I)


def seats(figs: list[dict], people: list[dict], plan: dict) -> None:
    """Who sits on what: the director's `on` first; else a bed, a bench or a veranda under them: f["seat"] = what. Tập 4 scenes 59-64: the old woman sat on her bed,
    the camera behind her looked at the door, the bed was not in the picture's boxes, and she was drawn on the floor."""
    at = {p["who"]: p for p in people}
    for f in figs:
        p = at.get(f["who"])
        if not p or f.get("pose") != "sit":
            continue
        if p.get("on"):   # what the director seated them on (sets: `on`): theirs to say, never guessed (#129)
            f["seat"] = str(p["on"])
            continue
        for m in plan.get("landmarks") or []:
            # a bed, bench, veranda; or a mat spread on the ground (the owner on Tập 4 scene 12, "mọi người ngồi đất à":
            # the guests of the meal drawn on the bare bricks beside a small mat)
            mat = float(m.get("h") or 0) < .1 and bool(re.search(r"\b(?:mats?|rugs?|carpets?)\b", str(m["what"]).lower()))
            if (mat or .2 <= float(m.get("h") or 0) <= 1.0) \
                    and abs(float(p["x"]) - float(m["x"])) <= float(m.get("w") or 0) / 2 + (.4 if mat else .15) \
                    and abs(float(p["y"]) - float(m["y"])) <= float(m.get("d") or 0) / 2 + (.4 if mat else .15):
                f["seat"] = str(m["what"])
                break


def _person(c: Camera, p: dict, g: tuple[float, float], edge: bool = False) -> dict | None:
    """`edge`: the one whose shoulder the camera looks over - their centre may lie past the frame's edge, their
    shoulder and back still fill that side."""
    x, feet, depth = c.project((p["x"], p["y"]), 0.0)
    # someone whose middle is past the frame's edge is left out: half a person at the edge came out as a body with no
    # arms or a cut-off group, and the one beside them vanished (Tập 4 scene 10: Cường cut, his neighbour gone)
    if depth < (.2 if edge else .35) or not (edge or .03 < x < .97):
        return None
    if edge:
        x = min(.94, max(.06, x))
    size = TALL / (2 * depth * c.tv)
    if size > 3.0 or feet > 2.5:   # nearer than any shot frames: keep where the head is, at layout's largest scale
        head = feet - .93 * size
        size = 3.0
        feet = min(2.5, head + .93 * size)
    to_cam = _unit(_sub(c.pos, (p["x"], p["y"])))
    cos = _dot(g, to_cam)
    facing = "front" if cos > .7 else "back" if cos < -.7 else ("right" if _dot(g, c.right) > 0 else "left")
    return {"who": p["who"], "x": round(x, 3), "feet": round(feet, 3), "size": round(size, 3),
            "pose": p.get("pose") if p.get("pose") in POSES else "stand", "facing": facing, "depth": round(depth, 2)}


BODY_W = .3   # a person's width for their height, as the frame sees them
EDGE_CUT = .3  # a figure losing more than this share of its width past the frame's side is cut by it


def cut_by_frame(f: dict, aspect: float, feet_too: bool = False) -> bool:
    """A staged figure the frame cuts: past its side by more than EDGE_CUT of its width, or (feet_too) standing
    nearer than the frame's foot takes in, cut at the knees."""
    w = BODY_W * float(f["size"]) / aspect
    if w <= 0:
        return False
    out = max(0.0, float(f["x"]) + w / 2 - 1, -(float(f["x"]) - w / 2))
    return out / w > EDGE_CUT or (feet_too and float(f["feet"]) > 1.08)


def behind(figs: list[dict], aspect: float, skip: tuple[str, ...] = ()) -> list[tuple[str, str]]:
    """(far, near): someone the camera sees standing right behind a nearer person, most of them hidden. Tập 5 trial
    scene 2 (2026-12-10): Bà Sửu on the road stood just behind Cường's shoulder; the drawing put her beside him at the
    counter four times running. `skip`: people who may be behind (the shoulder the camera looks over is in front)."""
    out = []
    for b in figs:
        if b["who"] in skip:
            continue
        wb = b["size"] * BODY_W / aspect
        for a in figs:
            if a is b or a.get("depth", 0) >= b.get("depth", 0) - .5:
                continue
            wa = a["size"] * BODY_W / aspect
            if abs(a["x"] - b["x"]) < (wa + wb) / 2 * .8:
                out.append((b["who"], a["who"]))
                break
    return out


def lift(t: dict) -> float:
    """How high above the floor a landmark begins: its `z`, or for an older plan without one, a shelf, window or
    hanging thing at the height it is on the wall. Tập 4 scene 53: the lamp shelf counted as lying on the floor, and
    a close picture of the lamp drew it as large as the bed."""
    if t.get("z") is not None:
        return max(0.0, float(t["z"]))
    w = str(t.get("what") or "").lower()
    return 1.4 if "shelf" in w or "altar" in w else 1.0 if "window" in w else 1.8 if "hanging" in w else 0.0


HEAD = {"stand": 1.6, "walk": 1.6, "sit": .9, "kneel": 1.1, "crouch": .95, "lie": .4}   # the top of the head, metres
OPENING = re.compile(r"\b(?:doors?|doorways?|gates?|gateways?|windows?|openings?|arch(?:way)?|paths?|steps?|paving|mats?|trees?)\b")


def hidden(plan: dict, c: Camera, p: dict) -> str:
    """The landmark that stands between the camera and someone's head, '' when they are in sight: a haystack, a house,
    a hedge taller than the line from the lens to the top of their head where it crosses. Tập 4 scene 1 (2026-12-08):
    the courtyard's angle stood beside the round haystack and turned to Thảo by the garden fence; the line ran through
    the stack, the 3D blockout showed a wall of straw and her box on it, and the picture was to draw her there. A
    door, a gate, a window, a path, a tree (seen past its trunk) hides nobody; nor does what the camera or they stand in."""
    head = HEAD.get(p.get("pose") or "stand", 1.6)
    px, py = float(p["x"]), float(p["y"])
    d = math.hypot(px - c.pos[0], py - c.pos[1])
    if d < .6:
        return ""
    n = max(4, int(d / .1))
    for m in plan.get("landmarks") or []:
        h = float(m.get("h") or 0)
        if h < 1.2 or lift(m) > .05 or ground(m) or inner_part(m, plan) or OPENING.search(str(m.get("what") or "").lower()):
            continue
        mx, my = float(m["x"]), float(m["y"])
        hw, hd = float(m.get("w") or 0) / 2 - .05, float(m.get("d") or 0) / 2 - .05
        if hw <= 0 or hd <= 0 or (abs(c.pos[0] - mx) < hw and abs(c.pos[1] - my) < hd) or (abs(px - mx) < hw and abs(py - my) < hd):
            continue
        for k in range(1, n):
            f = k / n
            if d * f < .3 or d * (1 - f) < .35:
                continue
            x, y = c.pos[0] + (px - c.pos[0]) * f, c.pos[1] + (py - c.pos[1]) * f
            if abs(x - mx) < hw and abs(y - my) < hd and h > c.h + (head - c.h) * f:
                return str(m["what"])
    return ""


def _thing(c: Camera, t: dict) -> dict | None:
    hw, hd, top = float(t.get("w") or .5) / 2, float(t.get("d") or .5) / 2, max(.02, float(t.get("h") or .3))
    z0 = lift(t)
    pts = []
    # points over the whole of it, not its corners alone: a mat the camera stands at the edge of has its near corners
    # behind the camera, and the box of the far ones was a strip far away (Tập 4 scene 15: the meal's mats a small rug).
    # Only the points inside the frame's sides count: a hedge running away from the camera had a near end far off to
    # the side, and its box, pulled to the frame's edge, came down over the yard in front of the people (scene 9)
    ni, nj = (max(5, min(25, int(2 * h_ / .75) + 1)) for h_ in (hw, hd))
    for i in range(ni):
        for j in range(nj):
            for z in (z0, z0 + top):
                x, y, depth = c.project((float(t["x"]) - hw + 2 * hw * i / (ni - 1), float(t["y"]) - hd + 2 * hd * j / (nj - 1)), z)
                if depth > .25 and -.02 <= x <= 1.02:
                    pts.append((x, y, depth))
    if len(pts) < 4:   # behind the camera
        return None
    l_, r_ = max(0.0, min(p[0] for p in pts)), min(1.0, max(p[0] for p in pts))
    t_, b_ = max(0.0, min(p[1] for p in pts)), min(1.0, max(p[1] for p in pts))
    if r_ - l_ < .03 or b_ - t_ < .02:
        return None
    return {"what": str(t["what"]), "x": round(l_, 3), "y": round(t_, 3), "w": round(r_ - l_, 3), "h": round(b_ - t_, 3),
            "depth": round(min(p[2] for p in pts), 2)}


def frame(plan: dict, cam: dict, shot: dict, people: list[dict], things: list[dict], aspect: float,
          keep: set[str] | None = None, cap: int = 6) -> dict:
    """One scene's blocking from the plan: {people, things, horizon, camera}. `people`: everyone in the place now
    ({who, x, y, pose, faces}); `things`: the movable things lying there now ({what, x, y, w, d, h}); `shot`: {frame, on,
    over}. The landmarks and things in view become object boxes (the scene's own props in `keep` first, then the
    nearer and larger), at most six; the people in view become figures."""
    by = {p["who"]: p for p in people}
    marks = {m["what"]: (float(m["x"]), float(m["y"])) for m in plan.get("landmarks") or []}
    marks.update({t["what"]: (float(t["x"]), float(t["y"])) for t in things})
    on, over = by.get(str(shot.get("on") or "")), by.get(str(shot.get("over") or ""))
    if shot.get("frame") == "insert":
        return _insert(plan, shot, people, things, aspect, by, marks)
    c = camera(cam, str(shot.get("frame") or "wide"), on, over, aspect, tuple(shot["at"]) if shot.get("at") else None, shot.get("lens"),
               tuple(shot["place"]) if shot.get("place") else None, bool(plan.get("locked")))
    ots = str(shot.get("over") or "") if shot.get("frame") == "over_shoulder" else ""
    # (someone behind a haystack or a house is not in the picture: left out, the staging finds an angle that sees them)
    figs = [f for p in people if (f := _person(c, p, facing_vec(p, by, marks), edge=p["who"] == ots))
            and (p["who"] == ots or not hidden(plan, c, p))]
    near = next((f for f in figs if f["who"] == ots), None) if ots else None
    if near:
        # whoever is behind the near shoulder is hidden by it: drawn, they were squeezed in at the edge beside that back
        # (the owner on Tập 4 scene 14: Lâm pressed against the old woman, nobody could tell who gave what to whom)
        figs = [f for f in figs if f is near or f["who"] == str(shot.get("on") or "") or abs(f["x"] - near["x"]) >= .16]
    seats(figs, people, plan)
    objs = [o for t in [*things, *(m for m in plan.get("landmarks") or [] if not ground(m) and not inner_part(m, plan))] if (o := _thing(c, t))]
    infront(objs, [*things, *(plan.get("landmarks") or [])], people, c.pos, {f["who"] for f in figs})
    resting(objs, things, plan)
    if str(shot.get("frame") or "wide") != "wide" and on:
        # framed as a camera operator does: the eyes of the one the shot is on on the upper third line (a level camera
        # at their eye height puts the head in the middle and the frame's top half empty) - a slight tilt, as a shift
        eye = c.project((on["x"], on["y"]), eye_height(on) + .05)[1]
        dy = .36 - eye if -1 < eye < 2 else 0.0
        for f in figs:
            f["feet"] = round(f["feet"] + dy, 3)
        for o in objs:
            top, bot = max(0.0, o["y"] + dy), min(1.0, o["y"] + o["h"] + dy)
            o["y"], o["h"] = round(top, 3), round(max(0.0, bot - top), 3)
        objs = [o for o in objs if o["h"] >= .02]
        horizon = .5 + dy
    else:
        horizon = .5
    keep = keep or set()
    objs.sort(key=lambda o: (not any(k in o["what"].lower() for k in keep), -(o["w"] * o["h"]) / max(.5, o["depth"])))
    return {"people": figs, "things": objs[:cap], "horizon": None if plan.get("indoor") or not .02 < horizon < .98 else round(horizon, 3),
            "camera": {"x": round(c.pos[0], 2), "y": round(c.pos[1], 2), "dir": [round(c.dir[0], 3), round(c.dir[1], 3)],
                       "height": c.h, **c.lens(), "shift": round(horizon - .5, 3)}}


def _insert(plan: dict, shot: dict, people: list[dict], things: list[dict], aspect: float, by: dict, marks: dict) -> dict:
    """A close picture of hands or a thing inside the place, which keeps the place: `on` is the person whose hands
    (seen from just behind their head, looking where they look, they themselves not drawn) or a thing or landmark by
    name (from a metre away, from the side the camera of the angle is on). Everyone else in view is drawn, small,
    where they are (Tập 4 scene 22: Huệ, who had just come in at the gate, was gone from the hands' picture; scene 23:
    the grain measure lay in a basket in another village)."""
    who = by.get(str(shot.get("on") or ""))
    if who:
        g = facing_vec(who, by, marks)
        pos = (who["x"] - g[0] * .25, who["y"] - g[1] * .25)
        look = (who["x"] + g[0] * 3, who["y"] + g[1] * 3)
        h = eye_height(who)
        aim = (.8, h * .55)   # the hands: 0.55 m in front of the eyes' foot, a little above half the eye height
        c = Camera(pos, look, h, HFOV["insert"], aspect)
        others = [p for p in people if p is not who]
    else:
        t = next((x for x in [*things, *(plan.get("landmarks") or [])] if x["what"] == shot.get("on")), None)
        cam = (plan.get("cams") or {}).get(str(shot.get("angle") or "")) or next(iter((plan.get("cams") or {}).values()), None)
        if not t or not cam:
            return {"people": [], "things": [], "horizon": None, "camera": None}
        p = (float(t["x"]), float(t["y"]))
        d0 = math.atan2(p[1] - float(cam["y"]), p[0] - float(cam["x"]))

        def blocked(a: float) -> int:   # people between this camera and the thing
            q = (p[0] - math.cos(a) * 1.2, p[1] - math.sin(a) * 1.2)
            return sum(1 for o in people if math.hypot(o["x"] - q[0], o["y"] - q[1]) < 1.3 and _dot(_sub((o["x"], o["y"]), q), (math.cos(a), math.sin(a))) < 1.2)
        # from the angle's side, turned at most 90 degrees to see past someone sitting in the way
        a = min((d0 + math.radians(k) for k in (0, 45, -45, 90, -90)), key=lambda a: (blocked(a), abs(a - d0)))
        d = (math.cos(a), math.sin(a))
        z0 = lift(t)   # a lamp on a wall shelf: seen from its own height, not from a table's
        # close in on it, the thing filling the frame (the owner on Tập 4 scene 163, "mất người, có thể do zoom chưa
        # hết": a picture of the measure that showed half the room and nobody in it): a lens about three times its size
        span = max(.25, float(t.get("w") or .3), float(t.get("d") or .3))
        hfov_t = max(30.0, min(HFOV["insert"], math.degrees(2 * math.atan(1.5 * span / 1.2))))
        c = Camera((p[0] - d[0] * 1.2, p[1] - d[1] * 1.2), p, max(1.0, z0 + .15), hfov_t, aspect)
        aim = (1.2, z0 + max(.02, float(t.get("h") or .3)))
        others = people
    # the camera looks down at the hands or the thing, which sit a little below the middle of the picture
    # (low in the frame and not steeply, so the place and whoever is in it stay in the picture behind)
    pitch = max(0.0, math.atan2(c.h - aim[1], aim[0]) - math.atan(.7 * c.tv))
    c = Camera(c.pos, (c.pos[0] + c.dir[0], c.pos[1] + c.dir[1]), c.h, math.degrees(2 * math.atan(c.th)), aspect, pitch)
    figs = [f for p in others if (f := _person(c, p, facing_vec(p, by, marks))) and not hidden(plan, c, p)]
    seats(figs, people, plan)
    objs = sorted((o for t in [*things, *(m for m in plan.get("landmarks") or [] if not ground(m) and not inner_part(m, plan))] if (o := _thing(c, t))), key=lambda o: o["depth"])
    resting(objs, things, plan)
    hz = .5 - math.tan(pitch) / (2 * c.tv)   # where the level horizon falls in the tilted frame
    return {"people": figs, "things": objs[:6], "horizon": None if plan.get("indoor") or not .02 < hz < .98 else round(hz, 3),
            "camera": {"x": round(c.pos[0], 2), "y": round(c.pos[1], 2), "dir": [round(c.dir[0], 3), round(c.dir[1], 3)], "height": c.h, **c.lens(), "shift": 0.0}}


def stuck(plan: dict, cam: dict | None) -> str:
    """What a computed camera stands in, '' when it stands free: outside the room, or inside a wall, a building, a
    hedge (a landmark 1.2 m high or more - a camera may stand on a veranda, among vegetables or by a bed)."""
    if not cam:
        return ""
    x, y, size = float(cam["x"]), float(cam["y"]), float(plan.get("size") or 20)
    if not (-.6 <= x <= size + .6 and -.6 <= y <= size + .6) and plan.get("indoor"):   # (a doorstep outside is fine)
        return "outside the room"
    for m in plan.get("landmarks") or []:
        if float(m.get("h") or 0) >= 1.2 and abs(x - float(m["x"])) < float(m.get("w") or 0) / 2 and abs(y - float(m["y"])) < float(m.get("d") or 0) / 2:
            return str(m["what"])
    return ""


def ground(m: dict) -> bool:
    """The floor itself (a brick yard, a beaten-earth floor): not an object of the picture."""
    return float(m.get("h") or 0) < .15 and float(m.get("w") or 0) * float(m.get("d") or 0) > 25


def inner_part(m: dict, plan: dict) -> bool:
    """A thin landmark standing inside a bulkier one at least half its height - the bamboo pole a haystack is built
    around: part of it, not an object of its own. Boxed apart, it was drawn as a bare pole with cross-sticks over a low
    heap of straw (Tập 4 courtyard, 2026-12-07). A pillar on a low veranda is its own thing (the veranda is not tall)."""
    w, d, h = (float(m.get(k) or 0) for k in ("w", "d", "h"))
    if max(w, d) > .4:
        return False
    for o in plan.get("landmarks") or []:
        ow, od, oh = (float(o.get(k) or 0) for k in ("w", "d", "h"))
        if o is not m and ow * od >= 4 * max(w * d, .01) and oh >= h / 2 \
                and abs(float(m["x"]) - float(o["x"])) <= ow / 2 and abs(float(m["y"]) - float(o["y"])) <= od / 2:
            return True
    return False


def apart(people: list[dict], a: str, b: str) -> float:
    by = {p["who"]: p for p in people}
    if a not in by or b not in by:
        return 0.0
    return math.hypot(by[a]["x"] - by[b]["x"], by[a]["y"] - by[b]["y"])


_PILLAR = re.compile(r"\b(?:pillars?|columns?|posts?)\b")
_BAMBOO = re.compile(r"\bbamboo\b.*\bhedge\b|\bhedge\b.*\bbamboo\b|\bbamboo (?:grove|row|wall|screen)\b")
_WALLISH = re.compile(r"\b(?:wall|fence|house|hut|building)\b")
CLUMP = 2.5         # a bamboo clump's width, metres
CLUMP_EVERY = 5.0   # one clump each this many metres of the hedge it replaces
SET_BACK = 2.5      # how far a clump stands back from the wall it ran along


def _long_axis(m: dict) -> str:
    return "y" if float(m.get("d") or 0) >= float(m.get("w") or 0) else "x"


def tidy(plan: dict) -> list[str]:
    """Fixes, in place, what a plan says that a village does not look like, and says what it changed:
    - pillars standing with nothing on them get the roof they hold up ("veranda roof"): Tập 5's house front had four
      veranda pillars and no roof, and every picture drew them standing free in front of the wall (owner, 2026-12-11);
    - a bamboo hedge running as a long wall becomes separate clumps along its line, pushed back from a wall or fence
      it ran along: Tập 5's lane had 4 m bamboo walls on the line of its low walls, and every picture of it was a
      corridor of bamboo (owner: "Các hàng tre cạnh tường nhà cũng sai")."""
    done = []
    lms = plan.setdefault("landmarks", [])
    size = float(plan.get("size") or 20)
    pillars = [m for m in lms if _PILLAR.search(str(m.get("what", "")).lower()) and float(m.get("h") or 0) >= 1.8
               and float(m.get("z") or 0) < .5]
    if len(pillars) >= 2:
        top = max(float(m["h"]) for m in pillars)
        x0 = min(float(m["x"]) - float(m.get("w") or .3) / 2 for m in pillars)
        x1 = max(float(m["x"]) + float(m.get("w") or .3) / 2 for m in pillars)
        y0 = min(float(m["y"]) - float(m.get("d") or .3) / 2 for m in pillars)
        y1 = max(float(m["y"]) + float(m.get("d") or .3) / 2 for m in pillars)
        roofed = any("roof" in str(m.get("what", "")).lower() and float(m.get("z") or 0) >= top - .6
                     and float(m["x"]) - float(m.get("w") or 0) / 2 <= x1 and float(m["x"]) + float(m.get("w") or 0) / 2 >= x0
                     and float(m["y"]) - float(m.get("d") or 0) / 2 <= y1 and float(m["y"]) + float(m.get("d") or 0) / 2 >= y0
                     for m in lms)
        if not roofed:
            # it reaches back to the nearest building the pillars stand in front of
            house = min((m for m in lms if _WALLISH.search(str(m.get("what", "")).lower()) and float(m.get("h") or 0) >= 2
                         and m not in pillars), default=None,
                        key=lambda m: math.hypot(float(m["x"]) - (x0 + x1) / 2, float(m["y"]) - (y0 + y1) / 2))
            if house:
                hx0, hx1 = float(house["x"]) - float(house.get("w") or 0) / 2, float(house["x"]) + float(house.get("w") or 0) / 2
                hy0, hy1 = float(house["y"]) - float(house.get("d") or 0) / 2, float(house["y"]) + float(house.get("d") or 0) / 2
                if x1 - x0 >= y1 - y0:   # a row of pillars east-west: the roof runs north or south to the house
                    y0, y1 = (min(y0, hy1), max(y1, hy1)) if hy1 <= y0 + .5 else (min(y0, hy0), max(y1, hy0))
                else:
                    x0, x1 = (min(x0, hx1), max(x1, hx1)) if hx1 <= x0 + .5 else (min(x0, hx0), max(x1, hx0))
            word = "veranda roof" if any("veranda" in str(m.get("what", "")).lower() for m in pillars) else "roof on the pillars"
            lms.append({"what": word, "x": round((x0 + x1) / 2, 2), "y": round((y0 + y1) / 2, 2),
                        "w": round(x1 - x0 + .6, 2), "d": round(y1 - y0 + .6, 2), "h": .3, "z": round(top, 2)})
            done.append(f"thêm {word} trên {len(pillars)} cột")
    walls = [m for m in lms if _WALLISH.search(str(m.get("what", "")).lower()) and not _BAMBOO.search(str(m.get("what", "")).lower())]
    out = []
    for m in lms:
        w = str(m.get("what", "")).lower()
        ax = _long_axis(m)
        length = float(m.get("d" if ax == "y" else "w") or 0)
        if not _BAMBOO.search(w) or length < 6:
            out.append(m)
            continue
        across = "x" if ax == "y" else "y"
        c = float(m[across])
        lo, hi = float(m[ax]) - length / 2, float(m[ax]) + length / 2
        # a wall or fence on (nearly) the same line, overlapping it: the clumps stand back from it, away from the middle
        # of the place (the lane, the yard) the wall closes
        near = next((v for v in walls if _long_axis(v) == ax and abs(float(v[across]) - c) < 1.5
                     and float(v[ax]) - float(v.get("d" if ax == "y" else "w") or 0) / 2 < hi
                     and float(v[ax]) + float(v.get("d" if ax == "y" else "w") or 0) / 2 > lo), None)
        if near is not None:
            c = float(near[across]) + (SET_BACK if c >= size / 2 or float(near[across]) >= size / 2 else -SET_BACK)
            c = min(max(c, CLUMP / 2), size - CLUMP / 2)
        n = max(1, round(length / CLUMP_EVERY))
        for k in range(n):
            at = lo + (k + .5) * length / n
            out.append({"what": "bamboo clump", ax: round(at, 2), across: round(c, 2), "w": CLUMP, "d": CLUMP,
                        "h": max(float(m.get("h") or 0), 5.0), "z": 0})
        done.append(f"vách tre {length:.0f} m thành {n} bụi" + (" lùi khỏi tường" if near is not None else ""))
    plan["landmarks"] = out
    return done



_OVERHEAD = re.compile(r"\b(?:canopy|crown|foliage|leaves|branches|roof|eaves?|awning|overhang|pergola|trellis)\b")


def overhead(m: dict) -> bool:
    """A thing over people's heads, not on the ground where they stand: up in the air (lift 1.5 m or more), or a
    tree's leaves or a roof by its name even when the plan put it at the floor."""
    return lift(m) >= 1.5 or bool(_OVERHEAD.search(str(m.get("what") or "").lower()))


def check(plan: dict, people: list[dict]) -> list[str]:
    """What is impossible in a plan: someone outside the place, inside a tall landmark's footprint, two people on the
    same spot."""
    out = []
    size = float(plan.get("size") or 30)
    for p in people:
        if not (-1 <= p["x"] <= size + 1 and -1 <= p["y"] <= size + 1):
            out.append(f"{p['who']} at ({p['x']:.1f}, {p['y']:.1f}) is outside the place ({size:.0f} m)")
        for m in plan.get("landmarks") or []:
            if overhead(m):   # a tree's leaves, a roof, an awning: one stands under them (Tập 6: 63 false "inside the banyan canopy" a run)
                continue
            if float(m.get("h") or 0) > 1.0 and abs(p["x"] - float(m["x"])) < float(m.get("w") or 0) / 2 - .1 \
                    and abs(p["y"] - float(m["y"])) < float(m.get("d") or 0) / 2 - .1:
                out.append(f"{p['who']} stands inside {m['what']}")
    for i, a in enumerate(people):
        for b in people[i + 1:]:
            if math.hypot(a["x"] - b["x"], a["y"] - b["y"]) < .35:
                out.append(f"{a['who']} and {b['who']} are on the same spot")
    return out


def draw(plan: dict, people: list[dict], things: list[dict], cams: dict[str, dict], out, shot_cam: dict | None = None):
    """The plan seen from above, for the owner and for checking: landmarks, things, people with the way they face,
    the angles' cameras."""
    from PIL import Image, ImageDraw, ImageFont

    size = float(plan.get("size") or 30)
    px = 640
    s = px / size
    img = Image.new("RGB", (px, px), (245, 240, 228))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 13)
    except OSError:
        font = ImageFont.load_default()
    P = lambda x, y: (x * s, px - y * s)   # noqa: E731
    for m in plan.get("landmarks") or []:
        x, y, w, dd = float(m["x"]), float(m["y"]), float(m.get("w") or 1), float(m.get("d") or 1)
        a, b = P(x - w / 2, y + dd / 2), P(x + w / 2, y - dd / 2)
        d.rectangle([a, b], fill=(200, 185, 150), outline=(120, 100, 70))
        d.text((a[0] + 2, a[1] + 1), m["what"][:28], fill=(60, 40, 20), font=font)
    for t in things:
        x, y, w, dd = float(t["x"]), float(t["y"]), float(t.get("w") or .5), float(t.get("d") or .5)
        d.rectangle([P(x - w / 2, y + dd / 2), P(x + w / 2, y - dd / 2)], fill=(170, 200, 160), outline=(70, 110, 60))
        d.text(P(x - w / 2, y - dd / 2), t["what"][:22], fill=(40, 80, 30), font=font)
    for aid, c in cams.items():
        a, b = P(float(c["x"]), float(c["y"])), P(float(c["to_x"]), float(c["to_y"]))
        d.line([a, b], fill=(120, 120, 220), width=1)
        d.rectangle([a[0] - 5, a[1] - 5, a[0] + 5, a[1] + 5], fill=(60, 60, 200))
        d.text((a[0] + 6, a[1] - 6), aid[:24], fill=(40, 40, 160), font=font)
    if shot_cam:
        a = P(shot_cam["x"], shot_cam["y"])
        dx, dy = shot_cam["dir"]
        d.line([a, P(shot_cam["x"] + dx * 3, shot_cam["y"] + dy * 3)], fill=(220, 40, 40), width=3)
        d.ellipse([a[0] - 6, a[1] - 6, a[0] + 6, a[1] + 6], fill=(220, 40, 40))
    by = {p["who"]: p for p in people}
    marks = {m["what"]: (float(m["x"]), float(m["y"])) for m in plan.get("landmarks") or []}
    for p in people:
        g = facing_vec(p, by, marks)
        a = P(p["x"], p["y"])
        d.line([a, P(p["x"] + g[0] * .9, p["y"] + g[1] * .9)], fill=(30, 30, 30), width=2)
        r = 7 if p.get("pose") in ("stand", "walk") else 9
        d.ellipse([a[0] - r, a[1] - r, a[0] + r, a[1] + r], fill=(200, 60, 60) if p.get("pose") in ("stand", "walk") else (230, 140, 40))
        d.text((a[0] + 9, a[1] + 2), f"{p['who'][:18]} ({p.get('pose', '')})", fill=(0, 0, 0), font=font)
    img.save(out)
    return out
