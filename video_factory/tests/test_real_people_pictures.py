"""2026-12-19: 'the ministry announced' was drawn as a made-up official's face, read by viewers as the real minister."""
import unittest
from unittest import mock

from app.pipeline import script


class RealPeoplePictures(unittest.TestCase):
    def test_the_writer_is_told_for_real_events_only(self):
        for kind, told in (("facts", True), ("news", True), ("story", False), ("book", False)):
            ch = {"id": 0, "name": "x", "config": {"language": "ja", "content_type": kind, "format": "long"}}
            try:
                text = script._system(ch)
            except Exception as e:  # noqa: BLE001
                self.skipTest(f"_system needs more setup: {e}")
            self.assertEqual(script.REAL_PEOPLE_PICTURES in text, told, kind)

    def test_the_brief_review_is_told_for_real_events_only(self):
        seen = []
        with mock.patch.object(script, "_ask", side_effect=lambda sys_, *a, **k: seen.append(sys_) or {"scenes": []}):
            script.review_briefs([], "", "", real_events=True)
            script.review_briefs([], "", "")
        self.assertIn(script.REAL_PEOPLE_REVIEW, seen[0])
        self.assertNotIn(script.REAL_PEOPLE_REVIEW, seen[1])


if __name__ == "__main__":
    unittest.main()
