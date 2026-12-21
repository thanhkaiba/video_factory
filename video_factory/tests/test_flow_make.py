"""flow_make: a scene's picture made NEW by Flow's agent (make_image.py) from the words and the references in order."""
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from app import flowdraw


def _fake_run(calls, code=0):
    def run(args, **kw):
        calls.append(args)
        out = Path(args[args.index("--out") + 1])
        if code == 0:
            Image.new("RGB", (1344, 756), (90, 100, 110)).save(out)
        return SimpleNamespace(returncode=code, stdout="OK" if code == 0 else "GIỚI HẠN: usage limit", stderr="")
    return run


def test_a_scene_is_made_new_from_its_words_and_references(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(flowdraw.subprocess, "run", _fake_run(calls))
    a, b = tmp_path / "hilde_body.jpg", tmp_path / "kitchen.png"
    for f in (a, b):
        Image.new("RGB", (300, 400)).save(f)
    cfg = {"image_provider": "flow", "flow_make": True, "flow_url": "https://flow.google.com/u/1/project/x"}
    out = tmp_path / "images" / "005.tmp.png"
    out.parent.mkdir()
    flowdraw.draw_scene(63, cfg, "Hilde at the table @ noon", 1920, 1080, out, [a, b])
    args = calls[0]
    assert Path(args[1]).name == "make_image.py" and args[2] == cfg["flow_url"]
    assert args[3] == "Hilde at the table noon"   # (an @ would be read as a chip)
    refs = [Path(args[i + 1]).name for i, x in enumerate(args) if x == "--ref"]
    assert refs[0].startswith("hilde_body_") and refs[1].startswith("kitchen_")   # in the brief's order
    assert args[args.index("--ratio") + 1] == "16:9"
    assert Image.open(out).size == (1920, 1080)


def test_flow_s_daily_limit_stops_at_once(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(flowdraw.subprocess, "run", _fake_run(calls, code=3))
    cfg = {"image_provider": "flow", "flow_make": True, "flow_url": "u"}
    with pytest.raises(flowdraw.FlowLimit):
        flowdraw.draw_scene(63, cfg, "a", 1080, 1920, tmp_path / "x.png", [])
    assert len(calls) == 1 and calls[0][calls[0].index("--ratio") + 1] == "9:16"


def test_without_flow_make_the_edit_way_is_kept():
    assert not flowdraw.make({"image_provider": "flow"})
    assert not flowdraw.make({"flow_make": True})


def test_a_channel_keeps_its_flow_drawing_settings():
    from app import db

    assert {"flow_auto_playwright", "flow_make"} <= set(db.CHANNEL_DEFAULTS)


def test_a_narrator_s_intro_is_no_new_scene_for_the_staging():
    from app import sets

    sb = {"scenes": [{"narration": "„Leer.“"}, {"narration": "Dezember auf der Hallig."}]}
    k = sets.key(sb)
    sb["scenes"][0].update(narration="Swantje sagt: „Leer.“", narrator_intro="Swantje sagt:")
    assert sets.key(sb) == k
    sb["scenes"][1]["narration"] = "Januar auf der Hallig."
    assert sets.key(sb) != k
