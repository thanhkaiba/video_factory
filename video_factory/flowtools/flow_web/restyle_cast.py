"""Redraw every character of a channel in one drawing style on Google Flow (owner, 2026-12-13: "vẽ lại các nhân vật theo
1 style chuẩn ... trên flow"): Bà Sửu's picture is the standard, Hạnh's the second one for a young face (owner,
2026-12-11). Free Edit (edit_image.py stops at any price but 0 credits); no Claude anywhere.

    ..\\dreamina_web\\venv\\Scripts\\python.exe restyle_cast.py <cast dir> <out dir> <flow project url> [name ...]

<cast dir> holds cast.json, extras.json (the villager pool) and <slug>_body.jpg pictures. A person with a picture is
redrawn from it (who they are kept); one without (new in this episode) is painted new from their look. Writes
<out>/<slug>.png and <out>/board.jpg; a picture already there is kept (run again to go on).
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

import edit_image

STANDARD = "ba_suu"
YOUNG = "hanh"
STYLE = ("2D hand-drawn animation, clean closed dark-brown outlines of even weight, flat colours with cel shading in one "
         "or two soft shadow tones, a face drawn with few clean lines (age shown in two to four lines, no skin texture, no "
         "painterly or 3D rendering, no photographic lighting)")
POSE = ("Full body, standing straight, facing the camera, arms down, the whole figure from the top of the head to the "
        "feet in frame, plain light grey background, nothing else in the picture.")
SHAPE = (" Give the body natural adult proportions: a normal-size head about one seventh of the body's height, legs and "
         "torso in proportion, not a big-headed or childlike figure.")


def slug(name: str) -> str:
    s = unicodedata.normalize("NFD", name.replace("Đ", "D").replace("đ", "d"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def age(look: str) -> int:
    m = re.search(r"(\d{1,2})[- ]year[- ]old", look or "")
    return int(m.group(1)) if m else 50


def people(cast_dir: Path) -> list[dict]:
    out = []
    for c in json.loads((cast_dir / "cast.json").read_text(encoding="utf-8")):
        out.append({"name": c["name"], "look": c.get("look") or ""})
    ex = cast_dir / "extras.json"
    if ex.exists():
        for c in json.loads(ex.read_text(encoding="utf-8")):
            out.append({"name": c["name"], "look": c.get("look") or "", "pool": True})
    return out


def words_for(p: dict, has_picture: bool) -> str:
    # no picture of another person goes with the words: given Bà Sửu's picture as the style, Flow drew Bà Sửu herself
    # for every older person (Cường, Ông Khoát, Bà Nhung, Bà Mận, Bác lái đò - 2026-12-13); the style is said in words
    if has_picture:
        w = (f"Redraw the person in this picture as a {STYLE}. It is the SAME person: keep their sex, face, age, body, "
             "hair, expression, clothes, colours, wear and dirt, accessories and footwear exactly. " + POSE)
    else:
        w = (f"Paint a NEW person, not the one in this picture, drawn as a {STYLE}. " + POSE)
    w += SHAPE   # every one: Người làng 6 came with too big a head (owner, 2026-12-11)
    return w + f" This person: {p['look'][:900]}"


def board(out: Path, names: list[str]) -> None:
    from PIL import Image, ImageDraw, ImageFont

    files = [(n, out / f"{slug(n)}.png") for n in names if (out / f"{slug(n)}.png").exists()]
    if not files:
        return
    W, H, cols = 260, 380, 6
    rows = (len(files) + cols - 1) // cols
    sheet = Image.new("RGB", (W * cols, (H + 30) * rows), "white")
    d = ImageDraw.Draw(sheet)
    try:   # a font with Vietnamese letters (the default drew "Bà Sửu" as boxes)
        font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 18)
    except OSError:
        font = None
    for k, (n, f) in enumerate(files):
        im = Image.open(f).convert("RGB")
        im.thumbnail((W - 10, H - 10))
        x, y = (k % cols) * W, (k // cols) * (H + 30)
        sheet.paste(im, (x + (W - im.width) // 2, y + 5))
        d.text((x + 8, y + H + 4), n, fill="black", font=font)
    sheet.save(out / "board.jpg", quality=90)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    cast_dir, out, url = Path(argv[0]), Path(argv[1]), argv[2]
    only = set(argv[3:])
    out.mkdir(parents=True, exist_ok=True)
    std, young = cast_dir / f"{STANDARD}_body.jpg", cast_dir / f"{YOUNG}_body.jpg"
    todo = [p for p in people(cast_dir) if (not only or p["name"] in only)]
    bad, done = [], []
    for p in todo:
        s = slug(p["name"])
        src = cast_dir / f"{s}_body.jpg"
        if s in (STANDARD, YOUNG):   # the standards themselves stay as they are
            (out / f"{s}.png").write_bytes(src.read_bytes()) if src.exists() and not (out / f"{s}.png").exists() else None
            done.append(p["name"])
            continue
        if (out / f"{s}.png").exists():
            done.append(p["name"])
            continue
        if not src.exists() and not p["look"]:
            continue   # a name with neither picture nor look (an old channel's): nothing to draw from
        if not src.exists() and p["name"] not in only and not p.get("new"):
            # a cast name without a picture: drawn only when asked by name (the episode's new people)
            continue
        print(f"== {p['name']}", flush=True)
        refs: list[str] = []   # (no other person's picture: see words_for)
        base = src if src.exists() else std   # a new person: the standard's picture gives the style, the words who
        if edit_image.main([url, str(base), words_for(p, src.exists()), "--out", str(out / f"{s}.png")] + refs):
            bad.append(p["name"])
        else:
            done.append(p["name"])
    try:
        board(out, done)
    except ImportError:   # (this venv has no Pillow: the board is made by the app's python)
        pass
    print("XONG:", len(done), "ảnh; lỗi:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
