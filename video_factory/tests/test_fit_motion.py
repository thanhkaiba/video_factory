"""Tập 4 scenes 65 and 135: the motion words named a lamp knob and a basket that the redrawn pictures did not have."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import jobs


class FitMotion(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        for i in range(3):
            (self.dir / f"{i:03d}.png").write_bytes(b"png")
        self.scenes = [{"video_prompt": "The old hand turns the lamp's brass knob."},
                       {"video_prompt": "She breathes and lowers her eyes."},
                       {"video_prompt": ""}]
        self.sb = {"scenes": self.scenes}

    def tearDown(self):
        self.tmp.cleanup()

    def run_fit(self, answer):
        logs, saved = [], []
        with mock.patch.object(jobs, "scene_files", lambda vid, i: (self.dir / f"{i:03d}.wav", self.dir / f"{i:03d}.png")), \
             mock.patch.object(jobs, "save_storyboard", lambda vid, sb: saved.append(1)), \
             mock.patch.object(jobs.script, "has_key", lambda: True), \
             mock.patch.object(jobs.script, "motion_fits", answer) as fits:
            got = jobs.fit_motion(1, self.sb, self.scenes, [0, 1, 2], logs.append)
        return got, logs, saved, fits

    def test_a_motion_naming_what_the_picture_lacks_is_rewritten(self):
        def answer(pic, sc):
            if "lamp" in sc["video_prompt"]:
                return False, "the hand holds a betel box, not a lamp", "The old hand presses the betel box lid shut and stays still."
            return True, "", ""
        got, logs, saved, _ = self.run_fit(answer)
        self.assertEqual(got, [0])
        self.assertEqual(self.scenes[0]["video_prompt"], "The old hand presses the betel box lid shut and stays still.")
        self.assertEqual(self.scenes[1]["video_prompt"], "She breathes and lowers her eyes.")
        self.assertEqual(saved, [1])
        self.assertIn("Cảnh 1", logs[0])

    def test_scenes_without_motion_words_are_not_asked_and_a_failed_read_changes_nothing(self):
        asked = []

        def answer(pic, sc):
            asked.append(sc["video_prompt"])
            raise RuntimeError("model down")
        got, logs, saved, _ = self.run_fit(answer)
        self.assertEqual(got, [])
        self.assertEqual(sorted(asked), sorted(["The old hand turns the lamp's brass knob.", "She breathes and lowers her eyes."]))
        self.assertEqual(saved, [])


if __name__ == "__main__":
    unittest.main()
