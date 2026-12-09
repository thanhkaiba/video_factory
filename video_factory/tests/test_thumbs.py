"""Small pictures for the review pages: made once, made again when the picture changes, never outside the project."""
import os
import tempfile
import time
import unittest
from pathlib import Path

from PIL import Image

from app import thumbs


class ThumbTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="vf_thumb_"))
        (self.root / "images").mkdir()
        self.pic = self.root / "images" / "000.png"
        Image.new("RGB", (1920, 1088), (200, 30, 30)).save(self.pic)

    def test_a_thumbnail_is_small_and_kept(self):
        out = thumbs.thumb(self.root, "images/000.png", 480)
        self.assertEqual(out.parent, self.root / "_thumbs")
        self.assertEqual(out.suffix, ".webp")
        with Image.open(out) as im:
            self.assertEqual(im.width, 480)
            self.assertEqual(im.height, round(1088 * 480 / 1920))
        self.assertLess(out.stat().st_size, self.pic.stat().st_size)
        made = out.stat().st_mtime_ns
        again = thumbs.thumb(self.root, "images/000.png", 480)
        self.assertEqual(again.stat().st_mtime_ns, made)   # not made twice

    def test_widths_are_rounded_up_to_a_few_sizes(self):
        self.assertEqual(thumbs.width(400), 480)
        self.assertEqual(thumbs.width(10_000), 1280)
        self.assertEqual(thumbs.width("x"), 480)
        out = thumbs.thumb(self.root, "images/000.png", 300)
        with Image.open(out) as im:
            self.assertEqual(im.width, 320)

    def test_a_changed_picture_gets_a_new_thumbnail(self):
        out = thumbs.thumb(self.root, "images/000.png", 160)
        with Image.open(out) as im:
            self.assertGreater(im.getpixel((5, 5))[0], 150)
        Image.new("RGB", (1920, 1088), (10, 10, 220)).save(self.pic)
        later = time.time() + 5
        os.utime(self.pic, (later, later))
        out = thumbs.thumb(self.root, "images/000.png", 160)
        with Image.open(out) as im:
            self.assertGreater(im.getpixel((5, 5))[2], 150)

    def test_a_small_picture_is_not_blown_up(self):
        Image.new("RGB", (100, 60)).save(self.root / "images" / "tiny.png")
        with Image.open(thumbs.thumb(self.root, "images/tiny.png", 480)) as im:
            self.assertEqual(im.size, (100, 60))

    def test_paths_outside_the_project_are_refused(self):
        outside = self.root.parent / f"{self.root.name}_secret.png"
        Image.new("RGB", (10, 10)).save(outside)
        try:
            for bad in ("../" + outside.name, "images/../../" + outside.name, str(outside), "_thumbs/x.webp", ""):
                with self.assertRaises((ValueError, FileNotFoundError), msg=bad):
                    thumbs.thumb(self.root, bad, 160)
        finally:
            outside.unlink()

    def test_only_pictures_and_clips(self):
        (self.root / "storyboard.json").write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            thumbs.thumb(self.root, "storyboard.json", 160)
        with self.assertRaises(FileNotFoundError):
            thumbs.thumb(self.root, "images/999.png", 160)


if __name__ == "__main__":
    unittest.main()
