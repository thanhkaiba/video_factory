"""The Short's comment leading to the full episode: refused by YouTube while the Short waits private for its time, so
the stats refresh posts it once the episode is public (owner, 2026-12-09: the Shorts had none)."""
import unittest
from unittest import mock

from tests import isolate

isolate.data("vf_teasercmt_")

from app import db, jobs  # noqa: E402


class TeaserCommentLater(unittest.TestCase):
    def setUp(self):
        self.vid = db.create_video(1, "Tập thử")
        db.update_video(self.vid, status="scheduled", youtube_id="FULL", meta={"teaser_id": "SHORT"})

    def refresh(self, privacy):
        with mock.patch.object(jobs.youtube, "stats", return_value={"FULL": {"viewCount": 1, "privacy": privacy}}), \
             mock.patch.object(jobs, "teaser_comment", return_value=True) as tc:
            jobs.refresh_stats(1)
        return tc

    def test_not_while_private(self):
        self.assertFalse(self.refresh("private").called)

    def test_posted_once_public_and_not_retried_at_once(self):
        self.assertTrue(self.refresh("public").called)
        self.assertEqual(db.get_video(self.vid)["status"], "published")
        self.assertFalse(self.refresh("public").called)   # tried a moment ago: waits 6 hours

    def test_not_when_already_there(self):
        db.update_video(self.vid, meta={"teaser_id": "SHORT", "teaser_comment_id": "c1"})
        self.assertFalse(self.refresh("public").called)


if __name__ == "__main__":
    unittest.main()
