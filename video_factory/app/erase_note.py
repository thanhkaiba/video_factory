"""An owner's note that only takes something out of a picture ("bỏ cái tháp ở xa", "xoá dải băng") is done by erasing it
from that picture: found by the AI, painted over by LaMa (app/pipeline/inpaint.py), every other pixel kept. Drawn
again from a reference, the picture model copies what the reference shows - the far second church tower stayed in
every redraw of the churchyard looking south, words or not (Wattenbüll, 2026-12-18) - and drawn from words alone it
loses the approved layout and look. A note that asks for anything else still draws the picture again."""
from __future__ import annotations

from pathlib import Path

SPLIT = {"type": "object", "properties": {
    "remove": {"type": "array", "items": {"type": "string"}},
    "other": {"type": "string"}}, "required": ["remove", "other"], "additionalProperties": False}
MOST = .6   # a box over more than this share of the picture is no "thing": the AI could not find it


def split(note: str) -> tuple[list[str], str]:
    """(the things the note wants taken out, in short English words; what else it asks for, '' when nothing). The
    note as it is, nothing to take out, when the AI cannot say."""
    from .pipeline import script

    try:
        got = script._ask(
            "You read an owner's correction of a picture. List each thing the owner wants TAKEN OUT of the picture, as a "
            "short English description that lets someone find it in the picture (e.g. 'the second church tower far off "
            "above the churchyard wall', 'the red-and-white police tape'). In 'other', in English, everything else the "
            "note asks to change or add; '' when the note only asks to take things out.",
            note, SPLIT, max_tokens=400)
    except Exception:  # noqa: BLE001 - no AI now: the note is drawn as before
        return [], note
    remove = [str(x).strip() for x in got.get("remove") or [] if str(x).strip()]
    return remove, str(got.get("other") or "").strip()


def erase(pic: Path, things: list[str], log=print) -> bool:
    """Take `things` out of `pic`, in place. False (the picture untouched) when the eraser is missing or none of them
    is found."""
    from PIL import Image, ImageDraw

    from . import sets
    from .pipeline import inpaint

    pic = Path(pic)
    if not (things and pic.exists()):
        return False
    try:
        inpaint.fetch(log)
    except Exception as e:  # noqa: BLE001 - no eraser: drawn again as before
        log(f"Chưa có bộ xoá vật ({e}).")
        return False
    im = Image.open(pic)
    w, h = im.size
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    found = []
    for t in things:
        box = sets._where(pic, [t], [0.0, 0.0, 1.0, 1.0])
        if not box or (box[2] - box[0]) * (box[3] - box[1]) > MOST:
            continue
        d.rectangle((int(box[0] * w) - 4, int(box[1] * h) - 4, int(box[2] * w) + 4, int(box[3] * h) + 4), fill=255)
        found.append(t)
    if not found:
        log(f"Không tìm thấy trong ảnh: {', '.join(things)}.")
        return False
    m = pic.with_name(pic.stem + ".erase_mask.png")
    mask.save(m)
    try:
        inpaint.erase(pic, m, pic)
    finally:
        m.unlink(missing_ok=True)
    log(f"Đã xoá khỏi ảnh {pic.name}: {', '.join(found)}.")
    return True


def apply(pic: Path, note: str, log=print) -> str | None:
    """Do the note by erasing when it only takes things out. Returns None when the picture was erased (nothing more to
    draw), else the note to draw it again with (what is left of it when part of it was an erase)."""
    remove, other = split(note)
    try:
        if remove and not other and erase(pic, remove, log):
            return None
    except Exception as e:  # noqa: BLE001 - an unreadable picture, the eraser failing: drawn again as before
        log(f"Chưa xoá được bằng bộ xoá vật ({str(e)[:120]}): vẽ lại theo góp ý.")
    return note
