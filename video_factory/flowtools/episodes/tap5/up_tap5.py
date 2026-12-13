import json, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8"); sys.path.insert(0, "E:/Kaicode/video_factory/video_factory")
from app.pipeline import youtube as Y
S = Path(__file__).parent; F = Path("D:/VideoFactory/flow_tap5/final")
m = json.loads((S / "old_tap5_meta.json").read_text(encoding="utf-8"))["snippet"]
vid = Y.upload(1, F / "Tap5_RomVang.mp4", m["title"], m.get("description", ""), m.get("tags", []), {"privacy": "private", "language": "vi", "category_id": m["categoryId"]},
               None, None, F / "Tap5_RomVang.srt", log=print, on_warn=lambda w: print("WARN", w))
print("NEW", vid)
