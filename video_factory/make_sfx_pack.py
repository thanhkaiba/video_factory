"""Build (or top up) sfx_pack/: the starter library of public-domain sounds shipped with the app.

  python make_sfx_pack.py            # add every cue of the list below that the pack does not have yet
  python make_sfx_pack.py --pause 4  # seconds between searches (the free libraries allow few requests)

For each cue the web libraries are searched (CC0 / public domain only), the AI sound editor picks the
recording that is that sound or rejects them all, and the chosen file is cut and levelled into sfx_pack/.
index.json lists every file with its source and licence. Run it again another day to fill what was skipped.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import config  # noqa: E402
from app.pipeline import sfx  # noqa: E402

EFFECTS = [
    "footsteps walking on wooden floor", "footsteps climbing wooden stairs", "footsteps on gravel path", "running footsteps on pavement",
    "knocking on wooden door", "door creaking open slowly", "door slam shut", "door lock key turning", "doorbell ring",
    "glass shattering on floor", "ceramic plate breaking", "phone ringing", "phone vibrating on table", "phone notification chime",
    "clock ticking", "heartbeat slow", "thunder clap", "wind howling gust", "match striking lighting", "fire crackling fireplace",
    "water pouring into glass", "water dripping tap", "splash into water", "car engine starting", "car door closing", "car passing by on road",
    "motorbike passing by", "train passing on tracks", "bicycle bell", "dog barking", "cat meowing", "rooster crowing", "crow cawing",
    "baby crying", "crowd applause", "paper page turning", "pen writing on paper", "keyboard typing", "coins dropping on table",
    "sword unsheathing metal", "horse galloping hooves", "church bell tolling", "gong hit", "whoosh fast swish", "heavy thud body fall",
    "chair scraping on floor", "light switch click", "camera shutter click", "chopping vegetables on cutting board", "sizzling frying pan",
]
BEDS = [
    "night crickets countryside", "frogs croaking at night", "rain falling steady", "heavy rain on roof", "forest birds morning", "wind in trees",
    "ocean waves on beach", "river stream flowing", "busy street traffic city", "market crowd chatter", "restaurant cafe chatter", "quiet room tone",
    "office room ambience", "hospital corridor ambience", "school playground children", "village morning roosters",
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pause", type=float, default=3.0)
    args = ap.parse_args()
    pack = Path(__file__).resolve().parent / "sfx_pack"
    pack.mkdir(exist_ok=True)
    index_file = pack / "index.json"
    index = sfx._json(index_file, [])
    have = {w for x in index for w in x.get("wants") or []}
    ff = config.find_tool("ffmpeg")
    cues = [{"want": w, "ambience": False} for w in EFFECTS if w not in have] + [{"want": w, "ambience": True} for w in BEDS if w not in have]
    print(f"{len(index)} sounds in the pack, {len(cues)} cues to look for")
    for start in range(0, len(cues), 8):
        batch = []
        for c in cues[start:start + 8]:
            # a library that said "too many requests" is waited for (up to 20 minutes), not skipped
            wait = min(t for k, t in sfx._throttled.items() if k != "freesound") - time.time()
            if wait > 0:
                if wait > 1200:
                    sfx._throttled.update({k: 0.0 for k in sfx._throttled if sfx._throttled[k] - time.time() <= 1200})
                else:
                    print(f"  (waiting {int(wait)} s for the library)", flush=True)
                    time.sleep(wait + 2)
            cands = [x for x in sfx.search(c["want"], c["ambience"]) if x["id"] not in {y["id"] for y in index}]
            time.sleep(args.pause)
            print(f"  {c['want']}: {len(cands)} candidates")
            if cands:
                batch.append({**c, "line": "", "seconds": 30.0 if c["ambience"] else 4.0, "candidates": cands})
        if not batch:
            continue
        picks = sfx.choose(batch)
        for n, c in enumerate(batch):
            cand = (picks.get(n) or [None])[0]   # the editor's first choice
            if not cand:
                print(f"  - {c['want']}: nothing right")
                continue
            name = f"{'amb_' if c['ambience'] else ''}{'_'.join(sfx._words(c['want'])[:4])}.mp3"
            tmp = pack / "tmp.mp3"
            try:
                sfx.fetch(cand, tmp, 30.0 if c["ambience"] else 8.0, c["ambience"])
                tmp.replace(pack / name)
            except sfx.SfxError as e:
                print(f"  - {c['want']}: {e}")
                continue
            sec = float(subprocess.run([str(Path(ff).with_name("ffprobe")) if Path(ff).with_name("ffprobe").exists() else "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(pack / name)], capture_output=True, text=True).stdout.strip() or 0)
            index.append({"id": cand["id"], "file": name, "title": cand["title"], "tags": cand["tags"], "wants": [c["want"]], "seconds": round(sec, 1), "ambience": c["ambience"],
                          "license": cand["license"], "creator": cand["creator"], "source": cand["source"], "page": cand["page"]})
            index_file.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"  + {c['want']} <- \"{cand['title']}\" ({cand['source']}, {cand['license']})")
    print(f"pack: {len(index)} sounds, {sum(f.stat().st_size for f in pack.glob('*.mp3')) // 1024} KB")


if __name__ == "__main__":
    main()
