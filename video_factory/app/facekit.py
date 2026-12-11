"""The cut-out way's drawn faces: a speaker's mouth shapes, chosen frame by frame from the words heard.

The owner, 2026-12-11, on the Tập 5 demo ("ô Cường lipsync chưa chuẩn", "vẫn hơi đơ"): LivePortrait faded Cường's
thick mustache in and out and kept his lips hidden, and every face it moved had to stand still the whole scene. As
cut-out studios do (Moho, Character Animator; Hanna-Barbera's mouth set), a speaker's mouth is drawn: the shapes of
Rhubarb Lip Sync (A-G, X the face at rest) on the face of the very picture the person is cut from, and Rhubarb
(`--recognizer phonetic`, for Vietnamese) says which shape each frame shows.

- kit(): for one cut-out picture, its mouth shapes drawn once (Klein, the head as reference, only the mouth changed),
  and for each shape the whole picture with only its mouth region taken from that drawing (the region where the
  drawings differ from the face: the rest of a redrawing drifts a little). cast/<cid>/faces/.
- cues() / per_frame(): Rhubarb's mouth cues for a line, as the picture of each frame.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from . import cast, config

SHAPES = {   # Rhubarb's mouth shapes, drawn (X: the face at rest - the picture as it is)
    "A": "lips pressed together and closed, as when saying M, B or P",
    "B": "lips slightly parted, the teeth together and just showing, as when saying S or T",
    "C": "mouth open, the jaw dropped a little, as when saying EH",
    "D": "mouth wide open, the jaw dropped far, as when saying AH",
    "E": "mouth open in a rounded shape, as when saying OH",
    "F": "lips pushed forward in a small round pucker, as when saying OO",
    "G": "the upper teeth resting on the lower lip, as when saying F or V",
}
NECK = (.10, .32)   # a standing cut-out's neck lies between these parts of its height from the top
SIDE = 768      # the head drawn at this size
MASK_AT = .45   # the mouth region: where the drawings differ from the face by more than this part of the most


def rhubarb() -> str | None:
    """Rhubarb Lip Sync's program: in the app's tools/ or, like Blender's portable zip, in the tools folder beside the
    data folder (D:/VideoFactory/tools)."""
    exe = "rhubarb" + (".exe" if config.IS_WINDOWS else "")
    for root in (config.TOOLS, config.DATA.parent / "tools"):
        hit = sorted((root / "rhubarb").glob(f"**/{exe}"))
        if hit:
            return str(hit[-1])
    return None


def cues(wav: Path) -> list[dict]:
    """Rhubarb's mouth cues for a recording ([{start, end, value}])."""
    exe = rhubarb()
    if not exe:
        raise RuntimeError("chưa có Rhubarb Lip Sync (tools/rhubarb)")
    # (no -q: with it Rhubarb printed nothing at all to stdout)
    r = subprocess.run([exe, "--recognizer", "phonetic", "-f", "json", "--extendedShapes", "GX", str(wav)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    if r.returncode != 0:
        raise RuntimeError(f"Rhubarb: {r.stderr[:200]}")
    return json.loads(r.stdout)["mouthCues"]


def per_frame(cs: list[dict], frames: int, fps: float) -> list[str]:
    """The mouth shape of each frame (X past the line's end)."""
    out = []
    for f in range(frames):
        t = f / fps
        out.append(next((c["value"] for c in cs if c["start"] <= t < c["end"]), "X"))
    return [v if v in SHAPES or v == "X" else "X" for v in out]


def head_box(picture) -> tuple[int, int, int, int]:
    """The head of a standing cut-out picture: a square from its top down past the neck (the narrowest row of the
    figure under the head, its run through the head's middle), centred on the head. A fixed top part of the height cut
    Bà Sửu's face off at the eyes: short, with her hair in a bun (2026-12-11)."""
    import numpy as np

    a = np.asarray(picture.getchannel("A")) > 20
    H = picture.height
    top = a[: max(1, int(H * .06))]
    cols = np.nonzero(top.any(axis=0))[0]
    cx = int(cols.mean()) if len(cols) else picture.width // 2

    def run(y: int) -> tuple[int, int]:
        row = a[y]
        if not row[cx]:
            return cx, cx
        l = cx
        while l > 0 and row[l - 1]:
            l -= 1
        r = cx
        while r < len(row) - 1 and row[r + 1]:
            r += 1
        return l, r

    ys = range(int(H * NECK[0]), int(H * NECK[1]))
    widths = {y: run(y)[1] - run(y)[0] for y in ys}
    neck = min((y for y in widths if widths[y] > 0), key=lambda y: (widths[y], y), default=int(H * .18))
    wide = max((run(y)[1] - run(y)[0] for y in range(0, neck)), default=0)
    side = int(max(neck * 1.08, wide * 1.2))
    return cx - side // 2, 0, cx - side // 2 + side, side


def _folder(cid: int, picture: Path) -> Path:
    h = hashlib.sha1(picture.read_bytes() + b"neck").hexdigest()[:10]   # (+ how the head is found: kits of before kept apart)
    return cast._dir(cid) / "faces" / f"{picture.stem}_{h}"


def region(base, drawn: list) -> "object":
    """The mouth's region (a soft "L" mask the size of `base`): where the drawn shapes differ from the face most, its
    biggest piece, grown a little and feathered."""
    import numpy as np
    from PIL import Image, ImageFilter

    b = np.asarray(base.convert("RGB"), dtype=np.float32)
    acc = np.zeros(b.shape[:2], dtype=np.float32)
    for d in drawn:
        v = np.asarray(d.convert("RGB").resize(base.size), dtype=np.float32)
        acc = np.maximum(acc, np.abs(v - b).max(axis=2))
    blur = np.asarray(Image.fromarray(np.clip(acc, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(base.width / 60)),
                      dtype=np.float32)
    m = blur > MASK_AT * float(blur.max() or 1)
    from .poses import main_parts

    keep = np.asarray(main_parts(Image.fromarray((m * 255).astype(np.uint8)), keep=1.0)) > 0
    ys, xs = np.nonzero(keep)
    if not len(xs):
        return Image.new("L", base.size, 0)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    gx, gy = (x1 - x0) * .25 + 4, (y1 - y0) * .3 + 4
    out = Image.new("L", base.size, 0)
    from PIL import ImageDraw

    ImageDraw.Draw(out).ellipse((x0 - gx, y0 - gy, x1 + gx, y1 + gy), fill=255)
    return out.filter(ImageFilter.GaussianBlur(base.width / 40))


def kit(ch: dict, picture: Path, look: str, log=lambda m: None) -> dict[str, str]:
    """{shape: picture} for this cut-out picture (X: the picture itself), drawn once per channel."""
    from PIL import Image

    from . import jobs
    from .pipeline import images
    from .sets import plain_style

    folder = _folder(ch["id"], picture)
    out = {k: str(folder / f"{k}.png") for k in SHAPES}
    if all(Path(v).exists() for v in out.values()):
        return {"X": str(picture), **out}
    folder.mkdir(parents=True, exist_ok=True)
    src = Image.open(picture).convert("RGBA")
    box = head_box(src)
    side = box[2] - box[0]
    head = Image.new("RGB", (side, side), (200, 200, 200))
    crop = src.crop(box)
    head.paste(crop, (0, 0), crop)
    base = head.resize((SIDE, SIDE), Image.LANCZOS)
    base.save(folder / "head.png")
    cfg = {**ch["config"], "style_prompt": plain_style(str(ch["config"].get("style_prompt") or ""))}
    who = (look or "a person").split(",")[0]
    drawn = {}
    for k, words in SHAPES.items():
        f = folder / f"head_{k}.png"
        if not f.exists():
            # (a beard or a mustache named only when the person has one: "any mustache stays" drew one on Bà Tư and on
            # Bà Sửu, and red lipstick on their puckered lips, 2026-12-11)
            hair = next((w for w in ("mustache", "moustache", "beard") if w in str(look).lower()), "")
            p = (f"Image 1 shows the face of {who}. Draw this exact same picture again, identical in every way - the same "
                 "face, eyes, eyebrows, hair, hands and anything held, the same drawing style, framing and light - changing "
                 f"ONLY the mouth: {words}. The lips keep their own natural colour"
                 + (f"; the {hair} stays exactly as it is, above the mouth." if hair else "; the skin around the mouth stays bare and smooth, as in image 1."))
            with images.drawing_on(prefer_helper=True):
                images.generate(jobs._full_prompt(cfg, p), jobs._negative(cfg, None), SIDE, SIDE, f, backend="comfyui", refs=[folder / "head.png"])
        drawn[k] = Image.open(f).convert("RGB").resize((SIDE, SIDE))
    m = region(base, list(drawn.values()))
    m.save(folder / "mouth_region.png")
    ms = m.resize((side, side), Image.LANCZOS)
    for k, d in drawn.items():
        face = Image.composite(d, base, m).resize((side, side), Image.LANCZOS)
        pic = src.copy()
        patch = pic.crop(box)
        rgb = Image.composite(face, patch.convert("RGB"), ms)
        rgb.putalpha(patch.getchannel("A"))
        pic.paste(rgb, box[:2])
        pic.save(out[k])
    log(f"Vẽ {len(SHAPES)} khuôn miệng cho {who}.")
    return {"X": str(picture), **out}


# ---------------------------------------------------------------- faces of the beats, blinks, turns of the head
FACES = {   # poses.FACES drawn (neutral: the picture as it is)
    "worried": "a worried look - the eyebrows drawn up and together, the forehead creased",
    "surprised": "a surprised look - the eyebrows raised high, the eyes opened wide",
    "angry": "an angry look - the eyebrows pulled down and together, the eyes narrowed",
    "happy": "a warm happy look - a gentle smile, the eyes softened",
    "sad": "a sad look - the inner ends of the eyebrows raised, the eyes cast down, the corners of the mouth down",
    "laughing": "a laugh - the eyes squeezed into crescents, the mouth open in a wide laugh",
    "stern": "a stern look - the eyebrows low and level, the lips pressed thin",
}
TURNS = {"left": "the head turned a little toward the left side of the picture, the eyes looking that way",
         "right": "the head turned a little toward the right side of the picture, the eyes looking that way"}
BLINK = "the eyes closed, the upper eyelids down"
BLINK_FRAMES = 3            # a blink: this many frames at 24 a second
BLINK_EVERY = (2.2, 4.6)    # seconds between blinks, as a person at rest


def _prepare(ch: dict, picture: Path):
    from PIL import Image

    folder = _folder(ch["id"], picture)
    folder.mkdir(parents=True, exist_ok=True)
    src = Image.open(picture).convert("RGBA")
    box = head_box(src)
    hp = folder / "head.png"
    if not hp.exists():
        side = box[2] - box[0]
        head = Image.new("RGB", (side, side), (200, 200, 200))
        crop = src.crop(box)
        head.paste(crop, (0, 0), crop)
        head.resize((SIDE, SIDE), Image.LANCZOS).save(hp)
    return folder, src, box, Image.open(hp).convert("RGB")


def _draw(ch: dict, folder: Path, key: str, change: str, look: str) -> Path:
    """The head drawn again with only `change` (head_<key>.png, once)."""
    from . import jobs
    from .pipeline import images
    from .sets import plain_style

    f = folder / f"head_{key}.png"
    if f.exists():
        return f
    cfg = {**ch["config"], "style_prompt": plain_style(str(ch["config"].get("style_prompt") or ""))}
    who = (look or "a person").split(",")[0]
    p = (f"Image 1 shows the face of {who}. Draw this exact same picture again, identical in every way - the same person, "
         "face, hair, clothes, hands and anything held, the same drawing style, framing and light - changing ONLY this: "
         f"{change}. Nothing is added to the face.")
    with images.drawing_on(prefer_helper=True):
        images.generate(jobs._full_prompt(cfg, p), jobs._negative(cfg, None), SIDE, SIDE, f, backend="comfyui", refs=[folder / "head.png"])
    return f


def soft_region(base, drawn, keep: float = .15):
    """Where one drawing differs from the face (an "L" mask the size of `base`): every piece at least `keep` of the
    biggest (both eyes and both eyebrows of a look), grown and feathered."""
    import numpy as np
    from PIL import Image, ImageFilter

    from .poses import main_parts

    b = np.asarray(base.convert("RGB"), dtype=np.float32)
    v = np.asarray(drawn.convert("RGB").resize(base.size), dtype=np.float32)
    d = Image.fromarray(np.clip(np.abs(v - b).max(axis=2), 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(base.width / 80))
    a = np.asarray(d, dtype=np.float32)
    m = Image.fromarray(((a > MASK_AT * float(a.max() or 1)) * 255).astype(np.uint8))
    m = main_parts(m, keep=keep)
    grow = int(base.width / 24) | 1
    return m.filter(ImageFilter.MaxFilter(grow)).filter(ImageFilter.GaussianBlur(base.width / 50))


def figure(im):
    """A head drawing's figure against the grey backdrop ("L", 255 on it)."""
    import numpy as np
    from PIL import Image, ImageFilter

    a = np.asarray(im.convert("RGB"), dtype=np.int16)
    m = Image.fromarray(((np.abs(a - np.array([200, 200, 200])).max(axis=2) > 28) * 255).astype(np.uint8))
    return m.filter(ImageFilter.MedianFilter(5))


NECK_CUT = .86   # a swapped head: down to this part of its square (below: the neck and the shoulders stay)


def head_region(base, drawn):
    """The whole head, for a head turned to a side (swapped as a cut-out studio swaps heads): both figures above the
    neck, the bottom edge soft."""
    import numpy as np
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    m = ImageChops.lighter(figure(base), figure(drawn)).filter(ImageFilter.MaxFilter(9))
    cut = Image.new("L", base.size, 0)
    ImageDraw.Draw(cut).rectangle((0, 0, base.width, int(base.height * NECK_CUT)), fill=255)
    cut = cut.filter(ImageFilter.GaussianBlur(base.height / 40))
    return ImageChops.multiply(m, cut)


def _patch(pic, box, drawn, mask, swap: bool = False):
    """`pic` with the head's region `mask` (both in the head's 768 square) taken from `drawn`; `swap`: its outline too
    (a turned head's own edge, not the old one's)."""
    from PIL import Image, ImageChops

    side = box[2] - box[0]
    face = drawn.resize((side, side), Image.LANCZOS)
    m = mask.resize((side, side), Image.LANCZOS)
    out = pic.copy()
    patch = out.crop(box)
    if swap:   # the drawing's colour only on its own figure (beside it, its grey backdrop)
        m = ImageChops.multiply(m, figure(drawn).resize((side, side), Image.LANCZOS))
    rgb = Image.composite(face, patch.convert("RGB"), m)
    a = patch.getchannel("A")
    if swap:
        m = mask.resize((side, side), Image.LANCZOS)
        new = Image.composite(figure(drawn).resize((side, side), Image.LANCZOS), a, m)
        # round the neck both outlines are kept (where they part, a hole showed beside the neck)
        low = Image.new("L", a.size, 0)
        low.paste(255, (0, int(side * .7), side, side))
        a = ImageChops.lighter(new, ImageChops.multiply(a, low))
    rgb.putalpha(a)
    out.paste(rgb, box[:2])
    return out


def _figure_box(im) -> tuple[int, int, int, int] | None:
    """The head's box in a head drawing on the grey backdrop: the figure's top, and its width across the upper half of
    the head (below that the shoulders widen it)."""
    import numpy as np

    a = np.asarray(im.convert("RGB"), dtype=np.int16)
    fig = np.abs(a - np.array([200, 200, 200])).max(axis=2) > 28
    rows = np.nonzero(fig.any(axis=1))[0]
    if not len(rows):
        return None
    top = int(rows[0])
    band = fig[top: top + max(8, int((im.height - top) * .45))]
    cols = np.nonzero(band.any(axis=0))[0]
    return (int(cols[0]), top, int(cols[-1]), top + band.shape[0]) if len(cols) else None


def align(base, drawn):
    """`drawn` moved and scaled so its head sits on `base`'s (same top, same width, same middle). Turned toward a side,
    Bà Sửu's head was drawn smaller and lower: laid on as it came, two outlines of her head showed (2026-12-11)."""
    from PIL import Image

    a, b = _figure_box(base), _figure_box(drawn)
    if not a or not b:
        return drawn
    k = (a[2] - a[0]) / max(1, b[2] - b[0])
    if not .75 < k < 1.35:
        return drawn
    big = drawn.resize((max(1, round(drawn.width * k)), max(1, round(drawn.height * k))), Image.LANCZOS)
    out = Image.new("RGB", base.size, (200, 200, 200))
    dx = round((a[0] + a[2]) / 2 - (b[0] + b[2]) / 2 * k)
    dy = round(a[1] - b[1] * k)
    out.paste(big, (dx, dy))
    return out


def blinks(frames: int, seed: int, fps: float = 24.0) -> list[bool]:
    """A person's blinks over a scene: every 2-4.5 s on their own rhythm, BLINK_FRAMES long."""
    import random

    r = random.Random(seed)
    out = [False] * frames
    t = r.uniform(.4, BLINK_EVERY[1])
    while int(t * fps) < frames:
        for k in range(int(t * fps), min(frames, int(t * fps) + BLINK_FRAMES)):
            out[k] = True
        t += r.uniform(*BLINK_EVERY)
    return out


def frames(ch: dict, picture: Path, look: str, states: list[str], shapes: list[str] | None, blink: list[bool],
           log=lambda m: None) -> list[str]:
    """The picture of each frame of one cut-out picture: its head in that frame's state ('<front|left|right>_<face>'),
    its mouth shape (a speaker's, facing front) and its blinks (facing front). Each drawing is made once, each frame's
    picture once (faces/<picture>/combo/)."""
    from PIL import Image

    folder, src, box, base = _prepare(ch, picture)
    new = [st for st in sorted(set(states) - {"front_neutral"}) if not (folder / f"head_{st}.png").exists()]
    new += ["blink"] if any(blink) and not (folder / "head_blink.png").exists() else []
    if new:
        log(f"Vẽ nét mặt {', '.join(new)} cho {(look or 'a person').split(',')[0]}.")
    heads = {}
    for st in sorted(set(states) - {"front_neutral"}):
        turn, face = st.split("_", 1)
        change = "; ".join(x for x in (TURNS.get(turn, ""), FACES.get(face, "")) if x)
        d = align(base, Image.open(_draw(ch, folder, st, change, look)).convert("RGB").resize((SIDE, SIDE)))
        mf = folder / f"mask2_{st}.png"
        if not mf.exists():
            (head_region(base, d) if turn != "front" else soft_region(base, d, keep=.15)).save(mf)
        heads[st] = (d, Image.open(mf).convert("L"), turn != "front")
    mouth = {}
    if shapes and any(s != "X" for s in shapes):
        kit(ch, picture, look, log)
        m = Image.open(folder / "mouth_region.png").convert("L")
        mouth = {k: (Image.open(folder / f"head_{k}.png").convert("RGB").resize((SIDE, SIDE)), m) for k in SHAPES}
    shut = None
    if any(blink):
        d = align(base, Image.open(_draw(ch, folder, "blink", BLINK, look)).convert("RGB").resize((SIDE, SIDE)))
        mf = folder / "mask2_blink.png"
        if not mf.exists():
            soft_region(base, d, keep=.3).save(mf)
        shut = (d, Image.open(mf).convert("L"))
    (folder / "combo").mkdir(exist_ok=True)
    out = []
    for k, st in enumerate(states):
        mo = (shapes[k] if shapes and k < len(shapes) else "X")
        front = st.startswith("front_")
        mo = mo if front and mo in mouth else "X"
        b = bool(blink[k]) and front and shut is not None
        if st == "front_neutral" and mo == "X" and not b:
            out.append(str(picture))
            continue
        f = folder / "combo" / f"a_{st}_{mo}_{int(b)}.png"   # (a_: heads aligned)
        if not f.exists():
            pic = src
            if st in heads:
                d, m, swap = heads[st]
                pic = _patch(pic, box, d, m, swap)
            if mo != "X":
                pic = _patch(pic, box, *mouth[mo])
            if b:
                pic = _patch(pic, box, *shut)
            pic.save(f)
        out.append(str(f))
    return out


def canvas(pictures: list[str]) -> dict[str, tuple]:
    """How pictures of one person in several poses are made one size for one image sequence ({picture: (scale, x, W,
    H)}): each scaled to the same height, the head in the middle (the cut-out's plane stands centred on its picture: the
    person stays where they stand), the feet on the bottom edge. One picture alone: left as it is."""
    from PIL import Image

    uniq = sorted(set(pictures))
    if len(uniq) == 1:
        return {}
    ims = {p: Image.open(p) for p in uniq}
    H = max(im.height for im in ims.values())
    sc = {p: H / im.height for p, im in ims.items()}
    cx = {}
    for p, im in ims.items():
        b = head_box(im.convert("RGBA"))
        cx[p] = (b[0] + b[2]) / 2 * sc[p]
    half = max(max(cx[p], ims[p].width * sc[p] - cx[p]) for p in uniq)
    W = int(2 * half) + 2
    return {p: (sc[p], int(round(half - cx[p])), W, H) for p in uniq}


def on_canvas(picture: str, how: tuple | None) -> str:
    """`picture` placed as `how` (canvas) says, saved beside it once; itself when there is nothing to do."""
    from PIL import Image

    if not how:
        return picture
    s_, x, W, H = how
    f = Path(picture).with_name(f"{Path(picture).stem}__c{W}x{H}_{x}_{int(s_ * 1000)}.png")
    if not f.exists():
        im = Image.open(picture).convert("RGBA")
        im = im.resize((max(1, round(im.width * s_)), H), Image.LANCZOS)
        c = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        c.paste(im, (x, 0))
        c.save(f)
    return str(f)


def seen_front(cam: dict, p: dict) -> bool:
    """Whether the camera sees this person's front (cutout_bpy.side_seen's test)."""
    import math

    fx, fy = float(p.get("gx") or 0), float(p.get("gy") or 0)
    n = math.hypot(fx, fy)
    if n < 1e-6:
        return True
    cx, cy = float(cam["x"]) - float(p["x"]), float(cam["y"]) - float(p["y"])
    return (fx * cx + fy * cy) / n / (math.hypot(cx, cy) or 1) > .45


def turn_to(cam: dict, me: dict, them: dict) -> str:
    """Which way `me` turns their head to look at `them`, as the camera sees it: 'left', 'right' or 'front' (nearly in
    line)."""
    dx, dy = float(cam["dir"][0]), float(cam["dir"][1])
    rx, ry = dy, -dx   # the camera's right on the ground

    def x(p):
        vx, vy = float(p["x"]) - float(cam["x"]), float(p["y"]) - float(cam["y"])
        return (vx * rx + vy * ry) / max(.3, vx * dx + vy * dy)
    d = x(them) - x(me)
    return "front" if abs(d) < .06 else "right" if d > 0 else "left"


def states(beats: list[dict], frames: int, me: dict, people: list[dict], cam: dict, speaking: list[bool] | None = None) -> tuple[list[str], list[str]]:
    """Each frame's pose and head state ('<front|left|right>_<face>') of one person from their beats (poses.beats_of):
    a beat holds from its `at` to the next; looking at someone turns the head their way - but a speaker, while their
    mouth moves, faces front (the drawn mouths are front ones)."""
    by = {p["who"]: p for p in people}
    pose, head = [], []
    k = 0
    for f in range(frames):
        while k + 1 < len(beats) and f >= beats[k + 1]["at"] * frames:
            k += 1
        b = beats[k]
        them = by.get(b.get("look") or "") or next((p for w, p in by.items() if (b.get("look") or "~").startswith(w) or w.startswith(b.get("look") or "~")), None)
        turn = turn_to(cam, me, them) if them and them["who"] != me["who"] else "front"
        if speaking and f < len(speaking) and speaking[f]:
            turn = "front"
        pose.append(b["pose"])
        head.append(f"{turn}_{b.get('face') or 'neutral'}")
    return pose, head
