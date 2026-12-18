"""A character's reference picture cut out of its backdrop and set on plain grey. The image model paints things behind
a "plain studio background" (a rice field, shutters, a wall with windows), and every scene drawn from the sheet copies
them with the person. Uses rembg (a matting model on the CPU, a few seconds a picture) when the machine has it:
`pip install "rembg[cpu]"`; without it the picture is left as drawn."""
from __future__ import annotations

from pathlib import Path

GREY = (226, 226, 226)
MODEL = "isnet-anime"   # drawn characters (the channel's pictures are 2D film stills)
OTHER = "isnet-general-use"   # tried when the first cut ate part of the person
_session = None
_sessions: dict = {}
ATE = .01   # this share of the picture cut away though far darker than the backdrop: the cut took part of the person


def available() -> bool:
    try:
        import rembg  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def _cut(im, model: str = MODEL):
    """The picture as RGBA, the backdrop transparent."""
    global _session
    import rembg

    if model not in _sessions:
        _sessions[model] = rembg.new_session(model)
    if model == MODEL:
        _session = _sessions[model]
    return rembg.remove(im, session=_sessions[model], post_process_mask=True)


def ate(im, alpha) -> float:
    """The share of the picture the cut took away though it is far darker than the backdrop (the light grey the sheets
    are drawn on, read in the top corners): part of the person cut away. Wattenbüll, 2026-12-18: Jonas's dark navy coat
    over one shoulder, and half his neck, went with the backdrop."""
    import numpy as np

    lum = np.asarray(im.convert("L"), dtype=np.int16)
    a = np.asarray(alpha, dtype=np.uint8)
    h, w = lum.shape
    gone = a < 128
    top = np.zeros_like(gone)
    top[: max(1, h // 6), : w // 5] = True
    top[: max(1, h // 6), w - w // 5:] = True
    back = lum[top & gone]
    if back.size < 50:   # no backdrop up there to measure against
        return 0.0
    dark = gone & (lum < np.median(back) - 70)
    return float(dark.sum()) / float(h * w)


def plain(path: Path, log=None) -> bool:
    """Cut the person out of `path` and save them on plain grey, in place. False (the file untouched) when the machine
    has no cutter, or the cut found almost nothing or nearly the whole picture (it failed: better the drawn backdrop
    than half a person)."""
    from PIL import Image

    path = Path(path)
    try:
        im = Image.open(path).convert("RGB")
    except Exception as e:  # noqa: BLE001 - a broken file: the sheet stays as drawn
        if log:
            log(f"Chưa cắt được nền ảnh mẫu ({str(e)[:120]}); giữ ảnh như đã vẽ.")
        return False
    for model in (MODEL, OTHER):
        try:
            cut = _cut(im, model).convert("RGBA")
        except Exception as e:  # noqa: BLE001 - no rembg, no model: the sheet stays as drawn
            if log:
                log(f"Chưa cắt được nền ảnh mẫu ({str(e)[:120]}); giữ ảnh như đã vẽ.")
            return False
        alpha = cut.getchannel("A")
        part = sum(alpha.histogram()[128:]) / float(im.width * im.height)
        if not .03 <= part <= .9:
            continue
        if ate(im, alpha) < ATE:
            break
        if log:
            log(f"Cắt nền ảnh mẫu {path.name} ({model}) lấy mất một phần người: thử cách cắt khác.")
    else:   # every cut took part of the person (or found nothing): better the drawn backdrop than half a person
        if log:
            log(f"Không cắt nền sạch được ảnh mẫu {path.name}: giữ ảnh như đã vẽ.")
        return False
    out = Image.new("RGB", im.size, GREY)
    out.paste(cut, (0, 0), alpha)
    out.save(path, **({"quality": 92} if path.suffix.lower() in (".jpg", ".jpeg") else {}))
    return True
