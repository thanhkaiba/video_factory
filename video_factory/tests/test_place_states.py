"""A place in the state the story leaves it (the owner, 2026-12-08: "khi dựng địa điểm ban đầu thì dựng cả địa điểm
trong tình trạng thay đổi nếu có"). Tập 4: the 1986 wedding, a flashback before the duck pen was built, took the pen
away at scene 35 and every garden scene after it was staged without it; once it really was pulled up (131), the 3D
layout and the place picture still showed it whole, and 7 scenes kept a pen that was gone."""
from tests import isolate

isolate.data("vf_place_states_test_")

import copy  # noqa: E402
import unittest  # noqa: E402

from app import blockout, sets  # noqa: E402

PEN = "bamboo duck pen"
PLAN = {"size": 10, "indoor": False, "spots": {},
        "landmarks": [{"what": PEN, "x": 5, "y": 7, "w": 3, "d": 2, "h": 1, "z": 0},
                      {"what": "house", "x": 5, "y": 9.5, "w": 8, "d": 1, "h": 3, "z": 0}],
        "cams": {"from_south": {"x": 5, "y": .5, "to_x": 5, "to_y": 9, "view": "from the south edge, looking north"}}}


def step(time: str, take=(), put=()) -> dict:
    return {"angle": "from_south", "time": time, "restage": True, "frame": "wide", "on": "", "over": "", "leaves": [],
            "put": [{"what": w, "x": 5, "y": 7, "w": .3, "h": 1} for w in put], "take": list(take), "want": [],
            "moves": [{"who": "Thảo", "spot": "", "x": 3, "y": 4, "pose": "stand", "faces": "north"}]}


def stage(steps: list[dict]) -> list[dict]:
    sb = {"sets": {"places": [{"name": "garden", "look": "", "angles": [{"id": "from_south", "view": "", "scenes": []}]}]},
          "scenes": [{"place": "garden", "cast": ["Thảo"], "narration": "x", "image_prompt": "x"} for _ in steps]}
    sets._apply_stage(sb, {"garden": copy.deepcopy(PLAN)}, dict(enumerate(steps)), 16 / 9)
    return [(sc.get("staged") or {}).get("torn") or [] for sc in sb["scenes"]]


class PlaceStates(unittest.TestCase):
    def test_a_flashback_before_it_was_built_does_not_take_it_from_the_present(self):
        torn = stage([step("day 1 morning"), step("1986 wedding", take=[PEN]), step("day 1 morning"),
                      step("day 1 noon", take=[PEN]), step("day 1 dusk")])
        self.assertEqual(torn, [[], [PEN], [], [PEN], [PEN]])

    def test_built_again_when_the_story_puts_it_back(self):
        self.assertEqual(stage([step("a", take=[PEN]), step("b", put=[PEN]), step("c")]), [[PEN], [], []])

    def test_the_layout_and_the_place_picture_follow_the_state(self):
        self.assertEqual([m["what"] for m in blockout.standing(PLAN, [PEN])["landmarks"]], ["house"])
        self.assertIs(blockout.standing(PLAN, []), PLAN)
        built, after = sets.plate(1, "garden", "from_south"), sets.plate(1, "garden", "from_south", [PEN])
        self.assertNotEqual(built, after)
        sc = {"setup": "garden|from_south", "staged": {"torn": [PEN]}}
        self.assertEqual(sets.scene_plate(1, sc), built)   # not drawn yet: the place as built
        after.parent.mkdir(parents=True, exist_ok=True)
        after.write_bytes(b"x")
        try:
            self.assertEqual(sets.scene_plate(1, sc), after)
            sb = {"scenes": [sc, {"setup": "garden|from_south"}, {**sc, "shot": "hands"}]}
            self.assertEqual(sets.state_plates(sb), {("garden", "from_south", (PEN,)): [0]})
        finally:
            after.unlink()


if __name__ == "__main__":
    unittest.main()
