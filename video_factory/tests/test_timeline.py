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

from tests import isolate  # noqa: E402

# (setting VF_DATA_DIR here came too late once conftest.py had imported the app: the shots were looked for elsewhere)
TMP = isolate.data("vf_tl_")


def setup_module():
    # other test modules imported after this one moved the app to their own folders: this one's again, at its start
    global TMP
    TMP = isolate.data("vf_tl_")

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
    assert [h["shot"] for h in tlrender.lines_heard(d)] == ["c001"]
    # A full export requires finished pictures and recorded dialogue.
    assert tlrender.filmqa.blockers(d)
    d["shots"][1]["lines"][0]["wav"] = d["shots"][0]["lines"][0]["wav"]
    d["shots"][1]["picture"] = d["shots"][0]["picture"].copy()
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
    assert [h["shot"] for h in heard] == ["c001", "c002"], "only recorded lines are laid on the voice track"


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
    sh = r.json()["shots"][1]
    assert r.status_code == 200 and sh["has_picture"]
    # one layer shown unless the owner puts one over the other (owner, 2026-12-13: a clip shot on the Video row, a
    # picture shot on the Ảnh row); both chosen: the upper one is played too
    doc = T.get(VID)
    both = {**T.shot(doc, sh["id"]), "layers": ["clip", "picture"]}   # (a copy: the later tests keep the default)
    up = T.top(both, doc)
    assert up is None or timeline_api._play(VID, both, up[0], up[1])
    assert c.get(f"/api/timeline/{VID}/thumb/c002").status_code == 200


def test_editing_rows():
    """Trim, split, duplicate, move, undo; locked rows refuse; sound items, layers and effects go into the export."""
    T.edit(VID, "track", {"track": "pic", "lock": False})
    d = T.get(VID)
    n0, tot0 = len(d["shots"]), T.layout(d)
    T.edit(VID, "split", {"sid": "c001", "at": 1.0})
    d = T.get(VID)
    assert len(d["shots"]) == n0 + 1 and abs(T.layout(d) - tot0) < 0.01, "a split keeps the length"
    assert T.undo(VID) and len(T.get(VID)["shots"]) == n0
    assert T.undo(VID, redo=True) and len(T.get(VID)["shots"]) == n0 + 1
    T.undo(VID)
    T.edit(VID, "dup", {"sid": "c002"})
    assert len(T.get(VID)["shots"]) == n0 + 1
    T.undo(VID)
    T.edit(VID, "track", {"track": "pic", "lock": True})
    try:
        T.edit(VID, "split", {"sid": "c001", "at": 1.0})
        raise AssertionError("a locked row was edited")
    except ValueError:
        pass
    T.edit(VID, "track", {"track": "pic", "lock": False})
    tone = TMP / "tone.wav"
    _ff("-f", "lavfi", "-i", "sine=frequency=300:duration=6", "-ac", "2", "-ar", "48000", str(tone))
    T.add_audio(VID, tone, "music", 0.0, "nhạc")
    T.add_audio(VID, tone, "sfx", 1.0, "chuông")
    d = T.get(VID)
    sx = [e for e in d["audio"] if e["track"] == "sfx"][0]
    T.edit(VID, "audio_set", {"id": sx["id"], "cut_in": 1.0, "dur": 1.5, "gain": 0.5})
    T.edit(VID, "audio_dup", {"id": sx["id"]})
    assert len([e for e in T.get(VID)["audio"] if e["track"] == "sfx"]) == 2
    T.add_overlay(VID, TMP / "p.png", 0.5, "logo", 2)
    T.edit(VID, "fx_add", {"kind": "dip", "at": 1.5, "dur": 0.8})
    T.edit(VID, "fx_add", {"kind": "text", "at": 0.2, "dur": 1.0, "text": "Chương một"})
    r = tlrender.export(VID, log=lambda m: None)
    assert abs(r["seconds"] - T.layout(T.get(VID))) < 0.15
    T.edit(VID, "track", {"track": "music", "hide": True})
    T.edit(VID, "track", {"track": "vid", "hide": True})
    p = tlrender.export(VID, log=lambda m: None, start=0.0, end=2.0)
    assert abs(T.seconds(p["file"]) - 2.0) < 0.15
    # a sound after a trimmed shot moves with the shots; one before it stays
    d = T.get(VID)
    T.layout(d)
    first = d["shots"][0]
    T.add_audio(VID, tone, "sfx", round(first["start"] + first["dur"] + 0.5, 3), "sau")
    T.add_audio(VID, tone, "sfx", 0.1, "truoc")
    before = {e["name"]: e["at"] for e in T.get(VID)["audio"]}
    T.edit(VID, "trim", {"sid": first["id"], "cut_in": 0, "dur": round(first["dur"] - 0.5, 3)})
    after = {e["name"]: e["at"] for e in T.get(VID)["audio"]}
    assert abs(after["sau"] - (before["sau"] - 0.5)) < 0.05 and after["truoc"] == before["truoc"], (before, after)


def test_layers_subs_short():
    """A shot showing a picture over its clip, short coloured cues, chapters, still motions, a Short, a waveform."""
    T.edit(VID, "track", {"track": "vid", "hide": False})
    T.edit(VID, "track", {"track": "music", "hide": False})
    d = T.get(VID)
    s = d["shots"][-1]
    clip = TMP / "c.mp4"
    _ff("-f", "lavfi", "-i", "testsrc=s=640x360:r=24:d=4", "-f", "lavfi", "-i", "sine=frequency=500:duration=4", "-shortest", "-pix_fmt", "yuv420p", str(clip))
    T.add_version(VID, s["id"], "clip", clip, "upload")
    T.add_version(VID, s["id"], "picture", TMP / "p.png", "upload")
    assert T.layers(T.shot(T.get(VID), s["id"])) == ["clip"], "a shot with a clip shows its clip"
    T.change(VID, s["id"], {"ok": {"clip": "ok"}})
    T.edit(VID, "layers", {"sid": s["id"], "layers": ["clip", "picture"], "top": {"scale": 0.3}})
    d = T.get(VID)
    assert T.layers(T.shot(d, s["id"])) == ["clip", "picture"] and T.top(T.shot(d, s["id"]), d)[2]["scale"] == 0.3
    T.edit(VID, "motion", {"sid": d["shots"][0]["id"], "motion": "pan_left"})
    assert tlrender._chunks("Một hai ba bốn, năm sáu bảy tám chín mười mười một mười hai.", 30)[0] == "Một hai ba bốn,"
    assert all(len(c) <= 38 for c in tlrender._chunks("chữ " * 40, 30))
    r = tlrender.export(VID, log=lambda m: None)
    assert abs(r["seconds"] - T.layout(T.get(VID))) < 0.15
    sh = tlrender.short(VID, 0.0, 3.0, "fit", 0.5, "Câu mở", log=lambda m: None)
    w, h = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-of", "csv=p=0", sh["file"]],
                          capture_output=True, text=True).stdout.strip().split(",")[:2]
    assert (int(w), int(h)) == (1080, 1920) and abs(sh["seconds"] - 3.0) < 0.2
    assert (T.work(VID) / "out" / "shorts" / f"{sh['name']}.mp4").is_file(), "each Short kept under its own name"
    assert tlrender.waveform(TMP / "tone.wav", TMP / "w").exists()
    d = T.get(VID)
    for i, x in enumerate(d["shots"]):
        x["chapter"] = ["Một", "Hai", "Ba"][min(i, 2)]
    assert T.chapters(d) == [] or T.chapters(d)[0][0] == 0.0, "chapters shorter than 10 s are not offered"
    txt = T.with_chapters("Mô tả\n0:00 Cũ\n1:00 Cũ hơn", [(0.0, "A"), (75.0, "B"), (130.0, "C")])
    assert txt == "Mô tả\n\n0:00 A\n1:15 B\n2:10 C", txt


def test_fault_and_prompt_fix():
    """A fault with words per picture / clip; the AI's prompts used only when the owner says so, old ones kept."""
    from app import tlfix

    sid = T.get(VID)["shots"][0]["id"]
    T.change(VID, sid, {"ok": {"picture": "bad"}, "notes": {"picture": "thừa một bàn tay"}})
    s = T.shot(T.get(VID), sid)
    assert s["ok"]["picture"] == "bad" and s["notes"]["picture"] == "thừa một bàn tay"
    old = dict(s["prompt"])
    d = T.get(VID)
    T.shot(d, sid)["fix"] = {"kind": "picture", "note": "x", "picture": "both hands rest on the counter", "motion": "", "flow": "", "edit": "", "why": "", "old": old}
    T.save(VID, d)
    assert T.shot(T.get(VID), sid)["prompt"]["picture"] == old["picture"], "nothing changes before the owner says so"
    tlfix.apply(VID, sid)
    s = T.shot(T.get(VID), sid)
    assert s["prompt"]["picture"] == "both hands rest on the counter" and s["prompt_history"][-1]["picture"] == old["picture"]
    assert s["prompt"]["motion"] == old["motion"], "an empty rewrite keeps the old prompt"


def test_loudness_keeps_every_sample():
    """The episode's sound is levelled on its own and comes out as long as it went in: no run of it dropped."""
    import wave

    import numpy as np

    d = Path(tempfile.mkdtemp())
    try:
        sr, secs = 48000, 20
        t = np.arange(sr * secs) / sr
        x = (0.2 * np.sin(2 * np.pi * 220 * t) * (1 + 0.8 * np.sin(2 * np.pi * 0.3 * t))).astype(np.float32)
        x[sr * 5: sr * 8] = 0   # a quiet stretch, as under a still with no line
        with wave.open(str(d / "in.wav"), "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes((np.repeat(x[:, None], 2, axis=1) * 32767).astype(np.int16).tobytes())
        tlrender.loudness(d / "in.wav", d / "out.wav", -14)
        with wave.open(str(d / "out.wav")) as w:
            assert w.getframerate() == sr and w.getnchannels() == 2
            assert abs(w.getnframes() - sr * secs) <= sr // 50, w.getnframes()
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_short_logo_on_the_episode_corner():
    """A fit Short has the logo on the picture's corner where the episode has it; a crop that cuts that corner off puts
    it at the top."""
    wm = {"x": 0.9, "y": 0.8, "h": 0.15}
    mx, my, mh = tlrender.short_mark_spot((1920, 1080), (1080, 1920), "fit", 0.5, wm)
    assert (mx, mh) == (972, 91) and 656 + 486 - 2 <= my <= 656 + 486 + 2
    assert tlrender.short_mark_spot((1920, 1080), (1080, 1920), "crop", 0.0, wm) is None


def test_short_hook_wraps():
    """A long hook is broken into lines that fit the tall frame, none lost."""
    from app import config

    font = config.DATA / "fonts" / "BeVietnamPro-Bold.ttf"
    hook = "Nhà trai nói gì mà cả làng đồn từ hôn?"
    lines = tlrender.hook_lines(hook, font, 78, 1080 * 0.86)
    assert len(lines) >= 2 and " ".join(lines) == hook


def test_finish_follows_the_channel():
    """A new timeline burns subtitles and puts the badge on when its channel has them on (Tập 5 went out bare)."""
    from app import db

    db.init()
    cid = db.save_channel(None, "Kênh thử", {"watermark": True, "subtitle_enabled": True})
    vid = db.create_video(cid, "thử")
    f = T.channel_finish(vid)
    assert f["watermark"]["on"] and f["subs"]["on"] and f["subs"]["burn"]
    db.save_channel(cid, "Kênh thử", {"watermark": False, "subtitle_enabled": False})
    f = T.channel_finish(vid)
    assert not f["watermark"]["on"] and not f["subs"]["burn"]


def test_flow_clip_plays_whole_and_waits_for_narration():
    """Tập 5: s055's clip was cut at the planned line length (trim 2.94 s) while Flow said the line in 3.9 s; a narration
    line longer than its clip ran on over the next clip's sound. The shot lasts the whole clip and its narration."""
    _setup()
    fd = TMP / "flowdir"; (fd / "clips").mkdir(parents=True, exist_ok=True)
    _ff("-f", "lavfi", "-i", "color=c=gray:s=320x180:d=4", "-f", "lavfi", "-i", "sine=duration=4", "-shortest", str(fd / "clips" / "s001.mp4"))
    _ff("-f", "lavfi", "-i", "color=c=gray:s=320x180:d=2", "-f", "lavfi", "-i", "sine=duration=2", "-shortest", str(fd / "clips" / "s002.mp4"))
    wav = str(TMP / "projects" / str(VID) / "audio" / "000.wav")   # 2.5 s
    (fd / "clips.json").write_text(json.dumps([
        {"clip": "s001", "scenes": [1, 1], "seconds": 4, "trim": 2.94, "lines": [{"scene": 1, "at": 0, "seconds": 2.94, "text": "A", "who": "Cường"}]},
        {"clip": "s002", "scenes": [2, 2], "seconds": 4, "trim": 1.5, "lines": [{"scene": 2, "at": 0.5, "seconds": 2.5, "text": "B", "who": "narrator", "wav": wav}]}]),
        encoding="utf-8")
    tl = T.build(VID, fd)
    d = {s["id"]: s["dur"] for s in tl["shots"]}
    assert d["s001"] >= 3.95, d   # the whole clip, not the trim
    assert d["s002"] >= 3.0, d    # 0.5 + 2.5 s of narration, past the 2 s clip


if __name__ == "__main__":
    try:
        for f in (test_build_from_script, test_versions_and_verdicts, test_picture_tools, test_export_and_preview, test_editing_rows, test_layers_subs_short, test_fault_and_prompt_fix, test_loudness_keeps_every_sample, test_short_logo_on_the_episode_corner, test_short_hook_wraps, test_finish_follows_the_channel, test_flow_clip_plays_whole_and_waits_for_narration, test_api_serves_only_its_files):
            f()
            print("PASS", f.__name__)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
