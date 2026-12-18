"""A sheet's cut that takes part of the person away is caught (Jonas's coat shoulder and half his neck, 2026-12-18)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw

from app import cutout


def portrait() -> Image.Image:
    im = Image.new("RGB", (400, 400), (225, 225, 225))
    d = ImageDraw.Draw(im)
    d.ellipse((150, 60, 250, 180), fill=(200, 160, 130))   # the face
    d.rectangle((60, 260, 340, 400), fill=(25, 30, 50))     # the dark coat over both shoulders
    return im


def person(cut_shoulder: bool) -> Image.Image:
    a = Image.new("L", (400, 400), 0)
    d = ImageDraw.Draw(a)
    d.ellipse((150, 60, 250, 180), fill=255)
    d.rectangle((60, 260, 220 if cut_shoulder else 340, 400), fill=255)
    return a


class CutoutGuard(unittest.TestCase):
    def test_a_clean_cut_takes_only_the_backdrop(self):
        self.assertLess(cutout.ate(portrait(), person(False)), cutout.ATE)

    def test_a_cut_that_took_a_shoulder_is_caught(self):
        self.assertGreater(cutout.ate(portrait(), person(True)), cutout.ATE)

    def _plain(self, cuts):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "p.png"
            portrait().save(f)

            def cut(im, model=cutout.MODEL):
                rgba = im.convert("RGBA")
                rgba.putalpha(cuts[model])
                return rgba

            with mock.patch.object(cutout, "_cut", side_effect=cut):
                ok = cutout.plain(f)
            return ok, Image.open(f).convert("RGB").getpixel((330, 390))

    def test_the_other_cutter_is_tried(self):
        ok, px = self._plain({cutout.MODEL: person(True), cutout.OTHER: person(False)})
        self.assertTrue(ok)
        self.assertEqual(px, (25, 30, 50))   # the shoulder is kept

    def test_both_bad_keeps_the_picture_as_drawn(self):
        ok, px = self._plain({cutout.MODEL: person(True), cutout.OTHER: person(True)})
        self.assertFalse(ok)
        self.assertEqual(px, (25, 30, 50))


if __name__ == "__main__":
    unittest.main()
