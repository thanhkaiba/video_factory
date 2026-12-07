"""A scene picture drawn before its references is drawn again. Tập 4 (the owner, 2026-12-07): 163 pictures from a
rented GPU, with the characters and places of that time, were kept as passed against the new ones."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from app import jobs


class StalePictures(unittest.TestCase):
    def test_older_than_a_reference_or_missing_one_is_put_aside(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            imgs = d / "images"
            imgs.mkdir()
            face, plate = d / "thao.jpg", d / "plate.png"
            for k in range(3):
                (imgs / f"{k:03d}.png").write_bytes(b"x")
            face.write_bytes(b"x")
            plate.write_bytes(b"x")
            now = time.time()
            os.utime(imgs / "000.png", (now - 100, now - 100))   # drawn before the new face
            os.utime(face, (now - 50, now - 50))
            for f in (imgs / "001.png", imgs / "002.png", plate):
                os.utime(f, (now, now))
            os.utime(plate, (now - 200, now - 200))
            refs = {0: [("Thảo's face", face)], 1: [("Thảo's face", face)], 2: [("gone", d / "missing.png")]}
            sb = {"scenes": [{"n": 0}, {"n": 1}, {"n": 2}]}
            with mock.patch.object(jobs, "scene_files", side_effect=lambda vid, i: (None, imgs / f"{i:03d}.png")), \
                    mock.patch.object(jobs, "set_brief", side_effect=lambda ch, cfg, sb, sc, size, boxes: ("", refs[sc["n"]])), \
                    mock.patch.object(jobs.images, "size_for", return_value=(1216, 832)):
                out = jobs.stale_pictures(1, {"id": 1}, {}, sb, True)
            self.assertEqual(out, [0, 2])
            self.assertTrue((imgs / "001.png").exists())
            self.assertTrue((imgs / "old" / "000.png").exists())


if __name__ == "__main__":
    unittest.main()
