"""The queue's live line reads the running video's newest log line (owner, 2026-12-09)."""
import unittest

from tests import isolate

isolate.data("vf_lastlog_")

from fastapi.testclient import TestClient  # noqa: E402

from app import db, main  # noqa: E402


class LastLogTest(unittest.TestCase):
    def test_the_newest_line_of_that_video(self):
        db.init()
        db.log(7, "đạo diễn dàn xong cảnh 1-30")
        db.log(8, "another video")
        db.log(7, "đạo diễn dàn xong cảnh 31-60")
        self.assertEqual(db.last_log(7)["msg"], "đạo diễn dàn xong cảnh 31-60")
        self.assertIsNone(db.last_log(99))
        self.assertEqual(TestClient(main.app, base_url="http://127.0.0.1").get("/api/videos/7/last").json()["last"]["msg"], "đạo diễn dàn xong cảnh 31-60")


if __name__ == "__main__":
    unittest.main()
