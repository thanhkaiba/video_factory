"""The 3D blockout of a scene (blockout.py): the place's shapes from its plan, the people where the staging put them,
the camera exactly as floorplan.frame computed it (lens, tilt, framing shift), so the render and the boxes agree."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import blockout, floorplan

PLAN = {"size": 22, "indoor": False, "landmarks": [
    {"what": "worn red-brick courtyard", "x": 11, "y": 9, "w": 18, "d": 12, "h": .05, "z": 0},
    {"what": "low single-storey house with mossy tile roof", "x": 11, "y": 19.5, "w": 14, "d": 5, "h": 4.5, "z": 0},
    {"what": "tall round haystack of packed straw, rounded top", "x": 15, "y": 8, "w": 2.6, "d": 2.6, "h": 3.5, "z": 0},
    {"what": "bamboo pole of the haystack", "x": 15, "y": 8, "w": .15, "d": .15, "h": 5, "z": 0},
    {"what": "round brick well", "x": 1.8, "y": 14, "w": 1.2, "d": 1.2, "h": .8, "z": 0},
    {"what": "split-bamboo fence to the back garden", "x": .3, "y": 18, "w": .4, "d": 6, "h": 1.8, "z": 0},
    {"what": "low wooden daybed", "x": 6, "y": 10, "w": 2, "d": 1.4, "h": .5, "z": 0}],
    "cams": {"from_gate": {"x": 11, "y": 1.5, "to_x": 11, "to_y": 18, "view": "from the gate to the house"}}}


class Spec(unittest.TestCase):
    def test_shapes_from_the_plan(self):
        j = blockout.job(PLAN, [], [], {"x": 11, "y": 2, "dir": [0, 1], "height": 1.5, "hfov": 62, "pitch": 0, "shift": 0},
                         1216, 832, Path("x.png"))
        kinds = {m["what"]: (m["kind"], m["color"]) for m in j["landmarks"]}
        self.assertNotIn("worn red-brick courtyard", kinds)            # the floor is the ground plane
        self.assertNotIn("bamboo pole of the haystack", kinds)         # inside the haystack
        self.assertEqual(kinds["low single-storey house with mossy tile roof"][0], "building")
        self.assertEqual(kinds["tall round haystack of packed straw, rounded top"], ("haystack", "straw"))
        self.assertEqual(kinds["round brick well"], ("round", "brick"))
        self.assertEqual(kinds["split-bamboo fence to the back garden"], ("box", "green"))
        self.assertEqual(j["ground"], "brick")

    def test_a_clump_is_leaves_from_the_ground_not_a_ball_on_a_stick(self):
        # Tập 4 garden from the gable: the banana clump as a tree was drawn as a round basket on a pole
        self.assertEqual(blockout.kind("banana clump", 3.5, False), "clump")
        self.assertEqual(blockout.kind("bamboo grove east", 6, False), "clump")
        self.assertEqual(blockout.kind("old longan tree", 6, False), "tree")
        self.assertEqual(blockout.kind("tall bamboo hedge north", 5, False), "box")
        self.assertEqual(blockout.kind("reed bed", 1.6, False), "clump")
        # a ferry boat as a box was drawn as a flat pontoon (Tập 4, the river landing)
        self.assertEqual(blockout.kind("narrow wooden ferry boat", .6, False), "boat")

    def test_the_tea_stall_open_front_banyan_and_roof(self):
        # Tập 5, 2026-12-10: the open front was a 7 m wall and the banyan two grey boxes - the pictures drew huts there
        plan = {"size": 14, "indoor": False, "cams": {}, "landmarks": [
            {"what": "huge old banyan trunk", "x": 1.6, "y": 11.8, "w": 2.2, "d": 2.2, "h": 14, "z": 0},
            {"what": "banyan canopy", "x": 3, "y": 11, "w": 9, "d": 6, "h": 5, "z": 6},
            {"what": "palm-thatch roof", "x": 9, "y": 7, "w": 7.4, "d": 9, "h": .7, "z": 2.4},
            {"what": "open front of the stall onto the road", "x": .3, "y": 7, "w": .4, "d": 7, "h": 1.8, "z": 0},
            {"what": "open-sided shed", "x": 5, "y": 3, "w": 3, "d": 2, "h": 2.6, "z": 0},
            {"what": "worn plank counter", "x": 7.6, "y": 7.2, "w": .6, "d": 3.8, "h": 1, "z": 0}]}
        j = blockout.job(plan, [], [], {"x": 8, "y": 1, "dir": [0, 1], "height": 1.5}, 64, 48, Path("x.png"))
        got = {m["what"]: m for m in j["landmarks"]}
        self.assertNotIn("open front of the stall onto the road", got)
        self.assertIn("open-sided shed", got)
        self.assertEqual((got["huge old banyan trunk"]["kind"], got["huge old banyan trunk"]["color"]), ("trunk", "wood"))
        self.assertEqual(got["huge old banyan trunk"]["h"], 8.5)   # up into the leaves (6 + 5/2), not 14 m
        self.assertEqual((got["banyan canopy"]["kind"], got["banyan canopy"]["color"]), ("canopy", "green"))
        self.assertEqual((got["palm-thatch roof"]["kind"], got["palm-thatch roof"]["color"]), ("roof", "straw"))
        self.assertEqual(got["worn plank counter"]["kind"], "box")

    def test_a_river_is_no_floor(self):
        plan = {"size": 30, "indoor": False, "cams": {}, "landmarks": [
            {"what": "broad brown river", "x": 15, "y": 5.5, "w": 30, "d": 11, "h": .02, "z": 0},
            {"what": "muddy landing", "x": 14, "y": 13, "w": 12, "d": 3, "h": .05, "z": 0}]}
        j = blockout.job(plan, [], [], {"x": 8, "y": 24, "dir": [0, -1], "height": 1.5}, 64, 48, Path("x.png"))
        self.assertEqual([m["what"] for m in j["landmarks"]], ["broad brown river"])

    def test_people_face_and_sit_on_what_is_there(self):
        people = [{"who": "Thảo", "x": 5, "y": 6, "pose": "stand", "faces": "Bà Nhung"},
                  {"who": "Bà Nhung", "x": 6, "y": 10, "pose": "sit", "faces": "south"}]
        j = blockout.job(PLAN, people, [], {"x": 5, "y": 2, "dir": [0, 1], "height": 1.5}, 1216, 832, Path("x.png"))
        thao, nhung = j["people"]
        self.assertAlmostEqual(thao["gx"] * 1 + thao["gy"] * 4, (1 + 16) ** .5, 2)   # looks at her
        self.assertEqual(nhung["base"], .5)                                             # on the daybed
        self.assertEqual(j["camera"]["hfov"], floorplan.HFOV["wide"])                   # an older staging: the default lens

    def test_the_staged_camera_keeps_its_lens_tilt_and_shift(self):
        people = [{"who": "Thảo", "x": 5, "y": 8, "pose": "stand", "faces": "south"}]
        out = floorplan.frame(PLAN, PLAN["cams"]["from_gate"], {"frame": "medium", "on": "Thảo"}, people, [], 1216 / 832)
        cam = out["camera"]
        self.assertEqual(cam["hfov"], floorplan.HFOV["medium"])
        self.assertAlmostEqual(cam["shift"], out["horizon"] - .5, 3)
        ins = floorplan.frame(PLAN, PLAN["cams"]["from_gate"], {"frame": "insert", "on": "Thảo"}, people, [], 1216 / 832)
        self.assertGreater(ins["camera"]["pitch"], 0)                                    # looks down at her hands
        self.assertEqual(ins["camera"]["shift"], 0.0)

    def test_scene_without_staging_has_no_job(self):
        sb = {"sets": {"plans": {"yard": PLAN}}, "scenes": [{"place": "yard"}]}
        self.assertIsNone(blockout.scene_job(sb, 0, 1216, 832, Path("x.png")))

    def test_no_blender_no_render(self):
        with mock.patch.object(blockout, "blender", return_value=""):
            self.assertEqual(blockout.render([{"out": "x.png"}]), [])


class LayoutRef(unittest.TestCase):
    def test_the_scene_layout_reference_is_named_by_its_content_and_has_nobody(self):
        sb = {"sets": {"plans": {"yard": PLAN}}, "scenes": []}
        sc = {"place": "yard", "staged": {"camera": {"x": 11, "y": 3, "dir": [0, 1], "height": 1.5, "hfov": 46},
                                          "present": [{"who": "Thảo", "x": 11, "y": 7, "pose": "stand", "faces": "south"}], "lying": []}}
        j1, j2 = blockout.scene_ref_job(sb, sc, 1216, 832), blockout.scene_ref_job(sb, sc, 1216, 832)
        self.assertEqual(j1["people"], [])
        self.assertEqual(j1["out"], j2["out"])
        sc2 = {**sc, "staged": {**sc["staged"], "camera": {**sc["staged"]["camera"], "x": 12}}}
        self.assertNotEqual(blockout.scene_ref_job(sb, sc2, 1216, 832)["out"], j1["out"])
        self.assertIsNone(blockout.scene_ref_job(sb, {**sc, "shot": "hands"}, 1216, 832))

    def test_scene_boxes_gives_it_before_the_place(self):
        from app import sets

        sb = {"sets": {"plans": {"yard": PLAN}}, "scenes": []}
        sc = {"place": "yard", "shot": "wide", "setup": "yard|from_gate", "cast": [],
              "layout": [{"who": "extra", "x": .5, "feet": .9, "size": .5, "facing": "front", "pose": "stand"}],
              "staged": {"camera": {"x": 11, "y": 3, "dir": [0, 1], "height": 1.5}, "present": [], "lying": []}}
        lay = Path(tempfile.mkdtemp()) / "lay.png"
        lay.write_bytes(b"x")
        plate = lay.with_name("plate.png")
        plate.write_bytes(b"x")
        with mock.patch.object(blockout, "scene_ref", return_value=lay), mock.patch.object(sets, "plate", return_value=plate),                 mock.patch.object(sets, "library", return_value={"places": {}, "objects": {}}),                 mock.patch("app.cast.find", return_value=None), mock.patch("app.cast.load", return_value=[]):
            refs, head, _ = sets.scene_boxes({"id": 1, "config": {}}, sb, sc, (1216, 832))
        self.assertEqual([f for _, f in refs], [lay, plate])
        self.assertIn("grey-box 3D model of yard", head)
        shutil.rmtree(lay.parent, ignore_errors=True)


@unittest.skipUnless(blockout.blender(), "Blender is not installed here")
class Render(unittest.TestCase):
    def test_a_scene_and_an_angle_are_rendered(self):
        d = Path(tempfile.mkdtemp())
        try:
            sb = {"sets": {"plans": {"yard": PLAN}}, "scenes": [{"place": "yard", "staged": {
                "camera": {"x": 11, "y": 3, "dir": [0, 1], "height": 1.5, "hfov": 46, "pitch": 0, "shift": -.1},
                "present": [{"who": "Thảo", "x": 11, "y": 7, "pose": "stand", "faces": "south"}], "lying": []}}]}
            jobs = [blockout.scene_job(sb, 0, 640, 360, d / "000.png"), blockout.angle_job(sb, "yard", "from_gate", 640, 360, d / "a.png")]
            made = blockout.render(jobs, timeout=600)
            self.assertEqual(sorted(f.name for f in made), ["000.png", "a.png"])
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
