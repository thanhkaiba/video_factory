"""The 3D blockout of each scene (the owner, 2026-12-07: "dùng blender"): the place built from its floor plan as plain
shapes in Blender - the house with its roof, the round haystack, the well, every fence where the plan puts it - and the
people as mannequins where the staging put them, rendered from the shot's own computed camera (floorplan.frame: the
same position, direction, lens, tilt and framing as the boxes). The picture model is then given what a real camera
sees, not words: the house cannot wander to another side of the yard from one shot to the next.

Blender runs headless (blockout_bpy.py), all the jobs of a call in one Blender process."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import floorplan

BPY = Path(__file__).with_name("blockout_bpy.py")
_BUILDING = re.compile(r"\b(?:house|hut|kitchen|shed|cottage|barn|stable|outbuilding|shrine|temple|pagoda|hall)\b")
_HAY = re.compile(r"\b(?:haystack|hay\s*stack|straw\s*stack|rick)\b")
_ROUND = re.compile(r"\b(?:well|jar|jars|tank|pot|basket|urn|drum|barrel|vat|pillar|post|pole|stump)\b")
_TREE = re.compile(r"\b(?:tree|trees|banana|areca|palm|clump|bush|banyan|ficus|bodhi|mango|longan|jackfruit|lychee|"
                   r"kapok|tamarind|coconut|frangipani|guava|grapefruit|pomelo|star\s*fruit|carambola|bamboo\s+grove)\b")
# a tree in two parts on the plan (Tập 5's tea stall, 2026-12-10: "huge old banyan trunk" 14 m high and "banyan canopy"
# at 6 m, both boxed - a grey tower the pictures drew as a hut): the trunk a round post up into the leaves, the leaves
# a mass in the air
_TRUNK = re.compile(r"\b(?:trunk|bole)\b")
_CANOPY = re.compile(r"\b(?:canopy|crown|foliage|leaves|branches)\b")
_ROOF = re.compile(r"\broof\b")
# an opening on the plan is no thing standing (the tea stall's "open front of the stall onto the road" was built as a
# wall 7 m long, and the pictures put a hut there); "open-sided shed" is a shed
_OPENING = re.compile(r"^\s*(?:the\s+)?(?:open(?:ing)?|gap|doorway|entrance|way\s+(?:in|out))\b(?!-)"
                      r"(?!\s+(?:shed|hut|stall|kitchen|veranda|hall|barn))", re.I)
# a clump, a grove, a bush: leaves from the ground up, a mass of blobs - as a tree (a ball on a stick) the garden's banana
# clump, near the camera, was drawn as a round basket on a pole (Tập 4, 2026-12-08)
_CLUMP = re.compile(r"\b(?:clumps?|groves?|thickets?|bush(?:es)?|shrubs?|reeds?)\b")
_COLOR = (("straw", r"\b(?:straw|hay|thatch|thatched|rice)\b"), ("green", r"\b(?:hedge|bamboo clump|tree|bush|vegetables?|greens|mustard|plants?|garden bed|grass)\b"),
          ("water", r"\b(?:water|pond|river|canal|ditch)\b"), ("brick", r"\b(?:brick|bricks)\b"), ("stone", r"\b(?:stone|concrete|cement)\b"),
          ("mat", r"\b(?:mat|mats|rug)\b"), ("wood", r"\b(?:wood|wooden|plank|bed|daybed|bench|table|door|doors|gate|cart|ladder|stake|chest)\b"),
          ("green", r"\b(?:bamboo|fence)\b"), ("wall", r"\b(?:wall|walls|lime|veranda)\b"))


def blender() -> str:
    """The Blender program: $VF_BLENDER, on the PATH, the portable one in tools/ or where the Windows installer puts it; '' when there is none."""
    for c in (os.environ.get("VF_BLENDER", ""), shutil.which("blender") or ""):
        if c and Path(c).exists():
            return c
    from . import config

    # the portable zip beside the data folder (D:/VideoFactory/tools, no admin rights needed), then the installer's place
    found = sorted((config.DATA.parent / "tools").glob("blender*/blender.exe"), reverse=True)
    base = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Blender Foundation"
    found += sorted(base.glob("Blender*/blender.exe"), reverse=True) if base.exists() else []
    return str(found[0]) if found else ""


def kind(what: str, h: float, indoor: bool) -> str:
    w = what.lower()
    if _HAY.search(w):
        return "haystack"
    if _BUILDING.search(w) and h >= 2.0 and not indoor:
        return "building"
    if re.search(r"\b(?:boats?|sampans?|canoes?|rafts?)\b", w) and not re.search(r"\b(?:shed|house|landing)\b", w):
        return "boat"   # a box was drawn as a flat pontoon with poles (Tập 4, the river landing)
    if _CLUMP.search(w) and h >= .8 and not re.search(r"\b(?:fence|hedge)\b", w):
        return "clump"
    if _TREE.search(w) and h >= 2.0 and not re.search(r"\b(?:fence|hedge)\b", w):
        return "tree"
    if _ROUND.search(w):
        return "round"
    return "box"


def shape(m: dict, plan: dict, indoor: bool) -> str:
    """kind() with where the thing stands: a tree's trunk and its leaves apart, a roof up in the air."""
    w, h, z = str(m["what"]).lower(), float(m.get("h") or .3), floorplan.lift(m)
    if _TRUNK.search(w) and (_TREE.search(w) or h >= 3):
        return "trunk"
    if _CANOPY.search(w) and z >= 1.5:
        return "canopy"
    if _ROOF.search(w) and z >= 1.5 and not indoor:
        return "roof"
    return kind(w, h, indoor)


def trunk_height(m: dict, plan: dict) -> float:
    """A trunk up into its leaves (a canopy over it), not to the sky."""
    x, y, h = float(m["x"]), float(m["y"]), float(m.get("h") or 3)
    for o in plan.get("landmarks") or []:
        if o is m or not _CANOPY.search(str(o["what"]).lower()):
            continue
        ow, od = float(o.get("w") or 0), float(o.get("d") or 0)
        if abs(x - float(o["x"])) <= ow / 2 + .5 and abs(y - float(o["y"])) <= od / 2 + .5:
            return min(h, floorplan.lift(o) + float(o.get("h") or 0) * .5)
    return h


def color(what: str) -> str:
    w = what.lower()
    return next((c for c, rx in _COLOR if re.search(rx, w)), "other")


def _seat_height(p: dict, plan: dict) -> float:
    if p.get("pose") != "sit":
        return 0.0
    for m in plan.get("landmarks") or []:
        h = float(m.get("h") or 0)
        if .2 <= h <= 1.0 and floorplan.SURFACE.search(str(m["what"]).lower()) \
                and abs(float(p["x"]) - float(m["x"])) <= float(m.get("w") or 0) / 2 + .15 \
                and abs(float(p["y"]) - float(m["y"])) <= float(m.get("d") or 0) / 2 + .15:
            return h
    on = str(p.get("on") or "")   # what the director seated them on (sets `on`), when no landmark lies under them
    if on and not floorplan.GROUND.search(on):
        return .75 if re.search(r"\bbar stool|\bhigh stool", on, re.I) else .45
    return 0.0


def job(plan: dict, people: list[dict], lying: list[dict], cam: dict, width: int, height: int, out: Path) -> dict:
    """One render: the plan's landmarks and the things lying there as shapes, the people as mannequins facing where
    they face, the camera as computed."""
    indoor = bool(plan.get("indoor"))
    marks = {m["what"]: (float(m["x"]), float(m["y"])) for m in plan.get("landmarks") or []}
    marks.update({t["what"]: (float(t["x"]), float(t["y"])) for t in lying})
    by = {p["who"]: p for p in people}
    lm = []
    for m in [*(plan.get("landmarks") or []), *lying]:
        # the floor itself: the ground plane is it - but water is no floor (the river landing's river, "ground" by its
        # size, was left out and the 3D view showed bare earth to the horizon, Tập 4)
        if floorplan.ground(m) and not re.search(r"\b(?:mat|mats|rug)\b", str(m["what"]).lower()) and color(str(m["what"])) != "water":
            continue
        if floorplan.inner_part(m, plan):
            continue   # the haystack's pole is inside the haystack
        if _OPENING.search(str(m["what"])):
            continue   # an open side is no wall
        h = float(m.get("h") or .3)
        k = shape(m, plan, indoor)
        if k == "trunk":
            h = trunk_height(m, plan)
        c = color(str(m["what"]))
        c = "wood" if k == "trunk" else "green" if k == "canopy" else "straw" if k == "roof" and c in ("straw", "other") else c
        lm.append({"what": str(m["what"]), "x": float(m["x"]), "y": float(m["y"]), "w": float(m.get("w") or .5),
                   "d": float(m.get("d") or .5), "h": h, "z": floorplan.lift(m), "kind": k, "color": c})
    ppl = []
    for p in people:
        g = floorplan.facing_vec(p, by, marks)
        ppl.append({"who": p["who"], "x": float(p["x"]), "y": float(p["y"]), "gx": g[0], "gy": g[1],
                    "pose": p.get("pose") or "stand", "base": _seat_height(p, plan)})
    ground = "brick" if any("brick" in str(m["what"]).lower() and floorplan.ground(m) for m in plan.get("landmarks") or []) else "earth"
    c = {"x": float(cam["x"]), "y": float(cam["y"]), "dir": list(cam["dir"]), "height": float(cam.get("height") or 1.5),
         "hfov": float(cam.get("hfov") or floorplan.HFOV["wide"]), "pitch": float(cam.get("pitch") or 0), "shift": float(cam.get("shift") or 0)}
    return {"size": float(plan.get("size") or 20), "indoor": indoor, "landmarks": lm, "people": ppl, "camera": c,
            "ground": ground, "width": int(width), "height": int(height), "out": str(out)}


def standing(plan: dict, gone=()) -> dict:
    """The plan less the landmarks the story has torn down by then (staged "torn"): Tập 4's duck pen, pulled up at
    scene 131, stood whole in every 3D layout after it, and the pictures drew it from there."""
    gone = set(map(str, gone or ()))
    return {**plan, "landmarks": [m for m in plan.get("landmarks") or [] if str(m["what"]) not in gone]} if gone else plan


def scene_job(sb: dict, i: int, width: int, height: int, out: Path) -> dict | None:
    """Scene i's render job, None when it is not staged on a plan (no camera, no place)."""
    from .sets import room_walls

    sc = sb["scenes"][i]
    st = sc.get("staged") or {}
    plan = ((sb.get("sets") or {}).get("plans") or {}).get(sc.get("place") or "")
    if not st.get("camera") or not plan:
        return None
    return job(room_walls(standing(plan, st.get("torn"))), st.get("present") or [], st.get("lying") or [], st["camera"], width, height, out)


def angle_job(sb: dict, place: str, angle: str, width: int, height: int, out: Path, gone=()) -> dict | None:
    """A place's angle with nobody there (its plate's blockout); `gone`: in the state after those were torn down."""
    from .sets import room_walls

    plan = ((sb.get("sets") or {}).get("plans") or {}).get(place)
    cam = ((plan or {}).get("cams") or {}).get(angle)
    if not cam:
        return None
    c = floorplan.Camera((float(cam["x"]), float(cam["y"])), (float(cam["to_x"]), float(cam["to_y"])), 1.5,
                         floorplan.HFOV["wide"], width / height)
    return job(room_walls(standing(plan, gone)), [], [], {"x": c.pos[0], "y": c.pos[1], "dir": list(c.dir), "height": 1.5,
                                          **c.lens(), "shift": 0.0}, width, height, out)


def render(jobs: list[dict], timeout: float = 1800) -> list[Path]:
    """All the jobs in one Blender run; returns the pictures made. Nothing (and no error) without Blender."""
    exe = blender()
    jobs = [j for j in jobs if j]
    if not exe or not jobs:
        return []
    for j in jobs:
        Path(j["out"]).parent.mkdir(parents=True, exist_ok=True)
    spec = Path(jobs[0]["out"]).parent / "_blockout_spec.json"
    spec.write_text(json.dumps({"jobs": jobs}, ensure_ascii=False), encoding="utf-8")
    try:
        got = subprocess.run([exe, "-b", "--factory-startup", "--python", str(BPY), "--", str(spec)], capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=timeout)
    finally:
        spec.unlink(missing_ok=True)
    made = [Path(x.split(" ", 1)[1].strip()) for x in got.stdout.splitlines() if x.startswith("BLOCKOUT_OK ")]
    return [f for f in made if f.exists()]


def scenes(sb: dict, folder: Path, width: int, height: int, only: list[int] | None = None) -> dict[int, Path]:
    """Every staged scene's blockout, folder/NNN.png. Returns {scene: picture}."""
    want = only if only is not None else range(len(sb["scenes"]))
    jobs = {i: scene_job(sb, i, width, height, folder / f"{i:03d}.png") for i in want}
    made = {Path(f).resolve() for f in render([j for j in jobs.values() if j])}
    return {i: Path(j["out"]) for i, j in jobs.items() if j and Path(j["out"]).resolve() in made}


# --- as a reference picture of the drawing: the place alone (no mannequins - the people come from their own boxes and
# pictures, and a mannequin given to the model is drawn as one) from the shot's camera, made once per content
LAYOUT_REF = ("the layout of this exact view: a rough grey-box 3D model of {place} seen from this very camera - every "
              "building, roof, fence, hedge, haystack and well stands where it stands in it, at its size, in its perspective; "
              "drawn finished, as the real things")


def _cache(j: dict) -> Path:
    from . import config

    key = hashlib.sha1(json.dumps({k: v for k, v in j.items() if k != "out"}, sort_keys=True).encode()).hexdigest()[:16]
    return config.DATA / "tmp" / "blockout" / f"{key}.png"


def scene_ref_job(sb: dict, sc: dict, width: int, height: int) -> dict | None:
    """The job of a scene's layout reference (no people), named by its content; None when the scene has no staging."""
    from .sets import room_walls

    st = sc.get("staged") or {}
    plan = ((sb.get("sets") or {}).get("plans") or {}).get(sc.get("place") or "")
    if not st.get("camera") or not plan or (sc.get("shot") or "") in ("hands", "object"):
        return None
    j = job(room_walls(standing(plan, st.get("torn"))), [], st.get("lying") or [], st["camera"], width, height, Path("x.png"))
    j["out"] = str(_cache(j))
    return j


def scene_ref(sb: dict, sc: dict, width: int, height: int, make: bool = True) -> Path | None:
    """The scene's layout reference picture: made now when it is not there yet (make), None without Blender."""
    j = scene_ref_job(sb, sc, width, height)
    if not j:
        return None
    f = Path(j["out"])
    if not f.exists() and make:
        render([j])
    return f if f.exists() else None


def prepare(sb: dict, width: int, height: int) -> int:
    """Every scene's layout reference made in one Blender run before the drawing (one start instead of 181)."""
    todo = [j for sc in sb["scenes"] if (j := scene_ref_job(sb, sc, width, height)) and not Path(j["out"]).exists()]
    return len(render(todo))


# --- the try-out with the characters (the owner, 2026-12-09: "web tự replace hình nhân vật vào model của blender theo
# từng cảnh thay vì 3D ma-nơ-canh ... phải đúng hình, nhân vật thẳng hay quay lưng, hướng phải, trái, đúng cái góc mà
# cảnh sẽ được dùng khi ref cho model vẽ"): each person the drawing gives a reference picture stands in the 3D place
# as that very picture (sets.ref_views: the same view, the portrait for a face that fills the frame), cut out of its
# backdrop, on a card turned to the camera at their mark; who is drawn from words alone stays a mannequin.
POSE_TOP = {"stand": 1.6, "walk": 1.6, "sit": .95, "kneel": 1.15, "crouch": .95}
SEATED_KEEP = {"sit": .62, "kneel": .74, "crouch": .6}   # of a full-length picture, the part above the seat


def card(src: Path, view: str, pose: str) -> Path | None:
    """The picture cut out (rembg when the machine has it, else as drawn), trimmed to the person, the top part only
    for one sitting; kept by the picture's content."""
    from PIL import Image

    from . import config

    src = Path(src)
    if not src.exists():
        return None
    keep = SEATED_KEEP.get(pose, 1.0) if view != "portrait" else 1.0
    key = hashlib.sha1(f"{src}|{src.stat().st_mtime}|{keep}".encode()).hexdigest()[:16]
    out = config.DATA / "tmp" / "cards" / f"{key}.png"
    if out.exists():
        return out
    im = Image.open(src).convert("RGB")
    im.thumbnail((640, 640))
    try:
        from . import cutout

        im = cutout._cut(im) if cutout.available() else im.convert("RGBA")
    except Exception:  # noqa: BLE001 - shown as drawn, backdrop and all
        im = im.convert("RGBA")
    box = im.getchannel("A").point(lambda a: 255 if a > 24 else 0).getbbox()
    im = im.crop(box) if box else im
    if keep < 1:
        im = im.crop((0, 0, im.width, max(1, int(im.height * keep))))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return out


def previz_job(sb: dict, i: int, cid: int, width: int, height: int, out: Path) -> dict | None:
    """Scene i's render with the characters' own pictures in place of the mannequins they will be drawn from."""
    from . import sets

    j = scene_job(sb, i, width, height, out)
    if not j:
        return None
    # each by the view the camera sees (the turn views, whatever the drawing is set to take): the try-out is for
    # sizes, sides and facing; the board lists beside it the pictures the drawing really gets
    views = {who: (view, file) for who, _name, view, file in sets.ref_views(cid, sb["scenes"][i], turn=True)}
    for p in j["people"]:
        if p["who"] not in views:
            continue
        view, file = views[p["who"]]
        f = card(file, view, p.get("pose") or "stand")
        if f:
            top = POSE_TOP.get(p.get("pose") or "stand", 1.6)
            p.update(card=str(f), view=view, top=top, tall=.75 if view == "portrait" else top if p.get("pose") in SEATED_KEEP else top)
    j["cards"] = any(p.get("card") for p in j["people"])
    return j


def previz(sb: dict, cid: int, folder: Path, width: int, height: int, only: list[int] | None = None) -> dict[int, Path]:
    """Every staged scene's try-out with the characters, folder/NNN.png. Returns {scene: picture}."""
    from .sets import hour_of

    want = only if only is not None else range(len(sb["scenes"]))
    jobs = {i: previz_job(sb, i, cid, width, height, folder / f"{i:03d}.png") for i in want}
    made = {Path(f).resolve() for f in render([j for j in jobs.values() if j])}
    out = {i: Path(j["out"]) for i, j in jobs.items() if j and Path(j["out"]).resolve() in made}
    for i, f in out.items():   # a night or dusk scene seen in its light (the torn-down landmarks are already gone)
        light(f, hour_of(sb["scenes"][i]))
    return out


def light(f: Path, hour: str) -> None:
    """The render dimmed to night (blue) or dusk (amber), in place."""
    if hour not in ("night", "dusk"):
        return
    from PIL import Image, ImageEnhance

    im = Image.open(f).convert("RGB")
    im = ImageEnhance.Brightness(im).enhance(.42 if hour == "night" else .72)
    tint = Image.new("RGB", im.size, (20, 34, 90) if hour == "night" else (150, 80, 20))
    Image.blend(im, tint, .28 if hour == "night" else .18).save(f)
