"""The timeline (app/timeline.py), its picture tools (app/picfix.py), its export (app/pipeline/tlrender.py) and the page's
API guard (app/timeline_api.py), on a tiny made-up video: two scenes, one with a recorded line. Runs without pytest:
python -m tests.test_timeline"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="vf_tl_"))
os.environ["VF_DATA_DIR"] = str(TMP)

from PIL import Image  # noqa: E402

from app import picfix, timeline as T  # noqa: E402
from app.pipeline import tlrender  # noqa: E402

VID = 901


def _ff(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True, capture_output=True)


def _setup() -> None:
    p = TMP / "projects" / str(VID)
    (p / "audio").mkdir(parents=True, exist_ok=True)
    (p / "images").mkdir(exist_ok=True)
    (p / "sketch").mkdir(exist_ok=True)
    sb = {"title": "Thử", "description": "mô tả", "tags": ["a"], "scenes": [
        {"narration": "Chiều chủ nhật, quán lá đầu làng.", "speakers": [], "image_prompt": "a tea stall", "video_prompt": "still", "place": "stall"},
        {"narration": "A lô!", "spoken": "A lô!", "speakers": ["Cường"], "image_prompt": "a man on the phone", "video_prompt": "he shouts", "place": "stall"}]}
    (p / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
    _ff("-f", "lavfi", "-i", "sine=frequency=1000:duration=2.5", "-af", "volume=-12dB", "-ac", "2", "-ar", "48000", str(p / "audio" / "000.wav"))
    Image.new("RGB", (1344, 768), (120, 90, 60)).save(p / "images" / "000.png")
    Image.new("RGB", (1344, 768), (240, 240, 240)).save(p / "sketch" / "001.png")


def test_build_from_script():
    _setup()
    doc = T.get(VID)
    assert [s["id"] for s in doc["shots"]] == ["c001", "c002"]
    a, b = doc["shots"]
    assert abs(a["dur"] - 2.5) < 0.05 and a["lines"][0]["narr"] and a["lines"][0]["wav"]
    assert b["lines"][0]["who"] == "Cường" and not b["lines"][0]["wav"] and b["dur"] >= 2.0   # not spoken yet: a guess
    assert T.media(a)[0] == "picture" and T.media(b)[0] == "sketch"
    total = T.layout(doc)
    assert abs(total - (a["dur"] + b["dur"])) < 0.1 and b["start"] > 0
    assert doc["publish"]["title"] == "Thử"


def test_versions_and_verdicts():
    doc = T.get(VID)
    clip = TMP / "c.mp4"
    _ff("-f", "lavfi", "-i", "color=c=blue:s=320x180:d=3:r=24", "-pix_fmt", "yuv420p", str(clip))
    T.add_version(VID, "c001", "clip", clip, "upload")
    s = T.shot(T.get(VID), "c001")
    assert T.media(s)[0] == "clip" and not s["clip"]["stale"] and s["sound"]["own"]
    pic = TMP / "p.png"
    Image.new("RGB", (1344, 768), (10, 200, 10)).save(pic)
    T.add_version(VID, "c001", "picture", pic, "upload")
    s = T.shot(T.get(VID), "c001")
    assert s["clip"]["stale"], "a picture changed under a filmed clip leaves the clip stale"
    assert len(s["picture"]["versions"]) == 2 and s["picture"]["cur"] == 1
    assert Path(s["picture"]["versions"][1]["file"]).parent == T.work(VID) / "pics"
    T.change(VID, "c001", {"ok": {"clip": "bad"}, "note": "tay thừa", "cur": {"picture": 0}})
    s = T.shot(T.get(VID), "c001")
    assert s["ok"]["clip"] == "bad" and s["note"] == "tay thừa" and s["picture"]["cur"] == 0
    T.change(VID, "c001", {"cur": {"clip": -1}})   # back to the picture
    assert T.media(T.shot(T.get(VID), "c001"))[0] == "picture"
    T.set_finish(VID, {"finish": {"watermark": {"x": 0.8, "on": False, "bogus": 1}, "loud": -15}, "publish": {"title": "Mới"}})
    d = T.get(VID)
    assert d["finish"]["watermark"]["x"] == 0.8 and "bogus" not in d["finish"]["watermark"] and d["finish"]["loud"] == -15.0
    assert d["publish"]["title"] == "Mới"


def test_picture_tools():
    src = TMP / "src.png"
    im = Image.new("RGB", (400, 240), (200, 60, 60))
    im.save(src)
    mask = TMP / "mask.png"
    m = Image.new("L", (200, 120), 0)
    m.paste(255, (0, 0, 100, 120))   # the left half (mask of another size: scaled)
    m.save(mask)
    out = TMP / "rc.png"
    picfix.recolor(src, mask, out, to="#2050c0")
    r = Image.open(out).convert("RGB")
    assert r.getpixel((50, 120))[2] > r.getpixel((50, 120))[0], "the marked half turned blue"
    assert r.getpixel((350, 120)) == (200, 60, 60), "the rest untouched"
    picfix.tone(src, TMP / "tone.png", bright=0.2)
    assert sum(Image.open(TMP / "tone.png").getpixel((10, 10))) > sum((200, 60, 60))
    ed = TMP / "ed.png"
    Image.new("RGB", (800, 480), (0, 255, 0)).save(ed)   # an AI edit at twice the size
    picfix.blend(src, ed, TMP / "bl.png", mask)
    b = Image.open(TMP / "bl.png")
    assert b.size == (400, 240) and b.getpixel((20, 120))[1] > 200 and b.getpixel((380, 120)) == (200, 60, 60)
    picfix.unmark(ed, TMP / "um.png", (400, 240))
    assert Image.open(TMP / "um.png").size == (400, 240)


def test_export_and_preview():
    d = T.get(VID)
    d["finish"]["subs"]["burn"] = True
    T.save(VID, d)
    r = tlrender.export(VID, log=lambda m: None)
    total = T.layout(T.get(VID))
    assert abs(r["seconds"] - total) < 0.15, (r["seconds"], total)
    srt = Path(r["srt"]).read_text(encoding="utf-8")
    assert "Chiều chủ nhật" in srt and "A lô!" in srt
    assert "<fcpxml" in Path(r["fcpxml"]).read_text(encoding="utf-8")
    p = tlrender.export(VID, log=lambda m: None, start=1.0, end=3.0)
    assert abs(T.seconds(p["file"]) - 2.0) < 0.15
    heard = tlrender.lines_heard(T.get(VID))
    assert [h["shot"] for h in heard] == ["c001"], "only recorded lines are laid on the voice track"


def test_api_serves_only_its_files():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app import timeline_api

    app = FastAPI(); app.include_router(timeline_api.router)
    c = TestClient(app)
    j = c.get(f"/api/timeline/{VID}").json()
    assert j["summary"]["shots"] == 2 and j["shots"][0]["play"]
    ok = c.get(j["shots"][1]["sketch_url"])
    assert ok.status_code == 200
    bad = c.get(f"/api/timeline/{VID}/file", params={"p": str(TMP / "projects" / str(VID) / "storyboard.json")})
    assert bad.status_code == 403, "a file the timeline does not name is never served"
    r = c.post(f"/api/timeline/{VID}/shot/c002/upload", data={"kind": "picture"}, files={"file": ("x.jpg", open(TMP / "p.png", "rb"), "image/jpeg")})
    assert r.status_code == 200 and r.json()["shots"][1]["media"] == "picture"
    assert c.get(f"/api/timeline/{VID}/thumb/c002").status_code == 200


if __name__ == "__main__":
    try:
        for f in (test_build_from_script, test_versions_and_verdicts, test_picture_tools, test_export_and_preview, test_api_serves_only_its_files):
            f()
            print("PASS", f.__name__)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
