"""ComfyUI running before an update runs again after it (the owner, 2026-12-07: "tại sao ComfyUI tắt"): the updater stops
it to free its files, and nothing started it again until a video of that machine's own needed it - the 4090 and 5070,
lent to the 1660, drew nothing for 20 minutes."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import config
from app.setup import comfy


class ComfyResumeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.object(config, "DATA", self.tmp)
        p.start()
        self.addCleanup(p.stop)

    def test_running_before_the_update_started_again_after(self):
        with mock.patch.object(comfy.images, "comfy_alive", return_value=True), mock.patch.object(comfy, "stop"):
            comfy.stop_for_update()
        with mock.patch.object(config, "rented", return_value=False), mock.patch.object(comfy, "ensure_running") as up:
            self.assertTrue(comfy.resume_after_update(wait=False))
        up.assert_called_once()
        self.assertFalse(comfy.resume_after_update(wait=False))   # once

    def test_not_running_before_stays_off(self):
        with mock.patch.object(comfy.images, "comfy_alive", return_value=False), mock.patch.object(comfy, "stop"):
            comfy.stop_for_update()
        with mock.patch.object(comfy, "ensure_running") as up:
            self.assertFalse(comfy.resume_after_update(wait=False))
        up.assert_not_called()


if __name__ == "__main__":
    unittest.main()
