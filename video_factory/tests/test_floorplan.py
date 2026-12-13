"""The floor plan turns into each shot's blocking: sides, sizes and who is in view follow from where the camera stands."""
import unittest

from app import floorplan

YARD = {"size": 20, "landmarks": [{"what": "the house", "x": 10, "y": 18, "w": 10, "d": 4, "h": 4},
                                  {"what": "the haystack", "x": 4, "y": 12, "w": 2, "d": 2, "h": 2}]}
# the camera at the gate (south), looking north at the house
GATE = {"x": 10, "y": 1, "to_x": 10, "to_y": 18}
# Bà Nhung sits on the west, Huệ stands on the east, facing each other; Cường sits by the tray
PEOPLE = [{"who": "Bà Nhung", "x": 8, "y": 10, "pose": "sit", "faces": "Huệ"},
          {"who": "Huệ", "x": 11, "y": 10, "pose": "stand", "faces": "Bà Nhung"},
          {"who": "Cường", "x": 9.5, "y": 11.5, "pose": "sit", "faces": "south"}]
TRAY = [{"what": "brass tray of food", "x": 9.5, "y": 10.6, "w": .7, "d": .7, "h": .15}]


def shot(**kw):
    return floorplan.frame(YARD, GATE, kw, PEOPLE, TRAY, 16 / 9, keep={"tray"})


def at(out, who):
    return next(f for f in out["people"] if f["who"] == who)


class FloorPlanTest(unittest.TestCase):
    def test_wide_from_the_gate(self):
        out = shot(frame="wide")
        self.assertEqual({f["who"] for f in out["people"]}, {"Bà Nhung", "Huệ", "Cường"})
        self.assertLess(at(out, "Bà Nhung")["x"], at(out, "Huệ")["x"])   # west is on the left seen from the south
        self.assertEqual(at(out, "Bà Nhung")["facing"], "right")
        self.assertEqual(at(out, "Huệ")["facing"], "left")
        self.assertEqual(at(out, "Cường")["facing"], "front")
        whats = [t["what"] for t in out["things"]]
        self.assertEqual(whats[0], "brass tray of food")   # the scene's own prop first
        self.assertIn("the house", whats)
        house = next(t for t in out["things"] if t["what"] == "the house")
        self.assertLess(house["y"] + house["h"], at(out, "Huệ")["feet"])   # the house stands behind them

    def test_close_shots_keep_the_sides(self):
        # over Huệ's shoulder and over the old woman's, the camera stays on the gate's side: she is always the left one
        a = shot(frame="over_shoulder", on="Bà Nhung", over="Huệ")
        b = shot(frame="over_shoulder", on="Huệ", over="Bà Nhung")
        self.assertGreater(at(a, "Huệ")["x"], at(a, "Bà Nhung")["x"])
        self.assertEqual(at(a, "Huệ")["facing"], "back")
        self.assertLess(at(b, "Bà Nhung")["x"], at(b, "Huệ")["x"])
        self.assertEqual(at(b, "Bà Nhung")["facing"], "back")
        self.assertIn(at(b, "Huệ")["facing"], ("front", "left"))

    def test_a_close_shot_is_large_and_level_with_a_seated_face(self):
        out = shot(frame="close", on="Bà Nhung")
        f = at(out, "Bà Nhung")
        self.assertGreater(f["size"], 1.2)
        self.assertAlmostEqual(f["x"], .5, delta=.05)
        self.assertEqual(out["camera"]["height"], floorplan.EYE["sit"])

    def test_someone_behind_the_camera_is_not_drawn(self):
        behind = [*PEOPLE, {"who": "Lâm", "x": 10, "y": .3, "pose": "stand", "faces": "north"}]
        out = floorplan.frame(YARD, GATE, {"frame": "wide"}, behind, TRAY, 16 / 9)
        self.assertNotIn("Lâm", {f["who"] for f in out["people"]})
        near = floorplan.frame(YARD, GATE, {"frame": "close", "on": "Huệ"}, behind, TRAY, 16 / 9)
        self.assertEqual([f["who"] for f in near["people"]], ["Huệ"])   # a close view leaves the others out of frame

    def test_check_finds_impossible_spots(self):
        bad = [{"who": "A", "x": 10, "y": 18, "pose": "stand"}, {"who": "B", "x": 3, "y": 3, "pose": "stand"},
               {"who": "C", "x": 3.1, "y": 3.1, "pose": "sit"}]
        msgs = floorplan.check(YARD, bad)
        self.assertTrue(any("inside the house" in m for m in msgs))
        self.assertTrue(any("same spot" in m for m in msgs))

    def test_one_stands_under_a_canopy_not_in_a_trunk(self):
        plan = {"size": 30, "landmarks": [{"what": "banyan canopy", "x": 10, "y": 10, "w": 12, "d": 12, "h": 6, "z": 0},
                                          {"what": "banyan trunk", "x": 10, "y": 10, "w": 2, "d": 2, "h": 4}]}
        msgs = floorplan.check(plan, [{"who": "Khoát", "x": 13, "y": 11, "pose": "stand"}, {"who": "Sửu", "x": 10.2, "y": 10.1, "pose": "stand"}])
        self.assertEqual(msgs, ["Sửu stands inside banyan trunk"])


class StagingTest(unittest.TestCase):
    """The staging runs through the scenes: people stay where they were put, a flashback keeps its own staging, a
    return finds everyone where they were left."""

    def setUp(self):
        from app import sets
        self.sets = sets
        self.plans = {"yard": {**YARD, "cams": {"from_gate": GATE, "from_porch": {"x": 10, "y": 15, "to_x": 10, "to_y": 1}}}}
        sit = lambda who, x, y, faces: {"who": who, "x": x, "y": y, "pose": "sit", "faces": faces}   # noqa: E731
        self.sb = {"sets": {"places": [{"name": "yard", "angles": [{"id": "from_gate", "scenes": []}, {"id": "from_porch", "scenes": []}]}]},
                   "scenes": [{"place": "yard", "cast": ["Bà Nhung", "Huệ"]}, {"place": "yard", "cast": ["Huệ"], "speakers": ["Huệ"]},
                              {"place": "yard", "cast": ["Huệ"]}, {"place": "garden", "cast": ["Thảo"]},
                              {"place": "yard", "cast": ["Bà Nhung"], "speakers": ["Bà Nhung"]}]}
        self.staged = {
            0: {"angle": "from_gate", "time": "feast", "restage": True, "frame": "wide", "on": "", "over": "",
                "moves": [sit("Bà Nhung", 8, 10, "Huệ"), {"who": "Huệ", "x": 11, "y": 10, "pose": "stand", "faces": "Bà Nhung"},
                          sit("Cường", 9.5, 11.5, "south")],
                "leaves": [], "put": TRAY, "take": []},
            1: {"angle": "from_gate", "time": "feast", "restage": False, "frame": "over_shoulder", "on": "Huệ", "over": "Bà Nhung",
                "moves": [], "leaves": [], "put": [], "take": []},
            2: {"angle": "from_gate", "time": "1986 wedding", "restage": True, "frame": "wide", "on": "", "over": "",
                "moves": [{"who": "Huệ", "x": 10, "y": 8, "pose": "stand", "faces": "south"}], "leaves": [], "put": [], "take": []},
            4: {"angle": "from_gate", "time": "feast", "restage": False, "frame": "wide", "on": "", "over": "",
                "moves": [], "leaves": [], "put": [], "take": []}}

    def test_one_meal_stays_one_meal(self):
        issues = self.sets._apply_stage(self.sb, self.plans, self.staged, 16 / 9)
        self.assertEqual(issues, [])
        sc = self.sb["scenes"]
        first = {f["who"]: f for f in sc[0]["layout"]}
        back = {f["who"]: f for f in sc[4]["layout"]}
        self.assertEqual(first, back)   # after the flashback and the garden: everyone where they were left
        self.assertEqual(sc[4]["things"], sc[0]["things"])   # the same tray, in the same place
        self.assertEqual([f["who"] for f in sc[2]["layout"]], ["Huệ"])   # the wedding is staged on its own
        self.assertNotIn("staged", sc[3])   # the garden has no plan: the director's own blocking stays
        ots = {f["who"]: f for f in sc[1]["layout"]}
        self.assertLess(ots["Bà Nhung"]["x"], ots["Huệ"]["x"])   # the old woman keeps the left side
        self.assertEqual(sc[0]["setup"], "yard|from_gate")
        # the over-the-shoulder on Huệ looks across the yard, far from the gate's view: it has its own angle now
        self.assertEqual(self.sb["sets"]["places"][0]["angles"][0]["scenes"], [0, 2, 4])
        self.assertTrue(sc[1]["setup"].startswith("yard|looking_"))
        self.assertEqual(self.sets.staged_breaks(sc, self.staged), [])

    def test_a_missing_person_and_a_crossed_line_are_found(self):
        self.staged[2]["restage"] = False
        self.staged[2]["time"] = "feast"
        self.staged[2]["moves"] = []
        self.staged[4].update(angle="from_porch", frame="over_shoulder", on="Bà Nhung", over="Huệ")   # across the line
        self.sb["scenes"][4]["cast"] = ["Bà Nhung", "Lâm"]
        issues = self.sets._apply_stage(self.sb, self.plans, self.staged, 16 / 9)
        self.assertTrue(any("Lâm is in the scene's cast but not placed" in m for m in issues))
        self.assertTrue(self.sets.staged_breaks(self.sb["scenes"], self.staged))

    def test_every_shot_gets_a_picture_of_the_place_that_looks_its_way(self):
        """Tập 4 (2026-12-07): 48 of 164 staged scenes looked more than 40 degrees (up to 123) away from every picture of
        their place, so the background behind the people was another side of it (the owner: in one shot two people
        stand at the kitchen door, in the next, the same moment, by the water tank). A shot that no picture covers gets
        a new angle of the place from its own camera, whose picture is drawn like the others'."""
        import math
        self.staged[1].update(angle="from_porch")
        self.sets._apply_stage(self.sb, self.plans, self.staged, 16 / 9)
        cams = self.plans["yard"]["cams"]
        for sc in self.sb["scenes"]:
            st = sc.get("staged")
            if not st:
                continue
            d, c = st["camera"]["dir"], cams[st["view"]]
            off = abs((math.degrees(math.atan2(d[1], d[0]) - math.atan2(c["to_y"] - c["y"], c["to_x"] - c["x"])) + 180) % 360 - 180)
            self.assertLessEqual(off, self.sets.COVER_OFF, (st["view"], off))
            self.assertEqual(sc["setup"], f"yard|{st['view']}")
        new = [k for k in cams if k not in ("from_gate", "from_porch")]
        self.assertTrue(new)
        ids = [a["id"] for a in self.sb["sets"]["places"][0]["angles"]]
        self.assertTrue(all(k in ids for k in new))   # its picture is drawn with the place's others
        self.assertIn("yard", cams[new[0]]["view"])

    def test_a_review_note_restages_only_its_part(self):
        """Tập 6: one note on one scene sent all 184 scenes through the director again. Now only the part (STAGE_PART
        scenes) holding the noted scene is asked; the others keep the staging they had."""
        from unittest import mock
        for c in self.plans["yard"]["cams"].values():
            c.setdefault("view", "the yard")
        self.sb["sets"].update(plans=self.plans, site={}, staged_raw={str(k): v for k, v in self.staged.items()})
        asked = []

        def fake_ask(system, content, schema, **k):
            rows = [int(line.split(":")[0]) for line in content.split("The scenes to stage:\n")[1].splitlines() if line[:1].isdigit()]
            asked.append(rows)
            return {"scenes": [{**self.staged.get(i, self.staged[4]), "index": i} for i in rows], "extras": []}

        with mock.patch.object(self.sets, "STAGE_PART", 2), mock.patch("app.pipeline.script._ask", side_effect=fake_ask), \
                mock.patch("app.pipeline.script._system", return_value=""), mock.patch("app.cast.load", return_value=[]):
            self.sets.stage({"id": 1, "config": {}}, self.sb, lambda m: None, notes={4: "closer on Bà Nhung"})
        self.assertEqual(asked, [[4]])   # parts 0-1 and 2-3 kept, only scene 4's part asked again

    def test_review_keeps_a_computed_blocking(self):
        from unittest import mock
        self.sets._apply_stage(self.sb, self.plans, self.staged, 16 / 9)
        before = [dict(f) for f in self.sb["scenes"][0]["layout"]]
        wrong = {"scenes": [{"index": 0, "problem": "words say she stands on the left", "image_prompt": "x" * 60,
                             "people": [{"who": "Huệ", "x": .1, "feet": .9, "size": .5, "pose": "stand", "facing": "front"}], "things": []}]}
        with mock.patch("app.pipeline.script._ask", return_value=wrong), mock.patch("app.pipeline.script._system", return_value=""), \
                mock.patch("app.cast.load", return_value=[]):
            self.sets.review({"id": 1}, self.sb, lambda m: None)
        self.assertEqual(self.sb["scenes"][0]["layout"], before)
        self.assertEqual(self.sb["scenes"][0]["image_prompt"], "x" * 60)


class CheckedByCodeTest(unittest.TestCase):
    """What code finds and corrects in a staging by itself, and what the picture check is told."""

    def setUp(self):
        from app import sets
        self.sets = sets
        self.plans = {"yard": {**YARD, "spots": {"mat_west": {"x": 8, "y": 10, "pose": "sit", "about": ""},
                                                 "mat_east": {"x": 9.4, "y": 10, "pose": "sit", "about": ""}},
                               "cams": {"from_gate": GATE, "from_porch": {"x": 10, "y": 15, "to_x": 10, "to_y": 1}}}}

    def test_two_angles_that_see_the_same_view_are_found(self):
        plans = {"yard": {"cams": {"a": {"x": 10, "y": 1, "to_x": 10, "to_y": 18}, "b": {"x": 11, "y": 2, "to_x": 12, "to_y": 18},
                                   "c": {"x": 10, "y": 15, "to_x": 10, "to_y": 1}}}}
        found = self.sets.close_angles(plans)
        self.assertEqual(len(found), 1)
        self.assertIn("'a' and 'b'", found[0])

    def test_a_spot_by_name_and_two_people_on_one_spot(self):
        sb = {"sets": {"places": [{"name": "yard", "angles": [{"id": "from_gate", "scenes": []}]}]},
              "scenes": [{"place": "yard", "cast": ["Bà Nhung", "Huệ"]}]}
        staged = {0: {"angle": "from_gate", "time": "t", "restage": True, "frame": "wide", "on": "", "over": "", "leaves": [], "put": [], "take": [],
                      "moves": [{"who": "Bà Nhung", "spot": "mat_west", "x": 0, "y": 0, "pose": "sit", "faces": "Huệ"},
                                {"who": "Huệ", "spot": "mat_west", "x": 0, "y": 0, "pose": "sit", "faces": "Bà Nhung"}]}}
        self.sets._apply_stage(sb, self.plans, staged, 16 / 9)
        here = {q["who"]: q for q in sb["scenes"][0]["staged"]["present"]}
        self.assertEqual((here["Bà Nhung"]["x"], here["Bà Nhung"]["y"]), (8, 10))
        self.assertAlmostEqual(here["Huệ"]["x"], 8.6)   # beside her, not on her

    def test_code_places_the_forgotten_and_turns_the_camera(self):
        # Tập 4 scene 48: Thảo speaks at the duck pen but the director never placed her; scene 156: the old woman sat
        # behind the camera
        sb = {"sets": {"places": [{"name": "yard", "angles": [{"id": "from_gate", "scenes": []}, {"id": "from_porch", "scenes": []}]}]},
              "scenes": [{"place": "yard", "cast": ["Lâm", "Thảo"], "speakers": ["Thảo"]},
                         {"place": "yard", "cast": ["Bà Nhung"]}]}
        staged = {0: {"angle": "from_gate", "time": "t", "restage": True, "frame": "wide", "on": "", "over": "", "leaves": [], "put": [], "take": [],
                      "moves": [{"who": "Lâm", "spot": "mat_west", "x": 0, "y": 0, "pose": "sit", "faces": "north"}]},
                  1: {"angle": "from_porch", "time": "u", "restage": True, "frame": "wide", "on": "", "over": "", "leaves": [], "put": [], "take": [],
                      "moves": [{"who": "Bà Nhung", "spot": "", "x": 10, "y": 15.5, "pose": "sit", "faces": "south"}]}}
        fixed, notes = self.sets._autofix(sb, self.plans, staged, 16 / 9)
        self.assertTrue(any("Thảo must be in the picture" in n and "mat_east" in n for n in notes))
        self.assertEqual(fixed[1]["angle"], "from_gate")
        self.sets._apply_stage(sb, self.plans, fixed, 16 / 9)
        self.assertEqual({f["who"] for f in sb["scenes"][0]["layout"]}, {"Lâm", "Thảo"})
        self.assertEqual([f["who"] for f in sb["scenes"][1]["layout"]], ["Bà Nhung"])

    def test_the_picture_check_is_told_the_sides(self):
        sc = {"staged": {"time": "t"}, "layout": [
            {"who": "Huệ", "x": .9, "feet": 1.4, "size": 2.0, "pose": "stand", "facing": "back"},
            {"who": "Bà Nhung", "x": .45, "feet": 1.2, "size": 1.0, "pose": "sit", "facing": "front"}]}
        words = self.sets.blocking_words(sc, {"Huệ": "a 26-year-old Vietnamese woman, tall", "Bà Nhung": "a 74-year-old woman"})
        self.assertTrue(words.startswith("Left to right: Bà Nhung (a 74-year-old woman) in the middle, facing the viewer; "
                                         "Huệ (a 26-year-old Vietnamese woman) at the right edge, seen from behind. "))
        self.assertIn("Sizes in the frame:", words)   # and how tall each stands in it (the owner, 2026-12-09)
        self.assertEqual(self.sets.blocking_words({**sc, "staged": None}, {}), "")

    def test_a_reverse_angle_is_drawn_without_the_reference(self):
        # Tập 4's courtyard: "from the veranda" looks south, "toward the veranda" north - given the latter's picture as
        # reference, the model drew the house again
        plan = {"cams": {"toward_veranda": {"x": 13.5, "y": 8.5, "to_x": 10, "to_y": 16.5},
                         "from_veranda": {"x": 9, "y": 15.3, "to_x": 12, "to_y": 2},
                         "toward_kitchen": {"x": 4, "y": 14, "to_x": 19, "to_y": 12.5}}}
        self.assertGreater(self.sets.turned_from(plan, "from_veranda", "toward_veranda"), 100)
        self.assertEqual(self.sets.turned_from(None, "a", "b"), 0.0)
        plan["landmarks"] = [{"what": "house", "x": 10, "y": 19.5, "w": 14, "d": 5, "h": 4},
                             {"what": "veranda pillar", "x": 8, "y": 15.6, "w": .4, "d": .4, "h": 2.6},
                             {"what": "straw mats", "x": 9, "y": 11, "w": 4, "d": 3, "h": .02},
                             {"what": "gate", "x": 11, "y": 1, "w": 2, "d": .2, "h": 2}]
        self.assertEqual(self.sets.shared_standing(plan, "from_veranda", "toward_veranda"), [])   # only the mats: no reference
        self.assertIn("veranda pillar", self.sets.shared_standing(plan, "toward_kitchen", "toward_veranda"))

    def test_owner_notes_on_tap4_meal(self):
        # the owner, 2026-12-07, on scenes 9-16: the mat shrank, a hedge stood in the yard by the guest, the guest in
        # brown came and went, the wide shot of the meal lacked Lâm
        from app import floorplan
        cam = {"x": 12, "y": 13.5, "to_x": 8.5, "to_y": 9.9}   # just off the meal's mats, looking south-west
        c = floorplan.camera(cam, "wide", None, None, 16 / 9)
        mat = floorplan._thing(c, {"what": "mats", "x": 9, "y": 11, "w": 4.5, "d": 3, "h": .02})
        self.assertGreater(mat["w"], .8)           # the mat the camera stands at fills the ground in front
        self.assertEqual(round(mat["y"] + mat["h"], 2), 1.0)
        hedge = floorplan._thing(c, {"what": "west hedge", "x": .4, "y": 9, "w": .7, "d": 16, "h": 3.5})
        self.assertLess(hedge["y"] + hedge["h"], .75)   # far behind the people, not down over the yard
        # someone whose middle is past the frame's edge is not drawn as half a person
        self.assertIsNone(floorplan._person(c, {"who": "x", "x": 6.0, "y": 12.0, "pose": "sit"}, (1, 0)))   # its middle at 1.02
        # a wide view of the meal shows all six, with a wider lens if it must
        sb = {"sets": {"places": [{"name": "yard", "angles": [{"id": "from_gate", "scenes": []}]}]},
              "scenes": [{"place": "yard", "cast": ["Bà Nhung"]}]}
        plans = {"yard": {**YARD, "cams": {"from_gate": {"x": 10, "y": 15.3, "to_x": 12, "to_y": 2}}}}
        ring = [("A", 7.7, 11.6), ("B", 8.5, 9.9), ("C", 6.4, 11), ("D", 6.9, 9.6), ("E", 11.2, 11.6), ("F", 10, 10.9)]
        staged = {0: {"angle": "from_gate", "time": "t", "restage": True, "frame": "wide", "on": "", "over": "", "leaves": [], "put": [], "take": [],
                      "moves": [{"who": w, "spot": "", "x": x, "y": y, "pose": "sit", "faces": "north"} for w, x, y in ring]}}
        self.sets._apply_stage(sb, plans, staged, 16 / 9)
        self.assertEqual(len(sb["scenes"][0]["layout"]), 6)

    def test_the_place_picture_follows_where_the_camera_looks(self):
        sb = {"sets": {"places": [{"name": "yard", "angles": [{"id": "from_gate", "scenes": []}, {"id": "from_porch", "scenes": []}]}]},
              "scenes": [{"place": "yard", "cast": ["Huệ", "Cường"]}]}
        # over Cường's shoulder from the porch side: the camera turns round and looks north, as the gate's angle does
        staged = {0: {"angle": "from_porch", "time": "t", "restage": True, "frame": "over_shoulder", "on": "Huệ", "over": "Cường",
                      "leaves": [], "put": [], "take": [],
                      "moves": [{"who": "Huệ", "spot": "", "x": 10, "y": 11, "pose": "stand", "faces": "Cường"},
                                {"who": "Cường", "spot": "", "x": 10, "y": 9, "pose": "sit", "faces": "Huệ"}]}}
        self.sets._apply_stage(sb, self.plans, staged, 16 / 9)
        self.assertEqual(sb["scenes"][0]["setup"], "yard|from_gate")
        self.assertEqual(sb["scenes"][0]["staged"]["angle"], "from_porch")

    def test_a_medium_keeps_the_row_and_a_shoulder_its_side(self):
        # the owner on Tập 4 scenes 25, 29-30: two hands of nobody beside the shoulder; the third elder gone in the medium
        from app import layout
        sb = {"sets": {"places": [{"name": "yard", "angles": [{"id": "toward_house", "scenes": []}]}]},
              "scenes": [{"place": "yard", "cast": []}]}
        plans = {"yard": {**YARD, "cams": {"toward_house": {"x": 13.5, "y": 8.5, "to_x": 10, "to_y": 16.5}}}}
        row = [("stout elder", 9.6, 13), ("thin elder", 11, 13.2), ("third elder", 12.4, 13)]
        staged = {0: {"angle": "toward_house", "time": "t", "restage": True, "frame": "medium", "on": "thin elder", "over": "",
                      "leaves": [], "put": [], "take": [],
                      "moves": [{"who": w, "spot": "", "x": x, "y": y, "pose": "sit", "faces": "north"} for w, x, y in row]}}
        self.sets._apply_stage(sb, plans, staged, 16 / 9)
        self.assertEqual({f["who"] for f in sb["scenes"][0]["layout"]}, {w for w, _, _ in row})
        sizes = [f["size"] for f in sb["scenes"][0]["layout"]]
        self.assertLess(max(sizes) / min(sizes), 1.3)   # seen square on: one size, as in the wide shot
        shoulder = {"who": "Huệ", "x": .11, "feet": 2.39, "size": 3.0, "pose": "stand", "facing": "back"}
        self.assertLess(layout.box(shoulder, 1216, 832, .08)[2], .3 * 1216)

    def test_a_pen_beside_someone_is_not_in_front_of_them(self):
        # Tập 4 scene 129: Thảo 0.5 m outside the duck pen's corner was drawn inside it
        from app import floorplan, layout
        yard = {"size": 18, "indoor": False, "landmarks": [{"what": "duck pen", "x": 9.5, "y": 10, "w": 4, "d": 3, "h": 1}]}
        people = [{"who": "Thảo", "x": 7.0, "y": 9.5, "pose": "stand", "face": "Lâm"}, {"who": "Lâm", "x": 5.2, "y": 7.8, "pose": "stand", "face": "Thảo"}]
        out = floorplan.frame(yard, {"x": 12, "y": 16.3, "to_x": 9, "to_y": 3}, {"frame": "over_shoulder", "on": "Thảo", "over": "Lâm"}, people, [], 16 / 9)
        pen = next(t for t in layout.things(out["things"]) if t["what"] == "duck pen")
        self.assertEqual(pen["front"], [])
        out = floorplan.frame(yard, {"x": 9.5, "y": 6, "to_x": 9.5, "to_y": 14}, {"frame": "wide"}, [{"who": "Huệ", "x": 9.5, "y": 12.5, "pose": "stand"}], [], 16 / 9)
        self.assertEqual(next(t for t in out["things"] if t["what"] == "duck pen")["front"], ["Huệ"])   # behind it: it is in front

    def test_a_gable_is_part_of_its_house(self):
        # Tập 4 scene 128: the gable wall drawn as a second small house
        plan = {"landmarks": [{"what": "back of the low house", "x": 9, "y": 1.5, "w": 12, "d": 3, "h": 4.5},
                              {"what": "mossy gable wall", "x": 3, "y": 1.5, "w": .3, "d": 3, "h": 4.5},
                              {"what": "duck pen", "x": 9.5, "y": 10, "w": 4, "d": 3, "h": 1}]}
        self.assertIn("part of the back of the low house", self.sets.part_of(plan, "mossy gable wall"))
        self.assertEqual(self.sets.part_of(plan, "duck pen"), "")

    def test_a_landmark_taken_down_stays_gone(self):
        # Tập 4: the duck pen pulled up at 125-130 was whole again at 152-154
        sb = {"sets": {"places": [{"name": "garden", "angles": [{"id": "in", "scenes": []}]}]},
              "scenes": [{"place": "garden", "cast": ["Thảo"]}, {"place": "garden", "cast": ["Bà Nhung"]}]}
        plans = {"garden": {"size": 18, "indoor": False, "landmarks": [{"what": "duck pen", "x": 9, "y": 10, "w": 4, "d": 3, "h": 1}],
                            "cams": {"in": {"x": 9, "y": 2, "to_x": 9, "to_y": 12}}}}
        mk = lambda who, take, t: {"angle": "in", "time": t, "restage": True, "frame": "wide", "on": "", "over": "", "leaves": [], "put": [],
                                   "take": take, "moves": [{"who": who, "spot": "", "x": 7, "y": 8, "pose": "stand", "faces": "north"}]}
        self.sets._apply_stage(sb, plans, {0: mk("Thảo", [], "noon"), 1: mk("Bà Nhung", [], "afternoon")}, 16 / 9)
        self.assertIn("duck pen", [t["what"] for t in sb["scenes"][1].get("things") or []])
        self.sets._apply_stage(sb, plans, {0: mk("Thảo", ["duck pen"], "noon"), 1: mk("Bà Nhung", [], "afternoon")}, 16 / 9)
        self.assertNotIn("duck pen", [t["what"] for t in sb["scenes"][1].get("things") or []])

    def test_a_thing_on_the_bed_lies_on_it(self):
        # Tập 4 scene 159: the grain measure on the bed drawn on a table the room does not have
        from app import floorplan, layout
        room = {"size": 4.5, "indoor": True, "landmarks": [{"what": "low plank bed", "x": 2.6, "y": 3.5, "w": 2, "d": 1.6, "h": .45}],
                "cams": {"toward_bed": {"x": 2, "y": -2.5, "to_x": 2.5, "to_y": 3.8}}}
        measure = {"what": "wooden grain measure", "x": 2.4, "y": 3.2, "w": .3, "d": .3, "h": .2}
        out = floorplan.frame(room, room["cams"]["toward_bed"], {"frame": "wide"}, [], [measure], 16 / 9)
        got = next(t for t in layout.things(out["things"]) if t["what"] == "wooden grain measure")
        self.assertEqual(got["on"], "low plank bed")
        # a stake among the greens does not lie on them (Tập 4 scene 173)
        garden = {**room, "indoor": False, "landmarks": [{"what": "rows of mustard greens", "x": 2.5, "y": 3.5, "w": 4, "d": 3, "h": .3}]}
        stake = {"what": "one leaning bamboo stake", "x": 2.4, "y": 3.2, "w": .04, "d": .04, "h": 1.2}
        objs = [{"what": "one leaning bamboo stake"}]
        floorplan.resting(objs, [stake], garden)
        self.assertNotIn("on", objs[0])
        floorplan.resting(objs, [stake], room)
        self.assertEqual(objs[0]["on"], "low plank bed")

    def test_two_alone_are_seen_square_on(self):
        # Tập 4 scenes 72, 79: from the well's one angle the old woman came out at 0.6 of Huệ's size
        sb = {"sets": {"places": [{"name": "well", "angles": [{"id": "beside_well", "scenes": []}]}]},
              "scenes": [{"place": "well", "cast": ["Bà Nhung", "Huệ"]}]}
        plans = {"well": {"size": 6, "indoor": False, "landmarks": [{"what": "round brick well", "x": 3, "y": 3.5, "w": 1.4, "d": 1.4, "h": .7}],
                          "cams": {"beside_well": {"x": 5.3, "y": .4, "to_x": 2.6, "to_y": 3.4}}}}
        staged = {0: {"angle": "beside_well", "time": "t", "restage": True, "frame": "wide", "on": "", "over": "", "leaves": [], "put": [], "take": [],
                      "moves": [{"who": "Bà Nhung", "spot": "", "x": 2, "y": 2, "pose": "sit", "faces": "Huệ"},
                                {"who": "Huệ", "spot": "", "x": 4, "y": 2, "pose": "sit", "faces": "Bà Nhung"}]}}
        plans["well"]["landmarks"] += [{"what": "low wooden stool", "x": x, "y": 2, "w": .4, "d": .3, "h": .25} for x in (2, 4)]
        self.sets._apply_stage(sb, plans, staged, 16 / 9)
        figs = {f["who"]: f for f in sb["scenes"][0]["layout"]}
        self.assertLess(max(f["size"] for f in figs.values()) / min(f["size"] for f in figs.values()), 1.3)
        self.assertLess(figs["Bà Nhung"]["x"], figs["Huệ"]["x"])   # on the same side of the line as from the angle
        self.assertEqual(figs["Huệ"].get("seat"), "low wooden stool")   # kept in the scene's layout: on her stool in every shot
        self.assertEqual((figs["Bà Nhung"]["facing"], figs["Huệ"]["facing"]), ("right", "left"))   # facing each other

    def test_hands_and_a_thing_keep_the_place(self):
        # the owner on Tập 4 scenes 22-23: Huệ gone from the hands' picture, the grain measure in another place
        sb = {"sets": {"places": [{"name": "yard", "angles": [{"id": "from_porch", "scenes": []}]}]},
              "scenes": [{"place": "yard", "cast": ["Thảo"]}, {"place": "yard", "cast": []}]}
        moves = [{"who": "Thảo", "spot": "", "x": 10, "y": 12, "pose": "sit", "faces": "Huệ"},
                 {"who": "Huệ", "spot": "", "x": 10.5, "y": 3, "pose": "stand", "faces": "Thảo"}]
        basket = {"what": "grain basket with the measure", "x": 10, "y": 11.4, "w": .7, "d": .7, "h": .25}
        staged = {0: {"angle": "from_porch", "time": "t", "restage": True, "frame": "insert", "on": "Thảo", "over": "",
                      "leaves": [], "put": [basket], "take": [], "moves": moves},
                  1: {"angle": "from_porch", "time": "t", "restage": False, "frame": "insert", "on": basket["what"], "over": "",
                      "leaves": [], "put": [], "take": [], "moves": []}}
        issues = self.sets._apply_stage(sb, self.plans, staged, 16 / 9)
        self.assertEqual(issues, [])
        self.assertEqual([f["who"] for f in sb["scenes"][0]["layout"]], ["Huệ"])   # her hands, Huệ at the gate behind
        self.assertIn(basket["what"], [t["what"] for t in sb["scenes"][0]["things"]])
        self.assertIn(basket["what"], [t["what"] for t in sb["scenes"][1]["things"]])
        self.assertEqual(sb["scenes"][1]["setup"].split("|")[0], "yard")

    def test_hands_painted_whole_are_drawn_as_a_medium(self):
        # the owner on Tập 4 scene 4: re-framed medium but still drawn as "hands", without Thảo's portrait
        sb = {"sets": {"places": [{"name": "yard", "angles": [{"id": "from_porch", "scenes": []}]}]},
              "scenes": [{"place": "yard", "cast": ["Thảo"], "shot": "hands",
                          "image_prompt": "A 32-year-old woman, seen from the waist up, points at the pen."}]}
        moves = [{"who": "Thảo", "spot": "", "x": 10, "y": 12, "pose": "stand", "faces": "Huệ"},
                 {"who": "Huệ", "spot": "", "x": 10.5, "y": 10.5, "pose": "stand", "faces": "Thảo"}]
        staged = {0: {"angle": "from_porch", "time": "t", "restage": True, "frame": "insert", "on": "Thảo", "over": "",
                      "leaves": [], "put": [], "take": [], "moves": moves}}
        self.sets._apply_stage(sb, self.plans, staged, 16 / 9)
        self.assertEqual(sb["scenes"][0]["shot"], "medium")
        self.assertNotEqual(sb["scenes"][0]["staged"]["frame"], "insert")

    def test_a_wall_shelf_is_on_the_wall(self):
        from app import floorplan
        room = {"size": 4, "indoor": True, "landmarks": [{"what": "narrow shelf with kerosene lamp", "x": 3.3, "y": 3.85, "w": .6, "d": .2, "h": .05}],
                "cams": {"in": {"x": 2, "y": .5, "to_x": 2, "to_y": 3.3}}}
        self.assertEqual(floorplan.lift(room["landmarks"][0]), 1.4)
        self.assertEqual(floorplan.lift({"what": "shelf", "z": .9}), .9)
        wide = floorplan.frame(room, room["cams"]["in"], {"frame": "wide"}, [], [], 16 / 9)["things"][0]
        self.assertLess(wide["y"] + wide["h"], .62)    # up on the wall, not down on the floor
        self.assertLess(wide["w"], .2)                 # a small shelf in a room seen whole
        close = floorplan.frame(room, room["cams"]["in"], {"frame": "insert", "on": "narrow shelf with kerosene lamp", "angle": "in"}, [], [], 16 / 9)["things"]
        shelf = next(t for t in close if t["what"].startswith("narrow shelf"))
        self.assertTrue(.3 < shelf["y"] + shelf["h"] / 2 < .7)   # seen from its own height

    def test_who_sits_on_a_bed_says_so(self):
        from app import floorplan, layout
        room = {"size": 4.5, "indoor": True, "landmarks": [{"what": "low wide plank bed", "x": 2.6, "y": 3.5, "w": 2, "d": 1.6, "h": .45},
                                                           {"what": "door", "x": 2, "y": .05, "w": .9, "d": .1, "h": 1.9}],
                "cams": {"toward_door": {"x": 2.8, "y": 3.1, "to_x": 2, "to_y": .1}}}
        people = [{"who": "Bà Nhung", "x": 2.2, "y": 3.0, "pose": "sit", "face": "Thảo"}, {"who": "Thảo", "x": 2.7, "y": 1.0, "pose": "stand"}]
        out = floorplan.frame(room, room["cams"]["toward_door"], {"frame": "over_shoulder", "on": "Thảo", "over": "Bà Nhung"}, people, [], 16 / 9)
        seat = {f["who"]: f.get("seat") for f in layout.people(out["people"])}
        self.assertEqual(seat["Bà Nhung"], "low wide plank bed")   # the bed is behind the camera, she is still on it
        self.assertIsNone(seat["Thảo"])

    def test_a_camera_never_stands_in_a_wall(self):
        from app import floorplan
        room = {"size": 4, "indoor": True, "landmarks": [{"what": "wall", "x": 2, "y": 3.9, "w": 4, "d": .2, "h": 3},
                                                         {"what": "daybed", "x": 2, "y": 3.2, "w": 1.8, "d": 1.2, "h": .45}]}
        self.assertEqual(floorplan.stuck(room, {"x": 2, "y": 3.95}), "wall")
        self.assertEqual(floorplan.stuck(room, {"x": 2.3, "y": 3.5}), "")       # by (or on) the daybed is possible
        self.assertEqual(floorplan.stuck(room, {"x": 1.1, "y": -.4}), "")       # on the doorstep outside
        self.assertEqual(floorplan.stuck(room, {"x": 2, "y": -2}), "outside the room")

    def test_an_unnamed_guest_keeps_one_look(self):
        from unittest import mock
        sb = {"sets": {"extras": {"stout village man": "a stout man of sixty in a brown work shirt, grey crew cut"}}, "scenes": []}
        sc = {"cast": [], "layout": [{"who": "stout village man", "x": .5, "feet": 1.0, "size": .8, "pose": "sit", "facing": "front"}]}
        with mock.patch.object(self.sets.cast, "find", return_value=None):
            _, _, table = self.sets.scene_boxes({"id": 1}, sb, sc, (1216, 832))
        self.assertIn("brown work shirt", table)

    def test_a_swapped_picture_is_a_hard_fault(self):
        from unittest import mock
        from app.pipeline import script
        out = {"seen": "x", "story_wrong": False, "anatomy_broken": False, "wrong_period": False, "writing": False,
               "sides_wrong": True, "small_flaws": "", "problem": "swap them", "score": 6}
        with mock.patch.object(script, "_ask", return_value=out):
            ok, problem, _ = script._check_image_scored(None, {"image_prompt": "p", "narration": "n", "blocking": "Left to right: A; B."}, "", [])
            self.assertFalse(ok)
            ok, _, _ = script._check_image_scored(None, {"image_prompt": "p", "narration": "n"}, "", [])
            self.assertTrue(ok)   # no blocking given: the answer is not taken

    def test_guests_sit_on_the_mat(self):
        # the owner on Tập 4 scene 12: "mọi người ngồi đất à" - the meal's guests on the bare bricks
        from app import floorplan
        plan = {"landmarks": [{"what": "straw mats on the bricks", "x": 9, "y": 11, "w": 4.5, "d": 3, "h": .02}]}
        figs = [{"who": "Lâm", "pose": "sit"}, {"who": "Huệ", "pose": "stand"}, {"who": "Cường", "pose": "sit"}]
        people = [{"who": "Lâm", "x": 6.4, "y": 11.0}, {"who": "Huệ", "x": 10, "y": 10.9}, {"who": "Cường", "x": 3, "y": 3}]
        floorplan.seats(figs, people, plan)
        self.assertEqual(figs[0]["seat"], "straw mats on the bricks")   # at its edge, still on it
        self.assertNotIn("seat", figs[1])   # standing
        self.assertNotIn("seat", figs[2])   # far from it

    def test_a_person_not_as_described_is_a_hard_fault(self):
        # the owner on Tập 4 scene 14: Huệ in pink and the tiny old woman bigger than Lâm, "AI đạt ngay"
        from unittest import mock
        from app import jobs
        from app.pipeline import script
        out = {"seen": "x", "story_wrong": False, "anatomy_broken": False, "wrong_period": False, "writing": False,
               "sides_wrong": False, "people_wrong": True, "small_flaws": "", "problem": "dress Huệ in maroon", "score": 6}
        sc = {"image_prompt": "p", "narration": "n", "cast": ["Bà Nhung"], "cast_as": {"Huệ": "Huệ (ngày cưới)"},
              "layout": [{"who": "Huệ"}, {"who": "Bà Nhung"}, {"who": "extra"}]}
        people = jobs.people_words(sc, {"Huệ (ngày cưới)": "a bride in pink", "Bà Nhung": "a tiny hunched woman"})
        self.assertEqual(people, "Huệ (ngày cưới): a bride in pink | Bà Nhung: a tiny hunched woman")
        with mock.patch.object(script, "_ask", return_value=out):
            ok, problem, _ = script._check_image_scored(None, {**sc, "people": people}, "", [])
            self.assertFalse(ok)
            self.assertEqual(problem, "dress Huệ in maroon")
            ok, _, _ = script._check_image_scored(None, sc, "", [])
            self.assertTrue(ok)   # no people described: the answer is not taken


if __name__ == "__main__":
    unittest.main()
