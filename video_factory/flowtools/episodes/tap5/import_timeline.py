"""Tập 5 (project 47) onto the app's timeline, exactly as it was cut by assemble_tap5.py + finish_tap5.py: the same
pieces in the same order, H3 parts with their gains and the Flow sound they were drawn to, the narration Flow read
itself muted, the music and the telephone rings. After this the episode is exported from the app, not from here.

    VF_DATA_DIR=D:/VideoFactory/data python import_timeline.py      (an existing timeline.json is moved aside first)
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
sys.path.insert(0, str(HERE))
os.environ.setdefault("VF_DATA_DIR", "D:/VideoFactory/data")

import assemble_tap5 as A   # noqa: E402
from app import timeline as T   # noqa: E402

VID = 47
L = A.L


def keep(f: Path, vid: int) -> str:
    """A file in a temporary folder (the session scratchpad) is copied into the timeline's own folder first."""
    f = Path(f)
    if "Temp" in f.parts:
        d = T.work(vid) / "kept"
        d.mkdir(exist_ok=True)
        dst = d / f.name
        if not dst.exists():
            shutil.copyfile(f, dst)
        return str(dst)
    return str(f)


def main() -> None:
    old = T._file(VID)
    if old.exists():
        old.replace(old.with_name(f"timeline.before_import_{time.strftime('%Y%m%d_%H%M%S')}.json"))
    base = T.build(VID, L)
    by_id = {s["id"]: s for s in base["shots"]}
    sb = T.storyboard(VID)
    clips = {c["clip"]: c for c in json.loads((L / "clips.json").read_text(encoding="utf-8"))}
    stills = {s["still"]: s for s in json.loads((L / "stills.json").read_text(encoding="utf-8"))}
    shots = []
    for p in A.pieces():
        s = by_id.get(p["id"]) or T._shot(p["id"], [p["scene"]], sb, VID)
        c, st = clips.get(p["id"]), stills.get(p["id"])
        if c:
            s["lines"] = [{"scene": l.get("scene"), "at": float(l["at"]), "dur": float(l["seconds"]), "text": l["text"], "who": l["who"],
                           "narr": l["who"] == "narrator", "wav": l.get("wav") or ""} for l in c["lines"]]
        elif st:
            s["lines"] = [{"scene": st["scene"], "at": 0.0, "dur": float(st["seconds"]), "text": st["text"], "who": "narrator", "narr": True, "wav": st["wav"]}]
        parts = []
        for part in p["parts"]:
            if "image" in part:
                parts.append({"image": keep(part["image"], VID), "dur": float(part["dur"])})
            else:
                q = {"file": str(part["file"]), "dur": float(part["dur"]), "gain": float(part.get("gain", 1.0))}
                if part.get("asrc"):
                    q.update(asrc=str(part["asrc"]), ass=float(part.get("ass") or 0))
                parts.append(q)
        s["dur"] = round(sum(x["dur"] for x in parts), 4)
        if p["kind"] == "still" and len(parts) == 1:
            s["picture"] = {"cur": 0, "versions": [T._version(parts[0]["image"], "flow")]}
            s["clip"] = {"cur": -1, "versions": [], "stale": False}
            s["sound"] = {"own": False, "gain": 1.0, "mute": []}
        else:
            made = {"flow": "flow", "h3": "h3", "h3v2": "h3", "still": "pictures"}[p["kind"]]
            v = T._version(parts[0].get("file") or parts[0].get("image"), made)
            if len(parts) > 1 or p["kind"] != "flow" or parts[0].get("gain", 1.0) != 1.0 or parts[0].get("asrc"):
                v["parts"] = parts
            s["clip"] = {"cur": 0, "versions": [v], "stale": False}
            s["sound"] = {"own": p["kind"] != "still", "gain": 1.0, "mute": []}
            r = A.SCAN.get(p["id"])
            if p["kind"] == "flow" and r and r.get("max_share", 0) >= A.ECHO:
                s["sound"]["mute"] = [[round(max(0.0, h["a"] - 0.15), 3), round(h["b"] + 0.15, 3)] for h in r["heard"]]
            # the H3 picture drawn for it, when there is one, as the shot's picture (the clip was filmed from it)
            pics = [L / "h3v2" / f"{j['id']}.ok.png" for j in A.H3V2 if j["clip"] == p["id"]]
            pics = [f for f in pics if f.exists()]
            if pics and not s["picture"]["versions"]:
                s["picture"] = {"cur": 0, "versions": [T._version(f, "h3") for f in pics]}
        s["ok"] = {"picture": "ok" if T.current(s, "picture") else "", "clip": "ok" if T.current(s, "clip") else ""}   # the owner approved the cut (2026-12-13)
        shots.append(s)
    base["shots"] = shots
    base["music"] = {"file": str(L / "final" / "music.wav"), "level": A.__dict__.get("MUSIC_LEVEL", 0.16), "duck": 0.45}
    base["sfx"] = [{"at": 0.0, "file": str(L / "final" / "rings.wav"), "gain": 1.0}]   # the telephone rings, made by finish_tap5.py
    meta = Path(__file__).with_name("old_tap5_meta.json")
    if meta.exists():
        m = json.loads(meta.read_text(encoding="utf-8"))
        base["publish"].update(title=m.get("title") or base["publish"]["title"], description=m.get("description") or "", tags=m.get("tags") or [])
    base["publish"]["youtube_id"] = "DPpkdc3FrQE"
    # the finish is the channel's (T.channel_finish): badge on, subtitles burned in. The first Tập 5 upload (2026-12-13)
    # went out without either because assemble/finish_tap5.py never put them on; the owner caught it.
    T.save(VID, base)
    total = T.layout(base)
    print(len(shots), "cảnh,", round(total, 2), "giây ->", T._file(VID))


if __name__ == "__main__":
    main()
