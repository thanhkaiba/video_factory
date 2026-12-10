from app import acting


def _sb():
    return {"scenes": [
        {"acting": {"Bà Sửu": "roaring laughter, mouth wide open, eyes squeezed to slits"}, "speakers": []},
        {"acting": {"Cường (áo trắng)": "shouting, brows knotted"}, "speakers": ["Cường"]},
        {"acting": None},
    ]}


def test_the_director_notes_become_sliders_once_and_a_speaker_keeps_his_mouth():
    asked = []

    def ask(system, user, schema, max_tokens=0):
        asked.append(user)
        return {"faces": [{"scene": 0, "who": "Bà Sửu", "smile": 3, "eyes": -30, "mouth": 30, "eyebrow": 0, "wink": 0,
                           "pupil_y": 0, "eee": 0, "woo": 0},
                          {"scene": 1, "who": "Cường (áo trắng)", "smile": 0, "eyes": -4, "mouth": 25, "eyebrow": -7,
                           "wink": 0, "pupil_y": 0, "eee": 0, "woo": 0}]}

    sb = _sb()
    assert acting.set_faces(sb, ask=ask) == 2
    assert acting.sliders(sb["scenes"][0], "Bà Sửu") == {"smile": 1.3, "eyes": -10.0, "mouth": 30.0}   # kept in range
    assert acting.sliders(sb["scenes"][1], "Cường") == {"eyes": -4.0, "eyebrow": -7.0, "mouth": acting.SPEAKER_MOUTH}   # his
    # words move his mouth: only set a little open
    assert acting.sliders(sb["scenes"][2], "Bà Tư") == {}
    assert acting.set_faces(sb, ask=ask) == 0 and len(asked) == 1   # notes unchanged: not asked again
    sb["scenes"][0]["acting"]["Bà Sửu"] = "a sly smirk"
    acting.set_faces(sb, ask=ask)
    assert len(asked) == 2 and '"scene": 1' not in asked[1]   # only the changed scene


def test_a_listener_looks_at_the_one_speaking_with_the_directors_face():
    from app import cutout_scene

    heads = {"Cường (áo trắng)": [100, 100, 200, 200], "Bà Tư": [600, 100, 700, 200], "Bà Sửu": [140, 400, 160, 420]}
    sc = {"speakers": ["Cường"], "delivery": "sad", "staged": {"on": "Bà Tư"},
          "face_sliders": {"_of": "x", "Bà Tư": {"smile": .4}, "Cường (áo trắng)": {"eyebrow": -5.0}}}
    j = {"talk": ["Cường (áo trắng)"]}
    items = cutout_scene.face_items(j, sc, heads, ["Bà Tư", "Cường (áo trắng)"])
    assert [x["who"] for x in items] == ["Cường (áo trắng)", "Bà Tư"]          # the speaker first; Bà Sửu's face too small
    assert items[0]["speaks"] and items[0]["preset"]["eyebrow"] == -5.0 and items[0]["preset"]["smile"] == -.5   # sad
    assert "pupil_x" not in items[0]["preset"]
    assert items[1]["preset"] == {"smile": .4, "pupil_x": -cutout_scene.GAZE}   # he is to her left
    # nobody speaks: the eyes go to the one the shot is on
    items = cutout_scene.face_items({"talk": []}, {**sc, "speakers": []}, heads, ["Bà Tư", "Cường (áo trắng)"])
    assert {x["who"]: x["preset"].get("pupil_x") for x in items} == {"Bà Tư": None, "Cường (áo trắng)": cutout_scene.GAZE}


def test_a_face_is_animated_in_its_own_crop_made_big():
    from app import cutout_scene

    at, scale = cutout_scene.face_crop([923, 416, 1049, 511], (1344, 768))   # Bà Sửu small in the demo's scene 11
    assert at[0] <= 923 and at[2] >= 1049 and at[1] <= 416 and at[3] >= 511
    assert at[2] - at[0] == at[3] - at[1] and at[2] <= 1344 and at[3] <= 768
    assert (at[2] - at[0]) * scale >= cutout_scene.FACE_SIDE - 1
    at, scale = cutout_scene.face_crop([231, 217, 1111, 620], (1344, 768))   # a close-up: the whole height, not enlarged
    assert at[3] - at[1] == 768 and scale == 1.0
