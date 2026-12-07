"""The pole a haystack is built around is part of the haystack, not a box of its own: boxed apart, Tập 4's courtyard
showed a bare pole with cross-sticks over a low heap of straw (2026-12-07)."""
import unittest

from app import floorplan

YARD = {"size": 22, "indoor": False, "landmarks": [
    {"what": "low brick veranda", "x": 10, "y": 16.2, "w": 14, "d": 1.6, "h": 0.4},
    {"what": "square brick veranda pillar", "x": 4, "y": 15.6, "w": 0.35, "d": 0.35, "h": 3},
    {"what": "round haystack around bamboo pole", "x": 15, "y": 8, "w": 2.6, "d": 2.6, "h": 3.5},
    {"what": "bamboo pole of the haystack", "x": 15, "y": 8, "w": 0.15, "d": 0.15, "h": 5}],
    "cams": {}}


class HaystackPole(unittest.TestCase):
    def test_pole_inside_the_haystack_is_part_of_it(self):
        self.assertTrue(floorplan.inner_part(YARD["landmarks"][3], YARD))

    def test_pillar_on_a_low_veranda_and_the_haystack_stay(self):
        self.assertFalse(floorplan.inner_part(YARD["landmarks"][1], YARD))
        self.assertFalse(floorplan.inner_part(YARD["landmarks"][2], YARD))

    def test_frame_boxes_the_haystack_without_its_pole(self):
        cam = {"x": 15, "y": 1, "to_x": 15, "to_y": 9}
        whats = [t["what"] for t in floorplan.frame(YARD, cam, {"frame": "wide"}, [], [], 1216 / 832)["things"]]
        self.assertIn("round haystack around bamboo pole", whats)
        self.assertNotIn("bamboo pole of the haystack", whats)


if __name__ == "__main__":
    unittest.main()
