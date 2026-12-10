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
