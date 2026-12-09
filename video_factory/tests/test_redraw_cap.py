"""A scene's checked tries are counted on disk, so a restart does not give it new ones (owner, 2026-12-09, after Tập 4's
scene 22 was rejected 16 times: "Đặt trần số lần vẽ lại cho mỗi cảnh, lưu bền qua cả khởi động lại")."""
from tests import isolate

isolate.data("vf_redraw_cap_test_")

import tempfile  # noqa: E402
import unittest  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest import mock  # noqa: E402

from PIL import Image  # noqa: E402

from app import jobs, redraws  # noqa: E402


def _paint(prompt, refs, out):
    Image.new("RGB", (64, 36), "gray").save(out)


class RedrawCap(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.imgs = [self.d / f"{k:03d}.png" for k in range(2)]
        self.logs: list[str] = []

    def run_once(self, ledger, todo=(0,), check=lambda i, f: (False, "no tray", 4), tries=3) -> int:
        drawn = []

        def paint(prompt, refs, out):
            drawn.append(out)
            _paint(prompt, refs, out)

        jobs.draw_pipelined(list(todo), lambda i: self.imgs[i], lambda i: ("p", []), paint, check, tries,
                            self.logs.append, lambda n: None, lambda: None, ledger=ledger)
        return len(drawn)

    def test_a_restart_does_not_give_a_scene_new_tries(self):
        with mock.patch.object(redraws, "cap", return_value=3):
            self.assertEqual(self.run_once(redraws.of(self.d)), 3)
            self.assertEqual(redraws.of(self.d).used, {0: 3})   # on disk
            self.imgs[0].unlink()   # the run stopped and the picture is gone: drawn again, once only
            self.assertEqual(self.run_once(redraws.of(self.d)), 1)
        kept = [m for m in self.logs if "giữ lần thử tốt nhất" in m][-1]
        self.assertIn("không vẽ lại nữa, chờ bạn quyết", kept)
        self.assertIn("giữ lần thử tốt nhất (4/10)", kept)   # still read by the scene review page

    def test_the_owners_flag_gives_the_tries_back(self):
        with mock.patch.object(redraws, "cap", return_value=2):
            led = redraws.of(self.d)
            self.run_once(led)
            led.reset(0)
            self.imgs[0].unlink()
            self.assertEqual(self.run_once(redraws.of(self.d)), 2)

    def test_a_picture_that_passes_uses_one_try(self):
        led = redraws.of(self.d)
        self.assertEqual(self.run_once(led, todo=(0, 1), check=lambda i, f: (True, "", 9)), 2)
        self.assertEqual(led.used, {0: 1, 1: 1})

    def test_without_a_ledger_it_draws_as_before(self):
        self.assertEqual(self.run_once(None, tries=3), 3)

    def test_the_cap_is_a_setting(self):
        with mock.patch.object(redraws.config, "get", side_effect=lambda k, d=None: 5 if k == "redraw_cap" else d):
            self.assertEqual(redraws.cap(), 5)
        led = redraws.Ledger(self.d / "x.json")
        with mock.patch.object(redraws, "cap", return_value=3):
            led.used = {0: 2}
            self.assertEqual(led.tries(0, 3), 1)
            led.used = {0: 7}
            self.assertEqual(led.tries(0, 3), 1)   # never under one: a scene with no picture is drawn


if __name__ == "__main__":
    unittest.main()
