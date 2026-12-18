"""A room's camera outside its walls, and a room's look never used as a house's outside (Wattenbüll, 2026-12-18)."""
import unittest

from app import sets

PUB = {"size": 14.0, "indoor": True,
       "cams": {"outside_quay": {"x": 7.0, "y": 0.5, "to_x": 7.0, "to_y": 4.0},
                "toward_door": {"x": 7.0, "y": 10.8, "to_x": 7.0, "to_y": 4.0},
                "behind_bar": {"x": 6.5, "y": 12.4, "to_x": 6.5, "to_y": 6.0},
                "off_floor": {"x": 7.0, "y": -2.0, "to_x": 7.0, "to_y": 4.0}},
       "landmarks": [{"what": "red-brick front wall", "x": 7, "y": 4, "w": 14, "d": 0.4, "h": 3, "divides": True},
                     {"what": "long dark wooden bar", "x": 7, "y": 11.6, "w": 7, "d": 0.8, "h": 1.1, "divides": True}]}


class RoomOutside(unittest.TestCase):
    def test_a_camera_in_front_of_the_front_wall_is_outside(self):
        self.assertTrue(sets.outside_room(PUB, "outside_quay"))
        self.assertTrue(sets.outside_room(PUB, "off_floor"))

    def test_cameras_in_the_room_are_inside(self):
        self.assertFalse(sets.outside_room(PUB, "toward_door"))
        # the bar is no wall: behind it is still the room
        self.assertFalse(sets.outside_room(PUB, "behind_bar"))

    def test_an_open_air_place_has_no_outside(self):
        self.assertFalse(sets.outside_room({**PUB, "indoor": False}, "outside_quay"))

    def test_a_room_look_is_not_the_house_outside(self):
        st = {"places": [{"name": "Hilde's kitchen", "look": "A cosy old cottage kitchen with white cupboards."},
                         {"name": "the boat shed", "look": "A tarred wooden shed on the shore."}],
              "plans": {"Hilde's kitchen": {"indoor": True}, "the boat shed": {"indoor": False}}}
        self.assertEqual(sets.building_look(st, "the village", "Hilde's red-brick cottage"), "")
        self.assertIn("tarred wooden shed", sets.building_look(st, "the village", "boat shed"))


class NoteDropsTheNight(unittest.TestCase):
    def test_a_noted_angle_loses_its_night_and_changed_pictures(self):
        import tempfile
        from pathlib import Path
        from unittest import mock

        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            lib = {"places": {"the pub": {"angles": {"toward_door": {"ok": False}}}}, "objects": {}}
            from app import erase_note

            with mock.patch.object(sets, "_lib_dir", return_value=d), mock.patch.object(sets, "library", return_value=lib), \
                    mock.patch.object(sets, "save_library"), mock.patch.object(erase_note, "apply", side_effect=lambda p, n, *a: n):
                day = sets.plate(1, "the pub", "toward_door")
                night = sets.plate(1, "the pub", "toward_door", hour="night")
                gone = sets.plate(1, "the pub", "toward_door", gone=("bar",))
                other = sets.plate(1, "the pub", "toward_door_2", hour="night")
                block = day.with_name(day.stem + ".blockout.png")
                for f in (day, night, gone, other, block):
                    f.write_bytes(b"x")
                sets.note_place({"id": 1, "config": {}}, "place", "the pub|toward_door", "tables and chairs only")
                self.assertFalse(day.exists() or night.exists() or gone.exists())
                self.assertTrue(other.exists() and block.exists())
                self.assertEqual(lib["places"]["the pub"]["angles"]["toward_door"]["fix"], "tables and chairs only")


if __name__ == "__main__":
    unittest.main()
