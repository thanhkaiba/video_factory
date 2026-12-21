"""The puppet host (owner, 2026-12-20: ペンギン船長 on the JP channel's maps and charts)."""
import json
from pathlib import Path

from PIL import Image

from app.pipeline import puppet


def test_his_gesture_follows_the_line():
    assert puppet.pose_for("パナマ運河か、喜望峰回りか。", 3, False) == "think"
    assert puppet.pose_for("Why?", 3, False) == "think"
    assert puppet.pose_for("大きく増えました！", 3, False) == "surprise"
    assert puppet.pose_for("輸入総量は1,159万キロリットル。", 3, True) == "point_l"


def test_the_beak_never_flickers():
    track = puppet.mouth_track([0, 0.9, 0, 0.9, 0, 0, 0, 0.3, 0.3, 0.3])
    runs, cur, n = [], track[0], 0
    for m in track:
        if m == cur:
            n += 1
        else:
            runs.append(n)
            cur, n = m, 1
    assert all(r >= 2 for r in runs[1:])   # each shape held two frames at least
    assert max(track) == 2


def test_a_map_puts_him_in_the_emptier_corner():
    cape = {"kind": "map_route_full", "stops": [{"name": "US", "lat": 29.7, "lon": -95.3}, {"name": "Panama", "lat": 9.1, "lon": -79.7},
                                               {"name": "Cape", "lat": -34.4, "lon": 18.5}]}
    assert puppet.side_for(cape, 1920, 1080) == "l"
    assert puppet.side_for({"kind": "chart_bar"}, 1920, 1080) == "r"


def _set(tmp: Path) -> dict:
    for k in ("base", "talk", "talkwide", "blink", "point_l", "point_r", "think", "surprise", "cheer"):
        Image.new("RGBA", (80, 100), (20, 30, 60, 255)).save(tmp / f"{k}.png")
    (tmp / "puppet.json").write_text(json.dumps({"size": [80, 100], "mouth_box": [30, 40, 50, 55], "eyes_box": [20, 25, 60, 40],
                                                 "own_mouth": ["surprise", "cheer"]}), encoding="utf-8")
    return {**{p.stem: str(p) for p in tmp.glob("*.png")}, "manifest": str(tmp / "puppet.json")}


def test_his_frames_are_one_size_and_he_springs_in(tmp_path):
    rig = puppet.Rig(_set(tmp_path), 200)
    env = [0.0] * 10 + [0.8] * 20
    size = puppet.frames(rig, "point_l", env, 30, True, 1, tmp_path / "f")
    got = sorted((tmp_path / "f").glob("p_*.png"))
    assert len(got) == 30 and all(Image.open(f).size == size for f in got)
    first, last = Image.open(got[0]).getbbox(), Image.open(got[-1]).getbbox()
    assert first is None or first[1] > last[1]   # he comes up from below


def test_a_shot_over_several_lines_follows_each_voice(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(puppet, "envelope", lambda audio, fps, n, lead=0.0: calls.append(round(lead, 2)) or [0.0] * n)
    puppet.envelope_of([{"audio": "a.wav", "dur": 3.0, "voice_start": 0.3}, {"audio": "b.wav", "dur": 2.0, "voice_start": 0.3}], 30, 150)
    assert calls == [0.3, 3.3]


def test_no_vignette_darkens_the_host():
    """#138 (owner 2026-12-20): the cinematic look's vignette darkened the penguin in his corner."""
    import inspect
    from app.pipeline import render
    src = inspect.getsource(render)
    assert 'not f.startswith("vignette")' in src and "vignette" in render.LOOKS["cinematic"]


def test_he_reacts_to_what_the_graphic_shows():
    assert puppet.pose_for("輸入総量は1,159万キロリットル。", 3, True, {"kind": "stat_big"}) == "surprise"
    assert puppet.pose_for("二つの出典。", 3, True, {"kind": "split_compare"}) == "think"
