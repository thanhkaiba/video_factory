"""A helper machine that fails a picture does not fail the stage: the picture is drawn again on another machine.
2026-12-08, Tập 4: the 4090 dropped off the network mid-picture ("WinError 10060") and the whole picture stage
stopped with 19 of 181 scenes drawn, while this machine could go on."""
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from app import jobs
from app.pipeline import images

HELPER = "http://100.98.156.11:8188"


class HelperDrops(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.turns = iter([HELPER, None, None, None])
        images._helper_bad.pop(HELPER, None)

    def tearDown(self):
        images._helper_bad.pop(HELPER, None)

    def run_draw(self, paint):
        @contextmanager
        def lease(prefer_helper=False, cancel=None, who=None, space_ok=False):
            on = next(self.turns)
            images._tls.base = on
            try:
                yield on
            finally:
                images._tls.base = None

        logs = []
        with mock.patch.object(images, "drawing_on", lease), mock.patch.object(images, "helpers", return_value=[]):
            jobs.draw_pipelined([0], lambda i: self.d / f"{i:03d}.png", lambda i: ("p", []), paint, None, 2, logs.append,
                                lambda n: None, lambda: None)
        return logs

    def test_the_picture_moves_to_another_machine(self):
        def paint(prompt, refs, out):
            if images._tls.base == HELPER:
                raise images.ImageError("Mất kết nối với ComfyUI: WinError 10060")
            Path(out).write_bytes(b"png")

        with mock.patch("app.http.alive", return_value=False):   # really gone
            logs = self.run_draw(paint)
        self.assertTrue((self.d / "000.png").exists())
        self.assertGreater(images._helper_bad[HELPER], time.time() + 200)
        self.assertTrue(any("vẽ lại trên máy khác" in m for m in logs))

    def test_a_machine_that_still_answers_rests_seconds_not_minutes(self):   # 2026-12-19: one dropped request
        def paint(prompt, refs, out):
            if images._tls.base == HELPER:
                raise images.ImageError("Không kết nối được http://100.98.156.11:8188/prompt: [WinError 10054]")
            Path(out).write_bytes(b"png")

        with mock.patch("app.http.alive", return_value=True):
            logs = self.run_draw(paint)
        self.assertLess(images._helper_bad[HELPER], time.time() + 60)
        self.assertTrue(any("sau 15 giây" in m for m in logs))

    def test_this_machine_failing_still_stops(self):
        self.turns = iter([None])

        def paint(prompt, refs, out):
            raise images.ImageError("ComfyUI của máy này hỏng")

        with self.assertRaises(images.ImageError):
            self.run_draw(paint)


if __name__ == "__main__":
    unittest.main()
