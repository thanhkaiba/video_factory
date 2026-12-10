"""Each person of the start frame is painted again from their own sheet, in their own outline from the 3D's id map.
Tập 5 trial (2026-12-10): with all the sheets at once Klein put Cường in Bà Sửu's mustard shirt and kept Z-Image's
bald head and long white hair on him."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from app import rig
from app.pipeline import rigdraw


def id_map(path: Path, boxes: dict) -> None:
    im = Image.new("RGB", (200, 100))
    for col, box in boxes.items():
        im.paste(col, box)
    im.save(path)


class Masks(unittest.TestCase):
    def test_exact_colours_and_the_old_agx_ones(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ids.png"
            id_map(p, {(255, 0, 0): (0, 0, 50, 100), (110, 197, 81): (100, 0, 150, 100), (30, 30, 30): (160, 0, 200, 100)})
            m = rig.person_masks(p, {"ids": {"Cường": [1, 0, 0], "Bà Tư": [0, 1, 0], "Bà Sửu": [0, 0, 1]}})
        self.assertEqual(m["Cường"].getbbox(), (0, 0, 50, 100))
        self.assertEqual(m["Bà Tư"].getbbox(), (100, 0, 150, 100))   # drawn through AgX: 110,197,81
        self.assertNotIn("Bà Sửu", m)                                # not in the frame; the dark wall is nobody

    def test_no_ids_no_masks(self):
        self.assertEqual(rig.person_masks(Path("x.png"), {}), {})


class OnePerson(unittest.TestCase):
    def test_only_the_person_changes(self):
        with tempfile.TemporaryDirectory() as d:
            src, sheet = Path(d) / "start.png", Path(d) / "sheet.png"
            Image.new("RGB", (400, 200), (0, 0, 255)).save(src)
            Image.new("RGB", (64, 64)).save(sheet)
            mask = Image.new("L", (400, 200))
            mask.paste(255, (150, 40, 250, 190))
            sent = []

            def run(g, kind):
                sent.append(g)
                w, h = g["7"]["inputs"]["latent_image"] and (0, 0)
                import io
                b = io.BytesIO()
                Image.new("RGB", (256, 256), (255, 0, 0)).save(b, "PNG")
                return b.getvalue()

            with mock.patch.object(rigdraw.images, "comfy_run", side_effect=run), \
                    mock.patch.object(rigdraw, "_send", side_effect=lambda p, ext="": Path(p).name):
                self.assertTrue(rigdraw.person(src, mask, "words", sheet, 77, src))
            pic = Image.open(src).convert("RGB")
            self.assertEqual(pic.getpixel((200, 110)), (255, 0, 0))   # the person: drawn again
            self.assertEqual(pic.getpixel((10, 10)), (0, 0, 255))     # the place: as it was
            g = sent[0]
            self.assertEqual(g["43"]["class_type"], "ReferenceLatent")   # one sheet, only this person's
            self.assertEqual(g["7"]["inputs"]["latent_image"], ["34", 0])
            self.assertEqual(g["7"]["inputs"]["denoise"], .8)

    def test_a_tiny_person_is_left(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "start.png"
            Image.new("RGB", (400, 200)).save(src)
            mask = Image.new("L", (400, 200))
            mask.paste(255, (10, 10, 14, 14))
            with mock.patch.object(rigdraw.images, "comfy_run") as run:
                self.assertFalse(rigdraw.person(src, mask, "words", src, 77, src))
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
