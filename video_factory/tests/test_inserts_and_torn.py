"""Tập 4's three groups of bad pictures (the owner, 2026-12-08), each from words or references the model was given:
A - an insert (hands on a basket) drawn with the whole New Year meal behind, every face looking at the camera;
B - the back garden after its duck pen was pulled down, drawn with the pen again (the place's look still named it, a
    prop's picture showed it, and the changed place's picture kept it);
C - scene 90 set in the courtyard while its words opened in the kitchen; scene 39 (a foot on a boat) given two hands."""
import unittest
from pathlib import Path
from unittest import mock

from tests import isolate  # noqa: E402

isolate.data("vf_inserts_test_")

from app import sets  # noqa: E402

GARDEN = ("The garden behind the house: straight rows of mustard greens on dark damp earth, with a duck pen of sharpened "
          "pale split-bamboo stakes lashed with bamboo strips in the middle, full of rice-straw nests. A tall bamboo hedge "
          "runs along two sides beside a banana clump.")
TORN = ["bamboo duck pen with straw nests"]


class Inserts(unittest.TestCase):
    def test_the_people_around_a_hand_are_not_drawn(self):
        text = ("In the near foreground, the thin fingers of a 32-year-old Vietnamese woman tighten around the rim of a basket. "
                "Beyond, softly blurred, lies a red-brick courtyard with a straw mat. In the centre a lean 34-year-old "
                "Vietnamese man sits on the mat, facing the camera. Lâm smiles. Tight close view of the hand on the rim.")
        got = sets.only_what_is_close(text, ["Lâm"])
        self.assertIn("fingers of a 32-year-old", got)
        self.assertIn("red-brick courtyard", got)
        self.assertNotIn("34-year-old", got)
        self.assertNotIn("Lâm", got)
        self.assertTrue(got.endswith(sets.BLUR_BEHIND))
        self.assertEqual(sets.only_what_is_close("A betel box on a mat. Its lid is closed."), "A betel box on a mat. Its lid is closed.")

    def test_an_insert_gets_no_place_look_and_its_words_lose_the_others(self):
        sb = {"places": [{"name": "yard", "look": "A wide courtyard with a haystack."}],
              "cast": [{"name": "Thảo"}, {"name": "Bà Nhung"}]}
        sc = {"place": "yard", "shot": "hands", "staged": {"frame": "insert", "on": "Thảo"},
              "image_prompt": "Thảo's hands grip the basket. Behind, Bà Nhung sits on the daybed."}
        self.assertEqual(sets.place_look(sb, sc), "")
        self.assertEqual(sets.drawn_words(sc, sb), "Thảo's hands grip the basket. " + sets.BLUR_BEHIND)
        wide = {**sc, "shot": "wide", "staged": {"frame": "wide"}}
        self.assertEqual(sets.place_look(sb, wide), "A wide courtyard with a haystack.")

    def test_hands_only_when_the_words_show_hands(self):
        foot = {"shot": "hands", "image_prompt": "Close view at ankle height of one bare foot in a sandal stepping onto a boat."}
        self.assertFalse(sets.hands_words(foot))
        self.assertTrue(sets.hands_words({"shot": "hands", "image_prompt": "Two thin hands push the stake into the soil."}))


class Torn(unittest.TestCase):
    def test_the_place_look_drops_what_was_pulled_down(self):
        got = sets.without_torn(GARDEN, TORN)
        self.assertNotIn("pen", got)
        self.assertNotIn("nests", got)
        self.assertIn("straight rows of mustard greens on dark damp earth.", got)
        self.assertIn("A tall bamboo hedge", got)
        sb = {"places": [{"name": "the back garden", "look": GARDEN}]}
        sc = {"place": "the back garden", "shot": "wide", "staged": {"frame": "wide", "torn": TORN}}
        self.assertNotIn("duck pen", sets.place_look(sb, sc))
        before = {**sc, "staged": {"frame": "wide"}}
        self.assertIn("duck pen", sets.place_look(sb, before))

    def test_a_pulled_down_prop_is_not_drawn_from_its_picture(self):
        sc = {"props": ["the duck pen", "the bamboo stake"], "staged": {"torn": TORN}}
        self.assertEqual(sets.props_now(sc), ["the bamboo stake"])
        self.assertEqual(sets.props_now({"props": ["the duck pen"]}), ["the duck pen"])

    def test_the_changed_place_is_drawn_from_the_built_one_with_the_pen_painted_out(self):
        from PIL import Image, ImageDraw

        work = Path(isolate.__file__).parent.parent / "tests" / "_tmp_torn"
        work.mkdir(exist_ok=True)
        base = work / "base.png"
        img = Image.new("RGB", (400, 300), (120, 90, 60))           # earth
        ImageDraw.Draw(img).rectangle((150, 150, 250, 220), fill=(230, 210, 120))   # the pen, pale straw
        img.save(base)

        def angle_job(sb, place, angle, w, h, out, gone=()):
            return {"out": str(out), "gone": list(gone)}

        def render(jobs):
            for j in jobs:
                pic = Image.new("RGB", (400, 300), (40, 40, 40))
                if not j["gone"]:
                    ImageDraw.Draw(pic).rectangle((140, 140, 260, 230), fill=(200, 200, 200))
                pic.save(j["out"])
            return [Path(j["out"]) for j in jobs]

        from app import blockout
        with mock.patch.object(blockout, "angle_job", angle_job), mock.patch.object(blockout, "render", render), \
                mock.patch.object(sets, "_where", lambda pic, gone, hint: None):   # no AI: the layout's own box
            out = sets._painted_out({}, "the back garden", "from_gable", tuple(TORN), base, work / "clean.png")
        self.assertEqual(out, work / "clean.png")
        px = Image.open(out).convert("RGB").getpixel((200, 185))
        self.assertLess(abs(px[0] - 120) + abs(px[1] - 90) + abs(px[2] - 60), 60)   # the pen is earth now
        for f in work.glob("*"):
            f.unlink()
        work.rmdir()


class Elsewhere(unittest.TestCase):
    def test_words_that_open_in_another_place_are_named(self):
        sb = {"places": [{"name": "the Đỗ family courtyard"}, {"name": "the thatched kitchen"}], "scenes": []}
        sc = {"place": "the Đỗ family courtyard", "image_prompt": "Inside a dim smoke-blackened thatched kitchen hut, looking "
                                                                   "toward its doorway. Lâm speaks."}
        self.assertEqual(sets.elsewhere(sb, sc), "the thatched kitchen")
        self.assertEqual(sets.elsewhere(sb, {**sc, "place": "the thatched kitchen"}), "")
        sb["scenes"] = [{**sc, "staged": {"frame": "medium"}, "layout": []}]
        self.assertIn("lời tả ở the thatched kitchen nhưng cảnh đặt ở the Đỗ family courtyard", sets.risks(sb, 0))


if __name__ == "__main__":
    unittest.main()
