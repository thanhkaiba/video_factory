"""Tập 5 review (Fable, 2026-12-12): each fault found in the Flow prompt writer, the clip check and the staging, as a
test written before its fix, plus the two automatic checks that keep them from coming back: the staging check (the
storyboard's people and places) and the prompt check (every prompt before it is sent)."""
import json

from app import flow_check, flow_pack, prompt_check, staging_check

COUNTER = {"what": "worn plank counter", "x": 7.6, "y": 7.2, "w": 0.6, "d": 3.8, "h": 1}
BENCH = {"what": "low split-bamboo bench", "x": 9.6, "y": 3.7, "w": 2.2, "d": 0.4, "h": 0.4}
STALL = {"landmarks": [COUNTER, BENCH, {"what": "bamboo post", "x": 6, "y": 3, "w": 0.15, "d": 0.15, "h": 2.5}],
         "spots": {"tu_behind_counter": {"x": 8.5, "y": 7.6, "about": "Bà Tư behind the counter, middle"},
                   "caller_at_phone": {"x": 6.9, "y": 8.6, "about": "customer side, at the telephone end of the counter"},
                   "bench_seat": {"x": 9.6, "y": 4.2, "pose": "sit", "about": "on the low bamboo bench inside the stall"}},
         "cams": {"from_behind_counter": {"x": 9.6, "y": 7.8, "to_x": 2.0, "to_y": 10.5},
                  "from_road": {"x": 2.6, "y": 7.4, "to_x": 10.5, "to_y": 7.4}}}


def _scene(present, cam, view="", shot="medium", **kw):
    return {"shot": shot, "place": "stall", "staged": {"camera": cam, "view": view, "present": present, **kw}}


# --- B1, B6, B7, B8, B9: who stands on which side of the counter --------------------------------------------------

def test_a_bench_is_not_a_dividing_thing():
    # s079/s081: "The low split-bamboo bench runs across the near foreground between the camera and the people"
    sc = _scene([{"who": "Cường", "x": 7.0, "y": 7.9}, {"who": "Bà Tư", "x": 8.5, "y": 7.6}], {"x": 3.6, "y": 2.6})
    got = flow_pack.sides_words(sc, STALL, {}, ["Cường", "Bà Tư"])
    assert "bench" not in got and "counter" in got


def test_sides_are_named_by_the_place_not_by_the_camera():
    # s034: the plate was drawn from the customers' side while the staged camera stood behind the counter, so
    # "the camera's side" said the opposite of the picture; the keeper's spot names the sides instead
    sc = _scene([{"who": "Bà Tư", "x": 8.5, "y": 7.6}, {"who": "Cường", "x": 7.0, "y": 7.95},
                 {"who": "Bà Sửu", "x": 5.4, "y": 7.55}], {"x": 9.27, "y": 6.96, "dir": [-0.9, 0.4]},
                view="from_behind_counter")
    got = flow_pack.sides_words(sc, STALL, {}, ["Bà Tư", "Cường", "Bà Sửu"])
    assert "Cuong, Ba Suu stand in front of the worn plank counter;" in got
    assert "Ba Tu stands behind it" in got
    assert "The camera is behind the worn plank counter" in got     # the plate's own camera, behind it
    assert "camera's side" not in got


def test_a_person_at_the_edge_of_the_counter_has_a_side():
    # Ba Suu at x 7.3 holds the telephone at the counter's front edge (7.3-7.9): she was left out
    sc = _scene([{"who": "Bà Sửu", "x": 7.3, "y": 8.6}, {"who": "Bà Tư", "x": 8.5, "y": 7.6}], {"x": 2.6, "y": 7.4})
    got = flow_pack.sides_of(sc, STALL, {}, ["Bà Sửu", "Bà Tư"])
    assert got and got[0]["front"] == ["Bà Sửu"] and got[0]["behind"] == ["Bà Tư"]


def test_one_person_at_the_counter_is_told_their_side():
    # s040, s058, s060, s158: close shots of Ba Suu alone drew her inside the counter
    sc = _scene([{"who": "Bà Sửu", "x": 6.9, "y": 8.6}], {"x": 2.6, "y": 7.4}, shot="close")
    got = flow_pack.sides_words(sc, STALL, {}, ["Bà Sửu"])
    assert "Ba Suu stands in front of the worn plank counter, never behind it" in got


def test_someone_past_the_end_of_the_counter_is_not_put_beyond_it():
    # scene 130: Ba Tu sat on the bench at y 4.2, past the counter's end (5.3), and was said to be "beyond it"
    sc = _scene([{"who": "Bà Tư", "x": 9.6, "y": 3.0}, {"who": "Cường", "x": 7.0, "y": 7.9}], {"x": 2.6, "y": 7.4})
    got = flow_pack.sides_of(sc, STALL, {}, ["Bà Tư", "Cường"])
    assert all("Bà Tư" not in s["behind"] + s["front"] for s in got)


# --- B10: an insert borrows the shot before's picture only when it looks the same way -----------------------------

def test_an_insert_looking_elsewhere_keeps_its_own_picture():
    # s077: the bulb insert would have borrowed scene 74's picture, with the bulb behind that camera (124 degrees off)
    def sc(frame, d, shot="medium"):
        return {"shot": shot, "place": "stall", "staged": {"frame": frame, "time": "day",
                                                           "camera": {"x": 0, "y": 0, "dir": d, "hfov": 40}}}
    scenes = [sc("", [1, 0]), sc("insert", [-0.6, 0.8], "object")]
    assert flow_pack.same_place_before(scenes, 1) is None
    scenes = [sc("", [1, 0]), sc("insert", [0.99, 0.1], "object")]
    assert flow_pack.same_place_before(scenes, 1) == 0


# --- B11: a Character's marks are never cut mid-word -----------------------------------------------------------

def test_marks_are_cut_at_a_whole_clause():
    d = ("A 50-year-old Vietnamese man, tall and burly. Heavy square face, a thick black moustache. Salt-and-pepper hair "
         "cropped short and bristly, always bareheaded, the hair thinning at the crown and greying at the temples. "
         "He wears an old white short-sleeved shirt with one breast pocket, the collar frayed, the cuffs rolled twice, "
         "tucked into faded brown trousers with a cracked leather belt, the shirt yellowed at the collar from sweat.")
    got = flow_pack.marks(d)
    assert got.count("(") == got.count(")")
    assert got.endswith("seen from behind") or got.endswith("black")
    assert not got.rstrip().endswith(("from", "the", "of", "a", "with"))


# --- B12: only people in the frame are stood at a thing -----------------------------------------------------------

def test_an_empty_insert_stands_nobody_at_the_telephone():
    # s003: "No person appears in the frame; Cuong stands right at the black rotary-dial telephone"
    sc = {"video_prompt": "the receiver rests on the telephone", "staged": {"present": [
        {"who": "Cường", "faces": "black rotary-dial telephone"}]}}
    # Cuong is at the stall (present) but not in this insert's frame
    assert "stands right at" not in flow_pack.director(sc, {}, ["Cường"], framed=[])
    assert "stands right at" in flow_pack.director(sc, {}, ["Cường"], framed=["Cường"])


# --- B13: night is night whatever its case -------------------------------------------------------------------

def test_lowercase_night_wins_over_the_evening_fallback():
    # s056, s079, s081, s083: "dusk, the sky dimming" and "it is night: dark sky" in one prompt
    got = flow_pack.clip_light(["Shot 1: Must show: it is night: dark sky, lamplight."], "day 1 Sunday evening")
    assert "night" in got and "dusk" not in got


# --- B3, B4, B5: crowd plates ---------------------------------------------------------------------------------

def test_a_crowd_plate_places_people_from_the_shots_seen_from_its_own_side():
    # s141: the plate took scene 143 (from the road, the most people) for a clip whose picture is behind the counter
    near = {"staged": {"view": "from_behind_counter"}, "layout": [{"who": "Bà Tư", "x": 0.9, "size": 1.6, "facing": "back"}]}
    far = {"staged": {"view": "from_road"}, "layout": [{"who": "Bà Tư", "x": 0.5, "size": 0.7, "facing": "front"},
                                                      {"who": "Bà Sửu", "x": 0.3, "size": 0.7, "facing": "front"}]}
    got = flow_pack.crowd_spec([near, far], ["Bà Tư", "Bà Sửu"], {}, view="from_behind_counter")
    assert "with the back to the viewer" in got["Bà Tư"] and "Bà Sửu" not in got


def test_a_changed_crowd_spec_holds_its_plate(tmp_path):
    # s141: approved by name, the plate of the old spec stayed in use after the spec moved Ba Tu
    old = {"people": [{"who": "Bà Tư", "where": "outside"}], "plate": "p"}
    (tmp_path / "s141.json").write_text(json.dumps(old), encoding="utf-8")
    (tmp_path / "approved.json").write_text('["s141"]', encoding="utf-8")
    approved = flow_pack.load_approved(tmp_path)
    new = {"people": [{"who": "Bà Tư", "where": "inside"}], "plate": "p"}
    assert flow_pack.write_crowd_spec(tmp_path, "s141", new, approved)          # held
    assert not flow_pack.crowd_ok(approved, "s141", new)
    # the spec the plate was drawn from stays; the new one waits beside it for the plate to be drawn again
    assert json.loads((tmp_path / "s141.json").read_text(encoding="utf-8")) == old
    assert json.loads((tmp_path / "s141.pending.json").read_text(encoding="utf-8")) == new
    assert not flow_pack.write_crowd_spec(tmp_path, "s141", dict(old, clip="x"), approved)   # nothing drawn changed
    assert flow_pack.crowd_ok(approved, "s141", dict(old, clip="x"))


def test_a_painted_person_keeps_a_short_look():
    # B5: "Ba Tu is already painted", "Ba Suu is already painted": Flow could not tell which painted woman was which
    got = flow_pack.painted_words("Bà Tư", "A 62-year-old Vietnamese woman, short and plump. A brown-and-white checked "
                                  "headscarf. She wears a faded lilac blouse.", "lang_rom_crowd_s141")
    assert "Ba Tu (" in got and "checked headscarf" in got and "lilac blouse" in got and "exactly once" in got


# --- the clip check --------------------------------------------------------------------------------------------

def test_the_check_names_sides_by_the_place_and_flags_a_missing_person():
    exp = {"people": ["Bà Tư", "Cường"], "light": "day", "insert": False, "close": False, "on": "",
           "sides": [{"what": "counter", "front": ["Cường"], "behind": ["Bà Tư"]}]}
    seen = [{"frame": 0, "counts": [{"what": "black rotary-dial telephone", "n": 1}], "light": "day", "place_ok": True,
             "people": [{"who": "Cuong", "side": "behind", "hair": "grey"}]}]          # no clothes key: no KeyError
    got = " | ".join(flow_check.judge(exp, seen, {}))
    assert "cuong đứng sai phía counter" in got and "thiếu ba tu" in got
    ok = [{"frame": 0, "counts": [{"what": "black rotary-dial telephone", "n": 1}], "light": "day", "place_ok": True,
           "people": [{"who": "Cuong", "side": "front", "hair": "grey"}, {"who": "Ba Tu", "side": "behind", "hair": "covered"}]}]
    assert flow_check.judge(exp, ok, {}) == []
    close = dict(exp, close=True, on="Cường")   # a close shot needs only its subject
    assert flow_check.judge(close, [dict(ok[0], people=ok[0]["people"][:1])], {}) == []


def test_a_person_past_the_counters_end_or_on_an_unsure_side_is_a_fault():
    # s020 (owner, 2026-12-12): Cuong stood beside the counter's open end (inside the stall to the eye), then beyond it
    exp = {"people": ["Bà Tư", "Cường"], "light": "day", "insert": False, "close": False, "on": "",
           "sides": [{"what": "counter", "front": ["Cường"], "behind": ["Bà Tư"]}]}
    fr = {"frame": 0, "counts": [{"what": "black rotary-dial telephone", "n": 1}], "light": "day", "place_ok": True,
          "people": [{"who": "Cuong", "side": "end", "hair": "grey"}, {"who": "Ba Tu", "side": "behind", "hair": "covered"}]}
    assert "cuong đứng sai phía counter (thấy 'end'" in " | ".join(flow_check.judge(exp, [fr], {}))
    fr["people"][0]["side"] = "unsure"
    assert "không rõ cuong đứng phía nào counter" in " | ".join(flow_check.judge(exp, [fr], {}))
    assert "'end' = standing past the end of the counter" in flow_check.brief(dict(exp, place="stall"), {})
    assert "end" in flow_check.SCHEMA["properties"]["frames"]["items"]["properties"]["people"]["items"]["properties"]["side"]["enum"]


def test_plate_layout_follows_the_floor_plan_and_a_mirrored_picture_is_caught():
    # along_counter was painted mirrored (road and counter swapped); from_behind_counter had the telephone at the far
    # left where the plan has it beside Cuong (2026-12-12)
    plan = {"landmarks": [{"what": "packed-earth road", "x": 5.0, "y": 8.0, "h": 0.2}, {"what": "worn plank counter", "x": 7.6, "y": 8.0, "h": 1},
                          {"what": "bamboo post", "x": 6, "y": 3, "h": 2.5}, {"what": "bamboo post", "x": 6, "y": 11, "h": 2.5},
                          {"what": "palm-thatch roof", "x": 9, "y": 7, "h": 0.7, "z": 2.4},
                          {"what": "harvested rice field", "x": 3, "y": 9, "h": 0.05}]}
    exp = flow_check.plate_layout(plan, {"x": 7.0, "y": 4.0, "to_x": 7.0, "to_y": 11.0})
    # the roof (overhead), the field (flat ground) and the two posts (which is which?) are not judged: by size, no words
    assert set(exp) == {"packed-earth road", "worn plank counter"}
    assert exp["packed-earth road"] < 0 < exp["worn plank counter"]         # facing +y: the road at the left
    assert flow_check.plate_faults(exp, {"packed-earth road": 0.2, "worn plank counter": 0.8}) == []
    got = flow_check.plate_faults(exp, {"packed-earth road": 0.8, "worn plank counter": 0.2})
    assert got == ["ngược phía so với sơ đồ: packed-earth road phải ở bên trái worn plank counter"]
    assert flow_check.plate_faults(exp, {"packed-earth road": 0.8, "worn plank counter": -1}) == []   # not in it


def test_the_prompt_says_nobody_stands_past_the_counters_end_and_the_check_wants_it():
    # the "# dividers:" line flow_pack writes from its own side sentences names what is checked
    body = ("# scenes: 1-1\n# props: \n# dividers: worn plank counter\n"
            "Cuong stands in front of the worn plank counter, on the packed-earth road side; Ba Tu stands behind it; "
            "nobody crosses it, and there is only one worn plank counter.")
    assert any("past its end" in f for f in prompt_check.faults(body, []))
    fixed = body.replace("nobody crosses it,", "nobody crosses it or stands past either end of it,")
    assert not any("past its end" in f for f in prompt_check.faults(fixed, []))
    # s031b: "the road is behind the camera" is no divider; only the header's names are checked
    cam = "# scenes: 1-1\n# props: \n# dividers: \nThe packed-earth road is behind the camera, never behind her."
    assert prompt_check.faults(cam, []) == []
    # the same for a fence between two yards (the a/b sentence)
    plan = {"landmarks": [{"what": "bamboo fence", "x": 5, "y": 5, "w": 0.1, "d": 6, "h": 1.2, "z": 0, "divides": True}], "spots": {}}
    sc = {"place": "yard", "staged": {"camera": {"x": 5, "y": 0, "to_x": 5, "to_y": 9}, "present": [{"who": "An", "x": 4, "y": 5}, {"who": "Binh", "x": 6, "y": 5}]}}
    words = flow_pack.sides_words(sc, plan, {}, ["An", "Binh"])
    assert "past either end of it" in words and "only one bamboo fence" in words


def test_the_telephone_far_from_the_one_staged_at_it_is_caught():
    # s020: the telephone across the counter from Cuong, by his hand in s004 (owner, 2026-12-12)
    exp = {"people": ["Cường"], "light": "day", "insert": False, "close": False, "on": "", "sides": [], "at": [["Cường", "black rotary-dial telephone"]]}
    fr = {"frame": 0, "counts": [{"what": "black rotary-dial telephone", "n": 1}], "light": "day", "place_ok": True,
          "people": [{"who": "Cuong", "side": "none", "hair": "grey", "by_thing": "no"}]}
    assert "cuong đứng xa black rotary-dial telephone" in " | ".join(flow_check.judge(exp, [fr], {}))
    fr["people"][0]["by_thing"] = "yes"
    assert flow_check.judge(exp, [fr], {}) == []
    assert "Cuong must stand by the black rotary-dial telephone" in flow_check.brief(dict(exp, place="stall"), {})


def test_a_prop_someone_stands_at_needs_the_words_any_prop():
    # the "# props:" line flow_pack writes from the floor plan; a telephone, a kettle, a bicycle alike (owner, 2026-12-12)
    for prop in ("black rotary-dial telephone", "dented aluminium kettle", "black bicycle"):
        head = f"# scenes: 20-21\n# language: vi\n# props: {prop}\n"
        body = "Cuong talks to Ba Tu."
        assert any(f"stands at the {prop}" in f for f in prompt_check.faults(head + body, []))
        ok = body + f" Cuong stands right at the {prop}, close enough to touch it."
        assert not any("stand right at it" in f for f in prompt_check.faults(head + ok, []))
    # a prompt written before the props were checked is said to be old, never passed
    assert any("no '# props:' line" in f for f in prompt_check.faults("# scenes: 1-2\nCuong talks.", []))
    # digits: a Vietnamese line only; a Japanese clip keeps them
    vi = '# scenes: 1-1\n# props: \nCuong says in Vietnamese: "Năm 1991."'
    assert any("digits" in f for f in prompt_check.faults(vi, []))
    ja = '# scenes: 1-1\n# language: ja\n# props: \nKenji says in Japanese: "1991年"'
    assert not any("digits" in f for f in prompt_check.faults(ja, []))


# --- the staging check: the storyboard's people before any picture is drawn -----------------------------------

def test_staging_check_finds_a_customer_behind_the_counter_and_one_person_twice():
    # scene 39: "stooped old village man" at (8.5, 7.6), Ba Tu's place; and two labels for one old man
    sc = {"place": "stall", "staged": {"present": [
        {"who": "Bà Tư", "x": 8.6, "y": 6.4}, {"who": "stooped old village man", "x": 8.5, "y": 7.6},
        {"who": "Cường", "x": 4.2, "y": 5.0}, {"who": "Cường (áo trắng)", "x": 5.0, "y": 6.0}]}}
    got = " | ".join(staging_check.faults(sc, STALL, {}))
    assert "stooped old village man" in got and "keeper" in got
    assert "Cường" in got and "twice" in got


def test_staging_check_finds_someone_inside_the_counter_and_a_stand_in_like_a_character():
    sc = {"place": "stall", "staged": {"present": [{"who": "village man", "x": 7.6, "y": 8.0},
                                                   {"who": "Cường", "x": 6.5, "y": 7.0}]}}
    looks = {"Cường": "A 50-year-old man, a thick black moustache, grey hair.",
             "Người làng 4": "A 38-year-old man, a thick black moustache, black hair parted to the side."}
    got = " | ".join(staging_check.faults(sc, STALL, {"village man": "Người làng 4"}, looks))
    assert "inside the worn plank counter" in got
    assert "Người làng 4" in got and "moustache" in got


# --- the prompt check: every prompt before it goes to Flow -----------------------------------------------------

def test_prompt_check_catches_the_tap5_prompt_faults():
    text = ("# cast: lang_rom_char_cuong, lang_rom_char_ba_tu, lang_rom_char_hanh\n"
            "@lang_rom_char_cuong is Cuong (grey hair, wears a white shirt, the same clothes seen from ). "
            "Light in every shot: dusk, the sky dimming. Must show: it is night: dark sky. "
            "No person appears in the frame. Cuong stands right at the telephone. "
            "The young man behind her presses his palm over one ear. "
            "Ba Tu is already painted in @lang_rom_crowd_s141: draw Ba Tu exactly as this description: x. "
            'Cuong says in Vietnamese: "Năm 1991 rồi." Only these 2 people appear: Cuong, Ba Tu, Hanh; no other people.')
    got = " | ".join(prompt_check.faults(text, ["lang_rom_char_cuong", "lang_rom_char_cuong_ao_trang",
                                                "lang_rom_char_ba_tu", "lang_rom_char_hanh", "lang_rom_crowd_s141"]))
    for bit in ("cut off", "young man", "night and dusk", "No person appears", "3 Characters", "Only these 2",
                "1991", "painted"):
        assert bit in got, bit


def test_prompt_check_passes_a_clean_prompt():
    text = ("# cast: lang_rom_char_cuong\n@lang_rom_char_cuong is Cuong (grey hair, the same hair colour seen from "
            "behind). Light in every shot: night, dark sky. Cuong stands in front of the worn plank counter, never "
            "behind it or past either end of it. "
            'Cuong says in Vietnamese: "Năm một nghìn chín trăm chín mươi mốt." Only these 1 people appear: Cuong; '
            "no other people.")
    assert prompt_check.faults(text, ["lang_rom_char_cuong"]) == []


def test_a_villager_with_a_characters_moustache_never_stands_in_beside_him():
    # s066: Nguoi lang 4 (thick black moustache) stood in for "village man in the queue" beside Cuong (thick black
    # moustache) and the owner took him for Cuong with black hair
    sb = {"cast": [{"name": "Cường", "description": "A 50-year-old man, a thick black moustache, grey hair."}],
          "scenes": [{"staged": {"present": [{"who": "Cường"}, {"who": "village man in the queue"}]}}]}
    pool = [{"name": "Người làng 4", "woman": False, "age": 45, "look": "A 45-year-old man, a thick black moustache."},
            {"name": "Người làng 2", "woman": False, "age": 50, "look": "A 50-year-old man, clean-shaven, a flat cap."}]
    got = flow_pack.stand_ins(sb, 1, pool, looks={"Cường": sb["cast"][0]["description"]})
    assert got["village man in the queue"] == "Người làng 2"


def test_flow_pack_refuses_to_finish_with_faults(tmp_path):
    # the checks run every time the prompts are written; a fault stops the run unless the owner lets it through
    (tmp_path / "prompts").mkdir()
    (tmp_path / "prompts" / "s001.txt").write_text("# cast: a\nThe young man waves. Only these 1 people appear: A; x.",
                                                   encoding="utf-8")
    got = flow_pack.lint(tmp_path, staging=[{"scene": 39, "faults": ["X stands behind the counter"]}])
    assert got["prompts"]["s001"] and got["staging"][0]["scene"] == 39
    assert json.loads((tmp_path / "lint.json").read_text(encoding="utf-8"))["prompts"]["s001"]


# --- the stager (sets._apply_stage), where scene 39's and scenes 56-96's faults were made -------------------------

def test_a_second_person_at_a_spot_is_put_beside_it_not_inside_the_counter():
    # scenes 56-96: the villager given caller_at_phone (6.9, 8.6) after Ba Suu was nudged 0.6 m east, to (7.5, 8.6),
    # inside the counter (7.3-7.9)
    from app import sets
    at = sets.beside(STALL, (6.9, 8.6), 1)
    assert not (7.3 < at[0] < 7.9 and 5.3 < at[1] < 9.1)
    assert at[0] < 7.3                         # still on the customers' side
    assert abs(at[0] - 6.9) + abs(at[1] - 8.6) <= 0.7


def test_one_person_in_two_outfits_is_one_person_on_the_floor():
    # scenes 56-96: "Cường" and "Cường (áo trắng)" both stood at the stall
    from app import sets
    people = {"Cường": {"who": "Cường", "x": 4.2, "y": 5.0}}
    sets.one_body(people, "Cường (áo trắng)")
    assert "Cường" not in people


def test_a_person_put_in_by_the_stager_never_takes_the_keepers_spot():
    from app import sets
    free = sets.free_spots(STALL, "Bà Sửu", [])
    assert "tu_behind_counter" not in free and "caller_at_phone" in free
    assert "tu_behind_counter" in sets.free_spots(STALL, "Bà Tư", [])


def test_prompt_check_reads_a_crowd_folder_with_lists_in_it(tmp_path):
    # approved.json and its backups are lists, not crowd specs
    (tmp_path / "prompts").mkdir()
    (tmp_path / "crowd").mkdir()
    (tmp_path / "crowd" / "approved.before.json").write_text('["s001"]', encoding="utf-8")
    (tmp_path / "crowd" / "s001.json").write_text('{"upload": "lang_rom_crowd_s001"}', encoding="utf-8")
    (tmp_path / "prompts" / "s001.txt").write_text("# cast: a\n@lang_rom_crowd_s001 is the place.", encoding="utf-8")
    assert prompt_check.check_dir(tmp_path) == {}


def test_a_common_noun_becomes_the_one_person_it_can_mean():
    # s038 "the young man behind her", s020 "the old man in indigo": Flow drew a stranger for each
    looks = {"Hạnh": "A 23-year-old Vietnamese woman.", "Bà Tư": "A 62-year-old Vietnamese woman.",
             "Cường": "A 50-year-old Vietnamese man."}
    got = flow_pack.name_people("The young woman smiles; the old woman nods at the man.", ["Hạnh", "Bà Tư", "Cường"], looks)
    assert got == "Hanh smiles; Ba Tu nods at Cuong."
    # two who fit: left as it is, for the prompt check to stop
    two = flow_pack.name_people("the woman nods", ["Hạnh", "Bà Tư"], looks)
    assert two == "the woman nods"


def test_the_prompt_check_does_not_take_the_customers_side_for_a_person():
    assert prompt_check.faults("# cast: a\nCuong stands in front of the counter, on the customers' side, never "
                               "past either end of it.", []) == []


def test_a_reference_not_uploaded_is_caught():
    # (a name that is the start of a longer one is the sender's business: gen.py picks the whole name)
    got = prompt_check.faults("# cast: a\n@lang_rom_char_cuong is Cuong. @lang_rom_char_tu is Ba Tu.",
                              ["lang_rom_char_cuong", "lang_rom_char_cuong_ao_trang"])
    assert got == ["@lang_rom_char_tu is not among the uploaded references"]


def test_every_shot_of_a_clip_says_the_clips_one_light():
    # s056: the clip's light was night, shot 2's checks still said "it is dusk: dim sky"
    shots = ["Shot 1: Must show: it is night: the background is dark.", "Shot 2: Must show: it is dusk: dim sky, a bulb."]
    got = flow_pack.one_light(shots, flow_pack.clip_light(shots, ""))
    assert "dusk" not in " ".join(got) and got[1].count("it is night") == 1


# --- round 2 (Fable, 720d7db) ------------------------------------------------------------------------------------

def test_one_body_keeps_the_outfit_name_whichever_comes_last():
    # N1: re-staging turned scene 64's "Cường (áo trắng)" into a plain "Cường" on the stool
    from app import sets
    people = {"Cường (áo trắng)": {"who": "Cường (áo trắng)", "x": 5, "y": 6}}
    assert sets.one_body(people, "Cường") == "Cường (áo trắng)" and list(people) == ["Cường (áo trắng)"]
    people = {"Cường": {"who": "Cường", "x": 5, "y": 6}}
    assert sets.one_body(people, "Cường (áo trắng)") == "Cường (áo trắng)" and "Cường" not in people


def test_the_stager_counts_an_outfit_name_as_the_person_wanted():
    from app import sets
    assert sets.wanted_here("Cường", {"Cường (áo trắng)": {}})
    assert not sets.wanted_here("Bà Tư", {"Cường (áo trắng)": {}})


def test_no_camera_words_when_the_plate_and_the_shot_stand_on_different_sides():
    # N2 s034: "seen past Ba Tu's shoulder" and "the counter is between the camera and Ba Tu" in one shot
    sc = _scene([{"who": "Bà Tư", "x": 8.5, "y": 7.6}, {"who": "Cường", "x": 7.0, "y": 7.9}],
                {"x": 9.48, "y": 8.53, "dir": [-1, 0]}, view="from_road", over="Bà Tư")
    got = flow_pack.sides_words(sc, STALL, {}, ["Bà Tư", "Cường"])
    assert "between the camera" not in got and "The camera is" not in got
    assert "behind it" in got


def test_sides_are_named_by_things_not_by_people():
    # N5: "the customers' side" is itself a common noun for people
    sc = _scene([{"who": "Bà Tư", "x": 8.5, "y": 7.6}, {"who": "Cường", "x": 7.0, "y": 7.9}], {"x": 2.6, "y": 7.4})
    plan = dict(STALL, landmarks=STALL["landmarks"] + [
        {"what": "bamboo shelf of clay jars", "x": 11.6, "y": 7.2, "w": 0.45, "d": 3, "h": 1.4},
        {"what": "packed-earth road", "x": 2.5, "y": 7, "w": 5, "d": 14, "h": 0.2}])
    got = flow_pack.sides_words(sc, plan, {}, ["Bà Tư", "Cường"])
    assert "customers" not in got and "keeper" not in got
    assert "packed-earth road side" in got and "bamboo shelf of clay jars side" in got


def test_crowd_approval_follows_where_people_stand_not_the_wording(tmp_path):
    # N3: 8 approved plates lost their approval because the side sentence was reworded
    spec = {"people": [{"who": "Bà Tư", "where": "on the right"}], "plate": "p", "light": "x",
            "sides_of": [{"what": "counter", "front": [], "behind": ["Bà Tư"]}], "sides": "old words"}
    (tmp_path / "s009.json").write_text(json.dumps(spec), encoding="utf-8")
    approved = flow_pack.load_approved(tmp_path)          # a plain list on disk: hashed from the spec it was drawn from
    (tmp_path / "approved.json").write_text('["s009"]', encoding="utf-8")
    approved = flow_pack.load_approved(tmp_path)
    assert flow_pack.crowd_ok(approved, "s009", dict(spec, sides="new words"))
    assert not flow_pack.crowd_ok(approved, "s009", dict(spec, people=[{"who": "Bà Tư", "where": "on the left"}]))
    # plan() never edits the approvals
    flow_pack.write_crowd_spec(tmp_path, "s009", dict(spec, people=[]), approved)
    assert "s009" in json.loads((tmp_path / "approved.json").read_text(encoding="utf-8"))


def test_a_crowd_plate_holds_only_people_seen_from_its_side():
    # N4 s141: Ba Suu, only in shot 3 from the road, was painted into the plate behind the counter
    near = {"staged": {"view": "v1", "present": [{"who": "Bà Tư"}]}, "layout": [{"who": "Bà Tư", "x": 0.9}]}
    far = {"staged": {"view": "v2", "present": [{"who": "Bà Sửu"}]}, "layout": [{"who": "Bà Sửu", "x": 0.3}]}
    assert flow_pack.crowd_people([near, far], ["Bà Tư", "Bà Sửu"], {}, "v1") == ["Bà Tư"]


def test_naming_reads_the_build_from_the_body_sentence_only():
    # N5 s004: "the thin old man" became Nguoi lang 2, who is short with a paunch and a thin goatee
    looks = {"Người làng 2": "A 66-year-old Vietnamese man, short with a small round paunch. A thin wispy white goatee.",
             "Ông Khoát": "A 58-year-old Vietnamese man, tall and very thin, bony."}
    got = flow_pack.name_people("the thin old man waits", ["Người làng 2", "Ông Khoát"], looks)
    assert got == "Ong Khoat waits"   # thin in his build, 58: old; Nguoi lang 2's "thin" is his goatee
    assert flow_pack.name_people("The burly man waits", ["Cường", "Hạnh"],
                                 {"Cường": "A 50-year-old Vietnamese man, tall and burly.",
                                  "Hạnh": "A 23-year-old Vietnamese woman."}) == "Cuong waits"


def test_prompt_check_catches_the_nouns_it_let_through():
    for t in ("The big man nods.", "The burly man waits.", "the village man laughs", "a stooped old man coughs",
              "the young woman's hand", "A man walks."):
        assert prompt_check.faults("# cast: a\n" + t, []), t
    assert prompt_check.faults("# cast: a\ndraw Ba Tu exactly as this description: A 62-year-old Vietnamese woman.", []) == []


def test_the_clip_check_does_not_miss_people_in_an_insert_nor_count_a_stranger_twice():
    # N7: a hands insert reported "thiếu ba tu"; a far Cuong called "unknown" gave a stranger and a missing Cuong
    exp = {"people": ["Bà Tư", "Cường"], "light": "day", "insert": True, "close": False, "on": "", "sides": []}
    fr = {"frame": 0, "counts": [{"what": "black rotary-dial telephone", "n": 1}], "light": "day", "place_ok": True, "people": []}
    assert flow_check.judge(exp, [fr], {}) == []
    exp = dict(exp, insert=False)
    fr = dict(fr, people=[{"who": "Ba Tu", "side": "none"}, {"who": "unknown", "side": "none", "clothes": "white shirt"}])
    got = flow_check.judge(exp, [fr], {})
    assert len(got) == 1 and "cuong" in got[0]


def test_staging_check_finds_two_people_on_one_spot_and_a_missing_subject():
    sc = {"place": "stall", "staged": {"on": "Cường (áo trắng)", "present": [
        {"who": "Lâm", "x": 7.0, "y": 7.3}, {"who": "stooped old village man", "x": 7.0, "y": 7.3}]}}
    got = " | ".join(staging_check.faults(sc, STALL, {}))
    assert "same spot" in got and "Cường (áo trắng)" in got and "not present" in got


def test_a_pinned_stand_in_is_kept():
    # N6: Tập 5 keeps Nguoi lang 4 in the queue (s005, s009, s062, s070 have him); the new rule is for later episodes
    sb = {"cast": [{"name": "Cường", "description": "A 50-year-old man, a thick black moustache."}],
          "stand_in_pin": {"village man in the queue": "Người làng 4"},
          "scenes": [{"staged": {"present": [{"who": "Cường"}, {"who": "village man in the queue"}]}}]}
    pool = [{"name": "Người làng 4", "woman": False, "age": 45, "look": "a thick black moustache"},
            {"name": "Người làng 2", "woman": False, "age": 50, "look": "clean-shaven"}]
    assert flow_pack.stand_ins(sb, 1, pool)["village man in the queue"] == "Người làng 4"


def test_staging_check_trusts_the_directors_own_words_and_pins():
    # scene 140: "before the soot-dark bamboo shelf of clay jars, stands Bà Sửu" - inside on purpose
    sc = {"place": "stall", "image_prompt": "Left of middle, before the soot-dark bamboo shelf of clay jars, stands Bà Sửu.",
          "staged": {"present": [{"who": "Bà Sửu", "x": 8.5, "y": 7.6}, {"who": "Bà Tư", "x": 8.3, "y": 8.4}]}}
    # the shelf is a thing of the keeper's side in the plan: words naming it put her there (no shelf word list)
    shelf = dict(STALL, landmarks=STALL["landmarks"] + [
        {"what": "soot-dark bamboo shelf of clay jars", "x": 11.6, "y": 7.2, "w": 0.45, "d": 3, "h": 1.4, "z": 0.6}])
    assert staging_check.faults(sc, shelf, {}) == []
    assert staging_check.faults(sc, STALL, {}) != []                 # a shelf the plan does not have is no excuse
    # scene 86: the shot is on Thinh at the mine's telephone, drawn by the director's picture, not at the stall
    away = {"place": "stall", "image_prompt": "Thịnh at the mine office telephone.",
            "staged": {"on": "Thịnh", "present": []}}   # as the storyboard has it: nobody staged at the stall
    assert staging_check.faults(away, STALL, {}, {"Thịnh": "A 27-year-old man."}) == []
    # a stand-in the owner kept (stand_in_pin) is not flagged again for looking like a Character
    sc = {"place": "stall", "staged": {"present": [{"who": "village man", "x": 5, "y": 7}, {"who": "Cường", "x": 4, "y": 6}]}}
    looks = {"Cường": "a thick black moustache", "Người làng 4": "a thick black moustache"}
    assert staging_check.faults(sc, STALL, {"village man": "Người làng 4"}, looks, pinned={"village man"}) == []


# --- round 3 (Fable, 1903526) ------------------------------------------------------------------------------------

def test_a_side_is_named_by_the_nearest_thing_in_the_place_not_by_what_lies_beyond_it():
    # the paddy at the plan's edge named the keeper's side in 31 prompts that also say "no water anywhere";
    # the shelf of jars (z 0.6, it stands on its legs) is the thing behind Ba Tu
    plan = dict(STALL, landmarks=STALL["landmarks"] + [
        {"what": "packed-earth road", "x": 2.5, "y": 7, "w": 5, "d": 14, "h": 0.2, "z": 0},
        {"what": "bamboo shelf of clay jars", "x": 11.6, "y": 7.2, "w": 0.45, "d": 3, "h": 1.4, "z": 0.6},
        {"what": "palm-thatch roof", "x": 9, "y": 7, "w": 7.4, "d": 9, "h": 0.7, "z": 2.4},
        {"what": "flooded rice paddy", "x": 13.4, "y": 7, "w": 1.2, "d": 14, "h": 0.02, "z": 0}])
    lm = flow_pack.dividers(plan)[0]
    assert flow_pack.side_thing(plan, lm, 1) == "bamboo shelf of clay jars"
    assert flow_pack.side_thing(plan, lm, -1) == "packed-earth road"


def test_a_subject_missing_from_a_busy_scene_is_found_even_with_a_picture_prompt():
    # scene 64 with Cuong removed: the scene has an image_prompt like every staged scene, the check said nothing
    sc = {"place": "stall", "image_prompt": "Over the shoulder of Ba Tu, Cuong in his white shirt, Ba Suu beside him.",
          "staged": {"on": "Cường (áo trắng)", "present": [{"who": "Bà Tư", "x": 8.5, "y": 7.6},
                                                            {"who": "Bà Sửu", "x": 6.7, "y": 7.3}]}}
    assert any("not present" in f for f in staging_check.faults(sc, STALL, {}, {"Cường": "A 50-year-old man."}))
    # an away shot is still fine: scene 86, Thinh alone at the mine's telephone, nobody staged at the stall
    away = {"place": "stall", "image_prompt": "Head-and-shoulders view of exactly one person, Thịnh, at the mine.",
            "staged": {"on": "Thịnh", "present": []}}
    assert staging_check.faults(away, STALL, {}, {"Thịnh": "A 27-year-old man."}) == []
    assert flow_pack.away_shot(away, "Thịnh", []) and not flow_pack.away_shot(sc, "Cường (áo trắng)", ["Bà Tư", "Bà Sửu"])


def test_the_keeper_is_known_from_the_storyboard_when_the_plan_names_nobody():
    # a new plan's keeper spot says only "the seller's place": Mrs Lee, there in every scene, is its keeper; a
    # customer put there once is the fault scene 39 had (Opus review, 2026-12-12)
    plan = {"landmarks": [{"what": "shop counter", "x": 5, "y": 5, "w": 0.6, "d": 4, "h": 1, "z": 0, "divides": True}],
            "spots": {"seller": {"x": 6, "y": 5, "about": "the seller's place", "keeper": True},
                      "buyer": {"x": 4, "y": 5, "about": "in front", "keeper": False}}}
    sb = {"sets": {"plans": {"shop": plan}}, "scenes": [
        {"place": "shop", "staged": {"present": [{"who": "Mrs Lee", "x": 6, "y": 5}, {"who": "Tom", "x": 4, "y": 5}]}}
        for _ in range(3)] + [
        {"place": "shop", "staged": {"present": [{"who": "Mrs Lee", "x": 6, "y": 4}, {"who": "Tom", "x": 6, "y": 6}]}}]}
    known = staging_check.keepers(sb, {})
    assert known == {"shop": {"Mrs Lee"}}
    assert staging_check.faults(sb["scenes"][0], plan, {}, known=known["shop"]) == []
    got = staging_check.faults(sb["scenes"][3], plan, {}, known=known["shop"])
    assert got == ["Tom stands behind the shop counter, the keeper's side (the seller's place)"]
    # a plan whose keeper spot names the keeper is never guessed at: Tom behind the counter in 3 of 4 scenes stays a fault
    named = dict(plan, spots={**plan["spots"], "seller": {"x": 6, "y": 5, "about": "Mrs Lee behind the counter", "keeper": True}})
    wrong = {"sets": {"plans": {"shop": named}}, "cast": [{"name": "Mrs Lee"}, {"name": "Tom"}], "scenes": [
        {"place": "shop", "staged": {"present": [{"who": "Tom", "x": 6, "y": 5}]}} for _ in range(3)]}
    assert staging_check.keepers(wrong, {}) == {}
    assert staging_check.faults(wrong["scenes"][0], named, {}) == [
        "Tom stands behind the shop counter, the keeper's side (Mrs Lee behind the counter)"]
    # a far thing named in passing is no excuse: "at the road, watching the shelf"
    sc = dict(sb["scenes"][3], image_prompt="Tom waits at the road, watching the jars on the shelf.")
    shelf = dict(plan, landmarks=plan["landmarks"] + [{"what": "shelf of jars", "x": 7.5, "y": 5, "w": 0.4, "d": 3, "h": 1.4, "z": 0.6}])
    assert staging_check.faults(sc, shelf, {}, known={"Mrs Lee"}) != []



def test_a_keeper_who_moves_about_behind_the_counter_is_still_the_keeper():
    # Bà Tư is on her spot in a third of her stall scenes and elsewhere behind the counter in the rest (Opus round 3)
    plan = {"landmarks": [{"what": "shop counter", "x": 5, "y": 5, "w": 0.6, "d": 4, "h": 1, "z": 0, "divides": True}],
            "spots": {"seller": {"x": 6, "y": 5, "about": "Another seller's place behind the counter", "keeper": True}}}
    spots = [(6, 5), (6.5, 4), (7, 6), (6, 5), (6.8, 3.6), (7.2, 5.5)]
    sb = {"sets": {"plans": {"shop": plan}}, "cast": [{"name": "Mrs Lee"}, {"name": "An"}],
          "scenes": [{"place": "shop", "staged": {"present": [{"who": "Mrs Lee", "x": x, "y": y}]}} for x, y in spots]}
    assert staging_check.keepers(sb, {}) == {"shop": {"Mrs Lee"}}   # "An" is not inside "Another"
    # a name without diacritics in the plan's words is a name: nothing is guessed
    named = dict(plan, spots={"seller": {"x": 6, "y": 5, "about": "Ba Tu behind the counter", "keeper": True}})
    sb2 = dict(sb, sets={"plans": {"shop": named}}, cast=[{"name": "Bà Tư"}])
    assert staging_check.keepers(sb2, {}) == {}



def test_keepers_of_an_old_plan_and_of_a_cast_in_another_script():
    # an old plan has no `keeper` flag: its keeper spot is the one its words put "behind" (as keeper_side reads it)
    plan = {"landmarks": [{"what": "shop counter", "x": 5, "y": 5, "w": 0.6, "d": 4, "h": 1, "z": 0}],
            "spots": {"seller": {"x": 6, "y": 5, "about": "the seller behind the counter"},
                      "buyer": {"x": 4, "y": 5, "about": "in front of the counter"}}}
    scenes = [{"place": "shop", "staged": {"present": [{"who": "Mrs Lee", "x": 6, "y": y}]}} for y in (5, 5.2, 4)]
    sb = {"sets": {"plans": {"shop": plan}}, "cast": [{"name": "Mrs Lee"}, {"name": "健二"}], "scenes": scenes}
    assert staging_check.keepers(sb, {}) == {"shop": {"Mrs Lee"}}   # 健二 folds to nothing: no empty name matches all
    named = dict(plan, spots={"seller": {"x": 6, "y": 5, "about": "健二 behind the counter"}})
    assert staging_check.keepers(dict(sb, sets={"plans": {"shop": named}}), {}) == {}



def test_a_long_landmark_is_placed_by_the_part_the_camera_sees():
    # the 14 m road runs from beside the camera far past the picture's edge: its centre is behind-left, its seen part
    # is at the left of the picture (Opus round 4)
    road = {"what": "packed-earth road", "x": 2.5, "y": 7, "w": 5, "d": 14, "h": 0.2, "z": 0}
    cam = {"x": 4.0, "y": 1.0, "to_x": 4.0, "to_y": 12.0}   # facing +y, the road along its left
    got = flow_check.plate_layout({"landmarks": [road]}, cam)
    assert -40 < got["packed-earth road"] < 0
    behind = {"x": 4.0, "y": 13.5, "to_x": 4.0, "to_y": 20.0}   # the road wholly behind the camera
    assert "packed-earth road" not in flow_check.plate_layout({"landmarks": [road]}, behind)
