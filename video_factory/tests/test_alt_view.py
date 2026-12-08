"""A scene's second camera position is drawn and checked with its own people (Tập 4 scene 107: a close view of Thảo
was drawn with Bà Mận's and Bà Sửu's faces, the scene's people, and judged against them: a stranger, rejected twice)."""
import unittest
from unittest import mock

from tests import isolate  # noqa: E402

isolate.data("vf_alt_view_test_")

from app import jobs  # noqa: E402
from app.pipeline import script  # noqa: E402

CAST = [{"name": "Thảo", "look": "A 32-year-old Vietnamese woman, short and thin"},
        {"name": "Bà Mận", "look": "A 62-year-old Vietnamese woman, medium height"},
        {"name": "Bà Sửu", "look": "A 55-year-old Vietnamese woman, short and stocky"}]
SCENE = {"narration": "Ông bênh chị.", "shot": "over_shoulder", "cast": ["Bà Mận", "Bà Sửu"], "speakers": ["Bà Mận"],
         "layout": [{"who": "Bà Mận", "x": 0.06}, {"who": "Bà Sửu", "x": 0.5}], "staged": {"on": "Bà Mận"},
         "image_prompt": "Wide view across a courtyard...",
         "alt_prompt": "Close view of the face and shoulders of a thin, wiry 32-year-old Vietnamese woman with a brown "
                       "square headscarf, eyes down, blurred guests on straw mats behind her."}


class AltView(unittest.TestCase):
    def test_the_editors_people_are_drawn(self):
        v = jobs.alt_view({"cast": CAST}, {**SCENE, "alt_cast": ["Thảo"]})
        self.assertEqual(v["cast"], ["Thảo"])
        self.assertEqual(v["speakers"], [])
        self.assertTrue(v["image_prompt"].startswith("Close view"))
        self.assertNotIn("layout", v)      # the first picture's blocking is the other camera's
        self.assertNotIn("staged", v)

    def test_what_was_said_of_the_first_picture_is_left_behind(self):
        sc = {**SCENE, "alt_cast": ["Thảo"], "things": [{"what": "tray"}], "staged_prompt": "Over-the-shoulder view of two",
              "image_fault": "the owner asked for Bà Mận and Bà Sửu exchanging a sidelong glance",
              "acting": {"Thảo": "head lowered", "Bà Mận": "turned right"}}
        v = jobs.alt_view({"cast": CAST}, sc)
        for k in ("things", "staged_prompt", "image_fault"):
            self.assertNotIn(k, v)
        self.assertEqual(v["acting"], {"Thảo": "head lowered"})
        self.assertEqual(sc["image_fault"][:9], "the owner")   # the scene itself is untouched

    def test_an_older_plan_finds_them_by_the_age_its_words_give(self):
        v = jobs.alt_view({"cast": CAST}, SCENE)
        self.assertEqual(v["cast"], ["Thảo"])

    def test_nobody_found_keeps_the_scenes_people(self):
        v = jobs.alt_view({"cast": CAST}, {**SCENE, "alt_prompt": "Close view of two hands on a brass tray, steam rising."})
        self.assertEqual(v["cast"], ["Bà Mận", "Bà Sửu"])

    def test_the_shot_size_follows_its_words(self):
        self.assertEqual(jobs.alt_view({"cast": CAST}, SCENE)["shot"], "close")   # an over-the-shoulder scene, a close second view
        wide = {**SCENE, "shot": "close", "alt_prompt": "Wide view of the whole courtyard, a 62-year-old woman on a mat."}
        self.assertEqual(jobs.alt_view({"cast": CAST}, wide)["shot"], "wide")
        self.assertEqual(jobs.alt_view({"cast": CAST}, wide)["cast"], ["Bà Mận"])


class EditorNamesThem(unittest.TestCase):
    def test_alt_cast_is_kept_only_for_known_people(self):
        scenes = [{"narration": f"line {k}", "image_prompt": "a courtyard", "shot": "wide"} for k in range(9)]
        sb = {"title": "t", "cast": CAST, "scenes": scenes}
        alt = "Close view of the face of a thin 32-year-old Vietnamese woman, brown headscarf, eyes down, lips pressed, grey midday, blurred guests behind her."
        out = {"scenes": [{"i": k, "tension": "peak" if k == 4 else "calm", "alt_prompt": alt if k == 4 else "",
                           "alt_cast": ["Thảo", "Somebody"] if k == 4 else [], "callout": ""} for k in range(9)], "routes": []}
        with mock.patch.object(script, "_ask", return_value=out) as ask:
            script.rhythm_pass.__wrapped__({"config": {"language": "vi"}}, sb, lambda *_: None) if hasattr(script.rhythm_pass, "__wrapped__") \
                else script.rhythm_pass({"config": {"language": "vi"}}, sb, lambda *_: None)
        self.assertEqual(scenes[4]["alt_cast"], ["Thảo"])
        self.assertNotIn("alt_cast", scenes[3])
        self.assertIn("- Thảo: A 32-year-old", ask.call_args[0][1])


if __name__ == "__main__":
    unittest.main()
