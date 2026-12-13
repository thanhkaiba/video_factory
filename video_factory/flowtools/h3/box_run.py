"""Audio-driven H3 shots on the rented box already up (its address and token from vast_h3_state.keep.json); the box is
returned at the end or at the deadline (HH:MM).   H3_DIR=<flow dir>/h3v2 box_run.py HH:MM id ...
BOX_STATE names the state file vast_up.py wrote; BOX_STEPS (8) and BOX_SEED_<id> (1) per run."""
import json, os, subprocess, sys, time
from pathlib import Path
os.environ.setdefault("VF_DATA_DIR", "D:/VideoFactory/data"); sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.stdout.reconfigure(encoding="utf-8")
S = Path(__file__).parent; D = Path(os.environ["H3_DIR"])   # the episode's h3v2 folder: plan.json, <id>.ok.png, <id>.wav
st = json.loads((S / os.environ.get("BOX_STATE", "vast_h3_state.keep.json")).read_text(encoding="utf-8"))
hh, mm = map(int, sys.argv[1].split(":")); end = time.mktime(time.localtime()[:3] + (hh, mm, 0, 0, 0, -1))
todo = [a for a in sys.argv[2:] if not a.startswith("--")]
env = dict(os.environ, VF_COMFY=st["base"].rstrip("/") + "/comfy", VF_COMFY_TOKEN=st["token"])
def log(m): print(time.strftime("%H:%M:%S"), m, flush=True)
while todo and time.time() < end - 150:
    plan = {j["id"]: j for j in json.loads((D / "plan.json").read_text(encoding="utf-8"))}
    ready = [i for i in todo if (D / f"{i}.ok.png").exists() and i in plan]
    if not ready: time.sleep(15); continue
    i = ready[0]; todo.remove(i); pf = D / f"{i}.h3.txt"; pf.write_text(plan[i]["h3"], encoding="utf-8")
    log(f"{i} {plan[i]['secs']} s")
    try:
        r = subprocess.run([sys.executable, "-X", "utf8", str(S / "h3_audio.py"), str(D / f"{i}.ok.png"), str(pf), plan[i]["audio"], str(plan[i]["secs"]),
                            str(D / f"{i}.box.mp4"), "1344x768", os.environ.get("BOX_STEPS", "8"), os.environ.get("BOX_SEED_" + i, "1")], capture_output=True, text=True, encoding="utf-8", env=env, timeout=max(60, end - time.time()))
        log(f"{i} {(r.stdout.strip().splitlines() or ['?'])[-1]} {r.stderr[-200:]}")
    except subprocess.TimeoutExpired:
        log(f"{i} hết giờ")
    if (D / f"{i}.box.mp4").exists(): (D / f"{i}.box.mp4").replace(D / f"{i}.mp4")
if "--keep" not in sys.argv:
    from app import rent
    rent.STATE = S / os.environ.get("BOX_STATE", "vast_h3_state.keep.json"); rent.enabled = lambda: True
    r = rent._read_state(); rent._s.update({k: r[k] for k in ("pod", "provider", "base", "token", "since", "price", "gpu", "features") if k in r}); rent._s.setdefault("pull", {}); rent._s.setdefault("stats", {})
    rent.destroy("xong", log)
log(f"còn lại: {todo}")
