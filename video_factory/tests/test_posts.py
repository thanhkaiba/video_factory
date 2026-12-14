"""Picture posts (app/posts.py): Flow's sparkle comes off exactly, bubbles do not overlap, the owner's edits re-make
the picture, a thrown-away post is moved, never deleted."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from app import config, posts


def _scene(seed=1):
    """A busy picture (stripes and noise), like a drawing under the mark."""
    r = np.random.default_rng(seed)
    y, x = np.mgrid[0:posts.H, 0:posts.W]
    base = np.stack([(x * 3 + y) % 200 + 20, (y * 2) % 180 + 40, (x + y * 5) % 150 + 60], -1).astype(np.float32)
    return np.clip(base + r.normal(0, 6, base.shape), 0, 255).round()


def _marked(px, at=(904, 1216)):
    a = np.asarray(Image.open(posts.MARKS / "big_alpha.png").convert("L"), np.float32)[..., None] / 255.0
    h, w = a.shape[:2]
    x0, y0 = at[0] - w // 2, at[1] - h // 2
    out = px.copy()
    out[y0:y0 + h, x0:x0 + w] = a * 255 + (1 - a) * out[y0:y0 + h, x0:x0 + w]
    return out.round()


class Unmark(unittest.TestCase):
    def test_sparkle_comes_off(self):
        px = _scene()
        seen = _marked(px)
        got = np.asarray(posts.unmark(Image.fromarray(seen.astype(np.uint8))), np.float32)
        box = (slice(1216 - 56, 1216 + 56), slice(904 - 56, 904 + 56))
        self.assertGreater(np.abs(seen[box] - px[box]).mean(), 5)          # the mark was there
        self.assertLess(np.abs(got[box] - px[box]).mean(), 2.5)            # and is gone

    def test_no_mark_no_change(self):
        px = _scene(2)
        got = np.asarray(posts.unmark(Image.fromarray(px.astype(np.uint8))), np.float32)
        self.assertLess(np.abs(got - px).mean(), 0.05)


class Layout(unittest.TestCase):
    def test_bubbles_do_not_overlap(self):
        lines = [{"who": "A", "said": "Bà Nhung ơi, nồi canh cua nhà tôi vừa chín, tôi múc sang bà một bát đây!"},
                 {"who": "B", "said": "Cửa có đóng bao giờ đâu, cứ vào đây ngồi chơi đã!"}]
        spots = {"A": (460, 780, 700), "B": (520, 800, 720)}   # two heads close together
        got = posts.place(lines, spots, posts.WRAP)
        (ax, ay, *_), (bx, by, *_) = got
        (aw, ah), (bw, bh) = (posts._size(l["said"], posts.WRAP) for l in lines)
        apart = abs(ax - bx) >= (aw + bw) / 2 or abs(ay - by) >= (ah + bh) / 2
        self.assertTrue(apart, got)
        self.assertEqual(got[0][2:], [460, 780])                            # the tail aims at the mouth
        for cx, cy, *_ in got:
            self.assertTrue(0 < cx < posts.W and 0 < cy < posts.H)


    def test_bubbles_keep_off_faces(self):
        lines = [{"who": "A", "said": "Bà Mận ơi, cho tôi xin mồi lửa."}, {"who": "B", "said": "Lấy đi bà, lửa cho đi có nghèo đâu."}]
        spots = {"A": (775, 600, 470), "B": (330, 770, 640)}
        faces = posts._faces(spots)
        for l, (cx, cy, *_) in zip(lines, posts.place(lines, spots, posts.WRAP)):
            bw, bh = posts._size(l["said"], posts.WRAP)
            box = (cx - bw // 2, cy - bh // 2, cx + bw // 2, cy + bh // 2)
            for f in faces:
                self.assertFalse(box[0] < f[2] and f[0] < box[2] and box[1] < f[3] and f[1] < box[3], (box, f))


class Store(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.old = config.DATA
        config.DATA = self.dir

    def tearDown(self):
        config.DATA = self.old
        shutil.rmtree(self.dir, ignore_errors=True)

    def _post(self):
        p = {"id": "20261214-010000", "at": 0, "topic": "ti vi", "people": ["A", "B"], "scene": "s",
             "lines": [{"who": "A", "said": "Lét chưa?!"}], "status": "st", "state": "ready", "layout": [[300, 200, 600, 400]],
             "mark": [980, 1250], "wrap": 400, "fb": None, "error": ""}
        posts.save(7, p)
        Image.fromarray(_scene().astype(np.uint8)).save(posts.picture(7, p["id"], "clean"))
        return p

    def test_edit_remakes_picture(self):
        p = self._post()
        with mock.patch.object(posts.brand, "file", return_value=self.dir / "none.png"):
            got = posts.edit(7, p["id"], {"layout": [[500, 300, 520, 700]], "status": "mới"})
        self.assertEqual(got["layout"], [[500, 300, 520, 700]])
        self.assertEqual(got["status"], "mới")
        self.assertTrue(posts.picture(7, p["id"]).exists())

    def test_remove_moves_to_bin(self):
        p = self._post()
        posts.remove(7, p["id"])
        self.assertEqual(posts.all_of(7), [])
        self.assertTrue((self.dir / "channels" / "7" / "posts" / "_bin" / p["id"] / "post.json").exists())

    def test_bad_id_refused(self):
        with self.assertRaises(posts.PostError):
            posts.load(7, "../x")


if __name__ == "__main__":
    unittest.main()
