"""Redraw character pictures in the drawing style of one standard picture (owner 2026-12-11: Bà Sửu, Hạnh for the young).
    restyle_sheets.py <assets.json> <out dir> id[:young][:shape] ...
young: Hạnh's picture is the second style reference; shape: the body's proportions are redrawn too."""
import json, os, shutil, sys
from pathlib import Path
import edit_image

URL = "https://flow.google.com/project/bf13e4ef-ba82-4842-b789-8ff433a95364"
SUU = "D:/VideoFactory/data/cast/1/ba_suu_body.jpg"
HANH = "D:/VideoFactory/data/cast/1/hanh_body.jpg"


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    items = {it["id"]: it for it in json.loads(Path(argv[0]).read_text(encoding="utf-8"))["items"]}
    out = Path(argv[1]); out.mkdir(exist_ok=True)
    bad = []
    for arg in argv[2:]:
        cid, *flags = arg.split(":")
        it = items[cid]
        src = out / f"src_{cid}{Path(it['image']).suffix}"
        shutil.copyfile(it["image"], src)
        refs = ["--ref", SUU] + (["--ref", HANH] if "young" in flags else [])
        style = "the first reference picture" + (" (and, for a young face, the second)" if "young" in flags else "")
        words = (f"Redraw this same person in exactly the drawing style of {style}: 2D hand-drawn animation, clean closed "
                 "dark-brown outlines of even weight, flat colours with cel shading in one or two soft shadow tones, a "
                 "face drawn with few clean lines (age shown in two to four lines, no skin texture, no painterly or 3D "
                 "rendering, no photographic lighting). Keep who this person is: the same face, age, hair, expression, "
                 "clothes, colours, wear and dirt, accessories and footwear. Full body, standing straight, facing the "
                 "camera, arms down, the same framing and plain light grey background as the reference pictures.")
        if "shape" in flags:
            words += (" Give the body natural adult proportions: a normal-size head about one seventh of the body's "
                      "height, legs and torso in proportion, not a big-headed or childlike figure.")
        words += f" Description of this person: {it.get('description', '')[:700]}"
        print(f"== {cid}", flush=True)
        if edit_image.main([URL, str(src), words, "--out", str(out / f"{cid}.png")] + refs):
            bad.append(cid)
    print("XONG; lỗi:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
