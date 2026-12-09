"""Someone behind a haystack is not in the picture. Tập 4 scene 1 (2026-12-08): the courtyard's angle stood beside the
round haystack and turned to Thảo by the garden fence; the line of sight ran through the stack, the 3D blockout showed
a wall of straw with her box drawn on it."""
import copy
import unittest

from app import floorplan, sets

YARD = {"size": 20, "indoor": False, "spots": {},
        "landmarks": [{"what": "round golden haystack", "x": 13.5, "y": 10.0, "w": 2.4, "d": 2.4, "h": 3.0},
                      {"what": "woven-bamboo gate", "x": 10.0, "y": 13.0, "w": 2.0, "d": 2.0, "h": 2.0},
                      {"what": "straw mat", "x": 6.0, "y": 12.0, "w": 2.0, "d": 2.0, "h": .02}],
        "cams": {"beside_stack": {"x": 12.8, "y": 7.0, "to_x": 9.0, "to_y": 17.8, "view": "from beside the haystack, north"},
                 "from_veranda": {"x": 9.0, "y": 17.0, "to_x": 11.0, "to_y": 1.0, "view": "from the veranda, south"},
                 "north_east": {"x": 11.7, "y": 12.8, "to_x": 15.7, "to_y": 22.0, "view": "from the yard, north-east"}}}
THAO = {"who": "Thảo", "x": 14.2, "y": 16.6, "pose": "stand", "faces": "north"}


def cam(k):
    c = YARD["cams"][k]
    return floorplan.Camera((c["x"], c["y"]), (THAO["x"], THAO["y"]), 1.5, 62, 16 / 9)


class Hidden(unittest.TestCase):
    def test_behind_the_haystack(self):
        self.assertEqual(floorplan.hidden(YARD, cam("beside_stack"), THAO), "round golden haystack")

    def test_in_sight_from_elsewhere(self):
        self.assertEqual(floorplan.hidden(YARD, cam("north_east"), THAO), "")

    def test_a_gate_or_a_mat_hides_nobody(self):
        c = floorplan.Camera((10.0, 10.0), (10.0, 16.0), 1.5, 62, 16 / 9)
        self.assertEqual(floorplan.hidden(YARD, c, {"who": "x", "x": 10.0, "y": 16.0, "pose": "stand"}), "")
        c = floorplan.Camera((6.0, 9.0), (6.0, 15.0), 1.5, 62, 16 / 9)
        self.assertEqual(floorplan.hidden(YARD, c, {"who": "x", "x": 6.0, "y": 15.0, "pose": "sit"}), "")

    def test_the_frame_leaves_them_out(self):
        out = floorplan.frame(YARD, YARD["cams"]["beside_stack"], {"frame": "wide", "on": "Thảo"}, [THAO], [], 16 / 9)
        self.assertEqual(out["people"], [])


class AutofixTurnsLeast(unittest.TestCase):
    def test_the_angle_looking_most_nearly_the_same_way(self):
        sb = {"sets": {"places": [{"name": "yard", "look": "", "angles": [{"id": k, "view": "", "scenes": []} for k in YARD["cams"]]}]},
              "scenes": [{"place": "yard", "cast": ["Thảo"], "narration": "x", "image_prompt": "x"}]}
        staged = {0: {"angle": "beside_stack", "time": "day", "restage": True, "frame": "wide", "on": "Thảo", "over": "",
                      "want": ["Thảo"], "moves": [dict(THAO)], "put": [], "take": [], "leaves": []}}
        got, notes = sets._autofix(sb, {"yard": copy.deepcopy(YARD)}, staged, 16 / 9)
        # from the veranda she is seen too, but that camera looks the other way, at the gate
        self.assertEqual(got[0]["angle"], "north_east", notes)


class HyphenAngles(unittest.TestCase):
    """Tập 4 (2026-12-08): the cover angles were named "looking_north-east"; the staging slugged the director's angle
    into "looking_north_east", did not find it and staged the scene from the place's first angle."""

    def test_a_hyphenated_angle_is_found(self):
        cams = {"toward_veranda": {}, "looking_north-east": {}}
        self.assertEqual(sets.cam_id(cams, "looking_north-east"), "looking_north-east")
        self.assertEqual(sets.cam_id(cams, "looking_north_east"), "looking_north-east")
        self.assertEqual(sets.cam_id(cams, "nowhere"), "")

    def test_the_scene_is_staged_from_it(self):
        plan = copy.deepcopy(YARD)
        plan["cams"] = {"beside_stack": plan["cams"]["beside_stack"], "looking_north-east": plan["cams"]["north_east"]}
        sb = {"sets": {"places": [{"name": "yard", "look": "", "angles": []}]},
              "scenes": [{"place": "yard", "cast": ["Thảo"], "narration": "x", "image_prompt": "x"}]}
        staged = {0: {"angle": "looking_north-east", "time": "day", "restage": True, "frame": "wide", "on": "Thảo",
                      "over": "", "moves": [dict(THAO)], "put": [], "take": [], "leaves": []}}
        sets._apply_stage(sb, {"yard": plan}, staged, 16 / 9)
        self.assertEqual(sb["scenes"][0]["staged"]["angle"], "looking_north-east")
        self.assertEqual([f["who"] for f in sb["scenes"][0]["layout"]], ["Thảo"])

    def test_a_new_cover_angle_is_a_slug_and_counts_the_old_ones(self):
        sb = {"sets": {"places": [{"name": "yard", "angles": []}]}}
        cams = {"looking_north-east": {}}
        aid = sets._cover_angle(sb, "yard", cams, {"x": 1.0, "y": 1.0, "dir": [.7071, .7071]})
        self.assertEqual(aid, "looking_north_east_2")

    def test_a_room_s_cover_angle_stands_inside_the_room(self):
        # Tập 4: the inner room looking south stood at y 5.07 of a 5 m room, in its wall: the 3D view was all grey
        sb = {"sets": {"places": [{"name": "room", "angles": []}]}}
        cams = {}
        aid = sets._cover_angle(sb, "room", cams, {"x": 3.0, "y": 5.07, "dir": [0, -1]}, {"indoor": True, "size": 5})
        self.assertLessEqual(cams[aid]["y"], 4.6)
        self.assertAlmostEqual(cams[aid]["to_y"] - cams[aid]["y"], -10)


class UnusedAnglesNotDrawn(unittest.TestCase):
    def test_an_angle_no_scene_takes_is_skipped(self):
        import tempfile
        from pathlib import Path
        from unittest import mock

        tmp = Path(tempfile.mkdtemp())
        drawn = []
        sb = {"sets": {"plans": {"yard": copy.deepcopy(YARD)}, "objects": [],
                       "places": [{"name": "yard", "look": "a yard", "angles": [
                           {"id": "beside_stack", "view": "north", "view_vi": "", "scenes": [0]},
                           {"id": "north_east", "view": "north-east", "view_vi": "", "scenes": []}]}]}, "scenes": [{}]}
        lib = {"places": {}, "objects": {}}

        def gen(ch, sb_, prompt, w, h, out, **k):
            drawn.append(out.name)
            out.write_bytes(b"x")
        with mock.patch.object(sets, "library", return_value=lib), mock.patch.object(sets, "save_library"), \
                mock.patch.object(sets, "plate", side_effect=lambda cid, p, a: tmp / f"{a}.png"), \
                mock.patch.object(sets, "place_blockout", return_value=None), mock.patch.object(sets, "_gen", side_effect=gen),                 mock.patch.object(sets, "_ref_fault", return_value=""):   # the drawn picture's check: not this test's
            new = sets.draw_places({"id": 1}, sb, lambda m: None)
        self.assertEqual(drawn, ["beside_stack.png"])
        self.assertEqual([n["angle"] for n in new], ["beside_stack"])


class NoReferenceWithAnUnseenBuilding(unittest.TestCase):
    def test_the_house_of_the_first_view_is_not_given_to_the_view_without_it(self):
        # Tập 4: the courtyard toward the kitchen, given the veranda view as image 2, drew the house as a second hut
        import tempfile
        from pathlib import Path
        from unittest import mock

        tmp = Path(tempfile.mkdtemp())
        plan = {"size": 20, "indoor": False, "spots": {}, "landmarks": [
            {"what": "low tiled house", "x": 10, "y": 18, "w": 14, "d": 4, "h": 4.5},
            {"what": "thatched kitchen hut", "x": 2, "y": 9, "w": 3, "d": 4, "h": 2.8},
            {"what": "bamboo hedge west", "x": .3, "y": 10, "w": .6, "d": 18, "h": 3}],
            "cams": {"toward_veranda": {"x": 10, "y": 6, "to_x": 10, "to_y": 18, "view": "north"},
                     "toward_kitchen": {"x": 16, "y": 10, "to_x": 2, "to_y": 7, "view": "west"}}}
        sb = {"sets": {"plans": {"yard": plan}, "objects": [], "places": [{"name": "yard", "look": "a yard", "angles": [
            {"id": "toward_veranda", "view": "north", "view_vi": "", "scenes": [0]},
            {"id": "toward_kitchen", "view": "west", "view_vi": "", "scenes": [1]}]}]}, "scenes": [{}, {}]}
        got, said = {}, {}

        def gen2(ch, sb_, prompt, w, h, out, refs=None, **k):
            got[out.stem] = [r.name for r in refs or []]
            said[out.stem] = prompt
            out.write_bytes(b"x")
        bo = tmp / "bo.png"
        bo.write_bytes(b"x")
        with mock.patch.object(sets, "library", return_value={"places": {}, "objects": {}}), mock.patch.object(sets, "save_library"), \
                mock.patch.object(sets, "plate", side_effect=lambda cid, p, a: tmp / f"{a}.png"), \
                mock.patch.object(sets, "place_blockout", return_value=bo), mock.patch.object(sets, "same_view", return_value=False), \
                mock.patch.object(sets, "_gen", side_effect=gen2):
            sets.draw_places({"id": 1}, sb, lambda m: None)
        self.assertEqual(got["toward_veranda"], ["bo.png"])
        self.assertEqual(got["toward_kitchen"], ["bo.png"])   # no veranda picture with its house
        # and how many buildings it has (a second hut was drawn beside the one the 3D view had)
        self.assertIn("The only building in this picture is the thatched kitchen hut.", said["toward_kitchen"])


class RoomWords(unittest.TestCase):
    def test_a_room_s_plate_names_no_yard_things(self):
        # Tập 4: Bà Nhung's room looking west, told to keep "every building, roof, fence, hedge, haystack and well", was
        # drawn as a house front outside with weeds at its foot
        import tempfile
        from pathlib import Path
        from unittest import mock

        tmp = Path(tempfile.mkdtemp())
        room = {"size": 5, "indoor": True, "spots": {}, "landmarks": [
            {"what": "inner side door to the hall", "x": .05, "y": 2.5, "w": .1, "d": .8, "h": 1.8}],
            "cams": {"looking_west": {"x": 4.6, "y": 1.5, "to_x": -5, "to_y": 3.5, "view": "west"}}}
        sb = {"sets": {"plans": {"room": room}, "objects": [], "places": [{"name": "room", "look": "A small dim room.", "angles": [
            {"id": "looking_west", "view": "west", "view_vi": "", "scenes": [0]}]}]}, "scenes": [{}]}
        said = {}

        def gen(ch, sb_, prompt, w, h, out, refs=None, **k):
            said[out.stem] = prompt
            out.write_bytes(b"x")
        bo = tmp / "bo.png"
        bo.write_bytes(b"x")
        with mock.patch.object(sets, "library", return_value={"places": {}, "objects": {}}), mock.patch.object(sets, "save_library"), \
                mock.patch.object(sets, "plate", side_effect=lambda cid, p, a: tmp / f"{a}.png"), \
                mock.patch.object(sets, "place_blockout", return_value=bo), mock.patch.object(sets, "_gen", side_effect=gen):
            sets.draw_places({"id": 1}, sb, lambda m: None)
        self.assertNotRegex(said["looking_west"], r"\b(?:building|fence|hedge|haystack)\b")   # (the roof above, seen from under it, is said)
        self.assertIn("every wall, doorway, window", said["looking_west"])


class BuildingLooksAsItsOwnPlace(unittest.TestCase):
    def test_the_kitchen_hut_seen_from_the_courtyard_has_the_kitchen_s_look(self):
        # Tập 4: from the courtyard the thatched kitchen came out with a clay-tile roof
        sets_ = {"places": [{"name": "the courtyard", "look": "A brick yard."},
                            {"name": "the thatched kitchen", "look": "A low hut with a thick rice-straw thatched roof. Inside, a hearth."}]}
        got = sets.building_look(sets_, "the courtyard", "thatched kitchen hut")
        self.assertIn("thick rice-straw thatched roof", got)
        self.assertNotIn("hearth", got)                        # only its first sentence: the outside
        self.assertEqual(sets.building_look(sets_, "the courtyard", "low tiled house"), "")
        self.assertEqual(sets.building_look(sets_, "the thatched kitchen", "thatched kitchen hut"), "")


if __name__ == "__main__":
    unittest.main()
