"""Draw a clip's crowd into its place picture (the owner's way, 2026-12-11): Flow's video model takes only 2 Characters,
so everyone else in the clip is painted into the place first, from their own Flow Character, with Nano Banana's free
Edit; the clip then refers to this picture as its place and adds its 2 Characters.

    ..\\dreamina_web\\venv\\Scripts\\python.exe crowd_plates.py <flow out dir> clip003 [clip001 ...] [--url <Flow project>]

The Flow project is --url, else <out>/flow_project.txt (one line: the project's link): never one episode's link.

Reads <out>/crowd/<clip>.json (app.flow_pack writes it), writes <out>/crowd/<clip>.png. Uploading the picture under
its name and listing the clip in crowd/approved.json come after a look at the picture.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

import edit_image



NIGHT = ("Turn the whole picture into night: a black-blue night sky, the ground and buildings dark, the only light what "
         "the place itself has to give light, lighting the people's faces softly.")


def words(spec: dict) -> str:
    people = spec["people"]
    add = "; ".join(f"@{p['char']} ({p['name']})" + (f", {p['where']}" if p["where"] else "") for p in people)
    out = (f"Add exactly these {len(people)} {'person' if len(people) == 1 else 'people'} into this picture of the "
           f"place, and nobody else: {add}. Each one looks exactly like their reference: the same face, hair, age, "
           "clothes and body, drawn in the same hand-drawn style as their reference, at the right size for where they "
           "stand, their feet on the ground. Keep the place exactly as it is: the same buildings, trees, things, "
           "light, camera angle and painting.")
    if spec.get("leave_out"):
        out += (" Do not draw " + " or ".join(spec["leave_out"]) + ": they are added later, so leave the space "
                "where they would stand open.")
        if not any("close to the camera" in (p["where"] or "") for p in people):   # s160: an over-shoulder person stays near
            clear = [f"the {w}" for w in spec.get("keep_clear") or []]   # flow_pack: the plan's props and dividers
            out += (" Keep everyone added here smaller, in the middle distance or the background, away from "
                    + ", ".join(clear + ["the front of the picture"]) + ": those places are for the people added later.")
    if "night" in (spec.get("light") or ""):   # s162: a plate painted on the daytime place opened the clip in daylight
        out += " " + NIGHT
    elif re.search(r"\b(dusk|evening)\b", spec.get("light") or ""):
        out += " Make it dusk: the sky dimming to grey-blue, low warm light, long soft shadows."
    return out + " No text."


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    out = Path(argv[0])
    url = argv[argv.index("--url") + 1] if "--url" in argv else \
        (out / "flow_project.txt").read_text(encoding="utf-8").strip() if (out / "flow_project.txt").exists() else ""
    if not url:
        print("Thiếu link dự án Flow: --url <link> hoặc <out>/flow_project.txt")
        return 2
    clips = [a for i, a in enumerate(argv[1:], 1) if a != "--url" and argv[i - 1] != "--url"]
    bad = []
    for clip in clips:
        spec = json.loads((out / "crowd" / f"{clip}.json").read_text(encoding="utf-8"))
        src = out / "crowd" / f"src_{clip}.png"   # uploaded as fix_src_<clip>.png: one source per clip
        shutil.copyfile(spec["plate"], src)
        w = words(spec)
        print(f"== {clip}: {w}")
        rc = edit_image.main([url, str(src), w, "--out", str(out / "crowd" / f"{clip}.png")])
        if rc:   # one plate failing leaves the others to draw; its clip keeps the plain place picture
            print(f"LỖI ở {clip}")
            bad.append(clip)
    print("XONG; lỗi:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
