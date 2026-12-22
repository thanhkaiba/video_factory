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


def _tl(*rows):
    return [{"start": s, "narration": n, **({"graphic": {"kind": "stat_big"}} if g else {}), "cards": c} for s, n, g, c in rows]


def test_he_asks_the_question_and_says_goodbye():
    tl = _tl((0, "浜の下を通信が通っています。", 0, []), (12, "壊れたら、何が起きるのでしょうか。メールは届くのか。", 0, []),
             (25, "なぜでしょうか。", 0, []), (90, "地図です。", 1, []), (700, "コメントで教えてください。", 0, []))
    assert puppet.host_scenes(tl) == {1: "think", 4: "cheer"}


def test_he_never_stands_under_a_title_or_twice_for_one_question():
    tl = _tl((0, "Why?", 0, [{"kind": "hook"}]), (8, "What breaks?", 1, []), (15, "And then?", 0, []), (99, "Bye.", 0, [{"kind": "chapter_wipe"}]))
    assert puppet.host_scenes(tl) == {}
    assert puppet.host_scenes(_tl((0, "A.", 0, []), (70, "Late?", 0, []), (90, "Map.", 1, []))) == {}


def test_a_picture_scene_he_leads_is_dressed_and_keyed(tmp_path, monkeypatch):
    """A real render of two picture scenes: he is laid on the one he leads, with his gesture; the other is untouched."""
    from app import config
    from app.pipeline import render

    (tmp_path / "p").mkdir()
    parts = _set(tmp_path / "p")
    img = tmp_path / "a.png"
    Image.new("RGB", (640, 360), (200, 200, 200)).save(img)
    import subprocess
    wav = tmp_path / "v.wav"
    subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i", "sine=300:d=1", str(wav)], check=True)
    seen = []
    real = puppet.dress
    monkeypatch.setattr(puppet, "dress", lambda *a, **k: seen.append((a[2], a[1].get("puppet_pose"))) or real(*a, **k))
    scenes = [{"image": img, "audio": wav, "audio_dur": 1.0, "dur": 1.0, "start": float(i), "voice_start": 0.0, "motion": "zoom_in", "narration": "x",
               **({"puppet": "p@1", "puppet_pose": "cheer"} if i else {})} for i in range(2)]
    render.assemble(tmp_path, scenes, 640, 360, False, None, log=lambda *_: None, fx={"puppet_files": parts, "transition": "cut"})
    assert seen == [(1, "cheer")]

    def corner(i):
        f = tmp_path / f"f{i}.png"
        subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-ss", "0.8", "-i", str(tmp_path / "clips" / f"{i:03d}.mp4"), "-frames:v", "1", str(f)], check=True)
        return Image.open(f).convert("RGB").getpixel((640 - 60, 360 - 40))
    assert sum(corner(0)) > 500 and sum(corner(1)) < 250
