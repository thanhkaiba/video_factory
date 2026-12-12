"""The cut-out way of making a scene's clip (the owner, 2026-12-10: "chốt" the paper cut-outs over AI frames and toon 3D):
each person's own drawn sheet view, cut out of its backdrop, stands on a plane in the scene's 3D place and moves a
little (cutout_bpy.py); the place's 3D is left transparent but hides who stands behind it; the frames are laid on the
place's own plate, warped to the shot's camera - which stands where that plate was drawn from and only turns and zooms
(floorplan._locked) - so the drawn counter is where the 3D counter is. Nobody the director put in goes missing: a
nameless villager of the staging is one of the channel's pool of drawn villagers (`extras`)."""
from __future__ import annotations

import json
import math
import re
import subprocess
from pathlib import Path

from . import blockout, cast, config, floorplan, poses, rig

BPY = Path(__file__).with_name("cutout_bpy.py")
# the faces that act, besides the speaker's (the owner, 2026-12-10: the others "đứng như tượng"): one this wide in the
# picture (px, its head's box) and wholly in it; smaller, its sway shows more than a face would
FACE_MIN = 80
GAZE = 10.0   # how far a listener's eyes turn to the one speaking (AdvancedLivePortrait's pupil_x, + = to the right)
VIEWS = {"body": "front", "back": "back", "left": "left", "right": "right"}


# ---------------------------------------------------------------- who is who
def extras(cid: int) -> list[dict]:
    """The channel's pool of drawn nameless villagers: [{name, woman, age, look}] (cast/<cid>/extras.json)."""
    try:
        return json.loads((cast._dir(cid) / "extras.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def named(cid: int, who: str, people: list[dict]) -> bool:
    """A character of the story (the video's cast or the channel's), not a nameless one of the staging."""
    return bool(cast.find(cid, who) or any(c.get("name") in (who, cast.person(who, people)) for c in people))


def drawn(cid: int, name: str) -> bool:
    """Every view of them drawn: the front (full length), back, left and right."""
    return all(cast.angle(cid, name, v).exists() for v in cast.ANGLES)


_WOMAN = re.compile(r"\b(?:woman|women|girl|lady|mother|grandmother|wife|aunt|sister|daughter|widow|she|her)\b|\bbà\b|\bcô\b|\bchị\b|\bmẹ\b", re.I)
_OLD = re.compile(r"\b(?:old|elderly|aged|grey-haired|gray-haired|grandmother|grandfather|elder)\b|\bbà\b|\bông\b|\bcụ\b", re.I)
_YOUNG = re.compile(r"\b(?:young|youth|girl|boy|teen\w*|lad)\b", re.I)


def stand_in(label: str, pool: list[dict], taken: set[str]) -> str | None:
    """The pool villager who plays a nameless person of the staging ("middle-aged village man in the queue"): the same
    sex and the nearest age the words give, not one already in the shot; None when no one of the pool fits."""
    woman = bool(_WOMAN.search(label))
    age = 68 if _OLD.search(label) else 25 if _YOUNG.search(label) else 45
    fits = [p for p in pool if bool(p.get("woman")) == woman and p["name"] not in taken]
    if not fits:
        return None
    return min(fits, key=lambda p: (abs(int(p.get("age") or 45) - age), p["name"]))["name"]


POOL_SCHEMA = {"type": "object", "properties": {"people": {"type": "array", "items": {"type": "object", "properties": {
    "woman": {"type": "boolean"}, "age": {"type": "integer"}, "look": {"type": "string"}}, "required": ["woman", "age", "look"],
    "additionalProperties": False}}}, "required": ["people"], "additionalProperties": False}
POOL_SYSTEM = (
    "You design the nameless background people of an animated drama: ordinary people of its places and period (given) "
    "who stand in a queue, sit by, walk past. Each look is ~350 characters in English in the same form as the named "
    "cast's looks: age, "
    "build, face, hair, clothes (colours, worn state) - true to the period, each clearly different from the others and "
    "from the named cast (no one could be taken for them): none of them has a feature a named person is known by - their "
    "moustache or beard, hair style, glasses, scar, headwear or the colour of their clothes. Give exactly the women and "
    "men asked for, ages as asked.")


def wanted(sb: dict, cid: int) -> dict[bool, list[str]]:
    """The nameless people of the staging, by sex ({woman: [their labels]}), as many as the busiest scene has."""
    people = [c for c in sb.get("cast") or [] if isinstance(c, dict) and c.get("name")]
    most: dict[bool, list[str]] = {True: [], False: []}
    for sc in sb.get("scenes") or []:
        here: dict[bool, list[str]] = {True: [], False: []}
        for p in (sc.get("staged") or {}).get("present") or []:
            if p.get("who") and not named(cid, p["who"], people):
                here[bool(_WOMAN.search(p["who"]))].append(p["who"])
        for k in (True, False):
            if len(here[k]) > len(most[k]):
                most[k] = here[k]
    return most


def pool(ch: dict, sb: dict, log, ask=None, draw=None) -> list[dict]:
    """The channel's villager pool made big enough for this video's busiest scene (each sex), every one drawn with all
    four views on whichever ComfyUI is free. Returns the pool. `ask`/`draw`: stand-ins for the AI and the drawing."""
    from .pipeline import script

    cid = ch["id"]
    have = extras(cid)
    need = wanted(sb, cid)
    short = {k: max(0, len(need[k]) - sum(1 for p in have if bool(p.get("woman")) == k)) for k in (True, False)}
    if short[True] or short[False]:
        # each named look whole: cut at 160 characters, Cường's moustache (at 201) never reached the AI, and the
        # pool's Người làng 4 got one like his (Tập 5 demo, 2026-12-10: taken for him in the queue)
        named_ = [f"{c['name']}: {c.get('look') or ''}" for c in cast.load(cid)][:20]
        got = (ask or script._ask)(POOL_SYSTEM, json.dumps({
            "period": sb.get("period_look") or "", "places": [str(p.get("name") or "") for p in (sb.get("sets") or {}).get("places") or []
                                                              if isinstance(p, dict)][:12],
            "named_cast": named_, "women": short[True], "men": short[False],
            "they_stand_in_for": need[True][:short[True]] + need[False][:short[False]],
            "ages": "as their labels say (old, young), else 35-65"}, ensure_ascii=False), POOL_SCHEMA, max_tokens=6000)
        k = max([int(m.group(1)) for p in have if (m := re.search(r"(\d+)$", p["name"]))] or [0])
        # the channel's own word for them (languages.json strings.extra: "Người làng", "Extra")
        from . import languages
        label = languages.text(str((ch.get("config") or {}).get("language") or "vi"), "extra")
        for p in got.get("people") or []:
            k += 1
            have.append({"name": f"{label} {k}", "woman": bool(p["woman"]), "age": int(p.get("age") or 45), "look": str(p["look"])})
        (cast._dir(cid) / "extras.json").write_text(json.dumps(have, ensure_ascii=False, indent=1), encoding="utf-8")
        log(f"Thêm {short[True]} nữ, {short[False]} nam vào bộ dân làng phụ của kênh (cảnh đông nhất cần {len(need[True])} nữ, {len(need[False])} nam không tên).")
    for who in have:
        if not drawn(cid, who["name"]):
            log(f"Vẽ {who['name']} (dân làng phụ): chân dung, toàn thân, 3 góc.")
            (draw or _draw)(ch, sb, who)
    return have


def _draw(ch: dict, sb: dict, who: dict) -> None:
    """Every missing view of a pool villager, each on whichever ComfyUI is free (three tries)."""
    from . import jobs
    from .pipeline import images

    cid = ch["id"]
    steps = [(lambda: cast.portrait(cid, who["name"]), lambda: jobs.make_portrait(ch, who, "comfyui", sb)),
             (lambda: cast.body(cid, who["name"]), lambda: jobs.make_body(ch, who, cast.portrait(cid, who["name"]), sb))]
    steps += [((lambda v=v: cast.angle(cid, who["name"], v)), (lambda v=v: jobs.make_angle(ch, who, v))) for v in ("back", "left", "right")]
    for path, make in steps:
        for attempt in range(3):
            if path().exists():
                break
            try:
                with images.drawing_on(prefer_helper=True):
                    make()
            except images.ImageError:
                if attempt == 2:
                    raise


def cuts(cid: int, name: str) -> dict[str, str]:
    """{view: transparent PNG} of every drawn view of `name`, cut out once and kept (cast/<cid>/cuts/)."""
    from PIL import Image

    from .cutout import _cut

    out: dict[str, str] = {}
    folder = cast._dir(cid) / "cuts"
    folder.mkdir(exist_ok=True)
    for key, view in VIEWS.items():
        src = cast.angle(cid, name, view)
        if not src.exists():
            continue
        dst = folder / f"{cast.slug(name)}_{key}.png"
        if not dst.exists() or dst.stat().st_mtime < src.stat().st_mtime:
            im = _cut(Image.open(src).convert("RGB"))
            box = im.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
            if not box:
                continue
            im.crop(box).save(dst)
        out[key] = str(dst)
    return out


# ---------------------------------------------------------------- the shots
def shoulder_at(cam: dict, aspect: float, x: float, size: float, tall: float) -> tuple[float, float]:
    """Where the near person of a look over their shoulder stands so the camera sees them where the director framed them
    (sc["layout"]: `x` across the picture, `size` their height in frame heights). Stood where the floor plan has them,
    Bà Tư's back came out off the left edge, a scrap of her headscarf in its corner (Tập 5 demo scenes 2, 14 and 18)."""
    th = math.tan(math.radians(float(cam["hfov"])) / 2)
    tv = th / aspect
    dd = max(.5, tall / (max(.3, size) * 2 * tv))
    side = (x - .5) * 2 * th
    dx, dy = float(cam["dir"][0]), float(cam["dir"][1])
    n = math.hypot(dx, dy) or 1
    dx, dy = dx / n, dy / n
    return float(cam["x"]) + dd * (dx + side * dy), float(cam["y"]) + dd * (dy - side * dx)


def jobs(sb: dict, cid: int, items: dict[int, int], folder: Path, width: int, height: int) -> list[dict]:
    """The Blender jobs of these scenes ({scene: frames}): the staged (locked) camera as it is, every person with the
    cut-out views of who plays them. A scene's `missing`: the people nobody of the cast or pool can play."""
    from .sets import scene_plate

    people = [c for c in sb.get("cast") or [] if isinstance(c, dict) and c.get("name")]
    pool = [p for p in extras(cid) if drawn(cid, p["name"])]
    out = []
    for i, n in sorted(items.items()):
        sc = sb["scenes"][i]
        j = blockout.scene_job(sb, i, width, height, folder / f"{i:03d}")
        if not j:
            continue
        looks = {c["name"]: c for c in people}
        taken: set[str] = set()
        j["missing"] = []
        # who stepped out of this shot so the camera sees its person (sets: `cleared`)
        gone = set((sc.get("staged") or {}).get("cleared") or [])
        j["people"] = [p for p in j["people"] if p["who"] not in gone]
        for p in j["people"]:
            who = p["who"]
            if named(cid, who, people):
                # a character of the story is always themselves (a view not drawn yet: their full-length front one);
                # "Cường (áo trắng)" without sheets of his own is Cường
                base = next((x for x in (who, cast.person(who, people)) if cast.body(cid, x).exists()), None)
            else:
                base = stand_in(who, pool, taken)
            if not base:
                j["missing"].append(who)
                continue
            taken.add(base)
            p["plays"] = base
            c = looks.get(who) or looks.get(base) or cast.find(cid, base) or {"name": base}
            p["height"] = rig.body(c)[1]
            p["cuts"] = cuts(cid, base)
            pose = poses.pose_of(sc, who)
            if poses.POSES.get(pose) and poses.pose_file(cid, base, pose).exists():
                p["pose_cut"] = str(poses.pose_file(cid, base, pose))
        j["people"] = [p for p in j["people"] if p.get("cuts")]
        over = str((sc.get("staged") or {}).get("over") or "")
        lay = next((f for f in sc.get("layout") or [] if f.get("who") == over), None)
        for p in j["people"]:
            if over and lay and p["who"] == over:
                p["x"], p["y"] = shoulder_at(j["camera"], width / height, float(lay["x"]), float(lay["size"]), float(p.get("height") or 1.6))
                p["ots"] = True
        j["frames"] = n
        j["fps"] = CUT_FPS
        j["scene"] = i
        j["talk"] = [p["who"] for p in j["people"] if any(rig._base(s) == rig._base(p["who"]) for s in sc.get("speakers") or [])]
        j["face_min"] = FACE_MIN
        plate = scene_plate(cid, sc)
        j["plate"] = str(plate) if plate else ""
        disp = disparity(plate) if plate else None
        if disp:
            from PIL import Image

            j["plate_disp"], j["plate_size"] = str(disp), list(Image.open(plate).size)
        place, angle = (sc.get("setup") or "|").split("|", 1)
        plan = ((sb.get("sets") or {}).get("plans") or {}).get(place, {})
        j["plate_cam"] = plan.get("cams", {}).get(angle)
        j["props"] = [x for pr in sc.get("shown") or [] if (x := prop_at(cid, pr, plan, j["people"]))]
        out.append(j)
    return out


def prop_at(cid: int, pr: dict, plan: dict, people: list[dict]) -> dict | None:
    """Where a scene's prop stands (poses.py): on the place's thing it is `on`, at the point of its top nearest the
    person it is `near` (10 cm in from the edge), or on the ground beside them. None before its picture is drawn."""
    f = poses.prop_file(cid, pr["what"], pr["look"])
    if not f.exists():
        return None
    who = next((p for p in people if p["who"] == pr.get("near") or rig._base(p["who"]) == rig._base(str(pr.get("near") or ""))), None)
    on = str(pr.get("on") or "").lower()
    m = next((m for m in plan.get("landmarks") or [] if on and on != "ground" and (on in str(m["what"]).lower() or str(m["what"]).lower() in on)), None)
    px, py = (float(who["x"]), float(who["y"])) if who else (float(m["x"]), float(m["y"])) if m else (None, None)
    if px is None:
        return None
    if m:
        hw, hd = max(0.0, float(m.get("w") or 0) / 2 - .1), max(0.0, float(m.get("d") or 0) / 2 - .1)
        x, y = min(max(px, float(m["x"]) - hw), float(m["x"]) + hw), min(max(py, float(m["y"]) - hd), float(m["y"]) + hd)
        z = float(m.get("z") or 0) + float(m.get("h") or 0)
    else:
        x, y, z = px + .4, py, 0.0
    return {"what": pr["what"], "cut": str(f), "height": float(pr["height_m"]), "x": round(x, 3), "y": round(y, 3), "z": round(z, 3)}


def render(js: list[dict], folder: Path, log=lambda m: None, timeout: float = 3600) -> list[dict]:
    """All the jobs in one Blender run. Returns the jobs whose frames were made."""
    if not js:
        return []
    exe = blockout.blender()
    if not exe:
        raise RuntimeError("chưa có Blender")
    folder.mkdir(parents=True, exist_ok=True)
    spec = folder / "cutout_spec.json"
    spec.write_text(json.dumps({"jobs": js, "blockout_bpy": str(Path(blockout.__file__).with_name("blockout_bpy.py"))},
                               ensure_ascii=False), encoding="utf-8")
    r = subprocess.run([exe, "-b", "--factory-startup", "--python", str(BPY), "--", str(spec)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout, **rig._quiet())
    for line in r.stdout.splitlines():
        if line.startswith(("CUT_FAIL", "CUT_NONE", "SHEET", "PLANT", "PROP")):
            log(line[:300])
    done = {x.split(" ", 1)[1].strip() for x in r.stdout.splitlines() if x.startswith("CUT_OK ")}
    return [j for j in js if j["out"] in done]


# ---------------------------------------------------------------- the plate's own depth
DEPTH_MODEL = "depth/model.onnx"   # Depth Anything V2 Small (Apache-2.0), ONNX, in the tools folder
GRID = (608, 416)                  # the plate's depth sheet, points across and down (half the plate's pixels)
_depth = None


def depth_model() -> Path:
    return Path(config.get("depth_model") or (config.DATA.parent / "tools" / DEPTH_MODEL))


def disparity(plate: Path) -> Path | None:
    """How near each point of the plate is, as the picture shows it (Depth Anything: relative, larger nearer), on a
    GRID-sized sheet, kept beside the plate (<plate>.disp.npy). The drawn counter, the telephone on it, a post: what
    stands in front of a person hides them, as drawn - not as the 3D's boxes have it (Tập 5 trial scene 5: the 3D
    counter lower than the drawn one, and no telephone in the 3D: Cường's shirt was laid over the drawn telephone).
    None without the model."""
    import numpy as np
    from PIL import Image

    global _depth
    tag = depth_model().parent.name   # (one sheet per model: "depth" the Small one, "large")
    out = plate.with_suffix(f".{tag}.disp.npy")
    if out.exists() and out.stat().st_mtime >= plate.stat().st_mtime and np.load(out).shape == GRID[::-1]:
        return out
    if not depth_model().exists():
        return None
    import onnxruntime as ort

    if _depth is None:
        _depth = ort.InferenceSession(str(depth_model()), providers=["CPUExecutionProvider"])
    im = Image.open(plate).convert("RGB")
    w, h = im.size
    s = 518 / min(w, h)
    W, H = int(round(w * s / 14)) * 14, int(round(h * s / 14)) * 14
    x = (np.asarray(im.resize((W, H), Image.BICUBIC), dtype=np.float32) / 255 - [.485, .456, .406]) / [.229, .224, .225]
    d = _depth.run(None, {"pixel_values": x.transpose(2, 0, 1)[None].astype(np.float32)})[0][0]
    g = np.asarray(Image.fromarray(d.astype(np.float32)).resize(GRID, Image.BILINEAR), dtype=np.float32)
    np.save(out, g)
    return out


# the least agreement of a place picture's depth with its 3D's (layout_fit) to stand people in. A weak measure: a
# finished stall drawn on the 3D's depth, its posts and counter where the 3D's are, scored 0.20; a blurred copy of the
# depth 0.37. Only the worst pictures fall under it; the best of the tries is kept
LAYOUT_FIT = .2


def layout_fit(plate: Path, depth_png: Path) -> float | None:
    """How well a place picture keeps its 3D's layout: the rank correlation (Spearman) of its depth as drawn (Depth
    Anything) with the 3D's depth from the same camera (blockout, near white), each with its rows' median taken off -
    the ground's slope from near to far is in every picture and hid a counter drawn elsewhere (whole: 0.73 for that
    plate, 0.91 for a good one; less the rows: 0.22 against 0.48-0.54). The cut-out way stands its people in the 3D:
    on a picture that drew its own layout they land anywhere (Tập 5 demo scene 5, the owner: Bà Tư "đang đứng ở giữa
    bàn lại đi ra góc bàn" - the along-the-counter view drew a short counter across the frame, the 3D's runs away from
    the camera). None without the depth model."""
    import numpy as np
    from PIL import Image

    d = disparity(plate)
    if d is None:
        return None
    a = np.load(d).astype(np.float32)
    a = a / (float(a.max()) or 1.0)
    b = np.asarray(Image.open(depth_png).convert("L").resize(GRID, Image.BILINEAR), dtype=np.float32) / 255
    a, b = a - np.median(a, axis=1, keepdims=True), b - np.median(b, axis=1, keepdims=True)

    def rank(x):   # ties share their mean rank (a flat region ranked by its order would agree with itself anywhere)
        v, inv, n = np.unique(np.round(x.ravel(), 4), return_inverse=True, return_counts=True)
        return (np.cumsum(n) - (n - 1) / 2)[inv]
    return float(np.corrcoef(rank(a), rank(b))[0, 1])


# ---------------------------------------------------------------- the picture
def _cam_matrix(width: int, height: int, hfov: float, shift: float = 0.0):
    import numpy as np

    f = width / 2 / math.tan(math.radians(hfov) / 2)
    return np.array([[f, 0, width / 2], [0, f, height * (.5 + shift)], [0, 0, 1.0]])


def warp(plate_cam: dict, shot: dict, plate_size: tuple[int, int], size: tuple[int, int]) -> tuple[float, ...]:
    """PIL's perspective coefficients that take the shot's pixels to the plate's: the shot's camera stands where the
    plate's did and has only turned (yaw) and changed its lens (and shifted its frame up or down)."""
    import numpy as np

    a0 = math.atan2(float(plate_cam["to_y"]) - float(plate_cam["y"]), float(plate_cam["to_x"]) - float(plate_cam["x"]))
    a1 = math.atan2(float(shot["dir"][1]), float(shot["dir"][0]))
    t = a1 - a0   # the turn, left positive (the plan's x east, y north; the picture's x to the camera's right)
    # (in the camera's own axes - x right, y down, z ahead - a turn to the left by t)
    R = np.array([[math.cos(t), 0, -math.sin(t)], [0, 1, 0], [math.sin(t), 0, math.cos(t)]])
    Kp = _cam_matrix(plate_size[0], plate_size[1], floorplan.HFOV["wide"])
    Ks = _cam_matrix(size[0], size[1], float(shot["hfov"]), float(shot.get("shift") or 0.0))
    H = Kp @ R @ np.linalg.inv(Ks)
    H = H / H[2, 2]
    return tuple(H.flatten()[:8])


HARMONY = .35   # how far the people's colour moves to the place's (Reinhard's transfer, per channel, part of the way)


def harmony(fg, bg):
    """The people's colour brought part of the way to the place's (its mean and spread, per channel): each sheet was
    drawn in its own light, the plate in the place's - pasted as they are, they stood out as cut and stuck on (the owner
    on the Tập 5 demo: "k ăn nhập vs cảnh"). The usual first step of compositing (Reinhard et al. 2001, colour transfer),
    held at HARMONY so a face keeps its own colours. One transform per scene (from its first frame), so frames agree."""
    import numpy as np
    from PIL import Image

    a = np.asarray(fg, dtype=np.float32)
    m = a[..., 3] > 200
    if m.sum() < 500:
        return None
    b = np.asarray(bg.convert("RGB"), dtype=np.float32).reshape(-1, 3)
    mf, sf = a[..., :3][m].mean(0), a[..., :3][m].std(0) + 1e-3
    mb, sb_ = b.mean(0), b.std(0) + 1e-3
    gain = np.clip((sb_ / sf) ** HARMONY, .85, 1.15)
    shift = HARMONY * (mb - mf)

    def tone(im):
        x = np.asarray(im, dtype=np.float32).copy()
        x[..., :3] = np.clip((x[..., :3] - mf) * gain + mf + shift, 0, 255)
        return Image.fromarray(x.astype(np.uint8), "RGBA")
    return tone


def compose(j: dict, out_mp4: Path, talk=None, fps: int | None = None) -> Path:
    """The scene's clip: the plate warped to the shot behind the cut-out frames, a soft shadow under them, and on the
    still heads their acting faces (LivePortrait's clips, made from this clip's first frame: `talk`, {who: clip}, or the
    speaker's clip alone) - the speaker's laid last, with the sound of it. Also writes the first frame beside it
    (<out>_first.png)."""
    from PIL import Image, ImageDraw, ImageFilter

    W, H = j["width"], j["height"]
    fps = int(fps or j.get("fps") or 16)
    plate = Image.open(j["plate"]).convert("RGB")
    bg = plate.transform((W, H), Image.PERSPECTIVE, warp(j["plate_cam"], j["camera"], plate.size, (W, H)), Image.BICUBIC)
    if float(j["camera"]["hfov"]) < 30:   # a long lens: the place behind out of focus, as a camera has it
        bg = bg.filter(ImageFilter.GaussianBlur(2.5 * (30 - float(j["camera"]["hfov"])) / 16))
    frames = sorted(Path(j["out"]).glob("*.png"))
    tmp = Path(j["out"] + "_comp")
    tmp.mkdir(exist_ok=True)
    if talk is not None and not isinstance(talk, dict):
        talk = {w: Path(talk) for w in (j.get("talk") or [])[:1]}
    talk = {w: c for w, c in (talk or {}).items() if c and Path(c["clip"] if isinstance(c, dict) else c).exists()}
    heads = json.loads(Path(j["out"] + "_heads.json").read_text(encoding="utf-8")) if talk else {}
    speaker = next((w for w in j.get("talk") or [] if w in talk), None)
    laid = []   # (frames, where, mask), the speaker last: where two boxes meet, the moving mouth is on top
    for w in sorted((w for w in talk if w in heads), key=lambda w: w == speaker):
        c = talk[w]
        at = [int(v) for v in c["at"]] if isinstance(c, dict) else [0, 0, W, H]
        clip_ = Path(c["clip"] if isinstance(c, dict) else c)
        td = Path(str(clip_) + "_frames")
        td.mkdir(exist_ok=True)
        subprocess.run([config.find_tool("ffmpeg"), "-v", "error", "-y", "-i", str(clip_), "-vf", f"fps={fps},scale={at[2] - at[0]}:{at[3] - at[1]}",
                        str(td / "%04d.png")], check=True)
        x0, y0, x1, y1 = heads[w]
        pad = (x1 - x0) * .12
        m = Image.new("L", (W, H), 0)
        ImageDraw.Draw(m).rectangle((x0 + pad, y0 + pad, x1 - pad, y1 - pad), fill=255)
        laid.append((sorted(td.glob("*.png")), at, m.filter(ImageFilter.GaussianBlur(pad / 2 + 1))))
    tf = max((f for f, _, _ in laid), key=len, default=[])
    n = max(len(frames), len(tf)) if tf else len(frames)
    tone = harmony(Image.open(frames[0]).convert("RGBA"), bg) if frames else None
    for k in range(n):
        fg = Image.open(frames[min(k, len(frames) - 1)]).convert("RGBA")
        if tone:
            fg = tone(fg)
        shadow = fg.getchannel("A").filter(ImageFilter.GaussianBlur(7)).point(lambda v: int(v * .3))
        im = bg.copy()
        im.paste((20, 15, 10), (5, 6), shadow)
        im.paste(fg, (0, 0), fg)
        for ff, at, m in laid:
            face = im.copy()
            face.paste(Image.open(ff[min(k, len(ff) - 1)]).convert("RGB"), (at[0], at[1]))
            im = Image.composite(face, im, m)
        im.save(tmp / f"{k:04d}.png")
        if k == 0:
            im.save(str(out_mp4.with_suffix("")) + "_first.png")
    cmd = [config.find_tool("ffmpeg"), "-y", "-v", "error", "-framerate", str(fps), "-i", str(tmp / "%04d.png")]
    if speaker:
        sp = talk[speaker]
        cmd += ["-i", str(sp["clip"] if isinstance(sp, dict) else sp), "-map", "0:v", "-map", "1:a?", "-shortest"]
    elif j.get("sound") and Path(j["sound"]).exists():   # a speaker with drawn mouths: the scene's own voice
        cmd += ["-i", str(j["sound"]), "-map", "0:v", "-map", "1:a", "-af", "apad", "-shortest"]
    subprocess.run(cmd + ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", str(out_mp4)], check=True)
    return out_mp4


# ---------------------------------------------------------------- the faces that act
def gaze(heads: dict, who: str, to: str | None) -> float:
    """pupil_x for `who` looking at `to` across the picture (0: nobody to look at, or nearly in line)."""
    if not to or to == who or who not in heads or to not in heads:
        return 0.0
    dx = (heads[to][0] + heads[to][2]) / 2 - (heads[who][0] + heads[who][2]) / 2
    return 0.0 if abs(dx) < .25 * (heads[who][2] - heads[who][0]) else GAZE if dx > 0 else -GAZE


def face_items(j: dict, sc: dict, heads: dict, acts: list[str]) -> list[dict]:
    """What each acting face of the scene does: the speaker their words, in the mood of their delivery and the
    director's note on their face; everyone else the director's note (or nothing but blinking), their eyes on the one
    speaking (on the one the shot is on when nobody speaks)."""
    from . import acting

    said = next((w for w in j.get("talk") or [] if w in heads), None)
    speaker = None if said in (j.get("mouthed") or []) else said   # drawn mouths: not LivePortrait's
    on = str((sc.get("staged") or {}).get("on") or "")
    look_at = said or (on if on in heads else None)
    delivery = next((str(x.get("delivery") or "") for x in sc.get("speech") or [] if x.get("delivery")), "") or str(sc.get("delivery") or "")
    out = []
    for w in [*([speaker] if speaker else []), *(a for a in acts if a != speaker and a in heads)]:
        preset = {**(rig.mood(delivery) if w == speaker else {}), **acting.sliders(sc, w)}
        g = gaze(heads, w, look_at)
        if g and w != speaker:
            preset["pupil_x"] = g
        out.append({"who": w, "box": [int(v) for v in heads[w]], "speaks": w == speaker, "preset": preset})
    return out


LIP_GAIN = 1.8     # a drawn speaker's lips move this much more than JoyVASA's real-face motion (talk_worker.py)
FACE_ROOM = 2.4    # a face's crop, as wide as this many times its head's box (LivePortrait needs the head and some round it)
FACE_SIDE = 640    # the crop made at least this big (a face 60 px wide in a wide shot was not found at all)


def face_crop(box, size) -> tuple[list[int], float]:
    """The part of the picture one face is animated in (LivePortrait is given that alone: given the whole picture, a
    face too small to be found there had another, bigger face moved instead - Bà Sửu's lines in the Tập 5 demo's
    scene 11 moved Bà Tư's lips, the owner: "lip sync bà tư, bà sửu k chạy"), and how much it is enlarged."""
    x0, y0, x1, y1 = box
    side = max(x1 - x0, y1 - y0) * FACE_ROOM
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    W, H = size
    side = min(side, W, H)
    ax = int(max(0, min(W - side, cx - side / 2)))
    ay = int(max(0, min(H - side, cy - side / 2)))
    at = [ax, ay, int(ax + side), int(ay + side)]
    return at, max(1.0, FACE_SIDE / max(1, at[2] - at[0]))


def faces(sc: dict, picture: Path, audio: Path, items: list[dict], folder: Path, i: int) -> dict:
    """The acting faces of one scene, made in one job on another machine (LivePortrait), each face in its own crop of
    the picture: {who: {clip, at (the crop's place in the picture)}}. The speaker's clip is driven by their words, the
    others' by silence (blinks, the expression, the look)."""
    from . import peerjob
    from .pipeline import lipsync

    tmp = []
    try:
        name = config.get("peer_pick") or "*"
        b = peerjob.box("" if name == "*" else name, "talk")
        from PIL import Image

        whole = Image.open(picture).convert("RGB")
        quiet = folder / f"{i:03d}_quiet.wav"
        subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(audio), "-af", "volume=0", "-ac", "1", "-ar", "16000", str(quiet)],
                       check=True, timeout=120)
        tmp.append(quiet)
        heard = None
        spec = []
        for n, it in enumerate(items):
            if it["speaks"]:
                span = lipsync.speech(sc.get("narration") or "")
                if span is None:
                    continue
                heard = folder / f"{i:03d}.talk.wav"
                lipsync._heard(audio, span, heard)
                tmp.append(heard)
            at, scale = face_crop(it["box"], whole.size)
            crop = folder / f"{i:03d}_face{n}.png"
            whole.crop(at).resize((round((at[2] - at[0]) * scale), round((at[3] - at[1]) * scale)), Image.LANCZOS).save(crop)
            tmp.append(crop)
            box = [round((v - at[k % 2]) * scale) for k, v in enumerate(it["box"])]
            spec.append({"name": f"face{n}.mp4", "image": b.blob(crop), "audio": b.blob(heard if it["speaks"] else quiet), "face": box,
                         "preset": it["preset"], "seed": 1234 + 101 * int(sc.get("clip_tries") or 0), "blink_seed": 7 + 13 * n,
                         "lip_gain": LIP_GAIN if it["speaks"] else 1.0, "_who": it["who"], "_at": at})
        if not spec:
            return {}
        jid = b.submit("talk", {"items": [{k: v for k, v in x.items() if not k.startswith("_")} for x in spec]})
        b.wait(jid, timeout=3600)
        got = {}
        for x in spec:
            out = folder / f"{i:03d}_{x['name']}"
            try:
                b.fetch(jid, x["name"], out)
                got[x["_who"]] = {"clip": out, "at": x["_at"]}
            except Exception:  # noqa: BLE001 - that face was not found in the picture: it stays still
                pass
        b.drop(jid)
        return got
    finally:
        for t in tmp:
            t.unlink(missing_ok=True)


# ---------------------------------------------------------------- poses and props
def dress(ch: dict, sb: dict, js: list[dict], log, check_cancel=lambda: None) -> int:
    """The director's pose for each person and the props each scene must show (poses.set_poses), and the pictures of
    those not drawn yet (on whichever ComfyUI is free), for whoever plays each person in these jobs (a villager of the
    pool for a stranger). Returns how many pictures were drawn."""
    try:
        poses.set_poses(sb, [j["scene"] for j in js], log=log)
    except Exception as e:  # noqa: BLE001 - everyone then stands as their sheet does
        log(f"Chưa chọn được tư thế, đồ vật cho các cảnh ({str(e)[:120]}).")
        return 0
    looks = {c["name"]: c for c in [*(sb.get("cast") or []), *extras(ch["id"])] if isinstance(c, dict) and c.get("name")}
    want: dict[tuple[str, str], dict] = {}
    for j in js:
        sc = sb["scenes"][j["scene"]]
        for p in j.get("people") or []:
            pose = poses.pose_of(sc, p["who"])
            c = looks.get(p.get("plays") or "") or cast.find(ch["id"], p.get("plays") or "")
            if poses.POSES.get(pose) and c:
                want.setdefault((c["name"], pose), c)
    drawn_ = 0
    for (name, pose), c in want.items():
        check_cancel()
        if not poses.pose_file(ch["id"], name, pose).exists() and poses.pose_cut(ch, c, pose):
            drawn_ += 1
            log(f"Vẽ tư thế {pose} cho {name}.")
    for j in js:
        for pr in sb["scenes"][j["scene"]].get("shown") or []:
            check_cancel()
            if not poses.prop_file(ch["id"], pr["what"], pr["look"]).exists() and poses.prop_cut(ch, pr):
                drawn_ += 1
                log(f"Vẽ đồ vật {pr['what']} (cảnh {j['scene'] + 1}).")
    return drawn_


# ---------------------------------------------------------------- a look at a thing
CUT_FPS = 24      # the cut-out way's frames a second (Wan's 16 cut a mouth shape of 50 ms; no clip model to feed here)


def cut_frames(seconds: float) -> int:
    """A cut-out scene's frames: all of its voice and a breath after (no 4 s cap: that was Wan's - a 5 s line froze
    on its last frame for its last second, Tập 5 demo scenes 13 and 17)."""
    return int(math.ceil((max(.5, float(seconds or 3.0)) + .15) * CUT_FPS)) + 1


INSERT_PUSH = .06   # how far an insert's camera pushes in over the scene (of the picture's size)


def insert_words(sb: dict, i: int) -> str | None:
    """What an insert on a thing is drawn from: the thing as the place's plate shows it. None for an insert on a person
    (hands) or with no thing named."""
    sc = sb["scenes"][i]
    st = sc.get("staged") or {}
    on = str(st.get("on") or "")
    place = (sc.get("setup") or "|").split("|", 1)[0]
    plan = ((sb.get("sets") or {}).get("plans") or {}).get(place) or {}
    if not on or any(p.get("who") == on for p in st.get("present") or []):
        return None
    m = next((m for m in plan.get("landmarks") or [] if str(m["what"]).lower() == on.lower()), None)
    # what it stands on: a thing whose top is at its foot, under it (not the roof above the telephone)
    under = next((x["what"] for x in plan.get("landmarks") or [] if m and x is not m and floorplan.lift(m) > 0
                  and abs(floorplan.lift(x) + float(x.get("h") or 0) - floorplan.lift(m)) < .15
                  and abs(float(x["x"]) - float(m["x"])) < float(x.get("w") or 0) / 2 + .05
                  and abs(float(x["y"]) - float(m["y"])) < float(x.get("d") or 0) / 2 + .05), "")
    shown = "; ".join(str(x.get("look") or "") for x in sc.get("shown") or [])
    return (f"Image 1 shows {place}. A close-up of the {on} in image 1: the very same {on} - its shape, colour and material "
            f"exactly as image 1 has them - large in the middle of the picture, seen from close{f', standing on the {under}' if under else ''}; "
            f"behind it, softly out of focus, the same place as in image 1, in the same drawing style and light. "
            + (f"Beside it: {shown}. " if shown else "") + "Nobody in the picture.")


def make_insert(ch: dict, sb: dict, i: int, folder: Path, picture: Path, clip: Path, seconds: float, W: int, H: int) -> bool:
    """An insert on a thing, the cut-out way: drawn from the place's plate (its reference: the same thing, the same
    drawing), a slow push in. Tập 5 demo scenes 3 and 13 (2026-12-11): made the usual way, the look at the telephone
    came in another drawing style, with Cường and Bà Tư off their sheets and the incense stuck in a bowl of rice (an
    offering to the dead)."""
    import shutil
    import subprocess

    from . import config
    from .sets import _gen, scene_plate

    words = insert_words(sb, i)
    plate = scene_plate(ch["id"], sb["scenes"][i])
    if not words or not plate:
        return False
    pic = folder / f"{i:03d}_insert.png"
    folder.mkdir(parents=True, exist_ok=True)
    if not pic.exists():
        _gen(ch, sb, words, 1216, 832, pic, refs=[Path(plate)], people=False)
    frames = max(1, int(round(seconds * 24)))
    z = f"1+{INSERT_PUSH}*on/{frames}"
    r = subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-loop", "1", "-i", str(pic), "-vf",
                        f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
                        f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps=24,setsar=1",
                        "-frames:v", str(frames), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", str(clip)],
                       capture_output=True, text=True, **rig._quiet())
    if r.returncode != 0:
        return False
    shutil.copyfile(pic, picture)
    return True


# ---------------------------------------------------------------- the acting, frame by frame
def act(ch: dict, sb: dict, j: dict, wav: Path, log=lambda m: None) -> list[str]:
    """Everyone of a job the camera sees from the front plays their beats (poses.beats_of: the pose, the face and where
    they look, changing within the scene), blinks on their own rhythm, and a speaker's mouth says the words (Rhubarb's
    reading of the scene's voice): the picture of each frame (`tex_frames`), all made from drawings of their own picture
    (facekit.py). The owner on the Tập 5 demo, 2026-12-11: "các nhân vật k có cảm xúc, vẫn hơi đơ". Returns who got
    them."""
    from . import facekit

    sc = sb["scenes"][j["scene"]]
    n = int(j["frames"])
    fps = float(j.get("fps") or CUT_FPS)
    shapes = None
    looks = {c["name"]: c for c in [*(sb.get("cast") or []), *extras(ch["id"])] if isinstance(c, dict) and c.get("name")}
    got = []
    for k, p in enumerate(j["people"]):
        if not facekit.seen_front(j["camera"], p):
            continue   # a back or a profile: its own sheet view, still
        base = (p.get("cuts") or {}).get("body") or (p.get("cuts") or {}).get("front")
        talks = p["who"] in (j.get("talk") or [])
        if talks and shapes is None:
            shapes = facekit.per_frame(facekit.cues(wav), n, fps)
        mine = shapes if talks else None
        speaking = None
        if mine:
            on = [f for f, v in enumerate(mine) if v != "X"]
            speaking = [bool(on) and on[0] - 6 <= f <= on[-1] + 6 for f in range(n)]
        beats = poses.beats_of(sc, p["who"])
        pose_f, head_f = facekit.states(beats, n, p, j["people"], j["camera"], speaking)

        def pic_of(pose: str) -> str | None:
            f = poses.pose_file(ch["id"], p["plays"], pose)
            return str(f) if poses.POSES.get(pose) and f.exists() else base
        pics = [pic_of(x) for x in pose_f]
        if not all(pics) or not Path(pics[0]).exists():
            continue
        c = looks.get(p.get("plays") or "") or {}
        look = str(c.get("look") or p.get("plays") or p["who"])
        blink = facekit.blinks(n, seed=k * 17 + j["scene"])
        out = [""] * n
        for pic in sorted(set(pics)):
            idx = [f for f in range(n) if pics[f] == pic]
            fr = facekit.frames(ch, Path(pic), look, [head_f[f] for f in idx], [mine[f] for f in idx] if mine else None,
                                [blink[f] for f in idx], log)
            for f, x in zip(idx, fr):
                out[f] = x
        how = facekit.canvas(pics)
        p["tex_frames"] = [facekit.on_canvas(x, how.get(pics[f])) for f, x in enumerate(out)]
        p["pose_cut"] = p["tex_frames"][0]
        got.append(p["who"])
    j["sound"] = str(wav)
    return got


# ---------------------------------------------------------------- the step
def make(ch: dict, sb: dict, todo: list[int], folder: Path, picture, audio, clip, fmt: str, log, check_cancel=lambda: None) -> list[int]:
    """Every staged scene of `todo` made the cut-out way (a look at a thing: drawn from its plate, make_insert; not a
    look at hands: that camera is not the plate's): its clip
    (`clip(i)`), its first frame as the scene's picture (`picture(i)`), the one who speaks talking and the faces big
    enough acting as the director wrote (LivePortrait on another machine, laid on their still heads). Returns the scenes made; the others are made the usual way."""
    import shutil

    from .pipeline import images, lipsync

    W, H = images.size_for(fmt)
    items = {i: cut_frames(rig._seconds(audio(i))) for i in todo
             if (sb["scenes"][i].get("staged") or {}).get("frame") not in (None, "insert")}
    made = []
    for i in todo:   # a look at a thing: drawn from the plate that shows it
        if (sb["scenes"][i].get("staged") or {}).get("frame") == "insert" and insert_words(sb, i):
            check_cancel()
            try:
                if make_insert(ch, sb, i, folder, picture(i), clip(i), rig._seconds(audio(i)), W, H):
                    made.append(i)
                    log(f"Cảnh {i + 1}: cận {sb['scenes'][i]['staged']['on']}, vẽ từ ảnh địa điểm.")
            except Exception as e:  # noqa: BLE001 - that scene then made the usual way
                log(f"Cảnh {i + 1}: chưa vẽ được cảnh cận từ ảnh địa điểm ({str(e)[:120]}).")
    js = jobs(sb, ch["id"], items, folder, W, H)
    for j in js:
        if j["missing"]:
            log(f"Cảnh {j['scene'] + 1}: chưa có ai trong bộ nhân vật hay dân làng phụ đóng {', '.join(j['missing'])} - cảnh vẽ theo cách cũ.")
    js = [j for j in js if j["plate"] and not j["missing"]]
    if not js:
        return made
    try:   # the director's notes on each face, as the faces' expressions (one AI call; kept in the scenes)
        from . import acting

        acting.set_faces(sb, [j["scene"] for j in js], log=log)
    except Exception as e:  # noqa: BLE001 - the faces then only blink and look
        log(f"Chưa chuyển được nét mặt của đạo diễn thành biểu cảm ({str(e)[:120]}).")
    dress(ch, sb, js, log, check_cancel)   # poses and props: the jobs made again see them
    js = [j for j in jobs(sb, ch["id"], items, folder, W, H) if j["plate"] and not j["missing"]]
    for j in js:   # everyone's beats, blinks and a speaker's mouth, frame by frame (facekit.py)
        check_cancel()
        try:
            act(ch, sb, j, audio(j["scene"]), log)
        except Exception as e:  # noqa: BLE001 - then LivePortrait moves the faces, as before
            log(f"Cảnh {j['scene'] + 1}: chưa vẽ được nét mặt, khuôn miệng ({str(e)[:120]}).")
    log(f"Dựng {len(js)} cảnh cắt giấy (Blender): người cắt từ ảnh mẫu, đứng trên bối cảnh 3D, nền là ảnh địa điểm.")
    for j in render(js, folder, log):
        check_cancel()
        i, sc = j["scene"], sb["scenes"][j["scene"]]
        silent = folder / f"{i:03d}.mp4"
        compose(j, silent)
        first = Path(str(silent.with_suffix("")) + "_first.png")
        shutil.copyfile(first, picture(i))
        heads = json.loads(Path(j["out"] + "_heads.json").read_text(encoding="utf-8"))
        acts_f = Path(j["out"] + "_faces.json")
        acts = json.loads(acts_f.read_text(encoding="utf-8")) if acts_f.exists() else []
        mo = Path(j["out"] + "_mouthed.json")
        j["mouthed"] = json.loads(mo.read_text(encoding="utf-8")) if mo.exists() else []
        items = face_items(j, sc, heads, acts)
        if items:
            try:
                got = faces(sc, first, audio(i), items, folder, i)
                if got:
                    compose(j, clip(i), got)
                    made.append(i)
                    continue
            except Exception as e:  # noqa: BLE001 - the clip without the acting faces, said so
                log(f"Cảnh {i + 1}: chưa làm được nét mặt ({str(e)[:120]}); giữ clip cắt giấy.")
        shutil.copyfile(silent, clip(i))
        made.append(i)
    return made
