"""Each person of a crowded or wide scene drawn again on their own (the owner, 2026-12-07: on the rented 4090 the
wide scenes 12, 97, 107 got wrong faces, people in the wrong place, people missing - FLUX 3 Klein takes about four
reference pictures, so from the fourth person on a crowd was drawn from words, and every face was tiny). Like
ComfyUI's FaceDetailer: the person's box is cut out, drawn large from their own sheet, pasted back feathered."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from app import cast, sets
from app.pipeline import images


def scene(n=5, size=.35):
    return {"shot": "wide", "cast": [f"P{i}" for i in range(n)],
            "layout": [{"who": f"P{i}", "x": .1 + .18 * i, "feet": .9, "size": size, "pose": "sit", "facing": "front"} for i in range(n)]}


class DetailTest(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.pic = self.d / "012.png"
        Image.new("RGB", (1344, 768), (10, 200, 10)).save(self.pic)
        self.sheet = self.d / "sheet.png"
        Image.new("RGB", (64, 96), (0, 0, 0)).save(self.sheet)
        self.calls = []

        def gen(prompt, neg, w, h, out, backend=None, refs=None):
            self.calls.append({"prompt": prompt, "w": w, "h": h, "refs": refs})
            Image.new("RGB", (w, h), (250, 0, 0)).save(out)
        self.p = [mock.patch.object(images, "generate", side_effect=gen),
                  mock.patch.object(cast, "find", side_effect=lambda cid, n: {"name": n, "look": f"{n}'s look"}),
                  mock.patch.object(sets, "pic", return_value=self.sheet),
                  mock.patch("app.jobs._full_prompt", side_effect=lambda cfg, p, sb, **k: p),
                  mock.patch("app.jobs._negative", return_value="")]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in self.p:
            x.stop()

    def test_every_person_of_a_crowd_is_drawn_again_from_their_own_sheet(self):
        n = sets.detail_people({"id": 1, "config": {}}, {}, scene(5), self.pic, (1344, 768))
        self.assertEqual(n, 5)
        self.assertEqual(len(self.calls), 5)
        for c in self.calls:
            self.assertEqual(len(c["refs"]), 2)                 # the cut-out, then that person's sheet only
            self.assertEqual(Path(c["refs"][1]), self.sheet)
            self.assertGreaterEqual(max(c["w"], c["h"]), 1000)  # drawn large
            self.assertEqual((c["w"] % 16, c["h"] % 16), (0, 0))
        self.assertIn("P0's look", self.calls[0]["prompt"])

    def test_only_the_boxes_change(self):
        sets.detail_people({"id": 1, "config": {}}, {}, scene(2, .3), self.pic, (1344, 768))
        im = Image.open(self.pic).convert("RGB")
        self.assertEqual(im.size, (1344, 768))
        self.assertEqual(im.getpixel((1340, 5)), (10, 200, 10))      # far from everyone: untouched
        self.assertNotEqual(im.getpixel((int(.1 * 1344), int(.75 * 768))), (10, 200, 10))  # inside P0's box: redrawn

    def test_two_large_people_with_their_faces_are_left_as_drawn(self):
        sc = {"shot": "over_shoulder", "cast": ["A", "B"], "layout": [
            {"who": "A", "x": .15, "feet": 1.6, "size": 1.4, "pose": "stand", "facing": "back"},
            {"who": "B", "x": .6, "feet": 1.1, "size": .9, "pose": "stand", "facing": "front"}]}
        self.assertEqual(sets.detail_people({"id": 1, "config": {}}, {}, sc, self.pic, (1344, 768)), 0)
        self.assertEqual(self.calls, [])

    def test_extras_and_close_shots_of_hands_are_not_detailed(self):
        sc = scene(4)
        sc["layout"][0]["who"] = "extra"
        self.assertEqual(sets.detail_people({"id": 1, "config": {}}, {}, sc, self.pic, (1344, 768)), 3)
        self.calls.clear()
        self.assertEqual(sets.detail_people({"id": 1, "config": {}}, {}, {**scene(4), "shot": "hands"}, self.pic, (1344, 768)), 0)


if __name__ == "__main__":
    unittest.main()
