"""A character sheet is cut out of whatever the model painted behind it and set on plain grey (the owner, 2026-12-07:
"nên có luồng cắt người nhân vật mẫu khỏi background"): every scene copies the sheet, backdrop and all."""
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

TMP = Path(__file__).with_name("_cutout_test.png")


def sheet():
    im = Image.new("RGB", (100, 200), (40, 160, 60))          # a rice field behind
    im.paste((120, 60, 160), (30, 20, 70, 190))               # the person
    im.save(TMP)


def matte(box):
    def cut(im, model=None):
        a = Image.new("L", im.size, 0)
        a.paste(255, box)
        out = im.convert("RGBA")
        out.putalpha(a)
        return out
    return cut


class CutoutTest(unittest.TestCase):
    def setUp(self):
        from app import cutout
        self.c = cutout
        sheet()
        self.addCleanup(lambda: TMP.unlink(missing_ok=True))

    def test_the_person_stays_and_the_backdrop_turns_plain(self):
        with mock.patch.object(self.c, "_cut", side_effect=matte((30, 20, 70, 190))):
            self.assertTrue(self.c.plain(TMP))
        im = Image.open(TMP).convert("RGB")
        self.assertEqual(im.getpixel((50, 100)), (120, 60, 160))
        self.assertEqual(im.getpixel((5, 5)), self.c.GREY)
        self.assertEqual(im.getpixel((95, 195)), self.c.GREY)
        self.assertEqual(im.size, (100, 200))

    def test_a_cut_that_found_almost_nothing_or_everything_leaves_the_picture(self):
        before = Image.open(TMP).convert("RGB").tobytes()
        for box in ((48, 98, 52, 102), (0, 0, 100, 200)):
            with mock.patch.object(self.c, "_cut", side_effect=matte(box)):
                self.assertFalse(self.c.plain(TMP))
            self.assertEqual(Image.open(TMP).convert("RGB").tobytes(), before)

    def test_a_machine_without_the_cutter_goes_on_unchanged(self):
        before = Image.open(TMP).convert("RGB").tobytes()
        with mock.patch.object(self.c, "_cut", side_effect=ImportError("no rembg")):
            self.assertFalse(self.c.plain(TMP))
        self.assertEqual(Image.open(TMP).convert("RGB").tobytes(), before)

    def test_a_drawn_sheet_is_cut_and_a_place_is_not(self):
        from app import sets
        from app.pipeline import images

        def gen(prompt, negative, w, h, out, **k):
            Image.new("RGB", (8, 8)).save(out)

        ch = {"id": 1, "config": {"style_prompt": "ink"}}
        with mock.patch.object(images, "generate", side_effect=gen), mock.patch.object(sets.cutout, "plain", return_value=True) as cut:
            sets._gen(ch, {}, "a woman, plain light grey studio background", 64, 64, TMP, plain=True)
            self.assertEqual(cut.call_count, 1)
            sets._gen(ch, {}, "a courtyard", 64, 64, TMP, people=False)
            self.assertEqual(cut.call_count, 1)


if __name__ == "__main__":
    unittest.main()
