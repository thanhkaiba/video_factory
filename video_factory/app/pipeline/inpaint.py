"""Object eraser: LaMa (ONNX, on the CPU) fills a masked part of a picture with what would be behind it.

The public LaMa export takes a fixed 512x512 input, so a whole 1344x768 picture squeezed into it would come back
soft everywhere. Each blob of the mask is erased in a crop around it instead (the blob plus about its own size of
context), scaled to 512 and back, and only the masked pixels are pasted in, feathered so no seam shows. Pixels
outside the grown mask stay byte-identical to the source, so an erase never touches the rest of an approved picture.
"""
from __future__ import annotations

import shutil
import threading
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from .. import config

URL = "https://huggingface.co/Carve/LaMa-ONNX/resolve/main/lama_fp32.onnx"
SIZE = 512                    # the export's fixed input: "image" 1x3x512x512 in 0..1, "mask" 1x1x512x512 in {0,1}
CORE = 3                      # px always replaced around the mask: an object's soft edge and halo go with it
FEATHER = 3                   # gaussian radius of the paste edge
GROW = CORE + 3 * FEATHER     # px the mask is grown for LaMa; nothing beyond this changes
CELL, JOIN = 8, 4             # coarse grid for splitting blobs; blobs closer than JOIN cells are erased together
_session = None
_lock = threading.Lock()


def model_path() -> Path:
    return config.DATA / "models" / "lama" / "lama_fp32.onnx"


def ready() -> bool:
    return model_path().is_file()


def fetch(log=print) -> Path:
    """Download the model (~208 MB) once. It goes to a .part file first so a broken download never looks finished."""
    dst = model_path()
    if dst.is_file():
        return dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    part = dst.with_suffix(".part")
    log(f"Đang tải mô hình xoá vật thể LaMa ({URL}) ...")
    try:
        with urllib.request.urlopen(URL, timeout=60) as r, open(part, "wb") as f:
            total, done, shown = int(r.headers.get("Content-Length") or 0), 0, -1
            while chunk := r.read(1 << 20):
                f.write(chunk)
                done += len(chunk)
                if total and done * 10 // total != shown:
                    shown = done * 10 // total
                    log(f"  {shown * 10}%")
        if total and done != total:
            raise OSError(f"chỉ nhận được {done}/{total} byte")
        part.replace(dst)
    except Exception as e:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"Không tải được mô hình xoá vật thể LaMa: {e}") from e
    return dst


def _sess():
    global _session
    with _lock:  # the app is threaded: two first erases must not load 200 MB twice
        if _session is None:
            import onnxruntime as ort
            _session = ort.InferenceSession(str(fetch()), providers=["CPUExecutionProvider"])
    return _session


def _load_mask(path: Path, size: tuple[int, int]) -> np.ndarray:
    """True = remove. A painted cut-out keeps its strokes in alpha; an opaque mask keeps them in the brightness."""
    m = Image.open(path)
    if m.mode in ("RGBA", "LA", "PA") or "transparency" in m.info:
        m = m.convert("RGBA")
        a = m.getchannel("A")
        lo, hi = a.getextrema()
        m = a if lo < 128 <= hi else m.convert("L")
    else:
        m = m.convert("L")
    if m.size != size:
        m = m.resize(size, Image.NEAREST)
    return np.asarray(m) > 127


def _grow(m: np.ndarray, r: int) -> np.ndarray:
    """Square dilation by r px (separable max of shifted copies: numpy only, no scipy/opencv)."""
    out = m.copy()
    for s in range(1, r + 1):
        out[s:] |= m[:-s]
        out[:-s] |= m[s:]
    m, out = out, out.copy()
    for s in range(1, r + 1):
        out[:, s:] |= m[:, :-s]
        out[:, :-s] |= m[:, s:]
    return out


def _blobs(hard: np.ndarray) -> list[np.ndarray]:
    """Split the mask into separate regions, labelled on a coarse grid so a flood fill in Python stays cheap."""
    h, w = hard.shape
    gh, gw = -(-h // CELL), -(-w // CELL)
    pad = np.zeros((gh * CELL, gw * CELL), bool)
    pad[:h, :w] = hard
    grid = _grow(pad.reshape(gh, CELL, gw, CELL).any(axis=(1, 3)), JOIN)
    label, n = np.zeros(grid.shape, np.int32), 0
    for y, x in zip(*np.nonzero(grid)):
        if label[y, x]:
            continue
        n += 1
        label[y, x], stack = n, [(y, x)]
        while stack:
            cy, cx = stack.pop()
            for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                if 0 <= ny < gh and 0 <= nx < gw and grid[ny, nx] and not label[ny, nx]:
                    label[ny, nx] = n
                    stack.append((ny, nx))
    full = label.repeat(CELL, 0).repeat(CELL, 1)[:h, :w]
    return [hard & (full == i) for i in range(1, n + 1)]


def _erase_blob(img: np.ndarray, hard: np.ndarray) -> None:
    """Inpaint one blob in place: a crop with about the blob's own size of context on each side, through LaMa at 512."""
    H, W = hard.shape
    ys, xs = np.nonzero(hard)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    side = max(y1 - y0, x1 - x0) + 2 * GROW
    side += 2 * max(64, side // 2)  # square where the picture allows: LaMa sees the context undistorted
    cw, ch = min(W, side), min(H, side)
    cx0 = int(np.clip((x0 + x1) // 2 - cw // 2, 0, W - cw))
    cy0 = int(np.clip((y0 + y1) // 2 - ch // 2, 0, H - ch))
    box = (slice(cy0, cy0 + ch), slice(cx0, cx0 + cw))
    crop, m = img[box], hard[box]
    paste = _grow(m, GROW)
    x = np.asarray(Image.fromarray(crop).resize((SIZE, SIZE), Image.BICUBIC), np.float32).transpose(2, 0, 1)[None] / 255
    mk = np.asarray(Image.fromarray(paste.astype(np.uint8) * 255).resize((SIZE, SIZE), Image.BILINEAR)) > 0
    out = _sess().run(None, {"image": x, "mask": mk.astype(np.float32)[None, None]})[0][0]  # 0..255
    out = Image.fromarray(np.clip(out.transpose(1, 2, 0), 0, 255).round().astype(np.uint8)).resize((cw, ch), Image.BICUBIC)
    soft = Image.fromarray(_grow(m, CORE + FEATHER).astype(np.uint8) * 255).filter(ImageFilter.GaussianBlur(FEATHER))
    a = np.maximum(np.asarray(soft, np.float32) / 255, m)[..., None]
    mixed = (crop * (1 - a) + np.asarray(out, np.float32) * a).round().astype(np.uint8)
    crop[paste] = mixed[paste]  # only inside the grown mask: everything else stays the source's own bytes


def erase(src: Path, mask: Path, dst: Path) -> Path:
    """Remove what the mask covers (white/opaque = remove) and write the result to dst."""
    src, mask, dst = Path(src), Path(mask), Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    pic = Image.open(src).convert("RGB")
    hard = _load_mask(mask, pic.size)
    if not hard.any():
        if src.resolve() != dst.resolve():
            shutil.copyfile(src, dst)
        return dst
    img = np.array(pic)
    for blob in _blobs(hard):
        _erase_blob(img, blob)
    Image.fromarray(img).save(dst, quality=95)
    return dst
