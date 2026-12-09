"""Tập 4: lip-sync clips told 'the camera slowly pushing in' jumped to a close-up halfway (scenes 2, 32, 37, 86, 171),
and the six-frame look passed three of them."""
import unittest
from pathlib import Path

import numpy as np

from app import jobs
from app.pipeline import lipsync


class SteadyCamera(unittest.TestCase):
    def test_camera_moves_become_steady(self):
        self.assertEqual(lipsync.steady_camera("She leans forward eagerly toward the old woman; camera slowly pushes in."),
                         "She leans forward eagerly toward the old woman, the camera steady.")
        self.assertEqual(lipsync.steady_camera("She lifts her chin and points one finger down, camera slowly pushing in."),
                         "She lifts her chin and points one finger down, the camera steady.")
        self.assertEqual(lipsync.steady_camera("The old woman nods once as she finishes, the camera slowly pushing in."),
                         "The old woman nods once as she finishes, the camera steady.")
        self.assertEqual(lipsync.steady_camera("slow push in"), "The camera steady.")

    def test_words_without_a_camera_move_are_kept(self):
        for m in ("She slaps the tray with her palm, camera steady.", "He turns his face away and lowers his eyes.", ""):
            self.assertEqual(lipsync.steady_camera(m), m)


class FrameJump(unittest.TestCase):
    def test_a_sudden_reframe_is_measured_and_a_moving_hand_is_not(self):
        rng = np.random.default_rng(1)
        still = rng.integers(0, 255, (36, 64))
        hand = still.copy()
        hand[20:30, 10:20] = 255 - hand[20:30, 10:20]   # a hand moving: a small part changes
        zoom = np.kron(still[9:27, 16:48], np.ones((2, 2), dtype=still.dtype))   # the same picture, twice as close
        share, _ = jobs.frame_jump(np.stack([still, still, hand, still]))
        self.assertLess(share, jobs.JUMP_SHARE)
        share, k = jobs.frame_jump(np.stack([still, still, zoom, zoom]))
        self.assertGreater(share, jobs.JUMP_SHARE)
        self.assertEqual(k, 1)


@unittest.skipUnless(Path("D:/VideoFactory/data/projects/1/motion/031.mp4").exists(), "Tập 4's clips are on the 1660 only")
class RealClips(unittest.TestCase):
    def test_tap4_jump_is_caught_and_busy_hands_pass(self):
        m = Path("D:/VideoFactory/data/projects/1/motion")
        self.assertIn("framing jumps", jobs.clip_jump(m / "031.mp4"))        # scene 32, jumps at 2.2 s
        for f in ("025.mp4", "026.mp4", "045.mp4"):                           # 26 lip sync, 27 and 46 quick hands
            self.assertEqual(jobs.clip_jump(m / f), "", f)


if __name__ == "__main__":
    unittest.main()
