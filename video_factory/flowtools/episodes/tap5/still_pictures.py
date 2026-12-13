"""Draw the director's still scenes (owner, 2026-12-11: a scene where nothing has to happen is one picture) with
Nano Banana's free Edit on the place's picture: the storyboard's own picture words, every person it places there from
their Flow Character, at their spot and pose.

    ..\\dreamina_web\\venv\\Scripts\\python.exe still_pictures.py <flow out dir> [s013 s024 ...]   (none: every still not drawn)

Reads <out>/stills.json (app.flow_pack writes it), writes <out>/stills/<sNNN>.png.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

import edit_image

STYLE = "D:/VideoFactory/flow_tap5/fixed/tvl_looking_south.png"   # the painting style for a place with no picture
URL = "https://flow.google.com/project/bf13e4ef-ba82-4842-b789-8ff433a95364"


def words(st: dict) -> str:
    people = st["people"]
    if st["plate"]:
        out = f"Show this same place as this picture, 16:9: {st['picture'].strip()}"
    else:   # a place the story has no picture of: a new picture, only the painting style taken from this one
        out = (f"Paint a NEW 16:9 picture of a different place, in exactly the same hand-drawn painting style, colours "
               f"and line work as this picture (do not keep this picture's place): {st['picture'].strip()}")
    if people:
        put = "; ".join(f"@{p['char']} ({p['name']})" + (f", {p['where']}" if p["where"] else "") for p in people)
        out += (f" Exactly {len(people)} {'person' if len(people) == 1 else 'people'} in it, nobody else: {put}. Each "
                "one looks exactly like their reference: the same face, hair, age, clothes and body, in the same "
                "hand-drawn style, their mouths closed.")
    elif re.search(r"\b(hand|hands|finger|fingers)\b", st["picture"], re.I):   # an insert: only the hands
        out += " Only the hands described are seen, coming in from the edge of the picture; no face in it."
    else:
        out += " No people in it."
    keep = (" Keep the place's buildings, trees, things, light and painting exactly as in this picture; every thing "
            "appears once." if st["plate"] else " Every thing appears once.")
    # the same ground rules the clips carry (app.dreamina_pack.FAULTS): the stills drew flooded paddies without them
    ground = (" Winter dry season: any field seen is flat dry rice stubble, no river, pond, canal, flooded paddy or "
              "standing water anywhere; dirt roads unpaved; only one telephone, always black.")
    return out + keep + ground + " No text."


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    out = Path(argv[0])
    lst = Path(argv[argv.index("--list") + 1]) if "--list" in argv else out / "stills.json"   # another list: H3 first frames
    todo = json.loads(lst.read_text(encoding="utf-8"))
    want = {a for i, a in enumerate(argv[1:], 1) if not a.startswith("--") and argv[i - 1] != "--list"}
    (out / "stills").mkdir(exist_ok=True)
    bad = []
    for st in todo:
        dst = out / "stills" / f"{st['still']}.png"
        if (want and st["still"] not in want) or (not want and dst.exists()):
            continue
        src = out / "stills" / f"src_{st['still']}.png"
        shutil.copyfile(st["plate"] or STYLE, src)
        w = words(st)
        print(f"== {st['still']}: {w}")
        if edit_image.main([URL, str(src), w, "--out", str(dst)]):
            print(f"LỖI ở {st['still']}")
            bad.append(st["still"])
    print("XONG; lỗi:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
