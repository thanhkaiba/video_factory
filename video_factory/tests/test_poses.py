import json

from app import cutout_scene, poses


def test_the_director_gives_each_person_a_pose_and_names_what_must_be_seen():
    sb = {"sets": {"plans": {"stall": {"landmarks": [{"what": "worn plank counter", "x": 7.6, "y": 7.2, "w": .6, "d": 3.8, "h": 1}]}}},
          "scenes": [{"narration": "Mỗi cuộc gọi, bà Tư tính bằng một nén hương.", "setup": "stall|along", "props": ["the black telephone"],
                      "staged": {"present": [{"who": "Bà Tư"}, {"who": "Cường"}]}}]}
    asked = []

    def ask(system, user, schema, max_tokens=0):
        asked.append(json.loads(user))
        return {"poses": [{"scene": 0, "who": "Bà Tư", "beats": [{"at": .1, "pose": "hands_together", "face": "neutral", "look": "Cường"},
                                                                 {"at": .6, "pose": "hands_together", "face": "surprised", "look": "Cường"}]},
                          {"scene": 0, "who": "Cường", "beats": [{"at": 0, "pose": "phone", "face": "worried", "look": "ahead"}]}],
                "props": [{"scene": 0, "what": "incense stick", "look": "a thin burning incense stick in a small clay holder",
                           "height_m": .25, "on": "counter", "near": "Bà Tư"}]}
    assert poses.set_poses(sb, [0], ask=ask) == 1
    sc = sb["scenes"][0]
    assert poses.pose_of(sc, "Cường (áo trắng)") == "phone" and poses.pose_of(sc, "a stranger") == "stand"
    tu = poses.beats_of(sc, "Bà Tư")
    assert [b["at"] for b in tu] == [0.0, .6] and tu[1]["face"] == "surprised"     # the first beat starts the scene
    assert poses.beats_of(sc, "a stranger") == [{"at": 0.0, "pose": "stand", "face": "neutral", "look": "ahead"}]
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


def test_a_cut_out_keeps_its_main_parts_and_a_prop_is_keyed_off_its_backdrop():
    from PIL import Image, ImageDraw
    a = Image.new("L", (200, 400), 0)
    d = ImageDraw.Draw(a)
    d.rectangle((60, 40, 140, 380), fill=255)     # the person
    d.rectangle((0, 0, 30, 20), fill=255)         # a corner of roof cut out with him
    got = poses.main_parts(a)
    assert got.getpixel((100, 200)) == 255 and got.getpixel((10, 10)) == 0

    pic = Image.new("RGB", (100, 300), (250, 250, 250))
    ImageDraw.Draw(pic).line((50, 20, 50, 280), fill=(150, 60, 30), width=3)   # a thin incense stick
    k = poses.key_alpha(pic)
    assert k.getpixel((50, 150)) == 255 and k.getpixel((10, 150)) == 0


def test_an_insert_on_a_thing_is_drawn_from_the_plate_standing_on_what_holds_it():
    marks = [{"what": "palm-thatch roof", "x": 9, "y": 7, "w": 7.4, "d": 9, "h": .7, "z": 2.4},
             {"what": "worn plank counter", "x": 7.6, "y": 7.2, "w": .6, "d": 3.8, "h": 1, "z": 0},
             {"what": "black rotary-dial telephone", "x": 7.6, "y": 8.7, "w": .25, "d": .3, "h": .18, "z": 1}]
    sb = {"sets": {"plans": {"stall": {"landmarks": marks}}},
          "scenes": [{"setup": "stall|along", "staged": {"frame": "insert", "on": "black rotary-dial telephone", "present": [{"who": "Bà Tư"}]}},
                     {"setup": "stall|along", "staged": {"frame": "insert", "on": "Bà Tư", "present": [{"who": "Bà Tư"}]}}]}
    w = cutout_scene.insert_words(sb, 0)
    assert "standing on the worn plank counter" in w and "roof" not in w and "Nobody" in w
    assert cutout_scene.insert_words(sb, 1) is None     # a look at her hands: not the plate's
