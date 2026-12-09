"""The picture words' rules are read live from data/rules/prompt.json (rules.py): a fix reaches the next picture with
no restart. The first one: a night scene's style says its night light - the channel's "warm gentle natural light,
fresh soft colours" leads every prompt and drew Tập 4 scene 53 (a side room at night, a kerosene lamp its only light)
as a bright daytime room."""
from tests import isolate

isolate.data("vf_night_style_test_")

import json  # noqa: E402
import os  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402

from app import jobs, rules  # noqa: E402

STYLE = ("2D hand-drawn animated film still, clean confident line art, soft flat cel shading, warm gentle natural light, "
         "fresh soft colours with earthy browns and rice-field greens, simple uncluttered watercolour backgrounds")
NIGHT = "A cramped side room at night; the kerosene lamp is the only light."


def write(d):
    f = rules.file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(d), encoding="utf-8")
    t = time.time() + 5 + len(json.dumps(d)) % 7   # a new mtime even within the same second
    os.utime(f, (t, t))


class NightStyle(unittest.TestCase):
    def setUp(self):
        rules.file().unlink(missing_ok=True)

    def test_a_lamp_lit_room_drops_the_daylight_of_the_style(self):
        got = rules.style_for(STYLE, NIGHT)
        self.assertNotIn("natural light", got)
        self.assertNotIn("fresh soft colours", got)
        self.assertIn("clean confident line art", got)
        self.assertIn("dark night scene", got)
        full = jobs._full_prompt({"style_prompt": STYLE}, "A room by candlelight.", people=False)
        self.assertTrue(full.startswith("2D hand-drawn animated film still"))
        self.assertIn("dark night scene", full)
        self.assertTrue(rules.file().exists())   # written with the defaults, to be edited

    def test_a_day_scene_keeps_the_style(self):
        self.assertEqual(rules.style_for(STYLE, "A courtyard at grey noon."), STYLE)

    def test_an_edit_of_the_file_reaches_the_next_picture(self):
        write({"style_swaps": [], "after_scene": [{"when": r"\bwinter\b", "add": "a low grey overcast sky"}]})
        self.assertEqual(rules.style_for(STYLE, NIGHT), STYLE)   # the night swap taken out: as the file says
        self.assertIn("a low grey overcast sky", jobs._full_prompt({"style_prompt": STYLE}, "A yard in winter.", people=False))
        # half written: the last good rules stay
        rules.file().write_text("{", encoding="utf-8")
        os.utime(rules.file(), (time.time() + 60, time.time() + 60))
        self.assertEqual(rules.after_scene("A yard in winter."), "a low grey overcast sky")
        # a bad regex skips its rule
        write({"style_swaps": [{"when": "(", "drop": "light", "add": "x"}]})
        self.assertEqual(rules.style_for(STYLE, NIGHT), STYLE)


if __name__ == "__main__":
    unittest.main()
