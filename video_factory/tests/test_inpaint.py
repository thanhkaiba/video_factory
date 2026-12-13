"""The object eraser (pipeline/inpaint.py): a masked object is gone, filled like its surroundings, and every pixel
outside the grown mask is the source's own. Needs the LaMa model; skips (prints SKIP) when it cannot be downloaded.
Run with VF_DATA_DIR pointing at a scratch folder so the model and outputs never land in the app's real data."""
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image

from app.pipeline import inpaint

W, H = 1344, 768
SQ = (400, 300, 520, 420)  # x0, y0, x1, y1 of the red "object"
SQ2 = (1100, 80, 1160, 140)  # a second, far-away object: erased as its own blob


def _picture() -> np.ndarray:
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    rng = np.random.default_rng(7)
    img = np.stack([60 + 80 * x / W, 90 + 60 * y / H, 110 + 20 * np.sin(x / 9) * np.cos(y / 11)], -1)
    img += rng.normal(0, 6, img.shape)  # texture, so a flat fill would not pass for free
    img = np.clip(img, 0, 255).astype(np.uint8)
    img[SQ[1]:SQ[3], SQ[0]:SQ[2]] = (230, 20, 20)
    img[SQ2[1]:SQ2[3], SQ2[0]:SQ2[2]] = (230, 20, 20)
    return img


def _mask(size=(W, H), boxes=(SQ, SQ2)) -> Image.Image:
    sx, sy = size[0] / W, size[1] / H
    m = np.zeros((size[1], size[0]), np.uint8)
    for x0, y0, x1, y1 in boxes:
        m[int(y0 * sy):int(np.ceil(y1 * sy)), int(x0 * sx):int(np.ceil(x1 * sx))] = 255
    return Image.fromarray(m)


def _model() -> bool:
    if not inpaint.ready():
        try:
            inpaint.fetch()
        except RuntimeError as e:
            print("SKIP (no model):", e)
            return False
    return True


def _check_erased(src: np.ndarray, out: np.ndarray) -> None:
    grown = inpaint._grow(np.asarray(_mask()) > 0, inpaint.GROW)
    assert np.array_equal(out[~grown], src[~grown]), "pixels outside the grown mask changed"
    for x0, y0, x1, y1 in (SQ, SQ2):
        inside = out[y0:y1, x0:x1].reshape(-1, 3).astype(float).mean(0)
        ring = np.zeros((H, W), bool)
        ring[max(0, y0 - 40):y1 + 40, max(0, x0 - 40):x1 + 40] = True
        ring &= ~grown
        around = src[ring].astype(float).mean(0)
        assert np.abs(inside - around).max() < 25, (inside, around)
        assert inside[0] - inside[1] < 60, f"still red: {inside}"


def test_erases_object_and_keeps_the_rest():
    if not _model():
        return
    d = Path(tempfile.mkdtemp())
    src = _picture()
    Image.fromarray(src).save(d / "src.png")
    _mask().save(d / "mask.png")
    t = time.time()
    inpaint.erase(d / "src.png", d / "mask.png", d / "out.png")
    print(f"  erase (2 blobs) took {time.time() - t:.2f} s")
    _check_erased(src, np.asarray(Image.open(d / "out.png").convert("RGB")))


def test_empty_mask_copies_unchanged():
    d = Path(tempfile.mkdtemp())
    Image.fromarray(_picture()).save(d / "src.png")
    _mask(boxes=()).save(d / "mask.png")
    inpaint.erase(d / "src.png", d / "mask.png", d / "out.png")
    assert (d / "out.png").read_bytes() == (d / "src.png").read_bytes()


def test_mask_of_another_size_is_resized():
    if not _model():
        return
    d = Path(tempfile.mkdtemp())
    src = _picture()
    Image.fromarray(src).save(d / "src.png")
    # half size, and RGBA with the strokes in alpha (opaque white on transparent)
    small = _mask(size=(W // 2, H // 2))
    Image.merge("RGBA", (small, small, small, small)).save(d / "mask.png")
    inpaint.erase(d / "src.png", d / "mask.png", d / "out.png")
    _check_erased(src, np.asarray(Image.open(d / "out.png").convert("RGB")))


def test_far_blobs_are_split():
    m = np.asarray(_mask()) > 0
    blobs = inpaint._blobs(m)
    assert len(blobs) == 2
    assert np.array_equal(blobs[0] | blobs[1], m)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            print(name)
            fn()
    print("OK")
