"""The cut-out way's clip (app/cutout_scene.py): the plate warped to the shot that turned and zoomed from the plate's own
place, nameless people of the staging played by the pool's villagers, never lost."""
import json

from app import cast, cutout_scene, floorplan

PLATE = {"x": 2.0, "y": 1.0, "to_x": 12.0, "to_y": 4.0}


def _apply(c, x, y):
    return ((c[0] * x + c[1] * y + c[2]) / (c[6] * x + c[7] * y + 1), (c[3] * x + c[4] * y + c[5]) / (c[6] * x + c[7] * y + 1))


def test_the_warp_puts_every_point_where_the_plate_drew_it():
    on = {"who": "Bà Tư", "x": 8.0, "y": 5.0, "pose": "stand"}
    shot = floorplan.camera(PLATE, "close", on, None, 16 / 9, locked=True)
    plate = floorplan.Camera((2.0, 1.0), (12.0, 4.0), 1.5, floorplan.HFOV["wide"], 1216 / 832)
    cam = {"dir": list(shot.dir), "hfov": shot.lens()["hfov"], "shift": 0.0}
    c = cutout_scene.warp(PLATE, cam, (1216, 832), (1344, 756))
    for pt, z in (((8.0, 5.0), 1.5), ((8.3, 4.6), 0.0), ((7.6, 5.4), .9)):
        xs, ys, _ = shot.project(pt, z)
        xp, yp, _ = plate.project(pt, z)
        u, v = _apply(c, xs * 1344, ys * 756)
        assert abs(u - xp * 1216) < 1.5 and abs(v - yp * 832) < 1.5


def test_nameless_people_are_played_by_the_pool():
    pool = [{"name": "Người làng 1", "woman": True, "age": 45}, {"name": "Người làng 2", "woman": False, "age": 62},
            {"name": "Người làng 4", "woman": False, "age": 38}, {"name": "Người làng 6", "woman": False, "age": 52}]
    assert cutout_scene.stand_in("village man in the queue", pool, set()) in ("Người làng 6", "Người làng 4")
    assert cutout_scene.stand_in("old man smoking", pool, set()) == "Người làng 2"
    assert cutout_scene.stand_in("woman with a basket", pool, set()) == "Người làng 1"
    assert cutout_scene.stand_in("woman with a basket", pool, {"Người làng 1"}) is None
    a = cutout_scene.stand_in("middle-aged village man in the queue", pool, set())
    b = cutout_scene.stand_in("village man in the queue", pool, {a})
    assert a != b


def test_the_pool_is_the_channels(tmp_path, monkeypatch):
    monkeypatch.setattr(cast, "_dir", lambda cid: tmp_path)
    assert cutout_scene.extras(1) == []
    (tmp_path / "extras.json").write_text(json.dumps([{"name": "Người làng 1", "woman": True, "age": 45, "look": "x"}]), encoding="utf-8")
    assert cutout_scene.extras(1)[0]["name"] == "Người làng 1"
    assert not cutout_scene.drawn(1, "Người làng 1")
    for v in cast.ANGLES:
        cast.angle(1, "Người làng 1", v).write_bytes(b"x")
    assert cutout_scene.drawn(1, "Người làng 1")


def test_make_writes_the_clip_and_the_picture_and_leaves_the_rest(tmp_path, monkeypatch):
    from app import rig
    from app.pipeline import lipsync

    sb = {"scenes": [{"staged": {"frame": "medium"}, "narration": "Bà Tư: “Ông chưa quay số.”", "speakers": ["Bà Tư"]},
                     {"staged": {"frame": "insert"}}, {"staged": {"frame": "wide"}}, {}]}
    asked = {}

    def fake_jobs(sb_, cid, items, folder, w, h):
        asked["items"] = dict(items)
        return [{"scene": 0, "out": str(folder / "000"), "plate": "p.png", "missing": [], "talk": ["Bà Tư"]},
                {"scene": 2, "out": str(folder / "002"), "plate": "p.png", "missing": ["a stranger"], "talk": []}]

    def fake_compose(j, out, talk=None):
        out.write_bytes(b"talk" if talk else b"silent")
        (out.parent / (out.stem + "_first.png")).write_bytes(b"png")
        return out

    def fake_render(js, folder, log):
        for j in js:
            (folder / f"{j['scene']:03d}_heads.json").write_text(json.dumps({"Bà Tư": [10, 10, 50, 60]}), encoding="utf-8")
        return js

    def fake_faces(sc, picture, audio, items, folder, i):
        assert [(x["who"], x["box"], x["speaks"]) for x in items] == [("Bà Tư", [10, 10, 50, 60], True)]
        (folder / "lp.mp4").write_bytes(b"lp")
        return {"Bà Tư": folder / "lp.mp4"}
    monkeypatch.setattr(cutout_scene, "jobs", fake_jobs)
    monkeypatch.setattr(cutout_scene, "render", fake_render)
    monkeypatch.setattr(cutout_scene, "compose", fake_compose)
    monkeypatch.setattr(cutout_scene, "faces", fake_faces)
    from app import poses
    monkeypatch.setattr(poses, "set_poses", lambda sb_, scenes, ask=None, log=None: 0)
    monkeypatch.setattr(rig, "_seconds", lambda wav: 3.0)
    monkeypatch.setattr(lipsync, "speech", lambda text: (0.0, 1.0))
    logs = []
    made = cutout_scene.make({"id": 1}, sb, [0, 1, 2, 3], tmp_path, lambda i: tmp_path / f"pic{i}.png",
                             lambda i: tmp_path / f"a{i}.wav", lambda i: tmp_path / f"clip{i}.mp4", "16:9", logs.append)
    assert set(asked["items"]) == {0, 2}   # (no look at hands, nothing unstaged)
    assert made == [0]
    assert (tmp_path / "clip0.mp4").read_bytes() == b"talk" and (tmp_path / "pic0.png").exists()
    assert not (tmp_path / "clip2.mp4").exists() and any("a stranger" in m for m in logs)


def test_the_pool_grows_to_the_busiest_scene_and_is_drawn(tmp_path, monkeypatch):
    monkeypatch.setattr(cast, "_dir", lambda cid: tmp_path)
    (tmp_path / "extras.json").write_text(json.dumps([{"name": "Người làng 1", "woman": True, "age": 45, "look": "x"}]), encoding="utf-8")
    sb = {"cast": [{"name": "Bà Tư"}], "scenes": [
        {"staged": {"present": [{"who": "Bà Tư"}, {"who": "village man in the queue"}, {"who": "middle-aged village man in the queue"}]}},
        {"staged": {"present": [{"who": "woman with a basket"}, {"who": "old man"}]}}]}
    w = cutout_scene.wanted(sb, 1)
    assert len(w[False]) == 2 and len(w[True]) == 1
    asked, drew = [], []

    def ask(system, prompt, schema, max_tokens=0):
        asked.append(json.loads(prompt))
        return {"people": [{"woman": False, "age": 50, "look": "a"}, {"woman": False, "age": 40, "look": "b"}]}
    got = cutout_scene.pool({"id": 1}, sb, lambda m: None, ask=ask, draw=lambda ch, sb_, who: drew.append(who["name"]))
    assert asked[0]["men"] == 2 and asked[0]["women"] == 0
    assert [p["name"] for p in got] == ["Người làng 1", "Người làng 2", "Người làng 3"]
    assert drew == ["Người làng 1", "Người làng 2", "Người làng 3"]   # (none of them drawn yet)
    assert len(cutout_scene.extras(1)) == 3
    cutout_scene.pool({"id": 1}, sb, lambda m: None, ask=lambda *a, **k: 1 / 0, draw=lambda *a: None)   # enough: not asked again


def test_the_pool_is_told_every_named_look_whole(tmp_path, monkeypatch):
    # Cường's moustache came at character 201 of his look; cut at 160 it never reached the AI, and a villager got one
    monkeypatch.setattr(cast, "_dir", lambda cid: tmp_path)
    look = "A 43-year-old Vietnamese man, " + "x" * 170 + " with a thick black moustache."
    monkeypatch.setattr(cast, "load", lambda cid: [{"name": "Cường", "look": look}])
    sb = {"cast": [], "scenes": [{"staged": {"present": [{"who": "village man in the queue"}]}}]}
    asked = []

    def ask(system, prompt, schema, max_tokens=0):
        asked.append((system, json.loads(prompt)))
        return {"people": [{"woman": False, "age": 50, "look": "a"}]}
    cutout_scene.pool({"id": 1}, sb, lambda m: None, ask=ask, draw=lambda *a: None)
    system, prompt = asked[0]
    assert "moustache" in prompt["named_cast"][0]
    assert "moustache" in system   # told not to give one a feature a named person is known by


def test_a_named_character_is_never_played_by_a_villager(tmp_path, monkeypatch):
    monkeypatch.setattr(cast, "_dir", lambda cid: tmp_path)
    people = [{"name": "Cường"}, {"name": "Bà Tư"}]
    assert cutout_scene.named(1, "Cường (áo trắng)", people) and cutout_scene.named(1, "Bà Tư", people)
    assert not cutout_scene.named(1, "village man in the queue", people)


def test_without_the_depth_model_the_3d_boxes_hide_people(tmp_path, monkeypatch):
    from PIL import Image

    monkeypatch.setattr(cutout_scene, "depth_model", lambda: tmp_path / "none.onnx")
    Image.new("RGB", (64, 48)).save(tmp_path / "plate.png")
    assert cutout_scene.disparity(tmp_path / "plate.png") is None


def test_the_people_take_part_of_the_places_colour():
    from PIL import Image

    fg = Image.new("RGBA", (60, 60), (0, 0, 0, 0))
    fg.paste((200, 200, 200, 255), (10, 10, 50, 50))
    bg = Image.new("RGB", (60, 60), (100, 120, 140))
    out = cutout_scene.harmony(fg, bg)(fg)
    r, g, b, a = out.getpixel((30, 30))
    assert (r, g, b) == (165, 172, 179)   # 35 % of the way to the place's colour, not all of it
    assert out.getpixel((2, 2))[3] == 0                          # the clear part stays clear


def test_a_plate_that_drew_its_own_layout_is_told_from_one_that_kept_the_3d(tmp_path, monkeypatch):
    import numpy as np
    from PIL import Image

    W, H = cutout_scene.GRID
    near = np.tile(np.linspace(0, 1, H, dtype=np.float32)[:, None], (1, W))   # the ground, nearer down the frame
    near[120:416, 200:420] = .9                                                 # a counter running at the camera
    Image.fromarray((near * 255).astype(np.uint8)).save(tmp_path / "d.png")
    np.save(tmp_path / "kept.npy", near + .01 * np.random.default_rng(1).standard_normal(near.shape).astype(np.float32))
    own = near.copy()
    own[120:416, 200:420] = np.linspace(0, 1, H, dtype=np.float32)[120:416, None]   # ground where the 3D has it
    own[260:400, 0:260] = .95                                                   # a short counter across the frame
    np.save(tmp_path / "own.npy", own)
    monkeypatch.setattr(cutout_scene, "disparity", lambda p: tmp_path / f"{p}.npy")
    assert cutout_scene.layout_fit("kept", tmp_path / "d.png") >= cutout_scene.LAYOUT_FIT
    assert cutout_scene.layout_fit("own", tmp_path / "d.png") < cutout_scene.LAYOUT_FIT
