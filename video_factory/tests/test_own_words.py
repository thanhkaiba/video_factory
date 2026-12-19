"""A scene the director wrote in full gets nothing said after it: no place look, no period look (RO/JP 2026-12-19)."""
import unittest

from app import jobs

SB = {"period_look": "Romania in the late 2000s: grey communist-era apartment blocks, beige CRT monitors, boxy Dacia cars",
      "places": [{"name": "the police station", "look": "A plain grey four-storey building, a parking strip with a white Dacia, thin linden trees"}]}
LONG = ("Brașov police station corridor in September 2007: worn linoleum, pale green walls, a notice board and wooden office "
        "doors. Through one open door a missing-person file lies on a desk. A man in his late thirties in a light blue police "
        "shirt walks away down the corridor, seen from behind, flat fluorescent light, medium-wide view.")


class OwnWords(unittest.TestCase):
    def test_a_scene_written_in_full_takes_neither_look(self):
        self.assertTrue(jobs.written_in_full(LONG))
        got = jobs._full_prompt({}, LONG, SB, place_look=SB["places"][0]["look"], own_words=True)
        self.assertNotIn("parking strip", got)
        self.assertNotIn("CRT monitors", got)
        self.assertIn("pale green walls", got)

    def test_a_short_scene_still_takes_its_place_or_the_period(self):
        self.assertFalse(jobs.written_in_full("A quiet corridor."))
        self.assertIn("parking strip", jobs._full_prompt({}, "A quiet corridor.", SB, place_look=SB["places"][0]["look"]))
        self.assertIn("CRT monitors", jobs._full_prompt({}, "A quiet corridor.", SB))

    def test_the_channel_style_comes_first_when_there_is_one(self):
        self.assertTrue(jobs._full_prompt({"style_prompt": "35mm film photograph"}, LONG, SB, own_words=True).startswith("35mm film photograph"))


if __name__ == "__main__":
    unittest.main()
