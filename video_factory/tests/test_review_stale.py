"""Toonflow-style review (scenereview.stale / budget): what was made from something changed since is marked
"cần xem lại" (never remade by itself), and each kind of scene has a draw budget."""
import os
from pathlib import Path

from app import cast, scenereview as R, sets


def _f(p: Path, t: float) -> Path:
    p.write_bytes(b"x")
    os.utime(p, (t, t))
    return p


def test_kinds_and_budget():
    assert R.kind_of({"cast": ["A", "B", "C"]}) == "kho"
    assert R.kind_of({"cast": ["A"], "staged": {"frame": "insert"}, "speakers": ["A"]}) == "phu"
    assert R.kind_of({"cast": ["A"], "speakers": []}) == "phu"
    assert R.kind_of({"cast": ["A", "B"], "staged": {"frame": "over_shoulder"}, "speakers": ["A"]}) == "chinh"
    b = R.budget({"cast": ["A"], "speakers": []}, 4, 1)
    assert b["cap"] == 3 and b["over"] and b["kind"] == "cảnh phụ"
    assert not R.budget({"cast": ["A"], "speakers": ["A"]}, 8, 2)["over"]


def test_stale_reasons(tmp_path: Path, monkeypatch):
    portrait = _f(tmp_path / "p.png", 2000)
    plate = _f(tmp_path / "plate.png", 500)
    monkeypatch.setattr(cast, "portrait", lambda cid, n: portrait)
    monkeypatch.setattr(cast, "body", lambda cid, n: tmp_path / "none.png")
    monkeypatch.setattr(sets, "scene_plate", lambda cid, sc: plate)
    img, clip, voice = _f(tmp_path / "i.png", 1000), _f(tmp_path / "c.mp4", 900), _f(tmp_path / "v.wav", 1500)
    why = R.stale(7, {"cast": ["Thảo"], "speakers": ["Thảo"], "place": "sân"}, img, clip, voice)
    assert any("Thảo" in w for w in why)                 # her picture changed after the scene was drawn
    assert any("clip làm từ ảnh cũ" in w for w in why)   # the picture was redrawn after the clip
    assert any("lời thoại" in w for w in why)            # the line was read again after the clip
    assert not any("địa điểm" in w for w in why)         # the place picture is older: fine
    fresh = _f(tmp_path / "i2.png", 3000)
    assert R.stale(7, {"cast": ["Thảo"]}, fresh, tmp_path / "no.mp4", voice) == []
