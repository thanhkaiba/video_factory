"""A trial staging leaves the plans as they were. Tập 4 (2026-12-08): every scene staged on the new floor plans failed
with "dictionary changed size during iteration" - _autofix walked a place's angles while each trial added a new
"cover" angle to that same list - and the episode was left on its old staging. A trial's cover angles also stayed in
the plans when the trial was thrown away."""
import copy
import unittest

from app import sets

PLAN = {"size": 10, "indoor": False, "landmarks": [], "spots": {},
        "cams": {"from_south": {"x": 5, "y": .5, "to_x": 5, "to_y": 9, "view": "from the south edge, looking north"}}}


def board():
    sb = {"sets": {"places": [{"name": "yard", "look": "", "angles": [{"id": "from_south", "view": "", "scenes": [0]}]}]},
          "scenes": [{"place": "yard", "cast": ["Thảo", "Huệ", "Lâm"], "narration": "x", "image_prompt": "x"}]}
    # an over-the-shoulder look at Thảo from behind Huệ, north of her: a camera looking south, away from the only angle
    staged = {0: {"index": 0, "angle": "from_south", "time": "day", "restage": True, "frame": "over_shoulder", "on": "Thảo",
                  "over": "Huệ", "leaves": [], "put": [], "take": [], "want": ["Thảo", "Huệ", "Lâm"],
                  "moves": [{"who": "Thảo", "spot": "", "x": 5, "y": 3, "pose": "stand", "faces": "Huệ"},
                            {"who": "Huệ", "spot": "", "x": 5, "y": 5, "pose": "stand", "faces": "Thảo"},
                            {"who": "Lâm", "spot": "", "x": 5, "y": 8, "pose": "stand", "faces": "south"}]}}
    return sb, staged


class StageTrials(unittest.TestCase):
    def test_autofix_runs_and_leaves_the_plans_alone(self):
        sb, staged = board()
        plans = {"yard": copy.deepcopy(PLAN)}
        sets._autofix(sb, plans, staged, 16 / 9)
        self.assertEqual(list(plans["yard"]["cams"]), ["from_south"])

    def test_the_real_staging_still_adds_the_angle_it_needs(self):
        sb, staged = board()
        plans = {"yard": copy.deepcopy(PLAN)}
        sets._apply_stage(sb, plans, staged, 16 / 9)
        self.assertGreater(len(plans["yard"]["cams"]), 1)


if __name__ == "__main__":
    unittest.main()
