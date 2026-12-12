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
    assert "Cuong, Ba Suu stand in front of the worn plank counter, on the customers' side" in got
    assert "Ba Tu stands behind it, on the keeper's side" in got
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
    assert "Ba Suu stands in front of the worn plank counter, on the customers' side, never behind it" in got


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


def test_a_changed_crowd_spec_loses_its_approval(tmp_path):
    # s141: approved by name, the plate drawn from the old spec stayed in use after the spec changed
    (tmp_path / "s141.json").write_text(json.dumps({"people": [{"who": "Bà Tư", "where": "outside"}], "plate": "p"}))
    approved = {"s141"}
    flow_pack.write_crowd_spec(tmp_path, "s141", {"people": [{"who": "Bà Tư", "where": "inside"}], "plate": "p"}, approved)
    assert "s141" not in approved
    approved = {"s141"}
    flow_pack.write_crowd_spec(tmp_path, "s141", {"people": [{"who": "Bà Tư", "where": "inside"}], "plate": "p",
                                                  "clip": "x"}, approved)
    assert "s141" in approved   # nothing that is drawn changed


def test_a_painted_person_keeps_a_short_look():
    # B5: "Ba Tu is already painted", "Ba Suu is already painted": Flow could not tell which painted woman was which
    got = flow_pack.painted_words("Bà Tư", "A 62-year-old Vietnamese woman, short and plump. A brown-and-white checked "
                                  "headscarf. She wears a faded lilac blouse.", "lang_rom_crowd_s141")
    assert "Ba Tu (" in got and "checked headscarf" in got and "lilac blouse" in got and "exactly once" in got


# --- the clip check --------------------------------------------------------------------------------------------

def test_the_check_names_sides_by_the_place_and_flags_a_missing_person():
    exp = {"people": ["Bà Tư", "Cường"], "light": "day", "insert": False, "close": False, "on": "",
           "sides": [{"what": "counter", "front": ["Cường"], "behind": ["Bà Tư"]}]}
    seen = [{"frame": 0, "telephones": 1, "counters": 1, "light": "day", "place_ok": True,
             "people": [{"who": "Cuong", "side": "behind", "hair": "grey"}]}]          # no clothes key: no KeyError
    got = " | ".join(flow_check.judge(exp, seen, set()))
    assert "cuong đứng sai phía counter" in got and "thiếu ba tu" in got
    ok = [{"frame": 0, "telephones": 1, "counters": 1, "light": "day", "place_ok": True,
           "people": [{"who": "Cuong", "side": "front", "hair": "grey"}, {"who": "Ba Tu", "side": "behind", "hair": "covered"}]}]
    assert flow_check.judge(exp, ok, set()) == []
    close = dict(exp, close=True, on="Cường")   # a close shot needs only its subject
    assert flow_check.judge(close, [dict(ok[0], people=ok[0]["people"][:1])], set()) == []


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
            "behind). Light in every shot: night, dark sky. Cuong stands in front of the worn plank counter. "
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
    assert prompt_check.faults("# cast: a\nCuong stands in front of the counter, on the customers' side.", []) == []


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
