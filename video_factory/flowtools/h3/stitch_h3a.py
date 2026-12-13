"""One Flow clip's H3 shots back to back with the Flow clip's own sound: h3v2/<clip>.h3a.mp4.   stitch_h3a.py clip ..."""
import json, subprocess, sys
from pathlib import Path
import os
F = Path(os.environ["FLOW_DIR"]); H = F / "h3v2"   # FLOW_DIR: the episode's Flow folder
plan = json.loads((H / "plan.json").read_text(encoding="utf-8"))
for k in sys.argv[1:]:
    parts = sorted([j for j in plan if j["clip"] == k and j.get("audio")], key=lambda j: j["id"])
    if not parts or not all((H / f"{j['id']}.mp4").exists() for j in parts):
        print(k, "not all shots yet"); continue
    args, fl, tot = [], "", 0.0
    for n, j in enumerate(parts):
        args += ["-i", str(H / f"{j['id']}.mp4")]; s = float(j["secs"]); tot += s
        fl += f"[{n}:v]scale=1344:768,fps=24,setsar=1,format=yuv420p,tpad=stop_mode=clone:stop_duration=2,trim=duration={s},setpts=PTS-STARTPTS[v{n}];"
    fl += "".join(f"[v{n}]" for n in range(len(parts))) + f"concat=n={len(parts)}:v=1:a=0[v]"
    args += ["-i", str(F / "clips" / f"{k}.mp4")]
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex", fl, "-map", "[v]", "-map", f"{len(parts)}:a", "-t", f"{tot:.3f}",
                    "-c:v", "libx264", "-crf", "17", "-c:a", "aac", "-b:a", "192k", str(H / f"{k}.h3a.mp4")], check=True)
    print(k, "ok", round(tot, 2), "s")
