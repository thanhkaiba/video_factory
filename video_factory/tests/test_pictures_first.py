"""A video waiting only to be drawn goes before the scripts written ahead. Tập 4 (2026-12-08): with the rented-GPU
queue on, every turn wrote one waiting video's script first (42 of them, Claude) and the pictures-only Tập 4, drawn
on the owner's own machines, waited behind them all."""
import unittest
from unittest import mock

from app import config, jobs


def video(vid, **meta):
    return {"id": vid, "status": "queued", "channel_id": 1, "stage": "", "meta": meta}


class PicturesFirst(unittest.TestCase):
    def test_no_script_is_written_ahead_while_a_pictures_only_video_waits(self):
        from app import rent

        wrote = []
        with mock.patch.object(rent, "live", lambda: False), mock.patch.object(config, "get", lambda k, d=None: True if k == "write_ahead" else d), \
                mock.patch.object(jobs.db, "list_videos", lambda *a: [video(5), video(1, pictures_only=True)]), \
                mock.patch.object(jobs, "_ahead_job", lambda vid: wrote.append(vid)):
            self.assertFalse(jobs._rent_turn())
        self.assertEqual(wrote, [])

    def test_otherwise_the_scripts_still_go_first(self):
        from app import rent

        wrote = []
        with mock.patch.object(rent, "live", lambda: False), mock.patch.object(config, "get", lambda k, d=None: True if k == "write_ahead" else d), \
                mock.patch.object(jobs.db, "list_videos", lambda *a: [video(5)]), \
                mock.patch.object(jobs.db, "get_channel", lambda cid: {"id": 1, "config": {}}), \
                mock.patch.object(jobs.db, "get_video", lambda vid: video(vid)), mock.patch.object(jobs.db, "update_video", lambda *a, **k: None), \
                mock.patch.object(jobs.db, "log", lambda *a: None), mock.patch.object(jobs, "load_storyboard", lambda vid: None), \
                mock.patch.object(jobs, "_ahead_job", lambda vid: wrote.append(vid)):
            try:
                self.assertTrue(jobs._rent_turn())
            finally:
                jobs._ahead["vid"] = 0
        self.assertEqual(wrote, [5])


if __name__ == "__main__":
    unittest.main()
