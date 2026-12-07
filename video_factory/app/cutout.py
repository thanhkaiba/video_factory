"""A character's reference picture cut out of its backdrop and set on plain grey. The image model paints things behind
a "plain studio background" (a rice field, shutters, a wall with windows), and every scene drawn from the sheet copies
them with the person. Uses rembg (a matting model on the CPU, a few seconds a picture) when the machine has it:
`pip install "rembg[cpu]"`; without it the picture is left as drawn."""
from __future__ import annotations

from pathlib import Path

GREY = (226, 226, 226)
MODEL = "isnet-anime"   # drawn characters (the channel's pictures are 2D film stills)
_session = None


def available() -> bool:
    try:
        import rembg  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def _cut(im):
    """The picture as RGBA, the backdrop transparent."""
    global _session
    import rembg

    if _session is None:
        _session = rembg.new_session(MODEL)
    return rembg.remove(im, session=_session, post_process_mask=True)


def plain(path: Path, log=None) -> bool:
    """Cut the person out of `path` and save them on plain grey, in place. False (the file untouched) when the machine
    has no cutter, or the cut found almost nothing or nearly the whole picture (it failed: better the drawn backdrop
    than half a person)."""
    from PIL import Image

    path = Path(path)
    try:
        im = Image.open(path).convert("RGB")
        cut = _cut(im).convert("RGBA")
    except Exception as e:  # noqa: BLE001 - no rembg, no model, a broken file: the sheet stays as drawn
        if log:
            log(f"Chưa cắt được nền ảnh mẫu ({str(e)[:120]}); giữ ảnh như đã vẽ.")
        return False
    alpha = cut.getchannel("A")
    part = sum(alpha.histogram()[128:]) / float(im.width * im.height)
    if not .03 <= part <= .9:
        return False
    out = Image.new("RGB", im.size, GREY)
    out.paste(cut, (0, 0), alpha)
    out.save(path, **({"quality": 92} if path.suffix.lower() in (".jpg", ".jpeg") else {}))
    return True
