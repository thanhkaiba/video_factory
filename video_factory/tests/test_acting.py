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
    assert acting.sliders(sb["scenes"][0], "Bà Sửu") == {"smile": 1.0, "eyes": -12.0, "mouth": 30.0}   # kept in range
    assert "mouth" not in acting.sliders(sb["scenes"][1], "Cường (áo trắng)")   # his words move it
    assert acting.sliders(sb["scenes"][1], "Cường") == {"eyes": -4.0, "eyebrow": -7.0}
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
