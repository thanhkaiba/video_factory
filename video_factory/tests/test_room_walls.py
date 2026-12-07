"""A room's plan is closed on all four sides before its pictures are drawn: Tập 4's room plans each had one wall, and
Bà Nhung's room seen north-west was drawn as a porch corner open to the yard (2026-12-07)."""
import json
import unittest

from app import sets

NHUNG = {"size": 4.5, "indoor": True, "landmarks": [
    {"what": "damp-stained lime-washed wall", "x": 2.25, "y": 4.4, "w": 4.5, "d": 0.2, "h": 3},
    {"what": "low wide plank bed with straw mat", "x": 2.6, "y": 3.5, "w": 2, "d": 1.6, "h": 0.45},
    {"what": "narrow wall shelf with kerosene lamp", "x": 2.6, "y": 4.35, "w": 0.8, "d": 0.2, "h": 0.05},
    {"what": "small barred window opening", "x": 1, "y": 4.45, "w": 0.6, "d": 0.1, "h": 0.7},
    {"what": "weathered plank door with wooden latch", "x": 2, "y": 0.05, "w": 0.9, "d": 0.1, "h": 1.9}],
    "cams": {"looking_north-west": {"x": 3.8, "y": 0.59, "to_x": -1.97, "to_y": 8.76, "view": "seen looking north-west"},
             "toward_door": {"x": 2.8, "y": 3.1, "to_x": 2.0, "to_y": 0.1, "view": "from the bed, at the door"}}}


class RoomWalls(unittest.TestCase):
    def test_missing_sides_get_walls_of_the_rooms_own_stuff(self):
        added = sets.room_walls(NHUNG)["landmarks"][len(NHUNG["landmarks"]):]
        self.assertEqual([m["what"] for m in added], ["south damp-stained lime-washed wall", "west damp-stained lime-washed wall",
                                                      "east damp-stained lime-washed wall"])   # north has its wall; the shelf is no wall
        self.assertTrue(all(m["h"] == 3 for m in added))

    def test_the_turned_view_sees_its_side_wall(self):
        rows = json.loads(sets.plate_boxes({"plans": {"room": NHUNG}}, "room", "looking_north-west", (1216, 832)))
        self.assertTrue(any(r["desc"].startswith("west damp-stained lime-washed wall,") for r in rows))

    def test_the_door_stays_in_front_of_its_wall(self):
        rows = json.loads(sets.plate_boxes({"plans": {"room": NHUNG}}, "room", "toward_door", (1216, 832)))
        self.assertTrue(any(r["desc"].startswith("weathered plank door with wooden latch,") for r in rows))

    def test_plan_left_alone_outdoors_and_not_changed_in_place(self):
        yard = {**NHUNG, "indoor": False}
        self.assertIs(sets.room_walls(yard), yard)
        sets.room_walls(NHUNG)
        self.assertEqual(len(NHUNG["landmarks"]), 5)

    def test_a_room_without_any_wall_gets_four(self):
        bare = {"size": 4, "indoor": True, "landmarks": [], "cams": {}}
        self.assertEqual(len(sets.room_walls(bare)["landmarks"]), 4)


if __name__ == "__main__":
    unittest.main()
