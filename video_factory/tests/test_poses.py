import json

from app import cutout_scene, poses


def test_the_director_gives_each_person_a_pose_and_names_what_must_be_seen():
    sb = {"sets": {"plans": {"stall": {"landmarks": [{"what": "worn plank counter", "x": 7.6, "y": 7.2, "w": .6, "d": 3.8, "h": 1}]}}},
          "scenes": [{"narration": "Mỗi cuộc gọi, bà Tư tính bằng một nén hương.", "setup": "stall|along", "props": ["the black telephone"],
                      "staged": {"present": [{"who": "Bà Tư"}, {"who": "Cường"}]}}]}
    asked = []

    def ask(system, user, schema, max_tokens=0):
        asked.append(json.loads(user))
        return {"poses": [{"scene": 0, "who": "Bà Tư", "pose": "hands_together"}, {"scene": 0, "who": "Cường", "pose": "phone"}],
                "props": [{"scene": 0, "what": "incense stick", "look": "a thin burning incense stick in a small clay holder",
                           "height_m": .25, "on": "counter", "near": "Bà Tư"}]}
    assert poses.set_poses(sb, [0], ask=ask) == 1
    sc = sb["scenes"][0]
    assert poses.pose_of(sc, "Cường (áo trắng)") == "phone" and poses.pose_of(sc, "a stranger") == "stand"
    assert asked[0]["scenes"][0]["place_has"] == ["worn plank counter"]
    assert poses.set_poses(sb, [0], ask=ask) == 0          # the story unchanged: not asked again
    assert sc["shown"][0]["what"] == "incense stick"
    assert sc["props"] == ["the black telephone"]          # the writer's own list of names is left as it was


def test_a_prop_stands_on_its_thing_nearest_the_one_it_is_beside(tmp_path, monkeypatch):
    monkeypatch.setattr(poses, "prop_file", lambda cid, what, look: tmp_path / "p.png")
    (tmp_path / "p.png").write_bytes(b"x")
    plan = {"landmarks": [{"what": "worn plank counter", "x": 7.6, "y": 7.2, "w": .6, "d": 3.8, "h": 1}]}
    pr = {"what": "incense stick", "look": "l", "height_m": .25, "on": "counter", "near": "Bà Tư"}
    got = cutout_scene.prop_at(1, pr, plan, [{"who": "Bà Tư", "x": 8.5, "y": 7.6}])
    assert got["x"] == 7.8 and got["y"] == 7.6 and got["z"] == 1.0   # on the counter top, 10 cm in from her side
