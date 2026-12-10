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

    def fake_talk(sb_, sc, picture, audio, joints, out, log, box=None):
        assert box == [10, 10, 50, 60]
        out.write_bytes(b"lp")
        return True
    monkeypatch.setattr(cutout_scene, "jobs", fake_jobs)
    monkeypatch.setattr(cutout_scene, "render", fake_render)
    monkeypatch.setattr(cutout_scene, "compose", fake_compose)
    monkeypatch.setattr(rig, "talk", fake_talk)
    monkeypatch.setattr(rig, "_seconds", lambda wav: 3.0)
    monkeypatch.setattr(lipsync, "speech", lambda text: (0.0, 1.0))
    logs = []
    made = cutout_scene.make({"id": 1}, sb, [0, 1, 2, 3], tmp_path, lambda i: tmp_path / f"pic{i}.png",
                             lambda i: tmp_path / f"a{i}.wav", lambda i: tmp_path / f"clip{i}.mp4", "16:9", logs.append)
    assert set(asked["items"]) == {0, 2}   # (no look at hands, nothing unstaged)
    assert made == [0]
    assert (tmp_path / "clip0.mp4").read_bytes() == b"talk" and (tmp_path / "pic0.png").exists()
    assert not (tmp_path / "clip2.mp4").exists() and any("a stranger" in m for m in logs)
