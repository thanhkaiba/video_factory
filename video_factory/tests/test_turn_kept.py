"""A video stopped while under way and run again keeps its turn (2026-12-18: #129 stopped at its pictures stop for a
fix, twice found a Vietsub video started in its place)."""
import time
import unittest

from tests import isolate

isolate.data("vf_turnkept_")

from app import db, jobs  # noqa: E402


class TurnKept(unittest.TestCase):
    def setUp(self):
        jobs._held.update(vid=0, until=0.0)
        for v in db.list_videos():
            db.update_video(v["id"], status="done")

    def test_a_video_run_again_keeps_its_stage_and_goes_first(self):
        a = db.create_video(1, "đang làm")
        jobs.save_storyboard(a, {"title": "t", "scenes": []})
        db.update_video(a, status="cancelled", stage="images", progress=0.5)
        b = db.create_video(1, "mới")
        db.update_video(b, status="queued")
        jobs.enqueue(a)
        got = db.get_video(a)
        self.assertEqual((got["status"], got["stage"]), ("queued", "images"))
        self.assertEqual(db.next_queued()["id"], a)

    def test_a_video_not_begun_starts_from_nothing(self):
        a = db.create_video(1, "chưa làm")
        db.update_video(a, status="cancelled", stage="script", progress=0.05)
        jobs.enqueue(a)
        self.assertEqual(db.get_video(a)["stage"], "")

    def test_the_turn_is_held_while_the_stopped_video_waits(self):
        a = db.create_video(1, "đang làm")
        db.update_video(a, status="cancelled")
        jobs._held.update(vid=a, until=time.time() + 60)
        self.assertTrue(jobs._turn_held())
        jobs.save_storyboard(a, {"title": "t", "scenes": []})
        jobs.enqueue(a)   # run again: the hold is over, it takes its turn
        self.assertFalse(jobs._turn_held())

    def test_the_hold_ends_by_itself(self):
        a = db.create_video(1, "đang làm")
        db.update_video(a, status="cancelled")
        jobs._held.update(vid=a, until=time.time() - 1)
        self.assertFalse(jobs._turn_held())


if __name__ == "__main__":
    unittest.main()
