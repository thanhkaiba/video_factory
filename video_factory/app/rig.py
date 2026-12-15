"""The 3D way of making a scene (the owner, 2026-12-09/10: "3D điều khiển chuyển động"; Tập 4's faults - the lip sync,
the ugly clips, stills mixed with clips - studied on the 4090 and the 1660 on Tập 4's scenes 123-130 before this was
written, research notes in the session's lpcalm/NOTES.md):

 1. rig: the scene's staged place and people in Blender (rig_bpy.py), each person an MPFB body of their age and build,
    posed from the motion library (Mixamo clips: the AI picks the clip, the moment the picture shows and, for a moving
    scene, where in the clip it starts, played at its own speed); the camera framed on the subject by the shot's size
    and opened until their whole action stays in the frame.
 2. start frame (pipeline/rigdraw.py): drawn on the 3D (the pose map and the depth as ControlNets), painted again from
    the characters' sheets and the place's plate, with words written from what the 3D shows; each drawing checked
    against the 3D preview by the vision model (people counted, where, pose, facing), drawn again with another seed
    when it does not match.
 3. clip: a moving scene by Wan 2.2 VACE from the start frame and the 3D depth frames (a held prop stays one piece and
    nobody walks into the empty space: the depth holds it), about 3 s; a speaking one by LivePortrait + JoyVASA on the
    start frame (a job for the machine that has it: peerjob "talk"), lips only, the head still, blinks, the mood as a
    light preset (the owner: "buồn vừa").
Switched on by the channel's "rig3d"."""
from __future__ import annotations

import json
import math
import re
import subprocess
from pathlib import Path

from . import blockout, cast, config

FPS = 16                     # Wan's frame rate: a clip of n frames lasts (n - 1) / 16 s
BPY = Path(__file__).with_name("rig_bpy.py")


def on(cfg: dict) -> bool:
    return bool((cfg or {}).get("rig3d"))


def cutout(cfg: dict) -> bool:
    """The channel's scenes made of cut-outs (the owner, 2026-12-10): each person's sheet cut out and set on the 3D,
    the place's own plate behind, every shot from where that plate was drawn. `rig3d: "cutout"`."""
    return (cfg or {}).get("rig3d") == "cutout"


def library() -> Path:
    """The motion clips (Mixamo FBX, one action each), with library.json: each clip's length in seconds."""
    return Path(config.get("motion_library") or (config.DATA.parent / "tools" / "motions"))


_INDEX = r'''
import bpy, json, sys
from pathlib import Path
d = Path(sys.argv[sys.argv.index("--") + 1])
out = {}
fps = bpy.context.scene.render.fps / bpy.context.scene.render.fps_base
for f in sorted(d.glob("*.fbx")):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(f), automatic_bone_orientation=False, ignore_leaf_bones=True)
    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE" and o.animation_data and o.animation_data.action), None)
    if arm:
        f0, f1 = arm.animation_data.action.frame_range
        out[f.stem] = round((f1 - f0) / fps, 2)
json.dump(out, open(d / "library.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("INDEX_OK", len(out))
'''


def clips() -> dict[str, float]:
    """{clip name: seconds}, measured once in Blender (library.json)."""
    d = library()
    idx = d / "library.json"
    names = sorted(f.stem for f in d.glob("*.fbx"))
    have = json.loads(idx.read_text(encoding="utf-8")) if idx.exists() else {}
    if names and set(names) - set(have):
        exe = blockout.blender()
        if not exe:
            raise RuntimeError("chưa có Blender")
        script = d / "_index_bpy.py"
        script.write_text(_INDEX, encoding="utf-8")
        subprocess.run([exe, "-b", "--python", str(script), "--", str(d)], capture_output=True, timeout=1800, **_quiet())
        have = json.loads(idx.read_text(encoding="utf-8")) if idx.exists() else {}
    return {n: float(have[n]) for n in names if n in have}


def _quiet() -> dict:
    return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}


def ready() -> tuple[bool, str]:
    if not blockout.blender():
        return False, "chưa có Blender"
    if not any(library().glob("*.fbx")):
        return False, f"chưa có thư viện động tác ({library()})"
    return True, ""


# ---------------------------------------------------------------- bodies
def _look(c: dict) -> str:
    return str(c.get("look") or c.get("name") or "").lower()


def woman(c: dict) -> bool:
    t = (str(c.get("name") or "") + " " + _look(c)).lower()
    return bool(re.search(r"\b(?:woman|girl|wife|mother|grandmother|bà|cô|chị|mẹ|em gái)\b", t))


def age(c: dict) -> int:
    m = re.search(r"(\d{1,3})[- ]year[- ]old", _look(c))
    if m:
        return int(m.group(1))
    return 70 if re.search(r"\b(?:old|elderly|bà|ông)\b", (str(c.get("name") or "") + " " + _look(c)).lower()) else 35


def body(c: dict) -> tuple[dict, float, float]:
    """MPFB's macro sliders, the height (m) and a hunch (degrees) from the person's look."""
    look, a, w = _look(c), age(c), woman(c)
    # MPFB's age slider: 0.1875 = 11 years, 0.5 = 25, 1.0 = 90
    s = .5 + (a - 25) / 65 * .5 if a >= 25 else .1875 + (a - 11) / 14 * .3125
    thin = re.search(r"\b(?:thin|wiry|gaunt|tiny|lean|bony|slight|slim)\b", look)
    heavy = re.search(r"\b(?:heavy|plump|stout|fat|thick|broad|burly|stocky|heavy-set)\b", look)
    hb = {"gender": 0.0 if w else 1.0, "age": max(0.0, min(1.0, s)), "weight": .3 if thin else .75 if heavy else .5,
          "muscle": .35 if w else .55, "asian": 1.0, "african": 0.0, "caucasian": 0.0}
    h = (1.52 if w else 1.63) - (.12 if re.search(r"\b(?:tiny|small)\b", look) else 0) + (.07 if re.search(r"\btall\b", look) else 0) \
        - (.04 if a > 65 else 0)
    if a < 18:
        h = min(h, .8 + a * .05)
    hunch = 40 if re.search(r"\b(?:hunched|stooped|bent)\b", look) else 12 if a > 65 or re.search(r"\bround-backed|rounded back\b", look) else 0
    return hb, round(h, 2), hunch


def wear(c: dict) -> list[tuple[str, str]]:
    """MPFB clothes and hair (asset folder names): only the shape matters to the depth and the pose."""
    look = _look(c)
    if woman(c):
        top = "joepal_crude_t-shirt_female" if re.search(r"short-sleeved|t-shirt", look) else "toigo_basic_tucked_t-shirt"
        return [(top, "Clothes"), ("toigo_harem_pants", "Clothes"), ("rehmanpolanski_hair_bun_brown", "Hair")]
    return [("male_worksuit01", "Clothes"), ("short02", "Hair")]


# ---------------------------------------------------------------- the camera
# how much of the subject the frame holds (m across the subject, at their eyes) by the shot's size
SPAN = {"close": .55, "medium": 1.15, "over_shoulder": 1.0, "hands": .8, "low_angle": 1.6}


def _unit(x: float, y: float) -> tuple[float, float]:
    n = math.hypot(x, y) or 1.0
    return x / n, y / n


def _base(name: str) -> str:   # "Cường (áo trắng)" is Cường in another shirt
    m = cast._VARIANT.match(str(name or "").strip())
    return m.group(1).strip() if m else str(name or "").strip()


def _named(name: str, ppl: list[str]) -> str:
    """`name` as it is written among these people (an outfit's name for the same person), or ''."""
    if name in ppl:
        return name
    return next((p for p in ppl if name and _base(p) == _base(name)), "")


def subject(sc: dict, j: dict) -> str:
    """The person the shot is about: the one speaking, else the staging's "on", else the first in the cast."""
    ppl = [p["who"] for p in j.get("people") or []]
    for w in [*(sc.get("speakers") or []), (sc.get("staged") or {}).get("on") or "", *(sc.get("cast") or [])]:
        hit = _named(w, ppl)
        if hit:
            return hit
    return ""


def _blocked(cx: float, cy: float, s: dict, people: list[dict], skip=()) -> bool:
    """Someone (but `skip`) standing between the camera at (cx, cy) and the subject, near the line of view."""
    d = math.hypot(s["x"] - cx, s["y"] - cy)
    ex, ey = _unit(s["x"] - cx, s["y"] - cy)
    for p in people:
        if p is s or any(p is k for k in skip):
            continue
        along = (p["x"] - cx) * ex + (p["y"] - cy) * ey
        off = abs(-(p["x"] - cx) * ey + (p["y"] - cy) * ex)
        # by angle, as the lens sees it: a body near the camera hides far more than one near the subject
        if 0 < along < d - .2 and math.atan2(off, along) < math.atan2(.3, along) + math.atan2(.3, d):
            return True
    return False


OTS_MAX_FOV = 50   # degrees: wider, the speaker over the shoulder came out small and far


def _in_solid(j: dict, x: float, y: float) -> bool:
    """A camera spot inside something tall of the place (a wall, a shelf, a counter, a trunk), or off its plan."""
    size = float(j.get("size") or 0)
    if size and not (0 <= x <= size and 0 <= y <= size):
        return True
    for m in j.get("landmarks") or []:
        if float(m.get("h") or 0) < .8 or float(m.get("z") or 0) > 1.2 or m.get("kind") in ("canopy", "roof"):
            continue
        if abs(x - float(m["x"])) < float(m.get("w") or 0) / 2 + .2 and abs(y - float(m["y"])) < float(m.get("d") or 0) / 2 + .2:
            return True
    return False


def frame_cam(sc: dict, j: dict, width: int, height: int) -> None:
    """The camera placed as a camera operator frames the shot (the staged direction kept: the 180-degree line): at the
    subject's eye level, the eyes on the upper third, the distance from how much of the person the frame holds; a person
    standing in the way turns the camera round the subject until the view is clear. Shots wider than these keep the
    staged camera."""
    st = sc.get("staged") or {}
    shot = st.get("frame") or sc.get("shot") or ""   # the staging's own framing (it chose who is seen over whose shoulder)
    if shot not in SPAN or not j.get("people"):
        return
    ppl = {p["who"]: p for p in j["people"]}
    who = subject(sc, j)
    if not who:
        return
    s = ppl[who]
    eye = s.get("height", 1.55) * .93 * (.62 if s.get("pose") in ("sit", "kneel", "crouch") else 1.0)
    span = SPAN[shot]
    hfov = 40.0
    vfov = 2 * math.atan(math.tan(math.radians(hfov) / 2) * height / width)
    c = j["camera"]
    dx, dy = _unit(s["x"] - c["x"], s["y"] - c["y"])
    if shot == "over_shoulder":   # behind the listener's shoulder, looking at the one who speaks
        over = _named(st.get("over") or "", [p["who"] for p in j["people"] if p["who"] != who])
        others = [p for p in j["people"] if p["who"] != who]
        lis = next((p for p in others if p["who"] == over), None) or             min(others, key=lambda p: math.hypot(p["x"] - s["x"], p["y"] - s["y"]), default=None)
        if lis:
            ux, uy = _unit(s["x"] - lis["x"], s["y"] - lis["y"])
            nx, ny = -uy, ux
            side = 1 if (c["x"] - lis["x"]) * nx + (c["y"] - lis["y"]) * ny >= 0 else -1   # the staged side of the line
            # behind the listener, a little to the staged side; someone else standing in the view (the queue at Bà Tư's
            # counter, Tập 5) moves the camera further out, then to the other side; else the staged camera stays
            # the listener's shoulder at the side of the frame, never across the speaker: their body (as wide as the
            # 3D makes it, burly Cường's too) clear of the line to the speaker's face
            # how far behind the listener: a camera close to their back had to open the lens to 70 degrees to hold their
            # shoulder, and the speaker 2.6 m off came out a head the size of a thumbnail over the counter (Tập 5 trial
            # scene 9). As a camera operator does, it steps back (a longer lens, the shoulder at the frame's edge) as far
            # as the place lets it, and takes the distance that shows the speaker largest
            best = None
            for back in (.9, 1.3, 1.8, 2.4):
                far = int(13 * back / .9)   # (further back, the line to the speaker passes the listener nearer: wider steps aside)
                for off in [k * .1 * side for k in range(3, far)] + [-k * .1 * side for k in range(3, far)]:
                    cx_, cy_ = lis["x"] - ux * back + nx * off, lis["y"] - uy * back + ny * off
                    if back > .9 and _in_solid(j, cx_, cy_):
                        continue
                    ex, ey = _unit(s["x"] - cx_, s["y"] - cy_)
                    along = (lis["x"] - cx_) * ex + (lis["y"] - cy_) * ey
                    perp = abs(-(lis["x"] - cx_) * ey + (lis["y"] - cy_) * ex)
                    clear = math.atan2(perp, along) - math.atan2(.34, along) > math.atan2(.3, math.hypot(s["x"] - cx_, s["y"] - cy_))
                    if clear and not _blocked(cx_, cy_, s, j["people"], (s, lis)):
                        sd = 1 if off > 0 else -1
                        d_ = math.hypot(s["x"] - cx_, s["y"] - cy_)
                        vx, vy = _unit(s["x"] - cx_, s["y"] - cy_)
                        hf = math.degrees(2 * math.atan(math.tan(2 * math.atan(span / 2 / d_) / 2) * width / height))
                        sx, sy = lis["x"] - nx * .12 * sd - cx_, lis["y"] - ny * .12 * sd - cy_   # the listener's near shoulder
                        ang = math.degrees(math.acos(max(-1, min(1, (sx * vx + sy * vy) / (math.hypot(sx, sy) or 1)))))
                        fits = 2 * ang / .85 <= OTS_MAX_FOV + 1   # their shoulder in the frame at a lens no wider than that
                        hf = max(hf, min(OTS_MAX_FOV, 2 * ang / .85))
                        seen = d_ * math.tan(math.radians(hf) / 2)   # the frame's half width at the speaker: smaller, larger
                        if best is None or (fits, -seen) > (best[0], -best[1] + .02):
                            best = (fits, seen, cx_, cy_, sd, hf, d_)
                        break
            if best is None:
                return
            _, _, cx, cy, side, hfov, d = best
            ch = lis.get("height", 1.55) * .93 + .08
            aim = eye - span / 6
            j["camera"] = {"x": cx, "y": cy, "dir": list(_unit(s["x"] - cx, s["y"] - cy)), "height": ch, "hfov": hfov,
                           "pitch": math.atan2(ch - aim, d), "shift": 0.0, "fix": {"who": who, "eye": eye, "aim": aim, "d": d}}
            return
    d = span / 2 / math.tan(vfov / 2)
    aim = eye - span / 6
    ch = eye
    if shot == "hands":   # down on the hands at work, from a little above
        aim, ch = .6, 1.25
    elif shot == "low_angle":
        ch = .7
    fx_, fy_ = _unit(s.get("gx", 0.0) or 0.0, s.get("gy", 0.0) or 0.0)
    if abs(fx_) + abs(fy_) > .1:   # their face seen, from the front or three-quarter, on the staged side
        best = None
        for sgn in (1, -1):
            a = math.radians(35 * sgn)
            vx, vy = -(fx_ * math.cos(a) - fy_ * math.sin(a)), -(fx_ * math.sin(a) + fy_ * math.cos(a))
            score = vx * dx + vy * dy
            if best is None or score > best[0]:
                best = (score, vx, vy)
        dx, dy = best[1], best[2]
    ex, ey, cx, cy = dx, dy, s["x"] - dx * d, s["y"] - dy * d
    for turn in (0, 25, -25, 45, -45, 65, -65):
        a = math.radians(turn)
        ex, ey = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
        cx, cy = s["x"] - ex * d, s["y"] - ey * d
        if not any(0 < (p["x"] - cx) * ex + (p["y"] - cy) * ey < d and abs(-(p["x"] - cx) * ey + (p["y"] - cy) * ex) < .45
                   for p in j["people"] if p is not s):
            break
    j["camera"] = {"x": cx, "y": cy, "dir": [ex, ey], "height": ch, "hfov": hfov, "pitch": math.atan2(ch - aim, d), "shift": 0.0,
                   "fix": {"who": who, "eye": eye, "aim": aim, "d": d, "hands": shot == "hands", "close": shot == "close"}}


HALF_BODY = .25   # m, half a person's width as the lens sees them


def unhide(j: dict) -> list[str]:
    """Someone farther off standing right behind a nearer person, as the camera sees them, steps aside to the side of
    the nearer one with more room in the frame. Tập 5 trial scene 2 (2026-12-10): Bà Sửu stood on the road just behind
    Cường's shoulder, small and half hidden; four drawings in a row put her at the counter beside him. The subject of
    the shot stays where the staging put them (the camera was framed on them). Returns who moved."""
    cam = j.get("camera") or {}
    if not j.get("people") or "dir" not in cam:
        return []
    cx, cy = float(cam["x"]), float(cam["y"])
    ex, ey = _unit(*cam["dir"])
    half_fov = math.radians(float(cam.get("hfov") or 40)) / 2
    fixed = str((cam.get("fix") or {}).get("who") or "")

    def where(p: dict) -> tuple[float, float]:   # (distance along the view, angle off it in radians)
        along = (p["x"] - cx) * ex + (p["y"] - cy) * ey
        side = -(p["x"] - cx) * ey + (p["y"] - cy) * ex
        return along, math.atan2(side, along)

    moved = []
    for _ in range(3):
        changed = False
        order = sorted(j["people"], key=lambda p: where(p)[0])
        for k, b in enumerate(order):
            ab, tb = where(b)
            if b["who"] == fixed or ab < .5 or abs(tb) > half_fov:
                continue
            hb = math.atan2(HALF_BODY, ab)
            for a in order[:k]:
                aa, ta = where(a)
                if aa < .3 or aa > ab - .5 or abs(ta) > half_fov + math.atan2(HALF_BODY, aa):
                    continue
                ha = math.atan2(HALF_BODY, aa)
                if abs(ta - tb) >= (ha + hb) * .8:
                    continue
                # to the side of the nearer one with room in the frame, the nearer way first, and clear of everyone else
                # nearer too (the first try moved the queue's villager off Bà Tư's back onto Cường)
                def clear(g: float) -> bool:
                    for o in order[:k]:
                        ao, to = where(o)
                        if .3 <= ao <= ab - .5 and abs(to - g) < (math.atan2(HALF_BODY, ao) + hb) * .8:
                            return False
                    return abs(g) <= half_fov * .85
                goals = [g for g in sorted((ta + s * (ha + hb) * 1.15 for s in (1, -1)), key=lambda g: abs(g - tb)) if clear(g)]
                if not goals:
                    # no room in a tight shot: someone all but hidden behind the nearer one is left out of it, as a
                    # camera sees it - their bun peeping over Cường's shoulder in his close-ups was drawn as a second
                    # whole Bà Sửu (Tập 5 trial scenes 7 and 8)
                    if abs(ta - tb) < ha:
                        j["people"] = [p for p in j["people"] if p is not b]
                        moved.append(b["who"] + " (left out)")
                        changed = True
                    break
                g = goals[0]
                side = ab * math.tan(g)   # the same distance along the view, the new angle off it
                nx, ny = -ey, ex
                b["x"], b["y"] = round(cx + ex * ab + nx * side, 3), round(cy + ey * ab + ny * side, 3)
                if b["who"] not in moved:
                    moved.append(b["who"])
                changed = True
                break
            if not any(p is b for p in j["people"]):   # left out: the order is looked at again without them
                break
        if not changed:
            break
    return moved


# ---------------------------------------------------------------- the moves
PICK_SCHEMA = {"type": "object", "properties": {"people": {"type": "array", "items": {"type": "object", "properties": {
    "who": {"type": "string"}, "clip": {"type": "string"}, "start": {"type": "number"}, "why": {"type": "string"}},
    "required": ["who", "clip", "start", "why"], "additionalProperties": False}}},
    "required": ["people"], "additionalProperties": False}
PICK_SYSTEM = (
    "You are the animator of one shot of a hand-drawn animated film. Each person in the shot is a 3D body that takes its "
    "movement from a motion library. For every person listed, pick the library clip whose body movement best matches "
    "what the shot shows that person doing, and `start`: the second of that clip where the shot begins (the clip then "
    "plays at its own speed for the shot's length; a person who only stands, sits or listens takes an idle clip). A "
    "seated person takes a sitting clip, a kneeling one a kneeling clip, a crouching one a crouch clip. One small action "
    "per shot: when the shot is a still moment (the person talks or listens), pick the clip and second of the right "
    "stance and gesture. The camera does not move. why: a few words.\nMotion library (clip: seconds): ")
IDLE = {"sit": "Sitting Idle", "kneel": "Kneeling Idle", "crouch": "Crouch Idle", "lie": "Lying Down", "walk": "Walking"}


def pick(sb: dict, i: int, seconds: float, ask=None) -> dict[str, dict]:
    """{who: {"clip", "start"}} for scene i's staged people (kept in the scene: sc["rig"]["moves"])."""
    sc = sb["scenes"][i]
    st = sc.get("staged") or {}
    present = [p for p in st.get("present") or [] if p.get("who")]
    lib = clips()
    if not present or not lib:
        return {}
    have = ((sc.get("rig") or {}).get("moves") or {})
    if have and set(have) == {p["who"] for p in present} and all(m.get("clip") in lib for m in have.values()):
        return have
    from .pipeline import script

    prompt = json.dumps({"shot": sc.get("shot"), "picture": sc.get("image_prompt"), "action": sc.get("video_prompt") or sc.get("motion") or "",
                         "acting": sc.get("acting") or "", "seconds": round(seconds, 1),
                         "people": [{"who": p["who"], "pose": p.get("pose") or "stand", "faces": p.get("faces") or ""} for p in present]},
                        ensure_ascii=False)
    got = (ask or script._ask)(PICK_SYSTEM + ", ".join(f"{k}: {v:.1f}" for k, v in lib.items()), prompt, PICK_SCHEMA, max_tokens=3000)
    out = {}
    for p in present:
        g = next((x for x in got.get("people") or [] if x.get("who") == p["who"]), None) or {}
        clip = g.get("clip") if g.get("clip") in lib else IDLE.get(p.get("pose") or "", "Standing Idle")
        if clip not in lib:
            clip = next(iter(lib))
        out[p["who"]] = {"clip": clip, "start": max(0.0, min(float(g.get("start") or 0.0), max(0.0, lib[clip] - .1)))}
    sc.setdefault("rig", {})["moves"] = out
    return out


def times(move: dict, lib: dict[str, float], frames: int) -> list[float]:
    """Where in its clip (0..1) each of the shot's frames is: from `start`, at the clip's own speed, held at its end."""
    dur = max(.1, float(lib.get(move["clip"]) or 1.0))
    return [min(1.0, (float(move.get("start") or 0.0) + k / FPS) / dur) for k in range(max(1, frames))]


def frames_for(seconds: float) -> int:
    """A clip's frame count for a scene of this length: 4k + 1 (Wan), 2-4 s (past ~4 s strangers walk in)."""
    s = max(2.0, min(4.0, float(seconds or 3.0)))
    return int(round(s * FPS / 4)) * 4 + 1


# ---------------------------------------------------------------- Blender
def jobs_for(sb: dict, items: dict[int, int], folder: Path, width: int, height: int) -> list[dict]:
    """The Blender jobs of these scenes ({scene: frames}, 1 for a still start frame only)."""
    lib = clips()
    looks = {c["name"]: c for c in sb.get("cast") or [] if isinstance(c, dict) and c.get("name")}
    out = []
    for i, n in sorted(items.items()):
        j = blockout.scene_job(sb, i, width, height, folder / f"{i:03d}")
        if not j:
            continue
        moves = ((sb["scenes"][i].get("rig") or {}).get("moves") or {})
        for p in j["people"]:
            c = looks.get(p["who"]) or looks.get(cast.person(p["who"], list(looks.values()))) or {"name": p["who"]}
            p["body"], p["height"], p["hunch"] = body(c)
            p["wear"] = wear(c)
            m = moves.get(p["who"])
            if m and m.get("clip") in lib:
                p["clip"] = str(library() / f"{m['clip']}.fbx")
                p["times"] = times(m, lib, n)
                p["at"] = p["times"][0]
        frame_cam(sb["scenes"][i], j, width, height)
        unhide(j)
        if n > 1:
            j["frames"] = n
        out.append(j)
    return out


def render(jobs: list[dict], folder: Path, log=lambda m: None, timeout: float = 3600) -> None:
    """All the jobs in one Blender run, then each one's pose maps (the picture's, and frame by frame)."""
    if not jobs:
        return
    folder.mkdir(parents=True, exist_ok=True)
    spec = folder / "rig_spec.json"
    spec.write_text(json.dumps({"jobs": jobs, "blockout_bpy": str(Path(__file__).with_name("blockout_bpy.py"))}, ensure_ascii=False), encoding="utf-8")
    exe = blockout.blender()
    if not exe:
        raise RuntimeError("chưa có Blender")
    r = subprocess.run([exe, "-b", "--python", str(BPY), "--", str(spec)], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout, **_quiet())
    for line in r.stdout.splitlines():
        if line.startswith(("RIG_FAIL", "RIG_WIDEN", "WEAR_FAIL")):
            log(line[:300])
    for j in jobs:
        jf = Path(j["out"] + "_joints.json")
        if jf.exists():
            d = json.loads(jf.read_text(encoding="utf-8"))
            pose_map(d["people"], *d["size"], Path(j["out"] + "_pose.png"))


LIMBS = [(1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7), (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13), (1, 0),
         (0, 14), (14, 16), (0, 15), (15, 17)]
COLORS = [(255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0), (170, 255, 0), (85, 255, 0), (0, 255, 0), (0, 255, 85),
          (0, 255, 170), (0, 255, 255), (0, 170, 255), (0, 85, 255), (0, 0, 255), (85, 0, 255), (170, 0, 255), (255, 0, 255),
          (255, 0, 170), (255, 0, 85)]
COCO = ["nose", "neck", "r_sho", "r_elb", "r_wri", "l_sho", "l_elb", "l_wri", "r_hip", "r_knee", "r_ank", "l_hip", "l_knee",
        "l_ank", "r_eye", "l_eye", "r_ear", "l_ear"]


def pose_map(people: dict, width: int, height: int, dst: Path) -> None:
    """OpenPose COCO-18 colours on black, from the projected joints (what the pose ControlNet learned from)."""
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (width, height))
    dr = ImageDraw.Draw(im)
    for _who, P in people.items():
        pts = [P[k] for k in COCO]
        thick = max(4, int(abs(pts[1][1] - pts[8][1]) / 18))
        for n, (a, b) in enumerate(LIMBS):
            if pts[a][3] and pts[b][3] and pts[a][2] > 0 and pts[b][2] > 0:
                dr.line([tuple(pts[a][:2]), tuple(pts[b][:2])], fill=tuple(int(x * .6) for x in COLORS[n]), width=thick)
        for n, q in enumerate(pts):
            if q[3] and q[2] > 0:
                r = max(3, thick // 2 + 1)
                dr.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], fill=COLORS[n])
    im.save(dst)


# ---------------------------------------------------------------- what the 3D shows
def _inside(q: list, width: int, height: int) -> bool:
    return q[2] > 0 and 0 <= q[0] <= width and 0 <= q[1] <= height


def facts(joints: dict) -> list[dict]:
    """Each person the frame shows: where (left / middle / right, near or far), how much of the body, which way they
    face - read off the projected joints, so the words agree with the 3D."""
    width, height = joints["size"]
    out = []
    for who, P in (joints.get("people") or {}).items():
        seen = {k for k, q in P.items() if _inside(q, width, height)}
        if not seen:
            continue
        xs = [P[k][0] for k in seen]
        x = sum(xs) / len(xs) / width
        side = "left" if x < .36 else "right" if x > .64 else "middle"
        if any(k in seen for k in ("r_ank", "l_ank")):
            shown = "the whole body"
        elif any(k in seen for k in ("r_knee", "l_knee")):
            shown = "from the knees up"
        elif any(k in seen for k in ("r_hip", "l_hip")):
            shown = "from the waist up"
        elif any(k in seen for k in ("r_sho", "l_sho", "neck")):
            shown = "head and shoulders"
        else:
            shown = "only part of the head"
        face = [k for k in ("nose", "r_eye", "l_eye") if P[k][3]]
        if not face:
            facing = "with their back to the camera"
        elif len(face) == 3 and P["r_ear"][3] and P["l_ear"][3]:
            facing = "facing the camera"
        elif len(face) == 3:
            facing = "turned three-quarter to the camera"
        else:
            facing = "in profile"
        ys = [P[k][1] for k in seen]
        tall = (max(ys) - min(ys)) / height
        edge = min(P[k][0] for k in seen) < width * .04 or max(P[k][0] for k in seen) > width * .96
        out.append({"who": who, "side": side, "shown": shown, "facing": facing, "near": tall > .55 or shown in ("head and shoulders", "only part of the head"),
                    "cut_by_edge": edge, "x": round(x, 2)})
    return sorted(out, key=lambda f: f["x"])


def face_box(joints: dict, who: str) -> list[int] | None:
    """The box round `who`'s face in the picture (the talking clip animates that face, not another)."""
    P = (joints.get("people") or {}).get(who)
    if not P:
        return None
    width, height = joints["size"]
    pts = [P[k] for k in ("nose", "r_eye", "l_eye", "r_ear", "l_ear", "neck") if P[k][2] > 0]
    if not pts:
        return None
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    r = max(40.0, (max(xs) - min(xs)) * .9, (max(ys) - min(ys)) * .7)
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
    return [int(max(0, cx - r)), int(max(0, cy - r * 1.1)), int(min(width, cx + r)), int(min(height, cy + r * .6))]


WORDS_SCHEMA = {"type": "object", "properties": {"start": {"type": "string"}, "motion": {"type": "string"}},
                "required": ["start", "motion"], "additionalProperties": False}
WORDS_SYSTEM = (
    "You write the prompts of one shot of a hand-drawn animated film. Picture 1 is the shot's rough grey 3D layout: grey "
    "figures are the people, exactly where the camera sees them; the drawing will be made on top of it. You get the "
    "director's picture description, what the 3D shows of each person, each person's look, the acting note and the "
    "action.\n"
    "`start`: the description of the FIRST frame, under 1300 characters, in English: the kind of view and the place and "
    "light (from the director's words), then 'Exactly N people.' and each person the 3D shows, in the order left to "
    "right: where they are in the frame, how much of the body the frame shows and which way they face (as the 3D says: "
    "a person cut by the frame edge or seen from behind is still a person, described as only that), their look (age, "
    "build, face, hair, clothes, as given - the exact clothes), their pose at this moment and the expression on their "
    "face from the acting note (said plainly: 'his brows drawn together, mouth tight'). Nobody else. Nothing the 3D "
    "does not show. No camera words beyond the view, no story, no sound, no names.\n"
    "`motion`: the shot's one small action as it plays from that frame, under 300 characters, in English: who moves and "
    "how, said by their look (never a name), ending with 'Nobody else appears; the camera does not move.' For a shot "
    "where someone only talks: their small natural movement while talking.")


def looks_of(sb: dict, cid: int | None) -> dict:
    """name -> the look the person's sheet was drawn from: the channel's cast library first, the storyboard's words
    after. Tập 5 trial (2026-12-10): the storyboard said Bà Tư wore a dark brown headscarf and blouse, her sheet (from
    the library) a checked headscarf and a purple blouse; the start frame followed the words and the check let it by."""
    out = {}
    for c in sb.get("cast") or []:
        if isinstance(c, dict) and c.get("name"):
            lib = cast.find(cid, c["name"]) if cid is not None else None
            out[c["name"]] = str((lib or {}).get("look") or c.get("look") or "")
    return out


def words(sb: dict, sc: dict, seen: list[dict], preview: Path, ask=None, cid: int | None = None) -> dict:
    """{"start", "motion"}: the start frame and the clip said as the 3D shows them."""
    from .pipeline import script

    looks = looks_of(sb, cid)
    prompt = json.dumps({"director_picture": sc.get("image_prompt"), "shot": sc.get("shot"), "acting": sc.get("acting") or "",
                         "delivery": sc.get("delivery") or "", "action": sc.get("video_prompt") or sc.get("motion") or "",
                         "in_3d": [{**{k: f[k] for k in ("side", "shown", "facing", "near", "cut_by_edge")}, "look": looks.get(f["who"]) or f["who"]} for f in seen]},
                        ensure_ascii=False)
    return (ask or script._ask)(WORDS_SYSTEM, prompt, WORDS_SCHEMA, max_tokens=4000, images=[preview])


CHECK_SCHEMA = {"type": "object", "properties": {"people_in_1": {"type": "integer"}, "people_in_2": {"type": "integer"},
                "ok": {"type": "boolean"}, "problem": {"type": "string"}}, "required": ["people_in_1", "people_in_2", "ok", "problem"],
                "additionalProperties": False}
CHECK_SYSTEM = (
    "You compare a drawn start frame of an animated film (picture 1) with the rough grey 3D layout of the same shot "
    "(picture 2): grey figures stand for the people. The drawing must follow the layout: the same number of people (a "
    "shoulder or the back of a head cut by the frame edge counts as a person), nobody drawn twice, each person where the "
    "figure is (left / middle / right, near or far, how much of the body the frame shows), in the same body pose "
    "(standing, bending, crouching, kneeling, sitting) and turned the same way. Style, light and background details do "
    "not matter. Pictures 3 onward, when given, are the named people's character sheets: a named person whose "
    "headscarf, hair or clothes plainly differ in kind or colour from their sheet (a brown scarf for a checked one, a "
    "brown blouse for a purple one) is a fault; small details are not. problem: what is wrong, in one sentence, or ''.")


def check(drawn: Path, preview: Path, said: str, ask=None, sheets: list[Path] | None = None) -> dict:
    from .pipeline import script

    sheets = list(sheets or [])
    who = "".join(f"\nPicture {k + 3} is the sheet of {Path(p).stem.removesuffix('_body')}." for k, p in enumerate(sheets))
    return (ask or script._ask)(CHECK_SYSTEM, f"The shot: {said}{who}\nDoes picture 1 follow picture 2?", CHECK_SCHEMA,
                                max_tokens=3000, images=[drawn, preview, *sheets])


# ---------------------------------------------------------------- the face's mood (LivePortrait slider units)
# the owner chose "buồn vừa" (2026-12-10): the M1 strength; the start frame carries the mood, the preset only helps it
MOODS = {"sad": {"eyes": -8, "pupil_y": -8, "eyebrow": -8, "smile": -.5}, "crying": {"eyes": -8, "pupil_y": -8, "eyebrow": -8, "smile": -.5},
         "sighs": {"eyes": -6, "pupil_y": -6, "eyebrow": -6, "smile": -.3}}


def mood(delivery: str) -> dict:
    return dict(MOODS.get(str(delivery or ""), {}))


# ---------------------------------------------------------------- what the step panel shows (owner, 2026-12-10:
# "Phần step này nên chi tiết hơn cho 3d"): each 3D part of the Ảnh and Clip steps, how far it is
PARTS = {"images": [("sheets", "Ảnh mẫu nhân vật, địa điểm"), ("build", "Dựng 3D (Blender)"), ("draw", "Vẽ khung đầu theo 3D")],
         "clips": [("vace", "Clip động tác (VACE theo 3D)"), ("talk", "Clip nhép miệng (LivePortrait)")]}
_board_lock = __import__("threading").Lock()


def _board_file(folder: Path) -> Path:
    return Path(folder) / "progress.json"


def board(folder: Path) -> dict:
    try:
        return json.loads(_board_file(folder).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def mark(folder: Path, part: str, *, total: int | None = None, done: int | None = None, redo: int = 0, state: str | None = None) -> None:
    """Notes one part's progress (any thread): `done` = a scene finished (its number), `redo` = one more made again."""
    import time

    with _board_lock:
        b = board(folder)
        p = b.setdefault(part, {"ids": [], "total": 0, "redo": 0, "state": "todo"})
        if total is not None:
            p["total"] = int(total)
        if done is not None and int(done) not in p["ids"]:
            p["ids"].append(int(done))
        p["redo"] = int(p.get("redo") or 0) + int(redo)
        if state:
            p["state"] = state
        elif p["total"] and len(p["ids"]) >= p["total"]:
            p["state"] = "done"
        elif p["ids"] or p["redo"]:
            p["state"] = "now"
        b["at"] = time.time()
        Path(folder).mkdir(parents=True, exist_ok=True)
        tmp = _board_file(folder).with_suffix(".tmp")
        tmp.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
        tmp.replace(_board_file(folder))


def parts(folder: Path, step: str, stage: str, step_state: str) -> list[dict]:
    """The step's 3D parts for the panel: [{"key", "title", "state" (todo/now/done), "done", "total", "redo"}]."""
    b = board(folder)
    out = []
    for key, title in PARTS.get(step, []):
        p = b.get(key) or {}
        st = p.get("state") or "todo"
        if key == "sheets":   # the sheets are the run's stage "sheets"; past it once the 3D has started
            st = "now" if stage == "sheets" else "done" if b.get("build") or step_state == "done" else "todo"
        if step_state == "done" and st == "now":
            st = "done"
        out.append({"key": key, "title": title, "state": st, "done": len(p.get("ids") or []), "total": int(p.get("total") or 0),
                    "redo": int(p.get("redo") or 0)})
    return out


# ---------------------------------------------------------------- the video's steps (called from jobs.py)
SEEDS = (77, 78, 79, 80)


def _seconds(wav: Path) -> float:
    from .pipeline import lipsync

    try:
        return lipsync._seconds(wav)
    except Exception:  # noqa: BLE001
        return 3.0


def sheet_of(cid: int, who: str, people: list[dict]) -> Path | None:
    """The picture a person is drawn from: their whole-body sheet, else their portrait; None for a nameless villager."""
    return next((p for p in (cast.angle(cid, who, "body"), cast.angle(cid, cast.person(who, people), "body"),
                             cast.portrait(cid, who)) if p.exists()), None)


# what the id colours came out as before the id map was rendered with the Standard view (Blender's AgX shifted them)
_IDS_AGX = {(1, 0, 0): (219, 57, 33), (0, 1, 0): (110, 197, 81), (0, 0, 1): (20, 86, 209), (1, 1, 0): (199, 193, 108)}


def person_masks(ids_png: Path, joints: dict) -> dict:
    """who -> their outline in the frame (an L mask, 255 where the 3D shows them), from the id map: each pixel goes to
    the person whose colour is nearest, if near enough."""
    import numpy as np
    from PIL import Image

    ids = joints.get("ids") or {}
    if not ids:
        return {}
    im = np.asarray(Image.open(ids_png).convert("RGB")).astype(np.int32)
    who, cols = [], []
    for w, c in ids.items():
        key = tuple(int(round(v)) if v in (0, 1) else v for v in c)
        for col in {tuple(int(round(v * 255)) for v in c), _IDS_AGX.get(key)} - {None}:
            who.append(w)
            cols.append(col)
    d = ((im[:, :, None, :] - np.array(cols)[None, None, :, :]) ** 2).sum(-1)
    near = d.argmin(-1)
    ok = d.min(-1) < 50 ** 2
    out = {}
    for w in ids:
        hit = ok & np.isin(near, [k for k, x in enumerate(who) if x == w])
        if hit.any():
            out[w] = Image.fromarray((hit * 255).astype(np.uint8), "L")
    return out


def person_prompt(look: str, f: dict) -> str:
    """The words a person's own repaint is given: their look, how the frame shows them, and that the sheet is them."""
    return (f"One person, {f['shown']}, {f['facing']}: {look}. Reference picture 1 is this person: copy the face, the "
            f"hair (its length, colour and style) and the clothes (their colours and pattern) exactly. Keep the pose, the "
            f"place around them and the hand-drawn animated film style of the picture.")


def _refs(ch: dict, sb: dict, sc: dict, seen: list[dict]) -> tuple[list[Path], str]:
    """The pictures the repaint copies (the people in the frame, left to right, then the place from this side) and
    the words that say which is which."""
    from . import sets

    cid = ch["id"]
    people = [c for c in sb.get("cast") or [] if isinstance(c, dict) and c.get("name")]
    looks = looks_of(sb, cid)
    refs, said = [], []
    # the first three people WITH a sheet: a nameless villager has none and took a place (Tập 5 trial scene 2: Bà Tư,
    # a villager, Bà Sửu, then Cường left out and drawn in another man's olive shirt)
    for f in seen:
        if len(refs) >= 3:
            break
        pic = sheet_of(cid, f["who"], people)
        if pic:
            refs.append(pic)
            first = str(looks.get(f["who"]) or f["who"]).split(",")[0].strip()
            said.append(f"Reference picture {len(refs)} is {first} ({f['side']}): copy the face, hair and clothes exactly.")
    plate = sets.scene_plate(cid, sc)
    if plate and plate.exists() and len(refs) < 4:
        refs.append(plate)
        said.append(f"Reference picture {len(refs)} is this place from this side: its walls, things, ground and colours.")
    return refs, " ".join(said)


ONE_BY_ONE = False   # each person painted again from their own sheet (rigdraw.person): not good enough yet
LOOKS_V = 2   # words written before the looks came from the library (looks_of) are asked again
FIRST_BATCH, BATCH = 2, 4   # Blender scenes per run: a small first one so the drawing machine starts soon


def _batches(order: list[int]) -> list[list[int]]:
    out, k = [], 0
    while k < len(order):
        n = FIRST_BATCH if not out else BATCH
        out.append(order[k:k + n])
        k += n
    return out


def starts(ch: dict, cfg: dict, sb: dict, todo: list[int], folder: Path, picture_of, audio_of, compose, log,
           check_cancel=lambda: None, save=lambda: None) -> list[int]:
    """Scene pictures (start frames) of `todo`, the 3D way. Returns the scenes it could not do (no staging): the caller
    draws them its usual way.

    Three things overlap (owner, 2026-12-10: the trial ran each scene's steps one after another):
    - this machine's Blender builds the scenes a few at a time while the drawing machine draws the ones already built;
    - the AI's moves and words (API calls) are asked for several scenes at once;
    - a drawn frame is checked against its 3D while the drawing machine draws the next one; a frame that fails is
      drawn again (next seed) before anything new.
    Only this thread draws and changes the storyboard; the side threads return their answers to it."""
    import queue
    import threading
    from collections import deque
    from concurrent.futures import FIRST_COMPLETED, wait
    from .threads import Pool as ThreadPoolExecutor

    from .pipeline import images, rigdraw

    ok, why = ready()
    if not ok:
        log(f"Chưa dựng 3D được ({why}): vẽ ảnh như cũ.")
        return list(todo)
    width, height = images.size_for(cfg.get("format") or "16:9")
    scenes = sb["scenes"]
    items, left, secs = {}, [], {}
    for i in todo:
        if not blockout.scene_job(sb, i, width, height, folder / f"{i:03d}"):
            left.append(i)
            continue
        secs[i] = _seconds(audio_of(i))
        items[i] = 1 if scenes[i].get("clip") == "lipsync" else frames_for(secs[i])
    with ThreadPoolExecutor(max_workers=4, thread_name_prefix="rigask") as ask_pool:
        moving = [i for i in items if (scenes[i].get("staged") or {}).get("present")]
        for f in [ask_pool.submit(pick, sb, i, secs[i]) for i in moving]:   # each writes its own scene only
            f.result()
        save()

        def built(i: int) -> bool:
            n = items[i]
            # (all of its outputs: the pose map is written after the whole Blender run, and a run stopped half way - the
            # app restarted, Tập 5 trial - left scenes with a preview and no pose map that counted as built)
            base = folder / f"{i:03d}"
            return all(Path(str(base) + s).exists() for s in ("_preview.png", "_depth.png", "_joints.json", "_pose.png")) \
                and (n == 1 or (folder / f"{i:03d}_dseq" / f"{n - 1:03d}.png").exists())

        order = [i for i in sorted(items) if not picture_of(i).exists()]
        need = [i for i in order if not built(i)]
        mark(folder, "build", total=len(order), state="now" if need else "done")
        mark(folder, "draw", total=len(order), state="now")
        for i in order:
            if i not in need:
                mark(folder, "build", done=i)
        ready_q: queue.Queue = queue.Queue()
        for i in order:
            if i not in need:
                ready_q.put(i)
        stop = threading.Event()

        def blender() -> None:
            try:
                if need:
                    log(f"Dựng 3D {len(need)} cảnh (Blender), vài cảnh một lần: máy vẽ bắt đầu ngay khi có cảnh dựng xong.")
                for b in _batches(need):
                    if stop.is_set():
                        return
                    try:
                        render(jobs_for(sb, {i: items[i] for i in b}, folder, width, height), folder, log)
                    except Exception as e:  # noqa: BLE001 - these scenes are drawn the usual way
                        log(f"Blender lỗi ở cảnh {', '.join(str(i + 1) for i in b)}: {str(e)[:200]}")
                    for i in b:
                        mark(folder, "build", done=i)
                        ready_q.put(i)
            finally:
                ready_q.put(None)

        th = threading.Thread(target=blender, daemon=True, name="rig-blender")
        th.start()

        def prepare(i: int) -> dict:   # side thread: reads only; the answer is written by the drawing thread
            sc = scenes[i]
            base = folder / f"{i:03d}"
            jf = Path(str(base) + "_joints.json")
            seen = facts(json.loads(jf.read_text(encoding="utf-8")))
            said = (sc.get("rig") or {}).get("words")
            if not said or said.get("for") != len(seen) or said.get("looks") != LOOKS_V:
                said = {**words(sb, sc, seen, Path(str(base) + "_preview.png"), cid=ch["id"]), "for": len(seen), "looks": LOOKS_V}
            refs, tail = _refs(ch, sb, sc, seen)
            return {"seen": seen, "said": said, "prompt": compose(sc, said["start"], bool(seen)), "refs": refs, "tail": tail}

        cast_people = [c for c in sb.get("cast") or [] if isinstance(c, dict) and c.get("name")]
        lib_looks = looks_of(sb, ch["id"])

        def one_by_one(i: int, base: Path, cand: Path, seed: int) -> None:
            """Each person with a sheet painted again from that sheet alone, in their own outline (rigdraw.person);
            a person that fails keeps the repaint's drawing."""
            try:
                masks = person_masks(Path(str(base) + "_ids.png"), json.loads(Path(str(base) + "_joints.json").read_text(encoding="utf-8")))
            except (OSError, ValueError) as e:
                log(f"Cảnh {i + 1}: không tách được từng người ({e}), giữ ảnh vẽ chung.")
                return
            for f in prepared[i]["seen"]:
                sheet = sheet_of(ch["id"], f["who"], cast_people)
                if not sheet or f["who"] not in masks:
                    continue
                try:
                    rigdraw.person(cand, masks[f["who"]], person_prompt(lib_looks.get(f["who"]) or f["who"], f), sheet, seed, cand)
                except images.ImageError as e:
                    log(f"Cảnh {i + 1}: chưa vẽ lại riêng {f['who']} được ({str(e)[:120]}).")

        prep: dict = {}         # scene -> future of prepare()
        prepared: dict = {}     # scene -> what prepare() gave
        work: deque = deque()   # (scene, seed number) to draw, redraws first
        checks: dict = {}       # future of check() -> (scene, seed number, candidate)
        tries: dict = {}
        first: dict = {}
        done_n, blender_done = 0, False
        try:
            while True:
                check_cancel()
                while True:   # newly built scenes: their words asked for at once
                    try:
                        i = ready_q.get_nowait()
                    except queue.Empty:
                        break
                    if i is None:
                        blender_done = True
                        continue
                    base = folder / f"{i:03d}"
                    jf_, pf_ = Path(str(base) + "_joints.json"), Path(str(base) + "_pose.png")
                    if jf_.exists() and not pf_.exists():   # the pose map is drawn from the joints Blender wrote
                        try:
                            d_ = json.loads(jf_.read_text(encoding="utf-8"))
                            pose_map(d_["people"], *d_["size"], pf_)
                        except (OSError, ValueError, KeyError):
                            pass
                    if not all(Path(str(base) + s).exists() for s in ("_preview.png", "_depth.png", "_joints.json", "_pose.png")):
                        log(f"Cảnh {i + 1}: Blender không dựng được, vẽ như cũ.")
                        left.append(i)
                        continue
                    prep[i] = ask_pool.submit(prepare, i)
                for i, f in list(prep.items()):
                    if f.done():
                        del prep[i]
                        r = f.result()
                        scenes[i].setdefault("rig", {})["words"] = r["said"]
                        save()
                        prepared[i] = r
                        work.append((i, 0))
                for f in [f for f in checks if f.done()]:
                    i, k, cand = checks.pop(f)
                    try:
                        v = f.result()
                    except Exception as e:  # noqa: BLE001 - not checked: kept
                        v = {"ok": True, "problem": f"(not checked: {e})"}
                    tries.setdefault(i, []).append((SEEDS[k], bool(v.get("ok")), str(v.get("problem") or "")))
                    if v.get("ok") or k + 1 >= len(SEEDS):
                        best = cand if v.get("ok") else first[i]
                        scenes[i].setdefault("rig", {})["tries"] = tries[i]
                        picture_of(i).write_bytes(best.read_bytes())
                        save()
                        done_n += 1
                        mark(folder, "draw", done=i)
                        log(f"Cảnh {i + 1}: xong khung đầu ({done_n}/{len(order)}).")
                    else:
                        mark(folder, "draw", redo=1)
                        log(f"Cảnh {i + 1}: khung đầu chưa khớp 3D ({str(v.get('problem') or '')[:160]}), vẽ lại.")
                        work.appendleft((i, k + 1))
                if work:
                    i, k = work.popleft()
                    r, seed = prepared[i], SEEDS[k]
                    base = folder / f"{i:03d}"
                    p1, cand = Path(str(base) + f"_p1_{seed}.png"), Path(str(base) + f"_start_{seed}.png")
                    with images.drawing_on(prefer_helper=True):
                        if not p1.exists():
                            rigdraw.control(Path(str(base) + "_pose.png") if r["seen"] else None, Path(str(base) + "_depth.png"),
                                            r["prompt"], width, height, seed, p1)
                        if not cand.exists():
                            if r["refs"]:
                                rigdraw.repaint(p1, f"{r['prompt']} {r['tail']}", r["refs"], width, height, seed, cand)
                            else:
                                cand.write_bytes(p1.read_bytes())
                            if ONE_BY_ONE:   # off: the trial on Tập 5 scenes 2, 7, 9 turned a man seen from behind to face
                                one_by_one(i, base, cand, seed)   # the camera, and drew Cường a second time in Bà Sửu's place
                    first.setdefault(i, cand)
                    sheets = [p for p in r["refs"] if Path(p).parent.name != "sets"]   # (the last may be the place's plate)
                    checks[ask_pool.submit(check, cand, Path(str(base) + "_preview.png"), r["said"]["start"], sheets=sheets)] = (i, k, cand)
                    continue
                if blender_done and not prep and not checks and ready_q.empty():
                    break
                waiting = list(prep.values()) + list(checks)
                if waiting:
                    wait(waiting, timeout=2, return_when=FIRST_COMPLETED)
                else:
                    try:
                        i = ready_q.get(timeout=2)
                        ready_q.put(i)
                    except queue.Empty:
                        pass
        finally:
            stop.set()
    mark(folder, "draw", state="done")
    return left


def clip_plan(folder: Path, sb: dict, wanted: list[int], made) -> None:
    """The Clip step's parts: how many moving and speaking clips, the ones already made counted."""
    talk = [i for i in wanted if sb["scenes"][i].get("clip") == "lipsync"]
    move = [i for i in wanted if i not in talk]
    for part, ids in (("vace", move), ("talk", talk)):
        mark(folder, part, total=len(ids), state="now" if ids else "done")
        for i in ids:
            if made(i):
                mark(folder, part, done=i)


def clip(ch: dict, cfg: dict, sb: dict, i: int, picture: Path, audio: Path, folder: Path, out: Path, log) -> bool:
    """Scene i's clip the 3D way: a speaking scene by LivePortrait on another machine, a moving one by VACE on the
    3D's depth frames. False when the scene has no 3D (the caller makes it its usual way)."""
    sc = sb["scenes"][i]
    base = folder / f"{i:03d}"
    jf = Path(str(base) + "_joints.json")
    if not jf.exists():
        return False
    again = 1 if int(sc.get("clip_tries") or 0) else 0
    if sc.get("clip") == "lipsync":
        ok = talk(sb, sc, picture, audio, json.loads(jf.read_text(encoding="utf-8")), out, log)
        if ok:
            mark(folder, "talk", done=i, redo=again)
        return ok
    frames = sorted(Path(str(base) + "_dseq").glob("*.png"))
    if len(frames) < 5:
        return False
    from .pipeline import images, rigdraw

    n = len(frames)
    if (n - 1) % 4:
        n = (n - 1) // 4 * 4 + 1
    control, mask = rigdraw.control_video(picture, frames[1:n], Path(str(base) + "_vace"))
    said = ((sc.get("rig") or {}).get("words") or {}).get("motion") or "The camera does not move. Nobody else appears."
    seed = 7 + 101 * int(sc.get("clip_tries") or 0)   # a clip made again after a rejection: another one
    with images.drawing_on(prefer_helper=True):
        rigdraw.vace(picture, control, mask, said, n, seed, out)
    mark(folder, "vace", done=i, redo=again)
    return True


def talk(sb: dict, sc: dict, picture: Path, audio: Path, joints: dict, out: Path, log, box: list[int] | None = None) -> bool:
    """The speaking clip: the speaker's words only (silence round them), their face found in the box the 3D gives
    (`box`: given, as the cut-out way's head box)."""
    from . import peerjob
    from .pipeline import lipsync

    span = lipsync.speech(sc.get("narration") or "")
    if span is None:
        return False
    heard = out.with_name(out.stem + ".talk.wav")
    lipsync._heard(audio, span, heard)
    if box is None:
        who = subject(sc, {"people": [{"who": w} for w in joints.get("people") or {}]})
        box = face_box(joints, who) if who else None
    delivery = next((str(x.get("delivery") or "") for x in sc.get("speech") or [] if x.get("delivery")), "") or str(sc.get("delivery") or "")
    try:
        name = config.get("peer_pick") or "*"
        b = peerjob.box("" if name == "*" else name, "talk")
        spec = {"items": [{"name": "talk.mp4", "image": b.blob(picture), "audio": b.blob(heard), "face": box, "preset": mood(delivery),
                           "seed": 1234 + 101 * int(sc.get("clip_tries") or 0), "blink_seed": 7}]}
        jid = b.submit("talk", spec)
        b.wait(jid, timeout=1800)
        b.fetch(jid, "talk.mp4", out)
        b.drop(jid)
    finally:
        heard.unlink(missing_ok=True)
    return True
