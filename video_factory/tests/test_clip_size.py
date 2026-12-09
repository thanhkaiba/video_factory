import unittest
from unittest import mock

from app.pipeline import images


class ClipSize(unittest.TestCase):
    def test_mid_tier_motion_clips_are_720p(self):
        with mock.patch.object(images.config, "get", lambda k, d=None: 720 if k == "clip_height" else d):
            self.assertEqual(images.clip_size("long"), (1280, 720))
            self.assertEqual(images.clip_size("short"), (720, 1280))

    def test_lip_sync_stays_at_its_480p_model_size(self):
        # Tập 4 (clip_quality mid): InfiniteTalk ran at 1280x720, 292 s per window on a rented 4090
        with mock.patch.object(images.config, "get", lambda k, d=None: 720 if k == "clip_height" else d):
            self.assertEqual(images.clip_size("long", most=480), (832, 480))
            self.assertEqual(images.clip_size("short", most=480), (480, 832))

    def test_fast_tier_is_480p(self):
        with mock.patch.object(images.config, "get", lambda k, d=None: 480 if k == "clip_height" else d):
            self.assertEqual(images.clip_size("long"), (832, 480))


if __name__ == "__main__":
    unittest.main()
