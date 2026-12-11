"""The cut-out way's poses and props, as the director wants them.

The owner, 2026-12-10, on the Tập 5 demo: "cho mỗi người đứng 1 tư thế và có chuyển động đi chứ", "ô cường đoạn đầu
nghe điện thoại nhưng lại k cằm điện thoại", "k thấy nén hương". A cut-out person was their sheet's front view, arms
down, in every scene; nothing the story names was in the picture unless the place's plate drew it.

- set_poses(): once per video, one AI call: each person of each cut-out scene gets a pose from POSES (what they do in
  the scene, as the director's notes, the line and the motion the director gave say), and each scene the things it
  must show that the place does not have (`shown`: the incense stick burning on the counter; a scene's `props` are
  the writer's own list of names).
- pose_cut(): a person's pose, drawn from their full-length front picture (the same person, the same clothes; as the
  sheet's other views are drawn) and cut out, once per channel: cast/<cid>/poses/.
- prop_cut(): a prop, drawn alone and cut out, once per channel: cast/<cid>/props/.
Only a person seen from the front takes a pose (the views from the side and the back stay the sheet's)."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import cast

# pose: the words the drawing is told (None: the sheet's own front view). No hand above the head: the cut-out is
# scaled to the person's height by its outline's height
POSES = {
    "stand": None,
    "arms_crossed": "standing with the arms folded across the chest",
    "hands_behind": "standing with both hands clasped behind the back",
    "hands_on_hips": "standing with both hands on the hips, elbows out to the sides",
    "hands_together": "standing with the hands clasped together in front at the waist",
    "talk": "standing, talking, one hand raised to chest height with the palm open, the other arm at the side",
    "point": "standing, one arm stretched out to the side pointing with the index finger, the other arm at the side",
    "phone": "standing, holding a black telephone handset to the ear with one hand, its coiled cord hanging down from it",
    "laugh": "standing, laughing with the head tipped back a little and one hand on the belly",
    "shout": "standing, shouting, both hands raised to chest height, the fingers spread",
}

# a face of a beat (facekit.FACES draws them): what the director's note on a face comes to
FACES = ["neutral", "worried", "surprised", "angry", "happy", "sad", "laughing", "stern"]
BEATS = 3   # at most this many beats of a person in a scene

SCHEMA = {"type": "object", "properties": {
    "poses": {"type": "array", "items": {"type": "object", "properties": {
        "scene": {"type": "integer"}, "who": {"type": "string"},
        "beats": {"type": "array", "items": {"type": "object", "properties": {
            "at": {"type": "number"}, "pose": {"type": "string", "enum": list(POSES)}, "face": {"type": "string", "enum": FACES},
            "look": {"type": "string"}}, "required": ["at", "pose", "face", "look"], "additionalProperties": False}}},
        "required": ["scene", "who", "beats"], "additionalProperties": False}},
    "props": {"type": "array", "items": {"type": "object", "properties": {
        "scene": {"type": "integer"}, "what": {"type": "string"}, "look": {"type": "string"}, "height_m": {"type": "number"},
        "on": {"type": "string"}, "near": {"type": "string"}},
        "required": ["scene", "what", "look", "height_m", "on", "near"], "additionalProperties": False}}},
    "required": ["poses", "props"], "additionalProperties": False}

SYSTEM = (
    "You are the film director of a cut-out animation. For each scene you get its line, who speaks, the notes on each "
    "face, the motion you gave each person, the people in the shot and the things the place already has. 1) Give every "
    "person in the shot one pose for the scene, from this list: " + ", ".join(f"{k} ({v or 'standing straight, arms at the sides'})"
                                                                              for k, v in POSES.items()) + ". "
    "The pose shows what they do and feel: one who speaks into a telephone holds it (phone); one who shouts or argues "
    "talks with the hands (shout, talk, point); a listener waits as their nature and mood say (arms_crossed, "
    "hands_behind, hands_on_hips, hands_together), a laugh is laugh. Vary the listeners - a crowd of people all "
    "standing straight is a crowd of statues - but keep a person's pose from one scene to the next while nothing "
    "changes for them. Give each person 1 to 3 beats in the scene - `at` where the beat starts, from 0 (the start) "
    "to 1 (the end), the first at 0 - each with its pose, its face (" + ", ".join(FACES) + ") and where they look "
    "(`look`: the name of someone in the shot, or 'ahead'). A beat is a change the audience reads: a listener who hears "
    "something surprising goes from neutral to surprised as it is said, an angry speaker points on the hard words, "
    "someone looks at whoever speaks. Speakers look ahead while they talk. Nobody keeps one frozen face through a scene "
    "where something happens to them; but no change without a reason. 2) List the things this shot must show that the place does not already have: an object the "
    "line names or the action needs and the audience must see (a burning incense stick in its holder on the counter, "
    "a letter in a hand). `what` a short name, `look` how it looks (material, colour, state, in English, one "
    "sentence), height_m its real height, `on` the place's thing it stands on (one of the place's things as given) or "
    "'ground', `near` the person it is beside. Only what matters to the story; none if nothing is missing.")


def _of(sb: dict, i: int) -> str:
    sc = sb["scenes"][i]
    st = sc.get("staged") or {}
    key = ["beats", sc.get("narration"), sc.get("speakers"), sc.get("acting"), [p.get("who") for p in st.get("present") or []],
           (sc.get("rig") or {}).get("moves"), sc.get("setup")]
    return hashlib.sha1(json.dumps(key, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:12]


def set_poses(sb: dict, scenes: list[int], ask=None, log=lambda m: None) -> int:
    """Each scene's `poses` ({who: pose}) and `props` from the director, the scenes whose story changed only, one AI
    call. Returns how many scenes were set."""
    from .pipeline import script

    todo = [i for i in scenes if (sb["scenes"][i].get("poses") or {}).get("_of") != _of(sb, i)]
    if not todo:
        return 0
    plans = (sb.get("sets") or {}).get("plans") or {}
    rows = []
    for i in todo:
        sc = sb["scenes"][i]
        st = sc.get("staged") or {}
        place = (sc.get("setup") or "|").split("|", 1)[0]
        cleared = set(st.get("cleared") or [])
        rows.append({"scene": i, "line": sc.get("narration") or "", "speaks": sc.get("speakers") or [], "faces": sc.get("acting") or {},
                     "motion": {k: (v or {}).get("clip") for k, v in ((sc.get("rig") or {}).get("moves") or {}).items()},
                     "people": [p["who"] for p in st.get("present") or [] if p.get("who") not in cleared],
                     "place_has": sorted({str(m["what"]) for m in (plans.get(place) or {}).get("landmarks") or []})})
    got = (ask or script._ask)(SYSTEM, json.dumps({"scenes": rows}, ensure_ascii=False), SCHEMA, max_tokens=12000)
    for i in todo:
        sc = sb["scenes"][i]
        beats = {}
        for x in got.get("poses") or []:
            if int(x.get("scene", -1)) != i:
                continue
            bs = sorted(({"at": max(0.0, min(1.0, float(b.get("at") or 0))), "pose": b["pose"] if b.get("pose") in POSES else "stand",
                          "face": b["face"] if b.get("face") in FACES else "neutral", "look": str(b.get("look") or "ahead")}
                         for b in x.get("beats") or []), key=lambda b: b["at"])[:BEATS]
            if bs:
                bs[0]["at"] = 0.0
                beats[str(x["who"])] = bs
        sc["poses"] = {"_of": _of(sb, i), **{w: b[0]["pose"] for w, b in beats.items()}}
        sc["beats"] = beats
        sc["shown"] = [{k: x[k] for k in ("what", "look", "height_m", "on", "near")} for x in got.get("props") or []
                       if int(x.get("scene", -1)) == i and 0 < float(x.get("height_m") or 0) <= 3]
    log(f"Đạo diễn: tư thế cho {sum(len(sb['scenes'][i]['poses']) - 1 for i in todo)} người, "
        f"{sum(len(sb['scenes'][i]['shown']) for i in todo)} đồ vật cần thấy, trong {len(todo)} cảnh.")
    return len(todo)


def beats_of(sc: dict, who: str) -> list[dict]:
    """A person's beats in a scene ([{at, pose, face, look}], the first at 0); one standing beat when none."""
    b = sc.get("beats") or {}
    got = b.get(who) or next((v for k, v in b.items() if who.startswith(k) or k.startswith(who)), None)
    return got or [{"at": 0.0, "pose": pose_of(sc, who), "face": "neutral", "look": "ahead"}]


def pose_of(sc: dict, who: str) -> str:
    p = sc.get("poses") or {}
    got = p.get(who) or next((v for k, v in p.items() if k != "_of" and (who.startswith(k) or k.startswith(who))), "")
    return got if got in POSES else "stand"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", cast.slug(text).lower()).strip("_")[:60] or "x"


def pose_file(cid: int, name: str, pose: str) -> Path:
    return cast._dir(cid) / "poses" / f"{cast.slug(name)}_{pose}.png"


def prop_file(cid: int, what: str, look: str) -> Path:
    return cast._dir(cid) / "props" / f"{_slug(what)}_{hashlib.sha1(look.encode()).hexdigest()[:6]}.png"


def main_parts(alpha, keep: float = .1, step: int = 4):
    """The cut-out's alpha (a PIL "L" image) with only its main parts: the pieces at least `keep` of the biggest one's
    size, found on a picture `step` times smaller (pieces a few pixels apart there are one). Nguời làng 2's laugh came
    out with a corner of thatch roof cut out with him (2026-12-11)."""
    from collections import deque

    import numpy as np
    from PIL import Image, ImageFilter

    small = alpha.resize((max(1, alpha.width // step), max(1, alpha.height // step)), Image.BILINEAR).filter(ImageFilter.MaxFilter(3))
    m = np.asarray(small) > 20
    h, w = m.shape
    lab = np.zeros((h, w), dtype=np.int32)
    sizes = [0]
    for y0, x0 in zip(*np.nonzero(m)):
        if lab[y0, x0]:
            continue
        n = len(sizes)
        lab[y0, x0], q, size = n, deque([(y0, x0)]), 0
        while q:
            y, x = q.popleft()
            size += 1
            for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= yy < h and 0 <= xx < w and m[yy, xx] and not lab[yy, xx]:
                    lab[yy, xx] = n
                    q.append((yy, xx))
        sizes.append(size)
    if len(sizes) <= 2:
        return alpha
    big = max(sizes)
    kept = np.isin(lab, [k for k, n in enumerate(sizes) if k and n >= keep * big])
    mask = Image.fromarray((kept * 255).astype(np.uint8)).resize(alpha.size, Image.NEAREST)
    return Image.fromarray((np.asarray(alpha, dtype=np.uint16) * (np.asarray(mask) > 0)).astype(np.uint8))


def _save_cut(im, dst: Path) -> bool:
    im.putalpha(main_parts(im.getchannel("A")))
    box = im.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    if not box:
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.crop(box).save(dst)
    return True


def _cut_to(src: Path, dst: Path) -> bool:
    """A person cut out with the matting of the cut-out way's sheets."""
    from PIL import Image

    from .cutout import _cut

    return _save_cut(_cut(Image.open(src).convert("RGB")), dst)


def key_alpha(rgb, soft: float = 10.0, hard: float = 40.0):
    """An object drawn on a flat backdrop, keyed by its colour's distance from the backdrop's (the picture's border
    median): the people matting kept of a burning incense stick only a few red flecks (2026-12-11)."""
    import numpy as np
    from PIL import Image

    a = np.asarray(rgb, dtype=np.float32)
    border = np.concatenate([a[:4].reshape(-1, 3), a[-4:].reshape(-1, 3), a[:, :4].reshape(-1, 3), a[:, -4:].reshape(-1, 3)])
    d = np.abs(a - np.median(border, axis=0)).max(axis=2)
    return Image.fromarray((np.clip((d - soft) / (hard - soft), 0, 1) * 255).astype(np.uint8))


def _key_to(src: Path, dst: Path) -> bool:
    from PIL import Image

    im = Image.open(src).convert("RGB")
    out = im.convert("RGBA")
    out.putalpha(key_alpha(im))
    return _save_cut(out, dst)


def pose_cut(ch: dict, who: dict, pose: str) -> Path | None:
    """`who` (a cast entry: name, look) in `pose`, cut out: drawn once per channel from their full-length front picture
    on whichever ComfyUI is free. None for the sheet's own pose or when it cannot be drawn."""
    from . import jobs
    from .pipeline import images

    if not POSES.get(pose):
        return None
    out = pose_file(ch["id"], who["name"], pose)
    if out.exists():
        return out
    front = cast.body(ch["id"], who["name"])
    if not front.exists():
        return None
    from .sets import plain_style

    tmp = out.with_suffix(".draw.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    # the style without its backdrop words, as a sheet's (sets._gen plain): Người làng 2 laughing came with a corner of
    # thatch roof against his shoulder (2026-12-11)
    cfg = {**ch["config"], "style_prompt": plain_style(str(ch["config"].get("style_prompt") or ""))}
    prompt = (f"The reference image shows {str(who.get('look') or who['name']).split(',')[0]} from the front. The SAME person - "
              f"identical face, hair, age, body and the very same clothes - seen from the front, {POSES[pose]}: ONE single figure "
              "alone in the picture, in the middle, the WHOLE body from the top of the head to the shoes in frame, plain light "
              "grey studio background, soft even light")
    for _ in range(3):
        with images.drawing_on(prefer_helper=True):
            images.generate(jobs._full_prompt(cfg, prompt), jobs._negative(cfg, None), 832, 1216, tmp, backend="comfyui", refs=[front])
        if jobs.figures(tmp) in (1, -1):
            break
    ok = _cut_to(tmp, out)
    tmp.unlink(missing_ok=True)
    return out if ok else None


def prop_cut(ch: dict, prop: dict) -> Path | None:
    """A prop (`what`, `look`) drawn alone and cut out, once per channel."""
    from . import jobs
    from .pipeline import images
    from .sets import plain_style

    out = prop_file(ch["id"], prop["what"], prop["look"])
    if out.exists():
        return out
    tmp = out.with_suffix(".draw.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    cfg = {**ch["config"], "style_prompt": plain_style(str(ch["config"].get("style_prompt") or ""))}
    words = (f"Catalogue illustration of a single object standing alone on a flat plain pure white background: {prop['look']}. "
             "The whole object, centred, isolated, upright as it stands, drawn large to fill the picture's height, soft even "
             "light, no shadow, a still life.")
    with images.drawing_on(prefer_helper=True):
        images.generate(jobs._full_prompt(cfg, words, people=False), jobs._negative(cfg, None) + ", people, person, hand",
                        1024, 1024, tmp, backend="comfyui")
    ok = _key_to(tmp, out)
    tmp.unlink(missing_ok=True)
    return out if ok else None
