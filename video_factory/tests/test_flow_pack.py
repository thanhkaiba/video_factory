from pathlib import Path

from app import flow_pack, prompt_check


def _sc(text, place="A|x", speakers=None):
    return {"narration": text, "setup": place, "speakers": speakers or []}


def test_spoken_line_is_timed_with_its_numbers_read_out():
    # "1991" is four words when said; a spoken line gets its lead-in time
    sc = _sc("Chiều chủ nhật năm 1991.", speakers=["Cường"])
    words = len("Chiều chủ nhật năm một nghìn chín trăm chín mươi mốt".split())
    sp = flow_pack.speech()                                   # the app's default language: Vietnamese
    assert sp["code"] == "vi" and sp["unit"] == "words"
    assert flow_pack.seconds_of(sc, None) == round(words / sp["rate"] + 0.8, 2)
    # a language counted in characters, its digits kept (no Vietnamese spelling): Japanese
    ja = {"code": "ja", "name": "Japanese", "unit": "characters", "rate": 6.0, "accent": "Japanese"}
    assert flow_pack.seconds_of(_sc("今日は 1991 年", speakers=["A"]), None, sp=ja) == round(len("今日は1991年") / 6.0 + 0.8, 2)
    assert flow_pack.seconds_of(_sc("Ừ."), None) == 2.0


def test_clips_break_at_a_new_place_and_at_the_length_cap():
    sb = {"scenes": [_sc("một hai ba bốn năm"), _sc("một hai ba"), _sc("một", "B|y"), _sc(" ".join(["từ"] * 40), "B|y")]}
    got = flow_pack.groups(sb, 1, 1, 4, 10.0, Path("nowhere"), flow_narrates=True)
    assert got == [[0, 1], [2], [3]]


def test_a_villager_plays_two_labels_never_seen_together():
    pool = [{"name": "Người làng 2", "woman": False, "age": 62}, {"name": "Người làng 4", "woman": False, "age": 38}]
    sb = {"cast": [], "scenes": [
        {"staged": {"present": [{"who": "village man in the queue"}, {"who": "stooped old village man"}]}},
        {"staged": {"present": [{"who": "village man in the queue"}]}},
        {"staged": {"present": [{"who": "post office worker"}]}}]}
    got = flow_pack.stand_ins(sb, 999, pool)
    assert got["village man in the queue"] != got["stooped old village man"]
    assert set(got) == {"village man in the queue", "stooped old village man", "post office worker"}


def test_a_clip_casts_only_who_the_camera_sees():
    # Tập 5's telephone insert named the four people at the stall as "the only people who appear"
    people = [{"who": "A", "x": 5, "y": 0}, {"who": "B", "x": -5, "y": 0}, {"who": "C", "x": 5, "y": 1}]
    cam = {"x": 0, "y": 0, "dir": [1, 0], "hfov": 40}
    insert = {"shot": "object", "staged": {"frame": "insert", "camera": cam, "present": people}}
    assert flow_pack._in_frame(insert, {}) == []
    medium = {"shot": "medium", "staged": {"frame": "medium", "camera": cam, "present": people, "on": "A"}}
    assert flow_pack._in_frame(medium, {}) == ["A", "C"]          # B stands behind the camera
    over = {"shot": "over_shoulder", "staged": {"frame": "over_shoulder", "camera": cam, "present": people, "on": "A", "over": "B"}}
    assert flow_pack._in_frame(over, {}) == ["A", "B", "C"]       # the shoulder in the near foreground counts


def test_only_two_people_go_in_as_characters_the_rest_in_words():
    order = ["Cuong", "Ba Suu", "Nguoi lang 4", "Ba Tu"]
    # Cuong speaks; the others are seen as often; Ba Tu has the most lines in the episode
    got = flow_pack.pick_refs(order, {"Cuong": 2}, {"Cuong": 2}, {x: 2 for x in order},
                              weight={"Ba Tu": 30, "Ba Suu": 12, "Nguoi lang 4": 3})
    assert got == ["Cuong", "Ba Tu"]
    assert len(flow_pack.pick_refs(order, {}, {}, {})) == flow_pack.MAX_CHARS
    seen = flow_pack.described("Ba Suu", "A 70-year-old woman. ", True)
    assert "no reference picture" in seen and seen.endswith("A 70-year-old woman.")
    heard = flow_pack.described("Lam", "", False, "deep slow voice")
    assert "never seen" in heard and "deep slow voice" in heard


def test_the_crowd_stands_where_the_widest_layout_puts_them():
    stand_in = {"village man in the queue": "Nguoi lang 4"}
    close = {"layout": [{"who": "Cuong", "x": 0.5, "size": 3.0, "facing": "right"}]}
    wide = {"layout": [{"who": "Ba Tu", "x": 0.9, "size": 0.5, "facing": "left"},
                       {"who": "village man in the queue", "x": 0.5, "size": 0.7, "facing": "front", "pose": "sit"}]}
    got = flow_pack.crowd_spec([close, wide], ["Ba Tu", "Nguoi lang 4"], stand_in)
    assert got["Ba Tu"] == "standing, on the right, farther back, small in the picture, turned to the left"
    assert got["Nguoi lang 4"] == "sitting, in the middle, in the middle distance, facing the viewer"


def test_a_still_scene_is_no_clip_and_a_made_clip_stays_as_it_was():
    sb = {"scenes": [{"setup": "stall|a", "narration": "một hai ba"}, {"setup": "stall|a", "narration": "một hai ba", "still": True},
                     {"setup": "stall|a", "narration": "một hai ba"}, {"setup": "stall|a", "narration": "một hai ba", "still": True},
                     {"setup": "stall|a", "narration": "một hai ba"}]}
    from pathlib import Path
    got = flow_pack.groups(sb, 1, 1, 5, 30.0, Path("nowhere"), pinned=[[3]])
    assert got == [[0], [2], [3], [4]]     # scene 2 is a still; scene 4 was made as a clip before it became one
    assert flow_pack.stills(sb, 1, 5, pinned=[[3]]) == [1]


def test_a_person_placed_under_two_names_counts_once():
    assert flow_pack.one_each(["Bà Sửu", "Cường (áo trắng)", "Cường", "Hạnh"]) == ["Bà Sửu", "Cường (áo trắng)", "Hạnh"]
    assert flow_pack.one_each(["Cường", "Hạnh"]) == ["Cường", "Hạnh"]


def test_people_painted_into_the_place_are_never_the_characters():
    got = flow_pack.crowd_note("crowd_s005", ["Nguoi lang 4", "Ba Suu"], ["Cuong", "Ba Tu"])
    assert got.startswith("@crowd_s005 is the place with Nguoi lang 4, Ba Suu already in it")
    assert "none of them is Cuong or Ba Tu, who look only like their own references." in got
    assert flow_pack.crowd_note("c", ["A"], []).endswith("with their own faces and clothes. ")


def test_a_look_alike_is_never_painted_next_to_a_character():
    tu, suu = "A 72-year-old Vietnamese woman, thin.", "A 55-year-old Vietnamese woman, short and stocky."
    assert flow_pack.look_alike(tu, suu)
    assert not flow_pack.look_alike("A 62-year-old Vietnamese man, short.", suu)
    assert not flow_pack.look_alike("A 24-year-old Vietnamese woman.", suu)
    assert not flow_pack.look_alike("", suu)


def test_a_characters_hair_is_said_in_every_clip():
    d = ("A 50-year-old Vietnamese man, tall and burly. Heavy square face, a thick black moustache. "
         "Salt-and-pepper hair cropped short and bristly, always bareheaded. An old white shirt.")
    got = flow_pack.marks(d)
    assert got.startswith("grey hair cropped short and bristly") and "a thick black moustache" in got
    assert "the same hair colour seen from behind, the hair on the head is grey, never black, only the moustache black; wears an old white shirt, the same clothes seen from behind" in got
    assert "square face" not in got
    assert flow_pack.marks("A 9-year-old boy in a red shirt.") == ""


def test_a_characters_clothes_are_said_for_a_back_view():
    # s123: Cuong (ao may o) seen from behind got a grey long-sleeved shirt
    d = ("A 50-year-old Vietnamese man. Salt-and-pepper hair cropped short. A thin white sleeveless cotton undershirt "
         "with a scooped neck, showing thick bare arms, its hem tucked into dark brown trousers, black rubber sandals.")
    assert "wears a thin white sleeveless cotton undershirt with a scooped neck, showing thick bare arms" in flow_pack.marks(d)


def test_people_are_never_put_far_off_from_the_place_picture():
    got = flow_pack.same_depth("the young woman far behind him stays still; Ba Tu small in the background waits, "
                               "a cart in the far distance")
    assert got == "the young woman behind him stays still; Ba Tu in the background waits, a cart in the distance"
    assert flow_pack.same_depth("Ba Tu sits small and far back on the right") == "Ba Tu sits on the right"


def test_a_place_pictures_view_is_read_from_its_description():
    d = ("Bà Tư's tea stall, from the packed-earth road, looking east into the open front of the stall: the plank "
         "counter with the telephone. An open-sided village tea stall.")
    assert flow_pack.view_of(d) == "from the packed-earth road, looking east into the open front of the stall"
    assert flow_pack.view_of("Bà Tư's tea stall, Bà Tư's tea stall, seen looking west from inside it") == "seen looking west from inside it"


def test_the_first_shot_also_keeps_the_place_pictures_view():
    import inspect
    from video_factory.app import flow_pack
    src = inspect.getsource(flow_pack)
    # s060: a close-up first shot was drawn in front of village houses, not the stall the place picture shows
    assert "if place_el and not place_note and plate_view.get(place_el)" in src
    assert "if shots and place_el and not place_note" not in src


def test_nobody_is_drawn_smaller_for_standing_behind():
    from video_factory.app.flow_pack import same_depth
    assert same_depth("Ba Suu smaller behind him on the left") == "Ba Suu behind him on the left"


def test_the_layout_decides_who_is_in_the_picture():
    # s085: a close-up of Cuong counted Hanh far behind him in the camera cone; s062: the insert of Cuong's wrist
    # shows Ba Suu beyond it in the layout
    people = [{"who": "Cuong (ao trang)", "x": 7, "y": 7.8}, {"who": "Hanh", "x": 4.6, "y": 6.6},
              {"who": "Ba Suu", "x": 6.7, "y": 7.3}]
    cam = {"x": 8.6, "y": 7.8, "dir": [-1, 0], "hfov": 30}
    close = {"shot": "close", "staged": {"frame": "close", "camera": cam, "present": people, "on": "Cuong (ao trang)"},
             "layout": [{"who": "Cuong (ao trang)"}, {"who": "Cuong"}]}
    assert flow_pack._in_frame(close, {}) == ["Cuong (ao trang)"]
    insert = {"shot": "object", "staged": {"frame": "insert", "camera": cam, "present": people, "on": "Cuong (ao trang)"},
              "layout": [{"who": "Ba Suu"}, {"who": "a stranger nobody staged"}]}
    assert flow_pack._in_frame(insert, {}) == ["Cuong (ao trang)", "Ba Suu"]


def test_a_shot_from_another_side_or_another_place_is_not_told_to_look_like_the_clip_picture():
    import inspect
    src = inspect.getsource(flow_pack.plan)
    # s085 shot 3 (from the road) was told to look the way the behind-the-counter picture does
    assert "own_el != place_el" in src
    # s085 shot 2: Thinh on the mine's telephone was staged at the empty stall
    assert "This shot is in another place" in src


def test_every_shot_of_a_clip_gets_the_same_light():
    # s088: shot 1 named no light and was drawn by day between two night shots
    shots = ["Shot 1: close-up on Cuong.", "Shot 2: Must show: It is night: dark background, his face lit warmly."]
    assert flow_pack.clip_light(shots, "day 1 Sunday evening").startswith(
        "Light in every shot, the same from the first frame to the last: night: dark background")
    assert "dusk" in flow_pack.clip_light(["Shot 1: Hue talks."], "day 1 Sunday evening")
    assert flow_pack.clip_light(["Shot 1: Hue talks."], "day 2 morning queue") == ""


def test_the_movement_line_leaves_where_people_stand_to_the_checks():
    # s156: "the man at the left edge" while the checks put Cuong at the right edge -> a stranger at the left edge
    got = flow_pack.no_sides("She nods to the man as she speaks, the man at the left edge stays still, the camera steady.")
    assert got == "She nods to the man as she speaks, the man stays still, the camera steady."
    assert flow_pack.no_sides("Hanh turned to the left lowers her eyes") == "Hanh turned to the left lowers her eyes"


def test_a_person_handling_a_thing_is_told_to_stand_at_it():
    # s110: Ba Tu lifts the receiver but stood mid-counter, the telephone at the far end -> a second receiver
    sc = {"video_prompt": "Bà Tư lifts the black receiver from the cradle up to her ear",
          "tests": [{"what": "Bà Tư holds the black telephone receiver", "must": True}],
          "staged": {"present": [{"who": "Bà Tư", "faces": "black rotary-dial telephone"},
                                 {"who": "Bà Tư", "faces": "west"}]}}
    got = flow_pack.at_thing(sc, ["Bà Tư"], lambda t: t)
    assert got == ["Bà Tư stands right at the black rotary-dial telephone, close enough to touch it; it is in the shot beside them"]
    sc["video_prompt"], sc["tests"] = "She chews her betel slowly", []
    assert flow_pack.at_thing(sc, ["Bà Tư"], lambda t: t) == []


def test_someone_staged_within_reach_of_the_telephone_is_told_so_in_every_shot():
    # Cuong stands 1 m from the stall's telephone in every stall scene; s020 never named the telephone, and the clip put
    # it across the counter from him while s004 had it by his hand (owner, 2026-12-12)
    plan = {"landmarks": [{"what": "worn plank counter", "x": 7.6, "y": 7.2, "w": 0.6, "d": 3.8, "h": 1},
                          {"what": "black rotary-dial telephone", "x": 7.6, "y": 8.7, "w": 0.25, "d": 0.3, "h": 0.15, "z": 1}]}
    sc = {"video_prompt": "Ba Suu juts her chin at Cuong's white shirt",
          "staged": {"present": [{"who": "Cường (áo trắng)", "x": 7.0, "y": 7.95, "faces": "Bà Sửu"},
                                 {"who": "Bà Tư", "x": 8.5, "y": 7.6}]}}
    got = flow_pack.at_thing(sc, ["Cường (áo trắng)", "Bà Tư"], lambda t: t, plan)
    assert got == ["Cường stands right at the black rotary-dial telephone, close enough to touch it; it is in the shot beside them"]
    assert flow_pack.at_thing(sc, ["Bà Tư"], lambda t: t, plan) == []       # not framed: not said
    assert flow_pack.at_thing(sc, ["Cường (áo trắng)"], lambda t: t) == []  # no plan, no word of it: as before
    # any prop, not only a telephone: a kettle within reach is said; a bamboo post is the building, never a prop
    plan["landmarks"] = [{"what": "dented aluminium kettle", "x": 7.4, "y": 8.2, "w": 0.3, "d": 0.25, "h": 0.25, "z": 1},
                         {"what": "bamboo post", "x": 7.1, "y": 7.9, "w": 0.15, "d": 0.15, "h": 2.5}]
    assert flow_pack.at_thing(sc, ["Cường (áo trắng)"], lambda t: t, plan) == [
        "Cường stands right at the dented aluminium kettle, close enough to touch it; it is in the shot beside them"]


def test_the_person_the_camera_looks_past_is_painted_near_the_camera():
    # s160: the plate put Hanh in the middle distance; the shot looks past her shoulder -> two Hanh
    scs = [{"layout": [{"who": "Hạnh", "x": 0.5, "size": 0.8, "facing": "back"}, {"who": "Bà Tư", "x": 0.2, "size": 0.8}],
            "staged": {"over": "Hạnh"}}]
    got = flow_pack.crowd_spec(scs, ["Hạnh", "Bà Tư"], {})
    assert got["Hạnh"] == "standing, on the right, close to the camera, seen from the waist up, with the back to the viewer"
    assert got["Bà Tư"] == "standing, on the left, in the middle distance"


def test_only_a_camera_moved_out_of_a_wall_keeps_the_clips_view():
    assert flow_pack.moved_view({"auto": "camera was in banyan canopy"})
    assert not flow_pack.moved_view({"auto": "rule a"})   # s009 shot 2: turned round over Ba Tu's shoulder
    assert not flow_pack.moved_view({})


def test_a_stale_over_is_not_said_once_the_staging_frame_is_wide():
    # s161: restaged to a wide view but "over" Hanh stayed -> "seen past Hanh's shoulder" and two Hanh
    import inspect
    src = inspect.getsource(flow_pack.plan)
    assert 'st.get("frame", "over_shoulder") == "over_shoulder"' in src


def test_a_counter_between_the_camera_and_the_people_is_said():
    # Tập 5 opening: from behind the tea stall's counter Flow put Cuong, then Ba Suu, on Ba Tu's side of it
    plan = {"landmarks": [{"what": "worn plank counter", "x": 7.6, "y": 7.2, "w": 0.6, "d": 3.8, "h": 1},
                          {"what": "bamboo post", "x": 6, "y": 3, "w": 0.15, "d": 0.15, "h": 2.5}]}
    present = [{"who": "Bà Tư", "x": 8.5, "y": 7.6}, {"who": "Cường", "x": 7.0, "y": 7.95}, {"who": "Bà Sửu", "x": 5.4, "y": 7.55}]
    behind = {"staged": {"camera": {"x": 8.6, "y": 7.86}, "present": present}}
    # a plan with no keeper's spot: the sides are only "one" and "the other", wherever the camera is
    got = flow_pack.sides_words(behind, plan, {}, ["Bà Tư", "Cường", "Bà Sửu"])
    assert "Ba Tu on one side of it, Cuong, Ba Suu on the other" in got
    keeper = dict(plan, spots={"tu": {"x": 8.5, "y": 7.6, "about": "Bà Tư behind the counter"}})
    across = flow_pack.sides_words(behind, keeper, {}, ["Cường", "Bà Sửu"])
    assert "Cuong, Ba Suu stand in front of the worn plank counter, never behind it" in across
    assert "The camera is behind the worn plank counter" in across
    assert flow_pack.sides_words(behind, plan, {}, ["Cường"]) == ""   # one person, no keeper's side to name
    assert flow_pack.sides_words(behind, None, {}, ["Bà Tư", "Cường"]) == ""


def test_grey_hair_is_not_lost_to_a_black_moustache():
    # Tập 5 s001 / s011: Flow drew grey-haired Cuong with black hair in close-ups
    got = flow_pack.marks("Heavy square face, a thick black moustache, salt-and-pepper hair cropped short and bristly.")
    assert "the hair on the head is grey, never black, only the moustache black" in got
    assert "never black" not in flow_pack.marks("Black hair parted to the side, a thick black moustache.")


def test_the_clip_check_flags_what_the_owner_saw():
    from app import flow_check
    exp = {"people": ["Bà Tư", "Cường (áo trắng)", "Bà Sửu"], "light": "dusk", "insert": False,
           "sides": [{"what": "counter", "behind": ["Bà Tư"], "front": ["Cường (áo trắng)", "Bà Sửu"]}],
           "once": ["telephone", "counter"]}
    seen = [{"frame": 0, "counts": [{"what": "telephone", "n": 2}, {"what": "counter", "n": 1}], "light": "day", "place_ok": True, "people": [
        {"who": "Ba Tu", "side": "behind", "hair": "covered", "clothes": "lilac"},
        {"who": "Ba Tu", "side": "front", "hair": "covered", "clothes": "lilac"},
        {"who": "Cuong", "side": "behind", "hair": "black", "clothes": "white shirt"},
        {"who": "Ba Suu", "side": "front", "hair": "grey-streaked", "clothes": "mustard blouse"},
        {"who": "unknown", "side": "front", "hair": "black", "clothes": "maroon blouse"}]}]
    got = " | ".join(flow_check.judge(exp, seen, {"cuong": "grey"}))
    for bit in ("thừa 1 người lạ", "ba tu xuất hiện hai lần", "2 cái telephone", "ban ngày", "cuong tóc đen (phải xám)",
                "cuong đứng sai phía counter"):
        assert bit in got, bit
    ok = [{"frame": 0, "counts": [{"what": "telephone", "n": 1}, {"what": "plank counter", "n": 1}], "light": "dusk", "place_ok": True, "people": [
        {"who": "Ba Tu", "side": "behind", "hair": "covered", "clothes": ""},
        {"who": "Cuong", "side": "front", "hair": "grey", "clothes": ""},
        {"who": "Ba Suu", "side": "front", "hair": "grey-streaked", "clothes": ""}]}]
    assert flow_check.judge(exp, ok, {"cuong": "grey"}) == []
    # a kettle drawn twice is caught the same way: whatever the plan has once
    two = [dict(ok[0], counts=[{"what": "kettle", "n": 2}])]
    assert "2 cái kettle" in " | ".join(flow_check.judge(dict(exp, once=["kettle"]), two, {}))


def test_hair_colour_comes_from_each_description():
    from app import flow_check
    chars = [{"who": "Cường (áo trắng)", "description": "A 60-year-old man, short grey hair, a thin face."},
             {"who": "Bà Sửu", "description": "A woman, grey-streaked black hair in a bun."},
             {"who": "Bà Tư", "description": "A woman, her hair always hidden under a brown headscarf."},
             {"who": "Hạnh", "description": "A young woman, long black hair."},
             {"who": "Ông Ba", "description": "An old man, silver hair."}]
    assert flow_check.hair_colours(chars) == {"cuong": "grey", "hanh": "black", "ong ba": "white"}
    fr = {"frame": 0, "light": "day", "place_ok": True, "people": [{"who": "Hanh", "side": "none", "hair": "grey", "clothes": ""},
                                                                   {"who": "Ong Ba", "side": "none", "hair": "grey", "clothes": ""}]}
    exp = {"people": ["Hạnh", "Ông Ba"], "light": "day", "insert": False, "sides": []}
    assert flow_check.judge(exp, [fr], flow_check.hair_colours(chars)) == ["khung 0: hanh tóc xám (phải đen)"]


def test_an_insert_keeps_the_place_picture_of_the_shot_before():
    # Tập 5 s003: the telephone right after Cuong shouted into it took another view and became a window ledge
    def sc(shot, frame="", place="stall", time="day 1"):
        return {"shot": shot, "place": place, "staged": {"frame": frame, "time": time}}
    scenes = [sc("medium"), sc("close"), sc("object", "insert")]
    assert flow_pack.same_place_before(scenes, 2) == 1
    assert flow_pack.same_place_before(scenes, 1) is None                       # not an insert
    assert flow_pack.same_place_before([sc("close", place="lane"), sc("object", "insert")], 1) is None
    assert flow_pack.same_place_before([sc("close", time="night"), sc("object", "insert")], 1) is None


# --- every rule from the plan and the channel, none fitted to Tập 5 (owner, 2026-12-12: "nhiều chỗ hardcode") ------

def test_place_rules_are_the_places_own_and_only_one_of_its_props():
    stall = {"never": "No asphalt road; the big banyan tree stays visible.",
             "landmarks": [{"what": "worn plank counter", "x": 7.6, "y": 7.2, "w": 0.6, "d": 3.8, "h": 1, "z": 0, "divides": True},
                           {"what": "black telephone", "x": 7.6, "y": 8.7, "w": 0.25, "d": 0.3, "h": 0.18, "z": 1, "divides": False},
                           {"what": "bamboo post", "x": 6, "y": 3, "w": 0.15, "d": 0.15, "h": 2.5, "z": 0, "divides": False},
                           {"what": "bamboo post", "x": 6, "y": 11, "w": 0.15, "d": 0.15, "h": 2.5, "z": 0, "divides": False},
                           {"what": "low kitchen doorway", "x": 0, "y": 2, "w": 0.16, "d": 0.9, "h": 1.6, "z": 0, "divides": False},
                           {"what": "bare hanging bulb", "x": 9, "y": 7, "w": 0.12, "d": 0.12, "h": 0.15, "z": 2, "divides": False}]}
    got = flow_pack.place_rules(stall)
    assert got == ("Absent from every shot: asphalt road; the big banyan tree stays visible. Only one of each: one worn plank counter, "
                   "one black telephone.")
    # another place says nothing of the stall: no road, no banyan, no water
    office = {"never": "", "landmarks": [{"what": "scarred desk", "x": 2, "y": 3, "w": 1.4, "d": 0.7, "h": 0.8, "z": 0}]}
    assert flow_pack.place_rules(office) == "Only one of each: one scarred desk."
    assert flow_pack.place_rules(None) == ""


def test_the_plans_own_divides_and_keeper_flags_win_over_shape_and_words():
    counter = {"what": "tall bar", "x": 5, "y": 5, "w": 0.6, "d": 4, "h": 1.6, "z": 0, "divides": True}
    bench = {"what": "long bench", "x": 2, "y": 2, "w": 3, "d": 0.4, "h": 1.0, "z": 0, "divides": False}
    plan = {"landmarks": [counter, bench],
            "spots": {"seller": {"x": 6, "y": 5, "about": "the seller's place", "keeper": True},
                      "buyer": {"x": 4, "y": 5, "about": "behind the queue", "keeper": False}}}
    assert flow_pack.dividers(plan) == [counter]               # a 1.6 m bar the shape rule would miss; the bench is not
    sign, about = flow_pack.keeper_side(plan, counter)
    assert sign > 0 and about == ["the seller's place"]          # "behind the queue" is a visitor's spot, not the keeper's


def test_language_and_accent_come_from_the_channel():
    sp = {"code": "en", "name": "English", "unit": "words", "rate": 2.5, "accent": "a soft Scottish accent", "narrator_preset": "Puck"}
    assert flow_pack.narrator_voice(sp)["preset"] == "Puck"
    assert "Scottish" in flow_pack.narrator_voice(sp)["describe"] and "Vietnam" not in flow_pack.narrator_voice(sp)["describe"]
    assert flow_pack.voice_of({"timbre": "man", "voice": "slow"}, {}, sp["accent"])["describe"] == "Speaks a soft Scottish accent. slow"
    assert "Vietnam" not in flow_pack.SOUND_TALK.format(lang="English") and "English" in flow_pack.SOUND_TALK.format(lang="English")
    assert "Vietnam" not in flow_pack.STYLE and "1991" not in flow_pack.STYLE


# --- Opus review of 866da5e (2026-12-12) ---------------------------------------------------------------------------

PHONE = {"what": "black rotary-dial telephone", "x": 7.6, "y": 8.7, "w": 0.25, "d": 0.3, "h": 0.18, "z": 1}


def test_someone_facing_a_prop_within_reach_is_put_at_it_whatever_the_shot_calls_it():
    # s058-s072: Ba Suu 1.6 m from the telephone holds "the receiver"; the shot never says "telephone"
    plan = {"landmarks": [PHONE]}
    sc = {"video_prompt": "Ba Suu presses the receiver to her ear",
          "staged": {"present": [{"who": "Bà Sửu", "x": 6.7, "y": 7.3, "faces": "black rotary-dial telephone"}]}}
    assert flow_pack.at_thing(sc, ["Bà Sửu"], lambda t: t, plan) == [
        "Bà Sửu stands right at the black rotary-dial telephone, close enough to touch it; it is in the shot beside them"]
    far = {"staged": {"present": [{"who": "Bà Sửu", "x": 2.0, "y": 2.0, "faces": "black rotary-dial telephone"}]}}
    assert flow_pack.at_thing(far, ["Bà Sửu"], lambda t: t, plan) == []   # looking at it across the room


def test_a_nameless_person_is_put_at_the_prop_as_the_one_who_plays_them():
    plan = {"landmarks": [PHONE]}
    sc = {"staged": {"present": [{"who": "village man in the queue", "x": 7.2, "y": 8.4}]}}
    got = flow_pack.at_thing(sc, ["Người làng 2"], lambda t: t, plan, {"village man in the queue": "Người làng 2"})
    assert got == ["Người làng 2 stands right at the black rotary-dial telephone, close enough to touch it; it is in the shot beside them"]


def test_someone_sitting_sits_beside_a_prop_and_is_never_tied_to_their_own_seat():
    stool = {"what": "wooden stool", "x": 7.0, "y": 9.6, "w": 0.35, "d": 0.35, "h": 0.45, "z": 0}
    plan = {"landmarks": [stool, PHONE]}
    sc = {"staged": {"present": [{"who": "Cường", "x": 7.0, "y": 9.55, "pose": "sit"}]}}
    assert flow_pack.at_thing(sc, ["Cường"], lambda t: t, plan) == [
        "Cường sits right beside the black rotary-dial telephone, close enough to touch it; it is in the shot beside them"]
    plan = {"landmarks": [stool]}
    assert flow_pack.at_thing(sc, ["Cường"], lambda t: t, plan) == []
    # s053: sitting on the bed he faces, the shot speaking of the bed: no "sits beside the bed"
    bed = {"what": "low split-bamboo bed", "x": 1, "y": 3.6, "w": 1.4, "d": 2, "h": 0.45, "z": 0}
    on_bed = {"video_prompt": "Cuong sits on the edge of the bed", "staged": {"present": [
        {"who": "Cường", "x": 1.2, "y": 3.0, "pose": "sit", "faces": "low split-bamboo bed"}]}}
    assert flow_pack.at_thing(on_bed, ["Cường"], lambda t: t, {"landmarks": [bed]}) == []


def test_the_plan_says_what_a_prop_is_a_bicycle_too():
    bike = {"what": "black bicycle", "x": 3, "y": 3, "w": 1.8, "d": 0.6, "h": 1.0, "z": 0, "divides": False, "prop": True}
    post = {"what": "bamboo post", "x": 9, "y": 9, "w": 0.15, "d": 0.15, "h": 2.5, "z": 0, "divides": False, "prop": False}
    plan = {"landmarks": [bike, post]}
    assert flow_pack.is_prop(bike) and not flow_pack.is_prop(post)
    assert flow_pack.near_prop(plan, 3.5, 3.0) is bike
    assert flow_pack.place_rules(plan) == "Only one of each: one black bicycle."
    pots = {"what": "soot-blackened aluminium pots", "x": 1, "y": 1, "w": 0.5, "d": 0.5, "h": 0.3, "z": 0.3}
    assert flow_pack.plural(pots["what"]) and flow_pack.place_rules({"landmarks": [pots]}) == ""
    assert flow_pack.noun("pair of wooden clogs") == "clogs" and flow_pack.noun("bamboo shelf of clay jars") == "shelf"


def test_the_clip_check_counts_by_the_things_noun_and_says_what_it_did_not_count():
    from app import flow_check
    exp = {"people": [], "light": "day", "insert": False, "sides": [], "once": ["black rotary-dial telephone", "worn plank counter"]}
    fr = {"frame": 0, "light": "day", "place_ok": True, "people": [], "counts": [{"what": "Telephone", "n": 2}]}
    got = " | ".join(flow_check.judge(exp, [fr], {}))
    assert "có 2 cái black rotary-dial telephone" in got and "AI không đếm worn plank counter" in got
    phone = dict(fr, counts=[{"what": "phone", "n": 2}, {"what": "counter", "n": 1}])
    assert flow_check.judge(exp, [phone], {}) == ["khung 0: có 2 cái black rotary-dial telephone (chỉ được một)"]
    assert all(not flow_check.same_thing(a, b) for a, b in (("pot", "teapot"), ("cup", "teacup"), ("lamp", "clamp"),
                                                            ("stool", "toadstool"), ("table", "vegetable")))
    assert flow_check.same_thing("phone", "telephone") and flow_check.same_thing("pots", "pot")
    close = dict(fr, counts=[])   # a close-up of a face: the place's things are not asked for
    assert flow_check.judge(dict(exp, close=True), [close], {}) == []


def test_hair_answers_are_read_as_one_colour():
    from app import flow_check
    assert [flow_check.hair_word(x) for x in ("Jet black.", "dark grey", "Gray", "silver")] == ["black", "grey", "grey", "white"]
    assert flow_check.hair_word("black hair with grey streaks") == "mixed"   # two colours: no judgement
    exp = {"people": ["Cường"], "light": "day", "insert": False, "sides": []}
    fr = {"frame": 0, "light": "day", "place_ok": True, "people": [{"who": "Cuong", "side": "none", "hair": "Jet black.", "clothes": ""}]}
    assert flow_check.judge(exp, [fr], {"cuong": "grey"}) == ["khung 0: cuong tóc đen (phải xám)"]
    chars = [{"who": "Lan", "description": "A girl in a white shirt with black hair tied with a red ribbon."}]
    assert flow_check.hair_colours(chars) == {"lan": "black"}


def test_a_prop_name_with_a_comma_or_bracket_is_one_prop():
    body = "# scenes: 1-1\n# dividers: \n# props: kettle, dented (old); stool\nAn stands right at the kettle, dented (old), close enough. An sits right beside the stool, close enough."
    assert prompt_check.faults(body, []) == []


def test_vietnamese_speech_and_narration_keep_tap5s_pace_from_languages_json():
    import json
    from app import config
    vi = json.loads((config.ROOT / "languages.json").read_text(encoding="utf-8"))["vi"]
    assert vi["video_units_per_sec"] == 2.8 and vi["narrator_units_per_sec"] == 3.2 and vi["strings"]["extra"] == "Người làng"
    sp = flow_pack.speech()
    assert sp["rate"] == 2.8 and sp["narrator_rate"] == 3.2
    assert flow_pack.seconds_of(_sc("một hai ba bốn năm sáu bảy tám chín mười"), None, sp=sp) == round(10 / 3.2 + 0.4, 2)


def test_a_big_thing_someone_faces_is_said_only_within_reach_of_it():
    # s118: "Ba Tu stands right at the dark plank front doors" 3.45 m from them; s169: the road 6 m away
    doors = {"what": "dark plank front doors", "x": 10, "y": 15.05, "w": 1.4, "d": 0.15, "h": 2.1, "z": 0.3}
    sc = {"video_prompt": "Ba Tu looks at the doors", "staged": {"present": [{"who": "Bà Tư", "x": 10, "y": 11.5, "faces": doors["what"]}]}}
    assert flow_pack.at_thing(sc, ["Bà Tư"], lambda t: t, {"landmarks": [doors]}) == []
    near = {"video_prompt": "Ba Tu pushes the doors", "staged": {"present": [{"who": "Bà Tư", "x": 10, "y": 14.5, "faces": doors["what"]}]}}
    assert len(flow_pack.at_thing(near, ["Bà Tư"], lambda t: t, {"landmarks": [doors]})) == 1


def test_a_stand_in_label_becomes_the_name_without_its_article():
    sc = {"tests": [{"what": "the village man in the queue is large at the left edge", "must": True}],
          "staged": {"present": []}}
    got = flow_pack.director(sc, {"village man in the queue": "Người làng 4", "middle-aged village man in the queue": "Người làng 2"},
                             ["Người làng 4"])
    assert "Nguoi lang 4 is large at the left edge" in got and "the Nguoi" not in got


def test_stand_in_labels_in_the_movement_words_lose_their_article():
    si = {"village man in the queue": "Người làng 4", "middle-aged village man in the queue": "Người làng 2"}
    got = flow_pack.stand_ins_named("Ba Tu and the middle-aged village man in the queue stand still", si)
    assert got == "Ba Tu and Nguoi lang 2 stand still"


def test_marks_never_leave_a_bracket_of_the_description_open():
    got = flow_pack.marks("A thin old man. A scuffed olive-green pith helmet (a rigid rounded dome, worn low), thin grey "
                          "hair showing at the temples under it. Faded khaki jacket.")
    assert got.count("(") == got.count(")")
    assert got.startswith("A scuffed olive-green pith helmet, thin grey hair")


def test_a_person_out_of_this_shot_but_in_another_shot_of_the_clip_is_said_to_be_just_outside_it():
    import inspect
    src = inspect.getsource(flow_pack.plan)
    assert "clip_framed" in src and "just outside this shot's frame" in src
