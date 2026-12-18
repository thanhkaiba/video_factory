"""People drawn at the wrong size against each other, and more people than the scene has, found in the picture by
code (no AI call).

#129 (Wattenbüll, 2026-12-18): 17 of 270 pictures had a scale fault, among them two people side by side with one of
them tiny (scene 227: Antje and Jonas small beside Hilde). The words cannot stop that alone, so the finished picture is
measured: the faces of the people the scene's spec puts at the SAME depth are found (YuNet, a 230 KB face detector,
ONNX on the CPU, MIT licence) and their heights compared. One face more than RATIO times as tall as another at the same
distance is a scale fault, reported like any other picture fault: the picture is drawn again once.

The same faces are counted: more clear faces than the spec has people is someone drawn twice or a stranger drawn in
(#129: 4 pictures with a person twice, more with extra people - scene 236, five faces for a talk of two; on the 132
empty place pictures of that channel the detector found no face, on its ~100 face close-ups it found a second face only
where the picture really had one).

Nothing is judged when it cannot be judged surely: no detector on this machine, fewer faces found than the spec's
people show, people whose sides do not tell them apart.
"""
from __future__ import annotations

import threading
import urllib.request
from pathlib import Path

from . import config

URL = "https://huggingface.co/opencv/face_detection_yunet/resolve/main/face_detection_yunet_2023mar.onnx"
SIDE = 640      # the model's fixed input
RATIO = 1.6     # a face this many times taller than another at the same depth: a fault
SCORE = 0.6     # a face is one the detector is this sure of
CLEAR = 0.8     # ... and counted as a person too many only when it is this sure
SMALL = 0.05    # ... and at least this part of the picture's height (a face in a photo on the wall is smaller)
_session = None
_failed = False
_lock = threading.Lock()


def model_path() -> Path:
    return config.DATA / "models" / "face" / "yunet_2023mar.onnx"


def _sess():
    """The detector, loaded once (downloaded once, 230 KB); None when this machine cannot run it."""
    global _session, _failed
    with _lock:
        if _session is not None or _failed:
            return _session
        try:
            import onnxruntime as ort

            dst = model_path()
            if not dst.is_file():
                dst.parent.mkdir(parents=True, exist_ok=True)
                part = dst.with_suffix(".part")
                with urllib.request.urlopen(URL, timeout=60) as r:
                    part.write_bytes(r.read())
                if part.stat().st_size < 100_000:
                    raise OSError("the model came back too small")
                part.replace(dst)
            _session = ort.InferenceSession(str(dst), providers=["CPUExecutionProvider"])
        except Exception:  # noqa: BLE001 - no onnxruntime, no network: the pictures are not measured
            _failed = True
    return _session


def available() -> bool:
    return _sess() is not None


def _run(sess, im) -> list[tuple[float, float, float, float, float]]:
    """Faces of one PIL picture: (left, top, width, height, score) in its own pixels."""
    import numpy as np
    from PIL import Image

    w, h = im.size
    s = SIDE / max(w, h)
    nw, nh = max(1, round(w * s)), max(1, round(h * s))
    canvas = np.zeros((SIDE, SIDE, 3), dtype=np.float32)
    canvas[:nh, :nw] = np.asarray(im.convert("RGB").resize((nw, nh), Image.BILINEAR), dtype=np.float32)[:, :, ::-1]   # BGR, 0-255
    out = dict(zip([o.name for o in sess.get_outputs()], sess.run(None, {sess.get_inputs()[0].name: canvas.transpose(2, 0, 1)[None]})))
    got = []
    for stride in (8, 16, 32):
        cols = SIDE // stride
        score = np.sqrt(np.clip(out[f"cls_{stride}"][0, :, 0], 0, 1) * np.clip(out[f"obj_{stride}"][0, :, 0], 0, 1))
        box = out[f"bbox_{stride}"][0]
        for k in np.nonzero(score >= SCORE)[0]:
            r, c = divmod(int(k), cols)
            cx, cy = (c + box[k, 0]) * stride, (r + box[k, 1]) * stride
            bw, bh = float(np.exp(box[k, 2])) * stride, float(np.exp(box[k, 3])) * stride
            got.append(((cx - bw / 2) / s, (cy - bh / 2) / s, bw / s, bh / s, float(score[k])))
    return got


def _iou(a, b) -> float:
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    return inter / (a[2] * a[3] + b[2] * b[3] - inter + 1e-9)


def faces(picture: Path) -> list[tuple[float, float, float, float, float]] | None:
    """The faces seen in a picture, largest first: (left, top, width, height, score) in pixels. None when the detector
    cannot run here. The whole picture is read, then its left and right halves enlarged (a far face is a few pixels of
    the whole)."""
    sess = _sess()
    if sess is None:
        return None
    from PIL import Image

    im = Image.open(picture).convert("RGB")
    w, h = im.size
    got = _run(sess, im)
    for left in (0, w - int(w * .6)):   # two overlapping halves
        got += [(x + left, y, bw, bh, sc) for x, y, bw, bh, sc in _run(sess, im.crop((left, 0, left + int(w * .6), h)))]
    keep: list = []
    for f in sorted(got, key=lambda f: -f[4]):
        if all(_iou(f, k) < .3 for k in keep):
            keep.append(f)
    return sorted(keep, key=lambda f: -f[3])


def groups(spec: dict) -> list[list[dict]]:
    """The spec's people whose faces show, grouped by depth: each group of two or more must come out at one scale.
    None for the views that size people by design (over the shoulder) or show no faces."""
    from . import scenespec

    return scenespec.same_depth(spec)


def judged(spec: dict) -> bool:
    """A spec whose picture shows people's faces: the views this module can say something about."""
    return spec.get("frame") in ("wide", "medium", "close", "over_shoulder") and any(p.get("who") for p in spec.get("people") or [])


def fault(spec: dict, picture: Path, found: list | None = None, height: int | None = None) -> str:
    """'' or the fault of a spec scene's picture that the faces show - a person too many, or people of one depth at
    different sizes - in words a painter can follow. `found`, `height`: the faces and the picture's height, when
    already known (tests)."""
    if not judged(spec):
        return ""
    people = [p for p in spec.get("people") or [] if p.get("who")]
    got = faces(picture) if found is None else found
    if not got:
        return ""
    if height is None:
        from PIL import Image

        with Image.open(picture) as im:
            height = im.size[1]
    clear = [f for f in got if f[4] >= CLEAR and f[3] >= SMALL * height]
    if len(clear) > len(people):
        names = " and ".join(p["who"] for p in people)
        return (f"{len(clear)} faces are in the picture for {len(people)} {'people' if len(people) > 1 else 'person'}: someone is drawn "
                f"twice or a stranger is drawn in. Draw only {names}, each once.")
    same = groups(spec)
    if not same:
        return ""
    shown = [p for p in people if p.get("facing") != "away"]
    if len(got) != len(shown):   # someone not found, or a faint face more: sizes cannot be told surely
        return ""
    order = {"left": 0, "center": 1, "right": 2}
    if len(same) == 1 and len(same[0]) == len(shown):
        tall = {p["who"]: f[3] for p, f in zip(shown, got)}   # everyone at one depth: who is who does not matter
        names = sorted(tall, key=lambda n: -tall[n])
        big, small = tall[names[0]], tall[names[-1]]
        if small > 0 and big / small > RATIO:
            return (f"The people are at the same distance from the camera but drawn at different sizes (one head {big / small:.1f} "
                    f"times the other's): draw {' and '.join(p['who'] for p in shown)} at one scale, their heads the same size.")
        return ""
    sides = [order.get(p.get("side"), 1) for p in shown]
    if len(set(sides)) != len(sides):   # two on one side at different depths: which face is whose is a guess
        return ""
    by_x = sorted(got, key=lambda f: f[0] + f[2] / 2)
    tall = {p["who"]: f[3] for p, f in zip(sorted(shown, key=lambda p: order.get(p.get("side"), 1)), by_x)}
    for g in same:
        hs = sorted(((tall[p["who"]], p["who"]) for p in g), reverse=True)
        if hs[-1][0] > 0 and hs[0][0] / hs[-1][0] > RATIO:
            return (f"{hs[0][1]} and {hs[-1][1]} are at the same distance from the camera but {hs[0][1]}'s head is drawn "
                    f"{hs[0][0] / hs[-1][0]:.1f} times as big: draw them at one scale, their heads the same size.")
    return ""
