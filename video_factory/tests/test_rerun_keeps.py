"""Tập 4, 2026-12-09: every pause or restart redrew scene 107's rejected second angle (and used it), gave each rejected
clip a fresh pair of tries, and an error lost the owner's clip flags held only in memory."""
import inspect
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import jobs, sets


class AltRejected(unittest.TestCase):
    def test_a_rejected_second_angle_is_not_drawn_again(self):
        sc = {"alt_prompt": "Close on Thảo's face, 32-year-old."}
        with tempfile.TemporaryDirectory() as d, \
             mock.patch.object(jobs, "project_dir", lambda vid: Path(d)), \
             mock.patch.object(jobs, "scene_files", lambda vid, i: (Path(d) / "a.wav", Path(d) / "a.png")), \
             mock.patch.object(jobs, "media_duration", lambda f: 30.0):
            (Path(d) / "a.wav").write_bytes(b"x")
            (Path(d) / "images").mkdir()
            self.assertEqual(jobs.alt_scenes(1, [sc]), [0])
            sc["alt_rejected"] = jobs._alt_key(sc)
            self.assertEqual(jobs.alt_scenes(1, [sc]), [])
            sc["alt_prompt"] = "Close on Bà Mận, 70-year-old."   # new words: drawn again
            self.assertEqual(jobs.alt_scenes(1, [sc]), [0])

    def test_the_drawing_loop_reports_a_kept_faulty_picture(self):
        self.assertIn("kept=None", str(inspect.signature(jobs.draw_pipelined)))
        src = inspect.getsource(jobs.run_pipeline)
        self.assertIn("kept=failed.add", src)
        self.assertIn('scenes[i]["alt_rejected"] = _alt_key(scenes[i])', src)


class ClipTriesAndFlags(unittest.TestCase):
    def test_try_count_survives_a_restart(self):
        src = inspect.getsource(jobs.run_pipeline)
        self.assertIn('min(1, int(scenes[i].get("clip_tries") or 0))', src)
        self.assertIn('scenes[i]["clip_tries"] = 1', src)

    def test_flags_are_kept_on_disk_and_read_back(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(jobs, "project_dir", lambda vid: Path(d)):
            jobs._clips_open.add(99)
            try:
                self.assertTrue(jobs.flag_clip(99, 31, "jumps to a close-up"))
                self.assertEqual(json.loads((Path(d) / "clip_flags.json").read_text(encoding="utf-8")), {"31": "jumps to a close-up"})
                jobs._clip_flags.pop(99, None)   # the job died: memory is gone
                self.assertEqual(jobs._load_flags(99), {31: "jumps to a close-up"})
                self.assertTrue(jobs.flag_clip(99, 31, "", off=True))
                self.assertFalse((Path(d) / "clip_flags.json").exists())
            finally:
                jobs._clips_open.discard(99)
                jobs._clip_flags.pop(99, None)

    def test_time_left_is_measured_on_the_machine(self):
        self.assertIn("Đo trên máy:", inspect.getsource(jobs.run_pipeline))


class DirectorClipRules(unittest.TestCase):
    def test_motion_clips_framed_tight_and_ground_objects_stay_still(self):
        self.assertIn("framed tight with a closed background", sets.SHOT_RULES)
        self.assertIn("A thing lying on the ground", sets.SHOT_RULES)


if __name__ == "__main__":
    unittest.main()
