"""The map of the story's places and the sketches before drawing. Tập 4 (the owner, 2026-12-07: "nên có map, sơ đồ
nhà", "phác thảo từng cảnh mong muốn lại, sau đó mới vẽ"): scene 1's stake flies over the fence from the back garden,
and the director turned the camera to the front gate's hedge - no plan said where the garden lay."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import sets

SITE = {"about": "The house faces south onto the courtyard; the back garden lies behind it, reached by a path along the west gable.",
        "places": {"courtyard": {"x": 0, "y": 0, "w": 22, "d": 20, "inside": ""},
                   "back garden": {"x": 0, "y": 22, "w": 22, "d": 12, "inside": ""}},
        "links": [{"from": "courtyard", "to": "back garden", "what": "bamboo fence to the back garden", "side": "west",
                   "at": 0.85, "seen": "split-bamboo fence beyond the well"},
                  {"from": "back garden", "to": "courtyard", "what": "muddy path along the gable", "side": "south",
                   "at": 0.1, "seen": "path between the gable and the fence"}]}


def plans():
    return {"courtyard": {"size": 22, "indoor": False, "landmarks": [
        {"what": "low single-storey house", "x": 11, "y": 19.5, "w": 14, "d": 5, "h": 4.5, "z": 0},
        {"what": "woven-bamboo gate", "x": 11, "y": 1, "w": 2, "d": .3, "h": 2, "z": 0}], "cams": {}},
        "back garden": {"size": 12, "indoor": False, "landmarks": [
            {"what": "muddy path along the west gable", "x": 1.5, "y": 2, "w": 1, "d": 4, "h": .05, "z": 0}], "cams": {}}}


class SiteMap(unittest.TestCase):
    def test_words_say_what_lies_beyond_each_side(self):
        got = sets.site_words(SITE, "courtyard")
        self.assertIn("west side", got)
        self.assertIn("bamboo fence to the back garden to back garden", got)
        self.assertEqual(sets.site_words({}, "courtyard"), "")
        self.assertEqual(sets.site_words(SITE, "kitchen"), "")

    def test_a_link_the_plan_forgot_is_put_on_its_edge(self):
        p = plans()
        added = sets.site_links_in(p, SITE)
        self.assertEqual(added, ["courtyard: bamboo fence to the back garden"])   # the garden's path was there already
        fence = p["courtyard"]["landmarks"][-1]
        self.assertAlmostEqual(fence["x"], .3)            # on the west edge
        self.assertAlmostEqual(fence["y"], .85 * 22, 1)   # far north along it
        self.assertGreater(fence["d"], fence["w"])        # a long thin north-south fence

    def test_a_path_the_plan_has_is_not_added_again_and_a_new_one_lies_flat(self):
        # Tập 4 river landing: its own "packed-earth path up to the village" was added again as a 2 m wall
        p = {"landing": {"size": 30, "indoor": False, "cams": {}, "landmarks": [
            {"what": "packed-earth path up to the village", "x": 7.5, "y": 22, "w": 2.5, "d": 16, "h": .1, "z": 0}]},
             "yard": {"size": 20, "indoor": False, "cams": {}, "landmarks": []}}
        site = {"links": [{"from": "landing", "to": "village", "what": "packed-earth path up to the village", "side": "north", "at": .25, "seen": ""},
                          {"from": "yard", "to": "field", "what": "narrow path to the field", "side": "south", "at": .5, "seen": ""}]}
        self.assertEqual(sets.site_links_in(p, site), ["yard: narrow path to the field"])
        self.assertLess(p["yard"]["landmarks"][-1]["h"], .15)
        # the courtyard's "open brick paving to the well corner" stood as a wall 1.8 m high, 11 m long
        p2 = {"yard": {"size": 20, "indoor": False, "cams": {}, "landmarks": []}}
        sets.site_links_in(p2, {"links": [{"from": "yard", "to": "well", "what": "open brick paving to the well corner",
                                           "side": "east", "at": .5, "seen": ""}]})
        self.assertLess(p2["yard"]["landmarks"][-1]["h"], .15)

    def test_a_view_without_a_building_says_what_closes_it(self):
        plan = {"size": 20, "indoor": False, "landmarks": [
            {"what": "round golden haystack", "x": 12, "y": 9, "w": 2.4, "d": 2.4, "h": 3},
            {"what": "bamboo hedge east", "x": 19.7, "y": 10, "w": .6, "d": 20, "h": 3.5},
            {"what": "open brick paving", "x": 18, "y": 4, "w": .4, "d": 3, "h": 1.8}],
            "cams": {"looking_east": {"x": 4, "y": 10, "to_x": 18, "to_y": 10, "view": ""}}}
        self.assertEqual(sets.far_side(plan, "looking_east"), "bamboo hedge east")
        river = {**plan, "landmarks": [*plan["landmarks"], {"what": "broad brown river", "x": 10, "y": 3, "w": 20, "d": 6, "h": .02}]}
        self.assertEqual(sets.far_side(river, "looking_east"), "")

    def test_the_director_asked_with_the_story_and_places_outside_the_list_dropped(self):
        sb = {"sets": {"places": [{"name": "courtyard", "look": "brick yard"}, {"name": "back garden", "look": "garden"}]},
              "scenes": [{"place": "courtyard", "narration": "một cái cọc tre bay qua rào"}]}
        got = {**SITE, "places": [{"place": "courtyard", **SITE["places"]["courtyard"]},
                                  {"place": "a town far away", "x": 0, "y": 0, "w": 1, "d": 1, "inside": ""}]}
        with mock.patch("app.pipeline.script._ask", return_value=got) as ask, mock.patch("app.pipeline.script._system", return_value=""):
            out = sets.site_ask({"id": 1}, sb, lambda *_: None)
        self.assertIn("cọc tre bay qua rào", ask.call_args[0][1])
        self.assertEqual(list(out["places"]), ["courtyard"])
        self.assertEqual(len(out["links"]), 2)

    def test_one_place_needs_no_map(self):
        self.assertEqual(sets.site_ask({"id": 1}, {"sets": {"places": [{"name": "a"}]}, "scenes": []}, print), {})

    def test_map_and_sketch_are_drawn(self):
        p = plans()
        sb = {"sets": {"site": SITE, "plans": p}, "scenes": [{
            "place": "courtyard", "narration": "Cái cọc tre bay qua rào.", "cast_as": {},
            "layout": [{"who": "Thảo", "x": .5, "feet": .9, "size": .6, "facing": "front", "pose": "stand"}],
            "things": [{"what": "bamboo fence", "x": .1, "y": .3, "w": .8, "h": .3}],
            "staged": {"time": "day 1", "frame": "medium", "on": "Thảo", "camera": {"x": 11, "y": 6, "dir": [-1, 0]},
                       "present": [{"who": "Thảo", "x": 5, "y": 6, "pose": "stand", "faces": "east"}], "lying": []}},
            {"place": "courtyard", "narration": "chưa dàn"}]}
        with tempfile.TemporaryDirectory() as d:
            n = sets.sketches(sb, Path(d) / "sketch")
            self.assertEqual(n, 1)
            self.assertTrue((Path(d) / "sketch" / "000.png").exists())
            self.assertTrue((Path(d) / "sketch" / "site.png").exists())
            self.assertFalse((Path(d) / "sketch" / "001.png").exists())


class ReviewRestages(unittest.TestCase):
    def test_a_staging_fault_goes_back_to_the_director_with_its_note(self):
        from app import jobs

        sb = {"scenes": [{"narration": "x"}, {"narration": "y"}]}
        calls = []

        def review(ch, sb_, log):
            if not calls:
                sb_["scenes"][0]["restage_note"] = "look west toward the bamboo fence to the back garden"
            return 1

        def stage(ch, sb_, log, aspect=0, notes=None):
            calls.append(notes)
            return 2

        with mock.patch.object(sets, "review", side_effect=review) as rv, mock.patch.object(sets, "stage", side_effect=stage):
            jobs.review_and_restage({"config": {}}, sb, lambda *_: None)
        self.assertEqual(calls, [{0: "look west toward the bamboo fence to the back garden"}])
        self.assertEqual(rv.call_count, 2)                    # looked at once more after the new staging
        self.assertNotIn("restage_note", sb["scenes"][0])


class SketchNotes(unittest.TestCase):
    def test_sketch_notes_are_kept_beside_the_picture_notes(self):
        from app import review

        with tempfile.TemporaryDirectory() as d, \
                mock.patch("app.jobs.project_dir", return_value=Path(d)), \
                mock.patch("app.jobs.load_storyboard", return_value={"scenes": [{}]}):
            review.save(1, 0, "hàng rào sai phía", [], "")
            review.save(1, 0, "máy nhìn về phía tây", [], "", of="sketch")
            got = json.loads((Path(d) / "review" / "000.json").read_text(encoding="utf-8"))
        self.assertEqual(got["comment"], "hàng rào sai phía")
        self.assertEqual(got["sketch_comment"], "máy nhìn về phía tây")


if __name__ == "__main__":
    unittest.main()
