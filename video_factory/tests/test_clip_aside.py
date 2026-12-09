"""Tập 4: the owner played a clip on the page while it was flagged; unlinking it raised, the video stopped and every
flag held in memory was lost."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import jobs


class ClipAside(unittest.TestCase):
    def test_a_flagged_clip_is_kept_aside_not_deleted(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "031.mp4"
            f.write_bytes(b"clip")
            self.assertTrue(jobs.set_clip_aside(f))
            self.assertFalse(f.exists())
            kept = list((Path(d) / "_flagged").glob("031.*.mp4"))
            self.assertEqual(len(kept), 1)
            self.assertEqual(kept[0].read_bytes(), b"clip")

    def test_an_open_clip_is_reported_not_raised(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "031.mp4"
            f.write_bytes(b"clip")
            with mock.patch.object(Path, "replace", side_effect=PermissionError(32, "in use")), mock.patch.object(jobs.time, "sleep"):
                self.assertFalse(jobs.set_clip_aside(f, tries=3))
            self.assertTrue(f.exists())

    def test_a_missing_clip_is_fine(self):
        self.assertTrue(jobs.set_clip_aside(Path(tempfile.gettempdir()) / "no_such_clip_31.mp4"))


if __name__ == "__main__":
    unittest.main()
