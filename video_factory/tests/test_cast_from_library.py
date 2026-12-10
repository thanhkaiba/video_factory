"""The storyboard's cast follows the channel's library (the look the sheets are drawn from): Tập 5's Bà Tư was drawn
in brown from the storyboard's words while her sheet wore a checked headscarf and a purple blouse."""
import unittest

from app import jobs


class CastFromLibrary(unittest.TestCase):
    def test_the_library_look_replaces_the_writers(self):
        sb = {"cast": [{"name": "Bà Tư", "look": "dark brown headscarf"}, {"name": "Lâm", "look": "a boy"}]}
        logs = []
        got = jobs._cast_from_library(sb, {"Bà Tư": "checked headscarf, purple blouse"}, logs.append)
        self.assertEqual(got, ["Bà Tư"])
        self.assertEqual(sb["cast"][0]["look"], "checked headscarf, purple blouse")
        self.assertEqual(sb["cast"][1]["look"], "a boy")   # not in the library: the writer's look stays
        self.assertIn("Bà Tư", logs[0])

    def test_nothing_to_say_when_they_agree(self):
        sb = {"cast": [{"name": "Bà Tư", "look": "same"}]}
        logs = []
        self.assertEqual(jobs._cast_from_library(sb, {"Bà Tư": "same", "Ghost": "x"}, logs.append), [])
        self.assertEqual(logs, [])


if __name__ == "__main__":
    unittest.main()
